#!/bin/bash
# AxiomFX Installation Script
# First-time installation on Ubuntu 22.04 LTS

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
INSTALL_DIR="/opt/axiomfx"
SERVICE_USER="axiomfx"
SERVICE_GROUP="axiomfx"
BACKUP_DIR="/var/backups/axiomfx"

# Logging
LOG_FILE="/var/log/axiomfx-install.log"
exec > >(tee -a "${LOG_FILE}") 2>&1

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

echo_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

echo_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   echo_error "This script must be run as root"
   exit 1
fi

echo_info "Starting AxiomFX installation..."

# Step 1: Update system
echo_info "Updating system packages..."
apt-get update -y
apt-get upgrade -y

# Step 2: Install dependencies
echo_info "Installing system dependencies..."
apt-get install -y \
    curl \
    wget \
    git \
    build-essential \
    python3.11 \
    python3.11-venv \
    python3-pip \
    postgresql-client \
    redis-tools \
    ufw \
    fail2ban \
    logrotate \
    cron \
    ca-certificates \
    gnupg \
    lsb-release

# Step 3: Install Docker
echo_info "Installing Docker..."
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com -o get-docker.sh
    sh get-docker.sh
    rm get-docker.sh
    systemctl enable docker
    systemctl start docker
else
    echo_info "Docker already installed"
fi

# Step 4: Install Docker Compose
echo_info "Installing Docker Compose..."
if ! command -v docker-compose &> /dev/null; then
    DOCKER_COMPOSE_VERSION="v2.24.5"
    curl -L "https://github.com/docker/compose/releases/download/${DOCKER_COMPOSE_VERSION}/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
    ln -sf /usr/local/bin/docker-compose /usr/bin/docker-compose
else
    echo_info "Docker Compose already installed"
fi

# Step 5: Create system user
echo_info "Creating system user..."
if ! id "${SERVICE_USER}" &>/dev/null; then
    groupadd -r "${SERVICE_GROUP}"
    useradd -r -g "${SERVICE_GROUP}" -d "${INSTALL_DIR}" -s /bin/bash "${SERVICE_USER}"
    usermod -aG docker "${SERVICE_USER}"
else
    echo_info "User ${SERVICE_USER} already exists"
fi

# Step 6: Create directories
echo_info "Creating directory structure..."
mkdir -p "${INSTALL_DIR}"/{data,logs,config,deployment}
mkdir -p "${BACKUP_DIR}"/{postgres,influxdb,redis,configs,data}
mkdir -p /var/log/axiomfx

# Step 7: Set permissions
echo_info "Setting permissions..."
chown -R "${SERVICE_USER}:${SERVICE_GROUP}" "${INSTALL_DIR}"
chown -R "${SERVICE_USER}:${SERVICE_GROUP}" "${BACKUP_DIR}"
chown -R "${SERVICE_USER}:${SERVICE_GROUP}" /var/log/axiomfx
chmod 750 "${INSTALL_DIR}"
chmod 750 "${BACKUP_DIR}"

# Step 8: Copy application files
echo_info "Copying application files..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
rsync -av --exclude='venv' --exclude='*.pyc' --exclude='__pycache__' \
    "${SCRIPT_DIR}/" "${INSTALL_DIR}/"

# Step 9: Setup environment
echo_info "Setting up environment files..."
if [[ ! -f "${INSTALL_DIR}/deployment/env/.env.production" ]]; then
    cp "${INSTALL_DIR}/deployment/env/.env.production.template" "${INSTALL_DIR}/deployment/env/.env.production"
    echo_warn "Please edit ${INSTALL_DIR}/deployment/env/.env.production with your credentials"
fi

# Step 10: Install systemd services
echo_info "Installing systemd services..."
cp "${INSTALL_DIR}/deployment/systemd/axiomfx.service" /etc/systemd/system/
cp "${INSTALL_DIR}/deployment/systemd/axiomfx-monitor.service" /etc/systemd/system/
cp "${INSTALL_DIR}/deployment/systemd/axiomfx-backup.service" /etc/systemd/system/
cp "${INSTALL_DIR}/deployment/systemd/axiomfx-backup.timer" /etc/systemd/system/

# Step 11: Enable systemd services
echo_info "Enabling systemd services..."
systemctl daemon-reload
systemctl enable axiomfx.service
systemctl enable axiomfx-monitor.service
systemctl enable axiomfx-backup.timer

# Step 12: Setup logrotate
echo_info "Configuring log rotation..."
cat > /etc/logrotate.d/axiomfx << 'EOF'
/var/log/axiomfx/*.log {
    daily
    rotate 30
    compress
    delaycompress
    notifempty
    create 0640 axiomfx axiomfx
    sharedscripts
    postrotate
        systemctl reload axiomfx-monitor.service > /dev/null 2>&1 || true
    endscript
}
EOF

# Step 13: Configure firewall
echo_info "Configuring firewall..."
source "${INSTALL_DIR}/deployment/scripts/security_hardening.sh" --configure-firewall

# Step 14: Setup fail2ban
echo_info "Configuring fail2ban..."
source "${INSTALL_DIR}/deployment/scripts/security_hardening.sh" --configure-fail2ban

# Step 15: Make scripts executable
echo_info "Making scripts executable..."
chmod +x "${INSTALL_DIR}/deployment/scripts/"*.sh

# Step 16: Build Docker images
echo_info "Building Docker images..."
cd "${INSTALL_DIR}"
docker-compose build

# Step 17: Run initial health check
echo_info "Running initial health check..."
"${INSTALL_DIR}/deployment/scripts/health_check.sh" --pre-install

echo_info "Installation completed successfully!"
echo_info ""
echo_info "Next steps:"
echo_info "1. Edit environment file: ${INSTALL_DIR}/deployment/env/.env.production"
echo_info "2. Update broker credentials in config/brokers.yaml"
echo_info "3. Start services: systemctl start axiomfx.service"
echo_info "4. Check status: systemctl status axiomfx.service"
echo_info "5. View logs: journalctl -u axiomfx.service -f"
echo_info ""
echo_info "Access Grafana: http://localhost:3000 (admin/axiomfx2024)"
echo_info "Access InfluxDB: http://localhost:8086 (admin/axiomfx2024)"
echo_info ""
echo_warn "IMPORTANT: Change default passwords before production use!"
