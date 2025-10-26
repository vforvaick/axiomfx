# AxiomFX Database Setup Guide

## Quick Start

### Prerequisites

- **PostgreSQL 15+**: `sudo apt install postgresql-15`
- **InfluxDB 2.x**: Download from https://www.influxdata.com/downloads/
- **Redis 7.x**: `sudo apt install redis-server`
- **Python 3.10+**: For data access layer

### 1. Initialize PostgreSQL

```bash
cd docs/scripts
chmod +x init_postgres.sh
./init_postgres.sh
```

This will:
- Create database `axiomfx_prod`
- Create user `axiomfx_app`
- Create all tables and indexes
- Create initial partitions (2024-2025)
- Generate connection string

### 2. Initialize InfluxDB

```bash
chmod +x init_influxdb.sh
./init_influxdb.sh
```

This will:
- Set up InfluxDB organization and buckets
- Create retention policies (30d, 2y, 7d)
- Configure downsampling tasks
- Generate application token

### 3. Start Redis

```bash
sudo systemctl start redis
sudo systemctl enable redis
```

---

## Configuration

### Environment Variables

Add to `.env` file (created by init scripts):

```bash
# PostgreSQL
DATABASE_URL=postgresql://axiomfx_app:password@localhost:5432/axiomfx_prod

# InfluxDB
INFLUXDB_URL=http://localhost:8086
INFLUXDB_ORG=axiomfx
INFLUXDB_TOKEN=your_token_here

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
```

---

## Database Structure

### PostgreSQL Tables

| Table | Purpose | Partition | Retention |
|-------|---------|-----------|-----------|
| `trades` | Trade lifecycle records | Monthly | 24 months |
| `signals` | Strategy signals | Monthly | 6 months |
| `positions` | Open positions | None | All |
| `orders` | Broker order history | Monthly | 24 months |
| `equity_curve` | Account equity snapshots | Monthly | 36 months |
| `performance_metrics` | Aggregated performance | Quarterly | Permanent |
| `system_logs` | Application logs | Weekly | 90 days |

### InfluxDB Buckets

| Bucket | Retention | Purpose |
|--------|-----------|---------|
| `axiomfx_metrics` | 30 days | High-resolution metrics (1-min) |
| `axiomfx_metrics_long` | 2 years | Downsampled metrics (1-hour) |
| `axiomfx_system` | 7 days | System health metrics |

### Parquet Files

```
data/processed/
├── EURUSD/
│   ├── 2015/
│   │   ├── 2015-01.parquet
│   │   └── ...
│   └── ...
└── ...
```

---

## Maintenance

### Automated Partition Creation

Add to crontab:

```bash
# Create partitions monthly
0 0 1 * * /path/to/scripts/maintain_partitions.sh

# Backup daily
0 3 * * * /path/to/scripts/backup_database.sh
```

### Manual Partition Management

```sql
-- Create partitions for next 3 months
SELECT maintain_partitions();

-- View partition sizes
SELECT * FROM v_partition_info ORDER BY size_bytes DESC;

-- Drop old partitions (>24 months)
SELECT drop_old_partitions('trades', 24);
```

---

## Backup & Restore

### Create Backup

```bash
cd docs/scripts
./backup_database.sh
```

Backups stored in `/backup/postgres/axiomfx_YYYYMMDD_HHMMSS.dump`

### Restore from Backup

```bash
./restore_database.sh /backup/postgres/axiomfx_20241026.dump
```

**⚠️ WARNING**: This will DROP and recreate the database!

---

## Verification

### Check PostgreSQL

```bash
psql postgresql://axiomfx_app:password@localhost:5432/axiomfx_prod

\dt               # List tables
\di               # List indexes
SELECT COUNT(*) FROM trades;
SELECT * FROM v_partition_info;
```

### Check InfluxDB

```bash
influx bucket list --org axiomfx
influx task list --org axiomfx
```

### Check Redis

```bash
redis-cli ping
redis-cli INFO
```

---

## Data Access Layer

### Install Dependencies

```bash
pip install asyncpg pydantic influxdb-client redis pandas pyarrow duckdb
```

### Example Usage

```python
from core.data_access.database import DatabaseManager, get_repositories
from core.data_access.models import TradeCreate
from datetime import datetime
from decimal import Decimal

# Initialize database
db_manager = DatabaseManager()
await db_manager.init_postgres(DATABASE_URL)
await db_manager.init_redis()

# Get repositories
repos = get_repositories()

# Create a trade
trade = await repos["trades"].create_trade(TradeCreate(
    pair="EURUSD",
    strategy="confluence_flow",
    entry_time=datetime.now(),
    entry_price=Decimal("1.08500"),
    side="long",
    position_size=Decimal("100000"),
    stop_loss=Decimal("1.08200")
))

print(f"Created trade #{trade.trade_id}")
```

---

## Monitoring

### Grafana Dashboard

1. Add InfluxDB data source (Flux)
2. Import dashboard templates from `docs/grafana/`
3. Configure alerts for:
   - High drawdown (>10%)
   - Daily loss limit
   - Partition sizes
   - System errors

### Key Metrics to Monitor

- **PostgreSQL**: Connection pool usage, query latency, partition sizes
- **InfluxDB**: Write throughput, query latency, cardinality
- **Redis**: Memory usage, key count, hit rate
- **Disk**: Usage, I/O wait, available space

---

## Troubleshooting

### PostgreSQL Connection Issues

```bash
# Check if PostgreSQL is running
sudo systemctl status postgresql

# Check connection
psql -h localhost -U axiomfx_app -d axiomfx_prod

# View logs
sudo tail -f /var/log/postgresql/postgresql-15-main.log
```

### InfluxDB Connection Issues

```bash
# Check status
sudo systemctl status influxdb

# Test connection
influx ping --host http://localhost:8086

# View logs
sudo journalctl -u influxdb -f
```

### Partition Issues

```sql
-- Check if partitions exist
SELECT * FROM v_partitions_by_table;

-- Manually create partition
SELECT create_monthly_partition('trades', '2025-01-01');

-- Check for missing partitions
SELECT * FROM pg_class WHERE relkind = 'p' AND relname LIKE 'trades%';
```

---

## Performance Tuning

### PostgreSQL

```sql
-- Recommended settings for trading workload
ALTER SYSTEM SET shared_buffers = '2GB';
ALTER SYSTEM SET effective_cache_size = '6GB';
ALTER SYSTEM SET maintenance_work_mem = '512MB';
ALTER SYSTEM SET checkpoint_completion_target = 0.9;
ALTER SYSTEM SET wal_buffers = '16MB';
ALTER SYSTEM SET default_statistics_target = 100;
ALTER SYSTEM SET random_page_cost = 1.1;
ALTER SYSTEM SET effective_io_concurrency = 200;
ALTER SYSTEM SET work_mem = '32MB';
ALTER SYSTEM SET min_wal_size = '1GB';
ALTER SYSTEM SET max_wal_size = '4GB';

-- Restart PostgreSQL
sudo systemctl restart postgresql
```

### Redis

```conf
# /etc/redis/redis.conf
maxmemory 1gb
maxmemory-policy allkeys-lru
save 21600 1  # Snapshot every 6 hours if at least 1 key changed
appendonly no
```

### InfluxDB

```toml
# /etc/influxdb/config.toml
[data]
  cache-max-memory-size = "1g"
  cache-snapshot-memory-size = "25m"
  cache-snapshot-write-cold-duration = "10m"
  compact-full-write-cold-duration = "4h"
```

---

## Migration Guide

### From Development to Production

1. **Backup development data**:
   ```bash
   ./backup_database.sh
   ```

2. **Initialize production database**:
   ```bash
   export AXIOMFX_DB_HOST=production-server
   export AXIOMFX_DB_PASSWORD=secure_production_password
   ./init_postgres.sh
   ```

3. **Migrate data** (optional):
   ```bash
   pg_dump -h dev-server -U axiomfx_app axiomfx_prod | \
       psql -h prod-server -U axiomfx_app axiomfx_prod
   ```

4. **Verify**:
   ```sql
   SELECT COUNT(*) FROM trades;
   SELECT * FROM v_partition_info;
   ```

---

## Security Checklist

- [ ] Change default passwords
- [ ] Enable SSL for PostgreSQL connections
- [ ] Configure firewall rules (PostgreSQL: 5432, InfluxDB: 8086, Redis: 6379)
- [ ] Restrict database user permissions
- [ ] Enable Redis authentication
- [ ] Regular backup testing
- [ ] Encrypt sensitive fields (broker API keys)
- [ ] Set up audit logging
- [ ] Monitor for suspicious queries

---

## Additional Resources

- **Documentation**: `docs/database-architecture.md`
- **ERD Diagrams**: `docs/entity-relationship-diagrams.md`
- **Partitioning Strategy**: `docs/data-partitioning-strategy.md`
- **Data Access Layer**: `docs/data-access-layer-design.md`
- **SQL Schemas**: `docs/schemas/`
- **InfluxDB Config**: `docs/configs/`

---

## Support

For issues or questions:
1. Check logs: `/var/log/axiomfx/`
2. Review troubleshooting section above
3. Check PostgreSQL logs: `/var/log/postgresql/`
4. Verify configuration in `.env` file

---

**Version**: 1.0  
**Last Updated**: 2024-10-26  
**Author**: database-architect droid
