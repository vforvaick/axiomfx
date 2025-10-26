#!/bin/bash
# ============================================================================
# AxiomFX InfluxDB Initialization Script
# ============================================================================
# This script sets up InfluxDB for time-series metrics
#
# Prerequisites:
#   - InfluxDB 2.x installed
#
# Usage:
#   chmod +x init_influxdb.sh
#   ./init_influxdb.sh
# ============================================================================

set -e  # Exit on error

# Configuration
INFLUX_URL="${INFLUXDB_URL:-http://localhost:8086}"
INFLUX_ORG="axiomfx"
INFLUX_BUCKET="axiomfx_metrics"
INFLUX_USERNAME="${INFLUXDB_USERNAME:-admin}"
INFLUX_PASSWORD="${INFLUXDB_PASSWORD:-changeme_secure_password}"
CONFIG_DIR="../configs"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}AxiomFX InfluxDB Initialization${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""

# Check if InfluxDB is running
echo -e "${YELLOW}[1/6] Checking InfluxDB status...${NC}"
if ! curl -s "$INFLUX_URL/health" > /dev/null 2>&1; then
    echo -e "${RED}Error: InfluxDB is not running or not accessible at $INFLUX_URL${NC}"
    echo "Please start InfluxDB: sudo systemctl start influxdb"
    exit 1
fi
echo -e "${GREEN}✓ InfluxDB is running${NC}"
echo ""

# Check if already initialized
echo -e "${YELLOW}[2/6] Checking initialization status...${NC}"
SETUP_STATUS=$(curl -s "$INFLUX_URL/api/v2/setup" | grep -o '"allowed":false' || true)

if [ -z "$SETUP_STATUS" ]; then
    echo -e "${YELLOW}  InfluxDB not yet initialized. Running setup...${NC}"
    
    # Run initial setup
    influx setup \
        --username "$INFLUX_USERNAME" \
        --password "$INFLUX_PASSWORD" \
        --org "$INFLUX_ORG" \
        --bucket "$INFLUX_BUCKET" \
        --retention 720h \
        --force
    
    echo -e "${GREEN}✓ Initial setup complete${NC}"
else
    echo -e "${GREEN}✓ InfluxDB already initialized${NC}"
fi
echo ""

# Get admin token (needed for subsequent operations)
echo -e "${YELLOW}[3/6] Getting admin token...${NC}"

# Try to get existing token
INFLUX_TOKEN=$(influx auth list --json | grep -o '"token":"[^"]*' | head -1 | cut -d'"' -f4)

if [ -z "$INFLUX_TOKEN" ]; then
    echo -e "${RED}Error: Could not retrieve admin token${NC}"
    echo "Please run: influx auth list"
    exit 1
fi

echo -e "${GREEN}✓ Token retrieved${NC}"
echo ""

# Create buckets
echo -e "${YELLOW}[4/6] Creating buckets...${NC}"

# axiomfx_metrics (30-day retention)
influx bucket create \
    --name axiomfx_metrics \
    --org "$INFLUX_ORG" \
    --retention 720h \
    --token "$INFLUX_TOKEN" 2>/dev/null || \
    echo "  Bucket axiomfx_metrics already exists"

# axiomfx_metrics_long (2-year retention)
influx bucket create \
    --name axiomfx_metrics_long \
    --org "$INFLUX_ORG" \
    --retention 17520h \
    --token "$INFLUX_TOKEN" 2>/dev/null || \
    echo "  Bucket axiomfx_metrics_long already exists"

# axiomfx_system (7-day retention)
influx bucket create \
    --name axiomfx_system \
    --org "$INFLUX_ORG" \
    --retention 168h \
    --token "$INFLUX_TOKEN" 2>/dev/null || \
    echo "  Bucket axiomfx_system already exists"

echo -e "${GREEN}✓ Buckets created${NC}"
echo ""

# Create application token (read/write access to specific buckets)
echo -e "${YELLOW}[5/6] Creating application token...${NC}"

APP_TOKEN=$(influx auth create \
    --org "$INFLUX_ORG" \
    --write-bucket axiomfx_metrics \
    --write-bucket axiomfx_system \
    --read-bucket axiomfx_metrics \
    --read-bucket axiomfx_metrics_long \
    --read-bucket axiomfx_system \
    --description "AxiomFX Application Token" \
    --json | grep -o '"token":"[^"]*' | cut -d'"' -f4)

if [ -z "$APP_TOKEN" ]; then
    echo -e "${YELLOW}  Note: Application token might already exist${NC}"
    APP_TOKEN="<use existing token or create manually>"
else
    echo -e "${GREEN}✓ Application token created${NC}"
fi
echo ""

# Apply configuration (tasks, alerts, etc.)
echo -e "${YELLOW}[6/6] Applying configuration...${NC}"

if [ -f "$CONFIG_DIR/influxdb_setup.flux" ]; then
    influx apply \
        --file "$CONFIG_DIR/influxdb_setup.flux" \
        --org "$INFLUX_ORG" \
        --token "$INFLUX_TOKEN" \
        --force 2>&1 | grep -v "Warning" || true
    
    echo -e "${GREEN}✓ Configuration applied${NC}"
else
    echo -e "${YELLOW}  Configuration file not found, skipping...${NC}"
fi
echo ""

# Verify installation
echo -e "${YELLOW}Verifying installation...${NC}"

BUCKET_COUNT=$(influx bucket list --org "$INFLUX_ORG" --json | grep -c '"name"' || echo "0")
echo -e "  Buckets created: ${GREEN}$BUCKET_COUNT${NC}"

TASK_COUNT=$(influx task list --org "$INFLUX_ORG" --json 2>/dev/null | grep -c '"name"' || echo "0")
echo -e "  Tasks created: ${GREEN}$TASK_COUNT${NC}"
echo ""

# Display connection info
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Initialization Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "${YELLOW}Connection details:${NC}"
echo -e "  URL: $INFLUX_URL"
echo -e "  Organization: $INFLUX_ORG"
echo -e "  Bucket: $INFLUX_BUCKET"
echo ""
echo -e "${YELLOW}Application token (add to .env):${NC}"
echo -e "  ${GREEN}INFLUXDB_TOKEN=$APP_TOKEN${NC}"
echo ""

# Append to .env if exists
if [ -f "../../.env" ]; then
    if ! grep -q "INFLUXDB_TOKEN" ../../.env; then
        echo "" >> ../../.env
        echo "# InfluxDB Token" >> ../../.env
        echo "INFLUXDB_TOKEN=$APP_TOKEN" >> ../../.env
        echo -e "${GREEN}✓ Token added to .env file${NC}"
    else
        echo -e "${YELLOW}  Token already in .env, update manually if needed${NC}"
    fi
fi

echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "  1. Test connection: influx ping --host $INFLUX_URL"
echo "  2. View buckets: influx bucket list --org $INFLUX_ORG"
echo "  3. View tasks: influx task list --org $INFLUX_ORG"
echo "  4. Access UI: $INFLUX_URL"
echo ""
echo -e "${YELLOW}Grafana integration:${NC}"
echo "  - Add InfluxDB data source with Flux language"
echo "  - URL: $INFLUX_URL"
echo "  - Organization: $INFLUX_ORG"
echo "  - Token: $APP_TOKEN"
echo ""
