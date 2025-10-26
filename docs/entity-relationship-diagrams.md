# AxiomFX Entity Relationship Diagrams

This document contains comprehensive ERD diagrams for the AxiomFX database schema using Mermaid notation.

---

## 1. Core Trading Entities

### Primary Relationships

```mermaid
erDiagram
    TRADES ||--o{ SIGNALS : "generated_from"
    TRADES ||--|| POSITIONS : "has"
    TRADES ||--o{ ORDERS : "executes_via"
    TRADES }o--|| PERFORMANCE_METRICS : "contributes_to"
    TRADES }o--|| EQUITY_CURVE : "affects"
    
    TRADES {
        bigint trade_id PK
        varchar pair
        varchar strategy
        timestamp entry_time
        timestamp exit_time
        numeric entry_price
        numeric exit_price
        varchar side
        numeric position_size
        numeric stop_loss
        numeric take_profit
        numeric pnl_usd
        numeric pnl_pips
        varchar status
        text entry_reason
        jsonb indicators
    }
    
    SIGNALS {
        bigint signal_id PK
        timestamp timestamp
        varchar pair
        varchar strategy
        varchar signal_type
        numeric confidence
        numeric current_price
        jsonb indicators
        jsonb entry_conditions
        boolean was_traded
        bigint trade_id FK
    }
    
    POSITIONS {
        bigint position_id PK
        bigint trade_id FK
        varchar pair
        varchar strategy
        varchar side
        numeric size
        numeric entry_price
        numeric current_price
        numeric stop_loss
        numeric unrealized_pnl_usd
        numeric mae
        numeric mfe
        varchar status
        varchar broker_order_id
    }
    
    ORDERS {
        bigint order_id PK
        bigint trade_id FK
        varchar broker
        varchar broker_order_id
        varchar pair
        varchar order_type
        varchar side
        numeric requested_size
        numeric filled_size
        numeric filled_price
        numeric slippage_pips
        timestamp placed_at
        timestamp filled_at
        varchar status
    }
    
    PERFORMANCE_METRICS {
        bigint metric_id PK
        date date
        varchar strategy
        varchar pair
        integer total_trades
        numeric win_rate
        numeric sharpe_ratio
        numeric profit_factor
        numeric max_drawdown
        numeric expectancy
    }
    
    EQUITY_CURVE {
        bigint snapshot_id PK
        timestamp timestamp
        numeric balance
        numeric equity
        numeric drawdown_percent
        integer open_positions
        numeric daily_pnl
        varchar snapshot_type
    }
```

---

## 2. Detailed Trade Lifecycle

### Trade → Signal → Order → Position Flow

```mermaid
erDiagram
    SIGNALS ||--o| TRADES : "triggers"
    TRADES ||--o{ ORDERS : "places"
    ORDERS ||--|| POSITIONS : "opens"
    POSITIONS ||--o{ ORDERS : "closes_with"
    
    SIGNALS {
        bigint signal_id PK
        timestamp timestamp
        varchar signal_type "long/short/exit"
        numeric confidence "0.0-1.0"
        numeric suggested_entry
        numeric suggested_stop
        numeric suggested_tp
        jsonb indicators "Technical indicators"
        jsonb entry_conditions "Confluence checks"
        varchar regime_state
        boolean was_traded
    }
    
    TRADES {
        bigint trade_id PK
        timestamp entry_time
        timestamp exit_time
        varchar side "long/short"
        numeric entry_price
        numeric exit_price
        numeric pnl_usd
        varchar status "open/closed"
        text entry_reason
        text exit_reason
    }
    
    ORDERS {
        bigint order_id PK
        bigint trade_id FK
        varchar order_type "market/limit/stop"
        varchar status "pending/filled/cancelled"
        timestamp placed_at
        timestamp filled_at
        numeric slippage_pips
        varchar broker
        varchar broker_order_id
    }
    
    POSITIONS {
        bigint position_id PK
        bigint trade_id FK
        varchar status "open/partial/closed"
        numeric unrealized_pnl_usd
        numeric mae "Max Adverse Excursion"
        numeric mfe "Max Favorable Excursion"
        timestamp opened_at
        timestamp closed_at
        numeric trailing_stop_distance
    }
```

---

## 3. Performance Tracking Relationships

### Metrics Aggregation Flow

```mermaid
erDiagram
    TRADES }o--|| PERFORMANCE_METRICS : "aggregates_into"
    TRADES }o--|| EQUITY_CURVE : "updates"
    EQUITY_CURVE }o--|| PERFORMANCE_METRICS : "derives_from"
    
    TRADES {
        bigint trade_id PK
        date entry_date "Partition key"
        varchar strategy
        varchar pair
        numeric pnl_usd
        numeric pnl_percent
        varchar status
        timestamp entry_time
        timestamp exit_time
    }
    
    PERFORMANCE_METRICS {
        bigint metric_id PK
        date date "Daily aggregation"
        varchar strategy "NULL for all"
        varchar pair "NULL for all"
        integer total_trades
        integer winning_trades
        numeric win_rate
        numeric sharpe_ratio
        numeric profit_factor
        numeric max_drawdown
        numeric expectancy
        numeric avg_win
        numeric avg_loss
    }
    
    EQUITY_CURVE {
        bigint snapshot_id PK
        timestamp timestamp "5-min snapshots"
        numeric balance "Closed P&L"
        numeric equity "Balance + unrealized"
        numeric drawdown_usd
        numeric drawdown_percent
        integer open_positions
        numeric daily_pnl
        numeric sharpe_ratio_rolling_30d
        varchar snapshot_type "scheduled/trade_close"
    }
```

---

## 4. Audit & Logging Relationships

```mermaid
erDiagram
    TRADES ||--o{ TRADES_AUDIT : "tracked_by"
    SYSTEM_LOGS }o--|| TRADES : "references"
    SYSTEM_LOGS }o--|| ORDERS : "references"
    
    TRADES {
        bigint trade_id PK
        timestamp entry_time
        timestamp updated_at
        varchar status
    }
    
    TRADES_AUDIT {
        bigint audit_id PK
        bigint trade_id FK
        varchar operation "INSERT/UPDATE/DELETE"
        jsonb old_values
        jsonb new_values
        varchar changed_by
        timestamp changed_at
    }
    
    SYSTEM_LOGS {
        bigint log_id PK
        timestamp timestamp
        varchar level "DEBUG/INFO/ERROR"
        varchar component
        text message
        jsonb context "trade_id, pair, etc"
        varchar trace_id
        text stack_trace
    }
```

---

## 5. Multi-Strategy Architecture

### Strategy Isolation & Aggregation

```mermaid
erDiagram
    STRATEGIES ||--o{ TRADES : "executes"
    STRATEGIES ||--o{ SIGNALS : "generates"
    STRATEGIES ||--o{ PERFORMANCE_METRICS : "measured_by"
    PAIRS ||--o{ TRADES : "traded_on"
    PAIRS ||--o{ SIGNALS : "analyzed_for"
    
    STRATEGIES {
        varchar strategy_name PK "Virtual table"
        varchar description
        boolean is_active
        integer max_positions
        numeric risk_per_trade
    }
    
    PAIRS {
        varchar pair_code PK "Virtual table"
        varchar asset_class
        numeric pip_value
        numeric min_spread
    }
    
    TRADES {
        bigint trade_id PK
        varchar strategy FK
        varchar pair FK
        timestamp entry_time
        numeric pnl_usd
        varchar status
    }
    
    SIGNALS {
        bigint signal_id PK
        varchar strategy FK
        varchar pair FK
        timestamp timestamp
        numeric confidence
        boolean was_traded
    }
    
    PERFORMANCE_METRICS {
        bigint metric_id PK
        date date
        varchar strategy FK "NULL for all"
        varchar pair FK "NULL for all"
        numeric win_rate
        numeric sharpe_ratio
    }
```

---

## 6. Broker Integration Schema

```mermaid
erDiagram
    BROKERS ||--o{ ORDERS : "executes"
    BROKERS ||--o{ POSITIONS : "holds"
    ORDERS }o--|| TRADES : "belongs_to"
    
    BROKERS {
        varchar broker_name PK "Virtual table"
        varchar api_type
        boolean is_active
        numeric avg_slippage_pips
    }
    
    ORDERS {
        bigint order_id PK
        varchar broker FK
        varchar broker_order_id UK
        varchar broker_account_id
        bigint trade_id FK
        varchar order_type
        varchar status
        numeric slippage_pips
        numeric spread_at_execution
        timestamp placed_at
        timestamp filled_at
        bigint parent_order_id FK "Self-reference"
        bigint stop_loss_order_id FK
        bigint take_profit_order_id FK
    }
    
    POSITIONS {
        bigint position_id PK
        bigint trade_id FK
        varchar broker FK
        varchar broker_order_id
        varchar status
        numeric unrealized_pnl_usd
    }
    
    TRADES {
        bigint trade_id PK
        numeric pnl_usd
        varchar status
    }
```

---

## 7. Complete Schema Overview

### All Tables and Relationships

```mermaid
erDiagram
    TRADES ||--o{ SIGNALS : has
    TRADES ||--|| POSITIONS : has
    TRADES ||--o{ ORDERS : has
    TRADES ||--o{ TRADES_AUDIT : audited_by
    TRADES }o--|| PERFORMANCE_METRICS : aggregates_to
    TRADES }o--|| EQUITY_CURVE : updates
    ORDERS }o--|| ORDERS : "parent-child bracket orders"
    
    TRADES {
        bigint trade_id PK
        varchar pair
        varchar strategy
        timestamp entry_time "Partition key"
        timestamp exit_time
        numeric entry_price
        numeric exit_price
        varchar side
        numeric position_size
        numeric stop_loss
        numeric take_profit
        numeric actual_stop
        numeric pnl_pips
        numeric pnl_usd
        numeric pnl_percent
        numeric slippage_entry
        numeric slippage_exit
        numeric spread_at_entry
        text entry_reason
        text exit_reason
        varchar regime_state
        jsonb indicators
        jsonb market_context
        varchar status
        timestamp created_at
        timestamp updated_at
    }
    
    SIGNALS {
        bigint signal_id PK
        timestamp timestamp "Partition key"
        varchar pair
        varchar strategy
        varchar signal_type
        numeric confidence
        numeric current_price
        numeric suggested_entry
        numeric suggested_stop
        numeric suggested_tp
        jsonb indicators
        varchar regime_state
        numeric regime_confidence
        varchar volatility_regime
        jsonb entry_conditions
        boolean was_traded
        bigint trade_id FK
        timestamp created_at
    }
    
    POSITIONS {
        bigint position_id PK
        bigint trade_id FK
        varchar pair
        varchar strategy
        varchar side
        numeric size
        numeric entry_price
        numeric current_price
        numeric stop_loss
        numeric take_profit
        numeric trailing_stop_distance
        numeric highest_price
        numeric lowest_price
        numeric unrealized_pnl_usd
        numeric unrealized_pnl_pips
        numeric mae
        numeric mfe
        numeric risk_amount_usd
        numeric risk_reward_ratio
        varchar status
        varchar broker_order_id
        varchar broker
        timestamp opened_at
        timestamp closed_at
        timestamp last_updated
        jsonb metadata
    }
    
    ORDERS {
        bigint order_id PK
        bigint trade_id FK
        varchar broker
        varchar broker_order_id UK
        varchar broker_account_id
        varchar pair
        varchar order_type
        varchar side
        numeric requested_size
        numeric filled_size
        numeric remaining_size
        numeric requested_price
        numeric filled_price
        numeric average_fill_price
        numeric slippage_pips
        numeric spread_at_execution
        timestamp placed_at "Partition key"
        timestamp filled_at
        timestamp cancelled_at
        varchar status
        text reject_reason
        bigint parent_order_id FK
        bigint stop_loss_order_id FK
        bigint take_profit_order_id FK
        jsonb metadata
        timestamp created_at
        timestamp updated_at
    }
    
    EQUITY_CURVE {
        bigint snapshot_id PK
        timestamp timestamp "Partition key"
        numeric balance
        numeric equity
        numeric margin_used
        numeric margin_available
        numeric margin_level
        numeric peak_balance
        numeric drawdown_usd
        numeric drawdown_percent
        integer underwater_days
        integer open_positions
        numeric total_exposure_usd
        numeric long_exposure_usd
        numeric short_exposure_usd
        numeric daily_pnl
        numeric daily_return_percent
        numeric var_95
        numeric sharpe_ratio_rolling_30d
        varchar snapshot_type
        jsonb metadata
        timestamp created_at
    }
    
    PERFORMANCE_METRICS {
        bigint metric_id PK
        date date "Partition key"
        varchar strategy "Nullable"
        varchar pair "Nullable"
        integer total_trades
        integer winning_trades
        integer losing_trades
        numeric win_rate
        numeric gross_profit
        numeric gross_loss
        numeric net_profit
        numeric profit_factor
        numeric sharpe_ratio
        numeric sortino_ratio
        numeric calmar_ratio
        numeric max_drawdown
        numeric max_drawdown_percent
        numeric avg_drawdown
        numeric recovery_factor
        numeric avg_win
        numeric avg_loss
        numeric largest_win
        numeric largest_loss
        numeric avg_trade_duration_hours
        numeric expectancy
        numeric kelly_criterion
        numeric profit_per_day
        integer consecutive_wins_max
        integer consecutive_losses_max
        numeric avg_slippage_pips
        numeric fill_rate
        date period_start
        date period_end
        timestamp created_at
    }
    
    SYSTEM_LOGS {
        bigint log_id PK
        timestamp timestamp "Partition key"
        varchar level
        varchar component
        text message
        jsonb context
        varchar trace_id
        varchar correlation_id
        varchar user_id
        varchar session_id
        varchar error_type
        text stack_trace
        timestamp created_at
    }
    
    TRADES_AUDIT {
        bigint audit_id PK
        bigint trade_id FK
        varchar operation
        jsonb old_values
        jsonb new_values
        varchar changed_by
        timestamp changed_at
    }
```

---

## 8. Data Flow Diagram

### System-Wide Data Pipeline

```mermaid
graph TB
    subgraph "Data Sources"
        A[Market Data<br/>Tick/OHLC]
        B[Broker API<br/>Order Status]
    end
    
    subgraph "Strategy Layer"
        C[Signal Generator]
        D[Risk Manager]
    end
    
    subgraph "Execution Layer"
        E[Order Executor]
        F[Position Manager]
    end
    
    subgraph "PostgreSQL"
        G[(SIGNALS)]
        H[(TRADES)]
        I[(ORDERS)]
        J[(POSITIONS)]
        K[(EQUITY_CURVE)]
        L[(PERFORMANCE_METRICS)]
        M[(SYSTEM_LOGS)]
    end
    
    subgraph "InfluxDB"
        N[(Trading Metrics)]
        O[(Execution Metrics)]
        P[(Risk Metrics)]
    end
    
    subgraph "Redis Cache"
        Q[Live Positions]
        R[Market State]
        S[Risk Limits]
    end
    
    subgraph "Parquet Files"
        T[(Historical OHLC)]
    end
    
    A --> C
    A --> T
    C --> G
    C --> D
    G --> D
    D --> E
    E --> B
    B --> I
    E --> H
    I --> F
    F --> J
    F --> Q
    J --> K
    H --> L
    J --> N
    I --> O
    F --> P
    K --> N
    
    style G fill:#e1f5ff
    style H fill:#e1f5ff
    style I fill:#e1f5ff
    style J fill:#e1f5ff
    style K fill:#e1f5ff
    style L fill:#e1f5ff
    style M fill:#e1f5ff
    
    style N fill:#fff4e1
    style O fill:#fff4e1
    style P fill:#fff4e1
    
    style Q fill:#ffe1e1
    style R fill:#ffe1e1
    style S fill:#ffe1e1
    
    style T fill:#e1ffe1
```

---

## 9. Partitioning Strategy Visualization

### PostgreSQL Partition Structure

```mermaid
graph TB
    subgraph "TRADES Table (Partitioned)"
        T[trades<br/>Parent Table]
        T --> T1[trades_2024_10<br/>Oct 2024]
        T --> T2[trades_2024_11<br/>Nov 2024]
        T --> T3[trades_2024_12<br/>Dec 2024]
        T --> T4[trades_2025_01<br/>Jan 2025]
    end
    
    subgraph "SIGNALS Table (Partitioned)"
        S[signals<br/>Parent Table]
        S --> S1[signals_2024_10<br/>Oct 2024]
        S --> S2[signals_2024_11<br/>Nov 2024]
        S --> S3[signals_2024_12<br/>Dec 2024]
    end
    
    subgraph "EQUITY_CURVE Table (Partitioned)"
        E[equity_curve<br/>Parent Table]
        E --> E1[equity_curve_2024_10<br/>Oct 2024]
        E --> E2[equity_curve_2024_11<br/>Nov 2024]
        E --> E3[equity_curve_2024_12<br/>Dec 2024]
    end
    
    subgraph "PERFORMANCE_METRICS (Quarterly)"
        P[performance_metrics<br/>Parent Table]
        P --> P1[performance_metrics_2024_q4<br/>Q4 2024]
        P --> P2[performance_metrics_2025_q1<br/>Q1 2025]
    end
    
    subgraph "SYSTEM_LOGS (Weekly)"
        L[system_logs<br/>Parent Table]
        L --> L1[system_logs_2024_w43<br/>Week 43]
        L --> L2[system_logs_2024_w44<br/>Week 44]
        L --> L3[system_logs_2024_w45<br/>Week 45]
    end
    
    style T fill:#4a90e2
    style S fill:#4a90e2
    style E fill:#4a90e2
    style P fill:#4a90e2
    style L fill:#4a90e2
    
    style T1 fill:#d1e8ff
    style T2 fill:#d1e8ff
    style T3 fill:#d1e8ff
    style T4 fill:#d1e8ff
    
    style S1 fill:#d1e8ff
    style S2 fill:#d1e8ff
    style S3 fill:#d1e8ff
    
    style E1 fill:#d1e8ff
    style E2 fill:#d1e8ff
    style E3 fill:#d1e8ff
    
    style P1 fill:#d1e8ff
    style P2 fill:#d1e8ff
    
    style L1 fill:#d1e8ff
    style L2 fill:#d1e8ff
    style L3 fill:#d1e8ff
```

---

## 10. Index Strategy Visualization

### Critical Indexes for Query Performance

```mermaid
graph LR
    subgraph "TRADES Table Indexes"
        T[trades]
        T --> T1[idx_trades_pair_time<br/>pair + entry_time DESC]
        T --> T2[idx_trades_strategy_time<br/>strategy + entry_time DESC]
        T --> T3[idx_trades_status<br/>status WHERE open]
        T --> T4[idx_trades_indicators<br/>GIN indicators]
        T --> T5[idx_trades_pnl<br/>pnl_usd WHERE closed]
    end
    
    subgraph "SIGNALS Table Indexes"
        S[signals]
        S --> S1[idx_signals_pair_time<br/>pair + timestamp DESC]
        S --> S2[idx_signals_confidence<br/>confidence DESC WHERE > 0.7]
        S --> S3[idx_signals_untraded<br/>was_traded + confidence]
        S --> S4[idx_signals_indicators<br/>GIN indicators]
    end
    
    subgraph "POSITIONS Table Indexes"
        P[positions]
        P --> P1[idx_positions_status<br/>status WHERE open]
        P --> P2[idx_positions_pair<br/>pair + status]
        P --> P3[idx_positions_trade_id<br/>trade_id]
        P --> P4[idx_positions_broker_order<br/>broker_order_id]
    end
    
    subgraph "ORDERS Table Indexes"
        O[orders]
        O --> O1[idx_orders_broker_id<br/>broker_order_id UNIQUE]
        O --> O2[idx_orders_trade_id<br/>trade_id]
        O --> O3[idx_orders_status<br/>status + placed_at DESC]
        O --> O4[idx_orders_slippage<br/>slippage_pips WHERE filled]
    end
    
    style T fill:#4a90e2
    style S fill:#4a90e2
    style P fill:#4a90e2
    style O fill:#4a90e2
    
    style T1 fill:#7ec8e3
    style T2 fill:#7ec8e3
    style T3 fill:#7ec8e3
    style T4 fill:#7ec8e3
    style T5 fill:#7ec8e3
    
    style S1 fill:#7ec8e3
    style S2 fill:#7ec8e3
    style S3 fill:#7ec8e3
    style S4 fill:#7ec8e3
    
    style P1 fill:#7ec8e3
    style P2 fill:#7ec8e3
    style P3 fill:#7ec8e3
    style P4 fill:#7ec8e3
    
    style O1 fill:#7ec8e3
    style O2 fill:#7ec8e3
    style O3 fill:#7ec8e3
    style O4 fill:#7ec8e3
```

---

## Summary

These ERD diagrams illustrate:

1. **Core relationships**: Trades, signals, orders, positions flow
2. **Performance tracking**: How trades aggregate into metrics
3. **Audit trails**: System logs and audit tables
4. **Multi-strategy support**: Strategy and pair isolation
5. **Broker integration**: Order execution and reconciliation
6. **Complete schema**: All tables and their relationships
7. **Data flow**: End-to-end pipeline visualization
8. **Partitioning**: Physical storage organization
9. **Indexing**: Performance optimization strategy

**Key Design Principles:**
- ✅ Normalized schema for data integrity
- ✅ JSONB for flexible indicator storage
- ✅ Partitioning for scalability
- ✅ Indexes optimized for query patterns
- ✅ Audit trails for compliance
- ✅ Clear separation of concerns (signals → trades → orders → positions)

---

**Document Version:** 1.0  
**Last Updated:** 2024-10-26  
**Author:** database-architect droid
