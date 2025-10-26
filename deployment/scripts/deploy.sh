#!/bin/bash
# AxiomFX Deployment Script
# Deploy new version with zero-downtime

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
INSTALL_DIR="/opt/axiomfx"
BACKUP_DIR="/var/backups/axiomfx"
VERSION_FILE="${INSTALL_DIR}/.version"
LOG_FILE="/var/log/axiomfx/deploy.log"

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

echo_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# Check if running as root or with sudo
if [[ $EUID -ne 0 ]]; then
   echo_error "This script must be run as root or with sudo"
   exit 1
fi

# Parse arguments
VERSION="${1:-latest}"
SKIP_BACKUP="${2:-false}"

echo_info "Starting deployment for version: ${VERSION}"

# Step 1: Pre-deployment checks
echo_step "Running pre-deployment checks..."
"${INSTALL_DIR}/deployment/scripts/health_check.sh" --pre-deploy || {
    echo_error "Pre-deployment checks failed"
    exit 1
}

# Step 2: Backup current version
if [[ "${SKIP_BACKUP}" != "true" ]]; then
    echo_step "Creating backup of current version..."
    BACKUP_NAME="pre-deploy-$(date +%Y%m%d-%H%M%S)"
    "${INSTALL_DIR}/deployment/scripts/backup.sh" "${BACKUP_NAME}" || {
        echo_error "Backup failed"
        exit 1
    }
    echo_info "Backup created: ${BACKUP_NAME}"
else
    echo_warn "Skipping backup (not recommended)"
fi

# Step 3: Stop current services
echo_step "Stopping current services..."
cd "${INSTALL_DIR}"
docker-compose stop axiomfx

# Step 4: Pull new code
echo_step "Pulling new code..."
if [[ -d "${INSTALL_DIR}/.git" ]]; then
    cd "${INSTALL_DIR}"
    git fetch --all
    if [[ "${VERSION}" == "latest" ]]; then
        git pull origin main
    else
        git checkout "${VERSION}"
    fi
else
    echo_warn "Not a git repository, skipping code pull"
fi

# Step 5: Build new Docker images
echo_step "Building new Docker images..."
docker-compose build --no-cache axiomfx

# Step 6: Pull updated service images
echo_step "Pulling updated service images..."
docker-compose pull

# Step 7: Database migrations (if any)
echo_step "Running database migrations..."
if [[ -f "${INSTALL_DIR}/deployment/scripts/migrate.sh" ]]; then
    "${INSTALL_DIR}/deployment/scripts/migrate.sh" || {
        echo_error "Migration failed"
        exit 1
    }
else
    echo_info "No migration script found, skipping"
fi

# Step 8: Start services
echo_step "Starting services..."
docker-compose up -d

# Step 9: Wait for services to be healthy
echo_step "Waiting for services to be healthy..."
TIMEOUT=300
ELAPSED=0
INTERVAL=10

while [[ $ELAPSED -lt $TIMEOUT ]]; do
    if "${INSTALL_DIR}/deployment/scripts/health_check.sh" --silent; then
        echo_info "All services are healthy"
        break
    fi
    echo_info "Waiting for services... (${ELAPSED}s/${TIMEOUT}s)"
    sleep $INTERVAL
    ELAPSED=$((ELAPSED + INTERVAL))
done

if [[ $ELAPSED -ge $TIMEOUT ]]; then
    echo_error "Services failed to become healthy within ${TIMEOUT}s"
    echo_error "Rolling back..."
    "${INSTALL_DIR}/deployment/scripts/rollback.sh"
    exit 1
fi

# Step 10: Run post-deployment tests
echo_step "Running post-deployment tests..."
"${INSTALL_DIR}/deployment/scripts/health_check.sh" --post-deploy || {
    echo_error "Post-deployment tests failed"
    echo_error "Rolling back..."
    "${INSTALL_DIR}/deployment/scripts/rollback.sh"
    exit 1
}

# Step 11: Update version file
echo_step "Updating version file..."
echo "${VERSION}" > "${VERSION_FILE}"
echo "$(date -Iseconds)" >> "${VERSION_FILE}"

# Step 12: Cleanup old images
echo_step "Cleaning up old Docker images..."
docker image prune -f

# Step 13: Send notification
echo_step "Sending deployment notification..."
if [[ -f "${INSTALL_DIR}/deployment/scripts/notify.sh" ]]; then
    "${INSTALL_DIR}/deployment/scripts/notify.sh" "Deployment successful: ${VERSION}"
fi

echo_info "Deployment completed successfully!"
echo_info "Version: ${VERSION}"
echo_info "Timestamp: $(date -Iseconds)"
echo_info ""
echo_info "Check status: systemctl status axiomfx.service"
echo_info "View logs: docker-compose logs -f axiomfx"
