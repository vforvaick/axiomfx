"""
Tests for Execution Engine Components.
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch

from core.order_manager import OrderManager, Order, OrderType, OrderStatus
from core.execution_safety import ExecutionSafety, SafetyStatus
from core.paper_trading import PaperTrading
from core.execution_algos import TWAPAlgorithm, SniperAlgorithm, ExecutionAlgoManager
from core.trade_logger import TradeLogger
from core.execution_monitor import ExecutionMonitor


@pytest.fixture
def config():
    """Basic configuration for tests."""
    return {
        "execution": {
            "market_orders": {
                "max_slippage_pips": 2.0,
                "timeout_seconds": 10
            },
            "limit_orders": {
                "cancel_after_seconds": 300
            }
        },
        "logging": {
            "log_orders": True,
            "log_fills": True,
            "audit_trail": {
                "enabled": False  # Disable for tests
            },
            "performance_logging": {
                "enabled": False
            }
        },
        "broker_selection": {
            "primary": "paper_broker"
        }
    }


class TestOrderManager:
    """Test OrderManager functionality."""
    
    def test_create_order(self, config):
        """Test order creation."""
        manager = OrderManager(config)
        
        order = manager.create_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            order_type=OrderType.MARKET,
            size=100000
        )
        
        assert order.broker == "test_broker"
        assert order.pair == "EUR/USD"
        assert order.side == "buy"
        assert order.size == 100000
        assert order.status == OrderStatus.PENDING
    
    @pytest.mark.asyncio
    async def test_order_lifecycle(self, config):
        """Test complete order lifecycle."""
        manager = OrderManager(config)
        
        # Create order
        order = manager.create_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            order_type=OrderType.MARKET,
            size=100000
        )
        
        # Submit order
        await manager.submit_order(order.order_id)
        assert order.status == OrderStatus.SUBMITTED
        
        # Accept order
        await manager.mark_accepted(order.order_id)
        assert order.status == OrderStatus.ACCEPTED
        
        # Add fill
        await manager.add_fill(
            order_id=order.order_id,
            fill_size=100000,
            fill_price=1.1000,
            commission=5.0
        )
        
        assert order.status == OrderStatus.FILLED
        assert order.filled_size == 100000
        assert order.avg_fill_price == 1.1000
        assert order.commission_paid == 5.0
    
    @pytest.mark.asyncio
    async def test_partial_fill(self, config):
        """Test partial fill handling."""
        manager = OrderManager(config)
        
        order = manager.create_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            order_type=OrderType.LIMIT,
            size=100000,
            price=1.1000
        )
        
        await manager.submit_order(order.order_id)
        
        # First partial fill
        await manager.add_fill(
            order_id=order.order_id,
            fill_size=50000,
            fill_price=1.1000
        )
        
        assert order.status == OrderStatus.PARTIALLY_FILLED
        assert order.filled_size == 50000
        assert order.remaining_size == 50000
        
        # Second fill completes order
        await manager.add_fill(
            order_id=order.order_id,
            fill_size=50000,
            fill_price=1.1005
        )
        
        assert order.status == OrderStatus.FILLED
        assert order.filled_size == 100000
        assert order.remaining_size == 0
        assert order.avg_fill_price == 1.10025  # Average of two fills
    
    def test_bracket_order(self, config):
        """Test bracket order creation."""
        manager = OrderManager(config)
        
        entry, sl, tp = manager.create_bracket_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=100000,
            entry_price=1.1000,
            stop_loss=1.0950,
            take_profit=1.1100
        )
        
        assert entry.order_type == OrderType.LIMIT
        assert entry.price == 1.1000
        assert len(entry.child_order_ids) == 2
        
        assert sl.order_type == OrderType.STOP
        assert sl.stop_price == 1.0950
        assert sl.parent_order_id == entry.order_id
        
        assert tp.order_type == OrderType.LIMIT
        assert tp.price == 1.1100
        assert tp.parent_order_id == entry.order_id


class TestExecutionSafety:
    """Test Execution Safety Layer."""
    
    def test_safety_initialization(self, config):
        """Test safety layer initialization."""
        safety = ExecutionSafety(config)
        
        assert safety.status == SafetyStatus.ACTIVE
        assert safety.max_order_size_usd > 0
    
    def test_order_size_limit(self, config):
        """Test order size validation."""
        safety = ExecutionSafety(config)
        safety.max_order_size_usd = 10000
        
        # Valid order
        check = safety.check_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=5000,
            price=1.1000,
            market_price=1.1000,
            current_positions={},
            account_balance=100000
        )
        
        assert check.passed
        
        # Oversized order
        check = safety.check_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=20000,  # 20k @ 1.1 = 22k USD
            price=1.1000,
            market_price=1.1000,
            current_positions={},
            account_balance=100000
        )
        
        assert not check.passed
        assert "exceeds max" in check.reason.lower()
    
    def test_price_sanity_check(self, config):
        """Test price sanity checking."""
        safety = ExecutionSafety(config)
        
        # Normal price
        check = safety.check_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=1000,
            price=1.1000,
            market_price=1.1000,
            current_positions={},
            account_balance=100000
        )
        
        assert check.passed
        
        # Price too far from market
        check = safety.check_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=1000,
            price=1.2000,  # 10% above market
            market_price=1.1000,
            current_positions={},
            account_balance=100000
        )
        
        assert not check.passed
    
    def test_rate_limiting(self, config):
        """Test rate limiting."""
        safety = ExecutionSafety(config)
        safety.max_orders_per_minute = 5
        
        # Submit orders up to limit
        for i in range(5):
            check = safety.check_order(
                broker="test_broker",
                pair="EUR/USD",
                side="buy",
                size=1000,
                price=1.1000,
                market_price=1.1000,
                current_positions={},
                account_balance=100000
            )
            assert check.passed
        
        # Next order should be rate limited
        check = safety.check_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=1000,
            price=1.1000,
            market_price=1.1000,
            current_positions={},
            account_balance=100000
        )
        
        assert not check.passed
        assert "rate limit" in check.reason.lower()
    
    def test_kill_switch(self, config):
        """Test kill switch functionality."""
        safety = ExecutionSafety(config)
        
        # Activate kill switch
        safety.activate_kill_switch("Test emergency")
        
        assert safety.status == SafetyStatus.KILL_SWITCH
        
        # All orders should be rejected
        check = safety.check_order(
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=1000,
            price=1.1000,
            market_price=1.1000,
            current_positions={},
            account_balance=100000
        )
        
        assert not check.passed
        assert "kill switch" in check.reason.lower()
        
        # Deactivate
        safety.deactivate_kill_switch()
        assert safety.status == SafetyStatus.ACTIVE


class TestPaperTrading:
    """Test Paper Trading Simulator."""
    
    def test_paper_trading_initialization(self, config):
        """Test paper trading initialization."""
        paper = PaperTrading(config, initial_balance=100000)
        
        assert paper.account.balance == 100000
        assert paper.account.equity == 100000
    
    @pytest.mark.asyncio
    async def test_execute_market_order(self, config):
        """Test market order execution."""
        paper = PaperTrading(config, initial_balance=100000)
        
        # Set market data
        paper.set_market_data("EUR/USD", bid=1.0999, ask=1.1001)
        
        # Execute buy order
        result = await paper.execute_order(
            pair="EUR/USD",
            side="buy",
            order_type="market",
            size=100000
        )
        
        assert result["status"] == "filled"
        assert result["filled_size"] == 100000
        assert result["price"] > 1.1001  # Should include slippage
        
        # Check position
        positions = paper.get_positions()
        assert "EUR/USD" in positions
        assert positions["EUR/USD"]["size"] == 100000
    
    @pytest.mark.asyncio
    async def test_close_position(self, config):
        """Test closing a position."""
        paper = PaperTrading(config, initial_balance=100000)
        
        paper.set_market_data("EUR/USD", bid=1.0999, ask=1.1001)
        
        # Open position
        await paper.execute_order(
            pair="EUR/USD",
            side="buy",
            order_type="market",
            size=100000
        )
        
        # Update market price (simulating profit)
        paper.set_market_data("EUR/USD", bid=1.1049, ask=1.1051)
        
        # Close position
        trade = paper.close_position("EUR/USD")
        
        assert trade is not None
        assert trade["pnl"] > 0  # Should have profit
        
        # Position should be closed
        positions = paper.get_positions()
        assert len(positions) == 0
    
    def test_performance_stats(self, config):
        """Test performance statistics."""
        paper = PaperTrading(config, initial_balance=100000)
        
        # Simulate some trades
        paper.account.closed_trades = [
            {"pnl": 500, "size": 100000},
            {"pnl": -200, "size": 100000},
            {"pnl": 300, "size": 100000},
        ]
        paper.winning_trades = 2
        paper.losing_trades = 1
        paper.total_trades = 3
        
        stats = paper.get_performance_stats()
        
        assert stats["total_trades"] == 3
        assert stats["winning_trades"] == 2
        assert stats["losing_trades"] == 1
        assert stats["win_rate"] == 2/3
        assert stats["total_pnl"] == 600


class TestExecutionAlgorithms:
    """Test Execution Algorithms."""
    
    @pytest.mark.asyncio
    async def test_sniper_algorithm(self, config):
        """Test Sniper execution algorithm."""
        algo = SniperAlgorithm(config)
        
        # Mock executor
        executor = Mock()
        executor.execute_order = AsyncMock(return_value=Mock(
            status=Mock(value="filled"),
            filled_size=100000,
            filled_price=1.1000
        ))
        
        result = await algo.execute(
            pair="EUR/USD",
            side="buy",
            total_size=100000,
            executor=executor
        )
        
        assert result.success
        assert result.total_filled == 100000
        assert result.avg_fill_price == 1.1000
        assert result.slices_executed == 1
    
    @pytest.mark.asyncio
    async def test_twap_algorithm(self, config):
        """Test TWAP execution algorithm."""
        algo = TWAPAlgorithm(config)
        
        # Mock executor
        executor = Mock()
        executor.execute_order = AsyncMock(return_value=Mock(
            status=Mock(value="filled"),
            filled_size=10000,
            filled_price=1.1000
        ))
        
        result = await algo.execute(
            pair="EUR/USD",
            side="buy",
            total_size=100000,
            executor=executor,
            duration_minutes=1,  # Short duration for testing
            num_slices=10
        )
        
        assert result.success
        assert result.total_slices == 10
        assert result.total_filled == 100000
    
    def test_algo_manager(self, config):
        """Test algorithm manager."""
        manager = ExecutionAlgoManager(config)
        
        algos = manager.list_algorithms()
        assert "twap" in algos
        assert "vwap" in algos
        assert "iceberg" in algos
        assert "sniper" in algos
        
        algo = manager.get_algorithm("twap")
        assert isinstance(algo, TWAPAlgorithm)


class TestTradeLogger:
    """Test Trade Logger."""
    
    def test_logger_initialization(self, config):
        """Test logger initialization."""
        logger = TradeLogger(config)
        
        assert logger.audit_enabled == False  # Disabled in test config
        assert len(logger.events) == 0
    
    def test_log_order_submission(self, config):
        """Test logging order submission."""
        logger = TradeLogger(config)
        
        logger.log_order_submitted(
            broker="test_broker",
            pair="EUR/USD",
            order_id="TEST001",
            side="buy",
            order_type="market",
            size=100000,
            price=1.1000
        )
        
        assert len(logger.events) == 1
        event = logger.events[0]
        assert event.order_id == "TEST001"
        assert event.pair == "EUR/USD"
    
    def test_execution_stats(self, config):
        """Test execution statistics."""
        logger = TradeLogger(config)
        
        # Log some events
        for i in range(10):
            logger.log_order_submitted(
                broker="test_broker",
                pair="EUR/USD",
                order_id=f"TEST{i:03d}",
                side="buy",
                order_type="market",
                size=100000
            )
        
        for i in range(8):
            logger.log_order_filled(
                broker="test_broker",
                pair="EUR/USD",
                order_id=f"TEST{i:03d}",
                side="buy",
                size=100000,
                price=1.1000,
                slippage=0.5
            )
        
        stats = logger.get_execution_stats()
        
        assert stats["total_orders"] == 10
        assert stats["filled_orders"] == 8
        assert stats["fill_rate"] == 0.8


class TestExecutionMonitor:
    """Test Execution Monitor."""
    
    def test_monitor_initialization(self, config):
        """Test monitor initialization."""
        monitor = ExecutionMonitor(config)
        
        assert monitor.current_metrics.total_orders == 0
    
    def test_record_submission(self, config):
        """Test recording order submission."""
        monitor = ExecutionMonitor(config)
        
        monitor.record_order_submission(
            order_id="TEST001",
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=100000
        )
        
        assert monitor.current_metrics.total_orders == 1
    
    def test_record_fill(self, config):
        """Test recording order fill."""
        monitor = ExecutionMonitor(config)
        
        monitor.record_order_submission(
            order_id="TEST001",
            broker="test_broker",
            pair="EUR/USD",
            side="buy",
            size=100000
        )
        
        monitor.record_order_fill(
            order_id="TEST001",
            broker="test_broker",
            pair="EUR/USD",
            fill_price=1.1000,
            slippage_pips=0.5,
            commission=5.0
        )
        
        metrics = monitor.calculate_current_metrics()
        
        assert metrics.filled_orders == 1
        assert metrics.total_commission == 5.0
    
    def test_execution_quality_score(self, config):
        """Test execution quality scoring."""
        monitor = ExecutionMonitor(config)
        
        # Simulate good execution
        for i in range(10):
            monitor.record_order_submission(
                order_id=f"TEST{i:03d}",
                broker="test_broker",
                pair="EUR/USD",
                side="buy",
                size=100000
            )
            
            monitor.record_order_fill(
                order_id=f"TEST{i:03d}",
                broker="test_broker",
                pair="EUR/USD",
                fill_price=1.1000,
                slippage_pips=0.5,
                commission=5.0
            )
        
        metrics = monitor.calculate_current_metrics()
        
        assert metrics.fill_rate == 1.0
        assert metrics.execution_quality_score > 80  # Should be high quality


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
