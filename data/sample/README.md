# Sample Data

## areas.geojson (active)

`areas.geojson` holds the demo area polygons. As of Phase 1 Task 1.3 the `areas`
table is loaded from this file, not from hardcoded rectangles.

- Each feature carries `area_id`, `area_name`, `area_type` in `properties` and a
  `Polygon` geometry in EPSG:4326 (lon, lat order).
- The polygons are simplified, hand-authored province-like shapes — **not**
  official administrative boundaries. Each is designed to contain the synthetic
  demo station points defined in `worker/app/sample_data.py`.

### How it is loaded

- `docker-compose.yml` mounts `./data/sample` into the worker and producer
  containers at `/data` and sets `AREAS_GEOJSON=/data/areas.geojson`.
- `worker/app/import_areas.py` upserts every feature into PostGIS using
  `ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(...), 4326))`.
- `worker/app/schema.py::seed_sample_areas()` prefers this file and only falls
  back to the legacy rectangles (`seed_rectangles()`) if the file is missing or
  fails to load, so the demo always has area geometry.

Load manually inside the worker/producer container:

```bash
python -m app.import_areas               # uses AREAS_GEOJSON / default path
python -m app.import_areas /data/areas.geojson
```

## Next improvements

1. Replace the hand-authored shapes with official Thailand province or district
   boundaries (confirm the license is acceptable).
2. Keep geometry simplified for browser performance.
3. Do not commit very large raw boundary files to this starter repo unless needed.
