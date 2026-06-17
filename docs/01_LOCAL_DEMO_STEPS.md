# 01 - Local Demo Steps

This is the first demo target. Do not start with Kubernetes yet.

## Goal

Show this working on one laptop:

```text
PM2.5 readings -> Redis Stream -> processor -> PostGIS -> FastAPI -> MapLibre
```

## Step 0 - Prerequisites

Install:

- Docker
- Docker Compose v2

Check:

```bash
docker --version
docker compose version
```

## Step 1 - Start the demo

From the project root:

```bash
docker compose up --build
```

Wait until logs show something like:

```text
producer queued demo-...
worker processed demo-...
api Application startup complete
```

## Step 2 - Open the app

Open:

```text
http://localhost:5173
```

Expected result:

- Map loads.
- Demo PM2.5 areas appear as colored polygons.
- Station dots appear.
- Sidebar status shows API, DB, Redis healthy.

## Step 3 - Interact with the map

Try:

- Click an area polygon.
- Click a station dot.
- Toggle station layer.
- Click Refresh now.
- Wait 20 seconds and refresh again. PM2.5 values should change.

## Step 4 - Inspect the API

Open:

```text
http://localhost:8000/docs
```

Useful endpoints:

```text
GET /health
GET /pm25/latest
GET /pm25/stations/latest
GET /jobs/status
GET /areas
```

## Step 5 - Watch logs

```bash
docker compose logs -f producer worker api
```

Expected flow:

```text
producer -> queued demo job
worker -> consumed Redis message
worker -> inserted station latest/history
worker -> spatial joined station point to area polygon
worker -> updated area latest/history
frontend -> refreshed GeoJSON from API
```

## Step 6 - Reset everything

```bash
docker compose down -v
```

Then start again:

```bash
docker compose up --build
```

## Step 7 - First demo script

Use this explanation when presenting:

1. The producer simulates PM2.5 station readings.
2. Each batch goes into Redis Stream as a job.
3. The processor consumes jobs and writes station data to PostGIS.
4. PostGIS does the spatial relation: station point is inside which area polygon.
5. The processor aggregates PM2.5 per area.
6. FastAPI returns GeoJSON.
7. MapLibre renders an interactive map.

## What is intentionally simplified

- The area polygons are sample rectangles, not official boundaries.
- The PM2.5 values are synthetic.
- PostGIS does the spatial join for local POC.
- Apache Sedona will be added after the local flow works.
- Kubernetes/KEDA/Kueue will be added after the app flow works.
