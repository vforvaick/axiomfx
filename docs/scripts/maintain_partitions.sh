#!/bin/bash
# ============================================================================
# AxiomFX Partition Maintenance Script
# ============================================================================
# This script should be run monthly via cron to:
#   - Create partitions for next 3 months
#   - Clean up old partitions (optional)
#
# Cron schedule: 0 0 1 * * /path/to/maintain_partitions.sh
# (Runs at midnight on the 1st of every month)
# ============================================================================

set -e

# Configuration
DB_NAME="axiomfx_prod"
DB_USER="axiomfx_app"
DB_PASSWORD="${AXIOMFX_DB_PASSWORD}"
DB_HOST="${AXIOMFX_DB_HOST:-localhost}"
DB_PORT="${AXIOMFX_DB_PORT:-5432}"
LOG_DIR="/var/log/axiomfx"
LOG_FILE="$LOG_DIR/partition_maintenance.log"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Create log directory if not exists
mkdir -p "$LOG_DIR"

# Logging function
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

log "${GREEN}========================================${NC}"
log "${GREEN}Partition Maintenance Started${NC}"
log "${GREEN}========================================${NC}"

# Export password for psql
export PGPASSWORD="$DB_PASSWORD"

# Run maintenance function
log "${YELLOW}Running partition maintenance...${NC}"

RESULT=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT maintain_partitions();" 2>&1)

if [ $? -eq 0 ]; then
    log "${GREEN}✓ Partition maintenance completed successfully${NC}"
    log ""
    log "Results:"
    echo "$RESULT" | tee -a "$LOG_FILE"
else
    log "${RED}✗ Partition maintenance failed${NC}"
    log "Error: $RESULT"
    exit 1
fi

# Check partition sizes
log ""
log "${YELLOW}Checking partition sizes...${NC}"

LARGE_PARTITIONS=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT partition_name, pg_size_pretty(size_bytes)
     FROM v_partition_info
     WHERE size_bytes > 100 * 1024 * 1024
     ORDER BY size_bytes DESC;" 2>&1)

if [ -n "$LARGE_PARTITIONS" ] && [ "$LARGE_PARTITIONS" != " " ]; then
    log "${YELLOW}Warning: Large partitions detected (>100 MB):${NC}"
    echo "$LARGE_PARTITIONS" | tee -a "$LOG_FILE"
else
    log "${GREEN}✓ All partitions within normal size range${NC}"
fi

# Disk space check
log ""
log "${YELLOW}Checking disk space...${NC}"

DB_SIZE=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT pg_size_pretty(pg_database_size('$DB_NAME'));" 2>&1)

log "Database size: $DB_SIZE"

DISK_USAGE=$(df -h $(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SHOW data_directory;" 2>/dev/null | tr -d ' ') 2>/dev/null | tail -1 | awk '{print $5}' | tr -d '%')

if [ "$DISK_USAGE" -gt 80 ]; then
    log "${RED}✗ Warning: Disk usage is high ($DISK_USAGE%)${NC}"
else
    log "${GREEN}✓ Disk usage OK ($DISK_USAGE%)${NC}"
fi

# Summary
log ""
log "${GREEN}========================================${NC}"
log "${GREEN}Partition Maintenance Complete${NC}"
log "${GREEN}========================================${NC}"
log ""

# Optional: Send notification
if command -v mail &> /dev/null; then
    if [ "$DISK_USAGE" -gt 80 ] || [ -n "$LARGE_PARTITIONS" ]; then
        echo "Partition maintenance completed with warnings. See $LOG_FILE for details." | \
            mail -s "AxiomFX Partition Maintenance Alert" admin@example.com
    fi
fi
