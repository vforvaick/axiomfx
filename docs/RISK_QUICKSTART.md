# Risk Management System - Quick Start Guide

Get started with the AxiomFX Risk Management System in 5 minutes.

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Verify installation
python -c "from core import RiskManager; print('✅ Risk system ready')"
```

## Basic Usage

### 1. Initialize Risk Manager

```python
import yaml
from core import RiskManager

# Load configuration
with open('config/risk.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Create risk manager with $10,000 starting balance
risk_manager = RiskManager(config, initial_balance=10000.0)
```

### 2. Check if Trade is Approved

```python
# Your trading strategy generates a signal
signal = {
    'pair': 'EUR/USD',
    'entry': 1.1000,
    'stop': 1.0950,
    'side': 'long'
}

# Run pre-trade risk check
result = risk_manager.check_trade(
    pair=signal['pair'],
    entry_price=signal['entry'],
    stop_loss=signal['stop'],
    signal_type=signal['side'],
    spread=0.5,  # Current spread in pips
    atr=0.0015   # Current ATR (optional)
)

if result.approved:
    print(f"✅ Trade approved! Size: {result.position_size:.2f} units")
else:
    print(f"❌ Trade rejected: {result.reason}")
```

### 3. Open Position

```python
if result.approved:
    risk_manager.open_position(
        pair=signal['pair'],
        side=signal['side'],
        entry_price=signal['entry'],
        size=result.position_size,
        stop_loss=signal['stop']
    )
    print("✅ Position opened")
```

### 4. Update Position (Track MAE/MFE)

```python
# In your trading loop
current_price = get_market_price(signal['pair'])

risk_manager.update_position(signal['pair'], current_price)

position = risk_manager.positions[signal['pair']]
print(f"Unrealized P&L: ${position.unrealized_pnl:+.2f}")
```

### 5. Close Position

```python
# When exit condition is met
exit_price = 1.1050

risk_manager.close_position(
    pair=signal['pair'],
    exit_price=exit_price,
    exit_reason="take_profit"
)

print("✅ Position closed")
```

### 6. View Metrics

```python
# Get comprehensive risk metrics
metrics = risk_manager.get_risk_metrics()

print(f"Balance: ${metrics['current_balance']:,.2f}")
print(f"Return: {metrics['total_return_pct']:+.2%}")
print(f"Win Rate: {metrics.get('win_rate_pct', 0):.1f}%")
print(f"Sharpe: {metrics.get('sharpe_ratio', 0):.2f}")

# Or print formatted summary
print(risk_manager.get_summary())
```

## Complete System Setup

For full risk management with dashboard:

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
    risk_manager, circuit_breaker, correlation_manager,
    drawdown_monitor, exposure_manager, performance_tracker
)

# Display dashboard
dashboard.print_dashboard()
```

## Run Demo

```bash
# Run the demo script
python examples/risk_management_demo.py
```

This will demonstrate:
- Basic trade workflow
- Circuit breaker functionality
- Complete system with dashboard

## Configuration

Edit `config/risk.yaml` to customize:

```yaml
# Key settings
position_sizing:
  risk_per_trade: 0.01      # 1% risk per trade
  max_position_size: 0.10   # 10% max position

account_protection:
  max_drawdown:
    daily: 0.03             # 3% daily limit
    total: 0.15             # 15% total limit

exposure_limits:
  max_total_exposure: 0.30  # 30% max exposure
  max_leverage: 10.0        # 10:1 max leverage
```

## Risk Rules

### Never Do
- ❌ Risk more than 1% per trade
- ❌ Trade when circuit breaker is active
- ❌ Exceed 10:1 leverage
- ❌ Ignore correlation limits

### Always Do
- ✅ Check trade approval before opening
- ✅ Set stop loss before entry
- ✅ Update positions regularly
- ✅ Monitor the dashboard
- ✅ Review metrics daily

## Testing

```bash
# Run tests
pytest tests/test_risk*.py -v

# Run specific test
pytest tests/test_risk_manager.py::TestRiskManager::test_check_trade_approved -v
```

## Common Issues

### "Trading is paused"
**Cause**: Circuit breaker triggered (e.g., 3 consecutive losses)  
**Solution**: Wait for auto-resume or manually resume after analysis

### "Position size too small"
**Cause**: Stop loss too close to entry (< 10 pips)  
**Solution**: Increase stop distance or adjust entry price

### "Correlation limit exceeded"
**Cause**: Too many correlated positions open  
**Solution**: Close correlated positions or wait for different signal

### "Leverage limit exceeded"
**Cause**: Total position value > 10x account balance  
**Solution**: Reduce position sizes or close some positions

## Next Steps

1. **Read Full Documentation**: `docs/RISK_MANAGEMENT.md`
2. **Review Configuration**: `config/risk.yaml`
3. **Run Tests**: Verify everything works
4. **Integrate**: Connect with your trading strategy
5. **Monitor**: Use dashboard for real-time monitoring

## Support

- **Documentation**: See `docs/RISK_MANAGEMENT.md`
- **Examples**: See `examples/risk_management_demo.py`
- **Tests**: See `tests/test_risk*.py`

---

**Ready to trade safely!** 🚀

The risk management system will protect your capital while you focus on finding good trades.
