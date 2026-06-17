# 05 - Kubernetes Next Phase

Do this only after the local Docker Compose app demo works.

## Why not start with Kubernetes

The final target is spare-capacity processing on Kubernetes, but the first risk is app flow:

```text
PM2.5 -> geo processing -> database -> map
```

Kubernetes adds operational complexity. Add it after the data and UI flow is working.

## Target Kubernetes flow

```text
Redis/Kafka queue
        |
        v
KEDA ScaledJob
        |
        v
Kueue admission control
        |
        v
Low-priority processor job
        |
        v
PostGIS + Map API
```

## Core Kubernetes objects

### Namespace

```text
geo-spare
```

Keeps demo workloads separate.

### PriorityClass

```text
geo-spare-low
```

Geo jobs should be lower priority than production workloads.

### ResourceQuota

Limit total resource use for the geo namespace.

Example idea:

```text
requests.cpu <= 4
requests.memory <= 8Gi
pods <= 20
```

### KEDA ScaledJob

Watches Redis backlog and creates processor jobs.

### Kueue

Controls whether processor jobs are admitted based on quota and available capacity.

### Simulated production workload

A simple CPU/memory load deployment used to show that geo jobs wait or back off.

## Migration strategy from Docker Compose

| Docker Compose service | Kubernetes equivalent |
|---|---|
| db | StatefulSet or external PostGIS |
| redis | Deployment/StatefulSet or managed Redis |
| api | Deployment + Service |
| frontend | Deployment + Service/Ingress |
| worker | Kubernetes Job |
| producer | CronJob or Deployment |

## What to demo in Kubernetes

1. Queue jobs appear.
2. KEDA creates processor jobs.
3. Kueue admits jobs only when resource policy allows.
4. Production workload starts consuming resources.
5. Geo jobs wait or pause.
6. Production continues to run.
7. When production load stops, geo jobs resume.
