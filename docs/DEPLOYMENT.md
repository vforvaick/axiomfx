# AxiomFX Deployment Guide

Complete deployment guide for production Ubuntu 22.04 LTS environment.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [First-Time Installation](#first-time-installation)
3. [Configuration](#configuration)
4. [Starting Services](#starting-services)
5. [Verification](#verification)
6. [Troubleshooting](#troubleshooting)
7. [Production Checklist](#production-checklist)

## Prerequisites

### Hardware Requirements

**Minimum:**
- CPU: 4 cores
- RAM: 16GB
- Storage: 500GB SSD
- Network: 100Mbps wired connection
- UPS: Recommended for 99.9% uptime

**Recommended:**
- CPU: 8 cores
- RAM: 32GB
- Storage: 1TB NVMe SSD
- Network: 1Gbps wired connection
- UPS: Required with 2+ hours backup

### Software Requirements

- Ubuntu 22.04 LTS (headless)
- Docker 24.0+
- Docker Compose v2.24+
- Python 3.10+
- Git 2.34+

### Network Requirements

- Static IP address (recommended)
- Ports available:
  - 22 (SSH)
  - 80 (HTTP - optional)
  - 443 (HTTPS - optional)
  - 3000 (Grafana)
  - 5432 (PostgreSQL - internal)
  - 6379 (Redis - internal)
  - 8086 (InfluxDB - internal)
  - 9090 (Prometheus - optional)

## First-Time Installation

### Step 1: Prepare System

```bash
# Update system
sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get dist-upgrade -y

# Set hostname
sudo hostnamectl set-hostname axiomfx-prod

# Set timezone
sudo timedatectl set-timezone America/New_York
```

### Step 2: Clone Repository

```bash
# Create installation directory
sudo mkdir -p /opt/axiomfx
cd /opt/axiomfx

# Clone repository
git clone https://github.com/yourusername/axiomfx.git .

# Or copy files from local development
rsync -av --exclude='venv' --exclude='*.pyc' \
    /path/to/local/axiomfx/ /opt/axiomfx/
```

### Step 3: Run Installation Script

```bash
# Make installation script executable
chmod +x /opt/axiomfx/deployment/scripts/install.sh

# Run installation (requires root)
sudo bash /opt/axiomfx/deployment/scripts/install.sh
```

The installation script will:
- Install system dependencies
- Install Docker and Docker Compose
- Create system user (`axiomfx`)
- Set up directory structure
- Install systemd services
- Configure log rotation
- Setup basic firewall rules
- Configure fail2ban
- Build Docker images

**Installation time:** ~15-20 minutes

### Step 4: Post-Installation

After installation completes:

```bash
# Check installation status
sudo systemctl status axiomfx.service
sudo systemctl status axiomfx-monitor.service

# Verify Docker
docker --version
docker-compose --version

# Check firewall
sudo ufw status
```

## Configuration

### Environment Variables

Edit production environment file:

```bash
sudo nano /opt/axiomfx/deployment/env/.env.production
```

**Critical settings to update:**

```bash
# Database passwords (CHANGE THESE!)
POSTGRES_PASSWORD=your_strong_password_here
INFLUXDB_PASSWORD=your_strong_password_here
INFLUXDB_TOKEN=your_strong_token_here
REDIS_PASSWORD=your_strong_password_here
GRAFANA_PASSWORD=your_strong_password_here

# Broker credentials (OANDA)
OANDA_PRACTICE_API_KEY=your_oanda_practice_api_key
OANDA_PRACTICE_ACCOUNT_ID=your_oanda_practice_account_id

# Telegram notifications
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_USER_ID=your_telegram_user_id

# Email alerts (optional)
SMTP_HOST=smtp.gmail.com
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password

# Trading mode (start with paper!)
TRADING_MODE=paper
```

### Broker Configuration

Edit broker configuration:

```bash
sudo nano /opt/axiomfx/config/brokers.yaml
```

Update with your broker credentials and preferences.

### Risk Configuration

Edit risk management settings:

```bash
sudo nano /opt/axiomfx/config/risk.yaml
```

**Important settings:**

```yaml
position_sizing:
  risk_per_trade: 0.01  # 1% risk per trade

account_protection:
  max_drawdown:
    daily: 0.03    # 3% daily loss limit
    total: 0.15    # 15% total drawdown limit
```

### Trading Pairs

Edit trading pairs configuration:

```bash
sudo nano /opt/axiomfx/config/pairs.yaml
```

Enable/disable pairs and set parameters.

### Strategy Configuration

Edit strategy parameters:

```bash
sudo nano /opt/axiomfx/config/strategies.yaml
```

Configure strategy-specific settings.

## Starting Services

### Method 1: Using Systemd (Recommended)

```bash
# Start all services
sudo systemctl start axiomfx.service

# Enable auto-start on boot
sudo systemctl enable axiomfx.service
sudo systemctl enable axiomfx-monitor.service
sudo systemctl enable axiomfx-backup.timer

# Check status
sudo systemctl status axiomfx.service
```

### Method 2: Using Docker Compose

```bash
# Change to install directory
cd /opt/axiomfx

# Start all services
sudo docker-compose up -d

# View logs
sudo docker-compose logs -f

# Check status
sudo docker-compose ps
```

### Method 3: Using Deployment Scripts

```bash
# Start services
sudo bash /opt/axiomfx/deployment/scripts/start.sh

# Stop services
sudo bash /opt/axiomfx/deployment/scripts/stop.sh

# Restart services
sudo bash /opt/axiomfx/deployment/scripts/restart.sh
```

## Verification

### Health Check

Run comprehensive health check:

```bash
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh
```

Expected output:
```
[✓] Docker daemon is running
[✓] PostgreSQL is healthy
[✓] InfluxDB is healthy
[✓] Redis is healthy
[✓] Grafana is healthy
[✓] AxiomFX trading engine is running
[✓] Volume axiomfx_postgres_data exists
[✓] Disk space is adequate (45% used)
[✓] Memory is adequate (8192MB available)
[✓] CPU load is normal (35.2%)
[✓] Network connectivity is available
[✓] No critical errors in recent logs

All health checks passed ✓
```

### Access Services

**Grafana Dashboard:**
```
URL: http://your-server-ip:3000
Username: admin
Password: (from .env.production)
```

**InfluxDB UI:**
```
URL: http://your-server-ip:8086
Username: admin
Password: (from .env.production)
```

**View Logs:**
```bash
# All services
sudo docker-compose logs -f

# Specific service
sudo docker-compose logs -f axiomfx

# Systemd journal
sudo journalctl -u axiomfx.service -f
```

### Verify Trading System

```bash
# Check if trading engine is running
docker ps | grep axiomfx-engine

# Check trading logs
docker logs axiomfx-engine --tail 100

# Check for errors
docker logs axiomfx-engine 2>&1 | grep -i error
```

## Troubleshooting

### Services Won't Start

```bash
# Check Docker status
sudo systemctl status docker

# Check for port conflicts
sudo netstat -tulpn | grep -E ':(3000|5432|6379|8086)'

# Check disk space
df -h

# Check memory
free -h

# View detailed logs
sudo journalctl -xe
```

### Database Connection Issues

```bash
# Test PostgreSQL
docker exec axiomfx-postgres pg_isready -U axiomfx

# Test Redis
docker exec axiomfx-redis redis-cli -a your_password ping

# Test InfluxDB
docker exec axiomfx-influxdb influx ping
```

### Permission Issues

```bash
# Fix ownership
sudo chown -R axiomfx:axiomfx /opt/axiomfx
sudo chown -R axiomfx:axiomfx /var/backups/axiomfx

# Fix permissions
sudo chmod 750 /opt/axiomfx
sudo chmod 750 /var/backups/axiomfx
```

### Network Issues

```bash
# Test network connectivity
ping -c 5 8.8.8.8

# Test DNS
nslookup api-fxpractice.oanda.com

# Test broker API
curl -I https://api-fxpractice.oanda.com

# Check firewall
sudo ufw status verbose
```

### Performance Issues

```bash
# Check resource usage
docker stats

# Check system load
top
htop

# Check disk I/O
iostat -x 1

# Optimize Docker
docker system prune -a
```

## Production Checklist

Use this checklist before going live:

### Pre-Production

- [ ] Hardware meets minimum requirements
- [ ] UPS installed and tested
- [ ] Static IP configured
- [ ] DNS records configured (if using domain)
- [ ] SSL certificates obtained (if using HTTPS)
- [ ] All passwords changed from defaults
- [ ] Broker API credentials verified
- [ ] Telegram bot configured and tested
- [ ] Email alerts configured (if using)

### Installation

- [ ] Ubuntu 22.04 LTS installed and updated
- [ ] Installation script completed successfully
- [ ] All services start without errors
- [ ] Health checks pass
- [ ] Grafana accessible and displays data
- [ ] InfluxDB accessible and accepting metrics

### Security

- [ ] Firewall configured (UFW)
- [ ] Fail2ban enabled
- [ ] SSH key-only authentication
- [ ] Root login disabled
- [ ] Automatic security updates enabled
- [ ] Audit logging enabled
- [ ] SSL/TLS configured (if using domain)
- [ ] Strong passwords for all services

### Backup & Recovery

- [ ] Backup script tested
- [ ] Backup schedule configured (daily at 2 AM)
- [ ] Backup verification working
- [ ] Off-site backup configured (optional)
- [ ] Restore procedure tested
- [ ] Disaster recovery plan reviewed

### Monitoring

- [ ] Grafana dashboards configured
- [ ] InfluxDB receiving metrics
- [ ] Prometheus configured (optional)
- [ ] Alert rules configured
- [ ] Health monitoring active
- [ ] Log rotation configured

### Trading System

- [ ] Paper trading tested for 3+ months
- [ ] Backtest results verified
- [ ] Risk limits configured
- [ ] Position sizing tested
- [ ] Circuit breakers verified
- [ ] Telegram commands tested
- [ ] Emergency stop procedures known

### Documentation

- [ ] Deployment guide reviewed
- [ ] Operations runbook accessible
- [ ] Emergency contacts documented
- [ ] Disaster recovery plan printed
- [ ] Credentials stored securely (not in repo!)

### Final Checks

- [ ] System runs for 24 hours without issues
- [ ] All metrics being logged
- [ ] Alerts working correctly
- [ ] Backups completing successfully
- [ ] Network connectivity stable
- [ ] Resource usage acceptable
- [ ] Trading engine executing correctly

## Deployment Workflow

### New Version Deployment

```bash
# 1. Create backup
sudo bash /opt/axiomfx/deployment/scripts/backup.sh

# 2. Deploy new version
sudo bash /opt/axiomfx/deployment/scripts/deploy.sh v1.2.3

# 3. Verify deployment
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh --post-deploy
```

### Rollback

```bash
# Rollback to previous version
sudo bash /opt/axiomfx/deployment/scripts/rollback.sh
```

### Update System

```bash
# Update OS and dependencies
sudo bash /opt/axiomfx/deployment/scripts/update.sh
```

## Next Steps

After successful deployment:

1. **Monitor for 24-48 hours** - Ensure everything runs smoothly
2. **Review Grafana dashboards** - Set up custom views
3. **Test alerts** - Trigger test alerts to verify notifications
4. **Practice emergency procedures** - Know how to stop/restart
5. **Document any customizations** - Keep deployment notes
6. **Schedule regular reviews** - Weekly system health checks

## Support

For issues or questions:

- Check [Operations Runbook](OPERATIONS.md)
- Review [Architecture Documentation](ARCHITECTURE_REPORT.md)
- Check GitHub Issues
- Contact DevOps team

## Appendix

### Useful Commands

```bash
# View all containers
docker ps -a

# View all volumes
docker volume ls

# View all networks
docker network ls

# Container resource usage
docker stats

# Clean up unused resources
docker system prune -a

# Export configuration
docker-compose config > docker-compose-resolved.yml

# View systemd timer status
systemctl list-timers

# Check service dependencies
systemctl list-dependencies axiomfx.service
```

### File Locations

```
/opt/axiomfx/                   # Application root
├── config/                     # Configuration files
├── data/                       # Trading data
├── logs/                       # Application logs
├── deployment/                 # Deployment scripts
│   ├── scripts/               # Management scripts
│   ├── systemd/               # Service files
│   ├── env/                   # Environment configs
│   └── monitoring/            # Monitoring configs
└── docker-compose.yml         # Docker composition

/var/backups/axiomfx/          # Backup storage
/var/log/axiomfx/              # System logs
/etc/systemd/system/           # Systemd services
```

---

**Last Updated:** 2024-01-01
**Version:** 1.0
