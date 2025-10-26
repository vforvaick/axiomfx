# AxiomFX Live Execution Engine

## Overview

The AxiomFX Live Execution Engine provides a robust, production-ready system for executing forex trades with comprehensive safety features, multi-broker support, and advanced execution algorithms.

## Architecture

### Core Components

1. **Connection Manager** (`core/connection_manager.py`)
   - Manages broker connections
   - Auto-reconnection with exponential backoff
   - Health monitoring and latency tracking
   - WebSocket management

2. **Order Manager** (`core/order_manager.py`)
   - Complete order lifecycle management
   - Fill tracking and partial fills
   - Bracket orders (entry + SL + TP)
   - Order expiration and cleanup

3. **Trade Logger** (`core/trade_logger.py`)
   - Audit trail for compliance
   - Performance metrics tracking
   - JSON Lines format for analysis
   - Automatic log rotation

4. **Execution Safety** (`core/execution_safety.py`)
   - Kill switch for emergencies
   - Order size validation
   - Price sanity checks
   - Rate limiting
   - Duplicate detection
   - Fat-finger protection

5. **Paper Trading** (`core/paper_trading.py`)
   - Realistic execution simulation
   - Slippage and spread modeling
   - Commission simulation
   - Performance tracking

6. **Execution Algorithms** (`core/execution_algos.py`)
   - TWAP (Time-Weighted Average Price)
   - VWAP (Volume-Weighted Average Price)
   - Iceberg Orders
   - Sniper (immediate execution)
   - Adaptive algorithm

7. **Execution Monitor** (`core/execution_monitor.py`)
   - Real-time metrics
   - Fill rate tracking
   - Slippage analysis
   - Execution quality scoring
   - Alert system

8. **Complete Executor** (`core/executor_complete.py`)
   - Unified interface
   - Full integration of all components
   - Risk management integration

## Quick Start

### Basic Usage

```python
import asyncio
import yaml
from core.executor_complete import CompleteExecutor
from core.risk_manager import RiskManager

# Load configuration
with open('config/brokers.yaml', 'r') as f:
    config = yaml.safe_load(f)

with open('config/risk.yaml', 'r') as f:
    risk_config = yaml.safe_load(f)

# Initialize risk manager
risk_manager = RiskManager(risk_config)

# Initialize executor (paper trading mode)
executor = CompleteExecutor(
    config=config,
    risk_manager=risk_manager,
    paper_trading=True,
    paper_balance=100000.0
)

# Initialize and start
async def main():
    await executor.initialize()
    
    # Execute a simple market order
    order = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=100000,
        order_type="market"
    )
    
    print(f"Order {order.order_id} status: {order.status.value}")
    print(f"Filled: {order.filled_size} @ {order.avg_fill_price}")
    
    # Get status
    status = executor.get_status()
    print(f"Executor status: {status}")
    
    # Cleanup
    await executor.shutdown()

asyncio.run(main())
```

### Advanced Usage with Execution Algorithms

```python
async def advanced_execution():
    await executor.initialize()
    
    # Large order using TWAP algorithm
    order = await executor.execute_order(
        pair="GBP/USD",
        side="buy",
        size=500000,  # Large order
        order_type="market",
        execution_algo="twap",  # Use TWAP
        duration_minutes=15,    # Spread over 15 minutes
        num_slices=15          # Split into 15 slices
    )
    
    # Medium order using Iceberg
    order = await executor.execute_order(
        pair="USD/JPY",
        side="sell",
        size=300000,
        execution_algo="iceberg",
        visible_size=50000  # Show only 50k at a time
    )
    
    await executor.shutdown()

asyncio.run(advanced_execution())
```

### Bracket Orders

```python
async def bracket_order_example():
    await executor.initialize()
    
    # Entry at 1.1000 with SL at 1.0950 and TP at 1.1100
    order = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=100000,
        order_type="limit",
        price=1.1000,
        stop_loss=1.0950,
        take_profit=1.1100
    )
    
    await executor.shutdown()

asyncio.run(bracket_order_example())
```

## Broker Integration

### Supported Brokers

1. **OANDA** (via CCXT)
   - REST and streaming API
   - Practice and live accounts
   - Competitive spreads

2. **FXCM** (via CCXT)
   - REST API
   - Multiple account types

3. **Interactive Brokers** (via ib_insync)
   - TWS/IB Gateway integration
   - IDEALPRO for forex
   - Advanced order types

### Broker Configuration

Edit `config/brokers.yaml`:

```yaml
# Paper trading
paper_broker:
  name: "oanda_practice"
  enabled: true
  type: "ccxt"
  exchange: "oanda"
  sandbox: true

# Live brokers
live_brokers:
  oanda_live:
    name: "oanda_live"
    enabled: false  # Enable when ready
    type: "ccxt"
    exchange: "oanda"
    sandbox: false
    credentials:
      apiKey: "${OANDA_LIVE_API_KEY}"
      account: "${OANDA_LIVE_ACCOUNT_ID}"
    safety_checks:
      require_confirmation: true
      max_order_size_usd: 10000
```

### Switching to Live Trading

```python
# Live trading mode (use with caution!)
executor = CompleteExecutor(
    config=config,
    risk_manager=risk_manager,
    paper_trading=False  # LIVE MODE
)

# Enable live broker in config
# Set environment variables for credentials
# Start with small orders to test
```

## Safety Features

### Kill Switch

Emergency stop for all trading:

```python
# Activate kill switch
executor.activate_kill_switch("Market anomaly detected")

# All orders will be rejected until reactivated
# Deactivate when safe
executor.deactivate_kill_switch()
```

### Manual Approval Mode

Require manual confirmation for all orders:

```python
executor.safety.set_manual_mode(True)

# All orders now require confirmation
order = await executor.execute_order(...)  # Will be pending

# Manually confirm
confirmation_id = order.metadata.get("confirmation_id")
executor.safety.confirm_order(confirmation_id)
```

### Position Management

```python
# Close specific position
await executor.close_position("EUR/USD")

# Close all positions
await executor.close_all_positions()

# Cancel specific order
await executor.cancel_order(order_id)
```

## Monitoring and Metrics

### Real-time Monitoring

```python
# Get execution summary
summary = executor.monitor.get_summary()
print(f"Fill rate: {summary['fill_rate']*100:.1f}%")
print(f"Avg latency: {summary['avg_latency_ms']:.0f}ms")
print(f"Quality score: {summary['execution_quality_score']:.1f}/100")

# Get broker-specific metrics
broker_metrics = executor.monitor.get_broker_metrics("oanda_live")
print(f"Broker fill rate: {broker_metrics['fill_rate']*100:.1f}%")

# Get recent alerts
alerts = executor.monitor.get_recent_alerts(limit=10)
for alert in alerts:
    print(f"[{alert.severity}] {alert.message}")
```

### Register Alert Callbacks

```python
async def alert_handler(alert):
    if alert.severity == "critical":
        # Send notification (email, SMS, etc.)
        print(f"CRITICAL ALERT: {alert.message}")
        # Consider activating kill switch
        executor.activate_kill_switch("Critical alert")

executor.monitor.register_alert_callback(alert_handler)
```

## Performance Tracking

### Paper Trading Performance

```python
if executor.is_paper_trading:
    stats = executor.paper_trading.get_performance_stats()
    
    print(f"Initial Balance: ${stats['initial_balance']:,.2f}")
    print(f"Current Balance: ${stats['current_balance']:,.2f}")
    print(f"Total P&L: ${stats['total_pnl']:,.2f}")
    print(f"Return: {stats['total_return_pct']:.2f}%")
    print(f"Win Rate: {stats['win_rate']*100:.1f}%")
    print(f"Profit Factor: {stats['profit_factor']:.2f}")
```

### Export Trade History

```python
# Export to CSV
executor.order_manager.export_orders_to_csv("orders_history.csv")
executor.trade_logger.export_to_csv("trade_events.csv")
```

## Execution Algorithms

### TWAP (Time-Weighted Average Price)

Best for: Large orders, avoiding market impact

```python
order = await executor.execute_order(
    pair="EUR/USD",
    side="buy",
    size=1000000,
    execution_algo="twap",
    duration_minutes=30,  # Spread over 30 minutes
    num_slices=30        # 30 equal slices
)
```

### VWAP (Volume-Weighted Average Price)

Best for: Following market volume patterns

```python
order = await executor.execute_order(
    pair="GBP/USD",
    side="sell",
    size=500000,
    execution_algo="vwap",
    duration_minutes=20,
    volume_profile=[1.2, 1.1, 1.0, 0.8, 0.7, ...]  # Optional
)
```

### Iceberg Orders

Best for: Hiding true order size

```python
order = await executor.execute_order(
    pair="USD/JPY",
    side="buy",
    size=800000,
    execution_algo="iceberg",
    visible_size=100000  # Show only 100k at a time
)
```

### Sniper

Best for: Immediate execution, small orders

```python
order = await executor.execute_order(
    pair="AUD/USD",
    side="buy",
    size=50000,
    execution_algo="sniper"  # Immediate execution
)
```

### Adaptive

Automatically selects best algorithm based on size and urgency:

```python
order = await executor.execute_order(
    pair="EUR/USD",
    side="buy",
    size=250000,
    execution_algo="adaptive",
    urgency="normal"  # 'low', 'normal', 'high'
)
```

## Error Handling

### Common Issues

#### Connection Errors

```python
try:
    order = await executor.execute_order(...)
except RuntimeError as e:
    if "not running" in str(e):
        # Executor not initialized
        await executor.initialize()
    elif "not connected" in str(e):
        # Broker connection issue
        # Check connection status
        status = executor.connection_manager.get_status_summary()
        print(f"Connection status: {status}")
```

#### Order Rejections

```python
order = await executor.execute_order(...)

if order.status == OrderStatus.REJECTED:
    print(f"Order rejected: {order.reject_reason}")
    
    # Check safety status
    safety_status = executor.safety.get_status()
    if safety_status["kill_switch_active"]:
        print("Kill switch is active!")
    
    # Check risk limits
    limits = executor.safety.get_limits()
    print(f"Max order size: ${limits['max_order_size_usd']}")
```

## Best Practices

### 1. Always Start with Paper Trading

```python
# Test your strategy in paper trading first
executor = CompleteExecutor(
    config=config,
    paper_trading=True,  # Safe mode
    paper_balance=100000.0
)

# Run for weeks/months before going live
# Verify execution quality, slippage, etc.
```

### 2. Use Safety Limits

```python
# Configure appropriate limits
executor.safety.max_order_size_usd = 5000
executor.safety.max_daily_loss_usd = 2000
executor.safety.max_daily_trades = 50
```

### 3. Monitor Execution Quality

```python
# Regularly check metrics
metrics = executor.monitor.get_summary()

if metrics['execution_quality_score'] < 70:
    print("WARNING: Low execution quality!")
    # Investigate slippage, latency, fill rate

if metrics['avg_slippage_pips'] > 2.0:
    print("WARNING: High slippage!")
    # Consider using limit orders or execution algos
```

### 4. Handle Alerts Promptly

```python
async def alert_handler(alert):
    # Log to monitoring system
    logger.warning(f"Execution alert: {alert.message}")
    
    # Take action for critical alerts
    if alert.severity == "critical":
        executor.activate_kill_switch("Critical alert")
        # Notify team
        send_notification(f"CRITICAL: {alert.message}")

executor.monitor.register_alert_callback(alert_handler)
```

### 5. Regular Reconciliation

```python
# Periodically reconcile positions with broker
async def reconcile():
    local_positions = executor._get_current_positions()
    broker_positions = await fetch_broker_positions()
    
    for pair, local_pos in local_positions.items():
        broker_pos = broker_positions.get(pair, {"size": 0})
        
        if abs(local_pos["size"] - broker_pos["size"]) > 0.01:
            print(f"Position mismatch on {pair}!")
            print(f"Local: {local_pos['size']}, Broker: {broker_pos['size']}")
            # Investigate and fix

# Run daily
```

### 6. Graceful Shutdown

```python
import signal

async def shutdown_handler(sig, frame):
    print("Shutting down gracefully...")
    
    # Close all positions
    await executor.close_all_positions()
    
    # Wait for pending orders
    await asyncio.sleep(5)
    
    # Shutdown
    await executor.shutdown()
    
    exit(0)

signal.signal(signal.SIGINT, shutdown_handler)
signal.signal(signal.SIGTERM, shutdown_handler)
```

## Testing

Run the test suite:

```bash
# Run all execution tests
pytest tests/test_execution_engine.py -v

# Run specific test
pytest tests/test_execution_engine.py::TestOrderManager::test_create_order -v

# With coverage
pytest tests/test_execution_engine.py --cov=core --cov-report=html
```

## Troubleshooting

### Issue: Orders Getting Rejected

**Check:**
1. Safety limits (order size, daily limits)
2. Kill switch status
3. Broker connection
4. Risk manager limits
5. Account balance

```python
# Debug safety checks
safety_check = executor.safety.check_order(...)
print(f"Safety check: {safety_check.passed}")
print(f"Reason: {safety_check.reason}")
print(f"Warnings: {safety_check.warnings}")

# Debug risk checks
risk_check = executor.risk_manager.check_trade(...)
print(f"Risk approved: {risk_check.approved}")
print(f"Position size: {risk_check.position_size}")
```

### Issue: High Slippage

**Solutions:**
1. Use limit orders instead of market orders
2. Use execution algorithms (TWAP, VWAP)
3. Trade during liquid hours
4. Reduce order size

```python
# Check slippage stats
summary = executor.monitor.get_summary()
if summary['avg_slippage_pips'] > 2.0:
    # Switch to limit orders or algorithms
    order = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=100000,
        order_type="limit",
        price=current_price - 0.0001  # 1 pip below market
    )
```

### Issue: Connection Drops

**Solutions:**
1. Check internet connection
2. Verify API credentials
3. Check broker server status
4. Review connection logs

```python
# Check connection status
status = executor.connection_manager.get_status_summary()
print(f"Connected brokers: {status['connected']}")
print(f"Connection issues: {status['error']}")

# Check specific broker
metrics = executor.connection_manager.get_connection_metrics("oanda_live")
print(f"Latency: {metrics.average_latency_ms:.0f}ms")
print(f"Reconnects: {metrics.total_reconnects}")
```

## Production Checklist

Before going live:

- [ ] Thoroughly tested in paper trading mode (minimum 1 month)
- [ ] Verified all safety limits are appropriate
- [ ] Configured proper risk management parameters
- [ ] Set up monitoring and alerts
- [ ] Tested kill switch functionality
- [ ] Verified broker API credentials
- [ ] Set up log rotation and storage
- [ ] Created backup and recovery procedures
- [ ] Documented emergency procedures
- [ ] Set up 24/7 monitoring (if needed)
- [ ] Started with minimum position sizes
- [ ] Configured proper order size limits
- [ ] Tested connection failure handling
- [ ] Verified reconciliation procedures
- [ ] Set up notification system (email/SMS)

## Support

For issues or questions:
1. Check this documentation
2. Review test cases for examples
3. Check logs in `logs/audit/` and `logs/performance/`
4. Review configuration in `config/brokers.yaml`

## License

Copyright © 2024 AxiomFX. All rights reserved.
