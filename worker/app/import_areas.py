"""Load area polygons from a GeoJSON file into PostGIS.

This replaces the hardcoded rectangle seeding for the local POC. The canonical
source file lives at ``data/sample/areas.geojson`` and is mounted into the worker
and producer containers at ``/data/areas.geojson`` (see docker-compose.yml).

Run standalone:

    python -m app.import_areas               # uses AREAS_GEOJSON / default path
    python -m app.import_areas path/to.geojson

Each GeoJSON feature must expose ``area_id``, ``area_name`` and ``area_type`` in
its ``properties`` and carry a Polygon or MultiPolygon geometry in EPSG:4326.
The ``areas.geom`` column is ``geometry(MultiPolygon, 4326)``, so every geometry
is normalized to MultiPolygon on insert (single polygons are wrapped). This lets
the demo drop in official province/district boundaries later — those are almost
always MultiPolygons — without changing the schema.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from .db import get_conn

DEFAULT_AREAS_GEOJSON = os.getenv("AREAS_GEOJSON", "/data/areas.geojson")


def load_features(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("type") != "FeatureCollection":
        raise ValueError(f"{path} is not a GeoJSON FeatureCollection")
    return data.get("features", [])


def import_areas(path: str | None = None) -> int:
    """Upsert every feature in the GeoJSON file into the areas table.

    Returns the number of areas imported. Geometry is repaired with
    ST_MakeValid, reduced to its polygonal parts with ST_CollectionExtract, and
    wrapped to MultiPolygon with ST_Multi so it always matches the column type.
    A single malformed feature is logged and skipped instead of aborting the
    whole load.
    """
    path = path or DEFAULT_AREAS_GEOJSON
    features = load_features(path)

    imported = 0
    with get_conn() as conn:
        for feature in features:
            props = feature.get("properties", {})
            area_id = props.get("area_id")
            geometry = feature.get("geometry")
            if not area_id or not geometry:
                print(f"skipping feature without area_id/geometry: {props}", flush=True)
                continue

            try:
                # Per-feature transaction so one bad geometry does not roll back
                # the areas already imported in this loop.
                with conn.transaction():
                    conn.execute(
                        """
                        INSERT INTO areas(area_id, area_name, area_type, geom)
                        VALUES (
                          %(area_id)s,
                          %(area_name)s,
                          %(area_type)s,
                          ST_Multi(
                            ST_CollectionExtract(
                              ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%(geojson)s), 4326)),
                              3
                            )
                          )
                        )
                        ON CONFLICT (area_id) DO UPDATE SET
                          area_name = EXCLUDED.area_name,
                          area_type = EXCLUDED.area_type,
                          geom = EXCLUDED.geom;
                        """,
                        {
                            "area_id": area_id,
                            "area_name": props.get("area_name", area_id),
                            "area_type": props.get("area_type", "demo_area"),
                            "geojson": json.dumps(geometry),
                        },
                    )
                imported += 1
            except Exception as exc:  # noqa: BLE001 - skip one bad feature, keep the rest.
                print(f"skipping area {area_id}: {exc}", flush=True)

    print(f"imported {imported}/{len(features)} areas from {path}", flush=True)
    return imported


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else None
    import_areas(path)


if __name__ == "__main__":
    main()
