# AxiomFX Operations Runbook

Complete operations guide for day-to-day management and incident response.

## Table of Contents

1. [Daily Operations](#daily-operations)
2. [Monitoring & Alerts](#monitoring--alerts)
3. [Common Tasks](#common-tasks)
4. [Incident Response](#incident-response)
5. [Maintenance](#maintenance)
6. [Emergency Procedures](#emergency-procedures)

## Daily Operations

### Morning Checks (5 minutes)

```bash
# 1. Check system health
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh

# 2. Check overnight logs
sudo journalctl -u axiomfx.service --since "yesterday" | grep -i "error\|critical"

# 3. Verify backup completed
ls -lh /var/backups/axiomfx/ | tail -n 5

# 4. Check resource usage
docker stats --no-stream

# 5. Check trading activity
docker logs axiomfx-engine --since 24h | grep -i "trade\|position"
```

### Access Grafana Dashboard

```bash
# URL: http://your-server-ip:3000
# Default login: admin / (password from .env.production)

# Key dashboards to check:
# - Equity Curve (24h view)
# - Performance Metrics (daily summary)
# - Risk Metrics (current exposure)
# - System Health (resource usage)
```

### Review Trading Status

```bash
# Via Telegram Bot (if configured)
/status          # Overall system status
/positions       # Open positions
/equity          # Equity curve
/metrics         # Performance metrics
/health          # System health

# Via Command Line
docker logs axiomfx-engine --tail 50
```

### End of Day Checks (10 minutes)

```bash
# 1. Review daily performance
# Access Grafana -> Performance Dashboard

# 2. Check for alerts
sudo journalctl -u axiomfx-monitor.service --since today

# 3. Verify all services running
docker-compose ps

# 4. Check disk space
df -h

# 5. Export daily report (optional)
# Access Grafana -> Dashboard -> Export PDF
```

## Monitoring & Alerts

### Health Monitoring

The `axiomfx-monitor.service` runs continuous health checks every 60 seconds.

**View monitoring logs:**
```bash
sudo journalctl -u axiomfx-monitor.service -f
```

**Alert thresholds:**
- CPU usage > 90% for 5 minutes
- Memory usage > 90% for 5 minutes
- Disk space < 15%
- Service down for 2 minutes
- Drawdown > 10%

### Grafana Alerts

**Configure email alerts:**
1. Go to Alerting → Contact points
2. Add email contact
3. Test alert delivery

**Alert rules locations:**
- `/opt/axiomfx/deployment/monitoring/alerts/axiomfx_alerts.yml`

### Telegram Notifications

**Available commands:**
```
/status          # System status
/positions       # Current positions
/equity          # Equity curve
/metrics         # Performance metrics
/health          # Health check
/pause [PAIR]    # Pause trading for pair
/resume [PAIR]   # Resume trading for pair
/emergency_stop  # Stop all trading immediately
/help            # Show all commands
```

### Log Monitoring

**Application logs:**
```bash
# Real-time monitoring
docker logs -f axiomfx-engine

# Last 100 lines
docker logs axiomfx-engine --tail 100

# Search for errors
docker logs axiomfx-engine 2>&1 | grep -i error

# Specific time range
docker logs axiomfx-engine --since "2024-01-01T09:00:00" --until "2024-01-01T17:00:00"
```

**System logs:**
```bash
# Service logs
sudo journalctl -u axiomfx.service -f

# Monitor service
sudo journalctl -u axiomfx-monitor.service -f

# All AxiomFX logs
sudo journalctl -t axiomfx -f
```

## Common Tasks

### Start/Stop/Restart Services

```bash
# Using systemd (recommended)
sudo systemctl start axiomfx.service
sudo systemctl stop axiomfx.service
sudo systemctl restart axiomfx.service

# Using scripts
sudo bash /opt/axiomfx/deployment/scripts/start.sh
sudo bash /opt/axiomfx/deployment/scripts/stop.sh
sudo bash /opt/axiomfx/deployment/scripts/restart.sh

# Using Docker Compose
cd /opt/axiomfx
sudo docker-compose start
sudo docker-compose stop
sudo docker-compose restart
```

### View Logs

```bash
# All services
sudo docker-compose logs -f

# Specific service
sudo docker-compose logs -f axiomfx
sudo docker-compose logs -f postgres
sudo docker-compose logs -f influxdb

# Last N lines
sudo docker-compose logs --tail 50 axiomfx

# Save logs to file
sudo docker-compose logs axiomfx > axiomfx-logs-$(date +%Y%m%d).log
```

### Database Operations

**PostgreSQL:**
```bash
# Connect to database
docker exec -it axiomfx-postgres psql -U axiomfx

# Backup database
docker exec axiomfx-postgres pg_dump -U axiomfx > backup.sql

# Restore database
cat backup.sql | docker exec -i axiomfx-postgres psql -U axiomfx

# Check database size
docker exec axiomfx-postgres psql -U axiomfx -c "SELECT pg_size_pretty(pg_database_size('axiomfx'));"

# Vacuum database
docker exec axiomfx-postgres psql -U axiomfx -c "VACUUM FULL;"
```

**InfluxDB:**
```bash
# Access InfluxDB CLI
docker exec -it axiomfx-influxdb influx

# List buckets
docker exec axiomfx-influxdb influx bucket list

# Query recent data
docker exec axiomfx-influxdb influx query 'from(bucket:"trading_metrics") |> range(start: -1h)'
```

**Redis:**
```bash
# Connect to Redis
docker exec -it axiomfx-redis redis-cli -a your_password

# Check memory usage
docker exec axiomfx-redis redis-cli -a your_password INFO memory

# List all keys
docker exec axiomfx-redis redis-cli -a your_password KEYS '*'

# Clear cache (use with caution!)
docker exec axiomfx-redis redis-cli -a your_password FLUSHALL
```

### Backup & Restore

**Create backup:**
```bash
# Manual backup
sudo bash /opt/axiomfx/deployment/scripts/backup.sh

# Named backup
sudo bash /opt/axiomfx/deployment/scripts/backup.sh "before-major-change"

# Verify backup
ls -lh /var/backups/axiomfx/
tar -tzf /var/backups/axiomfx/backup-latest.tar.gz
```

**Restore from backup:**
```bash
# List available backups
ls -lh /var/backups/axiomfx/

# Restore specific backup
sudo bash /opt/axiomfx/deployment/scripts/restore.sh backup-20240101-120000

# Verify restore
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh
```

**Backup schedule:**
- Automated daily backups at 2:00 AM
- Retention: 30 days
- Location: `/var/backups/axiomfx/`

### Update Deployment

**Deploy new version:**
```bash
# 1. Backup current version
sudo bash /opt/axiomfx/deployment/scripts/backup.sh

# 2. Pull new code
cd /opt/axiomfx
sudo git pull origin main

# 3. Deploy
sudo bash /opt/axiomfx/deployment/scripts/deploy.sh

# 4. Verify
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh
```

**Rollback:**
```bash
# Automatic rollback to last pre-deploy backup
sudo bash /opt/axiomfx/deployment/scripts/rollback.sh
```

### Configuration Changes

**Update environment variables:**
```bash
# 1. Edit .env file
sudo nano /opt/axiomfx/deployment/env/.env.production

# 2. Restart services to apply
sudo systemctl restart axiomfx.service

# 3. Verify
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh
```

**Update trading configuration:**
```bash
# Edit config files
sudo nano /opt/axiomfx/config/risk.yaml
sudo nano /opt/axiomfx/config/strategies.yaml
sudo nano /opt/axiomfx/config/pairs.yaml

# Changes take effect on next trading cycle
# Or restart to apply immediately
sudo systemctl restart axiomfx.service
```

## Incident Response

### Service Down

**Symptoms:** Service not responding, health checks failing

**Response:**
```bash
# 1. Check service status
sudo systemctl status axiomfx.service

# 2. Check logs for errors
sudo journalctl -u axiomfx.service --since "10 minutes ago"
docker logs axiomfx-engine --tail 100

# 3. Attempt restart
sudo systemctl restart axiomfx.service

# 4. If restart fails, check dependencies
docker ps -a
docker-compose ps

# 5. Check resource constraints
free -h
df -h
docker stats --no-stream

# 6. If still failing, rollback
sudo bash /opt/axiomfx/deployment/scripts/rollback.sh
```

### Database Issues

**Symptoms:** Database connection errors, slow queries

**Response:**
```bash
# 1. Check database health
docker exec axiomfx-postgres pg_isready -U axiomfx
docker exec axiomfx-influxdb influx ping
docker exec axiomfx-redis redis-cli -a password ping

# 2. Check connections
docker exec axiomfx-postgres psql -U axiomfx -c "SELECT count(*) FROM pg_stat_activity;"

# 3. Check disk space
df -h

# 4. Restart database service
docker-compose restart postgres
docker-compose restart influxdb
docker-compose restart redis

# 5. If corruption detected, restore from backup
sudo bash /opt/axiomfx/deployment/scripts/restore.sh
```

### High Resource Usage

**Symptoms:** System slow, high CPU/memory usage

**Response:**
```bash
# 1. Check resource usage
docker stats
top
htop

# 2. Identify resource hog
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"

# 3. Check for memory leaks
docker logs axiomfx-engine | grep -i "memory\|oom"

# 4. Restart problematic service
docker-compose restart axiomfx

# 5. If system overloaded, scale down
# Reduce concurrent pairs in config
# Increase resource limits in docker-compose.yml

# 6. Clean up Docker resources
docker system prune -a
```

### Trading Engine Errors

**Symptoms:** No trades executing, broker connection errors

**Response:**
```bash
# 1. Check trading logs
docker logs axiomfx-engine --tail 100 | grep -i error

# 2. Test broker connectivity
curl -I https://api-fxpractice.oanda.com

# 3. Verify credentials
# Check .env.production file (don't expose secrets!)

# 4. Check rate limits
docker logs axiomfx-engine | grep -i "rate limit"

# 5. Restart trading engine
docker-compose restart axiomfx

# 6. Emergency stop if needed
# Use Telegram: /emergency_stop
```

### Network Outage

**Symptoms:** Cannot connect to broker, external services

**Response:**
```bash
# 1. Test network connectivity
ping -c 5 8.8.8.8
curl -I https://www.google.com

# 2. Test DNS
nslookup api-fxpractice.oanda.com

# 3. Check firewall
sudo ufw status

# 4. Check Docker network
docker network ls
docker network inspect axiomfx_axiomfx-network

# 5. Wait for network restoration
# System will auto-reconnect when network returns

# 6. Verify broker API access
curl -I https://api-fxpractice.oanda.com
```

### Data Corruption

**Symptoms:** Missing data, corrupted Parquet files

**Response:**
```bash
# 1. Stop trading immediately
sudo systemctl stop axiomfx.service

# 2. Identify corrupted data
# Check logs for write errors
docker logs axiomfx-engine | grep -i "corrupt\|write error"

# 3. Restore data from backup
LATEST_BACKUP=$(ls -t /var/backups/axiomfx/*.tar.gz | head -1)
sudo bash /opt/axiomfx/deployment/scripts/restore.sh $(basename $LATEST_BACKUP .tar.gz)

# 4. Verify data integrity
# Check if files can be read
python -c "import pandas as pd; pd.read_parquet('/opt/axiomfx/data/processed/EURUSD.parquet')"

# 5. Resume trading
sudo systemctl start axiomfx.service
```

## Maintenance

### Weekly Maintenance (30 minutes)

```bash
# 1. Review weekly performance
# Access Grafana dashboards

# 2. Check system updates
sudo apt-get update
sudo apt-get upgrade -s | grep -i security

# 3. Review logs for patterns
sudo journalctl -u axiomfx.service --since "1 week ago" | grep -i error | sort | uniq -c

# 4. Clean up old logs
sudo journalctl --vacuum-time=30d

# 5. Clean up Docker resources
docker system prune -f

# 6. Test backup restore (on staging)
# Run restore on test environment

# 7. Review and rotate API keys (monthly)
```

### Monthly Maintenance (1-2 hours)

```bash
# 1. Full system update
sudo bash /opt/axiomfx/deployment/scripts/update.sh

# 2. Database maintenance
docker exec axiomfx-postgres psql -U axiomfx -c "VACUUM FULL;"
docker exec axiomfx-postgres psql -U axiomfx -c "REINDEX DATABASE axiomfx;"

# 3. Review and optimize queries
# Check slow query log

# 4. Review disk usage
du -sh /opt/axiomfx/*
du -sh /var/backups/axiomfx/*

# 5. Archive old data
# Move old Parquet files to archive

# 6. Review security
sudo bash /opt/axiomfx/deployment/security/security_hardening.sh --audit

# 7. Update SSL certificates (if needed)
sudo certbot renew

# 8. Test disaster recovery
# Full restore test on staging environment

# 9. Review monitoring alerts
# Adjust thresholds if needed

# 10. Update documentation
# Document any configuration changes
```

### Quarterly Maintenance (4-8 hours)

```bash
# 1. Full disaster recovery drill
# Restore entire system from backup on new server

# 2. Security audit
sudo bash /opt/axiomfx/deployment/security/security_hardening.sh --audit

# 3. Performance optimization
# Analyze metrics, optimize configurations

# 4. Review and update runbooks
# Document lessons learned

# 5. Backup verification
# Test multiple backup restores

# 6. Infrastructure review
# Check hardware health, UPS status

# 7. Update dependencies
# Review Python packages, Docker images

# 8. Penetration testing
# Test security hardening

# 9. Review trading strategies
# Analyze performance, adjust parameters

# 10. Capacity planning
# Project future resource needs
```

## Emergency Procedures

### Emergency Stop Trading

**When to use:** Critical bug, unexpected behavior, risk limit breach

```bash
# Method 1: Telegram
/emergency_stop

# Method 2: Command line
docker-compose stop axiomfx

# Method 3: Kill switch (if implemented)
curl -X POST http://localhost:8000/api/emergency-stop

# Verify all positions closed
# Check broker dashboard

# Document incident
echo "Emergency stop at $(date): [REASON]" >> /var/log/axiomfx/incidents.log
```

### System Recovery

**When to use:** Complete system failure

```bash
# 1. Assess situation
sudo systemctl status axiomfx.service
docker ps -a
df -h
free -h

# 2. Stop all services
sudo systemctl stop axiomfx.service

# 3. Restore from backup
LATEST_BACKUP=$(ls -t /var/backups/axiomfx/*.tar.gz | head -1)
sudo bash /opt/axiomfx/deployment/scripts/restore.sh $(basename $LATEST_BACKUP .tar.gz)

# 4. Verify restoration
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh

# 5. Start services
sudo systemctl start axiomfx.service

# 6. Monitor closely
docker logs -f axiomfx-engine
```

### Data Center Outage

**When to use:** Physical location unavailable

```bash
# 1. Activate backup site (if available)
# Switch to backup server

# 2. Restore from off-site backup
# Download from S3/remote storage
aws s3 cp s3://axiomfx-backups/latest.tar.gz /tmp/

# 3. Deploy on new hardware
sudo bash /opt/axiomfx/deployment/scripts/install.sh
sudo bash /opt/axiomfx/deployment/scripts/restore.sh /tmp/latest

# 4. Update DNS (if using domain)
# Point to new IP address

# 5. Verify trading connectivity
# Test broker API access

# 6. Resume operations
sudo systemctl start axiomfx.service
```

### Runaway Trading

**When to use:** Excessive trades, incorrect position sizing

```bash
# 1. STOP TRADING IMMEDIATELY
docker-compose stop axiomfx

# 2. Close all positions manually
# Use broker dashboard or API

# 3. Review logs
docker logs axiomfx-engine --tail 500 > /tmp/runaway-analysis.log

# 4. Identify root cause
# Check risk management logs
grep -i "position\|risk" /tmp/runaway-analysis.log

# 5. Fix configuration
sudo nano /opt/axiomfx/config/risk.yaml

# 6. Test fix in paper trading
# Don't resume live trading until verified

# 7. Document incident
# Create post-mortem report
```

## Contact Information

### Emergency Contacts

| Role | Contact | Phone | Email | Availability |
|------|---------|-------|-------|--------------|
| System Admin | [Name] | [Phone] | [Email] | 24/7 |
| DevOps Lead | [Name] | [Phone] | [Email] | Business hours |
| Trading Ops | [Name] | [Phone] | [Email] | Trading hours |

### External Support

| Service | Contact | Notes |
|---------|---------|-------|
| OANDA Support | +1-XXX-XXX-XXXX | 24/5 (Mon-Fri) |
| AWS Support | [Portal] | 24/7 |
| Hosting Provider | [Portal] | 24/7 |
| Domain/SSL | [Portal] | Business hours |

## Appendix

### Quick Reference Commands

```bash
# System Status
sudo systemctl status axiomfx.service

# Health Check
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh

# View Logs
docker logs -f axiomfx-engine

# Restart Services
sudo systemctl restart axiomfx.service

# Create Backup
sudo bash /opt/axiomfx/deployment/scripts/backup.sh

# Emergency Stop
docker-compose stop axiomfx
```

### Log Locations

```
Application Logs:     docker logs axiomfx-engine
System Logs:          /var/log/axiomfx/
Systemd Journal:      journalctl -u axiomfx.service
Nginx Logs:           /var/log/nginx/
Backup Logs:          /var/log/axiomfx/backup.log
Health Check Logs:    /var/log/axiomfx/health.log
```

### Performance Metrics

**Target Metrics:**
- Uptime: 99.9% (8.76 hours downtime/year)
- RTO: < 30 minutes
- RPO: < 15 minutes
- CPU: < 80% average
- Memory: < 80% average
- Disk: < 80% usage

---

**Last Updated:** 2024-01-01
**Version:** 1.0
**On-Call:** [Name/Contact]
