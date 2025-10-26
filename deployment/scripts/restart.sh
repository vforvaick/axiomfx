#!/bin/bash
# AxiomFX Restart Script
# Restart all services

set -euo pipefail

GREEN='\033[0;32m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

echo_info "Restarting AxiomFX services..."

# Stop services
"${SCRIPT_DIR}/stop.sh"

# Wait
sleep 5

# Start services
"${SCRIPT_DIR}/start.sh"

echo_info "Restart completed successfully!"
