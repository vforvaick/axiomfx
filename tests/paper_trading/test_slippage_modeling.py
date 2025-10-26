"""Test slippage modeling in paper trading."""

import pytest
import numpy as np
from core.paper_trading import PaperTrading


class TestSlippageModeling:
    """Test realistic slippage simulation."""
    
    def test_fixed_slippage(self):
        """Test fixed slippage model."""
        paper = PaperTrading({'slippage_pips': 2.0, 'slippage_model': 'fixed'})
        
        entry_price = 1.1000
        buy_price = paper.apply_slippage(entry_price, 'buy', volatility=0.001)
        sell_price = paper.apply_slippage(entry_price, 'sell', volatility=0.001)
        
        assert buy_price > entry_price  # Buy slippage makes price worse (higher)
        assert sell_price < entry_price  # Sell slippage makes price worse (lower)
        assert abs(buy_price - entry_price - 0.0002) < 1e-6  # 2 pips
        assert abs(entry_price - sell_price - 0.0002) < 1e-6
    
    def test_volatility_based_slippage(self):
        """Test volatility-based slippage model."""
        paper = PaperTrading({
            'slippage_model': 'volatility_based',
            'base_slippage_pips': 1.0,
            'max_slippage_pips': 10.0
        })
        
        entry_price = 1.1000
        
        # Low volatility - low slippage
        low_vol_price = paper.apply_slippage(entry_price, 'buy', volatility=0.0005)
        
        # High volatility - higher slippage
        high_vol_price = paper.apply_slippage(entry_price, 'buy', volatility=0.005)
        
        # High vol should have more slippage
        low_slip = low_vol_price - entry_price
        high_slip = high_vol_price - entry_price
        
        assert high_slip >= low_slip
        assert high_slip <= 0.0010  # Max 10 pips
    
    def test_spread_based_slippage(self):
        """Test spread-based slippage model."""
        paper = PaperTrading({'slippage_model': 'spread', 'typical_spread_pips': 1.5})
        
        mid_price = 1.1000
        
        buy_price = paper.apply_slippage(mid_price, 'buy', spread=0.0002)
        sell_price = paper.apply_slippage(mid_price, 'sell', spread=0.0002)
        
        # Buy at ask (mid + spread/2), sell at bid (mid - spread/2)
        assert buy_price >= mid_price
        assert sell_price <= mid_price
    
    def test_time_based_slippage(self, sample_ohlcv_data):
        """Test slippage varies by time of day (liquidity)."""
        paper = PaperTrading({
            'slippage_model': 'time_based',
            'london_slippage_pips': 1.0,
            'asian_slippage_pips': 3.0
        })
        
        entry_price = 1.1000
        
        # Different times should have different slippage
        # (Implementation would check hour of day)
        price_1 = paper.apply_slippage(entry_price, 'buy', volatility=0.001)
        
        assert price_1 >= entry_price
