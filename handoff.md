# Handoff — PM2.5 Geo Spare-Capacity POC

A local-first proof-of-concept that turns PM2.5 air-quality readings into an
interactive geospatial heatmap, and demonstrates running the geo processing as
**low-priority, elastic, preemptible work on a Kubernetes cluster's spare
capacity**.

> **Status: proof-of-concept, not production.** Data is synthetic, the cluster
> scarcity is simulated on one machine, and the spare-capacity demo uses sleep
> stand-ins (not the real worker). The *mechanisms* (queue → process → map; KEDA
> autoscale; priority preemption; Kueue quota admission) are real and reproducible.
> See [Honest caveats](#honest-caveats--known-gaps).

---

## 1. What it does

```
synthetic PM2.5 stations → Redis Stream → worker (PostGIS spatial join + aggregate)
                                              → FastAPI (GeoJSON + IDW interpolation)
                                              → MapLibre frontend (heatmap + click-anywhere)
```

- **124 synthetic stations** across Thailand (10 named cities + 114 seeded grid sensors), values vary over time.
- Worker upserts station points into **PostGIS**, joins them to area polygons (`ST_Contains`), aggregates per area.
- API serves station/area GeoJSON **and** an **IDW-interpolated PM2.5 surface** as a PNG raster, plus a **click-anywhere** point query.
- Frontend renders the surface as a smooth weather-map-style heatmap; click any point → interpolated µg/m³ + nearest station + trend chart.

## 2. Quick start (local app — Docker Compose)

```bash
docker compose up --build          # or: make up
```
- Frontend: http://localhost:5173
- API docs (Swagger): http://localhost:8000/docs
- Health: http://localhost:8000/health
- Smoke test: `bash scripts/check_api.sh` (curls /health and /jobs/status)
- Reset (wipe volume): `docker compose down -v` (or `make clean`)

The producer emits a batch of synthetic readings every 20s; the worker consumes
them and the map updates on the frontend's 15s refresh.

### Services / ports

| service | image / build | port | role |
|---|---|---|---|
| db | postgis/postgis:16-3.4 | 5432 | PostGIS store (user/pass/db = `pm25`/`pm25`/`pm25geo`) |
| redis | redis:7-alpine | 6379 | Redis Stream queue `pm25_jobs` (group `pm25_processors`) |
| api | build `./backend` | 8000 | FastAPI (uvicorn, `--reload`) |
| worker | build `./worker` | — | `python -m app.processor` (stream consumer) |
| producer | build `./worker` | — | `python -m app.producer --loop --interval 20` |
| frontend | nginx:1.27-alpine | 5173 | serves static `./frontend` |

## 3. Repo layout

```
backend/      FastAPI API + IDW interpolation (app/main.py, app/interp.py, app/db.py)
worker/       Stream consumer, producer, synthetic data, area seeding (app/*.py)
frontend/     Static MapLibre SPA (index.html, app.js, style.css — no build step)
infra/        postgres-init/001_schema.sql (DB init), notes
k8s/geo-spare/  Tier-0 spare-capacity demo (base.yaml, scaledobject.yaml, kueue.yaml, jobs.yaml, README.md)
data/sample/  areas.geojson (8 province-shaped polygons) + notes
docs/         01..06 — demo steps, app flow, data model, phased plan, K8s plan, real-data notes
scripts/      check_api.sh smoke test
```

## 4. API endpoints (`backend/app/main.py`)

| method | path | purpose |
|---|---|---|
| GET | `/health` | DB + Redis liveness → `{status, db, redis, time}` |
| GET | `/pm25/latest` | latest PM2.5 per **area**, GeoJSON FeatureCollection |
| GET | `/pm25/stations/latest` | latest **station** readings, GeoJSON |
| GET | `/pm25/surface/meta` | surface bbox + grid size + station count |
| GET | `/pm25/surface.png` | **IDW heatmap** as an RGBA PNG raster overlay (`no-store`) |
| GET | `/pm25/at?lat=&lon=` | **click-anywhere** interpolated value + nearest station |
| GET | `/pm25/stations/history?station_id=&limit=` | per-station time series |
| GET | `/pm25/history?area_id=&limit=` | per-area time series |
| GET | `/jobs/status` | Redis stream length + job counts + latest 10 jobs |
| POST | `/jobs/sample` | enqueue a manual job (`manual-<ts>`) |
| GET | `/areas` | area list (plain JSON array) |

**IDW details** (`backend/app/interp.py`): power 2 with smoothing `1/(d²+SMOOTH²)`,
`SMOOTH=0.12°`; cos(lat) longitude correction; grid `GRID_W=360` over
`BBOX={west:95.7, south:4.0, east:107.3, north:22.1}`; field Gaussian-blurred and
alpha-faded by station coverage so it hugs the country and fades over the sea.
Frontend `SURFACE_BBOX` **must stay in sync** with `interp.BBOX`.

Risk thresholds (µg/m³): `≤15 good, ≤25 moderate, ≤37.5 unhealthy-sensitive, ≤75 unhealthy, >75 very-unhealthy`.

## 5. How the worker pipeline works (`worker/app/`)

- `producer.py` → `build_sample_payload()` → `XADD pm25_jobs` (job_id `demo-<unix_ts>-<seq>`).
- `processor.py` → `seed_sample_areas()`, create/join consumer group, `XREADGROUP` loop:
  parse → `record_job(running)` → `process_payload()` → `record_job(done)` → `XACK`.
  Failures are logged, recorded `failed`, and **still XACKed** (no retry/DLQ).
- `process_payload()` upserts `pm25_station_latest` + appends `pm25_station_history`, then
  `SELECT … FROM areas a JOIN pm25_station_latest s ON ST_Contains(a.geom, s.geom) GROUP BY area_id`
  → upserts `pm25_area_latest` / `pm25_area_history`.
- `sample_data.py` → 124 stations from a seeded RNG (`random.Random(20240617)`), positions stable across restarts.
- Areas: `schema.py::seed_sample_areas()` **prefers** `data/sample/areas.geojson` (loaded via
  `import_areas.py`, normalized to MultiPolygon), and **falls back** to 8 `ST_MakeEnvelope` rectangles only if the file is missing or fails to import.

## 6. The spare-capacity cluster demo (`k8s/geo-spare/`)

Tier-0: a single-machine **k3d** cluster proving the project's thesis. Full runbook
in `k8s/geo-spare/README.md`. Demonstrates three behaviors:

1. **KEDA** scales the geo processor `0 → 5 → 0` from Redis queue (`geojobs`) length.
2. **PriorityClass** — a high-priority `production-app` burst **preempts** the
   low-priority geo pods; geo is `preemptionPolicy: Never` (uses spare capacity only,
   never preempts anyone).
3. **Kueue** admits geo batch Jobs only up to a **6-CPU ClusterQueue quota**,
   suspending the rest even when the node has free CPU.

Prereqs: `kubectl` + `k3d` in `~/.local/bin` (no helm). KEDA v2.16.1 and Kueue
v0.10.1 install via single `kubectl apply` manifests. Tear down: `k3d cluster delete geo-spare`.

> The k8s geo/production pods are `redis:7-alpine` **sleep stand-ins** with large
> `cpu: "3"` requests so contention is easy to observe on a 16-CPU node. The
> demo's Redis **list** `geojobs` is separate from the app's Redis **stream** `pm25_jobs`.

## 7. Phase roadmap (`docs/04_CLAUDE_IMPLEMENTATION_PLAN.md`)

| phase | scope | state |
|---|---|---|
| 1 | Local demo solid (compose, frontend UX, GeoJSON polygons) | **done** |
| — | Heatmap pivot (IDW surface + click-anywhere) | **done** (beyond original Phase 1) |
| 4/5 | Local k8s + KEDA + Kueue + PriorityClass | **demo done** (Tier-0, simulated) |
| 2 | Real data (GISTDA primary, Air4Thai optional) — `DATA_MODE` switch | **not started** (`air4thai_collector.py` is an unused skeleton; no `gistda_collector.py`) |
| 3 | Apache Sedona distributed spatial join (`PROCESSOR_MODE`) | **not started** |

## Honest caveats / known gaps

- **Everything is synthetic.** No real GISTDA/Air4Thai data is wired in yet.
- **Cluster scarcity is simulated** on one 16-CPU machine via small quotas / large CPU
  requests; pods just `sleep`. The scheduling logic is real, but no real PM2.5
  processing runs in the cluster and there is no real multi-node spare capacity.
- **KEDA and Kueue are shown separately**, not composed into one pipeline (would need a KEDA `ScaledJob` emitting Kueue-labeled Jobs).
- **Stale docs to fix:**
  - `docs/03_DATA_MODEL.md` says `areas.geom` is `Polygon`; the real DDL
    (`infra/postgres-init/001_schema.sql` and `worker/app/schema.py`) is **`MultiPolygon`**.
  - `docs/01_LOCAL_DEMO_STEPS.md` still says area polygons are "rectangles"; the active
    source is `data/sample/areas.geojson` (province-shaped **Polygons**, wrapped to MultiPolygon at import). Rectangles are only the fallback.
- **Two schema definitions** must stay in sync: `infra/postgres-init/001_schema.sql`
  (runs at DB init, also seeds 8 rectangle areas) and `worker/app/schema.py` (idempotent,
  runtime). In the compose path the DB starts with rectangles, then the worker/producer
  overwrite area geometry from the GeoJSON via `ON CONFLICT` upsert.
- **Startup race:** compose `producer depends_on worker: service_started` (not
  `service_healthy`), and both call `seed_sample_areas()` — fine in practice (idempotent), but worth knowing if the first map render looks empty.
- Per-request Postgres connections (no pooling); `/pm25/surface.png` recomputes the
  full IDW grid every request (no caching). Fine for a POC.
- The Phase-1 area-polygon machinery (`/pm25/latest`, `/pm25/history`, `areas` table) is
  retained but **no longer used by the heatmap frontend** — it's dormant, not dead.

## Suggested next steps

1. Wire `worker/app/processor.py` into the k8s geo pod (replace the sleep stand-in) for an end-to-end spare-capacity build.
2. Implement Phase 2 real-data collectors (GISTDA first) behind `DATA_MODE`, keeping synthetic as the safe default.
3. Clip the heatmap to the real Thailand boundary; consider Sedona (Phase 3) once data volume justifies it.
4. Fix the stale docs noted above.
