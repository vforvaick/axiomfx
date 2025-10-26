"""
AxiomFX Execution Engine - Complete Usage Example

This example demonstrates how to use the complete execution engine
with all features including paper trading, safety checks, and monitoring.
"""

import asyncio
import yaml
from pathlib import Path
from loguru import logger

# Import execution engine components
from core.executor_complete import CompleteExecutor
from core.risk_manager import RiskManager


async def basic_execution_example():
    """
    Basic execution example with paper trading.
    """
    logger.info("=" * 60)
    logger.info("Basic Execution Example")
    logger.info("=" * 60)
    
    # Load configuration
    config_path = Path(__file__).parent.parent / "config" / "brokers.yaml"
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    # Load risk configuration
    risk_config_path = Path(__file__).parent.parent / "config" / "risk.yaml"
    try:
        with open(risk_config_path, 'r') as f:
            risk_config = yaml.safe_load(f)
        risk_manager = RiskManager(risk_config)
    except FileNotFoundError:
        logger.warning("Risk config not found, proceeding without risk manager")
        risk_manager = None
    
    # Initialize executor in paper trading mode
    executor = CompleteExecutor(
        config=config,
        risk_manager=risk_manager,
        paper_trading=True,
        paper_balance=100000.0
    )
    
    # Initialize
    await executor.initialize()
    
    # Set market data for paper trading
    if executor.is_paper_trading:
        executor.paper_trading.set_market_data("EUR/USD", bid=1.0999, ask=1.1001)
        executor.paper_trading.set_market_data("GBP/USD", bid=1.2699, ask=1.2701)
        executor.paper_trading.set_market_data("USD/JPY", bid=149.99, ask=150.01)
    
    # Execute a simple market order
    logger.info("\n1. Executing simple market order...")
    order1 = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=100000,
        order_type="market"
    )
    
    logger.info(f"Order {order1.order_id}: {order1.status.value}")
    if order1.filled_size > 0:
        logger.info(f"Filled: {order1.filled_size} @ {order1.avg_fill_price:.5f}")
        logger.info(f"Commission: ${order1.commission_paid:.2f}")
    
    # Execute limit order
    logger.info("\n2. Executing limit order...")
    order2 = await executor.execute_order(
        pair="GBP/USD",
        side="buy",
        size=50000,
        order_type="limit",
        price=1.2700,
        stop_loss=1.2650,
        take_profit=1.2800
    )
    
    logger.info(f"Order {order2.order_id}: {order2.status.value}")
    
    # Check account status
    logger.info("\n3. Account Status:")
    if executor.is_paper_trading:
        balance = executor.paper_trading.get_account_balance()
        logger.info(f"Balance: ${balance['balance']:,.2f}")
        logger.info(f"Equity: ${balance['equity']:,.2f}")
        logger.info(f"Unrealized P&L: ${balance['unrealized_pnl']:,.2f}")
    
    # Check positions
    logger.info("\n4. Open Positions:")
    positions = executor._get_current_positions()
    for pair, position in positions.items():
        logger.info(f"{pair}: Size={position['size']}, Avg Price={position['avg_price']:.5f}")
    
    # Close position
    logger.info("\n5. Closing position...")
    if "EUR/USD" in positions:
        close_order = await executor.close_position("EUR/USD")
        if close_order:
            logger.info(f"Position closed: {close_order.order_id}")
    
    # Get execution metrics
    logger.info("\n6. Execution Metrics:")
    summary = executor.monitor.get_summary()
    logger.info(f"Total orders: {summary['total_orders']}")
    logger.info(f"Fill rate: {summary['fill_rate']*100:.1f}%")
    logger.info(f"Execution quality: {summary['execution_quality_score']:.1f}/100")
    
    # Shutdown
    await executor.shutdown()
    logger.info("\nBasic example completed!")


async def execution_algorithm_example():
    """
    Example using execution algorithms for large orders.
    """
    logger.info("=" * 60)
    logger.info("Execution Algorithm Example")
    logger.info("=" * 60)
    
    # Load configuration
    config_path = Path(__file__).parent.parent / "config" / "brokers.yaml"
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    # Initialize executor
    executor = CompleteExecutor(
        config=config,
        risk_manager=None,
        paper_trading=True,
        paper_balance=100000.0
    )
    
    await executor.initialize()
    
    # Set market data
    if executor.is_paper_trading:
        executor.paper_trading.set_market_data("EUR/USD", bid=1.0999, ask=1.1001)
        executor.paper_trading.set_market_data("GBP/USD", bid=1.2699, ask=1.2701)
    
    # Example 1: TWAP for large order
    logger.info("\n1. TWAP Execution (Time-Weighted Average Price)...")
    order1 = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=500000,  # Large order
        execution_algo="twap",
        duration_minutes=2,  # Spread over 2 minutes (short for demo)
        num_slices=6
    )
    
    logger.info(f"TWAP Order completed: {order1.status.value}")
    
    # Example 2: Iceberg order
    logger.info("\n2. Iceberg Order (Hidden Size)...")
    order2 = await executor.execute_order(
        pair="GBP/USD",
        side="buy",
        size=300000,
        execution_algo="iceberg",
        visible_size=50000  # Show only 50k at a time
    )
    
    logger.info(f"Iceberg Order completed: {order2.status.value}")
    
    # Example 3: Sniper (immediate execution)
    logger.info("\n3. Sniper Execution (Immediate)...")
    order3 = await executor.execute_order(
        pair="EUR/USD",
        side="sell",
        size=100000,
        execution_algo="sniper"
    )
    
    logger.info(f"Sniper Order completed: {order3.status.value}")
    
    # Performance stats
    if executor.is_paper_trading:
        logger.info("\n4. Performance Statistics:")
        stats = executor.paper_trading.get_performance_stats()
        logger.info(f"Total trades: {stats['total_trades']}")
        logger.info(f"Total P&L: ${stats['total_pnl']:,.2f}")
        logger.info(f"Win rate: {stats['win_rate']*100:.1f}%")
    
    # Cleanup
    await executor.shutdown()
    logger.info("\nAlgorithm example completed!")


async def safety_features_example():
    """
    Example demonstrating safety features.
    """
    logger.info("=" * 60)
    logger.info("Safety Features Example")
    logger.info("=" * 60)
    
    # Load configuration
    config_path = Path(__file__).parent.parent / "config" / "brokers.yaml"
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    # Initialize executor
    executor = CompleteExecutor(
        config=config,
        paper_trading=True,
        paper_balance=100000.0
    )
    
    await executor.initialize()
    
    if executor.is_paper_trading:
        executor.paper_trading.set_market_data("EUR/USD", bid=1.0999, ask=1.1001)
    
    # Example 1: Order size limit
    logger.info("\n1. Testing order size limit...")
    executor.safety.max_order_size_usd = 5000
    
    # This should pass
    order1 = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=4000,
        order_type="market"
    )
    logger.info(f"Small order: {order1.status.value}")
    
    # This should be rejected
    order2 = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=10000,  # Too large
        order_type="market"
    )
    logger.info(f"Large order: {order2.status.value} - {order2.reject_reason}")
    
    # Example 2: Kill switch
    logger.info("\n2. Testing kill switch...")
    executor.activate_kill_switch("Emergency test")
    
    order3 = await executor.execute_order(
        pair="EUR/USD",
        side="buy",
        size=1000,
        order_type="market"
    )
    logger.info(f"Order with kill switch: {order3.status.value} - {order3.reject_reason}")
    
    # Deactivate kill switch
    executor.deactivate_kill_switch()
    logger.info("Kill switch deactivated")
    
    # Example 3: Rate limiting
    logger.info("\n3. Testing rate limiting...")
    executor.safety.max_orders_per_minute = 3
    
    for i in range(5):
        order = await executor.execute_order(
            pair="EUR/USD",
            side="buy",
            size=1000,
            order_type="market"
        )
        logger.info(f"Order {i+1}: {order.status.value}")
        if order.status.value == "rejected":
            logger.info(f"Rejection reason: {order.reject_reason}")
    
    # Safety status
    logger.info("\n4. Safety Status:")
    status = executor.safety.get_status()
    logger.info(f"Status: {status['status']}")
    logger.info(f"Daily trades: {status['daily_trades']}")
    logger.info(f"Daily P&L: ${status['daily_pnl']:.2f}")
    
    # Cleanup
    await executor.shutdown()
    logger.info("\nSafety example completed!")


async def monitoring_example():
    """
    Example demonstrating monitoring and alerts.
    """
    logger.info("=" * 60)
    logger.info("Monitoring Example")
    logger.info("=" * 60)
    
    # Load configuration
    config_path = Path(__file__).parent.parent / "config" / "brokers.yaml"
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    # Initialize executor
    executor = CompleteExecutor(
        config=config,
        paper_trading=True,
        paper_balance=100000.0
    )
    
    # Register alert callback
    async def alert_callback(alert):
        logger.warning(f"[ALERT] {alert.severity.upper()}: {alert.message}")
    
    executor.monitor.register_alert_callback(alert_callback)
    
    await executor.initialize()
    
    if executor.is_paper_trading:
        executor.paper_trading.set_market_data("EUR/USD", bid=1.0999, ask=1.1001)
    
    # Execute some orders
    logger.info("\n1. Executing orders...")
    for i in range(10):
        order = await executor.execute_order(
            pair="EUR/USD",
            side="buy" if i % 2 == 0 else "sell",
            size=100000,
            order_type="market"
        )
        await asyncio.sleep(0.1)  # Small delay
    
    # Get monitoring summary
    logger.info("\n2. Monitoring Summary:")
    summary = executor.monitor.get_summary()
    logger.info(f"Total orders: {summary['total_orders']}")
    logger.info(f"Filled orders: {summary['filled_orders']}")
    logger.info(f"Fill rate: {summary['fill_rate']*100:.1f}%")
    logger.info(f"Avg latency: {summary['avg_latency_ms']:.0f}ms")
    logger.info(f"Quality score: {summary['execution_quality_score']:.1f}/100")
    
    # Get broker metrics
    logger.info("\n3. Broker Metrics:")
    broker_metrics = executor.monitor.get_broker_metrics("paper_broker")
    logger.info(f"Broker: {broker_metrics['broker']}")
    logger.info(f"Fill rate: {broker_metrics['fill_rate']*100:.1f}%")
    logger.info(f"Avg latency: {broker_metrics['avg_latency_ms']:.0f}ms")
    
    # Get recent alerts
    logger.info("\n4. Recent Alerts:")
    alerts = executor.monitor.get_recent_alerts(limit=5)
    if alerts:
        for alert in alerts:
            logger.info(f"[{alert.severity}] {alert.message}")
    else:
        logger.info("No alerts")
    
    # Cleanup
    await executor.shutdown()
    logger.info("\nMonitoring example completed!")


async def main():
    """Run all examples."""
    logger.info("AxiomFX Execution Engine - Usage Examples")
    logger.info("=" * 60)
    
    try:
        # Run each example
        await basic_execution_example()
        await asyncio.sleep(2)
        
        await execution_algorithm_example()
        await asyncio.sleep(2)
        
        await safety_features_example()
        await asyncio.sleep(2)
        
        await monitoring_example()
        
        logger.info("\n" + "=" * 60)
        logger.info("All examples completed successfully!")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"Error running examples: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    # Configure logging
    logger.add(
        "logs/examples.log",
        rotation="1 day",
        retention="7 days",
        level="INFO"
    )
    
    # Run examples
    asyncio.run(main())
