#!/usr/bin/env bash
# =============================================================================
# deploy.sh - Deploy the K8s Monitor stack to Kubernetes
# =============================================================================
# Usage:
#   ./deploy.sh [MODE] [NAMESPACE]
#
#   MODE:       kubectl (default) | helm
#   NAMESPACE:  k8s-monitor (default)
#
# Examples:
#   ./deploy.sh                    # Deploy with kubectl to k8s-monitor
#   ./deploy.sh kubectl            # Same as above
#   ./deploy.sh helm               # Deploy with Helm
#   ./deploy.sh kubectl my-ns      # Deploy with kubectl to custom namespace
# =============================================================================

set -euo pipefail

# Colors for output
readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly YELLOW='\033[1;33m'
readonly BLUE='\033[0;34m'
readonly NC='\033[0m' # No Color

# Script location
readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Defaults
MODE="${1:-kubectl}"
NAMESPACE="${2:-k8s-monitor}"
K8S_DIR="$PROJECT_ROOT/k8s"
HELM_DIR="$PROJECT_ROOT/helm"

# =============================================================================
# Helper functions
# =============================================================================

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_prerequisites() {
    log_info "Checking prerequisites..."

    if ! command -v kubectl &>/dev/null; then
        log_error "kubectl is not installed. Please install it first."
        exit 1
    fi

    if ! kubectl cluster-info &>/dev/null; then
        log_error "Cannot connect to Kubernetes cluster. Check your kubeconfig."
        exit 1
    fi

    local cluster_info
    cluster_info=$(kubectl cluster-info | head -1)
    log_success "Connected to: $cluster_info"

    if [[ "$MODE" == "helm" ]]; then
        if ! command -v helm &>/dev/null; then
            log_error "Helm is not installed. Please install it first."
            exit 1
        fi
        local helm_version
        helm_version=$(helm version --short 2>/dev/null || echo "unknown")
        log_success "Helm version: $helm_version"
    fi
}

deploy_with_kubectl() {
    log_info "Deploying with kubectl to namespace: $NAMESPACE"

    # Update namespace in manifests
    log_info "Applying namespace..."
    sed "s/name: k8s-monitor/name: $NAMESPACE/g" "$K8S_DIR/namespace.yaml" | kubectl apply -f -
    log_success "Namespace created/updated"

    # Create Grafana credentials secret
    log_info "Creating Grafana credentials secret..."
    kubectl create secret generic grafana-credentials \
        --namespace="$NAMESPACE" \
        --from-literal=admin-user=admin \
        --from-literal=admin-password="$(openssl rand -base64 16)" \
        --dry-run=client -o yaml | kubectl apply -f -
    log_success "Grafana credentials secret created"

    # Apply RBAC first (Prometheus needs ServiceAccount and ClusterRole)
    log_info "Applying RBAC configuration..."
    kubectl apply -f "$K8S_DIR/prometheus/rbac.yaml" --namespace="$NAMESPACE"
    log_success "RBAC applied"

    # Apply ConfigMaps (order matters - rules before deployment)
    log_info "Applying ConfigMaps..."
    kubectl apply -f "$K8S_DIR/prometheus/configmap.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/prometheus/alert-rules.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/alertmanager/configmap.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/grafana/configmap.yaml" --namespace="$NAMESPACE"
    log_success "ConfigMaps applied"

    # Apply PVCs
    log_info "Applying PVCs..."
    kubectl apply -f "$K8S_DIR/prometheus/pvc.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/grafana/pvc.yaml" --namespace="$NAMESPACE"
    log_success "PVCs applied"

    # Apply Deployments
    log_info "Applying Deployments..."
    kubectl apply -f "$K8S_DIR/prometheus/deployment.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/alertmanager/deployment.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/grafana/deployment.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/custom-exporter/deployment.yaml" --namespace="$NAMESPACE"
    log_success "Deployments applied"

    # Apply Services
    log_info "Applying Services..."
    kubectl apply -f "$K8S_DIR/prometheus/service.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/alertmanager/service.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/grafana/service.yaml" --namespace="$NAMESPACE"
    kubectl apply -f "$K8S_DIR/custom-exporter/service.yaml" --namespace="$NAMESPACE"
    log_success "Services applied"

    # Apply Grafana dashboards (as ConfigMap)
    log_info "Applying Grafana dashboards..."
    kubectl create configmap grafana-dashboards \
        --namespace="$NAMESPACE" \
        --from-file="$K8S_DIR/grafana/dashboards/cluster-overview.json" \
        --from-file="$K8S_DIR/grafana/dashboards/node-metrics.json" \
        --from-file="$K8S_DIR/grafana/dashboards/application-metrics.json" \
        --dry-run=client -o yaml | kubectl apply -f -
    log_success "Dashboards applied"

    # Optionally apply ServiceMonitor (requires Prometheus Operator)
    if kubectl api-resources | grep -q servicemonitor; then
        log_info "Prometheus Operator detected, applying ServiceMonitor..."
        kubectl apply -f "$K8S_DIR/custom-exporter/service-monitor.yaml" --namespace="$NAMESPACE"
        log_success "ServiceMonitor applied"
    else
        log_warn "Prometheus Operator not detected, skipping ServiceMonitor"
    fi

    log_success "kubectl deployment complete!"
}

deploy_with_helm() {
    log_info "Deploying with Helm to namespace: $NAMESPACE"

    local release_name="k8s-monitor"
    local values_file="$HELM_DIR/values.yaml"

    # Check if release already exists
    if helm list --namespace "$NAMESPACE" -q | grep -q "^${release_name}$"; then
        log_warn "Release '$release_name' already exists in namespace '$NAMESPACE'"
        log_info "Upgrading existing release..."
        helm upgrade "$release_name" "$HELM_DIR" \
            --namespace "$NAMESPACE" \
            --values "$values_file" \
            --wait \
            --timeout 5m
    else
        log_info "Installing new release..."
        helm install "$release_name" "$HELM_DIR" \
            --namespace "$NAMESPACE" \
            --create-namespace \
            --values "$values_file" \
            --wait \
            --timeout 5m
    fi

    log_success "Helm deployment complete!"
}

print_summary() {
    echo ""
    echo "========================================"
    echo -e "${GREEN}Deployment Summary${NC}"
    echo "========================================"
    echo "Mode:       $MODE"
    echo "Namespace:  $NAMESPACE"
    echo ""
    echo "Services:"
    kubectl get services --namespace="$NAMESPACE" --no-headers 2>/dev/null | while read -r line; do
        echo "  $line"
    done
    echo ""
    echo "Pod Status:"
    kubectl get pods --namespace="$NAMESPACE" --no-headers 2>/dev/null | while read -r line; do
        echo "  $line"
    done
    echo ""
    echo "========================================"
    echo "Quick Access:"
    echo "  Grafana:      ./scripts/port-forward.sh grafana"
    echo "  Prometheus:   ./scripts/port-forward.sh prometheus"
    echo "  AlertManager: ./scripts/port-forward.sh alertmanager"
    echo ""
    echo "Passwords:"
    echo "  ./scripts/get-passwords.sh $NAMESPACE"
    echo "========================================"
}

# =============================================================================
# Main
# =============================================================================

main() {
    echo "========================================"
    echo "  K8s Monitor - Deploy Script"
    echo "========================================"
    echo ""

    check_prerequisites
    echo ""

    case "$MODE" in
        kubectl|k)
            deploy_with_kubectl
            ;;
        helm|h)
            deploy_with_helm
            ;;
        *)
            log_error "Unknown mode: $MODE"
            echo "Usage: $0 [kubectl|helm] [namespace]"
            exit 1
            ;;
    esac

    echo ""
    print_summary
}

main "$@"
