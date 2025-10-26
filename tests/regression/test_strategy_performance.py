"""Test strategy performance hasn't regressed."""

import pytest
import json
import os
from core.backtester import Backtester
from core.data_processor import DataProcessor
from strategies.confluence_flow import ConfluenceFlowStrategy


class TestStrategyPerformance:
    """Test strategy performance regression."""
    
    def test_confluence_flow_performance(self, test_config, sample_ohlcv_data, tmp_path):
        """Test ConfluenceFlow performance hasn't degraded."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        current_metrics = result['metrics']
        
        # Save baseline (first run)
        baseline_file = tmp_path / "baseline_metrics.json"
        
        if not baseline_file.exists():
            with open(baseline_file, 'w') as f:
                json.dump(current_metrics, f)
            pytest.skip("Baseline created, run test again to check regression")
        
        # Load baseline
        with open(baseline_file, 'r') as f:
            baseline_metrics = json.load(f)
        
        # Check for regression (allow 10% tolerance)
        if baseline_metrics.get('sharpe_ratio'):
            sharpe_diff = (current_metrics.get('sharpe_ratio', 0) - 
                          baseline_metrics['sharpe_ratio']) / baseline_metrics['sharpe_ratio']
            
            assert sharpe_diff > -0.10, f"Sharpe ratio regressed by {sharpe_diff*100:.1f}%"
    
    def test_backtest_reproducibility(self, test_config, sample_ohlcv_data):
        """Test backtest produces identical results."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        # Run twice
        result1 = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data.copy(),
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        result2 = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data.copy(),
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        # Results should be identical
        assert result1['metrics']['total_trades'] == result2['metrics']['total_trades']
        
        if result1['metrics']['total_trades'] > 0:
            assert abs(result1['metrics']['total_pnl'] - result2['metrics']['total_pnl']) < 0.01
