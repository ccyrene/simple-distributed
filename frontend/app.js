const API_BASE = `${window.location.protocol}//${window.location.hostname}:8000`;
const REFRESH_MS = 15000;
const BASEMAP_TIMEOUT_MS = 8000;

// Surface image extent — must match interp.BBOX on the backend (padded beyond
// the country so the fade completes before the image edge).
const SURFACE_BBOX = { west: 95.7, south: 4.0, east: 107.3, north: 22.1 };
// Tighter extent used only to frame the initial view on Thailand.
const FIT_BBOX = { west: 97.3, south: 5.6, east: 105.7, north: 20.5 };
const SURFACE_COORDS = [
  [SURFACE_BBOX.west, SURFACE_BBOX.north],
  [SURFACE_BBOX.east, SURFACE_BBOX.north],
  [SURFACE_BBOX.east, SURFACE_BBOX.south],
  [SURFACE_BBOX.west, SURFACE_BBOX.south],
];

const RISK_COLORS = {
  good: '#2ecc71',
  moderate: '#f1c40f',
  'unhealthy-sensitive': '#e67e22',
  unhealthy: '#e74c3c',
  'very-unhealthy': '#8e44ad',
  'no-data': '#bdc3c7',
};

const FALLBACK_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#dbe7f0' } }],
};

const map = new maplibregl.Map({
  container: 'map',
  style: 'https://demotiles.maplibre.org/style.json',
  center: [101.0, 13.2],
  zoom: 4.6,
});
map.addControl(new maplibregl.NavigationControl(), 'top-right');

let interactionsBound = false;
let styleEverLoaded = false;
let usingFallbackStyle = false;
let didFit = false;

let latestStationData = null;
let selectedPoint = null; // {lat, lon}
let pointMarker = null;

function riskLevel(pm25) {
  if (pm25 <= 15) return 'good';
  if (pm25 <= 25) return 'moderate';
  if (pm25 <= 37.5) return 'unhealthy-sensitive';
  if (pm25 <= 75) return 'unhealthy';
  return 'very-unhealthy';
}

async function fetchJson(path) {
  const response = await fetch(`${API_BASE}${path}`);
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

function surfaceUrl() {
  return `${API_BASE}/pm25/surface.png?t=${Date.now()}`;
}

function formatTime(value) {
  if (!value) return '-';
  return new Date(value).toLocaleTimeString();
}

function fmtNum(value, digits = 1) {
  const n = Number(value);
  return Number.isFinite(n) ? n.toFixed(digits) : '–';
}

// --- UI state ---------------------------------------------------------------

function setLoading(isLoading) {
  const dot = document.getElementById('loadingDot');
  if (dot) dot.hidden = !isLoading;
}
function showError(message) {
  document.getElementById('errorText').textContent = message;
  document.getElementById('errorBanner').hidden = false;
}
function clearError() {
  document.getElementById('errorBanner').hidden = true;
}
function setLastRefreshed(date) {
  document.getElementById('lastRefreshed').textContent = `Last refreshed: ${date.toLocaleTimeString()}`;
}

// --- Rendering --------------------------------------------------------------

function statusHtml(status) {
  const badge = (ok) => `<span class="pill ${ok ? 'ok' : 'bad'}">${ok ? 'ok' : 'fail'}</span>`;
  return `
    <div class="metric"><span>API</span><span class="pill ${status.status === 'ok' ? 'ok' : 'bad'}">${status.status}</span></div>
    <div class="metric"><span>DB</span>${badge(status.db)}</div>
    <div class="metric"><span>Redis</span>${badge(status.redis)}</div>
    <div class="metric"><span>API checked</span><span>${formatTime(status.time)}</span></div>
  `;
}

function jobStatusHtml(jobs) {
  const counts = jobs.job_counts || {};
  const order = ['queued', 'running', 'done', 'failed'];
  const seen = new Set(order);
  const keys = order.concat(Object.keys(counts).filter((k) => !seen.has(k)));
  const countRows = keys
    .filter((k) => counts[k] !== undefined)
    .map((k) => `<div class="metric"><span>${k}</span><span class="pill ${k === 'failed' ? 'bad' : 'neutral'}">${counts[k]}</span></div>`)
    .join('');
  const latest = (jobs.latest_jobs || [])
    .slice(0, 5)
    .map((j) => {
      const short = j.job_id.length > 22 ? `…${j.job_id.slice(-20)}` : j.job_id;
      return `<li><code>${short}</code> <span class="pill ${j.status === 'failed' ? 'bad' : 'neutral'}">${j.status}</span> <span class="muted">${formatTime(j.processed_at || j.created_at)}</span></li>`;
    })
    .join('');
  return `
    <div class="metric"><span>Stream backlog</span><span class="pill neutral">${jobs.stream_length}</span></div>
    ${countRows || '<div class="muted">No jobs yet.</div>'}
    <div class="subhead">Recent jobs</div>
    <ul class="job-list">${latest || '<li class="muted">none</li>'}</ul>
  `;
}

function selectedPointHtml(d) {
  const near = d.nearest
    ? `${d.nearest.station_name} · ${fmtNum(d.nearest.distance_km, 1)} km`
    : '—';
  return `
    <div class="metric"><span>Point</span><span>${fmtNum(d.lat, 3)}, ${fmtNum(d.lon, 3)}</span></div>
    <div class="metric"><span>PM2.5 (IDW)</span><span>${fmtNum(d.pm25)} µg/m³</span></div>
    <div class="metric"><span>Risk</span><span class="pill" style="background:${RISK_COLORS[d.risk_level] || RISK_COLORS['no-data']};color:#fff">${d.risk_level}</span></div>
    <div class="metric"><span>Nearest station</span><span>${near}</span></div>
  `;
}

function sparklineSvg(items) {
  if (!items.length) return '<div class="muted chart-empty">No history yet.</div>';
  const w = 312;
  const h = 110;
  const pad = { l: 30, r: 8, t: 10, b: 18 };
  const innerW = w - pad.l - pad.r;
  const innerH = h - pad.t - pad.b;
  const values = items.map((d) => d.value);
  const minV = Math.min(...values);
  const maxV = Math.max(...values);
  const span = maxV - minV || 1;
  const lo = Math.max(0, minV - span * 0.15);
  const hi = maxV + span * 0.15;
  const range = hi - lo || 1;
  const n = items.length;
  const x = (i) => pad.l + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW);
  const y = (v) => pad.t + innerH - ((v - lo) / range) * innerH;
  const linePts = items.map((d, i) => `${x(i).toFixed(1)},${y(d.value).toFixed(1)}`).join(' ');
  const areaPts = `${pad.l},${(pad.t + innerH).toFixed(1)} ${linePts} ${(pad.l + innerW).toFixed(1)},${(pad.t + innerH).toFixed(1)}`;
  const last = items[n - 1];
  const lineColor = RISK_COLORS[riskLevel(last.value)] || '#2563eb';
  const dots = items
    .map((d, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(d.value).toFixed(1)}" r="2.4" fill="${RISK_COLORS[riskLevel(d.value)] || lineColor}"></circle>`)
    .join('');
  return `
    <svg viewBox="0 0 ${w} ${h}" class="spark" role="img" aria-label="PM2.5 trend">
      <line x1="${pad.l}" y1="${pad.t}" x2="${pad.l}" y2="${pad.t + innerH}" class="axis" />
      <line x1="${pad.l}" y1="${pad.t + innerH}" x2="${pad.l + innerW}" y2="${pad.t + innerH}" class="axis" />
      <text x="2" y="${(pad.t + 6).toFixed(1)}" class="tick">${hi.toFixed(0)}</text>
      <text x="2" y="${(pad.t + innerH).toFixed(1)}" class="tick">${lo.toFixed(0)}</text>
      <polygon points="${areaPts}" fill="${lineColor}" opacity="0.12" />
      <polyline points="${linePts}" fill="none" stroke="${lineColor}" stroke-width="2" />
      ${dots}
      <text x="${pad.l}" y="${h - 4}" class="tick">${formatTime(items[0].t)}</text>
      <text x="${(pad.l + innerW).toFixed(1)}" y="${h - 4}" class="tick" text-anchor="end">${formatTime(last.t)}</text>
    </svg>
    <div class="muted chart-caption">Nearest station · ${n} point${n === 1 ? '' : 's'} (oldest → newest)</div>
  `;
}

async function loadPointChart(stationId) {
  const target = document.getElementById('pointChart');
  if (!stationId) {
    target.innerHTML = '';
    return;
  }
  try {
    const data = await fetchJson(`/pm25/stations/history?station_id=${encodeURIComponent(stationId)}&limit=24`);
    const items = (data.items || []).slice().reverse().map((r) => ({ value: r.pm25, t: r.observed_at }));
    target.innerHTML = sparklineSvg(items);
  } catch (err) {
    target.innerHTML = `<div class="muted chart-empty">Could not load history (${err.message}).</div>`;
  }
}

async function selectPoint(lat, lon, { openPopup = true } = {}) {
  selectedPoint = { lat, lon };
  let d;
  try {
    d = await fetchJson(`/pm25/at?lat=${lat}&lon=${lon}`);
  } catch (err) {
    document.getElementById('selectedPoint').innerHTML = `<div class="muted">Could not query point (${err.message}).</div>`;
    return;
  }
  document.getElementById('selectedPoint').innerHTML = selectedPointHtml(d);
  loadPointChart(d.nearest && d.nearest.station_id);

  if (!pointMarker) {
    pointMarker = new maplibregl.Marker({ color: '#111827' });
  }
  pointMarker.setLngLat([lon, lat]).addTo(map);

  if (openPopup) {
    new maplibregl.Popup()
      .setLngLat([lon, lat])
      .setHTML(`
        <div class="popup-title">PM2.5 here</div>
        <div><strong>${fmtNum(d.pm25)} µg/m³</strong> (${d.risk_level})</div>
        <div class="muted">${fmtNum(lat, 3)}, ${fmtNum(lon, 3)}</div>
        ${d.nearest ? `<div class="muted">nearest: ${d.nearest.station_name} (${fmtNum(d.nearest.distance_km, 1)} km)</div>` : ''}
      `)
      .addTo(map);
  }
}

// --- Map layers (idempotent; survive style reloads) -------------------------

function applyMapData() {
  if (map.getSource('pm25-surface')) {
    map.getSource('pm25-surface').updateImage({ url: surfaceUrl(), coordinates: SURFACE_COORDS });
  }
  if (latestStationData && map.getSource('pm25-stations')) {
    map.getSource('pm25-stations').setData(latestStationData);
  }
}

function syncLayerVisibility() {
  const surfaceOn = document.getElementById('surfaceLayerToggle').checked;
  const stationOn = document.getElementById('stationLayerToggle').checked;
  if (map.getLayer('pm25-surface-layer')) {
    map.setLayoutProperty('pm25-surface-layer', 'visibility', surfaceOn ? 'visible' : 'none');
  }
  if (map.getLayer('pm25-station-circle')) {
    map.setLayoutProperty('pm25-station-circle', 'visibility', stationOn ? 'visible' : 'none');
  }
}

function applyOpacity() {
  const v = Number(document.getElementById('opacitySlider').value) / 100;
  if (map.getLayer('pm25-surface-layer')) map.setPaintProperty('pm25-surface-layer', 'raster-opacity', v);
}

function bindMapInteractions() {
  if (interactionsBound) return;
  interactionsBound = true;

  // Click anywhere -> interpolate PM2.5 at that point.
  map.on('click', (event) => {
    selectPoint(event.lngLat.lat, event.lngLat.lng, { openPopup: true });
  });

  map.on('mouseenter', 'pm25-station-circle', () => {
    map.getCanvas().style.cursor = 'pointer';
  });
  map.on('mouseleave', 'pm25-station-circle', () => {
    map.getCanvas().style.cursor = 'crosshair';
  });
}

function setupMapLayers() {
  if (!map.isStyleLoaded()) return;

  if (!map.getSource('pm25-surface')) {
    map.addSource('pm25-surface', { type: 'image', url: surfaceUrl(), coordinates: SURFACE_COORDS });
    map.addLayer({
      id: 'pm25-surface-layer',
      type: 'raster',
      source: 'pm25-surface',
      paint: { 'raster-opacity': 0.72, 'raster-resampling': 'linear', 'raster-fade-duration': 0 },
    });
  }
  if (!map.getSource('pm25-stations')) {
    map.addSource('pm25-stations', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({
      id: 'pm25-station-circle',
      type: 'circle',
      source: 'pm25-stations',
      paint: {
        'circle-radius': 3.2,
        'circle-color': '#111827',
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': 1,
        'circle-opacity': 0.85,
      },
    });
  }

  map.getCanvas().style.cursor = 'crosshair';
  bindMapInteractions();
  syncLayerVisibility();
  applyOpacity();
  applyMapData();

  if (!didFit) {
    didFit = true;
    map.fitBounds([[FIT_BBOX.west, FIT_BBOX.south], [FIT_BBOX.east, FIT_BBOX.north]], { padding: 30, duration: 600 });
  }
}

function useFallbackStyle() {
  if (usingFallbackStyle) return;
  usingFallbackStyle = true;
  console.warn('Basemap failed to load — switching to local fallback style.');
  map.setStyle(FALLBACK_STYLE);
}

map.on('styledata', () => {
  styleEverLoaded = true;
  setupMapLayers();
});
map.on('load', setupMapLayers);
map.on('error', (e) => {
  console.warn('map error:', (e && e.error && e.error.message) || e);
  if (!styleEverLoaded && !usingFallbackStyle) useFallbackStyle();
});
window.setTimeout(() => {
  if (!styleEverLoaded && !usingFallbackStyle) useFallbackStyle();
}, BASEMAP_TIMEOUT_MS);

// --- Data refresh -----------------------------------------------------------

let refreshing = false;

async function refreshData() {
  if (refreshing) return;
  refreshing = true;
  setLoading(true);
  try {
    const [health, stationData, jobs] = await Promise.all([
      fetchJson('/health'),
      fetchJson('/pm25/stations/latest'),
      fetchJson('/jobs/status'),
    ]);

    document.getElementById('status').innerHTML = statusHtml(health);
    document.getElementById('jobStatus').innerHTML = jobStatusHtml(jobs);

    latestStationData = stationData;
    applyMapData(); // refresh surface image + station points

    if (selectedPoint) {
      selectPoint(selectedPoint.lat, selectedPoint.lon, { openPopup: false });
    }

    clearError();
    setLastRefreshed(new Date());
  } catch (err) {
    showError(`Could not reach API at ${API_BASE} — ${err.message}`);
  } finally {
    setLoading(false);
    refreshing = false;
  }
}

// --- Controls (bound at parse time so they work without the basemap) --------

document.getElementById('refreshBtn').addEventListener('click', refreshData);
document.getElementById('retryBtn').addEventListener('click', refreshData);
document.getElementById('surfaceLayerToggle').addEventListener('change', syncLayerVisibility);
document.getElementById('stationLayerToggle').addEventListener('change', syncLayerVisibility);
document.getElementById('opacitySlider').addEventListener('input', applyOpacity);
window.setInterval(refreshData, REFRESH_MS);

refreshData();
