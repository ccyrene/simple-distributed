# 02 - App Flow

## Main flow

```text
Producer or Collector
        |
        v
Redis Stream: pm25_jobs
        |
        v
Processor
        |
        v
PostGIS
        |
        v
FastAPI
        |
        v
MapLibre Frontend
```

## Component responsibilities

### Producer

For POC 1, the producer creates synthetic PM2.5 station readings every 20 seconds.

Later, replace or extend it with:

- GISTDA PM2.5 collector
- Air4Thai station collector

### Redis Stream

Redis Stream is the local job queue.

Every PM2.5 batch becomes one message:

```json
{
  "job_id": "demo-...",
  "source": "demo-synthetic",
  "payload": "{...}"
}
```

### Processor

The processor:

1. Reads from Redis Stream.
2. Inserts latest station readings into PostGIS.
3. Inserts station history into PostGIS.
4. Uses PostGIS spatial join to match station points to area polygons.
5. Aggregates PM2.5 by area.
6. Updates area latest and history tables.
7. Marks the job as done.

### PostGIS

PostGIS stores:

- Sample area polygons.
- Latest station readings.
- Station history.
- Latest area summary.
- Area history.
- Job status.

### FastAPI

FastAPI exposes:

- Area GeoJSON.
- Station GeoJSON.
- Job status.
- Health check.

### MapLibre

MapLibre displays:

- Area fill color by PM2.5 risk level.
- Station points.
- Popups on click.
- Sidebar metrics.

## Local POC vs future cluster flow

Local POC:

```text
Redis -> local processor -> PostGIS
```

Cluster POC:

```text
Redis/Kafka -> KEDA -> Kueue -> Spark/Sedona job -> PostGIS
```

## Why use PostGIS first

PostGIS keeps the first demo simple.

For the first demo, the most important thing is to prove:

```text
PM2.5 data can become an interactive geospatial map.
```

Sedona comes later when the processing workload is large enough to justify distributed compute.
