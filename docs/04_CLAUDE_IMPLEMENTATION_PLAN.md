# 04 - Claude Implementation Plan

This file is intended as a handoff prompt and task list for Claude or another coding agent.

## Current POC status

The repository is a runnable local-first starter project.

Expected local demo:

```bash
docker compose up --build
```

Then open:

```text
http://localhost:5173
```

## Implementation principles

1. Keep the first demo boring and reliable.
2. Do not add Kubernetes until the app flow works locally.
3. Do not depend on external PM2.5 APIs for the first demo.
4. Make each phase demoable.
5. Keep interfaces stable: queue payload, PostGIS tables, FastAPI response format.

## Phase 1 - Make local demo solid

### Task 1.1 - Validate Docker Compose

Run:

```bash
docker compose up --build
```

Fix any startup issues.

Acceptance criteria:

- frontend loads at `http://localhost:5173`
- API docs load at `http://localhost:8000/docs`
- `/health` returns ok
- map shows area polygons and station points
- producer emits jobs every 20 seconds
- worker processes jobs

### Task 1.2 - Improve frontend UX

Add:

- Loading state
- API error state
- Last refreshed time
- Job status panel using `/jobs/status`
- Simple time-series chart for selected area using `/pm25/history`

Acceptance criteria:

- User can click an area and see latest PM2.5.
- User can see recent trend for that area.
- User can see job counts.

### Task 1.3 - Improve sample polygons

Replace rectangular demo polygons with better simplified GeoJSON.

Options:

- Use official Thailand province/district boundary if license is acceptable.
- Store boundary in `data/sample/areas.geojson`.
- Add import script to load GeoJSON into PostGIS.

Acceptance criteria:

- Map looks like actual Thailand areas.
- `areas` table is loaded from a file, not hardcoded rectangles.

## Phase 2 - Real PM2.5 data integration

### Task 2.1 - Add GISTDA collector

Create:

```text
worker/app/gistda_collector.py
```

Responsibilities:

- Fetch latest PM2.5 data.
- Normalize to internal payload.
- Put payload into Redis Stream.
- If API fails, do not crash the whole demo.

Acceptance criteria:

- Run collector manually.
- It enqueues a job.
- Worker processes it.

### Task 2.2 - Add Air4Thai collector

The current `air4thai_collector.py` is only a skeleton.

Improve it by checking the current API shape and normalizing reliably.

Acceptance criteria:

- Station points appear on map.
- Processor assigns points to containing area.

### Task 2.3 - Add collector mode switch

Add environment variable:

```text
DATA_MODE=synthetic|air4thai|gistda
```

Acceptance criteria:

- Default remains synthetic.
- Real-data modes are optional.
- Demo does not fail if real data is unavailable.

## Phase 3 - Sedona local processing

Add an optional Sedona processor path.

Target:

```text
worker/app/sedona_processor.py
```

Use Sedona local Spark mode to perform point-in-polygon aggregation.

Acceptance criteria:

- Same output tables as PostGIS processor.
- Can switch processor by env var:

```text
PROCESSOR_MODE=postgis|sedona-local
```

Note:

Do not remove PostGIS processor. Keep it as the reliable baseline.

## Phase 4 - Local Kubernetes POC

Use either `kind` or `k3d`.

Add manifests for:

- Namespace: `geo-spare`
- PriorityClass: `geo-spare-low`
- ResourceQuota
- Redis
- PostGIS
- API
- Frontend
- Processor job

Acceptance criteria:

- App runs in local Kubernetes.
- Low-priority processor can be deployed.

## Phase 5 - KEDA + Kueue POC

Add:

- KEDA ScaledJob watching Redis backlog.
- Kueue LocalQueue and ClusterQueue.
- Processor as Kubernetes Job.
- Simulated production workload.

Demo scenario:

1. Queue has jobs.
2. KEDA creates processor jobs.
3. Kueue admits only what quota allows.
4. Production workload consumes resources.
5. Geo jobs wait or are preempted.
6. When resources free up, geo jobs resume.

Acceptance criteria:

- Can show queue backlog.
- Can show admitted/waiting jobs.
- Can show production workload remains protected.

## Suggested first prompt to Claude

```text
You are implementing a local-first PM2.5 geospatial POC. Start by running the existing Docker Compose demo. Fix any bugs that prevent the demo from running. Do not add Kubernetes yet. The acceptance criteria are: frontend at localhost:5173 loads MapLibre, API at localhost:8000/docs works, synthetic PM2.5 jobs are produced and processed, PostGIS stores area summaries, and the map updates with PM2.5 colors and popups.
```
