#!/bin/bash
# AxiomFX Stop Script
# Gracefully stop all services

set -euo pipefail

YELLOW='\033[1;33m'
GREEN='\033[0;32m'
NC='\033[0m'

INSTALL_DIR="/opt/axiomfx"

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

echo_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

cd "${INSTALL_DIR}"

echo_warn "Stopping AxiomFX services..."

# Stop trading engine first for graceful shutdown
echo_info "Stopping trading engine..."
docker-compose stop axiomfx

# Wait for graceful shutdown
echo_info "Waiting for graceful shutdown..."
sleep 5

# Stop other services
echo_info "Stopping supporting services..."
docker-compose stop

echo_info "All services stopped successfully!"
echo_info "Data is persisted in Docker volumes"
