#!/usr/bin/env bash
# =============================================================================
# port-forward.sh - Forward local ports to K8s Monitor services
# =============================================================================
# Usage:
#   ./port-forward.sh [SERVICE] [NAMESPACE] [LOCAL_PORT]
#
#   SERVICE:     grafana (default) | prometheus | alertmanager | exporter
#   NAMESPACE:   k8s-monitor (default)
#   LOCAL_PORT:  auto-assigned based on service (default)
#
# Examples:
#   ./port-forward.sh                    # Forward Grafana to localhost:3000
#   ./port-forward.sh prometheus         # Forward Prometheus to localhost:9090
#   ./port-forward.sh grafana k8s-monitor 8080
# =============================================================================

set -euo pipefail

readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Colors
readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly YELLOW='\033[1;33m'
readonly BLUE='\033[0;34m'
readonly NC='\033[0m'

# Defaults
SERVICE="${1:-grafana}"
NAMESPACE="${2:-k8s-monitor}"
LOCAL_PORT="${3:-}"

# Service port mapping
get_service_port() {
    local svc="$1"
    case "$svc" in
        grafana)
            echo 3000
            ;;
        prometheus)
            echo 9090
            ;;
        alertmanager)
            echo 9093
            ;;
        exporter|custom-exporter)
            echo 8080
            ;;
        *)
            echo ""
            ;;
    esac
}

get_service_name() {
    local svc="$1"
    case "$svc" in
        exporter)
            echo "custom-exporter"
            ;;
        *)
            echo "$svc"
            ;;
    esac
}

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# =============================================================================
# Main
# =============================================================================

SERVICE_NAME=$(get_service_name "$SERVICE")
SERVICE_PORT=$(get_service_port "$SERVICE")

if [[ -z "$SERVICE_PORT" ]]; then
    log_error "Unknown service: $SERVICE"
    echo "Available services: grafana, prometheus, alertmanager, exporter"
    exit 1
fi

# Use service port as local port if not specified
LOCAL_PORT="${LOCAL_PORT:-$SERVICE_PORT}"

log_info "Forwarding $SERVICE_NAME ($NAMESPACE:$SERVICE_PORT) -> localhost:$LOCAL_PORT"
log_info "Press Ctrl+C to stop"

echo ""
echo -e "${GREEN}Open in browser:${NC}"
case "$SERVICE" in
    grafana)
        echo "  http://localhost:$LOCAL_PORT (default login: admin / check get-passwords.sh)"
        ;;
    prometheus)
        echo "  http://localhost:$LOCAL_PORT"
        ;;
    alertmanager)
        echo "  http://localhost:$LOCAL_PORT"
        ;;
    exporter|custom-exporter)
        echo "  http://localhost:$LOCAL_PORT/metrics"
        ;;
esac
echo ""

# Start port-forward
kubectl port-forward \
    "service/$SERVICE_NAME" \
    --namespace="$NAMESPACE" \
    "$LOCAL_PORT:$SERVICE_PORT"
