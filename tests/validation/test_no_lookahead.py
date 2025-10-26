"""Test for lookahead bias in strategies."""

import pytest
import pandas as pd
import numpy as np
from strategies.confluence_flow import ConfluenceFlowStrategy
from core.data_processor import DataProcessor


class TestNoLookahead:
    """Test strategies don't use future data."""
    
    def test_signal_uses_only_past_data(self, test_config, sample_ohlcv_data):
        """Test signals only use data available at that time."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        
        # Generate signal at index 500
        test_idx = 500
        historical_data = processed_data.iloc[:test_idx]
        
        signal = strategy.generate_signal(
            ohlcv=historical_data,
            pair="EUR/USD"
        )
        
        # Verify signal only references past data
        # (Entry price should be at or near last close)
        if signal.signal_type.value != 'none':
            last_close = historical_data.iloc[-1]['close']
            
            # Entry price should be close to current price
            price_diff = abs(signal.entry_price - last_close) / last_close
            
            # Allow small difference for spread, but not future data
            assert price_diff < 0.01, "Signal may be using future data"
    
    def test_indicators_no_lookahead(self, test_config, sample_ohlcv_data):
        """Test indicators don't use future data."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        # Check SMA calculation
        if 'sma_50' in processed_data.columns:
            # Manually calculate SMA at a point
            test_idx = 300
            manual_sma = processed_data['close'].iloc[test_idx-50:test_idx].mean()
            calculated_sma = processed_data['sma_50'].iloc[test_idx]
            
            # Should match (no lookahead)
            assert abs(manual_sma - calculated_sma) < 1e-6
    
    def test_backtest_bars_processed_in_order(self, test_config, sample_ohlcv_data):
        """Test backtest processes bars in chronological order."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        # Verify data is sorted by time
        assert processed_data.index.is_monotonic_increasing
        
        # Verify no duplicate timestamps
        assert not processed_data.index.duplicated().any()
