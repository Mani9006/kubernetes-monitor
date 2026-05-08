# K8s Monitor - Architecture Documentation

## Overview

K8s Monitor is a complete, production-ready Kubernetes monitoring stack that provides cluster observability through Prometheus metrics collection, Grafana visualization, and AlertManager-based alerting. A custom Python metrics exporter demonstrates application-level monitoring patterns.

## Architecture Diagram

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
  |  Namespace: k8s-monitor                                      |
  |  RBAC: Prometheus ClusterRole (least privilege)              |
  |  Storage: PVCs for Prometheus + Grafana                     |
  +-------------------------------------------------------------+
```

## Component Descriptions

### Prometheus (v2.47.0)

The central metrics collection engine. Prometheus scrapes targets at configurable intervals, stores time-series data in its local TSDB, evaluates alert rules, and pushes firing alerts to AlertManager.

**Key Features:**
- **Kubernetes Service Discovery**: Automatically discovers pods, services, endpoints, and nodes using the Kubernetes API
- **Relabeling**: Flexible label-based filtering and rewriting of target metadata
- **Recording Rules**: Pre-compute complex queries (available for extension)
- **Alert Rules**: 13+ pre-configured alerts across 4 groups (node, pod, application, prometheus)
- **Admin API**: Enabled for snapshot backups and runtime configuration

**Scrape Targets:**
1. Self-monitoring (`prometheus` job)
2. Kubernetes API Server (`kubernetes-apiservers` job)
3. Node kubelet (`kubernetes-nodes` job)
4. Container metrics via cadvisor (`kubernetes-nodes-cadvisor` job)
5. Annotated service endpoints (`kubernetes-service-endpoints` job)
6. Annotated pods (`kubernetes-pods` job)
7. Custom exporter (`custom-exporter` job)
8. AlertManager (`alertmanager` job)

### Grafana (v10.1.0)

Visualization and dashboard platform. Grafana connects to Prometheus as a datasource and renders pre-configured dashboards for cluster and application observability.

**Key Features:**
- **Auto-provisioned Datasource**: Prometheus connection configured via ConfigMap
- **Auto-provisioned Dashboards**: 3 JSON dashboards loaded at startup
- **Authentication**: Admin-only access with credentials stored in Kubernetes Secrets
- **Dashboard Organization**: Organized panels using row layout

### AlertManager (v0.26.0)

Receives alerts from Prometheus, routes them to appropriate receivers based on labels, and manages alert grouping, inhibition, and silencing.

**Key Features:**
- **Hierarchical Routing**: Alerts flow through a tree of routes based on labels
- **Grouping**: Batches related alerts into single notifications
- **Inhibition**: Suppresses low-severity alerts when high-severity ones fire
- **Silences**: Temporarily mute alerts (via UI or API)
- **Receivers**: Pluggable webhook-based notification system

**Routing Tree:**
```
root (default) -> all alerts go to default receiver
  |
  +-- severity=critical -> critical-alerts receiver (1h repeat)
  |
  +-- severity=warning -> warning-alerts receiver (4h repeat)
  |
  +-- job=custom-exporter|kubernetes-pods -> app-alerts receiver
```

### Custom Python Exporter

A production-ready WSGI application that exposes application metrics in Prometheus format. It demonstrates best practices for instrumenting applications.

**Metrics Exposed:**
| Metric Name | Type | Description |
|-------------|------|-------------|
| `app_requests_total` | Counter | HTTP requests by method, status, endpoint |
| `app_request_duration_seconds` | Histogram | Request latency distribution |
| `app_request_size_bytes` | Histogram | Request body sizes |
| `app_response_size_bytes` | Histogram | Response body sizes |
| `app_active_users` | Gauge | Currently active users |
| `app_signups_total` | Counter | User signups by source |
| `app_orders_total` | Counter | Orders by status and region |
| `app_revenue_total` | Counter | Revenue in USD cents |
| `app_database_connection_pool_usage_ratio` | Gauge | DB pool utilization |
| `app_cache_hit_ratio` | Gauge | Cache hit ratio by name |
| `app_queue_depth` | Gauge | Processing queue depths |
| `app_info` | Info | Application version/build metadata |
| `app_health_status` | Enum | Current health state |

### RBAC Configuration

Prometheus requires cluster-level read permissions for service discovery. The RBAC configuration follows the principle of least privilege:

| Resource | Verbs | Purpose |
|----------|-------|---------|
| nodes, nodes/proxy | get, list, watch | Node discovery and metrics |
| services, endpoints | get, list, watch | Service discovery |
| pods | get, list, watch | Pod discovery |
| nodes/metrics | get | kubelet metrics |
| /metrics (non-resource) | get | Generic metrics endpoints |

## Data Flow

```
Targets (nodes, pods, exporter)
  | scrape (HTTP GET /metrics)
  v
Prometheus (scrapes, stores, evaluates)
  | query API        | firing alerts
  v                  v
Grafana            AlertManager
(dashboards)       (routing, grouping)
                     |
                     v
                   Receivers
                   (webhooks)
```

## Storage Architecture

| Component | Storage Type | Size | Retention |
|-----------|-------------|------|-----------|
| Prometheus | PVC (RWO) | 10Gi | 15 days |
| Grafana | PVC (RWO) | 5Gi | Persistent |
| AlertManager | emptyDir | N/A | 120h |
| Custom Exporter | emptyDir (/tmp) | N/A | Ephemeral |

## Network Architecture

All services use `ClusterIP` type for internal cluster communication. Access patterns:

| Service | Port | Access Method |
|---------|------|---------------|
| Prometheus | 9090 | `kubectl port-forward` |
| Grafana | 3000 | `kubectl port-forward` |
| AlertManager | 9093 | `kubectl port-forward` |
| Custom Exporter | 8080 | Internal cluster only |

## Security Considerations

1. **Non-root containers**: All containers run as non-root users
2. **Read-only root filesystems**: Where supported (exporter, future components)
3. **Dropped capabilities**: All Linux capabilities dropped for exporter
4. **Secret management**: Grafana credentials stored in Kubernetes Secrets
5. **Network policies**: Ready for NetworkPolicy enforcement
6. **RBAC least privilege**: Prometheus only has required read permissions

## Scaling Considerations

| Component | Replicas | Scaling Strategy |
|-----------|----------|-------------------|
| Prometheus | 1 | Vertical scaling (CPU/memory) |
| Grafana | 1 | Stateless, can scale horizontally with shared DB |
| AlertManager | 1 | Cluster mode for HA |
| Custom Exporter | 2 | Horizontal scaling with HPA |

## Monitoring the Monitor

The stack includes self-monitoring:
- Prometheus scrapes itself and AlertManager
- Alert rules detect Prometheus evaluation failures
- Alert rules detect AlertManager unavailability
