#!/bin/bash
# ============================================================================
# AxiomFX Database Backup Script
# ============================================================================
# Creates compressed backups of PostgreSQL database
# Retains backups for 30 days
#
# Cron schedule: 0 3 * * * /path/to/backup_database.sh
# (Runs daily at 3 AM)
# ============================================================================

set -e

# Configuration
DB_NAME="axiomfx_prod"
DB_USER="axiomfx_app"
DB_PASSWORD="${AXIOMFX_DB_PASSWORD}"
DB_HOST="${AXIOMFX_DB_HOST:-localhost}"
DB_PORT="${AXIOMFX_DB_PORT:-5432}"
BACKUP_DIR="/backup/postgres"
RETENTION_DAYS=30
LOG_FILE="$BACKUP_DIR/backup.log"

# Create backup directory
mkdir -p "$BACKUP_DIR"

# Logging function
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

# Timestamp for backup file
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/axiomfx_${TIMESTAMP}.dump"

log "========================================="
log "Starting database backup"
log "========================================="

# Export password
export PGPASSWORD="$DB_PASSWORD"

# Create backup
log "Creating backup: $BACKUP_FILE"

if pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
    -Fc -f "$BACKUP_FILE" 2>&1 | tee -a "$LOG_FILE"; then
    
    # Get backup size
    BACKUP_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    log "✓ Backup completed successfully (Size: $BACKUP_SIZE)"
    
    # Compress backup (already compressed with -Fc, but verify)
    # Optional: gzip "$BACKUP_FILE"
    # BACKUP_FILE="${BACKUP_FILE}.gz"
    
else
    log "✗ Backup failed!"
    exit 1
fi

# Delete old backups
log "Removing backups older than $RETENTION_DAYS days..."

DELETED=$(find "$BACKUP_DIR" -name "axiomfx_*.dump" -mtime +$RETENTION_DAYS -delete -print | wc -l)
log "✓ Deleted $DELETED old backup(s)"

# Verify backup integrity
log "Verifying backup integrity..."

if pg_restore --list "$BACKUP_FILE" > /dev/null 2>&1; then
    log "✓ Backup integrity verified"
else
    log "✗ Backup integrity check failed!"
    exit 1
fi

# Disk space check
DISK_USAGE=$(df -h "$BACKUP_DIR" | tail -1 | awk '{print $5}' | tr -d '%')

if [ "$DISK_USAGE" -gt 90 ]; then
    log "⚠ Warning: Backup disk usage is high ($DISK_USAGE%)"
fi

log "========================================="
log "Backup completed successfully"
log "========================================="
log ""

# Optional: Upload to cloud storage (uncomment and configure)
# log "Uploading to cloud storage..."
# aws s3 cp "$BACKUP_FILE" s3://axiomfx-backups/postgres/ || \
#     log "✗ Cloud upload failed"
