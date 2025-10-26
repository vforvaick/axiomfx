"""Test backtest performance."""

import pytest
import time
import pandas as pd
import numpy as np
from core.backtester import Backtester
from core.data_processor import DataProcessor
from strategies.confluence_flow import ConfluenceFlowStrategy


class TestBacktestPerformance:
    """Test backtest execution speed."""
    
    def test_backtest_10_years_under_60s(self, test_config):
        """Test backtesting 10 years of data completes in under 60 seconds."""
        # Generate 10 years of hourly data
        np.random.seed(42)
        dates = pd.date_range(start='2014-01-01', end='2024-01-01', freq='1H')
        
        initial_price = 1.1000
        returns = np.random.normal(0.00001, 0.001, len(dates))
        close_prices = initial_price * np.exp(np.cumsum(returns))
        
        data = pd.DataFrame({
            'timestamp': dates,
            'open': close_prices * (1 + np.random.uniform(-0.0005, 0.0005, len(dates))),
            'high': close_prices * (1 + np.random.uniform(0.0005, 0.0015, len(dates))),
            'low': close_prices * (1 - np.random.uniform(0.0005, 0.0015, len(dates))),
            'close': close_prices,
            'volume': np.random.randint(100, 10000, len(dates)),
        })
        
        data['high'] = data[['open', 'high', 'close']].max(axis=1)
        data['low'] = data[['open', 'low', 'close']].min(axis=1)
        data.set_index('timestamp', inplace=True)
        
        # Process data
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(data)
        
        # Run backtest
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        start_time = time.time()
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        execution_time = time.time() - start_time
        
        # Should complete in under 60 seconds
        assert execution_time < 60.0, f"Backtest took {execution_time:.2f}s, expected < 60s"
    
    def test_indicator_calculation_performance(self, test_config, sample_ohlcv_multiday):
        """Test indicator calculation speed."""
        processor = DataProcessor(test_config['strategies'])
        
        start_time = time.time()
        processed_data = processor.add_indicators(sample_ohlcv_multiday.copy())
        calc_time = time.time() - start_time
        
        # Should be fast (< 2 seconds for 90 days)
        assert calc_time < 2.0, f"Indicator calculation took {calc_time:.2f}s"
    
    @pytest.mark.benchmark
    def test_backtest_throughput(self, test_config, sample_ohlcv_data, benchmark):
        """Benchmark backtest throughput."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        def run_backtest():
            return backtester.run_backtest(
                strategy=strategy,
                ohlcv_data=processed_data,
                pairs=["EUR/USD"],
                initial_capital=10000.0
            )
        
        # Benchmark
        result = benchmark(run_backtest)
        assert result is not None
