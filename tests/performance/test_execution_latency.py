"""Test order execution latency."""

import pytest
import time
import asyncio


class TestExecutionLatency:
    """Test order execution speed."""
    
    @pytest.mark.asyncio
    async def test_order_placement_under_100ms(self, mock_broker):
        """Test order placement completes in under 100ms."""
        start_time = time.time()
        
        await mock_broker.place_order(
            pair="EUR/USD",
            side="buy",
            size=100000,
            order_type="market"
        )
        
        latency = (time.time() - start_time) * 1000  # Convert to ms
        
        # Should be very fast with mock
        assert latency < 100, f"Order placement took {latency:.2f}ms"
    
    @pytest.mark.asyncio
    async def test_risk_check_under_100ms(self, test_config):
        """Test risk check completes in under 100ms."""
        from core.risk_manager import RiskManager
        
        risk_manager = RiskManager(test_config['risk'], initial_balance=10000.0)
        
        start_time = time.time()
        
        risk_check = risk_manager.check_trade(
            pair="EUR/USD",
            entry_price=1.1000,
            stop_loss=1.0950,
            signal_type="long",
            account_balance=10000.0,
            current_positions={},
            min_stop_distance_pips=10
        )
        
        latency = (time.time() - start_time) * 1000
        
        assert latency < 100, f"Risk check took {latency:.2f}ms"
    
    @pytest.mark.asyncio
    async def test_concurrent_order_processing(self, mock_broker):
        """Test processing multiple orders concurrently."""
        start_time = time.time()
        
        # Place 10 orders concurrently
        tasks = []
        for i in range(10):
            task = mock_broker.place_order(
                pair="EUR/USD",
                side="buy",
                size=100000,
                order_type="market"
            )
            tasks.append(task)
        
        await asyncio.gather(*tasks)
        
        total_time = time.time() - start_time
        
        # Should handle concurrent orders efficiently
        assert total_time < 1.0, f"10 concurrent orders took {total_time:.2f}s"
