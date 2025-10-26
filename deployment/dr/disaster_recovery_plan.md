# AxiomFX Disaster Recovery Plan

## Overview

This document outlines the disaster recovery procedures for the AxiomFX trading system.

**Recovery Objectives:**
- **RTO (Recovery Time Objective):** < 30 minutes
- **RPO (Recovery Point Objective):** < 15 minutes

## Disaster Scenarios

### 1. Complete System Failure

**Symptoms:**
- Server hardware failure
- OS corruption
- Complete data center outage

**Recovery Procedure:**

```bash
# On new Ubuntu 22.04 system
# 1. Install AxiomFX
sudo bash /path/to/deployment/scripts/install.sh

# 2. Restore from latest backup
sudo bash /opt/axiomfx/deployment/scripts/restore.sh <backup-name>

# 3. Verify system health
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh

# 4. Start trading (if needed)
sudo systemctl start axiomfx.service
```

**Estimated Recovery Time:** 20-30 minutes

### 2. Database Corruption

**Symptoms:**
- PostgreSQL won't start
- InfluxDB data corruption
- Redis persistence issues

**Recovery Procedure:**

```bash
# Stop services
sudo systemctl stop axiomfx.service

# Restore only database
cd /opt/axiomfx
sudo docker-compose stop postgres influxdb redis

# Extract backup
BACKUP_FILE=/var/backups/axiomfx/backup-YYYYMMDD-HHMMSS.tar.gz
tar -xzf ${BACKUP_FILE} -C /tmp/

# Restore PostgreSQL
gunzip -c /tmp/backup-*/postgres/dump.sql.gz | \
    docker exec -i axiomfx-postgres psql -U axiomfx

# Restore InfluxDB
docker cp /tmp/backup-*/influxdb/ axiomfx-influxdb:/backup/
docker exec axiomfx-influxdb influx restore /backup/

# Restore Redis
docker cp /tmp/backup-*/redis/dump.rdb axiomfx-redis:/data/
docker-compose restart redis

# Start services
sudo systemctl start axiomfx.service
```

**Estimated Recovery Time:** 10-15 minutes

### 3. Application Failure

**Symptoms:**
- Trading engine crashed
- Python runtime errors
- Configuration issues

**Recovery Procedure:**

```bash
# Check logs
docker logs axiomfx-engine --tail 100

# Restart application
docker-compose restart axiomfx

# If restart fails, rollback to previous version
sudo bash /opt/axiomfx/deployment/scripts/rollback.sh

# Verify health
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh
```

**Estimated Recovery Time:** 5 minutes

### 4. Data Loss

**Symptoms:**
- Missing trading data
- Corrupted Parquet files
- Lost configuration

**Recovery Procedure:**

```bash
# Restore data from backup
BACKUP_FILE=/var/backups/axiomfx/backup-YYYYMMDD-HHMMSS.tar.gz
tar -xzf ${BACKUP_FILE} -C /tmp/

# Restore data directory
sudo rsync -av /tmp/backup-*/data/ /opt/axiomfx/data/
sudo chown -R axiomfx:axiomfx /opt/axiomfx/data

# Restore configurations
sudo cp -r /tmp/backup-*/configs/config/* /opt/axiomfx/config/

# Restart services
sudo systemctl restart axiomfx.service
```

**Estimated Recovery Time:** 10 minutes

### 5. Network Outage

**Symptoms:**
- No internet connectivity
- Broker API unreachable
- Unable to fetch data

**Recovery Procedure:**

```bash
# Check network
ping -c 5 8.8.8.8

# Check broker connectivity
curl -I https://api-fxpractice.oanda.com

# Verify firewall rules
sudo ufw status

# Check DNS resolution
nslookup api-fxpractice.oanda.com

# If network restored, restart services
sudo systemctl restart axiomfx.service
```

**Estimated Recovery Time:** Variable (depends on network restoration)

## Recovery Checklists

### Full System Recovery Checklist

- [ ] Provision new Ubuntu 22.04 server
- [ ] Install system updates
- [ ] Run installation script
- [ ] Restore environment variables
- [ ] Restore configuration files
- [ ] Restore database backups
- [ ] Restore data files
- [ ] Start all services
- [ ] Verify health checks pass
- [ ] Verify broker connectivity
- [ ] Resume paper trading
- [ ] Monitor for 24 hours
- [ ] Resume live trading (if applicable)

### Database Recovery Checklist

- [ ] Stop affected services
- [ ] Identify latest valid backup
- [ ] Extract backup files
- [ ] Restore database dump
- [ ] Verify data integrity
- [ ] Restart services
- [ ] Run health checks
- [ ] Verify trading data
- [ ] Monitor for errors

### Application Recovery Checklist

- [ ] Check application logs
- [ ] Identify root cause
- [ ] Stop trading immediately
- [ ] Attempt restart
- [ ] If restart fails, rollback
- [ ] Verify configuration
- [ ] Run health checks
- [ ] Resume trading gradually

## Backup Verification

### Daily Verification

```bash
# Verify latest backup exists
ls -lh /var/backups/axiomfx/backup-$(date +%Y%m%d)*.tar.gz

# Verify backup integrity
tar -tzf /var/backups/axiomfx/backup-latest.tar.gz > /dev/null

# Check backup size (should be > 100MB)
du -sh /var/backups/axiomfx/backup-latest.tar.gz
```

### Weekly Test Recovery

```bash
# Test recovery on staging environment
sudo bash /opt/axiomfx/deployment/scripts/restore.sh backup-YYYYMMDD-HHMMSS

# Verify all services start
sudo bash /opt/axiomfx/deployment/scripts/health_check.sh

# Document recovery time
echo "Recovery completed in X minutes" >> /var/log/axiomfx/dr-tests.log
```

## Off-Site Backup

### Setup AWS S3 Backup (Recommended)

```bash
# Install AWS CLI
sudo apt-get install awscli

# Configure credentials
aws configure

# Create backup bucket
aws s3 mb s3://axiomfx-backups

# Enable versioning
aws s3api put-bucket-versioning \
    --bucket axiomfx-backups \
    --versioning-configuration Status=Enabled

# Sync backups to S3
aws s3 sync /var/backups/axiomfx/ s3://axiomfx-backups/ \
    --exclude "*" --include "*.tar.gz"
```

### Automated S3 Sync

Add to `/opt/axiomfx/deployment/scripts/upload_backup.sh`:

```bash
#!/bin/bash
BACKUP_FILE=$1
aws s3 cp ${BACKUP_FILE} s3://axiomfx-backups/ \
    --storage-class STANDARD_IA \
    --metadata "recovery-tested=false"
```

## Emergency Contacts

| Role | Contact | Phone | Email |
|------|---------|-------|-------|
| System Admin | [Name] | [Phone] | [Email] |
| DevOps Lead | [Name] | [Phone] | [Email] |
| Trading Operations | [Name] | [Phone] | [Email] |
| Broker Support | OANDA | +1-XXX-XXX-XXXX | support@oanda.com |

## Post-Recovery Actions

1. **Document the incident:**
   - Root cause
   - Recovery steps taken
   - Recovery time
   - Lessons learned

2. **Update procedures:**
   - Improve automation
   - Update documentation
   - Train team

3. **Notify stakeholders:**
   - Send status update
   - Schedule post-mortem
   - Review risk assessment

4. **Monitor system:**
   - Watch for recurring issues
   - Verify trading performance
   - Check data integrity

## Recovery Testing Schedule

| Frequency | Test Type | Duration | Next Test |
|-----------|-----------|----------|-----------|
| Weekly | Backup verification | 30 min | [Date] |
| Monthly | Partial recovery | 2 hours | [Date] |
| Quarterly | Full DR drill | 4 hours | [Date] |
| Annually | Complete system rebuild | 8 hours | [Date] |

## Version History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2024-01-01 | DevOps Team | Initial version |
