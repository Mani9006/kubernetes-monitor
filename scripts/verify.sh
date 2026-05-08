#!/usr/bin/env bash
# =============================================================================
# verify.sh - Verify the K8s Monitor stack deployment
# =============================================================================
# Performs health checks on all deployed components.
#
# Usage:
#   ./verify.sh [NAMESPACE]
#
#   NAMESPACE:  k8s-monitor (default)
# =============================================================================

set -euo pipefail

readonly NAMESPACE="${1:-k8s-monitor}"

# Colors
readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly YELLOW='\033[1;33m'
readonly BLUE='\033[0;34m'
readonly NC='\033[0m'
readonly CHECK='\xE2\x9C\x94'
readonly CROSS='\xE2\x9C\x97'

# Track results
PASS=0
FAIL=0

pass() {
    echo -e "  ${GREEN}${CHECK} $1${NC}"
    ((PASS++)) || true
}

fail() {
    echo -e "  ${RED}${CROSS} $1${NC}"
    ((FAIL++)) || true
}

warn() {
    echo -e "  ${YELLOW}! $1${NC}"
}

info() {
    echo -e "  ${BLUE}* $1${NC}"
}

# =============================================================================
# Verification checks
# =============================================================================

check_namespace() {
    echo ""
    echo -e "${BLUE}=== Namespace ===${NC}"
    if kubectl get namespace "$NAMESPACE" &>/dev/null; then
        pass "Namespace '$NAMESPACE' exists"
        info "Status: $(kubectl get namespace "$NAMESPACE" -o jsonpath='{.status.phase}')"
    else
        fail "Namespace '$NAMESPACE' not found"
    fi
}

check_pods() {
    echo ""
    echo -e "${BLUE}=== Pods ===${NC}"

    local pods
    pods=$(kubectl get pods --namespace="$NAMESPACE" -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.phase}{"\t"}{.status.containerStatuses[0].ready}{"\n"}{end}' 2>/dev/null || true)

    if [[ -z "$pods" ]]; then
        warn "No pods found in namespace '$NAMESPACE'"
        return
    fi

    while IFS=$'\t' read -r name phase ready; do
        if [[ "$phase" == "Running" && "$ready" == "true" ]]; then
            pass "Pod '$name' is Running and Ready"
        elif [[ "$phase" == "Running" && "$ready" == "false" ]]; then
            fail "Pod '$name' is Running but not Ready"
        elif [[ "$phase" == "Pending" ]]; then
            warn "Pod '$name' is Pending"
        elif [[ "$phase" == "ContainerCreating" ]]; then
            warn "Pod '$name' is ContainerCreating"
        else
            fail "Pod '$name' is in phase: $phase"
        fi
    done <<< "$pods"
}

check_services() {
    echo ""
    echo -e "${BLUE}=== Services ===${NC}"

    local services
    services=$(kubectl get services --namespace="$NAMESPACE" -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.spec.type}{"\n"}{end}' 2>/dev/null || true)

    if [[ -z "$services" ]]; then
        warn "No services found"
        return
    fi

    while IFS=$'\t' read -r name svc_type; do
        if [[ "$svc_type" == "ClusterIP" || "$svc_type" == "NodePort" || "$svc_type" == "LoadBalancer" ]]; then
            pass "Service '$name' ($svc_type)"
        else
            fail "Service '$name' has unexpected type: $svc_type"
        fi
    done <<< "$services"
}

check_pvc() {
    echo ""
    echo -e "${BLUE}=== Persistent Volume Claims ===${NC}"

    local pvcs
    pvcs=$(kubectl get pvc --namespace="$NAMESPACE" -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.phase}{"\n"}{end}' 2>/dev/null || true)

    if [[ -z "$pvcs" ]]; then
        warn "No PVCs found (may be using emptyDir)"
        return
    fi

    while IFS=$'\t' read -r name phase; do
        if [[ "$phase" == "Bound" ]]; then
            pass "PVC '$name' is Bound"
        elif [[ "$phase" == "Pending" ]]; then
            warn "PVC '$name' is Pending (waiting for storage provisioner)"
        else
            fail "PVC '$name' is in phase: $phase"
        fi
    done <<< "$pvcs"
}

check_rbac() {
    echo ""
    echo -e "${BLUE}=== RBAC ===${NC}"

    # Check ServiceAccount
    if kubectl get serviceaccount prometheus --namespace="$NAMESPACE" &>/dev/null; then
        pass "ServiceAccount 'prometheus' exists"
    else
        warn "ServiceAccount 'prometheus' not found"
    fi

    # Check ClusterRole
    if kubectl get clusterrole prometheus &>/dev/null; then
        pass "ClusterRole 'prometheus' exists"
    else
        warn "ClusterRole 'prometheus' not found"
    fi

    # Check ClusterRoleBinding
    if kubectl get clusterrolebinding prometheus &>/dev/null; then
        pass "ClusterRoleBinding 'prometheus' exists"
    else
        warn "ClusterRoleBinding 'prometheus' not found"
    fi
}

check_configmaps() {
    echo ""
    echo -e "${BLUE}=== ConfigMaps ===${NC}"

    local expected=(
        "prometheus-config"
        "prometheus-alert-rules"
        "alertmanager-config"
        "grafana-datasource"
        "grafana-dashboard-provider"
        "grafana-dashboards"
    )

    for cm in "${expected[@]}"; do
        if kubectl get configmap "$cm" --namespace="$NAMESPACE" &>/dev/null; then
            pass "ConfigMap '$cm' exists"
        else
            warn "ConfigMap '$cm' not found"
        fi
    done
}

check_metrics_endpoint() {
    echo ""
    echo -e "${BLUE}=== Metrics Endpoint ===${NC}"

    # Check if custom exporter is responding
    local exporter_pod
    exporter_pod=$(kubectl get pods --namespace="$NAMESPACE" \
        -l app.kubernetes.io/name=custom-exporter \
        -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)

    if [[ -n "$exporter_pod" ]]; then
        info "Checking exporter pod: $exporter_pod"
        if kubectl exec "$exporter_pod" --namespace="$NAMESPACE" -- wget -qO- http://localhost:8080/health &>/dev/null; then
            pass "Custom exporter health check passed"
        else
            fail "Custom exporter health check failed"
        fi

        local metrics_response
        metrics_response=$(kubectl exec "$exporter_pod" --namespace="$NAMESPACE" \
            -- wget -qO- http://localhost:8080/metrics 2>/dev/null | head -5 || true)
        if [[ -n "$metrics_response" ]]; then
            pass "Metrics endpoint is returning data"
        else
            fail "Metrics endpoint returned no data"
        fi
    else
        warn "No custom exporter pod found"
    fi
}

check_alerts() {
    echo ""
    echo -e "${BLUE}=== Alert Rules ===${NC}"

    # Check Prometheus alert rules are loaded
    local prom_pod
    prom_pod=$(kubectl get pods --namespace="$NAMESPACE" \
        -l app.kubernetes.io/name=prometheus \
        -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)

    if [[ -n "$prom_pod" ]]; then
        info "Checking Prometheus pod: $prom_pod"

        # Test Prometheus API for rules
        local rules
        rules=$(kubectl exec "$prom_pod" --namespace="$NAMESPACE" \
            -- wget -qO- http://localhost:9090/api/v1/rules 2>/dev/null | head -1 || true)
        if [[ -n "$rules" ]]; then
            pass "Prometheus rules API is accessible"
        else
            warn "Cannot query Prometheus rules API"
        fi
    else
        warn "No Prometheus pod found"
    fi
}

# =============================================================================
# Main
# =============================================================================

main() {
    echo "========================================"
    echo -e "  ${BLUE}K8s Monitor - Verification${NC}"
    echo "========================================"
    echo "Namespace: $NAMESPACE"

    check_namespace
    check_pods
    check_services
    check_pvc
    check_rbac
    check_configmaps
    check_metrics_endpoint
    check_alerts

    echo ""
    echo "========================================"
    echo -e "  Results: ${GREEN}${PASS} passed${NC}, ${RED}${FAIL} failed${NC}"
    echo "========================================"

    if [[ $FAIL -gt 0 ]]; then
        exit 1
    fi
}

main "$@"
