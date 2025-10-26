# AxiomFX System Architecture

## Overview

AxiomFX is a production-grade autonomous FX trading system designed for multi-pair, asymmetric trading strategies with comprehensive risk management and monitoring capabilities.

## System Architecture Diagram

```mermaid
graph TB
    subgraph "Data Layer"
        A[Data Sources] --> B[Data Manager]
        A1[Dukascopy] --> A
        A2[TrueFX] --> A
        A3[Broker Feed] --> A
        B --> C[Data Storage]
        C1[Raw Tick Data] --> C
        C2[OHLC + Features] --> C
    end
    
    subgraph "Strategy Layer"
        D[Strategy Manager] --> E[Base Strategy]
        E --> F[ConfluenceFlow]
        E --> G[Mean Reversion]
        H[Regime Filter] --> D
        I[Technical Indicators] --> D
    end
    
    subgraph "Execution Layer"
        J[Execution Engine] --> K[Broker Router]
        K --> L1[CCXT/OANDA]
        K --> L2[ib_insync/IBKR]
        K --> L3[FXCM]
        M[Order Manager] --> J
        N[Position Manager] --> J
    end
    
    subgraph "Risk Layer"
        O[Risk Manager] --> P[Position Sizer]
        O --> Q[Drawdown Monitor]
        O --> R[Circuit Breaker]
        O --> S[Correlation Monitor]
    end
    
    subgraph "Backtesting Layer"
        T[Backtester] --> U[VectorBT Engine]
        T --> V[Walk-Forward Optimizer]
        T --> W[Monte Carlo Simulator]
    end
    
    subgraph "Monitoring Layer"
        X[Metrics Logger] --> Y[InfluxDB]
        Y --> Z[Grafana]
        AA[Telegram Bot] --> AB[User Interface]
        AC[Alert Manager] --> AA
    end
    
    subgraph "Configuration"
        AD[Config Manager] --> AE[pairs.yaml]
        AD --> AF[risk.yaml]
        AD --> AG[brokers.yaml]
        AD --> AH[strategies.yaml]
    end
    
    B --> T
    D --> T
    D --> J
    O --> J
    AD --> D
    AD --> O
    AD --> J
    J --> X
    O --> AC
    N --> X
```

## Component Interaction Flow

```mermaid
sequenceDiagram
    participant Config
    participant Data
    participant Strategy
    participant Risk
    participant Execution
    participant Monitor
    
    Config->>Data: Load pair configuration
    Config->>Strategy: Load strategy parameters
    Config->>Risk: Load risk limits
    
    Data->>Data: Fetch historical data
    Data->>Strategy: Provide OHLC + features
    
    Strategy->>Strategy: Calculate signals
    Strategy->>Risk: Request position size
    
    Risk->>Risk: Check account limits
    Risk->>Risk: Check correlation
    Risk->>Strategy: Return approved size
    
    Strategy->>Execution: Send order request
    Execution->>Execution: Validate order
    Execution->>Risk: Final risk check
    
    alt Risk Check Passed
        Execution->>Broker: Execute order
        Broker->>Execution: Fill confirmation
        Execution->>Monitor: Log trade
        Monitor->>Telegram: Send alert
        Monitor->>InfluxDB: Store metrics
    else Risk Check Failed
        Execution->>Strategy: Reject order
        Execution->>Monitor: Log rejection
    end
    
    loop Position Monitoring
        Execution->>Risk: Check positions
        Risk->>Risk: Monitor drawdown
        Risk->>Execution: Update stops/targets
    end
```

## Data Flow Architecture

```mermaid
graph LR
    subgraph "Ingestion"
        A[External Sources] --> B[Data Downloader]
        B --> C[Raw Storage]
    end
    
    subgraph "Processing"
        C --> D[Data Processor]
        D --> E[Feature Engineering]
        E --> F[Regime Detection]
        F --> G[Processed Storage]
    end
    
    subgraph "Consumption"
        G --> H[Backtester]
        G --> I[Live Strategy]
        H --> J[Optimization]
        I --> K[Execution]
    end
    
    subgraph "Caching"
        G --> L[Parquet Cache]
        L --> H
        L --> I
    end
```

## Strategy Execution Pipeline

```mermaid
graph TB
    A[Market Data] --> B{Session Filter}
    B -->|Active Session| C{Spread Check}
    B -->|Inactive| Z[Skip]
    C -->|Spread OK| D{Regime Filter}
    C -->|Spread High| Z
    D -->|Trending| E[Strategy Signal]
    D -->|Other| Z
    E --> F{Entry Conditions}
    F -->|All Met| G[Calculate Stop/Target]
    F -->|Not Met| Z
    G --> H{Risk Check}
    H -->|Approved| I[Size Position]
    H -->|Rejected| Z
    I --> J{Correlation Check}
    J -->|OK| K[Execute Order]
    J -->|High Correlation| Z
    K --> L[Monitor Position]
    L --> M{Exit Condition}
    M -->|TP Hit| N[Close Partial]
    M -->|SL Hit| O[Close Full]
    M -->|Trail| P[Update Stop]
    P --> L
```

## Risk Management Flow

```mermaid
graph TB
    A[New Trade Request] --> B{Account Status}
    B -->|Paused| Z[Reject]
    B -->|Active| C{Daily Loss Check}
    C -->|Limit Hit| Z
    C -->|Within Limit| D{Position Count}
    D -->|Max Reached| Z
    D -->|Available| E{Correlation Check}
    E -->|High Correlation| Z
    E -->|OK| F{Calculate Position Size}
    F --> G{Size Validation}
    G -->|Too Large| H[Reduce Size]
    G -->|OK| I{Total Exposure Check}
    H --> I
    I -->|Limit Hit| Z
    I -->|Within Limit| J{Leverage Check}
    J -->|Too High| Z
    J -->|OK| K[Approve Trade]
    K --> L[Monitor Position]
    L --> M{Drawdown Check}
    M -->|Threshold Hit| N[Trigger Circuit Breaker]
    M -->|Within Limit| O{Exit Conditions}
    O -->|Exit Signal| P[Close Position]
    O -->|Hold| L
```

## Deployment Architecture

```mermaid
graph TB
    subgraph "Docker Containers"
        A[AxiomFX Main]
        B[InfluxDB]
        C[Grafana]
        D[Telegram Bot]
    end
    
    subgraph "External Services"
        E[OANDA API]
        F[IBKR TWS/Gateway]
        G[Telegram API]
    end
    
    subgraph "Storage"
        H[Config Files]
        I[Data Storage]
        J[Logs]
        K[Audit Trail]
    end
    
    A --> E
    A --> F
    A --> B
    D --> G
    A --> D
    C --> B
    A --> H
    A --> I
    A --> J
    A --> K
```

## Technology Stack

### Core Components

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Backtesting | VectorBT | Fast vectorized backtesting |
| Broker Integration | CCXT, ib_insync | Multi-broker support |
| Data Processing | Pandas, NumPy | Time series analysis |
| Technical Analysis | ta, ta-lib | Indicator calculation |
| Regime Detection | mlfinlab, hmmlearn | Market regime classification |
| Configuration | PyYAML | Config-driven design |
| Monitoring | InfluxDB, Grafana | Time-series metrics |
| Alerts | python-telegram-bot | Real-time notifications |
| Testing | pytest | Unit and integration tests |

### Data Flow

1. **Ingestion**: Download tick data from Dukascopy/TrueFX
2. **Processing**: Convert to OHLC, calculate features, detect regimes
3. **Storage**: Cache in Parquet format for fast access
4. **Backtesting**: VectorBT processes historical data
5. **Live Trading**: Real-time data from broker feeds
6. **Monitoring**: Push metrics to InfluxDB, visualize in Grafana

## Key Design Decisions

### 1. Config-Driven Architecture
- All parameters in YAML files
- No hardcoded values in code
- Easy paper/live switching
- Version-controlled configurations

### 2. Modular Strategy Design
- Abstract base class for all strategies
- Plug-and-play strategy modules
- Shared risk management and execution
- Independent backtesting per strategy

### 3. Multi-Broker Support
- Abstract broker interface
- CCXT for most brokers
- ib_insync for Interactive Brokers
- Failover and load balancing capability

### 4. Comprehensive Risk Management
- Position-level controls
- Account-level limits
- Circuit breakers for anomalies
- Correlation monitoring

### 5. Observable System
- Real-time metrics to InfluxDB
- Grafana dashboards
- Telegram bot for alerts and control
- Comprehensive audit trail

## Scaling Considerations

### Current Architecture (Single Instance)
- Handles 5-10 concurrent pairs
- 4H timeframe strategies
- ~10 trades per day
- Single broker connection

### Potential Bottlenecks

1. **Data Processing**: Indicator calculation for multiple pairs
   - *Mitigation*: Parquet caching, incremental updates
   
2. **Broker API Limits**: Rate limits on API calls
   - *Mitigation*: Request batching, rate limit handling
   
3. **Order Execution**: Serial order processing
   - *Mitigation*: Async execution, order queuing

### Scaling Strategy

1. **Horizontal Scaling**: Multiple instances per broker
2. **Vertical Scaling**: More CPU for faster backtesting
3. **Database Sharding**: Split data by pair/timeframe
4. **Microservices**: Separate data, strategy, execution services

## Security Considerations

### Credentials Management
- Environment variables for all secrets
- Never commit credentials to git
- Separate paper/live credentials
- Regular credential rotation

### API Security
- Rate limiting on all endpoints
- Authentication for Telegram bot
- Audit trail for all operations
- Encrypted storage for sensitive data

### Trade Safety
- Pre-trade validation checks
- Maximum order size limits
- Confirmation for live trades
- Kill switch mechanism

## Disaster Recovery

### Backup Strategy
- Daily config backups
- Continuous data backups
- Trade history in database
- Audit logs retained 365 days

### Recovery Procedures
1. Restore from latest config backup
2. Verify broker connections
3. Reconcile open positions
4. Resume monitoring before trading

### Failure Modes

| Failure | Detection | Response |
|---------|-----------|----------|
| Broker disconnect | Health check failure | Reconnect, pause trading |
| Data feed loss | Stale data detection | Switch to backup feed |
| Strategy error | Exception handling | Skip trade, alert admin |
| Risk breach | Real-time monitoring | Trigger circuit breaker |
| System crash | Process monitoring | Auto-restart, reconcile state |

## Performance Targets

| Metric | Target | Critical |
|--------|--------|----------|
| Backtest Sharpe | > 1.2 | > 1.0 |
| Max Drawdown | < 15% | < 20% |
| Win Rate | > 45% | > 40% |
| Profit Factor | > 1.5 | > 1.3 |
| Order Latency | < 500ms | < 1000ms |
| System Uptime | > 99.5% | > 99.0% |

## Future Enhancements

### Phase 2
- Machine learning for regime detection
- Sentiment analysis integration
- Portfolio optimization across strategies
- Advanced order types (iceberg, TWAP)

### Phase 3
- Multi-account management
- Strategy marketplace
- Web-based dashboard
- Mobile app integration

### Phase 4
- Options strategies
- Crypto market expansion
- Algorithmic order routing
- HFT capabilities (if infrastructure permits)
