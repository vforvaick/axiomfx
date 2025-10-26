#!/bin/bash
# AxiomFX Health Check Script
# Comprehensive system health verification

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Configuration
INSTALL_DIR="/opt/axiomfx"
LOG_FILE="/var/log/axiomfx/health.log"
ALERT_THRESHOLD=3  # Number of failed checks before alerting

# Parse arguments
MODE="${1:---full}"
SILENT=false

if [[ "${MODE}" == "--silent" ]]; then
    SILENT=true
fi

# Logging
if [[ "${SILENT}" == "false" ]]; then
    exec > >(tee -a "${LOG_FILE}") 2>&1
fi

echo_info() {
    if [[ "${SILENT}" == "false" ]]; then
        echo -e "${GREEN}[✓]${NC} $1"
    fi
}

echo_warn() {
    if [[ "${SILENT}" == "false" ]]; then
        echo -e "${YELLOW}[⚠]${NC} $1"
    fi
}

echo_error() {
    echo -e "${RED}[✗]${NC} $1" >&2
}

# Health check functions
check_docker() {
    if ! docker info &> /dev/null; then
        echo_error "Docker daemon is not running"
        return 1
    fi
    echo_info "Docker daemon is running"
    return 0
}

check_postgres() {
    if docker exec axiomfx-postgres pg_isready -U axiomfx &> /dev/null; then
        echo_info "PostgreSQL is healthy"
        return 0
    else
        echo_error "PostgreSQL is not responding"
        return 1
    fi
}

check_influxdb() {
    if docker exec axiomfx-influxdb influx ping &> /dev/null; then
        echo_info "InfluxDB is healthy"
        return 0
    else
        echo_error "InfluxDB is not responding"
        return 1
    fi
}

check_redis() {
    if docker exec axiomfx-redis redis-cli --no-auth-warning -a "${REDIS_PASSWORD:-axiomfx2024}" ping &> /dev/null; then
        echo_info "Redis is healthy"
        return 0
    else
        echo_error "Redis is not responding"
        return 1
    fi
}

check_grafana() {
    if curl -sf http://localhost:3000/api/health > /dev/null; then
        echo_info "Grafana is healthy"
        return 0
    else
        echo_error "Grafana is not responding"
        return 1
    fi
}

check_axiomfx() {
    if docker ps --format '{{.Names}}' | grep -q axiomfx-engine; then
        CONTAINER_STATUS=$(docker inspect --format='{{.State.Status}}' axiomfx-engine)
        if [[ "${CONTAINER_STATUS}" == "running" ]]; then
            echo_info "AxiomFX trading engine is running"
            return 0
        else
            echo_error "AxiomFX trading engine is not running (status: ${CONTAINER_STATUS})"
            return 1
        fi
    else
        echo_error "AxiomFX trading engine container not found"
        return 1
    fi
}

check_disk_space() {
    DISK_USAGE=$(df -h / | awk 'NR==2 {print $5}' | sed 's/%//')
    if [[ ${DISK_USAGE} -lt 80 ]]; then
        echo_info "Disk space is adequate (${DISK_USAGE}% used)"
        return 0
    elif [[ ${DISK_USAGE} -lt 90 ]]; then
        echo_warn "Disk space is running low (${DISK_USAGE}% used)"
        return 0
    else
        echo_error "Disk space is critically low (${DISK_USAGE}% used)"
        return 1
    fi
}

check_memory() {
    MEM_AVAILABLE=$(free -m | awk 'NR==2 {print $7}')
    if [[ ${MEM_AVAILABLE} -gt 1000 ]]; then
        echo_info "Memory is adequate (${MEM_AVAILABLE}MB available)"
        return 0
    elif [[ ${MEM_AVAILABLE} -gt 500 ]]; then
        echo_warn "Memory is running low (${MEM_AVAILABLE}MB available)"
        return 0
    else
        echo_error "Memory is critically low (${MEM_AVAILABLE}MB available)"
        return 1
    fi
}

check_cpu() {
    CPU_LOAD=$(uptime | awk -F'load average:' '{print $2}' | awk '{print $1}' | sed 's/,//')
    CPU_CORES=$(nproc)
    CPU_PERCENT=$(echo "scale=2; ($CPU_LOAD / $CPU_CORES) * 100" | bc)
    
    if (( $(echo "$CPU_PERCENT < 80" | bc -l) )); then
        echo_info "CPU load is normal (${CPU_PERCENT}%)"
        return 0
    elif (( $(echo "$CPU_PERCENT < 95" | bc -l) )); then
        echo_warn "CPU load is high (${CPU_PERCENT}%)"
        return 0
    else
        echo_error "CPU load is critical (${CPU_PERCENT}%)"
        return 1
    fi
}

check_network() {
    if ping -c 1 -W 2 8.8.8.8 &> /dev/null; then
        echo_info "Network connectivity is available"
        return 0
    else
        echo_error "Network connectivity is unavailable"
        return 1
    fi
}

check_docker_volumes() {
    VOLUMES=("axiomfx_postgres_data" "axiomfx_influxdb_data" "axiomfx_redis_data" "axiomfx_grafana_data")
    for volume in "${VOLUMES[@]}"; do
        if docker volume inspect "${volume}" &> /dev/null; then
            echo_info "Volume ${volume} exists"
        else
            echo_error "Volume ${volume} is missing"
            return 1
        fi
    done
    return 0
}

check_logs() {
    # Check for critical errors in recent logs
    ERROR_COUNT=$(docker logs axiomfx-engine --since 5m 2>&1 | grep -i "error\|critical\|fatal" | wc -l)
    if [[ ${ERROR_COUNT} -eq 0 ]]; then
        echo_info "No critical errors in recent logs"
        return 0
    elif [[ ${ERROR_COUNT} -lt 5 ]]; then
        echo_warn "Found ${ERROR_COUNT} errors in recent logs"
        return 0
    else
        echo_error "Found ${ERROR_COUNT} critical errors in recent logs"
        return 1
    fi
}

# Main health check
main() {
    FAILED_CHECKS=0
    
    if [[ "${MODE}" == "--monitor" ]]; then
        # Continuous monitoring mode
        while true; do
            FAILED_CHECKS=0
            
            check_docker || ((FAILED_CHECKS++))
            check_postgres || ((FAILED_CHECKS++))
            check_influxdb || ((FAILED_CHECKS++))
            check_redis || ((FAILED_CHECKS++))
            check_grafana || ((FAILED_CHECKS++))
            check_axiomfx || ((FAILED_CHECKS++))
            check_disk_space || ((FAILED_CHECKS++))
            check_memory || ((FAILED_CHECKS++))
            check_cpu || ((FAILED_CHECKS++))
            
            if [[ ${FAILED_CHECKS} -ge ${ALERT_THRESHOLD} ]]; then
                echo_error "Health check failed: ${FAILED_CHECKS} checks failed"
                if [[ -f "${INSTALL_DIR}/deployment/scripts/notify.sh" ]]; then
                    "${INSTALL_DIR}/deployment/scripts/notify.sh" "⚠️ AxiomFX Health Alert: ${FAILED_CHECKS} checks failed"
                fi
            fi
            
            sleep 60
        done
    else
        # One-time health check
        echo_info "Running AxiomFX health check..."
        echo_info "Timestamp: $(date -Iseconds)"
        echo ""
        
        check_docker || ((FAILED_CHECKS++))
        check_postgres || ((FAILED_CHECKS++))
        check_influxdb || ((FAILED_CHECKS++))
        check_redis || ((FAILED_CHECKS++))
        check_grafana || ((FAILED_CHECKS++))
        check_axiomfx || ((FAILED_CHECKS++))
        check_docker_volumes || ((FAILED_CHECKS++))
        check_disk_space || ((FAILED_CHECKS++))
        check_memory || ((FAILED_CHECKS++))
        check_cpu || ((FAILED_CHECKS++))
        check_network || ((FAILED_CHECKS++))
        check_logs || ((FAILED_CHECKS++))
        
        echo ""
        if [[ ${FAILED_CHECKS} -eq 0 ]]; then
            echo_info "All health checks passed ✓"
            exit 0
        else
            echo_error "Health check failed: ${FAILED_CHECKS} checks failed ✗"
            exit 1
        fi
    fi
}

# Pre-install check
if [[ "${MODE}" == "--pre-install" ]]; then
    echo_info "Running pre-installation checks..."
    check_disk_space || exit 1
    check_memory || exit 1
    check_network || exit 1
    echo_info "Pre-installation checks passed"
    exit 0
fi

# Pre-deploy check
if [[ "${MODE}" == "--pre-deploy" ]]; then
    echo_info "Running pre-deployment checks..."
    check_docker || exit 1
    check_postgres || exit 1
    check_influxdb || exit 1
    check_redis || exit 1
    check_disk_space || exit 1
    check_memory || exit 1
    echo_info "Pre-deployment checks passed"
    exit 0
fi

# Post-deploy check
if [[ "${MODE}" == "--post-deploy" ]]; then
    echo_info "Running post-deployment checks..."
    sleep 30  # Wait for services to stabilize
    check_docker || exit 1
    check_postgres || exit 1
    check_influxdb || exit 1
    check_redis || exit 1
    check_grafana || exit 1
    check_axiomfx || exit 1
    echo_info "Post-deployment checks passed"
    exit 0
fi

# Run main health check
main
