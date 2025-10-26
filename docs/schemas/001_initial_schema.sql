-- AxiomFX Database Initial Schema
-- PostgreSQL 15+
-- Version: 1.0
-- Description: Core tables for FX trading system

-- ============================================================================
-- 1. TRADES TABLE
-- ============================================================================
-- Stores complete trade lifecycle from entry to exit
-- Partitioned by entry_time (monthly) for optimal query performance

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
    
    -- Metadata (JSONB for flexible storage)
    indicators JSONB,  -- {"atr_14": 0.0045, "rsi_14": 35.2, "macd_signal": "bullish"}
    market_context JSONB,  -- {"vix": 15.2, "dxy": 103.5, "news_events": ["FOMC"]}
    
    -- Audit
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    
    -- Status
    status VARCHAR(20) DEFAULT 'open' CHECK (status IN ('open', 'closed', 'cancelled'))
) PARTITION BY RANGE (entry_time);

-- Constraints
ALTER TABLE trades ADD CONSTRAINT check_exit_consistency 
CHECK (
    (exit_time IS NULL AND pnl_usd IS NULL AND status = 'open') OR
    (exit_time IS NOT NULL AND pnl_usd IS NOT NULL AND status = 'closed')
);

ALTER TABLE trades ADD CONSTRAINT check_stop_loss_logic
CHECK (
    (side = 'long' AND (stop_loss IS NULL OR stop_loss < entry_price)) OR
    (side = 'short' AND (stop_loss IS NULL OR stop_loss > entry_price))
);

ALTER TABLE trades ADD CONSTRAINT check_take_profit_logic
CHECK (
    (side = 'long' AND (take_profit IS NULL OR take_profit > entry_price)) OR
    (side = 'short' AND (take_profit IS NULL OR take_profit < entry_price))
);

-- Indexes
CREATE INDEX idx_trades_pair_time ON trades (pair, entry_time DESC);
CREATE INDEX idx_trades_strategy_time ON trades (strategy, entry_time DESC);
CREATE INDEX idx_trades_status ON trades (status) WHERE status = 'open';
CREATE INDEX idx_trades_indicators ON trades USING GIN (indicators);
CREATE INDEX idx_trades_pnl ON trades (pnl_usd) WHERE status = 'closed';
CREATE INDEX idx_trades_closed_time ON trades (exit_time DESC) WHERE status = 'closed';

COMMENT ON TABLE trades IS 'Complete trade lifecycle records with entry, exit, and performance metrics';
COMMENT ON COLUMN trades.indicators IS 'Technical indicators at trade entry (JSONB format)';
COMMENT ON COLUMN trades.market_context IS 'Market conditions and news events at trade time';

-- ============================================================================
-- 2. SIGNALS TABLE
-- ============================================================================
-- Stores all strategy signals (both traded and not traded)
-- Higher volume than trades (10-100x more signals)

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
    
    -- Technical indicators (JSONB for flexibility)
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
CREATE INDEX idx_signals_entry_conditions ON signals USING GIN (entry_conditions);

COMMENT ON TABLE signals IS 'All strategy signals including both traded and ignored signals';
COMMENT ON COLUMN signals.confidence IS 'Signal confidence level (0.0 to 1.0)';
COMMENT ON COLUMN signals.was_traded IS 'Whether this signal resulted in an actual trade';

-- ============================================================================
-- 3. POSITIONS TABLE
-- ============================================================================
-- Tracks open and recently closed positions
-- Real-time state also mirrored in Redis for sub-millisecond access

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
CREATE INDEX idx_positions_last_updated ON positions (last_updated DESC) WHERE status = 'open';

COMMENT ON TABLE positions IS 'Live position tracking with real-time P&L and trailing stops';
COMMENT ON COLUMN positions.mae IS 'Maximum Adverse Excursion: worst drawdown during position';
COMMENT ON COLUMN positions.mfe IS 'Maximum Favorable Excursion: best gain during position';

-- ============================================================================
-- 4. EQUITY CURVE TABLE
-- ============================================================================
-- Snapshots of account equity at regular intervals and significant events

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
CREATE INDEX idx_equity_daily_pnl ON equity_curve (daily_pnl) WHERE daily_pnl < 0;

COMMENT ON TABLE equity_curve IS 'Time-series snapshots of account equity and risk metrics';
COMMENT ON COLUMN equity_curve.var_95 IS 'Value at Risk (95% confidence): expected maximum loss';
COMMENT ON COLUMN equity_curve.underwater_days IS 'Days since last equity peak (drawdown duration)';

-- ============================================================================
-- 5. PERFORMANCE METRICS TABLE
-- ============================================================================
-- Pre-aggregated performance statistics by date, strategy, and pair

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
CREATE INDEX idx_perf_win_rate ON performance_metrics (win_rate DESC) WHERE total_trades >= 20;

COMMENT ON TABLE performance_metrics IS 'Daily aggregated performance statistics by strategy and pair';
COMMENT ON COLUMN performance_metrics.expectancy IS 'Expected value per trade: (win_rate × avg_win) - (loss_rate × avg_loss)';
COMMENT ON COLUMN performance_metrics.kelly_criterion IS 'Optimal position sizing based on Kelly formula';

-- ============================================================================
-- 6. ORDERS TABLE
-- ============================================================================
-- Broker execution history for reconciliation and slippage analysis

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
    
    -- Related orders (for bracket orders: entry + SL + TP)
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
CREATE INDEX idx_orders_slippage ON orders (slippage_pips) WHERE status = 'filled';

COMMENT ON TABLE orders IS 'Broker order execution history for audit and slippage analysis';
COMMENT ON COLUMN orders.slippage_pips IS 'Difference between requested and filled price (in pips)';

-- ============================================================================
-- 7. SYSTEM LOGS TABLE
-- ============================================================================
-- Application logs for debugging and monitoring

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

COMMENT ON TABLE system_logs IS 'Application logs with structured context for debugging';
COMMENT ON COLUMN system_logs.trace_id IS 'Distributed tracing ID for request correlation';

-- ============================================================================
-- 8. AUDIT TABLE (Trades)
-- ============================================================================
-- Track all changes to trades for compliance and debugging

CREATE TABLE trades_audit (
    audit_id BIGSERIAL PRIMARY KEY,
    trade_id BIGINT,
    operation VARCHAR(10) NOT NULL,  -- INSERT, UPDATE, DELETE
    old_values JSONB,
    new_values JSONB,
    changed_by VARCHAR(50),
    changed_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_trades_audit_trade_id ON trades_audit (trade_id, changed_at DESC);
CREATE INDEX idx_trades_audit_operation ON trades_audit (operation, changed_at DESC);

COMMENT ON TABLE trades_audit IS 'Audit trail for all changes to trades table';

-- ============================================================================
-- TRIGGER FUNCTIONS
-- ============================================================================

-- Update updated_at timestamp automatically
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply trigger to tables with updated_at column
CREATE TRIGGER update_trades_updated_at BEFORE UPDATE ON trades
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_positions_updated_at BEFORE UPDATE ON positions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_orders_updated_at BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Audit trigger for trades table
CREATE OR REPLACE FUNCTION audit_trades_changes()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        INSERT INTO trades_audit (trade_id, operation, old_values, new_values)
        VALUES (NEW.trade_id, 'UPDATE', row_to_json(OLD), row_to_json(NEW));
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO trades_audit (trade_id, operation, old_values, new_values)
        VALUES (OLD.trade_id, 'DELETE', row_to_json(OLD), NULL);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trades_audit_trigger
AFTER UPDATE OR DELETE ON trades
FOR EACH ROW EXECUTE FUNCTION audit_trades_changes();

-- ============================================================================
-- VIEWS
-- ============================================================================

-- Open trades summary
CREATE VIEW v_open_trades AS
SELECT 
    t.trade_id,
    t.pair,
    t.strategy,
    t.side,
    t.entry_time,
    t.entry_price,
    p.current_price,
    p.unrealized_pnl_usd,
    p.unrealized_pnl_pips,
    p.stop_loss,
    p.take_profit,
    t.regime_state,
    EXTRACT(EPOCH FROM (NOW() - t.entry_time)) / 3600 as hours_open
FROM trades t
JOIN positions p ON t.trade_id = p.trade_id
WHERE t.status = 'open' AND p.status = 'open';

COMMENT ON VIEW v_open_trades IS 'Current open trades with live P&L information';

-- Daily performance summary
CREATE VIEW v_daily_performance AS
SELECT 
    DATE(entry_time) as trade_date,
    COUNT(*) as total_trades,
    SUM(CASE WHEN pnl_usd > 0 THEN 1 ELSE 0 END) as wins,
    SUM(CASE WHEN pnl_usd < 0 THEN 1 ELSE 0 END) as losses,
    ROUND(SUM(CASE WHEN pnl_usd > 0 THEN 1 ELSE 0 END)::NUMERIC / COUNT(*), 4) as win_rate,
    ROUND(SUM(pnl_usd), 2) as daily_pnl,
    ROUND(AVG(pnl_usd), 2) as avg_trade_pnl,
    ROUND(MAX(pnl_usd), 2) as best_trade,
    ROUND(MIN(pnl_usd), 2) as worst_trade
FROM trades
WHERE status = 'closed'
GROUP BY DATE(entry_time)
ORDER BY trade_date DESC;

COMMENT ON VIEW v_daily_performance IS 'Daily performance metrics aggregated from closed trades';

-- Strategy performance comparison
CREATE VIEW v_strategy_performance AS
SELECT 
    strategy,
    COUNT(*) as total_trades,
    SUM(CASE WHEN pnl_usd > 0 THEN 1 ELSE 0 END) as wins,
    ROUND(SUM(CASE WHEN pnl_usd > 0 THEN 1 ELSE 0 END)::NUMERIC / COUNT(*), 4) as win_rate,
    ROUND(SUM(pnl_usd), 2) as total_pnl,
    ROUND(AVG(pnl_usd), 2) as avg_pnl,
    ROUND(SUM(CASE WHEN pnl_usd > 0 THEN pnl_usd ELSE 0 END) / 
          NULLIF(ABS(SUM(CASE WHEN pnl_usd < 0 THEN pnl_usd ELSE 0 END)), 0), 4) as profit_factor,
    ROUND(AVG(EXTRACT(EPOCH FROM (exit_time - entry_time)) / 3600), 2) as avg_duration_hours
FROM trades
WHERE status = 'closed'
GROUP BY strategy
ORDER BY total_pnl DESC;

COMMENT ON VIEW v_strategy_performance IS 'Performance comparison across different strategies';

-- ============================================================================
-- FUNCTIONS
-- ============================================================================

-- Calculate Sharpe Ratio
CREATE OR REPLACE FUNCTION calculate_sharpe_ratio(
    p_strategy VARCHAR DEFAULT NULL,
    p_days INTEGER DEFAULT 30
) RETURNS NUMERIC AS $$
DECLARE
    v_mean_return NUMERIC;
    v_stddev_return NUMERIC;
    v_sharpe NUMERIC;
BEGIN
    SELECT 
        AVG(pnl_percent),
        STDDEV(pnl_percent)
    INTO v_mean_return, v_stddev_return
    FROM trades
    WHERE status = 'closed'
        AND entry_time >= NOW() - (p_days || ' days')::INTERVAL
        AND (p_strategy IS NULL OR strategy = p_strategy);
    
    IF v_stddev_return > 0 THEN
        v_sharpe := (v_mean_return * SQRT(252)) / v_stddev_return;  -- Annualized
    ELSE
        v_sharpe := 0;
    END IF;
    
    RETURN ROUND(v_sharpe, 4);
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION calculate_sharpe_ratio IS 'Calculate annualized Sharpe ratio for given strategy and time period';

-- Get current drawdown
CREATE OR REPLACE FUNCTION get_current_drawdown()
RETURNS TABLE(
    current_equity NUMERIC,
    peak_equity NUMERIC,
    drawdown_usd NUMERIC,
    drawdown_percent NUMERIC
) AS $$
BEGIN
    RETURN QUERY
    WITH equity_series AS (
        SELECT 
            equity,
            MAX(equity) OVER (ORDER BY timestamp ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) as running_peak
        FROM equity_curve
        ORDER BY timestamp DESC
        LIMIT 1
    )
    SELECT 
        equity as current_equity,
        running_peak as peak_equity,
        running_peak - equity as drawdown_usd,
        ROUND((running_peak - equity) / NULLIF(running_peak, 0) * 100, 4) as drawdown_percent
    FROM equity_series;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION get_current_drawdown IS 'Get current account drawdown from peak equity';

-- ============================================================================
-- INITIAL DATA
-- ============================================================================

-- Insert initial equity snapshot (starting balance)
INSERT INTO equity_curve (
    timestamp,
    balance,
    equity,
    peak_balance,
    drawdown_usd,
    drawdown_percent,
    open_positions,
    snapshot_type
) VALUES (
    NOW(),
    10000.00,  -- Starting balance: $10,000
    10000.00,
    10000.00,
    0.00,
    0.0000,
    0,
    'initial'
);

COMMENT ON DATABASE axiomfx_prod IS 'AxiomFX Production Database - FX Trading System';
