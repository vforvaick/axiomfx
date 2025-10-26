"""Test signal timing is correct."""

import pytest
from strategies.confluence_flow import ConfluenceFlowStrategy
from strategies.base_strategy import SignalType
from core.data_processor import DataProcessor


class TestSignalTiming:
    """Test signals generated at correct times."""
    
    def test_signals_on_bar_close(self, test_config, sample_ohlcv_data):
        """Test signals generated on bar close, not mid-bar."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        
        # Generate signals bar by bar
        for i in range(200, 250):
            window_data = processed_data.iloc[:i]
            signal = strategy.generate_signal(
                ohlcv=window_data,
                pair="EUR/USD"
            )
            
            # Signal should reference the last completed bar
            if signal.signal_type != SignalType.NONE:
                last_bar = window_data.iloc[-1]
                
                # Entry price should be based on close, not high/low
                # (Which would indicate mid-bar signal)
                assert signal.entry_price != last_bar['high']
                assert signal.entry_price != last_bar['low']
    
    def test_no_intrabar_signals(self, test_config, sample_ohlcv_data):
        """Test no signals generated within a bar."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        
        # Should only generate one signal per bar
        test_idx = 300
        window_data = processed_data.iloc[:test_idx]
        
        # Generate signal twice with same data - should be identical
        signal1 = strategy.generate_signal(ohlcv=window_data, pair="EUR/USD")
        signal2 = strategy.generate_signal(ohlcv=window_data, pair="EUR/USD")
        
        assert signal1.signal_type == signal2.signal_type
        
        if signal1.signal_type != SignalType.NONE:
            assert signal1.entry_price == signal2.entry_price
