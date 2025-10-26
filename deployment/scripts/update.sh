#!/bin/bash
# AxiomFX Update Script
# Update system and dependencies

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Configuration
INSTALL_DIR="/opt/axiomfx"
LOG_FILE="/var/log/axiomfx/update.log"

# Logging
exec > >(tee -a "${LOG_FILE}") 2>&1

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

echo_warn() {
    echo -e "${YELLOW}[WARN]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

echo_error() {
    echo -e "${RED}[ERROR]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   echo_error "This script must be run as root"
   exit 1
fi

echo_info "Starting system update..."

# Step 1: Backup before update
echo_info "Creating backup before update..."
"${INSTALL_DIR}/deployment/scripts/backup.sh" "pre-update-$(date +%Y%m%d-%H%M%S)" || {
    echo_error "Backup failed"
    exit 1
}

# Step 2: Update system packages
echo_info "Updating system packages..."
apt-get update -y
apt-get upgrade -y
apt-get dist-upgrade -y
apt-get autoremove -y
apt-get autoclean -y

# Step 3: Update Docker
echo_info "Checking Docker version..."
DOCKER_VERSION=$(docker version --format '{{.Server.Version}}')
echo_info "Current Docker version: ${DOCKER_VERSION}"

# Step 4: Update Docker Compose
echo_info "Checking Docker Compose version..."
COMPOSE_VERSION=$(docker-compose version --short)
echo_info "Current Docker Compose version: ${COMPOSE_VERSION}"

# Step 5: Pull latest images
echo_info "Pulling latest Docker images..."
cd "${INSTALL_DIR}"
docker-compose pull

# Step 6: Restart services with new images
echo_info "Restarting services with updated images..."
docker-compose up -d

# Step 7: Wait for services to be healthy
echo_info "Waiting for services to be healthy..."
sleep 30
"${INSTALL_DIR}/deployment/scripts/health_check.sh" || {
    echo_error "Services are not healthy after update"
    echo_error "Rolling back..."
    LATEST_BACKUP=$(ls -t "${BACKUP_DIR}" | grep "pre-update" | head -n 1)
    if [[ -n "${LATEST_BACKUP}" ]]; then
        "${INSTALL_DIR}/deployment/scripts/restore.sh" "${LATEST_BACKUP}"
    fi
    exit 1
}

# Step 8: Cleanup old images and containers
echo_info "Cleaning up old images and containers..."
docker system prune -f

# Step 9: Update systemd services if changed
echo_info "Updating systemd services..."
if [[ -f "${INSTALL_DIR}/deployment/systemd/axiomfx.service" ]]; then
    cp "${INSTALL_DIR}/deployment/systemd/"*.service /etc/systemd/system/
    cp "${INSTALL_DIR}/deployment/systemd/"*.timer /etc/systemd/system/
    systemctl daemon-reload
fi

# Step 10: Check for kernel updates
echo_info "Checking for kernel updates..."
if [[ -f /var/run/reboot-required ]]; then
    echo_warn "System reboot is required for kernel updates"
    echo_warn "Please schedule a maintenance window to reboot the system"
    cat /var/run/reboot-required.pkgs 2>/dev/null || true
fi

echo_info "Update completed successfully!"
echo_info "Timestamp: $(date -Iseconds)"

# Send notification
if [[ -f "${INSTALL_DIR}/deployment/scripts/notify.sh" ]]; then
    "${INSTALL_DIR}/deployment/scripts/notify.sh" "System update completed successfully"
fi
