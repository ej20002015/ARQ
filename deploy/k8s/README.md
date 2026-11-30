# Kubernetes workloads

The seven ARQ application Deployments, including the gateway and web UI, require
Linux x86-64 nodes (`kubernetes.io/os=linux`, `kubernetes.io/arch=amd64`). The native
build currently uses Linux x64 dependencies. Each Deployment declares its own
`nodeSelector`, so the constraint also applies when deploying a service directory
individually.

ARM nodes cannot run these workloads. If no eligible x86-64 node has sufficient
capacity, new pods remain Pending. Before rolling out, check node readiness,
available capacity (including rolling-update surge) and taints, and confirm that
the application image tags include `linux/amd64` images.

Render the complete configuration locally:

```sh
kubectl kustomize deploy/k8s
```

Against the intended cluster context and application namespace, check placement
prerequisites and perform server validation before applying the changes:

```sh
kubectl --context <context> get nodes -L kubernetes.io/arch,kubernetes.io/os
kubectl --context <context> -n <namespace> apply --dry-run=server -k deploy/k8s
```

Changing a Deployment's pod template triggers a rolling update. After rollout,
check `kubectl --context <context> -n <namespace> rollout status deployment/<name>`
for each application and use `get pods -o wide` to verify that its replacement
pods are on Linux `amd64` nodes.

The Kafka manifests here define topics. Kafka broker, Redis, NATS and ClickHouse
workload placement is managed by their separate deployment configuration.
