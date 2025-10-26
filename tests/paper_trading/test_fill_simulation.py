"""Test order fill simulation in paper trading."""

import pytest
from core.paper_trading import PaperTrading


class TestFillSimulation:
    """Test realistic order fill simulation."""
    
    def test_market_order_immediate_fill(self):
        """Test market orders fill immediately."""
        paper = PaperTrading({'initial_capital': 10000.0})
        
        fill_result = paper.simulate_market_order_fill(
            pair="EUR/USD",
            side="buy",
            size=100000,
            current_price=1.1000,
            bar_high=1.1010,
            bar_low=1.0990
        )
        
        assert fill_result['filled'] == True
        assert fill_result['fill_price'] >= 1.0990
        assert fill_result['fill_price'] <= 1.1010
    
    def test_limit_order_conditional_fill(self):
        """Test limit orders only fill at limit price or better."""
        paper = PaperTrading({'initial_capital': 10000.0})
        
        # Buy limit at 1.0990, market trades to 1.0985
        fill_result = paper.simulate_limit_order_fill(
            side="buy",
            limit_price=1.0990,
            bar_high=1.1000,
            bar_low=1.0985,
            bar_close=1.0995
        )
        
        assert fill_result['filled'] == True
        assert fill_result['fill_price'] <= 1.0990  # At or better than limit
    
    def test_limit_order_no_fill(self):
        """Test limit order doesn't fill if price doesn't reach limit."""
        paper = PaperTrading({'initial_capital': 10000.0})
        
        # Buy limit at 1.0980, market only goes to 1.0990
        fill_result = paper.simulate_limit_order_fill(
            side="buy",
            limit_price=1.0980,
            bar_high=1.1000,
            bar_low=1.0990,
            bar_close=1.0995
        )
        
        assert fill_result['filled'] == False
    
    def test_partial_fill_simulation(self):
        """Test partial fill simulation for large orders."""
        paper = PaperTrading({
            'initial_capital': 10000.0,
            'simulate_partial_fills': True,
            'max_order_size': 500000  # Orders above this may partial fill
        })
        
        # Very large order
        fill_result = paper.simulate_market_order_fill(
            pair="EUR/USD",
            side="buy",
            size=1000000,  # 10 lots - large
            current_price=1.1000,
            bar_high=1.1010,
            bar_low=1.0990,
            volume=5000  # Low volume bar
        )
        
        # May be partially filled or fully filled depending on implementation
        assert 'filled_size' in fill_result
        assert fill_result['filled_size'] > 0
    
    def test_stop_order_trigger(self):
        """Test stop order triggers at stop price."""
        paper = PaperTrading({'initial_capital': 10000.0})
        
        # Stop loss at 1.0950, bar trades through it
        triggered = paper.check_stop_triggered(
            stop_price=1.0950,
            side="long",
            bar_high=1.1000,
            bar_low=1.0945
        )
        
        assert triggered == True
        
        # Stop not hit
        triggered = paper.check_stop_triggered(
            stop_price=1.0950,
            side="long",
            bar_high=1.1000,
            bar_low=1.0960
        )
        
        assert triggered == False
    
    def test_gap_fill_behavior(self):
        """Test order fill behavior during price gaps."""
        paper = PaperTrading({'initial_capital': 10000.0})
        
        # Gap down through stop loss
        fill_result = paper.simulate_stop_fill_with_gap(
            stop_price=1.0950,
            side="long",
            gap_open=1.0930,  # Opens below stop
            bar_low=1.0925
        )
        
        # Should fill at gap open, not stop price (realistic simulation)
        assert fill_result['filled'] == True
        assert fill_result['fill_price'] < 1.0950  # Filled worse than stop
        assert fill_result['fill_price'] == pytest.approx(1.0930, abs=0.0005)
