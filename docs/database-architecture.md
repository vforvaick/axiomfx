# AxiomFX Database Architecture

## Executive Summary

This document defines the comprehensive database architecture for AxiomFX, an autonomous, multi-pair FX trading system. The architecture is designed for:
- **High-volume historical data** (10+ years, multiple pairs)
- **Real-time trade execution and monitoring**
- **Performance analytics and risk management**
- **Scalability** (100M+ historical records, sub-millisecond operational queries)
- **Reliability** (ACID compliance for trade records, durability for audit trails)

---

## 1. Technology Stack & Rationale

### 1.1 Polyglot Persistence Strategy

We employ a **polyglot persistence** approach, selecting the optimal database technology for each data access pattern:

| Data Type | Technology | Rationale |
|-----------|-----------|-----------|
| **Historical OHLC/Tick Data** | **Apache Parquet** (file-based) | - Columnar format optimized for analytics<br>- Excellent compression (10-20x)<br>- Fast bulk reads for backtesting<br>- Partition-friendly (by year/month/pair)<br>- No operational overhead |
| **Operational Trade Records** | **PostgreSQL 15+** | - ACID compliance for trade integrity<br>- Rich query capabilities (window functions, CTEs)<br>- JSON support for flexible metadata<br>- Excellent partitioning support<br>- Mature ecosystem |
| **Time-Series Metrics** | **InfluxDB 2.x** | - Purpose-built for time-series<br>- Efficient downsampling and retention<br>- Native Grafana integration<br>- Tag-based indexing<br>- Built-in aggregation functions |
| **Real-Time State** | **Redis 7.x** | - Sub-millisecond latency<br>- In-memory speed for live positions<br>- Pub/sub for live updates<br>- TTL for ephemeral data<br>- Atomic operations for race conditions |
| **Search & Logs** | **PostgreSQL (JSONB)** | - Full-text search capabilities<br>- No additional infrastructure<br>- Transaction log correlation<br>- Upgrade path to Elasticsearch if needed |

### 1.2 Technology Selection Decision Matrix

| Requirement | PostgreSQL | InfluxDB | Parquet | Redis |
|-------------|-----------|----------|---------|-------|
| ACID compliance | ✅ | ❌ | ❌ | ⚠️ (limited) |
| Analytical queries | ✅ | ⚠️ | ✅✅ | ❌ |
| Time-series optimization | ⚠️ | ✅✅ | ⚠️ | ❌ |
| Write throughput | ⚠️ | ✅✅ | ✅ | ✅✅ |
| Storage efficiency | ⚠️ | ✅ | ✅✅ | ❌ |
| Real-time latency | ⚠️ | ⚠️ | ❌ | ✅✅ |
| Operational complexity | ⚠️ | ⚠️ | ✅ | ⚠️ |
| Query flexibility | ✅✅ | ⚠️ | ⚠️ | ❌ |

---

## 2. Database Architecture Layers

### 2.1 Data Layer Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Application Layer                        │
│              (Python: core/backtester.py, executor.py)     │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                Data Access Layer (DAL)                      │
│  - HistoricalDataRepository (Parquet reader)               │
│  - TradeRepository (PostgreSQL)                            │
│  - MetricsRepository (InfluxDB)                            │
│  - LiveStateCache (Redis)                                  │
└─────────────────────────────────────────────────────────────┘
                            ▼
┌─────────────────┬──────────────┬──────────────┬────────────┐
│   PostgreSQL    │   InfluxDB   │   Parquet    │   Redis    │
│   (Trades,      │   (Metrics,  │  (Historical │  (Live     │
│   Signals,      │   Monitoring)│   OHLC Data) │  Positions)│
│   Orders)       │              │              │            │
└─────────────────┴──────────────┴──────────────┴────────────┘
```

### 2.2 Data Flow Patterns

#### **Backtesting Flow** (Bulk Read)
```
Parquet Files → Pandas DataFrame → VectorBT → PostgreSQL (results)
                                              ↓
                                        InfluxDB (metrics)
```

#### **Live Trading Flow** (Write-Heavy)
```
Market Data → Strategy Signal → Redis (position state)
                              ↓
                         PostgreSQL (trade record)
                              ↓
                         InfluxDB (metrics)
                              ↓
                         Telegram (alert)
```

#### **Analytics Flow** (Read-Heavy)
```
PostgreSQL (trades) → Aggregation → Grafana Dashboard
InfluxDB (metrics)  ↗
```

---

## 3. Data Storage Strategy

### 3.1 Historical OHLC/Tick Data (Parquet)

**Structure:**
```
data/processed/
├── EURUSD/
│   ├── 2015/
│   │   ├── 2015-01.parquet
│   │   ├── 2015-02.parquet
│   │   └── ...
│   ├── 2016/
│   └── ...
├── USDJPY/
│   └── ...
└── XAUUSD/
    └── ...
```

**Schema:**
```python
{
    'timestamp': 'datetime64[ns]',
    'open': 'float32',
    'high': 'float32',
    'low': 'float32',
    'close': 'float32',
    'volume': 'int32',
    'spread': 'float32',  # bid-ask spread in pips
    'tick_count': 'int32'  # aggregated tick volume
}
```

**Partitioning Strategy:**
- **By Pair**: Each currency pair in separate directory
- **By Month**: Monthly files for balance between file count and query efficiency
- **Compression**: Snappy (good balance of speed/compression)

**Rationale:**
- 10 years × 12 months × 30 pairs = ~3,600 files (manageable)
- Typical file size: 5-20 MB compressed (fast to read)
- Supports parallel loading for multi-pair backtests
- No database operational overhead

### 3.2 PostgreSQL Schema Design

#### Database: `axiomfx_prod`

**Advantages of PostgreSQL for operational data:**
- ACID compliance ensures trade record integrity
- Partitioning support for scalability
- JSONB for flexible metadata (indicators, market context)
- Window functions for performance calculations
- Rich indexing (B-tree, GiST, GIN)

---

## 4. PostgreSQL Schemas

### 4.1 Trades Table

```sql
CREATE TABLE trades (
    trade_id BIGSERIAL PRIMARY KEY,
    pair VARCHAR(10) NOT NULL,
    strategy VARCHAR(50) NOT NULL,
    
    -- Entry details
    entry_time TIMESTAMP NOT NULL,
    entry_price NUMERIC(12, 5) NOT NULL,
    
    -- Exit details
    exit_time TIMESTAMP,
    exit_price NUMERIC(12, 5),
    
    -- Position details
    side VARCHAR(10) NOT NULL CHECK (side IN ('long', 'short')),
    position_size NUMERIC(15, 8) NOT NULL,
    
    -- Risk management
    stop_loss NUMERIC(12, 5),
    take_profit NUMERIC(12, 5),
    actual_stop NUMERIC(12, 5),  -- where stopped out
    
    -- Performance
    pnl_pips NUMERIC(10, 2),
    pnl_usd NUMERIC(12, 2),
    pnl_percent NUMERIC(6, 4),
    
    -- Execution quality
    slippage_entry NUMERIC(10, 5),  -- entry slippage in pips
    slippage_exit NUMERIC(10, 5),
    spread_at_entry NUMERIC(10, 5),
    
    -- Context
    entry_reason TEXT,  -- "Confluence: 61.8 Fib + 200 EMA + liquidity sweep"
    exit_reason TEXT,   -- "TP1 hit at resistance", "Time decay", "Trailing stop"
    regime_state VARCHAR(20),  -- "trending", "ranging", "volatile"
    
    -- Metadata
    indicators JSONB,  -- {"atr_14": 0.0045, "rsi_14": 35.2, "macd_signal": "bullish"}
    market_context JSONB,  -- {"vix": 15.2, "dxy": 103.5, "news_events": ["FOMC"]}
    
    -- Audit
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    
    -- Status
    status VARCHAR(20) DEFAULT 'open' CHECK (status IN ('open', 'closed', 'cancelled'))
) PARTITION BY RANGE (entry_time);

-- Indexes
CREATE INDEX idx_trades_pair_time ON trades (pair, entry_time DESC);
CREATE INDEX idx_trades_strategy_time ON trades (strategy, entry_time DESC);
CREATE INDEX idx_trades_status ON trades (status) WHERE status = 'open';
CREATE INDEX idx_trades_indicators ON trades USING GIN (indicators);
CREATE INDEX idx_trades_pnl ON trades (pnl_usd) WHERE status = 'closed';

-- Partitions (by month)
CREATE TABLE trades_2024_10 PARTITION OF trades
    FOR VALUES FROM ('2024-10-01') TO ('2024-11-01');

CREATE TABLE trades_2024_11 PARTITION OF trades
    FOR VALUES FROM ('2024-11-01') TO ('2024-12-01');

-- Create partitions for 2 years ahead via script
```

### 4.2 Signals Table

```sql
CREATE TABLE signals (
    signal_id BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMP NOT NULL,
    pair VARCHAR(10) NOT NULL,
    strategy VARCHAR(50) NOT NULL,
    
    -- Signal details
    signal_type VARCHAR(10) NOT NULL CHECK (signal_type IN ('long', 'short', 'exit', 'neutral')),
    confidence NUMERIC(4, 3) CHECK (confidence BETWEEN 0 AND 1),  -- 0.0 to 1.0
    
    -- Price levels
    current_price NUMERIC(12, 5) NOT NULL,
    suggested_entry NUMERIC(12, 5),
    suggested_stop NUMERIC(12, 5),
    suggested_tp NUMERIC(12, 5),
    
    -- Technical indicators
    indicators JSONB NOT NULL,
    -- Example: {
    --   "rsi_14": 35.2,
    --   "macd_histogram": 0.0023,
    --   "atr_14": 0.0045,
    --   "confluence_zone": 1.0850,
    --   "liquidity_sweep": true
    -- }
    
    -- Market regime
    regime_state VARCHAR(20),
    regime_confidence NUMERIC(4, 3),
    volatility_regime VARCHAR(20),  -- "low", "medium", "high"
    
    -- Decision factors
    entry_conditions JSONB,
    -- Example: {
    --   "liquidity_sweep": true,
    --   "confluence_zone": true,
    --   "trend_aligned": true,
    --   "spread_acceptable": true,
    --   "risk_reward": 2.8
    -- }
    
    -- Outcome (if traded)
    was_traded BOOLEAN DEFAULT FALSE,
    trade_id BIGINT REFERENCES trades(trade_id),
    
    -- Audit
    created_at TIMESTAMP DEFAULT NOW()
) PARTITION BY RANGE (timestamp);

-- Indexes
CREATE INDEX idx_signals_pair_time ON signals (pair, timestamp DESC);
CREATE INDEX idx_signals_strategy ON signals (strategy, timestamp DESC);
CREATE INDEX idx_signals_type ON signals (signal_type, timestamp DESC);
CREATE INDEX idx_signals_confidence ON signals (confidence DESC) WHERE confidence > 0.7;
CREATE INDEX idx_signals_indicators ON signals USING GIN (indicators);
CREATE INDEX idx_signals_untraded ON signals (was_traded, confidence) WHERE was_traded = FALSE;

-- Partitions
CREATE TABLE signals_2024_10 PARTITION OF signals
    FOR VALUES FROM ('2024-10-01') TO ('2024-11-01');
```

### 4.3 Positions Table (Live State)

```sql
CREATE TABLE positions (
    position_id BIGSERIAL PRIMARY KEY,
    trade_id BIGINT REFERENCES trades(trade_id),
    
    pair VARCHAR(10) NOT NULL,
    strategy VARCHAR(50) NOT NULL,
    
    -- Position details
    side VARCHAR(10) NOT NULL CHECK (side IN ('long', 'short')),
    size NUMERIC(15, 8) NOT NULL,
    
    -- Price levels
    entry_price NUMERIC(12, 5) NOT NULL,
    current_price NUMERIC(12, 5),
    stop_loss NUMERIC(12, 5) NOT NULL,
    take_profit NUMERIC(12, 5),
    
    -- Trailing stop
    trailing_stop_distance NUMERIC(10, 5),  -- in pips
    highest_price NUMERIC(12, 5),  -- for long positions
    lowest_price NUMERIC(12, 5),   -- for short positions
    
    -- Performance tracking
    unrealized_pnl_usd NUMERIC(12, 2),
    unrealized_pnl_pips NUMERIC(10, 2),
    mae NUMERIC(10, 2),  -- Maximum Adverse Excursion
    mfe NUMERIC(10, 2),  -- Maximum Favorable Excursion
    
    -- Risk metrics
    risk_amount_usd NUMERIC(12, 2),  -- 1% of account
    risk_reward_ratio NUMERIC(6, 2),
    
    -- Status
    status VARCHAR(20) DEFAULT 'open' CHECK (status IN ('open', 'partial', 'closed')),
    
    -- Broker details
    broker_order_id VARCHAR(100),
    broker VARCHAR(20),  -- "OANDA", "IBKR"
    
    -- Timestamps
    opened_at TIMESTAMP NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMP,
    last_updated TIMESTAMP DEFAULT NOW(),
    
    -- Metadata
    metadata JSONB
);

-- Indexes
CREATE INDEX idx_positions_status ON positions (status) WHERE status = 'open';
CREATE INDEX idx_positions_pair ON positions (pair, status);
CREATE INDEX idx_positions_strategy ON positions (strategy, status);
CREATE INDEX idx_positions_trade_id ON positions (trade_id);
CREATE INDEX idx_positions_broker_order ON positions (broker_order_id);
```

### 4.4 Equity Curve Table

```sql
CREATE TABLE equity_curve (
    snapshot_id BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMP NOT NULL,
    
    -- Account metrics
    balance NUMERIC(15, 2) NOT NULL,  -- closed P&L
    equity NUMERIC(15, 2) NOT NULL,   -- balance + unrealized P&L
    margin_used NUMERIC(15, 2),
    margin_available NUMERIC(15, 2),
    margin_level NUMERIC(8, 2),  -- percentage
    
    -- Drawdown metrics
    peak_balance NUMERIC(15, 2),
    drawdown_usd NUMERIC(15, 2),
    drawdown_percent NUMERIC(6, 4),
    underwater_days INTEGER,  -- days since last equity high
    
    -- Position metrics
    open_positions INTEGER DEFAULT 0,
    total_exposure_usd NUMERIC(15, 2),
    long_exposure_usd NUMERIC(15, 2),
    short_exposure_usd NUMERIC(15, 2),
    
    -- Daily metrics
    daily_pnl NUMERIC(12, 2),
    daily_return_percent NUMERIC(6, 4),
    
    -- Risk metrics
    var_95 NUMERIC(12, 2),  -- Value at Risk (95% confidence)
    sharpe_ratio_rolling_30d NUMERIC(6, 4),
    
    -- Metadata
    snapshot_type VARCHAR(20) DEFAULT 'scheduled',  -- 'scheduled', 'trade_close', 'drawdown_alert'
    metadata JSONB,
    
    created_at TIMESTAMP DEFAULT NOW()
) PARTITION BY RANGE (timestamp);

-- Indexes
CREATE INDEX idx_equity_timestamp ON equity_curve (timestamp DESC);
CREATE INDEX idx_equity_drawdown ON equity_curve (drawdown_percent DESC);
CREATE INDEX idx_equity_snapshot_type ON equity_curve (snapshot_type, timestamp DESC);

-- Partitions (by month)
CREATE TABLE equity_curve_2024_10 PARTITION OF equity_curve
    FOR VALUES FROM ('2024-10-01') TO ('2024-11-01');
```

### 4.5 Performance Metrics Table

```sql
CREATE TABLE performance_metrics (
    metric_id BIGSERIAL PRIMARY KEY,
    date DATE NOT NULL,
    
    -- Aggregation scope
    strategy VARCHAR(50),  -- NULL for all strategies
    pair VARCHAR(10),      -- NULL for all pairs
    
    -- Performance metrics
    total_trades INTEGER,
    winning_trades INTEGER,
    losing_trades INTEGER,
    win_rate NUMERIC(6, 4),
    
    -- P&L metrics
    gross_profit NUMERIC(15, 2),
    gross_loss NUMERIC(15, 2),
    net_profit NUMERIC(15, 2),
    profit_factor NUMERIC(8, 4),
    
    -- Risk-adjusted returns
    sharpe_ratio NUMERIC(6, 4),
    sortino_ratio NUMERIC(6, 4),
    calmar_ratio NUMERIC(6, 4),
    
    -- Drawdown metrics
    max_drawdown NUMERIC(15, 2),
    max_drawdown_percent NUMERIC(6, 4),
    avg_drawdown NUMERIC(15, 2),
    recovery_factor NUMERIC(6, 4),
    
    -- Trade metrics
    avg_win NUMERIC(12, 2),
    avg_loss NUMERIC(12, 2),
    largest_win NUMERIC(12, 2),
    largest_loss NUMERIC(12, 2),
    avg_trade_duration_hours NUMERIC(8, 2),
    
    -- Risk metrics
    expectancy NUMERIC(12, 2),  -- (win_rate * avg_win) - (loss_rate * avg_loss)
    kelly_criterion NUMERIC(6, 4),
    
    -- Consistency metrics
    profit_per_day NUMERIC(12, 2),
    consecutive_wins_max INTEGER,
    consecutive_losses_max INTEGER,
    
    -- Execution quality
    avg_slippage_pips NUMERIC(10, 5),
    fill_rate NUMERIC(6, 4),
    
    -- Calculation period
    period_start DATE,
    period_end DATE,
    
    created_at TIMESTAMP DEFAULT NOW(),
    
    UNIQUE(date, strategy, pair)
) PARTITION BY RANGE (date);

-- Indexes
CREATE INDEX idx_perf_date ON performance_metrics (date DESC);
CREATE INDEX idx_perf_strategy ON performance_metrics (strategy, date DESC);
CREATE INDEX idx_perf_pair ON performance_metrics (pair, date DESC);
CREATE INDEX idx_perf_sharpe ON performance_metrics (sharpe_ratio DESC);
CREATE INDEX idx_perf_profit_factor ON performance_metrics (profit_factor DESC);

-- Partitions (by quarter for performance data)
CREATE TABLE performance_metrics_2024_q4 PARTITION OF performance_metrics
    FOR VALUES FROM ('2024-10-01') TO ('2025-01-01');
```

### 4.6 Orders Table (Broker Execution History)

```sql
CREATE TABLE orders (
    order_id BIGSERIAL PRIMARY KEY,
    trade_id BIGINT REFERENCES trades(trade_id),
    
    -- Broker details
    broker VARCHAR(20) NOT NULL,  -- "OANDA", "IBKR", "FXCM"
    broker_order_id VARCHAR(100) UNIQUE,
    broker_account_id VARCHAR(50),
    
    -- Order details
    pair VARCHAR(10) NOT NULL,
    order_type VARCHAR(20) NOT NULL,  -- "market", "limit", "stop", "stop_limit"
    side VARCHAR(10) NOT NULL CHECK (side IN ('buy', 'sell')),
    
    -- Quantity
    requested_size NUMERIC(15, 8) NOT NULL,
    filled_size NUMERIC(15, 8),
    remaining_size NUMERIC(15, 8),
    
    -- Prices
    requested_price NUMERIC(12, 5),
    filled_price NUMERIC(12, 5),
    average_fill_price NUMERIC(12, 5),
    
    -- Execution quality
    slippage_pips NUMERIC(10, 5),
    spread_at_execution NUMERIC(10, 5),
    
    -- Timestamps
    placed_at TIMESTAMP NOT NULL,
    filled_at TIMESTAMP,
    cancelled_at TIMESTAMP,
    
    -- Status
    status VARCHAR(20) NOT NULL,  -- "pending", "partial", "filled", "cancelled", "rejected"
    reject_reason TEXT,
    
    -- Related orders (for bracket orders)
    parent_order_id BIGINT REFERENCES orders(order_id),
    stop_loss_order_id BIGINT REFERENCES orders(order_id),
    take_profit_order_id BIGINT REFERENCES orders(order_id),
    
    -- Metadata
    metadata JSONB,
    
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
) PARTITION BY RANGE (placed_at);

-- Indexes
CREATE INDEX idx_orders_broker_id ON orders (broker_order_id);
CREATE INDEX idx_orders_trade_id ON orders (trade_id);
CREATE INDEX idx_orders_status ON orders (status, placed_at DESC);
CREATE INDEX idx_orders_pair_time ON orders (pair, placed_at DESC);
CREATE INDEX idx_orders_broker ON orders (broker, placed_at DESC);

-- Partitions
CREATE TABLE orders_2024_10 PARTITION OF orders
    FOR VALUES FROM ('2024-10-01') TO ('2024-11-01');
```

### 4.7 System Logs Table

```sql
CREATE TABLE system_logs (
    log_id BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMP NOT NULL DEFAULT NOW(),
    
    -- Log metadata
    level VARCHAR(10) NOT NULL CHECK (level IN ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')),
    component VARCHAR(50) NOT NULL,  -- "backtester", "executor", "risk_manager", "telegram_bot"
    
    -- Message
    message TEXT NOT NULL,
    
    -- Context
    context JSONB,  -- {trade_id: 123, pair: "EURUSD", error_code: "E001"}
    
    -- Tracing
    trace_id VARCHAR(36),  -- UUID for request tracing
    correlation_id VARCHAR(36),
    
    -- User/session
    user_id VARCHAR(50),
    session_id VARCHAR(50),
    
    -- Error details (if applicable)
    error_type VARCHAR(100),
    stack_trace TEXT,
    
    created_at TIMESTAMP DEFAULT NOW()
) PARTITION BY RANGE (timestamp);

-- Indexes
CREATE INDEX idx_logs_timestamp ON system_logs (timestamp DESC);
CREATE INDEX idx_logs_level ON system_logs (level, timestamp DESC) WHERE level IN ('ERROR', 'CRITICAL');
CREATE INDEX idx_logs_component ON system_logs (component, timestamp DESC);
CREATE INDEX idx_logs_trace ON system_logs (trace_id);
CREATE INDEX idx_logs_context ON system_logs USING GIN (context);

-- Partitions (by week for log data)
CREATE TABLE system_logs_2024_w43 PARTITION OF system_logs
    FOR VALUES FROM ('2024-10-21') TO ('2024-10-28');
```

---

## 5. InfluxDB Schema Design

### 5.1 Bucket Structure

```
axiomfx_metrics (30d retention)
  ├── trading_metrics
  ├── execution_metrics
  ├── risk_metrics
  ├── system_metrics
  └── market_metrics

axiomfx_metrics_long (2y retention)
  └── downsampled_metrics (1h aggregates)
```

### 5.2 Measurement Schemas

#### Trading Metrics
```
measurement: trading_metrics
tags:
  - strategy (confluence_flow, mean_reversion)
  - pair (EURUSD, USDJPY, etc.)
  - timeframe (1h, 4h, 1d)
  - environment (paper, live)

fields:
  - pnl_usd (float)
  - pnl_pips (float)
  - win_rate (float)
  - profit_factor (float)
  - sharpe_ratio (float)
  - drawdown_percent (float)
  - trade_count (integer)
  - open_positions (integer)
  - total_exposure_usd (float)

timestamp: nanosecond precision
```

#### Execution Metrics
```
measurement: execution_metrics
tags:
  - broker (OANDA, IBKR)
  - pair
  - order_type (market, limit)
  - side (buy, sell)

fields:
  - fill_time_ms (float)
  - slippage_pips (float)
  - spread_pips (float)
  - rejected_orders (integer)
  - fill_rate (float)
  - latency_ms (float)
```

#### Risk Metrics
```
measurement: risk_metrics
tags:
  - strategy
  - pair
  - risk_type (position, portfolio, market)

fields:
  - var_95 (float)
  - cvar_95 (float)
  - max_position_size (float)
  - total_risk_exposure (float)
  - leverage (float)
  - correlation_risk (float)
```

#### System Metrics
```
measurement: system_metrics
tags:
  - component (backtester, executor, telegram_bot)
  - host

fields:
  - cpu_percent (float)
  - memory_mb (float)
  - disk_io_mb (float)
  - network_io_mb (float)
  - error_count (integer)
  - uptime_seconds (integer)
```

---

## 6. Redis Schema Design

### 6.1 Key Patterns

```
# Live positions
position:{pair}:{position_id} → Hash
  - entry_price
  - current_price
  - size
  - unrealized_pnl
  - stop_loss
  - trailing_stop
  - last_update (timestamp)
  TTL: until position closed

# Market state
market:{pair}:price → String (current price)
market:{pair}:spread → String (current spread)
market:{pair}:last_tick → String (timestamp)
  TTL: 60 seconds

# Strategy state
strategy:{strategy_name}:state → Hash
  - is_active (bool)
  - open_positions_count
  - daily_pnl
  - max_positions (config)
  
# Risk limits
risk:daily_loss_limit → String (USD amount)
risk:max_drawdown_percent → String
risk:positions_count → String
risk:total_exposure → String
  TTL: end of day

# Pub/Sub channels
channel:trades → {trade_id, event_type, pair, pnl}
channel:alerts → {level, message, timestamp}
channel:prices:{pair} → {price, timestamp}
```

### 6.2 Data Structures

```python
# Position Hash Example
HSET position:EURUSD:12345
  "entry_price" "1.08500"
  "current_price" "1.08750"
  "size" "100000"
  "unrealized_pnl" "250.00"
  "stop_loss" "1.08200"
  "side" "long"
  "opened_at" "2024-10-26T10:30:00Z"

# Strategy State Example
HSET strategy:confluence_flow:state
  "is_active" "true"
  "open_positions" "3"
  "daily_pnl" "450.25"
  "max_positions" "5"
```

---

## 7. Data Partitioning Strategy

### 7.1 Parquet Partitioning

**Partitioning scheme:**
```
data/processed/{pair}/{year}/{year}-{month}.parquet
```

**Benefits:**
- Partition pruning: Load only required months
- Parallel processing: Load multiple pairs/months simultaneously
- Storage efficiency: Old data can be moved to cold storage
- Backup simplicity: Monthly granularity

**Partition size targets:**
- Target file size: 10-50 MB compressed
- ~500K-2M candles per file (1m timeframe)
- Load time: <1 second per file

### 7.2 PostgreSQL Partitioning

#### Trades Table Partitioning
- **Strategy**: Range partitioning by `entry_time`
- **Interval**: Monthly partitions
- **Retention**: Keep 2 years online, archive older
- **Partition management**: Automated via cron (create future partitions, drop old)

```sql
-- Automated partition creation function
CREATE OR REPLACE FUNCTION create_monthly_partition(
    table_name TEXT,
    partition_date DATE
) RETURNS VOID AS $$
DECLARE
    partition_name TEXT;
    start_date DATE;
    end_date DATE;
BEGIN
    partition_name := table_name || '_' || TO_CHAR(partition_date, 'YYYY_MM');
    start_date := DATE_TRUNC('month', partition_date);
    end_date := start_date + INTERVAL '1 month';
    
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS %I PARTITION OF %I 
         FOR VALUES FROM (%L) TO (%L)',
        partition_name, table_name, start_date, end_date
    );
END;
$$ LANGUAGE plpgsql;

-- Schedule creation of partitions 3 months in advance
```

#### Signals Table Partitioning
- Same strategy as trades table
- Higher volume: 10-100x more signals than trades
- Cleanup strategy: Delete signals older than 6 months (optional)

#### Performance Metrics Partitioning
- **Strategy**: Range partitioning by `date`
- **Interval**: Quarterly partitions (lower volume)
- **Retention**: Keep all historical data

### 7.3 InfluxDB Retention Policies

```flux
// Create buckets with retention
CREATE BUCKET axiomfx_metrics WITH RETENTION 30d
CREATE BUCKET axiomfx_metrics_long WITH RETENTION 730d

// Downsampling task (aggregates 1m → 1h)
option task = {
  name: "downsample_metrics",
  every: 1h
}

from(bucket: "axiomfx_metrics")
  |> range(start: -1h)
  |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
  |> aggregateWindow(every: 1h, fn: mean)
  |> to(bucket: "axiomfx_metrics_long")
```

---

## 8. Data Access Patterns & Optimization

### 8.1 Query Patterns

#### Pattern 1: Backtesting (Bulk Historical Read)
```python
# Load 5 years of EURUSD 1H data
# Target: <5 seconds
query = """
SELECT * FROM parquet_scan('data/processed/EURUSD/*/2019-*.parquet')
UNION ALL
SELECT * FROM parquet_scan('data/processed/EURUSD/*/2020-*.parquet')
...
"""
# Use DuckDB for fast Parquet queries
```

**Optimization:**
- Partition pruning by year/month
- Column pruning (select only needed columns)
- Parallel file loading
- Pre-cached aggregations (daily OHLC from 1H data)

#### Pattern 2: Live Trade Insertion
```python
# Insert new trade + signal + position
# Target: <10ms
# Use transaction to ensure consistency
with conn.begin():
    trade_id = conn.execute("INSERT INTO trades ...")
    conn.execute("INSERT INTO signals ... WHERE trade_id = %s", trade_id)
    conn.execute("INSERT INTO positions ... WHERE trade_id = %s", trade_id)
    redis.hset(f"position:{pair}:{position_id}", ...)
```

**Optimization:**
- Prepared statements
- Batch inserts where possible
- Asynchronous writes to InfluxDB
- Redis for immediate state

#### Pattern 3: Performance Dashboard Query
```python
# Aggregate metrics for last 30 days
# Target: <500ms
query = """
SELECT 
    strategy,
    pair,
    COUNT(*) as trade_count,
    SUM(pnl_usd) as total_pnl,
    AVG(pnl_percent) as avg_return,
    STDDEV(pnl_percent) as volatility,
    SUM(pnl_usd) / NULLIF(STDDEV(pnl_percent), 0) as sharpe
FROM trades
WHERE entry_time >= NOW() - INTERVAL '30 days'
  AND status = 'closed'
GROUP BY strategy, pair
ORDER BY total_pnl DESC
"""
```

**Optimization:**
- Materialized view for common aggregations
- Partial index on status='closed'
- Partition pruning (only scan last month's partition)
- Consider pre-computed metrics in `performance_metrics` table

#### Pattern 4: Time-Series Metrics Query (Grafana)
```flux
// Get hourly drawdown for last 24h
from(bucket: "axiomfx_metrics")
  |> range(start: -24h)
  |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
  |> filter(fn: (r) => r["_field"] == "drawdown_percent")
  |> aggregateWindow(every: 1h, fn: max)
```

**Optimization:**
- InfluxDB's native time-series indexing
- Tag-based filtering (strategy, pair)
- Downsampled data for longer time ranges

### 8.2 Index Strategy

#### Critical Indexes (Must Have)
```sql
-- Trades: Fast filtering by time + pair/strategy
CREATE INDEX idx_trades_pair_time ON trades (pair, entry_time DESC);
CREATE INDEX idx_trades_strategy_time ON trades (strategy, entry_time DESC);

-- Signals: Fast lookup for recent untraded signals
CREATE INDEX idx_signals_untraded ON signals (was_traded, confidence) 
WHERE was_traded = FALSE;

-- Positions: Fast lookup for open positions
CREATE INDEX idx_positions_status ON positions (status) WHERE status = 'open';

-- Orders: Fast broker reconciliation
CREATE INDEX idx_orders_broker_id ON orders (broker_order_id);
```

#### JSONB Indexes (For Flexible Queries)
```sql
-- Query indicators by specific values
CREATE INDEX idx_trades_indicators ON trades USING GIN (indicators);

-- Example query:
-- SELECT * FROM trades WHERE indicators @> '{"rsi_14": 35}';
```

#### Partial Indexes (For Space Efficiency)
```sql
-- Index only open positions (small subset)
CREATE INDEX idx_positions_open ON positions (pair, status) 
WHERE status = 'open';

-- Index only high-confidence signals
CREATE INDEX idx_signals_high_conf ON signals (timestamp DESC) 
WHERE confidence > 0.8;
```

### 8.3 Caching Strategy

#### L1 Cache: Redis (Hot Data)
- **TTL**: 60 seconds to 1 hour
- **Data**: Live positions, current prices, system state
- **Invalidation**: Event-driven (on trade close, price update)

#### L2 Cache: Application-Level (Warm Data)
- **TTL**: 5-15 minutes
- **Data**: Aggregated metrics, performance summaries
- **Implementation**: Python `functools.lru_cache` or `cachetools`

#### L3 Cache: Materialized Views (Cold Data)
```sql
-- Pre-computed daily performance
CREATE MATERIALIZED VIEW daily_performance AS
SELECT 
    DATE(entry_time) as trade_date,
    strategy,
    pair,
    COUNT(*) as trades,
    SUM(pnl_usd) as pnl,
    AVG(pnl_percent) as avg_return,
    SUM(CASE WHEN pnl_usd > 0 THEN 1 ELSE 0 END)::FLOAT / COUNT(*) as win_rate
FROM trades
WHERE status = 'closed'
GROUP BY DATE(entry_time), strategy, pair;

-- Refresh nightly
REFRESH MATERIALIZED VIEW CONCURRENTLY daily_performance;
```

---

## 9. Data Consistency & Integrity

### 9.1 ACID Guarantees

**PostgreSQL Transactions:**
```python
# Ensure trade + signal + position are inserted atomically
async def create_trade_with_signal(trade_data, signal_data):
    async with db_pool.acquire() as conn:
        async with conn.transaction():
            trade_id = await conn.fetchval(
                "INSERT INTO trades (...) VALUES (...) RETURNING trade_id",
                *trade_data
            )
            await conn.execute(
                "INSERT INTO signals (...) VALUES (...)",
                *signal_data, trade_id
            )
            await conn.execute(
                "INSERT INTO positions (...) VALUES (...)",
                *position_data, trade_id
            )
    return trade_id
```

### 9.2 Data Validation

**Database Constraints:**
```sql
-- Prevent negative P&L without exit time
ALTER TABLE trades ADD CONSTRAINT check_exit_consistency 
CHECK (
    (exit_time IS NULL AND pnl_usd IS NULL) OR
    (exit_time IS NOT NULL AND pnl_usd IS NOT NULL)
);

-- Ensure stop loss is below entry for longs
ALTER TABLE trades ADD CONSTRAINT check_stop_loss_logic
CHECK (
    (side = 'long' AND stop_loss < entry_price) OR
    (side = 'short' AND stop_loss > entry_price) OR
    stop_loss IS NULL
);

-- Risk-reward must be positive
ALTER TABLE trades ADD CONSTRAINT check_risk_reward
CHECK (
    (take_profit IS NULL) OR
    (side = 'long' AND take_profit > entry_price) OR
    (side = 'short' AND take_profit < entry_price)
);
```

**Application-Level Validation:**
```python
from pydantic import BaseModel, validator

class TradeRecord(BaseModel):
    pair: str
    side: str
    entry_price: float
    stop_loss: float
    take_profit: Optional[float]
    
    @validator('stop_loss')
    def validate_stop_loss(cls, v, values):
        if values['side'] == 'long' and v >= values['entry_price']:
            raise ValueError("Stop loss must be below entry for long positions")
        return v
```

### 9.3 Audit Trail

```sql
-- Track all modifications to trades table
CREATE TABLE trades_audit (
    audit_id BIGSERIAL PRIMARY KEY,
    trade_id BIGINT,
    operation VARCHAR(10),  -- INSERT, UPDATE, DELETE
    old_values JSONB,
    new_values JSONB,
    changed_by VARCHAR(50),
    changed_at TIMESTAMP DEFAULT NOW()
);

-- Trigger to log changes
CREATE OR REPLACE FUNCTION audit_trades_changes()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        INSERT INTO trades_audit (trade_id, operation, old_values, new_values)
        VALUES (NEW.trade_id, 'UPDATE', row_to_json(OLD), row_to_json(NEW));
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trades_audit_trigger
AFTER UPDATE ON trades
FOR EACH ROW EXECUTE FUNCTION audit_trades_changes();
```

---

## 10. Backup & Disaster Recovery

### 10.1 Backup Strategy

| Data Type | Frequency | Retention | Method |
|-----------|-----------|-----------|--------|
| PostgreSQL (trades, signals) | Daily full, 15-min WAL | 30 days | pg_dump + WAL archiving |
| Parquet files (historical) | Weekly | Indefinite | Rsync to backup SSD |
| InfluxDB | Daily | 90 days | InfluxDB backup utility |
| Redis (optional) | 6-hour RDB snapshots | 7 days | RDB persistence |

### 10.2 PostgreSQL Backup Configuration

```bash
# postgresql.conf
wal_level = replica
archive_mode = on
archive_command = 'rsync -a %p /backup/postgres/wal/%f'
archive_timeout = 900  # 15 minutes

# Automated backup script
#!/bin/bash
pg_dump -Fc -d axiomfx_prod > /backup/postgres/axiomfx_$(date +%Y%m%d).dump
# Retain last 30 days
find /backup/postgres -name "axiomfx_*.dump" -mtime +30 -delete
```

### 10.3 Recovery Procedures

**Point-in-Time Recovery (PITR):**
```bash
# Restore to specific timestamp
pg_restore -d axiomfx_prod /backup/postgres/axiomfx_20241020.dump
# Apply WAL logs up to specific time
recovery_target_time = '2024-10-26 14:30:00'
```

**Disaster Recovery Runbook:**
1. **Parquet files**: Restore from backup SSD (~10 min)
2. **PostgreSQL**: Restore last dump + replay WAL (~30 min)
3. **InfluxDB**: Restore from backup (~5 min)
4. **Redis**: Rebuild from PostgreSQL (positions table) (~2 min)
5. **Verification**: Run integrity checks, compare trade counts

**RPO (Recovery Point Objective):** 15 minutes (WAL archive interval)
**RTO (Recovery Time Objective):** 1 hour (full system restore)

---

## 11. Monitoring & Observability

### 11.1 Database Health Metrics

**PostgreSQL:**
```sql
-- Monitor partition sizes
SELECT 
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE tablename LIKE 'trades_%'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

-- Monitor slow queries
SELECT 
    mean_exec_time,
    calls,
    query
FROM pg_stat_statements
ORDER BY mean_exec_time DESC
LIMIT 10;

-- Monitor connection pool
SELECT count(*) as connections, state
FROM pg_stat_activity
GROUP BY state;
```

**InfluxDB:**
```flux
// Monitor write throughput
from(bucket: "_monitoring")
  |> range(start: -1h)
  |> filter(fn: (r) => r["_measurement"] == "writes")
  |> aggregateWindow(every: 5m, fn: sum)
```

**Redis:**
```bash
# Monitor memory usage
redis-cli INFO memory | grep used_memory_human

# Monitor key expiration
redis-cli INFO keyspace
```

### 11.2 Alert Thresholds

```yaml
# Grafana alerts
alerts:
  - name: Database Disk Usage
    condition: disk_usage > 80%
    severity: warning
    
  - name: Slow Query Detected
    condition: query_time > 5s
    severity: warning
    
  - name: Connection Pool Exhausted
    condition: idle_connections < 5
    severity: critical
    
  - name: Partition Full
    condition: partition_row_count > 10M
    severity: warning
    action: Create new partition
    
  - name: InfluxDB Write Lag
    condition: write_lag > 60s
    severity: warning
```

---

## 12. Security & Access Control

### 12.1 PostgreSQL Security

```sql
-- Create read-only user for analytics
CREATE ROLE axiomfx_readonly;
GRANT CONNECT ON DATABASE axiomfx_prod TO axiomfx_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO axiomfx_readonly;

-- Create application user with limited privileges
CREATE ROLE axiomfx_app WITH LOGIN PASSWORD 'secure_password';
GRANT SELECT, INSERT, UPDATE ON trades, signals, positions TO axiomfx_app;
REVOKE DELETE ON ALL TABLES FROM axiomfx_app;  -- Prevent accidental data loss

-- Enable row-level security (future: multi-tenant)
ALTER TABLE trades ENABLE ROW LEVEL SECURITY;
```

### 12.2 Connection Security

```python
# Use SSL for PostgreSQL connections
DATABASE_URL = "postgresql://user:pass@localhost:5432/axiomfx_prod?sslmode=require"

# Environment-based credentials (never hardcode)
import os
DB_PASSWORD = os.getenv("AXIOMFX_DB_PASSWORD")
INFLUX_TOKEN = os.getenv("AXIOMFX_INFLUX_TOKEN")

# Connection pooling with limits
asyncpg.create_pool(
    DATABASE_URL,
    min_size=5,
    max_size=20,
    command_timeout=60,
    ssl='require'
)
```

### 12.3 Data Encryption

```sql
-- Encrypt sensitive fields (broker API keys)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Store encrypted broker credentials
INSERT INTO broker_credentials (broker, api_key_encrypted)
VALUES ('OANDA', pgp_sym_encrypt('secret_key', 'encryption_passphrase'));

-- Decrypt when needed
SELECT pgp_sym_decrypt(api_key_encrypted, 'encryption_passphrase')
FROM broker_credentials WHERE broker = 'OANDA';
```

---

## 13. Scalability Projections

### 13.1 Storage Growth Estimates

**Assumptions:**
- 10 currency pairs
- ~500 signals/day (across all pairs)
- ~50 trades/month (10% of signals traded)
- 5-year projection

| Data Type | Row Size | Daily Volume | Monthly Growth | 5-Year Total |
|-----------|----------|--------------|----------------|--------------|
| Trades | 1 KB | 50 | 50 KB | 3 MB |
| Signals | 0.5 KB | 500 | 250 KB | 15 MB |
| Orders | 0.8 KB | 150 | 120 KB | 7.2 MB |
| Equity Curve | 0.3 KB | 288 (5-min) | 86 KB | 5.2 MB |
| Performance Metrics | 0.5 KB | 10 | 5 KB | 300 KB |
| System Logs | 0.2 KB | 10,000 | 2 MB | 120 MB |
| **PostgreSQL Total** | | | **2.5 MB/month** | **150 MB** |
| Parquet (1H OHLC) | 32 bytes | 240/pair | 72 KB/pair | 4.3 MB/pair |
| **Parquet Total (10 pairs)** | | | **720 KB/month** | **43 MB** |
| InfluxDB (1m metrics) | 100 bytes | 1,440/metric | 144 KB/metric | 8.6 MB/metric |

**Total 5-Year Storage:** ~500 MB (PostgreSQL + Parquet + InfluxDB)

**Storage Buffer:** Recommend 100 GB SSD allocation (200x headroom)

### 13.2 Performance Scaling

**Current Design Limits:**
- **Trades table**: Handles 1M trades before performance degrades (with partitioning)
- **Signals table**: Handles 10M signals before cleanup needed
- **Parquet reads**: Can load 10 years of data in <30 seconds (parallel)
- **PostgreSQL writes**: 1,000 TPS (more than sufficient for live trading)

**Scaling Triggers & Solutions:**

| Metric | Trigger | Solution |
|--------|---------|----------|
| PostgreSQL partition > 10M rows | Monthly | Switch to weekly partitions |
| Query latency > 1s | 50% of queries | Add indexes, materialized views |
| Parquet files > 100 MB | Per file | Increase partition granularity (weekly) |
| Redis memory > 1 GB | N/A | Increase retention, add eviction policy |
| InfluxDB write lag > 60s | Sustained | Increase write buffer, downsample |

### 13.3 Horizontal Scaling (Future)

**PostgreSQL:**
- **Read replicas**: Add read-only replicas for analytics queries
- **Sharding**: Shard by pair (if trading 100+ pairs)

**InfluxDB:**
- **Clustering**: InfluxDB Enterprise for multi-node setup (paid)

**Redis:**
- **Redis Cluster**: Shard by key prefix (e.g., position:EURUSD:* on node 1)

---

## 14. Migration & Version Control

### 14.1 Schema Migration Tools

**Selected Tool:** Alembic (Python-native, pairs well with SQLAlchemy)

```bash
# Initialize migrations
alembic init migrations

# Create migration
alembic revision --autogenerate -m "Initial schema: trades, signals, positions"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

### 14.2 Migration Best Practices

```python
# migrations/versions/001_initial_schema.py
def upgrade():
    # Create tables in dependency order
    op.create_table('trades', ...)
    op.create_table('signals', ...)
    
    # Create indexes after table creation (faster)
    op.create_index('idx_trades_pair_time', 'trades', ['pair', 'entry_time'])
    
    # Create partitions via raw SQL
    op.execute("CREATE TABLE trades_2024_10 PARTITION OF trades ...")

def downgrade():
    # Drop in reverse order
    op.drop_index('idx_trades_pair_time')
    op.drop_table('signals')
    op.drop_table('trades')
```

### 14.3 Zero-Downtime Migrations

**Strategy for adding columns:**
```sql
-- Step 1: Add nullable column (instant)
ALTER TABLE trades ADD COLUMN risk_score NUMERIC(6, 4);

-- Step 2: Backfill data (in batches)
UPDATE trades SET risk_score = 0.5 WHERE risk_score IS NULL LIMIT 10000;

-- Step 3: Add NOT NULL constraint (after backfill complete)
ALTER TABLE trades ALTER COLUMN risk_score SET NOT NULL;
```

**Strategy for renaming columns:**
```sql
-- Step 1: Add new column
ALTER TABLE trades ADD COLUMN entry_timestamp TIMESTAMP;

-- Step 2: Copy data
UPDATE trades SET entry_timestamp = entry_time;

-- Step 3: Update application to write to both columns (deploy)

-- Step 4: Drop old column (after confirming new column works)
ALTER TABLE trades DROP COLUMN entry_time;
```

---

## 15. Summary & Recommendations

### 15.1 Architecture Highlights

✅ **Polyglot persistence** optimizes for each workload:
- Parquet for historical bulk reads
- PostgreSQL for transactional integrity
- InfluxDB for time-series metrics
- Redis for real-time state

✅ **Scalability by design:**
- Partitioned tables for predictable performance
- Columnar storage for analytics efficiency
- Indexes optimized for access patterns

✅ **Operational excellence:**
- Automated backups with 15-minute RPO
- Monitoring and alerting built-in
- Zero-downtime migration strategy

### 15.2 Implementation Priorities

**Phase 1: MVP (Week 1-2)**
1. PostgreSQL schemas (trades, signals, positions, orders)
2. Parquet structure for historical data
3. Basic InfluxDB metrics
4. Initial partitions + indexes

**Phase 2: Production Hardening (Week 3-4)**
1. Redis integration for live positions
2. Materialized views for dashboards
3. Backup automation
4. Monitoring dashboards (Grafana)

**Phase 3: Optimization (Month 2)**
1. Query performance tuning
2. Advanced indexing (JSONB, partial)
3. Connection pooling optimization
4. Caching layer refinement

### 15.3 Ongoing Maintenance

**Monthly:**
- Create new partitions (3 months ahead)
- Review slow query log
- Monitor storage growth

**Quarterly:**
- Archive old partitions
- Review and optimize indexes
- Capacity planning review

**Annually:**
- Schema evolution review
- Backup restore test (disaster recovery drill)
- Technology refresh evaluation

---

## 16. Next Steps

1. ✅ Review and approve architecture
2. ⏭️ Generate SQL schema files (see `schemas/` directory)
3. ⏭️ Create InfluxDB configuration (see `configs/` directory)
4. ⏭️ Implement data access layer (see `data_access_design.md`)
5. ⏭️ Create initialization scripts (see `scripts/` directory)
6. ⏭️ Set up monitoring dashboards (Grafana templates)

---

**Document Version:** 1.0  
**Last Updated:** 2024-10-26  
**Author:** database-architect droid  
**Review Status:** ✅ Ready for implementation
