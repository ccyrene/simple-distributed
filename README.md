# PM2.5 Geo Spare-Capacity POC

Local-first proof of concept for a PM2.5 geospatial processing app.

This repository is intentionally split into two stages:

1. **POC 1: Local app demo** - runs on one laptop with Docker Compose.
2. **POC 2: Kubernetes spare-capacity demo** - later migration path to KEDA + Kueue + PriorityClass.

The first goal is to make the app demo work:

```text
PM2.5 readings -> queue -> geo processor -> PostGIS -> FastAPI -> MapLibre
```

## What you can demo immediately

- A PM2.5 map with polygon areas.
- Auto-generated PM2.5 station readings.
- Queue-based processing using Redis Stream.
- Spatial join in PostGIS: station point -> containing area polygon.
- Latest PM2.5 area summary stored in PostGIS.
- FastAPI serving GeoJSON.
- MapLibre interactive frontend: click, hover, refresh.

## Quick start

Requirements:

- Docker
- Docker Compose v2

Run:

```bash
docker compose up --build
```

Open:

- Frontend: http://localhost:5173
- API docs: http://localhost:8000/docs
- API health: http://localhost:8000/health

The demo producer emits synthetic PM2.5 station readings every 20 seconds. The processor consumes jobs from Redis and writes latest + historical values to PostGIS.

## Services

| Service | Port | Purpose |
|---|---:|---|
| frontend | 5173 | MapLibre web app |
| api | 8000 | FastAPI GeoJSON API |
| db | 5432 | PostGIS database |
| redis | 6379 | Redis Stream job queue |
| worker | internal | consumes PM2.5 jobs |
| producer | internal | emits demo PM2.5 jobs |

## Project layout

```text
backend/       FastAPI API
worker/        Collector / producer / processor / DB bootstrap
frontend/      MapLibre web app
docs/          Architecture and implementation plan
k8s/           Placeholder for next phase Kubernetes manifests
infra/         Notes for local and future infra
scripts/       Helper scripts
data/sample/   Sample/static data notes
```

## Important docs

Read these in order:

1. `docs/01_LOCAL_DEMO_STEPS.md`
2. `docs/02_APP_FLOW.md`
3. `docs/03_DATA_MODEL.md`
4. `docs/04_CLAUDE_IMPLEMENTATION_PLAN.md`
5. `docs/05_K8S_NEXT_PHASE.md`

## Data source direction

For the real data stage, use GISTDA PM2.5 as the primary Thailand PM2.5 source and Air4Thai as an optional station layer.

The local demo does not depend on external APIs so that the first demo is reliable.

## Current limitations

- The demo uses simplified sample area polygons, not official Thai administrative boundaries.
- The default producer generates synthetic PM2.5 readings.
- The local demo uses PostGIS for spatial join, not Apache Sedona yet.
- Sedona, KEDA, Kueue, and Kubernetes are planned for later phases.
