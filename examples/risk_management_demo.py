"""
Risk Management System Demo

This script demonstrates the complete risk management system workflow.
"""

import yaml
from datetime import datetime
import time

from core import (
    RiskManager,
    CircuitBreaker,
    CorrelationManager,
    DrawdownMonitor,
    ExposureManager,
    PerformanceTracker,
    RiskDashboard
)


def load_config():
    """Load risk configuration."""
    with open('config/risk.yaml', 'r') as f:
        return yaml.safe_load(f)


def demo_basic_workflow():
    """Demonstrate basic risk management workflow."""
    print("\n" + "=" * 80)
    print(" " * 20 + "BASIC RISK MANAGEMENT WORKFLOW")
    print("=" * 80 + "\n")
    
    # Load configuration
    config = load_config()
    
    # Initialize risk manager
    risk_manager = RiskManager(config, initial_balance=10000.0)
    print(f"✅ Risk Manager initialized with $10,000 balance\n")
    
    # Simulate a trade signal
    signal = {
        'pair': 'EUR/USD',
        'side': 'long',
        'entry': 1.1000,
        'stop': 1.0950,
        'target': 1.1100
    }
    
    print(f"📊 Trade Signal Received:")
    print(f"   Pair: {signal['pair']}")
    print(f"   Side: {signal['side'].upper()}")
    print(f"   Entry: {signal['entry']:.5f}")
    print(f"   Stop: {signal['stop']:.5f}")
    print(f"   Target: {signal['target']:.5f}\n")
    
    # Pre-trade risk check
    print("🔍 Running pre-trade risk checks...")
    result = risk_manager.check_trade(
        pair=signal['pair'],
        entry_price=signal['entry'],
        stop_loss=signal['stop'],
        signal_type=signal['side'],
        spread=0.5,
        atr=0.0015,
        min_stop_distance_pips=10
    )
    
    if result.approved:
        print("✅ Trade APPROVED\n")
        print(f"📏 Position Size: {result.position_size:.2f} units")
        print(f"💰 Risk Amount: ${result.risk_metrics['risk_amount']:.2f}")
        print(f"📊 Risk Percentage: {result.risk_metrics['risk_pct']:.2%}")
        print(f"🔥 Portfolio Heat: {result.risk_metrics['portfolio_heat']:.2%}\n")
        
        if result.warnings:
            print("⚠️  Warnings:")
            for warning in result.warnings:
                print(f"   • {warning}")
            print()
        
        # Open position
        print("📈 Opening position...")
        risk_manager.open_position(
            pair=signal['pair'],
            side=signal['side'],
            entry_price=signal['entry'],
            size=result.position_size,
            stop_loss=signal['stop'],
            take_profit=signal['target']
        )
        print("✅ Position opened\n")
        
        # Simulate price movement
        print("📊 Simulating price movement...")
        prices = [1.1010, 1.1020, 1.1030, 1.1040, 1.1050]
        
        for i, price in enumerate(prices, 1):
            risk_manager.update_position(signal['pair'], price)
            position = risk_manager.positions[signal['pair']]
            print(f"   {i}. Price: {price:.5f} | "
                  f"Unrealized P&L: ${position.unrealized_pnl:+.2f} | "
                  f"MFE: ${position.mfe:.2f}")
            time.sleep(0.2)
        
        print()
        
        # Close position at target
        print("🎯 Target reached! Closing position...")
        risk_manager.close_position(
            pair=signal['pair'],
            exit_price=signal['target'],
            exit_reason="take_profit"
        )
        
        # Get metrics
        metrics = risk_manager.get_risk_metrics()
        print(f"\n✅ Position closed")
        print(f"💰 Final Balance: ${metrics['current_balance']:,.2f}")
        print(f"📈 Total Return: {metrics['total_return_pct']:+.2%}")
        print(f"🎯 Win Rate: {metrics.get('win_rate_pct', 0):.1f}%")
        
    else:
        print(f"❌ Trade REJECTED: {result.reason}\n")


def demo_complete_system():
    """Demonstrate complete risk management system."""
    print("\n" + "=" * 80)
    print(" " * 20 + "COMPLETE RISK MANAGEMENT SYSTEM")
    print("=" * 80 + "\n")
    
    # Load configuration
    config = load_config()
    initial_balance = 10000.0
    
    # Initialize all components
    print("🔧 Initializing all risk components...")
    risk_manager = RiskManager(config, initial_balance=initial_balance)
    circuit_breaker = CircuitBreaker(config)
    correlation_manager = CorrelationManager(config)
    drawdown_monitor = DrawdownMonitor(config, initial_balance=initial_balance)
    exposure_manager = ExposureManager(config)
    exposure_manager.set_account_balance(initial_balance)
    performance_tracker = PerformanceTracker(config, initial_balance=initial_balance)
    
    # Create dashboard
    dashboard = RiskDashboard(
        risk_manager=risk_manager,
        circuit_breaker=circuit_breaker,
        correlation_manager=correlation_manager,
        drawdown_monitor=drawdown_monitor,
        exposure_manager=exposure_manager,
        performance_tracker=performance_tracker
    )
    
    print("✅ All components initialized\n")
    
    # Simulate some trading activity
    print("📊 Simulating trading activity...\n")
    
    trades = [
        {'pair': 'EUR/USD', 'side': 'long', 'entry': 1.1000, 'exit': 1.1050, 'stop': 1.0950},
        {'pair': 'GBP/USD', 'side': 'long', 'entry': 1.3000, 'exit': 1.3060, 'stop': 1.2950},
        {'pair': 'USD/JPY', 'side': 'short', 'entry': 150.00, 'exit': 149.50, 'stop': 150.50},
    ]
    
    for i, trade in enumerate(trades, 1):
        print(f"Trade {i}: {trade['pair']} {trade['side'].upper()}")
        
        # Check trade
        result = risk_manager.check_trade(
            pair=trade['pair'],
            entry_price=trade['entry'],
            stop_loss=trade['stop'],
            signal_type=trade['side'],
            spread=0.5
        )
        
        if result.approved:
            # Open
            risk_manager.open_position(
                pair=trade['pair'],
                side=trade['side'],
                entry_price=trade['entry'],
                size=result.position_size,
                stop_loss=trade['stop']
            )
            
            # Update correlation manager
            correlation_manager.update_price(trade['pair'], trade['entry'])
            
            # Update exposure manager
            exposure_manager.add_position(
                pair=trade['pair'],
                side=trade['side'],
                size=result.position_size,
                entry_price=trade['entry']
            )
            
            # Simulate holding
            time.sleep(0.3)
            
            # Close
            risk_manager.close_position(trade['pair'], trade['exit'], "take_profit")
            
            # Update trackers
            trade_obj = risk_manager.trades[-1]
            performance_tracker.add_trade(
                pair=trade['pair'],
                side=trade['side'],
                entry_price=trade['entry'],
                exit_price=trade['exit'],
                size=result.position_size,
                entry_time=trade_obj.entry_time,
                exit_time=trade_obj.exit_time,
                pnl=trade_obj.pnl,
                r_multiple=trade_obj.r_multiple
            )
            
            drawdown_monitor.update_balance(risk_manager.current_balance)
            
            print(f"  ✅ P&L: ${trade_obj.pnl:+.2f} ({trade_obj.r_multiple:+.2f}R)\n")
        else:
            print(f"  ❌ Rejected: {result.reason}\n")
    
    # Display dashboard
    print("\n" + "=" * 80)
    dashboard.print_dashboard()
    
    # Generate and display summary
    print("\n" + "=" * 80)
    print(dashboard.generate_risk_summary())


def demo_circuit_breaker():
    """Demonstrate circuit breaker functionality."""
    print("\n" + "=" * 80)
    print(" " * 25 + "CIRCUIT BREAKER DEMO")
    print("=" * 80 + "\n")
    
    config = load_config()
    risk_manager = RiskManager(config, initial_balance=10000.0)
    
    print("🔴 Simulating consecutive losing trades...\n")
    
    # Simulate 3 consecutive losing trades
    for i in range(3):
        pair = f"PAIR_{i}"
        print(f"Trade {i+1}: {pair}")
        
        # Open position
        risk_manager.open_position(pair, "long", 1.1000, 1000, 1.0950)
        
        # Close at stop loss
        risk_manager.close_position(pair, 1.0950, "stop_loss")
        
        trade = risk_manager.trades[-1]
        print(f"  ❌ Loss: ${trade.pnl:.2f}\n")
    
    # Check status
    metrics = risk_manager.get_risk_metrics()
    print(f"⚠️  Consecutive Losses: {metrics['consecutive_losses']}")
    print(f"🔴 Risk Status: {metrics['risk_status']}")
    
    if risk_manager.pause_until:
        print(f"⏸️  Trading PAUSED until {risk_manager.pause_until}")
        print("\n💡 Circuit breaker has triggered to protect your account!")
    
    print()


def main():
    """Run all demos."""
    print("\n" + "=" * 80)
    print(" " * 15 + "AXIOMFX RISK MANAGEMENT SYSTEM - DEMO")
    print("=" * 80)
    
    # Run demos
    demo_basic_workflow()
    time.sleep(1)
    
    demo_circuit_breaker()
    time.sleep(1)
    
    demo_complete_system()
    
    print("\n" + "=" * 80)
    print(" " * 25 + "DEMO COMPLETED")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
