# AxiomFX Risk Management System

Comprehensive risk management framework for safe and systematic trading operations.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Components](#components)
- [Risk Rules](#risk-rules)
- [Usage Guide](#usage-guide)
- [Configuration](#configuration)
- [Examples](#examples)

---

## Overview

The AxiomFX Risk Management System is a comprehensive, multi-layered framework designed to protect trading capital and ensure systematic risk control. It implements industry best practices including:

- **Position Sizing**: Dynamic sizing based on risk, Kelly criterion, and volatility
- **Circuit Breakers**: Automatic trading halts on anomalies
- **Drawdown Protection**: Multi-level drawdown monitoring and limits
- **Exposure Management**: Currency and leverage tracking
- **Correlation Control**: Prevents overconcentration in correlated positions
- **Performance Tracking**: Real-time metrics and quality scoring

### Key Features

✅ Real-time risk calculations (< 100ms)  
✅ Thread-safe for concurrent access  
✅ Event-driven alerts  
✅ Persistent storage of risk metrics  
✅ Configurable limits via YAML  
✅ Comprehensive logging  
✅ Type hints throughout  

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Risk Dashboard                         │
│              (Monitoring & Visualization)                   │
└──────────┬──────────────────────────────────────────────────┘
           │
┌──────────▼──────────────────────────────────────────────────┐
│                     Risk Manager (Core)                     │
│  • Position Sizing    • Pre-Trade Checks                    │
│  • Post-Trade Monitor • Risk Metrics                        │
└─┬────────┬────────┬────────┬────────┬────────┬─────────────┘
  │        │        │        │        │        │
  │        │        │        │        │        │
┌─▼──┐  ┌─▼──┐  ┌─▼──┐  ┌─▼──┐  ┌─▼──┐  ┌─▼──────┐
│CB  │  │CM  │  │DM  │  │EM  │  │PT  │  │Config  │
│    │  │    │  │    │  │    │  │    │  │        │
└────┘  └────┘  └────┘  └────┘  └────┘  └────────┘

CB = Circuit Breaker    DM = Drawdown Monitor
CM = Correlation Mgr    EM = Exposure Manager
PT = Performance Tracker
```

---

## Components

### 1. Risk Manager (`core/risk_manager.py`)

**Main risk management engine** that orchestrates all risk checks and position management.

#### Key Responsibilities:
- Position sizing (fixed risk, Kelly, volatility-adjusted)
- Pre-trade risk validation
- Position and trade tracking
- MAE/MFE monitoring
- R-multiple calculations

#### Position Sizing Methods:

**Fixed Risk**
```python
size = (account_balance * risk_per_trade) / abs(entry - stop_loss)
```

**Kelly Criterion**
```python
kelly_pct = (win_rate * b - (1-win_rate)) / b
size = (account_balance * kelly_pct * fraction) / risk_per_unit
where b = avg_win / avg_loss
```

**Volatility Adjusted**
```python
adjusted_risk = base_risk / (stop_distance / atr)
size = (account_balance * adjusted_risk) / risk_per_unit
```

#### Pre-Trade Checks:
1. ✅ Account status (not paused)
2. ✅ Drawdown limits
3. ✅ Position count limits
4. ✅ Minimum stop distance (> 10 pips)
5. ✅ Spread check (< 0.8 pips for majors)
6. ✅ Correlation with existing positions (< 0.7)
7. ✅ Total exposure limits (< 30%)
8. ✅ Leverage limits (< 10:1)
9. ✅ Portfolio heat (< 5%)
10. ✅ Time restrictions (news events)

### 2. Circuit Breaker (`core/circuit_breaker.py`)

**Automatic trading halt system** that protects against catastrophic losses.

#### Breaker Types:

| Breaker Type | Trigger | Action | Duration |
|--------------|---------|--------|----------|
| Daily Loss | Loss > 3% in one day | Pause trading | 24 hours |
| Total Drawdown | Drawdown > 15% | Pause trading | Manual resume |
| Losing Streak | 3 consecutive losses | Pause trading | 24 hours |
| Volatility Spike | ATR > 2x normal | Pause trading | Until normalized |
| Win Rate | Win rate < 30% (20+ trades) | Pause trading | 24 hours |
| News Event | High-impact event within 2h | Warn (no pause) | Until event passes |

#### Recovery Protocol:
- After circuit breaker trip, enters **Recovery Mode**
- Gradually increases position size from 50% to 100% over 7 days
- Can exit recovery early if performance improves

### 3. Correlation Manager (`core/correlation_manager.py`)

**Monitors and controls correlated positions** to ensure diversification.

#### Features:
- Rolling correlation calculation (20-day window)
- Real-time correlation matrix
- Correlation-based position sizing adjustment
- Alert on significant correlation changes (> 0.3)
- Predefined correlation groups (EUR/USD, GBP/USD, etc.)

#### Correlation Groups:
```yaml
high_correlation_groups:
  - ["EUR/USD", "GBP/USD", "EUR/GBP"]
  - ["EUR/JPY", "GBP/JPY", "USD/JPY"]
  - ["AUD/USD", "NZD/USD"]
```

**Max positions per group**: 2

#### Position Size Adjustment:
```python
if correlation > 0.5:
    adjustment_factor = 1.0 - (correlation - 0.5) * 0.5
    position_size *= adjustment_factor  # Reduce by up to 25%
```

### 4. Drawdown Monitor (`core/drawdown_monitor.py`)

**Tracks and analyzes account drawdowns** with multiple timeframes.

#### Drawdown Limits:

| Period | Limit | Action |
|--------|-------|--------|
| Daily | 3% | Stop trading for 24h |
| Weekly | 5% | Reduce position sizes |
| Monthly | 10% | Enter recovery mode |
| Total | 15% | Stop trading |

#### Tracking:
- Real-time drawdown calculation
- Peak equity tracking
- Drawdown duration
- Underwater equity curve
- Recovery time estimation
- Risk of ruin calculation

#### Recovery Time Estimation:
```python
estimated_days = avg_recovery_time * (current_dd / avg_dd)
```

### 5. Exposure Manager (`core/exposure_manager.py`)

**Manages currency exposure and leverage** to prevent overconcentration.

#### Limits:
- **Total Exposure**: 30% of account
- **Per Currency**: 20% of account
- **Max Leverage**: 10:1

#### Currency Exposure Calculation:
```python
# Long EUR/USD = Long EUR, Short USD
EUR: long_exposure += position_value
USD: short_exposure += position_value

net_exposure = long_exposure - short_exposure
gross_exposure = long_exposure + short_exposure
```

#### Features:
- Real-time exposure breakdown by currency
- Gross vs net exposure tracking
- Leverage monitoring
- Concentration risk analysis
- Hedging suggestions
- Rebalancing recommendations

### 6. Performance Tracker (`core/performance_tracker.py`)

**Comprehensive performance analysis** with quality scoring.

#### Metrics Tracked:

**Returns**
- Total return, daily/weekly/monthly returns
- Annualized return

**Trade Statistics**
- Total trades, win rate
- Average win/loss
- Profit factor = gross_profit / gross_loss

**Risk-Adjusted**
- Sharpe ratio = (mean_return / std_return) * √252
- Sortino ratio (uses downside deviation only)
- Calmar ratio = annualized_return / max_drawdown

**R-Multiples**
- Average R-multiple
- Total R
- Expectancy = (win_rate × avg_win) - (loss_rate × avg_loss)

**Quality Scores (0-100)**
- Trade Quality Score (considers win rate, profit factor, consistency)
- Consistency Score (measures return stability)

#### Performance Alerts:
- Win rate < 30%
- Profit factor < 1.5
- 5+ consecutive losses

### 7. Risk Dashboard (`core/risk_dashboard.py`)

**Unified interface** for monitoring and visualization.

#### Features:
- Real-time risk metrics display
- Text-based console dashboard
- Interactive HTML dashboard (Plotly)
- CSV/JSON export
- Actionable recommendations
- Alert feed

#### Dashboard Sections:
1. 📊 Account Status
2. ⚠️ Risk Metrics
3. 🔴 Circuit Breakers
4. 📈 Performance
5. 💼 Open Positions
6. 💱 Currency Exposure
7. 🚨 Recent Alerts

---

## Risk Rules

### Never Risk Rules

1. ❌ **Never risk > 1% per trade**
2. ❌ **Never have > 5% total portfolio heat**
3. ❌ **Never exceed 10:1 leverage**
4. ❌ **Never trade during circuit breaker pause**
5. ❌ **Never ignore correlation limits**

### Always Do Rules

1. ✅ **Always set stop loss before entry**
2. ✅ **Always size positions based on risk**
3. ✅ **Always check pre-trade risk validation**
4. ✅ **Always monitor drawdown levels**
5. ✅ **Always track performance in R-multiples**

### Trading Restrictions

**Stop Trading If:**
- Daily loss > 3%
- Total drawdown > 15%
- 3 consecutive losses
- Win rate < 30% (20+ trades)
- Circuit breaker tripped

**Reduce Position Sizes If:**
- In recovery mode (50% size)
- Drawdown > 10%
- High correlation (reduce by 25%)
- Exposure approaching limits

**Avoid Trading During:**
- Major news events (NFP, FOMC, etc.) ± 2 hours
- Low liquidity periods (NY close to Tokyo open)
- Extreme volatility (ATR > 2x normal)

---

## Usage Guide

### Basic Setup

```python
import yaml
from core import RiskManager

# Load configuration
with open('config/risk.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Initialize risk manager
risk_manager = RiskManager(config, initial_balance=10000.0)
```

### Pre-Trade Risk Check

```python
# Check if trade is approved
result = risk_manager.check_trade(
    pair="EUR/USD",
    entry_price=1.1000,
    stop_loss=1.0950,
    signal_type="long",
    account_balance=10000.0,
    current_positions=risk_manager.positions,
    spread=0.5,
    atr=0.0015
)

if result.approved:
    print(f"✅ Trade approved")
    print(f"Position size: {result.position_size:.2f}")
    print(f"Risk: {result.risk_metrics['risk_pct']:.2%}")
    
    # Open position
    risk_manager.open_position(
        pair="EUR/USD",
        side="long",
        entry_price=1.1000,
        size=result.position_size,
        stop_loss=1.0950
    )
else:
    print(f"❌ Trade rejected: {result.reason}")
    for warning in result.warnings:
        print(f"⚠️  {warning}")
```

### Update Position (MAE/MFE Tracking)

```python
# Update with current market price
risk_manager.update_position("EUR/USD", current_price=1.1025)

position = risk_manager.positions["EUR/USD"]
print(f"Unrealized P&L: ${position.unrealized_pnl:.2f}")
print(f"MAE: ${position.mae:.2f}")
print(f"MFE: ${position.mfe:.2f}")
```

### Close Position

```python
# Close position
risk_manager.close_position(
    pair="EUR/USD",
    exit_price=1.1050,
    exit_reason="take_profit"
)

# Check updated metrics
metrics = risk_manager.get_risk_metrics()
print(f"Balance: ${metrics['current_balance']:,.2f}")
print(f"Total Return: {metrics['total_return_pct']:.2%}")
print(f"Win Rate: {metrics['win_rate_pct']:.1f}%")
```

### Complete Risk System Setup

```python
from core import (
    RiskManager,
    CircuitBreaker,
    CorrelationManager,
    DrawdownMonitor,
    ExposureManager,
    PerformanceTracker,
    RiskDashboard
)

# Initialize all components
risk_manager = RiskManager(config, initial_balance=10000.0)
circuit_breaker = CircuitBreaker(config)
correlation_manager = CorrelationManager(config)
drawdown_monitor = DrawdownMonitor(config, initial_balance=10000.0)
exposure_manager = ExposureManager(config)
performance_tracker = PerformanceTracker(config, initial_balance=10000.0)

# Create dashboard
dashboard = RiskDashboard(
    risk_manager=risk_manager,
    circuit_breaker=circuit_breaker,
    correlation_manager=correlation_manager,
    drawdown_monitor=drawdown_monitor,
    exposure_manager=exposure_manager,
    performance_tracker=performance_tracker
)

# Print dashboard
dashboard.print_dashboard()

# Generate summary
summary = dashboard.generate_risk_summary()
print(summary)

# Export metrics
dashboard.export_metrics_csv("risk_metrics.csv")
dashboard.export_summary_json("risk_summary.json")

# Create interactive dashboard
dashboard.create_interactive_dashboard("risk_dashboard.html")
```

---

## Configuration

All risk parameters are configured via `config/risk.yaml`.

### Key Configuration Sections

#### Position Sizing
```yaml
position_sizing:
  risk_per_trade: 0.01      # 1% per trade
  max_position_size: 0.10   # 10% max
  method: "fixed_risk"      # fixed_risk, kelly, volatility_adjusted
  
  kelly:
    fraction: 0.25          # Use 25% of Kelly
    min_trades_required: 100
```

#### Drawdown Limits
```yaml
account_protection:
  max_drawdown:
    daily: 0.03             # 3% daily
    weekly: 0.05            # 5% weekly
    monthly: 0.10           # 10% monthly
    total: 0.15             # 15% total
```

#### Circuit Breakers
```yaml
  circuit_breakers:
    max_consecutive_losses: 3
    pause_duration_hours: 24
    min_win_rate: 0.30
    min_trades_for_check: 20
    volatility_spike_multiplier: 2.0
```

#### Correlation Management
```yaml
correlation_management:
  max_position_correlation: 0.7
  correlation_period: 20
  max_per_group: 2
```

#### Exposure Limits
```yaml
exposure_limits:
  max_total_exposure: 0.30  # 30%
  max_per_currency: 0.20    # 20%
  max_leverage: 10.0        # 10:1
```

---

## Examples

### Example 1: Full Trading Workflow

```python
# 1. Setup
risk_manager = RiskManager(config, initial_balance=10000.0)

# 2. Strategy generates signal
signal = {
    'pair': 'EUR/USD',
    'side': 'long',
    'entry': 1.1000,
    'stop': 1.0950,
    'target': 1.1100
}

# 3. Risk check
result = risk_manager.check_trade(
    pair=signal['pair'],
    entry_price=signal['entry'],
    stop_loss=signal['stop'],
    signal_type=signal['side'],
    spread=0.5,
    atr=0.0015
)

if result.approved:
    # 4. Open position
    risk_manager.open_position(
        pair=signal['pair'],
        side=signal['side'],
        entry_price=signal['entry'],
        size=result.position_size,
        stop_loss=signal['stop'],
        take_profit=signal['target']
    )
    
    # 5. Monitor position
    while True:
        current_price = get_market_price(signal['pair'])
        risk_manager.update_position(signal['pair'], current_price)
        
        # Check exit conditions
        if current_price <= signal['stop']:
            risk_manager.close_position(signal['pair'], current_price, "stop_loss")
            break
        elif current_price >= signal['target']:
            risk_manager.close_position(signal['pair'], current_price, "take_profit")
            break
    
    # 6. Review metrics
    print(risk_manager.get_summary())
```

### Example 2: Custom Risk Checks

```python
# Custom pre-trade validation
def validate_trade(signal, risk_manager):
    """Custom risk validation logic."""
    
    # Standard risk check
    result = risk_manager.check_trade(
        pair=signal['pair'],
        entry_price=signal['entry'],
        stop_loss=signal['stop'],
        signal_type=signal['side']
    )
    
    if not result.approved:
        return False, result.reason
    
    # Additional custom checks
    
    # 1. Check time of day
    hour = datetime.now().hour
    if hour < 7 or hour > 16:  # Outside London/NY overlap
        return False, "Outside preferred trading hours"
    
    # 2. Check R:R ratio
    risk = abs(signal['entry'] - signal['stop'])
    reward = abs(signal['target'] - signal['entry'])
    rr_ratio = reward / risk
    
    if rr_ratio < 2.0:
        return False, f"R:R ratio {rr_ratio:.1f} < 2.0"
    
    # 3. Check recent performance
    metrics = risk_manager.get_risk_metrics()
    if metrics.get('consecutive_losses', 0) >= 2:
        # Reduce size after 2 losses
        result.position_size *= 0.5
    
    return True, result

# Use custom validation
approved, result = validate_trade(signal, risk_manager)
if approved:
    # Execute trade
    pass
```

### Example 3: Monitoring Dashboard

```python
# Setup dashboard with all components
dashboard = RiskDashboard(
    risk_manager, circuit_breaker, correlation_manager,
    drawdown_monitor, exposure_manager, performance_tracker
)

# Continuous monitoring loop
while trading_active:
    # Clear screen
    os.system('clear')
    
    # Print dashboard
    dashboard.print_dashboard()
    
    # Check for critical alerts
    alerts = dashboard._get_all_alerts()
    critical_alerts = [a for a in alerts if a['level'] == 'critical']
    
    if critical_alerts:
        print("\n🚨 CRITICAL ALERTS:")
        for alert in critical_alerts:
            print(f"  • {alert['message']}")
        
        # Take action
        if circuit_breaker.trading_paused:
            print("\n⏸️  TRADING PAUSED")
            break
    
    # Wait before next update
    time.sleep(10)
```

---

## Testing

Run comprehensive test suite:

```bash
# Run all risk tests
pytest tests/test_risk*.py -v

# Run specific test file
pytest tests/test_risk_manager.py -v

# Run with coverage
pytest tests/test_risk*.py --cov=core --cov-report=html
```

---

## Best Practices

### 1. Always Initialize with Config
```python
# ✅ Good
with open('config/risk.yaml') as f:
    config = yaml.safe_load(f)
risk_manager = RiskManager(config, initial_balance=10000)

# ❌ Bad
risk_manager = RiskManager({}, initial_balance=10000)  # Missing config
```

### 2. Always Check Before Trading
```python
# ✅ Good
result = risk_manager.check_trade(...)
if result.approved:
    risk_manager.open_position(...)

# ❌ Bad
risk_manager.open_position(...)  # No risk check!
```

### 3. Always Update Positions
```python
# ✅ Good
for pair, position in risk_manager.positions.items():
    current_price = get_price(pair)
    risk_manager.update_position(pair, current_price)

# ❌ Bad
# Never updating positions - no MAE/MFE tracking
```

### 4. Always Log Important Events
```python
import logging

logger = logging.getLogger(__name__)

# Log trade approvals
if result.approved:
    logger.info(f"Trade approved: {pair} size={result.position_size}")

# Log circuit breaker trips
if circuit_breaker.trading_paused:
    logger.error(f"Circuit breaker tripped: {circuit_breaker.pause_reason}")
```

### 5. Always Monitor Dashboard
```python
# ✅ Good - Regular monitoring
dashboard.print_dashboard()  # Every hour or after each trade

# ❌ Bad - Set and forget
# No monitoring of risk metrics
```

---

## Troubleshooting

### Common Issues

**Issue: "Trading is paused due to circuit breaker"**
- Check `circuit_breaker.get_status()` for reason
- Review recent trades and metrics
- Wait for auto-resume or manually resume with caution
- Consider entering recovery mode with reduced position sizes

**Issue: "Correlation limit exceeded"**
- Review open positions for correlation
- Close or reduce correlated positions
- Diversify into uncorrelated pairs
- Adjust correlation limits if too strict

**Issue: "Leverage limit exceeded"**
- Reduce position sizes
- Close some open positions
- Increase account balance
- Review leverage calculation in `exposure_manager`

**Issue: Position size is 0**
- Check stop loss distance (must be > 10 pips)
- Verify account balance is sufficient
- Review risk percentage (default 1%)
- Check max position size limit

---

## Performance Optimization

### 1. Use Caching
The risk system includes built-in caching for expensive calculations:
- Metrics cache (60s TTL)
- Correlation matrix cache (5min TTL)

### 2. Batch Updates
```python
# Update multiple positions efficiently
for pair in positions:
    risk_manager.update_position(pair, prices[pair])
```

### 3. Async Processing
For high-frequency systems, consider async updates:
```python
import asyncio

async def update_positions_async():
    tasks = [
        update_position(pair, price)
        for pair, price in prices.items()
    ]
    await asyncio.gather(*tasks)
```

---

## Conclusion

The AxiomFX Risk Management System provides comprehensive, professional-grade risk controls for systematic trading. By following the rules and guidelines in this documentation, you can:

✅ Protect capital systematically  
✅ Size positions optimally  
✅ Monitor risk in real-time  
✅ Prevent catastrophic losses  
✅ Track performance objectively  

**Remember**: Risk management is not optional—it's the foundation of successful trading.

---

**Version**: 1.0.0  
**Last Updated**: 2025-10-26  
**Author**: AxiomFX Risk Team
