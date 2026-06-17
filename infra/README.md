# Infra Notes

## Local POC

Use Docker Compose.

```bash
docker compose up --build
```

## Later local Kubernetes POC

Recommended tools:

- kind
- k3d
- minikube

Start with kind or k3d because they run Kubernetes nodes as Docker containers and are easy to reset.

## Later production direction

- Existing Kubernetes cluster
- Kueue for job admission
- KEDA for event-driven job scaling
- PriorityClass and ResourceQuota for production protection
- Spark Operator + Apache Sedona for distributed processing
- PostGIS for map serving
- Prometheus/Grafana for observability
