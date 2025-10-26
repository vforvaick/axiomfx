#!/bin/bash
# AxiomFX Rollback Script
# Rollback to previous version

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Configuration
INSTALL_DIR="/opt/axiomfx"
BACKUP_DIR="/var/backups/axiomfx"
LOG_FILE="/var/log/axiomfx/rollback.log"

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

echo_warn "Starting rollback procedure..."

# Find the most recent pre-deploy backup
LATEST_BACKUP=$(find "${BACKUP_DIR}" -name "pre-deploy-*.tar.gz" -type f -printf '%T@ %p\n' | sort -rn | head -n 1 | cut -d' ' -f2-)

if [[ -z "${LATEST_BACKUP}" ]]; then
    echo_error "No pre-deploy backup found"
    echo_error "Available backups:"
    ls -lh "${BACKUP_DIR}"/*.tar.gz 2>/dev/null || echo "No backups available"
    exit 1
fi

BACKUP_NAME=$(basename "${LATEST_BACKUP}")
echo_info "Rolling back to: ${BACKUP_NAME}"

# Confirm rollback
read -p "Are you sure you want to rollback? (yes/no): " -r
if [[ ! $REPLY =~ ^[Yy]es$ ]]; then
    echo_info "Rollback cancelled"
    exit 0
fi

# Execute rollback via restore
echo_info "Executing rollback..."
"${INSTALL_DIR}/deployment/scripts/restore.sh" "${BACKUP_NAME}" || {
    echo_error "Rollback failed"
    exit 1
}

echo_info "Rollback completed successfully!"

# Send notification
if [[ -f "${INSTALL_DIR}/deployment/scripts/notify.sh" ]]; then
    "${INSTALL_DIR}/deployment/scripts/notify.sh" "Rollback completed to: ${BACKUP_NAME}"
fi
