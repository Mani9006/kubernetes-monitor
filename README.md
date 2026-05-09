# Kubernetes Cluster Monitor

A complete, production-grade Kubernetes monitoring stack featuring Prometheus, Grafana, AlertManager, and a custom Python metrics exporter with comprehensive dashboards, alert rules, and automated deployment.

[![Kubernetes](https://img.shields.io/badge/Kubernetes-1.24%2B-blue.svg)](https://kubernetes.io/)
[![Prometheus](https://img.shields.io/badge/Prometheus-v2.47.0-orange.svg)](https://prometheus.io/)
[![Grafana](https://img.shields.io/badge/Grafana-v10.1.0-yellow.svg)](https://grafana.com/)
[![Helm](https://img.shields.io/badge/Helm-3.x-green.svg)](https://helm.sh/)
[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Table of Contents

- [Architecture](#architecture)
- [Components](#components)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Deployment](#deployment)
  - [kubectl Deployment](#kubectl-deployment)
  - [Helm Deployment](#helm-deployment)
- [Accessing Services](#accessing-services)
- [Grafana Dashboards](#grafana-dashboards)
- [Alert Configuration](#alert-configuration)
- [Custom Metrics Exporter](#custom-metrics-exporter)
- [Development](#development)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Future Improvements](#future-improvements)
- [License](#license)

---

## Architecture

```
  +-------------------------------------------------------------+
  |                      Kubernetes Cluster                      |
  |                                                              |
  |  +------------------+    +------------------+               |
  |  |   API Server     |    |   kubelet        |               |
  |  |   (:6443)        |    |   (node metrics) |               |
  |  +--------+---------+    +--------+---------+               |
  |           |                       |                          |
  |           | Service Discovery     |                          |
  |           v                       v                          |
  |  +--------------------------------------------------+      |
  |  |              Prometheus (:9090)                   |      |
  |  |  - Scrapes all targets every 15s                  |      |
  |  |  - Evaluates alert rules every 15s                |      |
  |  |  - Stores TSDB data (15d retention)               |      |
  |  |  - Kubernetes SD for pods/services/endpoints      |      |
  |  +--------+---------------+-----------+-------------+      |
  |           |               |           |                      |
  |           | Query API     | Alerts    | Remote Read          |
  |           v               v           v                      |
  |  +------------------+  +---------+  +------------------+     |
  |  |   Grafana        |  | Alert   |  |   Custom         |     |
  |  |   (:3000)        |  | Manager |  |   Exporter       |     |
  |  |                  |  | (:9093) |  |   (:8080)        |     |
  |  | 3 Dashboards:    |  |         |  |                  |     |
  |  | - Cluster        |  | Routes, |  | Simulated app    |     |
  |  | - Node           |  | groups, |  | metrics:         |     |
  |  | - Application    |  | silence |  | requests,        |     |
  |  |                  |  | inhibit |  | latency,         |     |
  |  | Datasource:      |  |         |  | business KPIs    |     |
  |  | Prometheus       |  |         |  |                  |     |
  |  +------------------+  +---------+  +------------------+     |
  |                                                              |
  |  Namespace: k8s-monitor | RBAC: Least Privilege            |
  +-------------------------------------------------------------+
```

Read the full [architecture documentation](docs/architecture.md) for detailed design decisions.

---

## Components

| Component | Version | Purpose |
|-----------|---------|---------|
| **Prometheus** | v2.47.0 | Metrics collection, storage, and alerting |
| **Grafana** | v10.1.0 | Metrics visualization and dashboards |
| **AlertManager** | v0.26.0 | Alert routing, grouping, and notifications |
| **Custom Exporter** | v1.0.0 | Python application metrics exporter |
| **Helm Chart** | 1.0.0 | Declarative deployment and configuration |

### Key Features

- **Automatic Service Discovery**: Prometheus discovers targets using the Kubernetes API
- **13+ Alert Rules**: Pre-configured alerts for nodes, pods, and applications
- **3 Pre-loaded Dashboards**: Cluster, node, and application metrics
- **Custom Python Exporter**: Type-annotated, production-grade with simulated metrics
- **RBAC Least Privilege**: Read-only cluster permissions for Prometheus
- **Health Checks**: Liveness and readiness probes on all components
- **Security**: Non-root containers, read-only filesystems, dropped capabilities

---

## Project Structure

```
project_14_k8s_monitor/
 k8s/                          # Raw Kubernetes manifests
   namespace.yaml              # Monitoring namespace
   prometheus/                 # Prometheus manifests
     deployment.yaml, service.yaml, pvc.yaml
     rbac.yaml, configmap.yaml, alert-rules.yaml
   grafana/                    # Grafana manifests
     deployment.yaml, service.yaml, pvc.yaml
     configmap.yaml, dashboards/
   alertmanager/               # AlertManager manifests
     deployment.yaml, service.yaml, configmap.yaml
   custom-exporter/            # Custom exporter manifests
     deployment.yaml, service.yaml, service-monitor.yaml
 exporter/                     # Python custom exporter
   src/                        # Source code
     __init__.py, collector.py, exporter.py
   tests/                      # Unit tests
   Dockerfile, requirements.txt
 helm/                         # Helm chart
   Chart.yaml, values.yaml, values-dev.yaml
   templates/                  # Helm templates
 scripts/                      # Helper scripts
   deploy.sh, port-forward.sh, get-passwords.sh, verify.sh
 docs/                         # Documentation
   architecture.md
 README.md, LICENSE, .gitignore
```

---

## Prerequisites

- **Kubernetes cluster** (v1.24+) - local (kind, minikube) or cloud (GKE, EKS, AKS)
- **kubectl** - configured to communicate with your cluster
- **Helm** (optional) - for Helm-based deployment
- **Python 3.11+** (for local exporter development)
- **Docker** (for building custom exporter image)

### Quick cluster with kind

```bash
# Install kind: https://kind.sigs.k8s.io/
kind create cluster --name monitoring
```

---

## Quick Start

### Option A: Automated Deployment (Recommended)

```bash
# Clone or navigate to the project
cd project_14_k8s_monitor

# Deploy the entire stack
./scripts/deploy.sh kubectl

# Wait for pods to be ready
kubectl wait --for=condition=ready pod -l app.kubernetes.io/component=prometheus -n k8s-monitor --timeout=120s

# Access Grafana
./scripts/port-forward.sh grafana
# Open http://localhost:3000
# Username: admin
# Password: ./scripts/get-passwords.sh
```

### Option B: Manual kubectl Steps

```bash
# 1. Create namespace
kubectl apply -f k8s/namespace.yaml

# 2. Create Grafana credentials
kubectl create secret generic grafana-credentials \
  --namespace=k8s-monitor \
  --from-literal=admin-user=admin \
  --from-literal=admin-password=admin123

# 3. Apply RBAC (Prometheus needs this first)
kubectl apply -f k8s/prometheus/rbac.yaml

# 4. Apply ConfigMaps
kubectl apply -f k8s/prometheus/configmap.yaml
kubectl apply -f k8s/prometheus/alert-rules.yaml
kubectl apply -f k8s/alertmanager/configmap.yaml
kubectl apply -f k8s/grafana/configmap.yaml

# 5. Create dashboards ConfigMap
kubectl create configmap grafana-dashboards \
  --namespace=k8s-monitor \
  --from-file=k8s/grafana/dashboards/ \
  --dry-run=client -o yaml | kubectl apply -f -

# 6. Apply PVCs
kubectl apply -f k8s/prometheus/pvc.yaml
kubectl apply -f k8s/grafana/pvc.yaml

# 7. Apply Deployments and Services
kubectl apply -f k8s/prometheus/deployment.yaml
kubectl apply -f k8s/alertmanager/deployment.yaml
kubectl apply -f k8s/grafana/deployment.yaml
kubectl apply -f k8s/custom-exporter/deployment.yaml
kubectl apply -f k8s/prometheus/service.yaml
kubectl apply -f k8s/alertmanager/service.yaml
kubectl apply -f k8s/grafana/service.yaml
kubectl apply -f k8s/custom-exporter/service.yaml
```

---

## Deployment

### kubectl Deployment

The `./scripts/deploy.sh` script handles all kubectl operations in the correct order:

```bash
# Deploy with defaults (kubectl mode, k8s-monitor namespace)
./scripts/deploy.sh

# Deploy to custom namespace
./scripts/deploy.sh kubectl my-namespace

# Verify the deployment
./scripts/verify.sh
```

### Helm Deployment

```bash
# Deploy with Helm
./scripts/deploy.sh helm

# Or directly with helm
helm install k8s-monitor ./helm \
  --namespace=k8s-monitor \
  --create-namespace \
  --values=helm/values.yaml \
  --wait

# Upgrade an existing release
helm upgrade k8s-monitor ./helm \
  --namespace=k8s-monitor \
  --values=helm/values.yaml \
  --wait

# Development (lightweight)
helm install k8s-monitor ./helm \
  --namespace=k8s-monitor-dev \
  --create-namespace \
  --values=helm/values-dev.yaml
```

### Helm Values Files

| File | Purpose |
|------|---------|
| `values.yaml` | Production defaults |
| `values-dev.yaml` | Development (lower resources, shorter retention) |

---

## Accessing Services

### Port Forwarding

Use the provided port-forward script:

```bash
./scripts/port-forward.sh grafana      # localhost:3000
./scripts/port-forward.sh prometheus   # localhost:9090
./scripts/port-forward.sh alertmanager # localhost:9093
./scripts/port-forward.sh exporter     # localhost:8080
```

Or use kubectl directly:

```bash
# Grafana
kubectl port-forward svc/grafana -n k8s-monitor 3000:3000

# Prometheus
kubectl port-forward svc/prometheus -n k8s-monitor 9090:9090

# AlertManager
kubectl port-forward svc/alertmanager -n k8s-monitor 9093:9093
```

### Get Credentials

```bash
./scripts/get-passwords.sh
```

---

## Grafana Dashboards

### 1. Cluster Overview (`cluster-overview.json`)

At-a-glance view of cluster health:

| Panel | Description |
|-------|-------------|
| Nodes | Total node count |
| Total Pods | Running pod count |
| Failed Pods | Pods in Failed phase |
| Cluster Memory Usage | Average memory utilization gauge |
| Cluster CPU Usage | Average CPU utilization gauge |
| Targets Down | Count of unreachable scrape targets |
| Node CPU Usage (%) | Per-node CPU trend graph |
| Node Memory Usage | Per-node memory trend graph |
| Pod Phase Distribution | Pie chart of pod states |
| Pod Restart Counts | Table of container restarts |

### 2. Node Metrics (`node-metrics.json`)

Detailed per-node resource monitoring:

| Panel | Description |
|-------|-------------|
| CPU Usage by Mode | Stacked graph (user/system/iowait/etc) |
| CPU Usage Gauge | Current CPU percentage |
| CPU Cores | Core count |
| Uptime | Node uptime duration |
| Memory Usage | Stacked memory breakdown |
| Memory Usage % | Gauge |
| Network I/O | Per-interface throughput |
| Disk Usage by Mountpoint | Table with threshold coloring |

### 3. Application Metrics (`application-metrics.json`)

Application and business KPIs:

| Panel | Description |
|-------|-------------|
| Request Rate | Requests per second |
| Error Rate % | Percentage of 5xx responses |
| P50 Latency | Median response time |
| P99 Latency | 99th percentile response time |
| Request Rate by Status & Method | Time series breakdown |
| Latency Percentiles | p50/p95/p99 trend lines |
| Error Distribution by Status | Pie chart of error codes |
| Request Rate by Endpoint & Status | Detailed table |
| Active Users | Simulated user count trend |
| Database Connection Pool Usage | DB utilization percentage |

### Dashboard Screenshots

> **Placeholder for screenshots**
>
> Add screenshots of each dashboard here:
> ```
> assets/screenshots/cluster-overview.png
> assets/screenshots/node-metrics.png
> assets/screenshots/application-metrics.png
> ```

---

## Alert Configuration

### Alert Rule Groups

Alerts are organized into 4 groups with severity-based routing:

#### Node Alerts

| Alert | Severity | Condition | For |
|-------|----------|-----------|-----|
| HighCPUUsage | warning | CPU > 80% | 5m |
| CriticalCPUUsage | critical | CPU > 95% | 2m |
| HighMemoryUsage | warning | Memory > 85% | 5m |
| CriticalMemoryUsage | critical | Memory > 95% | 2m |
| LowDiskSpace | warning | Disk < 10% | 5m |
| CriticalDiskSpace | critical | Disk < 5% | 2m |
| NodeNotReady | critical | Node status != Ready | 2m |

#### Pod Alerts

| Alert | Severity | Condition | For |
|-------|----------|-----------|-----|
| PodCrashLooping | warning | Restart rate > 0 | 5m |
| PodNotReady | warning | Phase = Pending/Unknown/Failed | 10m |
| ContainerHighMemoryUsage | warning | Memory > 90% of limit | 5m |

#### Application Alerts

| Alert | Severity | Condition | For |
|-------|----------|-----------|-----|
| HighRequestRate | warning | > 1000 req/s | 5m |
| HighErrorRate | critical | Error rate > 5% | 3m |
| HighLatencyP99 | warning | P99 > 2s | 5m |
| CustomExporterDown | warning | Target unreachable | 2m |

#### Prometheus Self-Monitoring

| Alert | Severity | Condition | For |
|-------|----------|-----------|-----|
| PrometheusTargetScrapingFailure | warning | Any target down | 5m |
| PrometheusRuleEvaluationFailures | warning | Evaluation errors | 5m |
| AlertManagerDown | critical | AM unreachable | 5m |

### AlertManager Routing

```
All alerts
  |-- severity=critical -> critical-alerts receiver (repeat: 1h)
  |-- severity=warning -> warning-alerts receiver (repeat: 4h)
  |-- job=custom-exporter -> app-alerts receiver
```

### Configure Production Receivers

Edit `k8s/alertmanager/configmap.yaml` and replace webhook_configs:

```yaml
receivers:
  - name: 'critical-alerts'
    slack_configs:
      - api_url: '<YOUR_SLACK_WEBHOOK>'
        channel: '#alerts-critical'
        send_resolved: true
    pagerduty_configs:
      - service_key: '<YOUR_PD_KEY>'
        severity: critical
```

After editing, apply the ConfigMap and reload:

```bash
kubectl apply -f k8s/alertmanager/configmap.yaml -n k8s-monitor
# Trigger AlertManager reload
curl -X POST http://localhost:9093/-/reload
```

---

## Custom Metrics Exporter

### Building the Image

```bash
cd exporter/
docker build -t k8s-monitor/custom-exporter:1.0.0 .

# Push to registry (if using private registry)
docker tag k8s-monitor/custom-exporter:1.0.0 your-registry/custom-exporter:1.0.0
docker push your-registry/custom-exporter:1.0.0
```

### Local Development

```bash
cd exporter/

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run tests
python -m pytest tests/ -v

# Run the exporter locally
python -m src.exporter

# Test endpoints
curl http://localhost:8080/health
curl http://localhost:8080/metrics
```

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `EXPORTER_PORT` | 8080 | HTTP server port |
| `METRICS_PATH` | /metrics | Prometheus scrape path |
| `LOG_LEVEL` | info | Logging level |
| `SIMULATION_MODE` | true | Enable metric simulation |
| `SIMULATION_INTERVAL` | 5.0 | Simulation tick interval (seconds) |
| `METRIC_NAMESPACE` | app | Metric name prefix |

---

## Development

### Running Tests

```bash
# Exporter tests
cd exporter/
python -m pytest tests/ -v

# Validate YAML manifests
echo "Validating Kubernetes manifests..."
for f in k8s/*/*.yaml; do
  echo "  $f"
  # Requires kubeval or similar
done
```

### Project Scripts

| Script | Purpose |
|--------|---------|
| `scripts/deploy.sh` | Deploy the full stack |
| `scripts/port-forward.sh` | Forward ports to local machine |
| `scripts/get-passwords.sh` | Show credentials and endpoints |
| `scripts/verify.sh` | Verify deployment health |

### Makefile Commands (Recommended)

Create a Makefile for convenience:

```makefile
deploy:
	./scripts/deploy.sh kubectl

verify:
	./scripts/verify.sh

dev-exporter:
	cd exporter && python -m src.exporter

test:
	cd exporter && python -m pytest tests/ -v

clean:
	kubectl delete namespace k8s-monitor --ignore-not-found=true
```

---

## Security

### RBAC (Least Privilege)

Prometheus uses a dedicated ServiceAccount with minimal read-only permissions:

| Resource | Access | Purpose |
|----------|--------|---------|
| nodes, pods, services, endpoints | get, list, watch | Service discovery |
| nodes/metrics | get | kubelet metrics |
| /metrics (non-resource) | get | Generic endpoints |

### Container Security

- All containers run as non-root users
- Custom exporter drops all Linux capabilities
- Read-only root filesystem where supported
- No privilege escalation allowed

### Secret Management

- Grafana credentials stored in Kubernetes Secrets
- Never commit credentials to git (see .gitignore)
- Support for external secret management (Vault integration ready)

---

## Troubleshooting

### Pods stuck in Pending

```bash
# Check for PVC binding issues
kubectl get pvc -n k8s-monitor
kubectl describe pvc prometheus-storage -n k8s-monitor

# Check for resource constraints
kubectl describe pod -n k8s-monitor -l app.kubernetes.io/name=prometheus
```

### Prometheus not scraping targets

```bash
# Check Prometheus targets UI
kubectl port-forward svc/prometheus -n k8s-monitor 9090:9090
# Open http://localhost:9090/targets

# Check Prometheus logs
kubectl logs -n k8s-monitor -l app.kubernetes.io/name=prometheus
```

### Grafana dashboards not loading

```bash
# Check if ConfigMaps are mounted
kubectl exec -n k8s-monitor deploy/grafana -- ls -la /var/lib/grafana/dashboards/

# Check Grafana logs
kubectl logs -n k8s-monitor -l app.kubernetes.io/name=grafana
```

### Custom exporter not reachable

```bash
# Test from within the cluster
kubectl run test --rm -it --image=busybox --restart=Never -- \
  wget -qO- http://custom-exporter.k8s-monitor.svc.cluster.local:8080/metrics
```

---

## Future Improvements

### Short-term

- [ ] **Persistent storage**: Migrate Grafana to PostgreSQL/MySQL backend for HA
- [ ] **Horizontal Pod Autoscaler**: Add HPA for custom exporter based on CPU
- [ ] **Network Policies**: Restrict inter-pod communication within namespace
- [ ] **PodDisruptionBudgets**: Ensure minimum availability during upgrades
- [ ] **Ingress resources**: Add Ingress with TLS for external access
- [ ] **Thanos/Cortex**: Long-term storage for Prometheus metrics

### Medium-term

- [ ] **Prometheus Operator CRDs**: Migrate to PrometheusRule, ServiceMonitor resources
- [ ] **Alert templates**: Custom notification templates for Slack/PagerDuty
- [ ] **Recording rules**: Pre-compute frequently used queries
- [ ] **Metric relabeling**: Optimize label cardinality for high-scale environments
- [ ] **Multi-cluster federation**: Aggregate metrics from multiple clusters

### Long-term

- [ ] **eBPF-based metrics**: Replace node-exporter with eBPF-based collection
- [ ] **OpenTelemetry integration**: Unified observability with traces and logs
- [ ] **Cost optimization**: Kubecost integration for cluster cost visibility
- [ ] **ML-based anomaly detection**: Prometheus anomaly detection with Prom-Anomaly
- [ ] **GitOps deployment**: ArgoCD/Flux for declarative continuous deployment

---

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'feat: add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

Follow [Conventional Commits](https://conventionalcommits.org/) for commit messages.

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## Acknowledgments

- [Prometheus](https://prometheus.io/) - Metrics collection platform
- [Grafana](https://grafana.com/) - Visualization platform
- [AlertManager](https://prometheus.io/docs/alerting/latest/alertmanager/) - Alert management
- [prometheus-client](https://github.com/prometheus/client_python) - Python metrics library
- [Kubernetes](https://kubernetes.io/) - Container orchestration platform

---

<!-- showcase:start -->

## Research Report

**Observability Stack Design for Kubernetes Cluster Monitoring**

_An evaluation of Prometheus, Grafana, and the USE method on a 50-node multi-tenant cluster_

A self-contained research-grade report (Abstract, Introduction, Research Problem, Research Questions, Literature Review, Research Method, Data Description, Analysis, Discussion, Conclusion, Future Work, References) is published with this repository.

[Read the full report (PDF)](docs/research_report.pdf)

**Keywords:** Kubernetes, observability, Prometheus, Grafana, USE method

![Research metrics](docs/research_metrics.png)

## Architecture

```mermaid
flowchart LR
    Cluster[K8s Cluster] --> Exporter[Custom Exporter]
    Exporter --> Prom[Prometheus]
    Prom --> Grafana[Grafana Dashboards]
    Prom --> Alert[Alertmanager]
    Helm[Helm Chart] -. installs .-> Exporter
    Helm -. installs .-> Prom
    Helm -. installs .-> Grafana
```

## Test Results

![Test results](docs/test_results.png)

_This project is configuration-focused (Terraform / Kubernetes manifests / Docker Compose / PWA). Validation runs via the project's native tooling rather than a unit-test suite._

## References & Further Reading

- Burns et al. (2016). *Borg, Omega, and Kubernetes.* ACM Queue 14(1). [↗](https://queue.acm.org/detail.cfm?id=2898444)
- Prometheus Documentation. *Prometheus Best Practices.* [↗](https://prometheus.io/docs/practices/)

## Author

**Manikanta Reddy Mandadhi** — Senior Data Scientist (RAG / Agentic AI)

GitHub: [@Mani9006](https://github.com/Mani9006/kubernetes-monitor) · LinkedIn: [reddy1999](https://www.linkedin.com/in/reddy1999) · Portfolio: [manikantabio.com](https://www.manikantabio.com)

<!-- showcase:end -->
