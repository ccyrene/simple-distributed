import math
import random
from datetime import datetime, timezone
from typing import Any

# Named anchor stations at real Thai cities (kept for recognizability).
CITY_STATIONS = [
    {"station_id": "bkk-01", "station_name": "Bangkok North", "lat": 13.80, "lon": 100.55, "base": 24},
    {"station_id": "bkk-02", "station_name": "Bangkok South", "lat": 13.66, "lon": 100.50, "base": 29},
    {"station_id": "cm-01", "station_name": "Chiang Mai City", "lat": 18.79, "lon": 98.98, "base": 52},
    {"station_id": "cm-02", "station_name": "Mae Rim", "lat": 18.92, "lon": 98.94, "base": 58},
    {"station_id": "cr-01", "station_name": "Chiang Rai", "lat": 19.91, "lon": 99.84, "base": 50},
    {"station_id": "lp-01", "station_name": "Lampang", "lat": 18.29, "lon": 99.49, "base": 47},
    {"station_id": "kk-01", "station_name": "Khon Kaen", "lat": 16.43, "lon": 102.83, "base": 33},
    {"station_id": "cb-01", "station_name": "Chon Buri", "lat": 13.16, "lon": 100.92, "base": 27},
    {"station_id": "sk-01", "station_name": "Songkhla", "lat": 7.19, "lon": 100.60, "base": 18},
    {"station_id": "pk-01", "station_name": "Phuket", "lat": 7.89, "lon": 98.39, "base": 16},
]

# Bounding box used for both station scatter and the interpolated surface.
THAILAND_BBOX = {"west": 97.3, "south": 5.6, "east": 105.7, "north": 20.5}

# Coarse (lat_low, lat_high, lon_low, lon_high) bands approximating Thai land,
# so synthetic stations land roughly inside the country rather than in the sea.
_LAND_BANDS = [
    (19.3, 20.6, 97.8, 100.7),
    (18.0, 19.3, 97.6, 101.3),
    (16.8, 18.0, 98.2, 104.2),
    (15.2, 16.8, 98.6, 105.4),
    (14.0, 15.2, 98.8, 105.6),
    (13.0, 14.0, 98.6, 102.9),
    (12.0, 13.0, 98.9, 102.9),
    (10.5, 12.0, 98.3, 100.3),
    (9.0, 10.5, 98.2, 100.2),
    (7.3, 9.0, 98.1, 100.7),
    (5.6, 7.3, 99.5, 102.0),
]


def _in_thailand(lat: float, lon: float) -> bool:
    for lat_lo, lat_hi, lon_lo, lon_hi in _LAND_BANDS:
        if lat_lo <= lat < lat_hi and lon_lo <= lon <= lon_hi:
            return True
    return False


def _regional_base(lat: float) -> float:
    # Haze season skews high in the north and lower toward the south.
    if lat >= 17.5:
        return 50.0
    if lat >= 15.0:
        return 34.0
    if lat >= 13.0:
        return 30.0
    if lat >= 11.0:
        return 24.0
    return 16.0


def _build_stations() -> list[dict[str, Any]]:
    """City anchors plus a seeded, jittered national grid of synthetic sensors.

    Seeded so station positions are stable across producer restarts (the demo
    upserts by station_id and accumulates per-station history).
    """
    rng = random.Random(20240617)
    stations: list[dict[str, Any]] = [dict(s) for s in CITY_STATIONS]

    step = 0.7
    idx = 0
    lat = THAILAND_BBOX["south"]
    while lat <= THAILAND_BBOX["north"]:
        lon = THAILAND_BBOX["west"]
        while lon <= THAILAND_BBOX["east"]:
            jlat = round(lat + rng.uniform(-0.22, 0.22), 4)
            jlon = round(lon + rng.uniform(-0.22, 0.22), 4)
            if _in_thailand(jlat, jlon):
                idx += 1
                stations.append(
                    {
                        "station_id": f"syn-{idx:03d}",
                        "station_name": f"Sensor {idx:03d}",
                        "lat": jlat,
                        "lon": jlon,
                        "base": round(_regional_base(jlat) + rng.uniform(-5.0, 5.0), 1),
                    }
                )
            lon += step
        lat += step
    return stations


SAMPLE_STATIONS = _build_stations()


def estimate_aqi(pm25: float) -> int:
    # Simplified indicator for demo only, not an official AQI conversion.
    return max(0, min(300, int(pm25 * 2.2)))


def build_sample_payload(sequence: int) -> dict[str, Any]:
    observed_at = datetime.now(timezone.utc).isoformat()
    readings = []
    for idx, station in enumerate(SAMPLE_STATIONS):
        wave = math.sin((sequence + idx) / 3.0) * 7
        noise = random.uniform(-2.5, 2.5)
        pm25 = round(max(4.0, station["base"] + wave + noise), 1)
        readings.append(
            {
                "station_id": station["station_id"],
                "station_name": station["station_name"],
                "source": "demo-synthetic",
                "lat": station["lat"],
                "lon": station["lon"],
                "pm25": pm25,
                "aqi": estimate_aqi(pm25),
                "observed_at": observed_at,
            }
        )
    return {
        "kind": "pm25_station_readings",
        "source": "demo-synthetic",
        "observed_at": observed_at,
        "readings": readings,
    }
