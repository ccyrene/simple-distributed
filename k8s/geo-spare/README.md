# geo-spare — local spare-capacity demo (Phase 4/5)

Demonstrates the project's thesis on a **single machine** using k3d: low-priority,
elastic, preemptible geo processing that rides the *spare capacity* of a cluster
and never harms production.

Shows all three Phase 5 behaviors:
- **KEDA** scales the geo processor `0 → N → 0` from the Redis queue length.
- **PriorityClass** lets a high-priority production burst **preempt** geo pods
  (geo pods are `preemptionPolicy: Never` — they only use spare capacity, never preempt anyone).
- **Kueue** admits geo batch Jobs only up to a **quota** (governance), suspending the rest
  even when the node still has free CPU.

## Prerequisites

```bash
# kubectl + k3d (no helm needed)
curl -sL "https://dl.k8s.io/release/$(curl -sL https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl" -o ~/.local/bin/kubectl && chmod +x ~/.local/bin/kubectl
curl -sL "https://github.com/k3d-io/k3d/releases/download/v5.7.5/k3d-linux-amd64" -o ~/.local/bin/k3d && chmod +x ~/.local/bin/k3d
export PATH=$HOME/.local/bin:$PATH
```

## Set up

```bash
k3d cluster create geo-spare --servers 1 --agents 0 --no-lb \
  --k3s-arg "--disable=traefik@server:0" --k3s-arg "--disable=metrics-server@server:0"

kubectl apply -f base.yaml
kubectl -n geo-spare rollout status deploy/redis

# KEDA (single manifest)
kubectl apply --server-side -f https://github.com/kedacore/keda/releases/download/v2.16.1/keda-2.16.1.yaml
kubectl -n keda rollout status deploy/keda-operator
kubectl apply -f scaledobject.yaml

# Kueue (single manifest) — admission control / quota
kubectl apply --server-side -f https://github.com/kubernetes-sigs/kueue/releases/download/v0.10.1/manifests.yaml
kubectl -n kueue-system rollout status deploy/kueue-controller-manager
kubectl apply -f kueue.yaml          # ResourceFlavor + ClusterQueue (6 CPU quota) + LocalQueue
```

## Run the demo

```bash
R() { kubectl -n geo-spare get pods -l tier=$1 --field-selector=status.phase=Running --no-headers | wc -l; }

# 1. backlog arrives -> KEDA scales geo up on spare capacity
kubectl -n geo-spare exec deploy/redis -- sh -c 'for i in $(seq 1 12); do redis-cli RPUSH geojobs j$i >/dev/null; done'
watch -n2 'kubectl -n geo-spare get pods -o wide'

# 2. production burst -> geo is preempted
kubectl -n geo-spare scale deploy/production-app --replicas=2
kubectl -n geo-spare get events --field-selector reason=Preempted

# 3. production done -> geo resumes on freed capacity
kubectl -n geo-spare scale deploy/production-app --replicas=0

# 4. queue drained -> KEDA scales geo back to zero
kubectl -n geo-spare exec deploy/redis -- redis-cli DEL geojobs
```

### Kueue admission demo (quota governance)

```bash
# submit 5 jobs (15 CPU worth) against a 6-CPU quota -> only 2 admitted at a time,
# the rest are suspended until quota frees, even though the node has spare CPU.
kubectl apply -f jobs.yaml
watch -n3 'kubectl -n geo-spare get localqueue geo-lq;
           kubectl -n geo-spare get pods -l app=geo-batch'
kubectl -n geo-spare delete jobs -l kueue.x-k8s.io/queue-name=geo-lq   # cleanup
```

## Tear down

```bash
k3d cluster delete geo-spare
```

## Notes / next steps

- The geo and production pods just `sleep`; the large `cpu: "3"` request is what
  creates contention on the 16-CPU node so preemption is easy to see. Swap the geo
  command for the real `worker/app/processor.py` for an end-to-end build.
- **Kueue** here gates standalone batch Jobs (`jobs.yaml`) against the ClusterQueue
  quota. To combine it with KEDA, switch the geo workload to a KEDA `ScaledJob` that
  emits Kueue-labeled Jobs — then backlog-driven scaling and quota admission compose.
- A multi-node cluster (`--agents 2`) demonstrates scheduling spread and pods moving
  between nodes; single-node is enough for the priority/scaling/quota story.
- Swap the geo pods' `sleep` for the real `worker/app/processor.py` for an
  end-to-end build (queue → real PM2.5 processing on spare capacity → PostGIS).
