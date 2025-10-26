#!/bin/bash
# AxiomFX Restore Script
# Restore from backup

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Configuration
INSTALL_DIR="/opt/axiomfx"
BACKUP_DIR="/var/backups/axiomfx"
LOG_FILE="/var/log/axiomfx/restore.log"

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

# Check arguments
if [[ $# -lt 1 ]]; then
    echo_error "Usage: $0 <backup-name>"
    echo_info "Available backups:"
    ls -1 "${BACKUP_DIR}" | grep "\.tar\.gz$"
    exit 1
fi

BACKUP_NAME="$1"
BACKUP_FILE="${BACKUP_DIR}/${BACKUP_NAME}"

# Remove .tar.gz if provided
BACKUP_FILE="${BACKUP_FILE%.tar.gz}.tar.gz"

if [[ ! -f "${BACKUP_FILE}" ]]; then
    echo_error "Backup file not found: ${BACKUP_FILE}"
    exit 1
fi

echo_warn "WARNING: This will restore from backup and overwrite current data!"
echo_warn "Backup file: ${BACKUP_FILE}"
read -p "Are you sure you want to continue? (yes/no): " -r
if [[ ! $REPLY =~ ^[Yy]es$ ]]; then
    echo_info "Restore cancelled"
    exit 0
fi

echo_info "Starting restore from: ${BACKUP_FILE}"

# Step 1: Stop services
echo_info "Stopping services..."
cd "${INSTALL_DIR}"
docker-compose stop

# Step 2: Extract backup
echo_info "Extracting backup..."
RESTORE_TEMP="${BACKUP_DIR}/restore-temp-$(date +%s)"
mkdir -p "${RESTORE_TEMP}"
tar -xzf "${BACKUP_FILE}" -C "${RESTORE_TEMP}" || {
    echo_error "Failed to extract backup"
    exit 1
}

# Find the extracted directory
BACKUP_EXTRACT=$(find "${RESTORE_TEMP}" -mindepth 1 -maxdepth 1 -type d | head -n 1)

# Step 3: Verify backup integrity
echo_info "Verifying backup integrity..."
cd "${BACKUP_EXTRACT}"
if [[ -f checksums.sha256 ]]; then
    sha256sum -c checksums.sha256 || {
        echo_error "Backup integrity check failed"
        exit 1
    }
    echo_info "Integrity check passed"
else
    echo_warn "No checksum file found, skipping integrity check"
fi
cd - > /dev/null

# Step 4: Restore PostgreSQL
echo_info "Restoring PostgreSQL..."
docker-compose start postgres
sleep 10
if [[ -f "${BACKUP_EXTRACT}/postgres/dump.sql.gz" ]]; then
    gunzip -c "${BACKUP_EXTRACT}/postgres/dump.sql.gz" | docker exec -i axiomfx-postgres psql -U axiomfx || {
        echo_error "PostgreSQL restore failed"
        exit 1
    }
    echo_info "PostgreSQL restored successfully"
else
    echo_warn "PostgreSQL backup not found, skipping"
fi

# Step 5: Restore InfluxDB
echo_info "Restoring InfluxDB..."
docker-compose start influxdb
sleep 15
if [[ -d "${BACKUP_EXTRACT}/influxdb" ]]; then
    docker cp "${BACKUP_EXTRACT}/influxdb/." axiomfx-influxdb:/backup/restore/
    docker exec axiomfx-influxdb influx restore /backup/restore/ || {
        echo_error "InfluxDB restore failed"
        exit 1
    }
    echo_info "InfluxDB restored successfully"
else
    echo_warn "InfluxDB backup not found, skipping"
fi

# Step 6: Restore Redis
echo_info "Restoring Redis..."
docker-compose start redis
sleep 5
if [[ -f "${BACKUP_EXTRACT}/redis/dump.rdb" ]]; then
    docker cp "${BACKUP_EXTRACT}/redis/dump.rdb" axiomfx-redis:/data/
    docker-compose restart redis
    echo_info "Redis restored successfully"
else
    echo_warn "Redis backup not found, skipping"
fi

# Step 7: Restore configuration files
echo_info "Restoring configuration files..."
if [[ -d "${BACKUP_EXTRACT}/configs" ]]; then
    cp -r "${BACKUP_EXTRACT}/configs/config" "${INSTALL_DIR}/" 2>/dev/null || true
    cp "${BACKUP_EXTRACT}/configs/.env.production" "${INSTALL_DIR}/deployment/env/" 2>/dev/null || true
    echo_info "Configuration restored successfully"
else
    echo_warn "Configuration backup not found, skipping"
fi

# Step 8: Restore data files
echo_info "Restoring data files..."
if [[ -d "${BACKUP_EXTRACT}/data" ]]; then
    mkdir -p "${INSTALL_DIR}/data"
    rsync -a "${BACKUP_EXTRACT}/data/" "${INSTALL_DIR}/data/"
    chown -R axiomfx:axiomfx "${INSTALL_DIR}/data"
    echo_info "Data files restored successfully"
else
    echo_warn "Data backup not found, skipping"
fi

# Step 9: Start all services
echo_info "Starting all services..."
docker-compose up -d

# Step 10: Wait for services to be healthy
echo_info "Waiting for services to be healthy..."
sleep 30
"${INSTALL_DIR}/deployment/scripts/health_check.sh" || {
    echo_error "Services are not healthy after restore"
    exit 1
}

# Step 11: Cleanup
echo_info "Cleaning up temporary files..."
rm -rf "${RESTORE_TEMP}"

echo_info "Restore completed successfully!"
echo_info "Restored from: ${BACKUP_FILE}"
echo_info "Timestamp: $(date -Iseconds)"

# Send notification
if [[ -f "${INSTALL_DIR}/deployment/scripts/notify.sh" ]]; then
    "${INSTALL_DIR}/deployment/scripts/notify.sh" "Restore completed from: ${BACKUP_NAME}"
fi
