#!/bin/bash
# ============================================================================
# AxiomFX PostgreSQL Database Initialization Script
# ============================================================================
# This script sets up the complete PostgreSQL database for AxiomFX
# 
# Prerequisites:
#   - PostgreSQL 15+ installed
#   - User with CREATEDB privileges
#
# Usage:
#   chmod +x init_postgres.sh
#   ./init_postgres.sh
# ============================================================================

set -e  # Exit on error

# Configuration
DB_NAME="axiomfx_prod"
DB_USER="axiomfx_app"
DB_PASSWORD="${AXIOMFX_DB_PASSWORD:-changeme_secure_password}"
DB_HOST="${AXIOMFX_DB_HOST:-localhost}"
DB_PORT="${AXIOMFX_DB_PORT:-5432}"
SCHEMA_DIR="../schemas"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}AxiomFX Database Initialization${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""

# Check if PostgreSQL is running
echo -e "${YELLOW}[1/8] Checking PostgreSQL status...${NC}"
if ! pg_isready -h "$DB_HOST" -p "$DB_PORT" > /dev/null 2>&1; then
    echo -e "${RED}Error: PostgreSQL is not running or not accessible${NC}"
    echo "Please start PostgreSQL: sudo systemctl start postgresql"
    exit 1
fi
echo -e "${GREEN}✓ PostgreSQL is running${NC}"
echo ""

# Create database user if doesn't exist
echo -e "${YELLOW}[2/8] Creating database user...${NC}"
psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -tc \
    "SELECT 1 FROM pg_user WHERE usename = '$DB_USER'" | grep -q 1 || \
    psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -c \
    "CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';"
echo -e "${GREEN}✓ User $DB_USER ready${NC}"
echo ""

# Create database if doesn't exist
echo -e "${YELLOW}[3/8] Creating database...${NC}"
psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -tc \
    "SELECT 1 FROM pg_database WHERE datname = '$DB_NAME'" | grep -q 1 || \
    psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -c \
    "CREATE DATABASE $DB_NAME OWNER $DB_USER;"
echo -e "${GREEN}✓ Database $DB_NAME ready${NC}"
echo ""

# Grant privileges
echo -e "${YELLOW}[4/8] Granting privileges...${NC}"
psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -d "$DB_NAME" -c \
    "GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;"
psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -d "$DB_NAME" -c \
    "GRANT ALL PRIVILEGES ON SCHEMA public TO $DB_USER;"
echo -e "${GREEN}✓ Privileges granted${NC}"
echo ""

# Create initial schema
echo -e "${YELLOW}[5/8] Creating tables and indexes...${NC}"
export PGPASSWORD="$DB_PASSWORD"
psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
    -f "$SCHEMA_DIR/001_initial_schema.sql" 2>&1 | grep -v "NOTICE"
echo -e "${GREEN}✓ Tables and indexes created${NC}"
echo ""

# Create partitions
echo -e "${YELLOW}[6/8] Creating partitions...${NC}"
psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
    -f "$SCHEMA_DIR/002_create_partitions.sql" 2>&1 | grep -v "NOTICE"
echo -e "${GREEN}✓ Partitions created${NC}"
echo ""

# Verify installation
echo -e "${YELLOW}[7/8] Verifying installation...${NC}"
TABLE_COUNT=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public';")
echo -e "  Tables created: ${GREEN}$TABLE_COUNT${NC}"

PARTITION_COUNT=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT COUNT(*) FROM pg_class WHERE relkind = 'r' AND relname LIKE '%_2024%';")
echo -e "  Partitions created: ${GREEN}$PARTITION_COUNT${NC}"

INDEX_COUNT=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c \
    "SELECT COUNT(*) FROM pg_indexes WHERE schemaname = 'public';")
echo -e "  Indexes created: ${GREEN}$INDEX_COUNT${NC}"
echo ""

# Create connection string
echo -e "${YELLOW}[8/8] Configuration...${NC}"
CONNECTION_STRING="postgresql://$DB_USER:$DB_PASSWORD@$DB_HOST:$DB_PORT/$DB_NAME"
echo -e "  ${GREEN}Database initialized successfully!${NC}"
echo ""
echo -e "${YELLOW}Connection details:${NC}"
echo -e "  Host: $DB_HOST"
echo -e "  Port: $DB_PORT"
echo -e "  Database: $DB_NAME"
echo -e "  User: $DB_USER"
echo ""
echo -e "${YELLOW}Connection string (add to .env):${NC}"
echo -e "  ${GREEN}DATABASE_URL=$CONNECTION_STRING${NC}"
echo ""

# Optional: Create .env file
read -p "Create .env file with connection string? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    cat > ../../.env << EOF
# AxiomFX Database Configuration
DATABASE_URL=$CONNECTION_STRING

# InfluxDB Configuration
INFLUXDB_URL=http://localhost:8086
INFLUXDB_ORG=axiomfx
INFLUXDB_TOKEN=your_influxdb_token_here

# Redis Configuration
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0

# Application Configuration
ENVIRONMENT=development
LOG_LEVEL=INFO
EOF
    echo -e "${GREEN}✓ .env file created${NC}"
fi

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Initialization Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "  1. Initialize InfluxDB: ./init_influxdb.sh"
echo "  2. Start Redis: sudo systemctl start redis"
echo "  3. Test connection: psql $CONNECTION_STRING"
echo ""
echo -e "${YELLOW}Automated maintenance:${NC}"
echo "  Add to crontab: 0 0 1 * * $PWD/maintain_partitions.sh"
echo ""
