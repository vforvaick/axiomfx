// ============================================================================
// AxiomFX InfluxDB Configuration
// InfluxDB 2.x Setup Script
// ============================================================================
// This script sets up buckets, retention policies, and downsampling tasks
// for the AxiomFX trading system's time-series metrics
//
// Prerequisites:
//   - InfluxDB 2.x installed and running
//   - Initial organization and user created
//   - Admin token available
//
// Execution:
//   influx setup --org axiomfx --bucket default --retention 7d
//   influx apply -f influxdb_setup.flux --org axiomfx --token <admin-token>
// ============================================================================

// ============================================================================
// BUCKET DEFINITIONS
// ============================================================================

// Main metrics bucket (30-day retention)
// Stores high-resolution metrics (1-second to 1-minute granularity)
apiVersion: influxdata.com/v2alpha1
kind: Bucket
metadata:
  name: axiomfx_metrics
spec:
  name: axiomfx_metrics
  description: "Short-term high-resolution trading metrics (30-day retention)"
  retentionPeriod: 720h  # 30 days
  schemaType: implicit

---

// Long-term metrics bucket (2-year retention)
// Stores downsampled aggregates (1-hour to 1-day granularity)
apiVersion: influxdata.com/v2alpha1
kind: Bucket
metadata:
  name: axiomfx_metrics_long
spec:
  name: axiomfx_metrics_long
  description: "Long-term downsampled trading metrics (2-year retention)"
  retentionPeriod: 17520h  # 730 days (2 years)
  schemaType: implicit

---

// System monitoring bucket (7-day retention)
// Stores infrastructure and application health metrics
apiVersion: influxdata.com/v2alpha1
kind: Bucket
metadata:
  name: axiomfx_system
spec:
  name: axiomfx_system
  description: "System health and infrastructure metrics (7-day retention)"
  retentionPeriod: 168h  # 7 days
  schemaType: implicit

---

// ============================================================================
// DOWNSAMPLING TASKS
// ============================================================================

// Task 1: Downsample trading metrics to 1-hour aggregates
// Runs every hour, aggregates last hour's 1-minute data into 1-hour summaries
apiVersion: influxdata.com/v2alpha1
kind: Task
metadata:
  name: downsample_trading_metrics_1h
spec:
  name: downsample_trading_metrics_1h
  description: "Downsample 1-minute trading metrics to 1-hour aggregates"
  every: 1h
  offset: 5m  # Run 5 minutes past the hour to ensure data is available
  query: |
    import "experimental/aggregate"
    
    // Trading metrics aggregation
    from(bucket: "axiomfx_metrics")
      |> range(start: -1h)
      |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
      |> aggregateWindow(
          every: 1h,
          fn: (tables=<-, column) => tables
            |> quantile(q: 0.5, column: column, method: "estimate_tdigest")
            |> rename(columns: {_value: "median"})
            |> set(key: "_field", value: column + "_median")
            |> union(tables: tables
              |> mean()
              |> set(key: "_field", value: column + "_mean")
            )
            |> union(tables: tables
              |> max()
              |> set(key: "_field", value: column + "_max")
            )
            |> union(tables: tables
              |> min()
              |> set(key: "_field", value: column + "_min")
            )
        )
      |> to(bucket: "axiomfx_metrics_long", org: "axiomfx")

---

// Task 2: Downsample execution metrics to 1-hour aggregates
apiVersion: influxdata.com/v2alpha1
kind: Task
metadata:
  name: downsample_execution_metrics_1h
spec:
  name: downsample_execution_metrics_1h
  description: "Downsample execution quality metrics to 1-hour aggregates"
  every: 1h
  offset: 5m
  query: |
    from(bucket: "axiomfx_metrics")
      |> range(start: -1h)
      |> filter(fn: (r) => r["_measurement"] == "execution_metrics")
      |> aggregateWindow(every: 1h, fn: mean)
      |> set(key: "aggregation", value: "1h")
      |> to(bucket: "axiomfx_metrics_long", org: "axiomfx")

---

// Task 3: Downsample risk metrics to 1-hour aggregates
apiVersion: influxdata.com/v2alpha1
kind: Task
metadata:
  name: downsample_risk_metrics_1h
spec:
  name: downsample_risk_metrics_1h
  description: "Downsample risk metrics to 1-hour snapshots"
  every: 1h
  offset: 5m
  query: |
    from(bucket: "axiomfx_metrics")
      |> range(start: -1h)
      |> filter(fn: (r) => r["_measurement"] == "risk_metrics")
      |> aggregateWindow(every: 1h, fn: last)  # Use last value for snapshots
      |> set(key: "aggregation", value: "1h")
      |> to(bucket: "axiomfx_metrics_long", org: "axiomfx")

---

// Task 4: Aggregate daily performance summary
apiVersion: influxdata.com/v2alpha1
kind: Task
metadata:
  name: aggregate_daily_performance
spec:
  name: aggregate_daily_performance
  description: "Create daily performance summary with key metrics"
  every: 1d
  offset: 5m  # Run 5 minutes after midnight
  query: |
    import "date"
    
    // Calculate daily P&L, trades, win rate
    from(bucket: "axiomfx_metrics")
      |> range(start: -1d)
      |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
      |> filter(fn: (r) => r["_field"] =~ /pnl_usd|trade_count|win_rate/)
      |> aggregateWindow(every: 1d, fn: sum)
      |> set(key: "aggregation", value: "1d")
      |> set(key: "date", value: string(v: date.truncate(t: now(), unit: 1d)))
      |> to(bucket: "axiomfx_metrics_long", org: "axiomfx")

---

// ============================================================================
// CONTINUOUS QUERIES (Alternative to Tasks)
// ============================================================================
// Note: InfluxDB 2.x uses Tasks instead of Continuous Queries
// Below are example queries that can be adapted to tasks if needed

// Example: Calculate rolling Sharpe ratio (30-day window)
// Run as a scheduled task every 6 hours
apiVersion: influxdata.com/v2alpha1
kind: Task
metadata:
  name: calculate_rolling_sharpe
spec:
  name: calculate_rolling_sharpe
  description: "Calculate 30-day rolling Sharpe ratio"
  every: 6h
  query: |
    import "experimental/array"
    import "math"
    
    // Get daily returns for last 30 days
    daily_returns = from(bucket: "axiomfx_metrics")
      |> range(start: -30d)
      |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
      |> filter(fn: (r) => r["_field"] == "daily_return_percent")
      |> aggregateWindow(every: 1d, fn: last)
    
    // Calculate mean and stddev
    mean_return = daily_returns
      |> mean()
      |> findRecord(fn: (key) => true, idx: 0)
    
    stddev_return = daily_returns
      |> stddev()
      |> findRecord(fn: (key) => true, idx: 0)
    
    // Sharpe = (mean * sqrt(252)) / stddev (annualized)
    sharpe = (mean_return._value * math.sqrt(x: 252.0)) / stddev_return._value
    
    // Write result back
    array.from(rows: [{
      _time: now(),
      _measurement: "performance_indicators",
      _field: "sharpe_ratio_30d",
      _value: sharpe
    }])
    |> to(bucket: "axiomfx_metrics", org: "axiomfx")

---

// ============================================================================
// ALERTS & MONITORING
// ============================================================================

// Alert 1: High drawdown warning
apiVersion: influxdata.com/v2alpha1
kind: NotificationRule
metadata:
  name: high_drawdown_alert
spec:
  name: "High Drawdown Alert"
  description: "Alert when drawdown exceeds 10%"
  every: 5m
  statusRules:
    - currentLevel: CRIT
      previousLevel: OK
  tags:
    - key: severity
      value: high
  query: |
    from(bucket: "axiomfx_metrics")
      |> range(start: -5m)
      |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
      |> filter(fn: (r) => r["_field"] == "drawdown_percent")
      |> aggregateWindow(every: 5m, fn: last)
      |> yield(name: "current_drawdown")
  thresholds:
    - level: CRIT
      value: 10.0
      type: greater
      allValues: false

---

// Alert 2: Daily loss limit exceeded
apiVersion: influxdata.com/v2alpha1
kind: NotificationRule
metadata:
  name: daily_loss_limit_alert
spec:
  name: "Daily Loss Limit Alert"
  description: "Alert when daily loss exceeds $500"
  every: 15m
  statusRules:
    - currentLevel: CRIT
      previousLevel: OK
  tags:
    - key: severity
      value: critical
  query: |
    from(bucket: "axiomfx_metrics")
      |> range(start: -1d)
      |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
      |> filter(fn: (r) => r["_field"] == "pnl_usd")
      |> aggregateWindow(every: 1d, fn: sum)
      |> yield(name: "daily_pnl")
  thresholds:
    - level: CRIT
      value: -500.0
      type: lesser
      allValues: false

---

// Alert 3: High slippage detected
apiVersion: influxdata.com/v2alpha1
kind: NotificationRule
metadata:
  name: high_slippage_alert
spec:
  name: "High Slippage Alert"
  description: "Alert when average slippage exceeds 1 pip"
  every: 15m
  statusRules:
    - currentLevel: WARN
      previousLevel: OK
  tags:
    - key: severity
      value: medium
  query: |
    from(bucket: "axiomfx_metrics")
      |> range(start: -15m)
      |> filter(fn: (r) => r["_measurement"] == "execution_metrics")
      |> filter(fn: (r) => r["_field"] == "slippage_pips")
      |> aggregateWindow(every: 15m, fn: mean)
      |> yield(name: "avg_slippage")
  thresholds:
    - level: WARN
      value: 1.0
      type: greater
      allValues: false

---

// ============================================================================
// LABELS (for organizing data)
// ============================================================================

// Label: Production environment
apiVersion: influxdata.com/v2alpha1
kind: Label
metadata:
  name: production
spec:
  name: production
  color: "#FF0000"
  description: "Production trading environment"

---

// Label: Paper trading environment
apiVersion: influxdata.com/v2alpha1
kind: Label
metadata:
  name: paper
spec:
  name: paper
  color: "#00FF00"
  description: "Paper trading environment"

---

// Label: High priority metrics
apiVersion: influxdata.com/v2alpha1
kind: Label
metadata:
  name: high_priority
spec:
  name: high_priority
  color: "#FFA500"
  description: "High priority monitoring metrics"

---

// ============================================================================
// DASHBOARD VARIABLES (for Grafana/Chronograf)
// ============================================================================

// Variable: Trading pair selector
apiVersion: influxdata.com/v2alpha1
kind: Variable
metadata:
  name: trading_pair
spec:
  name: trading_pair
  description: "Select trading pair"
  type: query
  query: |
    import "influxdata/influxdb/schema"
    
    schema.tagValues(
      bucket: "axiomfx_metrics",
      tag: "pair",
      predicate: (r) => true,
      start: -7d
    )

---

// Variable: Strategy selector
apiVersion: influxdata.com/v2alpha1
kind: Variable
metadata:
  name: strategy
spec:
  name: strategy
  description: "Select trading strategy"
  type: query
  query: |
    import "influxdata/influxdb/schema"
    
    schema.tagValues(
      bucket: "axiomfx_metrics",
      tag: "strategy",
      predicate: (r) => true,
      start: -7d
    )

---

// Variable: Time range selector
apiVersion: influxdata.com/v2alpha1
kind: Variable
metadata:
  name: time_range
spec:
  name: time_range
  description: "Select time range for queries"
  type: constant
  values:
    - "1h"
    - "6h"
    - "24h"
    - "7d"
    - "30d"
  selected:
    - "24h"

---

// ============================================================================
// EXAMPLE QUERIES (for reference)
// ============================================================================

// Query 1: Get latest equity and drawdown
// from(bucket: "axiomfx_metrics")
//   |> range(start: -1h)
//   |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
//   |> filter(fn: (r) => r["_field"] == "equity" or r["_field"] == "drawdown_percent")
//   |> last()

// Query 2: Get hourly P&L by pair
// from(bucket: "axiomfx_metrics")
//   |> range(start: -24h)
//   |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
//   |> filter(fn: (r) => r["_field"] == "pnl_usd")
//   |> aggregateWindow(every: 1h, fn: sum)
//   |> group(columns: ["pair"])

// Query 3: Get win rate over time
// from(bucket: "axiomfx_metrics")
//   |> range(start: -7d)
//   |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
//   |> filter(fn: (r) => r["_field"] == "win_rate")
//   |> aggregateWindow(every: 1d, fn: mean)
//   |> group(columns: ["strategy"])

// Query 4: Get average slippage by broker
// from(bucket: "axiomfx_metrics")
//   |> range(start: -24h)
//   |> filter(fn: (r) => r["_measurement"] == "execution_metrics")
//   |> filter(fn: (r) => r["_field"] == "slippage_pips")
//   |> group(columns: ["broker"])
//   |> mean()

// Query 5: Get current open positions count
// from(bucket: "axiomfx_metrics")
//   |> range(start: -5m)
//   |> filter(fn: (r) => r["_measurement"] == "trading_metrics")
//   |> filter(fn: (r) => r["_field"] == "open_positions")
//   |> last()

// ============================================================================
// RETENTION POLICY SUMMARY
// ============================================================================
// 
// Bucket: axiomfx_metrics (30 days)
//   - Trading metrics (1-minute resolution)
//   - Execution metrics (per-trade)
//   - Risk metrics (5-minute snapshots)
//   - Market metrics (tick data aggregates)
//
// Bucket: axiomfx_metrics_long (2 years)
//   - Trading metrics (1-hour, 1-day aggregates)
//   - Performance indicators (daily)
//   - Historical equity curve (hourly)
//
// Bucket: axiomfx_system (7 days)
//   - CPU, memory, disk I/O
//   - Network latency
//   - Database connection pool stats
//   - Application error rates
//
// ============================================================================

// ============================================================================
// SETUP COMMANDS
// ============================================================================
//
// 1. Install InfluxDB 2.x:
//    wget https://dl.influxdata.com/influxdb/releases/influxdb2-2.7.5-amd64.deb
//    sudo dpkg -i influxdb2-2.7.5-amd64.deb
//    sudo systemctl start influxdb
//
// 2. Initial setup:
//    influx setup \
//      --username admin \
//      --password secure_password_here \
//      --org axiomfx \
//      --bucket default \
//      --retention 7d \
//      --force
//
// 3. Apply this configuration:
//    influx apply -f influxdb_setup.flux \
//      --org axiomfx \
//      --token <admin-token>
//
// 4. Create API token for application:
//    influx auth create \
//      --org axiomfx \
//      --write-bucket axiomfx_metrics \
//      --read-bucket axiomfx_metrics \
//      --read-bucket axiomfx_metrics_long \
//      --description "AxiomFX Application Token"
//
// 5. Verify buckets:
//    influx bucket list --org axiomfx
//
// 6. Verify tasks:
//    influx task list --org axiomfx
//
// ============================================================================
