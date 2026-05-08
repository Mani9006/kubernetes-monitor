#!/usr/bin/env bash
# =============================================================================
# get-passwords.sh - Retrieve stored credentials for K8s Monitor services
# =============================================================================
# Usage:
#   ./get-passwords.sh [NAMESPACE]
#
#   NAMESPACE:  k8s-monitor (default)
# =============================================================================

set -euo pipefail

readonly NAMESPACE="${1:-k8s-monitor}"

# Colors
readonly GREEN='\033[0;32m'
readonly BLUE='\033[0;34m'
readonly YELLOW='\033[1;33m'
readonly NC='\033[0m'

echo "========================================"
echo -e "${BLUE}K8s Monitor - Service Credentials${NC}"
echo "========================================"
echo "Namespace: $NAMESPACE"
echo ""

# Grafana credentials
echo -e "${GREEN}Grafana${NC}"
echo "  URL:      http://localhost:3000 (after port-forward)"
echo "  Username: $(kubectl get secret grafana-credentials --namespace="$NAMESPACE" -o jsonpath='{.data.admin-user}' 2>/dev/null | base64 -d || echo 'N/A')"
echo "  Password: $(kubectl get secret grafana-credentials --namespace="$NAMESPACE" -o jsonpath='{.data.admin-password}' 2>/dev/null | base64 -d || echo 'N/A')"
echo ""

# Service endpoints
echo -e "${GREEN}Service Endpoints${NC}"
echo "  Prometheus:   http://prometheus.$NAMESPACE.svc.cluster.local:9090"
echo "  Grafana:      http://grafana.$NAMESPACE.svc.cluster.local:3000"
echo "  AlertManager: http://alertmanager.$NAMESPACE.svc.cluster.local:9093"
echo "  Exporter:     http://custom-exporter.$NAMESPACE.svc.cluster.local:8080"
echo ""

# Port forward commands
echo -e "${GREEN}Port Forward Commands${NC}"
echo "  Grafana:      kubectl port-forward svc/grafana -n $NAMESPACE 3000:3000"
echo "  Prometheus:   kubectl port-forward svc/prometheus -n $NAMESPACE 9090:9090"
echo "  AlertManager: kubectl port-forward svc/alertmanager -n $NAMESPACE 9093:9093"
echo "  Exporter:     kubectl port-forward svc/custom-exporter -n $NAMESPACE 8080:8080"
echo ""
echo "========================================"
echo -e "${YELLOW}Tip: Use ./scripts/port-forward.sh for easier access${NC}"
echo "========================================"
