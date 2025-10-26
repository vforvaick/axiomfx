#!/bin/bash
# ============================================================================
# AxiomFX Database Restore Script
# ============================================================================
# Restores PostgreSQL database from backup
#
# Usage:
#   ./restore_database.sh /backup/postgres/axiomfx_20241026.dump
# ============================================================================

set -e

# Configuration
DB_NAME="axiomfx_prod"
DB_USER="axiomfx_app"
DB_PASSWORD="${AXIOMFX_DB_PASSWORD}"
DB_HOST="${AXIOMFX_DB_HOST:-localhost}"
DB_PORT="${AXIOMFX_DB_PORT:-5432}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Check arguments
if [ $# -ne 1 ]; then
    echo -e "${RED}Usage: $0 <backup_file>${NC}"
    echo "Example: $0 /backup/postgres/axiomfx_20241026.dump"
    exit 1
fi

BACKUP_FILE="$1"

# Verify backup file exists
if [ ! -f "$BACKUP_FILE" ]; then
    echo -e "${RED}Error: Backup file not found: $BACKUP_FILE${NC}"
    exit 1
fi

echo -e "${YELLOW}========================================${NC}"
echo -e "${YELLOW}AxiomFX Database Restore${NC}"
echo -e "${YELLOW}========================================${NC}"
echo ""
echo -e "${YELLOW}⚠  WARNING: This will DROP and recreate the database!${NC}"
echo -e "${YELLOW}   All existing data will be lost.${NC}"
echo ""
echo -e "Backup file: ${GREEN}$BACKUP_FILE${NC}"
echo -e "Database: ${GREEN}$DB_NAME${NC}"
echo ""

# Confirmation
read -p "Are you sure you want to continue? (type 'YES' to confirm): " CONFIRM

if [ "$CONFIRM" != "YES" ]; then
    echo -e "${YELLOW}Restore cancelled${NC}"
    exit 0
fi

echo ""
echo -e "${YELLOW}[1/5] Verifying backup integrity...${NC}"

export PGPASSWORD="$DB_PASSWORD"

if pg_restore --list "$BACKUP_FILE" > /dev/null 2>&1; then
    echo -e "${GREEN}✓ Backup file is valid${NC}"
else
    echo -e "${RED}✗ Invalid backup file${NC}"
    exit 1
fi

echo ""
echo -e "${YELLOW}[2/5] Terminating active connections...${NC}"

psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DB_NAME';" \
    2>/dev/null || true

echo -e "${GREEN}✓ Connections terminated${NC}"

echo ""
echo -e "${YELLOW}[3/5] Dropping existing database...${NC}"

psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -c \
    "DROP DATABASE IF EXISTS $DB_NAME;" 2>&1

echo -e "${GREEN}✓ Database dropped${NC}"

echo ""
echo -e "${YELLOW}[4/5] Creating fresh database...${NC}"

psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -c \
    "CREATE DATABASE $DB_NAME OWNER $DB_USER;" 2>&1

echo -e "${GREEN}✓ Database created${NC}"

echo ""
echo -e "${YELLOW}[5/5] Restoring from backup...${NC}"

if pg_restore -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
    --no-owner --no-privileges "$BACKUP_FILE" 2>&1 | grep -v "WARNING"; then
    
    echo -e "${GREEN}✓ Restore completed successfully${NC}"
else
    echo -e "${RED}✗ Restore failed!${NC}"
    exit 1
fi

echo ""
echo -e "${YELLOW}Verifying restore...${NC}"

TABLE_COUNT=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public';")

echo -e "  Tables restored: ${GREEN}$TABLE_COUNT${NC}"

TRADE_COUNT=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT COUNT(*) FROM trades;" 2>/dev/null || echo "0")

echo -e "  Trade records: ${GREEN}$TRADE_COUNT${NC}"

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Restore Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
