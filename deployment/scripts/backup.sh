#!/bin/bash
# AxiomFX Backup Script
# Automated daily backups with rotation

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Configuration
INSTALL_DIR="/opt/axiomfx"
BACKUP_DIR="/var/backups/axiomfx"
RETENTION_DAYS=30
BACKUP_NAME="${1:-backup-$(date +%Y%m%d-%H%M%S)}"
LOG_FILE="/var/log/axiomfx/backup.log"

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

echo_info "Starting backup: ${BACKUP_NAME}"

# Create backup directory
BACKUP_PATH="${BACKUP_DIR}/${BACKUP_NAME}"
mkdir -p "${BACKUP_PATH}"/{postgres,influxdb,redis,configs,data,logs}

# Step 1: Backup PostgreSQL
echo_info "Backing up PostgreSQL..."
docker exec axiomfx-postgres pg_dumpall -U axiomfx > "${BACKUP_PATH}/postgres/dump.sql" || {
    echo_error "PostgreSQL backup failed"
    exit 1
}
gzip "${BACKUP_PATH}/postgres/dump.sql"
echo_info "PostgreSQL backup completed"

# Step 2: Backup InfluxDB
echo_info "Backing up InfluxDB..."
docker exec axiomfx-influxdb influx backup /backup/influxdb-backup -t "${INFLUXDB_TOKEN:-axiomfx-super-secret-token-change-me}" || {
    echo_error "InfluxDB backup failed"
    exit 1
}
docker cp axiomfx-influxdb:/backup/influxdb-backup "${BACKUP_PATH}/influxdb/"
echo_info "InfluxDB backup completed"

# Step 3: Backup Redis
echo_info "Backing up Redis..."
docker exec axiomfx-redis redis-cli --no-auth-warning -a "${REDIS_PASSWORD:-axiomfx2024}" SAVE || {
    echo_error "Redis backup failed"
    exit 1
}
docker cp axiomfx-redis:/data/dump.rdb "${BACKUP_PATH}/redis/" || {
    echo_warn "Redis backup warning (file may not exist yet)"
}
echo_info "Redis backup completed"

# Step 4: Backup configuration files
echo_info "Backing up configuration files..."
cp -r "${INSTALL_DIR}/config" "${BACKUP_PATH}/configs/"
cp "${INSTALL_DIR}/deployment/env/.env.production" "${BACKUP_PATH}/configs/" 2>/dev/null || true
cp "${INSTALL_DIR}/docker-compose.yml" "${BACKUP_PATH}/configs/"
echo_info "Configuration backup completed"

# Step 5: Backup data files (Parquet, CSV)
echo_info "Backing up data files..."
if [[ -d "${INSTALL_DIR}/data" ]]; then
    rsync -a --exclude='*.tmp' "${INSTALL_DIR}/data/" "${BACKUP_PATH}/data/" || {
        echo_warn "Data backup warning (directory may be empty)"
    }
fi
echo_info "Data backup completed"

# Step 6: Backup recent logs
echo_info "Backing up recent logs..."
if [[ -d "${INSTALL_DIR}/logs" ]]; then
    find "${INSTALL_DIR}/logs" -name "*.log" -mtime -7 -exec cp {} "${BACKUP_PATH}/logs/" \; 2>/dev/null || true
fi
echo_info "Log backup completed"

# Step 7: Create backup metadata
echo_info "Creating backup metadata..."
cat > "${BACKUP_PATH}/metadata.txt" << EOF
Backup Name: ${BACKUP_NAME}
Timestamp: $(date -Iseconds)
Hostname: $(hostname)
AxiomFX Version: $(cat "${INSTALL_DIR}/.version" 2>/dev/null || echo "unknown")
Docker Compose Version: $(docker-compose version --short)
Services Status:
$(docker-compose -f "${INSTALL_DIR}/docker-compose.yml" ps --format json 2>/dev/null || echo "N/A")
EOF

# Step 8: Calculate backup size
BACKUP_SIZE=$(du -sh "${BACKUP_PATH}" | cut -f1)
echo_info "Backup size: ${BACKUP_SIZE}"

# Step 9: Create checksum
echo_info "Creating checksums..."
cd "${BACKUP_PATH}"
find . -type f -exec sha256sum {} \; > checksums.sha256
cd - > /dev/null

# Step 10: Compress backup
echo_info "Compressing backup..."
tar -czf "${BACKUP_DIR}/${BACKUP_NAME}.tar.gz" -C "${BACKUP_DIR}" "${BACKUP_NAME}" || {
    echo_error "Backup compression failed"
    exit 1
}
rm -rf "${BACKUP_PATH}"
COMPRESSED_SIZE=$(du -sh "${BACKUP_DIR}/${BACKUP_NAME}.tar.gz" | cut -f1)
echo_info "Compressed size: ${COMPRESSED_SIZE}"

# Step 11: Verify backup
echo_info "Verifying backup..."
tar -tzf "${BACKUP_DIR}/${BACKUP_NAME}.tar.gz" > /dev/null || {
    echo_error "Backup verification failed"
    exit 1
}

# Step 12: Rotate old backups
echo_info "Rotating old backups (keeping last ${RETENTION_DAYS} days)..."
find "${BACKUP_DIR}" -name "backup-*.tar.gz" -mtime +${RETENTION_DAYS} -delete || {
    echo_warn "Backup rotation warning"
}

# Step 13: List recent backups
echo_info "Recent backups:"
ls -lh "${BACKUP_DIR}" | grep "backup-.*\.tar\.gz" | tail -n 5

# Step 14: Upload to remote storage (if configured)
if [[ -f "${INSTALL_DIR}/deployment/scripts/upload_backup.sh" ]]; then
    echo_info "Uploading to remote storage..."
    "${INSTALL_DIR}/deployment/scripts/upload_backup.sh" "${BACKUP_DIR}/${BACKUP_NAME}.tar.gz" || {
        echo_warn "Remote upload failed (continuing anyway)"
    }
fi

echo_info "Backup completed successfully: ${BACKUP_NAME}.tar.gz"
echo_info "Location: ${BACKUP_DIR}/${BACKUP_NAME}.tar.gz"

# Send notification
if [[ -f "${INSTALL_DIR}/deployment/scripts/notify.sh" ]]; then
    "${INSTALL_DIR}/deployment/scripts/notify.sh" "Backup completed: ${BACKUP_NAME} (${COMPRESSED_SIZE})"
fi
