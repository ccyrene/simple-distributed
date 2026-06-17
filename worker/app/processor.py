import json
import time
from datetime import datetime, timezone
from typing import Any

import redis
from psycopg.types.json import Jsonb

from .config import CONSUMER_GROUP, CONSUMER_NAME, PM25_STREAM, REDIS_URL
from .db import get_conn
from .risk import risk_level
from .schema import seed_sample_areas


def ensure_group(r: redis.Redis) -> None:
    try:
        r.xgroup_create(PM25_STREAM, CONSUMER_GROUP, id="0", mkstream=True)
        print(f"created consumer group {CONSUMER_GROUP}", flush=True)
    except redis.exceptions.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def record_job(job_id: str, source: str, payload: dict[str, Any], status: str, error: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO jobs(job_id, source, status, payload, error, processed_at)
            VALUES (%s, %s, %s, %s, %s, CASE WHEN %s IN ('done','failed') THEN now() ELSE NULL END)
            ON CONFLICT (job_id) DO UPDATE SET
              status = EXCLUDED.status,
              payload = EXCLUDED.payload,
              error = EXCLUDED.error,
              processed_at = EXCLUDED.processed_at;
            """,
            (job_id, source, status, Jsonb(payload), error, status),
        )
        conn.commit()


def process_payload(job_id: str, payload: dict[str, Any]) -> None:
    readings = payload.get("readings", [])
    if not readings:
        raise ValueError("payload.readings is empty")

    observed_at = payload.get("observed_at") or datetime.now(timezone.utc).isoformat()

    with get_conn() as conn:
        # Store station latest + history.
        for reading in readings:
            conn.execute(
                """
                INSERT INTO pm25_station_latest(
                  station_id, station_name, source, pm25, aqi, observed_at, processed_at, geom
                )
                VALUES (
                  %(station_id)s,
                  %(station_name)s,
                  %(source)s,
                  %(pm25)s,
                  %(aqi)s,
                  %(observed_at)s,
                  now(),
                  ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)
                )
                ON CONFLICT (station_id) DO UPDATE SET
                  station_name = EXCLUDED.station_name,
                  source = EXCLUDED.source,
                  pm25 = EXCLUDED.pm25,
                  aqi = EXCLUDED.aqi,
                  observed_at = EXCLUDED.observed_at,
                  processed_at = EXCLUDED.processed_at,
                  geom = EXCLUDED.geom;
                """,
                reading,
            )
            conn.execute(
                """
                INSERT INTO pm25_station_history(
                  station_id, station_name, source, pm25, aqi, observed_at, processed_at, geom
                )
                VALUES (
                  %(station_id)s,
                  %(station_name)s,
                  %(source)s,
                  %(pm25)s,
                  %(aqi)s,
                  %(observed_at)s,
                  now(),
                  ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)
                );
                """,
                reading,
            )

        # Aggregate latest station readings by containing area polygon.
        aggregate_rows = conn.execute(
            """
            SELECT
              a.area_id,
              AVG(s.pm25)::float AS pm25_avg,
              COUNT(*)::int AS station_count,
              MAX(s.observed_at) AS observed_at
            FROM areas a
            JOIN pm25_station_latest s
              ON ST_Contains(a.geom, s.geom)
            GROUP BY a.area_id;
            """
        ).fetchall()

        for row in aggregate_rows:
            pm25_avg = round(float(row["pm25_avg"]), 1)
            level = risk_level(pm25_avg)
            conn.execute(
                """
                INSERT INTO pm25_area_latest(area_id, pm25_avg, station_count, risk_level, observed_at, processed_at)
                VALUES (%s, %s, %s, %s, %s, now())
                ON CONFLICT (area_id) DO UPDATE SET
                  pm25_avg = EXCLUDED.pm25_avg,
                  station_count = EXCLUDED.station_count,
                  risk_level = EXCLUDED.risk_level,
                  observed_at = EXCLUDED.observed_at,
                  processed_at = EXCLUDED.processed_at;
                """,
                (row["area_id"], pm25_avg, row["station_count"], level, row["observed_at"]),
            )
            conn.execute(
                """
                INSERT INTO pm25_area_history(area_id, pm25_avg, station_count, risk_level, observed_at, processed_at)
                VALUES (%s, %s, %s, %s, %s, now())
                ON CONFLICT (area_id, observed_at) DO UPDATE SET
                  pm25_avg = EXCLUDED.pm25_avg,
                  station_count = EXCLUDED.station_count,
                  risk_level = EXCLUDED.risk_level,
                  processed_at = EXCLUDED.processed_at;
                """,
                (row["area_id"], pm25_avg, row["station_count"], level, observed_at),
            )

        conn.commit()
    print(f"processed {job_id}: {len(readings)} readings, {len(aggregate_rows)} area aggregates", flush=True)


def main() -> None:
    seed_sample_areas()
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    ensure_group(r)
    print(f"processor listening on stream={PM25_STREAM} group={CONSUMER_GROUP}", flush=True)

    while True:
        messages = r.xreadgroup(
            groupname=CONSUMER_GROUP,
            consumername=CONSUMER_NAME,
            streams={PM25_STREAM: ">"},
            count=5,
            block=5000,
        )
        if not messages:
            continue

        for _, entries in messages:
            for message_id, fields in entries:
                job_id = fields.get("job_id", message_id)
                source = fields.get("source", "unknown")
                try:
                    payload = json.loads(fields.get("payload", "{}"))
                    record_job(job_id, source, payload, "running")
                    process_payload(job_id, payload)
                    record_job(job_id, source, payload, "done")
                    r.xack(PM25_STREAM, CONSUMER_GROUP, message_id)
                except Exception as exc:  # noqa: BLE001 - POC worker logs and continues.
                    print(f"failed {job_id}: {exc}", flush=True)
                    record_job(job_id, source, {"raw": fields}, "failed", error=str(exc))
                    r.xack(PM25_STREAM, CONSUMER_GROUP, message_id)
                time.sleep(0.1)


if __name__ == "__main__":
    main()
