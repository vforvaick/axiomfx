# AxiomFX Data Partitioning Strategy

## Overview

This document defines the comprehensive partitioning strategy for AxiomFX data storage, ensuring scalability, performance, and maintainability across all data layers.

---

## 1. Parquet Files (Historical OHLC Data)

### Partitioning Scheme

```
data/processed/
├── {PAIR}/
│   ├── {YEAR}/
│   │   ├── {YEAR}-{MONTH}.parquet
│   │   └── ...
│   └── ...
└── ...
```

### Example Structure

```
data/processed/
├── EURUSD/
│   ├── 2015/
│   │   ├── 2015-01.parquet (Jan 2015 data)
│   │   ├── 2015-02.parquet (Feb 2015 data)
│   │   └── ...
│   ├── 2016/
│   │   ├── 2016-01.parquet
│   │   └── ...
│   └── 2024/
│       ├── 2024-10.parquet (Oct 2024 data)
│       └── ...
├── USDJPY/
│   ├── 2015/
│   └── ...
├── GBPUSD/
└── XAUUSD/
```

### Partitioning Rationale

| Decision | Rationale |
|----------|-----------|
| **By Pair** | Enables parallel loading, pair-specific backtests, isolated backups |
| **By Year (Directory)** | Organizes data chronologically, easy to archive old years to cold storage |
| **By Month (File)** | Balances file count vs file size, 10-50 MB per file (optimal for SSD) |
| **Monthly Granularity** | Typical backtest loads 6-24 months, monthly files minimize I/O |

### File Specifications

```python
# Parquet file schema
{
    'timestamp': 'datetime64[ns]',  # UTC timezone
    'open': 'float32',               # 5 decimal precision
    'high': 'float32',
    'low': 'float32',
    'close': 'float32',
    'volume': 'int32',               # Tick volume
    'spread': 'float32',             # Bid-ask spread in pips
    'tick_count': 'int32'            # Number of ticks aggregated
}

# Compression: Snappy (fast decompression, good compression ratio)
# Typical file size: 5-20 MB compressed
# Uncompressed: 50-200 MB per month (1-minute OHLC data)
```

### Access Patterns & Performance

**Pattern 1: Single-pair backtest (1 year)**
```python
# Load all 2024 data for EURUSD
import duckdb
df = duckdb.query("""
    SELECT * FROM read_parquet('data/processed/EURUSD/2024/*.parquet')
    ORDER BY timestamp
""").to_df()

# Expected performance: ~2-3 seconds for 12 files (~200 MB total)
```

**Pattern 2: Multi-pair backtest (6 months)**
```python
# Load Q2 2024 data for EURUSD, USDJPY, GBPUSD
pairs = ['EURUSD', 'USDJPY', 'GBPUSD']
dfs = {}

for pair in pairs:
    dfs[pair] = duckdb.query(f"""
        SELECT * FROM read_parquet('data/processed/{pair}/2024/2024-0[4-6].parquet')
        ORDER BY timestamp
    """).to_df()

# Expected performance: ~5-7 seconds for 18 files (~300 MB total)
# Parallel loading possible with multiprocessing
```

**Pattern 3: Specific date range**
```python
# Load EURUSD data from May 15 to July 20, 2024
df = duckdb.query("""
    SELECT * FROM read_parquet('data/processed/EURUSD/2024/2024-0[5-7].parquet')
    WHERE timestamp >= '2024-05-15' AND timestamp <= '2024-07-20'
""").to_df()

# Partition pruning: Only loads 3 files instead of entire year
```

### Storage Optimization

**Compression comparison:**
```
1-minute OHLC data for EURUSD (1 month):
- Uncompressed: 180 MB
- Gzip (level 6): 25 MB (compression time: 8 seconds)
- Snappy: 45 MB (compression time: 1 second)
- LZ4: 50 MB (compression time: 0.5 seconds)

Selected: Snappy (best balance of speed and compression)
```

**Column pruning optimization:**
```python
# Read only necessary columns (saves I/O)
df = duckdb.query("""
    SELECT timestamp, close, volume 
    FROM read_parquet('data/processed/EURUSD/2024/*.parquet')
""").to_df()

# Reads only 3 columns instead of 8 (50% faster)
```

### Maintenance Operations

**Monthly archival process:**
```bash
#!/bin/bash
# Archive data older than 5 years to cold storage

SOURCE_DIR="/data/processed"
ARCHIVE_DIR="/backup/cold_storage"
CUTOFF_YEAR=$(($(date +%Y) - 5))

for pair_dir in "$SOURCE_DIR"/*; do
    pair=$(basename "$pair_dir")
    for year_dir in "$pair_dir"/*; do
        year=$(basename "$year_dir")
        if [ "$year" -lt "$CUTOFF_YEAR" ]; then
            echo "Archiving $pair/$year..."
            mkdir -p "$ARCHIVE_DIR/$pair"
            mv "$year_dir" "$ARCHIVE_DIR/$pair/"
        fi
    done
done
```

**Parquet file validation:**
```python
import pyarrow.parquet as pq

def validate_parquet_file(filepath):
    """Validate Parquet file integrity"""
    try:
        table = pq.read_table(filepath)
        
        # Check schema
        expected_columns = ['timestamp', 'open', 'high', 'low', 'close', 
                            'volume', 'spread', 'tick_count']
        assert set(table.column_names) == set(expected_columns)
        
        # Check row count (1-minute data: ~44,640 candles/month)
        assert 20000 <= len(table) <= 50000
        
        # Check for nulls
        assert table['close'].null_count == 0
        
        print(f"✓ Valid: {filepath} ({len(table)} rows)")
        return True
    except Exception as e:
        print(f"✗ Invalid: {filepath} - {e}")
        return False
```

---

## 2. PostgreSQL Table Partitioning

### Partitioning Strategy by Table

| Table | Strategy | Interval | Retention | Notes |
|-------|----------|----------|-----------|-------|
| `trades` | Range (entry_time) | Monthly | 24 months | Most critical data, moderate volume |
| `signals` | Range (timestamp) | Monthly | 6 months | High volume, can be pruned |
| `orders` | Range (placed_at) | Monthly | 24 months | Broker reconciliation requires history |
| `equity_curve` | Range (timestamp) | Monthly | 36 months | Performance tracking, keep longer |
| `performance_metrics` | Range (date) | Quarterly | Permanent | Low volume, historical analysis |
| `system_logs` | Range (timestamp) | Weekly | 90 days | High volume, short retention |

### Partition Naming Convention

```sql
-- Pattern: {table_name}_{YYYY}_{MM} for monthly
trades_2024_10  -- October 2024
trades_2024_11  -- November 2024

-- Pattern: {table_name}_{YYYY}_w{WW} for weekly
system_logs_2024_w43  -- Week 43 of 2024

-- Pattern: {table_name}_{YYYY}_q{Q} for quarterly
performance_metrics_2024_q4  -- Q4 2024
```

### Partition Size Targets

**Trades table:**
```
Expected volume: 50 trades/month (conservative)
Row size: ~1 KB (with JSONB)
Partition size: ~50 KB per month (negligible)

At 500 trades/month (aggressive):
Partition size: ~500 KB per month (still small)

Sweet spot: Monthly partitions, 24-month retention = 24 partitions
```

**Signals table:**
```
Expected volume: 15,000 signals/month (500/day)
Row size: ~0.5 KB
Partition size: ~7.5 MB per month

At 6-month retention: 45 MB total (6 partitions)
Sweet spot: Monthly partitions, auto-cleanup after 6 months
```

**System_logs table:**
```
Expected volume: 300,000 logs/month (10,000/day)
Row size: ~0.2 KB
Partition size: ~60 MB per month

At 90-day retention: ~180 MB (12-14 weekly partitions)
Sweet spot: Weekly partitions, auto-cleanup after 90 days
```

### Partition Maintenance Schedule

```sql
-- Automated maintenance function (called by cron)
CREATE OR REPLACE FUNCTION maintain_partitions()
RETURNS TEXT AS $$
DECLARE
    result TEXT := '';
BEGIN
    -- Create future partitions (3 months ahead)
    result := result || create_future_partitions('trades', 3);
    result := result || create_future_partitions('signals', 3);
    result := result || create_future_partitions('orders', 3);
    result := result || create_future_partitions('equity_curve', 3);
    
    -- Create weekly partitions for logs (4 weeks ahead)
    FOR i IN 0..3 LOOP
        result := result || create_weekly_partition('system_logs', 
            DATE_TRUNC('week', CURRENT_DATE) + (i || ' weeks')::INTERVAL);
    END LOOP;
    
    -- Drop old partitions (optional, run quarterly)
    -- result := result || drop_old_partitions('signals', 6);  -- 6 months retention
    -- result := result || drop_old_partitions('system_logs', 3);  -- 90 days
    
    RETURN result;
END;
$$ LANGUAGE plpgsql;

-- Schedule via cron: 0 0 1 * * (midnight on 1st of month)
-- Or pg_cron: SELECT cron.schedule('maintain-partitions', '0 0 1 * *', 
--                                   'SELECT maintain_partitions();');
```

### Partition Pruning Examples

**Example 1: Query last month's trades**
```sql
-- PostgreSQL automatically prunes partitions
SELECT * FROM trades
WHERE entry_time >= '2024-10-01' AND entry_time < '2024-11-01';

-- Only scans trades_2024_10 partition (not all 24 partitions)
-- Performance: 10-50ms for 500 rows
```

**Example 2: Query trades across multiple months**
```sql
-- Query Q4 2024 trades
SELECT * FROM trades
WHERE entry_time >= '2024-10-01' AND entry_time < '2025-01-01';

-- Scans 3 partitions: trades_2024_10, trades_2024_11, trades_2024_12
-- Performance: 30-100ms for 1,500 rows
```

**Example 3: Query without partition key (full scan)**
```sql
-- Bad query: no partition pruning
SELECT * FROM trades WHERE pair = 'EURUSD' AND status = 'open';

-- Scans ALL partitions (slow if many partitions)
-- Performance: 100-500ms for 24 partitions

-- Better: Include partition key
SELECT * FROM trades 
WHERE entry_time >= NOW() - INTERVAL '30 days'
  AND pair = 'EURUSD' AND status = 'open';

-- Scans only 1 partition
-- Performance: 10-20ms
```

### Monitoring Partition Health

```sql
-- View: Monitor partition sizes
SELECT 
    parent_table,
    partition_name,
    pg_size_pretty(pg_total_relation_size(partition_name::regclass)) as size,
    pg_get_expr(relpartbound, oid) as partition_bounds
FROM v_partitions_by_table
ORDER BY pg_total_relation_size(partition_name::regclass) DESC
LIMIT 20;

-- Alert if any partition exceeds 100 MB
-- (indicates unexpected data volume)
```

**Automated alerts:**
```python
# monitoring/check_partition_sizes.py
import psycopg2

def check_partition_sizes(threshold_mb=100):
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT partition_name, 
               pg_total_relation_size(partition_name::regclass) / 1024 / 1024 as size_mb
        FROM v_partitions_by_table
        WHERE pg_total_relation_size(partition_name::regclass) / 1024 / 1024 > %s
    """, (threshold_mb,))
    
    oversized = cursor.fetchall()
    
    if oversized:
        alert_message = f"⚠️ Large partitions detected:\n"
        for partition, size in oversized:
            alert_message += f"  - {partition}: {size:.2f} MB\n"
        
        send_telegram_alert(alert_message)
    
    conn.close()

# Run daily via cron
```

---

## 3. InfluxDB Retention & Downsampling

### Bucket Structure & Retention

```
axiomfx_metrics (30-day retention)
├── Raw metrics at 1-second to 1-minute resolution
├── Trading metrics: P&L, drawdown, equity
├── Execution metrics: slippage, fill time, latency
├── Risk metrics: VaR, exposure, leverage
└── Auto-downsampled to axiomfx_metrics_long

axiomfx_metrics_long (2-year retention)
├── Aggregated metrics at 1-hour resolution
├── Min, max, mean, median for each metric
└── Historical performance analysis

axiomfx_system (7-day retention)
├── System health metrics
├── CPU, memory, disk I/O
└── Error rates, uptime
```

### Downsampling Strategy

**1-minute to 1-hour aggregation:**
```flux
// Runs every hour (5 minutes past the hour)
from(bucket: "axiomfx_metrics")
  |> range(start: -1h)
  |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
  |> aggregateWindow(every: 1h, fn: mean)
  |> to(bucket: "axiomfx_metrics_long")
```

**Multi-statistic aggregation:**
```flux
// Preserve min, max, mean, median for analysis
from(bucket: "axiomfx_metrics")
  |> range(start: -1h)
  |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
  |> aggregateWindow(
      every: 1h,
      fn: (tables=<-, column) => tables
        |> mean() |> set(key: "stat", value: "mean")
        |> union(tables: tables |> max() |> set(key: "stat", value: "max"))
        |> union(tables: tables |> min() |> set(key: "stat", value: "min"))
    )
  |> to(bucket: "axiomfx_metrics_long")
```

### Data Lifecycle

```
┌─────────────────┐
│  Write (1-min)  │  ──────►  axiomfx_metrics (30 days)
└─────────────────┘                    │
                                       │ Downsample (hourly)
                                       ▼
                        axiomfx_metrics_long (2 years)
                                       │
                                       │ After 2 years
                                       ▼
                              [Auto-deleted by retention policy]
```

### Query Performance by Bucket

| Query | Bucket | Resolution | Time Range | Performance |
|-------|--------|-----------|------------|-------------|
| Live dashboard | `axiomfx_metrics` | 1-minute | Last 24h | <100ms |
| Weekly review | `axiomfx_metrics` | 1-minute | Last 7 days | <200ms |
| Monthly analysis | `axiomfx_metrics_long` | 1-hour | Last 30 days | <300ms |
| Yearly trends | `axiomfx_metrics_long` | 1-hour | Last 12 months | <500ms |

### Storage Estimates

**Raw metrics (axiomfx_metrics):**
```
Measurements: 5 (trading, execution, risk, market, system)
Write frequency: 1 point/minute per measurement
Tags: 4 per measurement (strategy, pair, environment, broker)
Fields: 8 per measurement

Storage per day: ~100 MB
30-day retention: ~3 GB
```

**Downsampled metrics (axiomfx_metrics_long):**
```
Write frequency: 1 point/hour per measurement
2-year retention: ~15 GB
```

**Total InfluxDB storage: ~18 GB**
- Recommendation: Allocate 50 GB for buffer

---

## 4. Redis Key Partitioning

### Key Patterns & TTL Strategy

```
# Live positions (ephemeral)
position:{pair}:{position_id} → Hash
TTL: Until position closed (no fixed TTL)

# Market data (short-lived)
market:{pair}:price → String
market:{pair}:spread → String
TTL: 60 seconds

# Strategy state (session-based)
strategy:{strategy_name}:state → Hash
TTL: End of day (86400 seconds)

# Risk limits (daily reset)
risk:daily_loss_limit → String
risk:max_drawdown_percent → String
TTL: Until midnight (dynamic)
```

### Memory Management

**Eviction policy:**
```
maxmemory 1gb
maxmemory-policy allkeys-lru  # Least Recently Used eviction
```

**Key space analysis:**
```
# Estimate memory usage
Position keys: 100 positions × 500 bytes = 50 KB
Market keys: 10 pairs × 3 keys × 100 bytes = 3 KB
Strategy keys: 5 strategies × 1 KB = 5 KB
Risk keys: 10 keys × 100 bytes = 1 KB

Total: ~60 KB (negligible, 1 GB is overkill)
```

**Persistence strategy:**
```
# RDB snapshots every 6 hours (for recovery)
save 21600 1

# AOF disabled (positions can be rebuilt from PostgreSQL)
appendonly no
```

---

## 5. Cross-Database Data Flow

### Data Pipeline Architecture

```
┌─────────────┐
│   Market    │
│    Data     │
└─────────────┘
       │
       ▼
┌─────────────┐
│  Strategy   │  ──signals──►  PostgreSQL (signals table)
│   Engine    │
└─────────────┘
       │
       ▼ (high confidence signal)
┌─────────────┐
│  Executor   │  ──order──►  PostgreSQL (orders table)
└─────────────┘
       │
       ▼ (filled)
┌─────────────┐
│ Position    │  ──create──►  PostgreSQL (positions, trades)
│  Manager    │              Redis (live position cache)
└─────────────┘              InfluxDB (metrics)
       │
       ▼ (price update)
┌─────────────┐
│  Monitor    │  ──update──►  Redis (current price, unrealized P&L)
└─────────────┘              InfluxDB (equity curve)
       │
       ▼ (closed)
┌─────────────┐
│   Close     │  ──finalize──►  PostgreSQL (update trades, positions)
│   Position  │                 Redis (delete position key)
└─────────────┘                 InfluxDB (final metrics)
```

### Consistency Guarantees

**Strong consistency (PostgreSQL):**
- Trades, orders, positions (ACID transactions)
- Critical financial records must be consistent

**Eventual consistency (Redis + InfluxDB):**
- Live position state in Redis
- If Redis fails, rebuild from PostgreSQL
- Metrics in InfluxDB (async writes, can tolerate loss)

**Recovery procedure:**
```python
def rebuild_redis_from_postgres():
    """Rebuild Redis state from PostgreSQL after failure"""
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    
    # Get all open positions
    cursor.execute("""
        SELECT position_id, pair, side, size, entry_price, 
               current_price, stop_loss, unrealized_pnl_usd
        FROM positions
        WHERE status = 'open'
    """)
    
    for row in cursor.fetchall():
        position_id, pair, side, size, entry_price, \
            current_price, stop_loss, unrealized_pnl = row
        
        # Recreate Redis hash
        redis_client.hset(f"position:{pair}:{position_id}", mapping={
            "entry_price": entry_price,
            "current_price": current_price,
            "size": size,
            "side": side,
            "stop_loss": stop_loss,
            "unrealized_pnl": unrealized_pnl
        })
    
    conn.close()
```

---

## 6. Backup & Archival Strategy

### Backup Schedule by Data Type

| Data | Frequency | Retention | Method |
|------|-----------|-----------|--------|
| PostgreSQL (full) | Daily | 30 days | pg_dump + compression |
| PostgreSQL (WAL) | 15 minutes | 7 days | WAL archiving |
| Parquet files | Weekly | Permanent | Rsync to backup SSD |
| InfluxDB | Daily | 90 days | InfluxDB backup utility |
| Redis | 6 hours | 7 days | RDB snapshots (optional) |

### Archival Strategy (Cold Storage)

**Parquet files older than 5 years:**
```bash
# Move to external HDD or cloud storage
SOURCE: /data/processed/EURUSD/2015/
DEST: /backup/cold_storage/EURUSD/2015/

Compression: Tar + gzip (additional 2x compression)
Access: Restored on-demand for historical backtests
```

**PostgreSQL historical trades (older than 2 years):**
```sql
-- Export to CSV and archive
\copy (SELECT * FROM trades WHERE entry_time < '2022-01-01') TO '/backup/trades_archive_2021.csv' CSV HEADER;

-- Drop old partitions (after verification)
DROP TABLE trades_2021_01;
DROP TABLE trades_2021_02;
...
```

---

## 7. Performance Monitoring & Alerts

### Key Metrics to Monitor

```
PostgreSQL:
- Partition count per table (target: <24 for monthly)
- Partition size (alert if >100 MB)
- Query latency (alert if >1 second)
- Connection pool usage (alert if >80%)

Parquet:
- File count per pair (target: <120 files for 10 years)
- File size (target: 10-50 MB per file)
- Load time (alert if >5 seconds for 1 year)

InfluxDB:
- Write lag (alert if >60 seconds)
- Cardinality (alert if >1M series)
- Disk usage (alert if >80%)

Redis:
- Memory usage (alert if >80% of maxmemory)
- Key count (should be <1,000)
- Eviction rate (alert if >10/sec)
```

### Automated Maintenance Tasks

```yaml
# Cron schedule
0 0 * * * /opt/axiomfx/scripts/validate_parquet_files.sh
0 1 1 * * /opt/axiomfx/scripts/create_postgres_partitions.sh
0 2 * * 0 /opt/axiomfx/scripts/backup_parquet_files.sh
0 3 * * * /opt/axiomfx/scripts/backup_postgres.sh
0 4 1 * * /opt/axiomfx/scripts/archive_old_data.sh
```

---

## 8. Summary & Recommendations

### Partition Strategy Summary

| Data Type | Partitioning | Rationale |
|-----------|--------------|-----------|
| Parquet (OHLC) | By pair/month | Parallel loads, optimal file size |
| PostgreSQL (trades) | Monthly range | Moderate volume, 2-year retention |
| PostgreSQL (signals) | Monthly range | High volume, 6-month retention |
| PostgreSQL (logs) | Weekly range | Very high volume, 90-day retention |
| InfluxDB | 30d → 2y buckets | Time-series optimization, auto-downsampling |
| Redis | Key patterns + TTL | In-memory, ephemeral data |

### Performance Targets

✅ **Backtesting:** Load 1 year of data in <5 seconds
✅ **Live trading:** Write trade record in <10ms
✅ **Dashboard queries:** Return in <500ms
✅ **Partition maintenance:** Automated, zero downtime

### Scalability Projections

**Current design supports:**
- 10 currency pairs
- 500 trades/month
- 15,000 signals/month
- 5-year operational horizon

**Scaling triggers:**
- If trading 50+ pairs: Consider sharding PostgreSQL by pair
- If >5,000 trades/month: Switch to weekly partitions
- If >100 GB Parquet data: Implement tiered storage (hot/warm/cold)

---

**Document Version:** 1.0  
**Last Updated:** 2024-10-26  
**Author:** database-architect droid
