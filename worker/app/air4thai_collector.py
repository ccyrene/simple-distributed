"""Optional collector skeleton for Air4Thai.

This file is intentionally not used by the default demo because external APIs can
change or be unavailable during a presentation. Use it as the starting point for
real data integration.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import redis
import requests

from .config import PM25_STREAM, REDIS_URL

AIR4THAI_URL = "http://air4thai.pcd.go.th/services/getNewAQI_JSON.php"


def fetch_air4thai(timeout: int = 20) -> dict[str, Any]:
    response = requests.get(AIR4THAI_URL, timeout=timeout)
    response.raise_for_status()
    return response.json()


def normalize_air4thai(raw: dict[str, Any]) -> dict[str, Any]:
    readings: list[dict[str, Any]] = []
    observed_at = datetime.now(timezone.utc).isoformat()

    for station in raw.get("stations", []):
        air_quality = station.get("AQILast", {})
        pm25_value = None
        for item in air_quality.get("Pollutant", []):
            if str(item.get("name", "")).lower() in {"pm2.5", "pm25"}:
                pm25_value = item.get("value")
                break
        if pm25_value in {None, "", "-"}:
            continue

        try:
            pm25 = float(pm25_value)
            lat = float(station.get("lat"))
            lon = float(station.get("long"))
        except (TypeError, ValueError):
            continue

        readings.append(
            {
                "station_id": str(station.get("stationID") or station.get("stationId")),
                "station_name": station.get("nameTH") or station.get("nameEN") or "Air4Thai station",
                "source": "air4thai",
                "lat": lat,
                "lon": lon,
                "pm25": pm25,
                "aqi": int(air_quality.get("AQI", {}).get("aqi", 0) or 0),
                "observed_at": observed_at,
            }
        )

    return {
        "kind": "pm25_station_readings",
        "source": "air4thai",
        "observed_at": observed_at,
        "readings": readings,
    }


def enqueue_air4thai() -> str:
    payload = normalize_air4thai(fetch_air4thai())
    job_id = f"air4thai-{int(datetime.now(timezone.utc).timestamp())}"
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    r.xadd(PM25_STREAM, {"job_id": job_id, "source": "air4thai", "payload": json.dumps(payload, ensure_ascii=False)})
    return job_id


if __name__ == "__main__":
    print(enqueue_air4thai())
