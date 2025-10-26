# AxiomFX Deployment Infrastructure

Complete production deployment infrastructure for Ubuntu 22.04 LTS.

## Directory Structure

```
deployment/
├── README.md                      # This file
├── systemd/                       # Systemd service files
│   ├── axiomfx.service           # Main trading service
│   ├── axiomfx-monitor.service   # Health monitoring
│   ├── axiomfx-backup.service    # Backup service
│   └── axiomfx-backup.timer      # Backup timer (daily 2 AM)
├── scripts/                       # Deployment & management scripts
│   ├── install.sh                # First-time installation
│   ├── deploy.sh                 # Deploy new version
│   ├── start.sh                  # Start all services
│   ├── stop.sh                   # Stop all services
│   ├── restart.sh                # Restart all services
│   ├── backup.sh                 # Create backup
│   ├── restore.sh                # Restore from backup
│   ├── update.sh                 # Update system
│   ├── health_check.sh           # Health verification
│   └── rollback.sh               # Rollback deployment
├── env/                          # Environment configurations
│   ├── .env.production.template  # Production template
│   ├── .env.staging.template     # Staging template
│   └── .env.development.template # Development template
├── monitoring/                    # Monitoring configurations
│   ├── prometheus/               # Prometheus configs
│   │   └── prometheus.yml
│   ├── alerts/                   # Alert rules
│   │   └── axiomfx_alerts.yml
│   └── grafana/                  # Grafana provisioning
│       ├── datasource.yml
│       └── dashboard.yml
├── backup/                        # Backup scripts & configs
│   ├── postgres/                 # PostgreSQL backups
│   ├── influxdb/                 # InfluxDB backups
│   ├── redis/                    # Redis backups
│   └── data/                     # Data backups
├── dr/                           # Disaster recovery
│   └── disaster_recovery_plan.md
├── updates/                       # Update procedures
├── security/                      # Security hardening
│   ├── security_hardening.sh     # Security setup script
│   └── nginx/                    # Nginx configs
│       ├── nginx.conf
│       └── conf.d/
│           ├── grafana.conf
│           └── default.conf
```

## Quick Start

### 1. First-Time Installation

```bash
# Clone repository
git clone <repo-url> /opt/axiomfx
cd /opt/axiomfx

# Run installation script
sudo bash deployment/scripts/install.sh

# Configure environment
sudo cp deployment/env/.env.production.template deployment/env/.env.production
sudo nano deployment/env/.env.production

# Start services
sudo systemctl start axiomfx.service
```

### 2. Deploy New Version

```bash
cd /opt/axiomfx
sudo bash deployment/scripts/deploy.sh v1.2.3
```

### 3. Create Backup

```bash
sudo bash deployment/scripts/backup.sh
```

### 4. Restore from Backup

```bash
sudo bash deployment/scripts/restore.sh backup-20240101-120000
```

## Scripts Overview

### Management Scripts

| Script | Purpose | Usage |
|--------|---------|-------|
| `install.sh` | First-time installation | `sudo bash install.sh` |
| `deploy.sh` | Deploy new version | `sudo bash deploy.sh <version>` |
| `start.sh` | Start all services | `sudo bash start.sh` |
| `stop.sh` | Stop all services | `sudo bash stop.sh` |
| `restart.sh` | Restart all services | `sudo bash restart.sh` |
| `backup.sh` | Create backup | `sudo bash backup.sh [name]` |
| `restore.sh` | Restore from backup | `sudo bash restore.sh <backup-name>` |
| `update.sh` | Update system | `sudo bash update.sh` |
| `health_check.sh` | Health verification | `sudo bash health_check.sh` |
| `rollback.sh` | Rollback deployment | `sudo bash rollback.sh` |

### Security Scripts

| Script | Purpose | Usage |
|--------|---------|-------|
| `security_hardening.sh` | Security setup | `sudo bash security_hardening.sh --all` |

## Environment Configuration

### Production (.env.production)

Copy template and configure:
```bash
sudo cp deployment/env/.env.production.template deployment/env/.env.production
sudo nano deployment/env/.env.production
```

**Critical settings to change:**
- All passwords (PostgreSQL, InfluxDB, Redis, Grafana)
- Broker API credentials (OANDA, IB)
- Telegram bot token
- Email SMTP settings

### Staging (.env.staging)

For staging environment testing:
```bash
sudo cp deployment/env/.env.staging.template deployment/env/.env.staging
```

### Development (.env.development)

For local development:
```bash
cp deployment/env/.env.development.template deployment/env/.env.development
```

## Systemd Services

### Main Service (axiomfx.service)

Controls the main trading application and all Docker services.

```bash
# Enable auto-start
sudo systemctl enable axiomfx.service

# Start/Stop/Restart
sudo systemctl start axiomfx.service
sudo systemctl stop axiomfx.service
sudo systemctl restart axiomfx.service

# Check status
sudo systemctl status axiomfx.service

# View logs
sudo journalctl -u axiomfx.service -f
```

### Monitor Service (axiomfx-monitor.service)

Continuous health monitoring with auto-alerting.

```bash
# Enable and start
sudo systemctl enable axiomfx-monitor.service
sudo systemctl start axiomfx-monitor.service

# View logs
sudo journalctl -u axiomfx-monitor.service -f
```

### Backup Timer (axiomfx-backup.timer)

Automated daily backups at 2:00 AM.

```bash
# Enable timer
sudo systemctl enable axiomfx-backup.timer
sudo systemctl start axiomfx-backup.timer

# Check timer status
sudo systemctl list-timers
sudo systemctl status axiomfx-backup.timer

# View backup logs
sudo journalctl -u axiomfx-backup.service
```

## Monitoring

### Prometheus

Configuration: `deployment/monitoring/prometheus/prometheus.yml`

Access: http://localhost:9090

### Grafana

Datasources: `deployment/monitoring/grafana/datasource.yml`

Access: http://localhost:3000

Default credentials: admin / (from .env.production)

### Alert Rules

Location: `deployment/monitoring/alerts/axiomfx_alerts.yml`

Alerts configured for:
- Service downtime
- High resource usage
- Database issues
- Trading anomalies

## Backup System

### Automated Backups

- **Schedule:** Daily at 2:00 AM (via systemd timer)
- **Retention:** 30 days
- **Location:** `/var/backups/axiomfx/`
- **Includes:**
  - PostgreSQL database
  - InfluxDB metrics
  - Redis cache
  - Configuration files
  - Trading data

### Manual Backup

```bash
# Create backup
sudo bash deployment/scripts/backup.sh

# Named backup
sudo bash deployment/scripts/backup.sh "before-major-change"

# Verify backup
ls -lh /var/backups/axiomfx/
tar -tzf /var/backups/axiomfx/backup-latest.tar.gz
```

### Restore

```bash
# List available backups
ls -lh /var/backups/axiomfx/

# Restore
sudo bash deployment/scripts/restore.sh backup-20240101-120000

# Verify
sudo bash deployment/scripts/health_check.sh
```

## Security

### Firewall (UFW)

Configured automatically during installation:
- SSH (port 22)
- HTTP/HTTPS (ports 80/443) - optional
- Grafana (port 3000)
- Rate limiting on SSH

```bash
# Check status
sudo ufw status verbose

# Modify rules
sudo ufw allow <port>
sudo ufw deny <port>
```

### Fail2ban

Protects against brute-force attacks on SSH and web services.

```bash
# Check status
sudo fail2ban-client status

# Unban IP
sudo fail2ban-client set sshd unbanip <ip-address>
```

### SSL/TLS

For production with domain name:

```bash
# Install certbot
sudo apt-get install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d yourdomain.com

# Auto-renewal configured in cron
```

## Disaster Recovery

Full disaster recovery plan: `deployment/dr/disaster_recovery_plan.md`

**Recovery Time Objective (RTO):** < 30 minutes
**Recovery Point Objective (RPO):** < 15 minutes

### Quick Recovery Steps

```bash
# 1. Install on new server
sudo bash deployment/scripts/install.sh

# 2. Restore latest backup
sudo bash deployment/scripts/restore.sh <backup-name>

# 3. Verify
sudo bash deployment/scripts/health_check.sh

# 4. Start trading
sudo systemctl start axiomfx.service
```

## CI/CD Pipeline

GitHub Actions workflow: `.github/workflows/deploy.yml`

**Pipeline stages:**
1. Code quality checks (Black, Flake8, MyPy)
2. Security scanning (Bandit, Trivy)
3. Unit tests (pytest)
4. Build Docker images
5. Deploy to staging
6. Manual approval
7. Deploy to production

**Secrets required:**
- `DOCKER_USERNAME`
- `DOCKER_PASSWORD`
- `STAGING_HOST`
- `STAGING_USER`
- `STAGING_SSH_KEY`
- `PRODUCTION_HOST`
- `PRODUCTION_USER`
- `PRODUCTION_SSH_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`
- `SLACK_WEBHOOK`

## Troubleshooting

### Services Won't Start

```bash
# Check Docker
sudo systemctl status docker

# Check logs
sudo journalctl -u axiomfx.service -n 50

# Check resources
df -h
free -h

# Restart Docker
sudo systemctl restart docker
```

### Health Check Fails

```bash
# Run detailed health check
sudo bash deployment/scripts/health_check.sh

# Check individual services
docker ps -a
docker-compose ps

# View service logs
docker logs axiomfx-engine --tail 100
```

### Backup Fails

```bash
# Check backup logs
sudo journalctl -u axiomfx-backup.service

# Check disk space
df -h /var/backups/axiomfx

# Run manual backup with verbose output
sudo bash deployment/scripts/backup.sh
```

## Maintenance

### Weekly

- Review Grafana dashboards
- Check backup completion
- Review error logs
- Clean up Docker resources: `docker system prune`

### Monthly

- Update system: `sudo bash deployment/scripts/update.sh`
- Database maintenance (VACUUM, REINDEX)
- Review and archive old data
- Test disaster recovery procedure

### Quarterly

- Full disaster recovery drill
- Security audit
- Performance optimization
- Update documentation

## Support

For detailed documentation, see:
- [Deployment Guide](../docs/DEPLOYMENT.md)
- [Operations Runbook](../docs/OPERATIONS.md)
- [Architecture Report](../ARCHITECTURE_REPORT.md)
- [Disaster Recovery Plan](dr/disaster_recovery_plan.md)

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2024-01-01 | Initial deployment infrastructure |
