#!/bin/bash
# AxiomFX Start Script
# Start all services

set -euo pipefail

GREEN='\033[0;32m'
NC='\033[0m'

INSTALL_DIR="/opt/axiomfx"

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

cd "${INSTALL_DIR}"

echo_info "Starting AxiomFX services..."
docker-compose up -d

echo_info "Waiting for services to be ready..."
sleep 10

echo_info "Checking service health..."
docker-compose ps

echo_info "Services started successfully!"
echo_info ""
echo_info "Access Grafana: http://localhost:3000"
echo_info "Access InfluxDB: http://localhost:8086"
echo_info ""
echo_info "View logs: docker-compose logs -f"
