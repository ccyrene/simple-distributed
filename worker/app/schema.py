import os

from .db import get_conn

AREAS_GEOJSON = os.getenv("AREAS_GEOJSON", "/data/areas.geojson")

SAMPLE_AREAS = [
    {
        "area_id": "bangkok",
        "area_name": "Bangkok",
        "area_type": "demo_area",
        "bbox": [100.35, 13.55, 100.85, 13.95],
    },
    {
        "area_id": "chiang_mai",
        "area_name": "Chiang Mai",
        "area_type": "demo_area",
        "bbox": [98.65, 18.55, 99.25, 19.15],
    },
    {
        "area_id": "chiang_rai",
        "area_name": "Chiang Rai",
        "area_type": "demo_area",
        "bbox": [99.45, 19.65, 100.25, 20.35],
    },
    {
        "area_id": "lampang",
        "area_name": "Lampang",
        "area_type": "demo_area",
        "bbox": [99.25, 18.05, 100.05, 18.75],
    },
    {
        "area_id": "khon_kaen",
        "area_name": "Khon Kaen",
        "area_type": "demo_area",
        "bbox": [102.35, 16.10, 103.15, 16.85],
    },
    {
        "area_id": "chon_buri",
        "area_name": "Chon Buri",
        "area_type": "demo_area",
        "bbox": [100.75, 12.75, 101.45, 13.45],
    },
    {
        "area_id": "songkhla",
        "area_name": "Songkhla",
        "area_type": "demo_area",
        "bbox": [100.25, 6.75, 101.05, 7.35],
    },
    {
        "area_id": "phuket",
        "area_name": "Phuket",
        "area_type": "demo_area",
        "bbox": [98.20, 7.75, 98.55, 8.20],
    },
]


def create_schema() -> None:
    with get_conn() as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS areas (
              area_id TEXT PRIMARY KEY,
              area_name TEXT NOT NULL,
              area_type TEXT NOT NULL,
              geom geometry(MultiPolygon, 4326) NOT NULL
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_areas_geom ON areas USING GIST (geom);")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pm25_station_latest (
              station_id TEXT PRIMARY KEY,
              station_name TEXT NOT NULL,
              source TEXT NOT NULL,
              pm25 NUMERIC NOT NULL,
              aqi INTEGER,
              observed_at TIMESTAMPTZ NOT NULL,
              processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
              geom geometry(Point, 4326) NOT NULL
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_station_latest_geom ON pm25_station_latest USING GIST (geom);")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pm25_station_history (
              id BIGSERIAL PRIMARY KEY,
              station_id TEXT NOT NULL,
              station_name TEXT NOT NULL,
              source TEXT NOT NULL,
              pm25 NUMERIC NOT NULL,
              aqi INTEGER,
              observed_at TIMESTAMPTZ NOT NULL,
              processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
              geom geometry(Point, 4326) NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pm25_area_latest (
              area_id TEXT PRIMARY KEY REFERENCES areas(area_id),
              pm25_avg NUMERIC NOT NULL,
              station_count INTEGER NOT NULL,
              risk_level TEXT NOT NULL,
              observed_at TIMESTAMPTZ NOT NULL,
              processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pm25_area_history (
              id BIGSERIAL PRIMARY KEY,
              area_id TEXT NOT NULL REFERENCES areas(area_id),
              pm25_avg NUMERIC NOT NULL,
              station_count INTEGER NOT NULL,
              risk_level TEXT NOT NULL,
              observed_at TIMESTAMPTZ NOT NULL,
              processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
              UNIQUE(area_id, observed_at)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
              job_id TEXT PRIMARY KEY,
              source TEXT NOT NULL,
              status TEXT NOT NULL,
              payload JSONB NOT NULL,
              error TEXT,
              created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
              processed_at TIMESTAMPTZ
            );
            """
        )
        conn.commit()


def seed_rectangles() -> None:
    """Fallback seeder using the original simplified rectangles."""
    with get_conn() as conn:
        for item in SAMPLE_AREAS:
            minx, miny, maxx, maxy = item["bbox"]
            conn.execute(
                """
                INSERT INTO areas(area_id, area_name, area_type, geom)
                VALUES (
                  %(area_id)s,
                  %(area_name)s,
                  %(area_type)s,
                  ST_Multi(ST_MakeEnvelope(%(minx)s, %(miny)s, %(maxx)s, %(maxy)s, 4326))
                )
                ON CONFLICT (area_id) DO UPDATE SET
                  area_name = EXCLUDED.area_name,
                  area_type = EXCLUDED.area_type,
                  geom = EXCLUDED.geom;
                """,
                {
                    "area_id": item["area_id"],
                    "area_name": item["area_name"],
                    "area_type": item["area_type"],
                    "minx": minx,
                    "miny": miny,
                    "maxx": maxx,
                    "maxy": maxy,
                },
            )
        conn.commit()


def seed_sample_areas() -> None:
    """Create the schema, then load area polygons.

    Prefers the GeoJSON file (province-shaped polygons) when present; if it is
    missing or fails to load, falls back to the simplified rectangles so the
    demo always has area geometry.
    """
    create_schema()

    # Missing file is an expected dev setup (no geojson mounted) -> rectangles.
    if not os.path.exists(AREAS_GEOJSON):
        print(f"AREAS_GEOJSON not found at {AREAS_GEOJSON}; seeding rectangles", flush=True)
        seed_rectangles()
        return

    # File present but failing to import is a real misconfiguration: make it loud
    # (full traceback) instead of silently shipping rectangles, but still fall
    # back so the demo keeps running.
    try:
        from .import_areas import import_areas

        imported = import_areas(AREAS_GEOJSON)
        if imported == 0:
            raise RuntimeError(f"no areas imported from {AREAS_GEOJSON}")
        return
    except Exception:  # noqa: BLE001 - never let seeding break the demo.
        import traceback

        print(
            f"!!! AREAS GEOJSON IMPORT FAILED ({AREAS_GEOJSON}) — FALLING BACK TO RECTANGLES !!!",
            flush=True,
        )
        traceback.print_exc()

    seed_rectangles()
