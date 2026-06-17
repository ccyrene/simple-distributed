import json
import os
from datetime import datetime, timezone
from typing import Any

import redis
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from . import interp
from .db import get_conn

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
PM25_STREAM = os.getenv("PM25_STREAM", "pm25_jobs")

app = FastAPI(
    title="PM2.5 Geo Spare-Capacity POC API",
    version="0.1.0",
    description="FastAPI layer serving PostGIS data to MapLibre.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def feature_collection(features: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": features}


@app.get("/health")
def health() -> dict[str, Any]:
    with get_conn() as conn:
        db_ok = conn.execute("SELECT 1 AS ok").fetchone()["ok"] == 1
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    redis_ok = r.ping()
    return {
        "status": "ok" if db_ok and redis_ok else "degraded",
        "db": db_ok,
        "redis": redis_ok,
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/pm25/latest")
def pm25_latest() -> dict[str, Any]:
    sql = """
    SELECT
      a.area_id,
      a.area_name,
      a.area_type,
      COALESCE(l.pm25_avg, 0) AS pm25_avg,
      COALESCE(l.station_count, 0) AS station_count,
      COALESCE(l.risk_level, 'no-data') AS risk_level,
      l.observed_at,
      l.processed_at,
      ST_AsGeoJSON(a.geom)::json AS geometry
    FROM areas a
    LEFT JOIN pm25_area_latest l ON l.area_id = a.area_id
    ORDER BY a.area_name;
    """
    with get_conn() as conn:
        rows = conn.execute(sql).fetchall()

    features = []
    for row in rows:
        features.append(
            {
                "type": "Feature",
                "geometry": row["geometry"],
                "properties": {
                    "area_id": row["area_id"],
                    "area_name": row["area_name"],
                    "area_type": row["area_type"],
                    "pm25_avg": float(row["pm25_avg"] or 0),
                    "station_count": int(row["station_count"] or 0),
                    "risk_level": row["risk_level"],
                    "observed_at": row["observed_at"].isoformat() if row["observed_at"] else None,
                    "processed_at": row["processed_at"].isoformat() if row["processed_at"] else None,
                },
            }
        )
    return feature_collection(features)


@app.get("/pm25/stations/latest")
def stations_latest() -> dict[str, Any]:
    sql = """
    SELECT
      station_id,
      station_name,
      source,
      pm25,
      aqi,
      observed_at,
      processed_at,
      ST_AsGeoJSON(geom)::json AS geometry
    FROM pm25_station_latest
    ORDER BY station_name;
    """
    with get_conn() as conn:
        rows = conn.execute(sql).fetchall()

    features = []
    for row in rows:
        features.append(
            {
                "type": "Feature",
                "geometry": row["geometry"],
                "properties": {
                    "station_id": row["station_id"],
                    "station_name": row["station_name"],
                    "source": row["source"],
                    "pm25": float(row["pm25"]),
                    "aqi": int(row["aqi"] or 0),
                    "observed_at": row["observed_at"].isoformat() if row["observed_at"] else None,
                    "processed_at": row["processed_at"].isoformat() if row["processed_at"] else None,
                },
            }
        )
    return feature_collection(features)


def _fetch_stations() -> list[dict[str, Any]]:
    """All latest station readings as plain {lon, lat, pm25, ...} dicts for IDW."""
    sql = """
    SELECT station_id, station_name, pm25, ST_X(geom) AS lon, ST_Y(geom) AS lat
    FROM pm25_station_latest;
    """
    with get_conn() as conn:
        rows = conn.execute(sql).fetchall()
    return [
        {
            "station_id": r["station_id"],
            "station_name": r["station_name"],
            "pm25": float(r["pm25"]),
            "lon": float(r["lon"]),
            "lat": float(r["lat"]),
        }
        for r in rows
    ]


@app.get("/pm25/surface/meta")
def surface_meta() -> dict[str, Any]:
    """Bounds + sizing for the interpolated surface image, for the frontend."""
    return {
        "bbox": interp.BBOX,
        "width": interp.GRID_W,
        "height": interp.GRID_H,
        "station_count": len(_fetch_stations()),
    }


@app.get("/pm25/surface.png")
def surface_png() -> Response:
    """Interpolated PM2.5 field as a PNG raster overlay (IDW)."""
    png = interp.render_surface_png(_fetch_stations())
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/pm25/at")
def pm25_at(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
) -> dict[str, Any]:
    """Interpolated PM2.5 at any point (click-anywhere), plus the nearest station."""
    result = interp.interpolate_point(_fetch_stations(), lat, lon)
    return {"lat": lat, "lon": lon, **result}


@app.get("/pm25/stations/history")
def station_history(
    station_id: str = Query(..., description="Station ID"),
    limit: int = 24,
) -> dict[str, Any]:
    sql = """
    SELECT station_id, station_name, pm25, observed_at, processed_at
    FROM pm25_station_history
    WHERE station_id = %s
    ORDER BY observed_at DESC
    LIMIT %s;
    """
    with get_conn() as conn:
        rows = conn.execute(sql, (station_id, limit)).fetchall()
    return {
        "station_id": station_id,
        "station_name": rows[0]["station_name"] if rows else station_id,
        "items": [
            {
                "observed_at": r["observed_at"].isoformat(),
                "pm25": float(r["pm25"]),
                "processed_at": r["processed_at"].isoformat() if r["processed_at"] else None,
            }
            for r in rows
        ],
    }


@app.get("/pm25/history")
def pm25_history(area_id: str = Query(..., description="Area ID"), limit: int = 24) -> dict[str, Any]:
    sql = """
    SELECT area_id, observed_at, pm25_avg, station_count, risk_level, processed_at
    FROM pm25_area_history
    WHERE area_id = %s
    ORDER BY observed_at DESC
    LIMIT %s;
    """
    with get_conn() as conn:
        rows = conn.execute(sql, (area_id, limit)).fetchall()
    return {
        "area_id": area_id,
        "items": [
            {
                "observed_at": r["observed_at"].isoformat(),
                "pm25_avg": float(r["pm25_avg"]),
                "station_count": int(r["station_count"]),
                "risk_level": r["risk_level"],
                "processed_at": r["processed_at"].isoformat(),
            }
            for r in rows
        ],
    }


@app.get("/jobs/status")
def jobs_status() -> dict[str, Any]:
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    stream_len = r.xlen(PM25_STREAM)

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT status, COUNT(*) AS total
            FROM jobs
            GROUP BY status
            ORDER BY status;
            """
        ).fetchall()
        latest = conn.execute(
            """
            SELECT job_id, source, status, created_at, processed_at
            FROM jobs
            ORDER BY created_at DESC
            LIMIT 10;
            """
        ).fetchall()

    return {
        "stream": PM25_STREAM,
        "stream_length": stream_len,
        "job_counts": {r["status"]: int(r["total"]) for r in rows},
        "latest_jobs": [
            {
                "job_id": r["job_id"],
                "source": r["source"],
                "status": r["status"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "processed_at": r["processed_at"].isoformat() if r["processed_at"] else None,
            }
            for r in latest
        ],
    }


@app.post("/jobs/sample")
def enqueue_sample_job() -> dict[str, Any]:
    payload = {
        "requested_by": "api",
        "note": "Manual sample job. Producer service normally emits these automatically.",
    }
    job_id = f"manual-{int(datetime.now(timezone.utc).timestamp())}"
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    r.xadd(PM25_STREAM, {"job_id": job_id, "source": "manual", "payload": json.dumps(payload)})
    return {"status": "queued", "job_id": job_id, "stream": PM25_STREAM}


@app.get("/areas")
def areas() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT area_id, area_name, area_type FROM areas ORDER BY area_name;"
        ).fetchall()
    return [dict(r) for r in rows]
