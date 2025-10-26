"""
Integration tests for full trading pipeline.

Tests the complete flow: Download data → Process → Backtest → Execute
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch
import time

from core.data_manager import DataManager
from core.data_processor import DataProcessor
from core.backtester import Backtester
from core.risk_manager import RiskManager
from strategies.confluence_flow import ConfluenceFlowStrategy


class TestFullPipeline:
    """Test end-to-end data flow through the system."""
    
    @pytest.mark.asyncio
    async def test_data_download_to_backtest(
        self, test_config, sample_ohlcv_data, tmp_path
    ):
        """
        Test complete pipeline: data download → processing → backtesting.
        
        Verifies data integrity through each stage.
        """
        # Setup
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        
        # Stage 1: Simulate data download (use sample data)
        pair = "EUR/USD"
        raw_data = sample_ohlcv_data.copy()
        
        # Verify raw data quality
        assert len(raw_data) > 0
        assert not raw_data.isnull().any().any()
        assert (raw_data['high'] >= raw_data['low']).all()
        assert (raw_data['high'] >= raw_data['close']).all()
        assert (raw_data['low'] <= raw_data['close']).all()
        
        # Stage 2: Process data
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(raw_data.copy())
        
        # Verify indicators added
        assert 'sma_50' in processed_data.columns
        assert 'sma_100' in processed_data.columns
        assert 'sma_200' in processed_data.columns
        assert 'atr' in processed_data.columns
        assert 'rsi' in processed_data.columns
        
        # Stage 3: Run backtest
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        backtester = Backtester(test_config['strategies']['backtesting'])
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=[pair],
            initial_capital=10000.0
        )
        
        # Verify backtest results
        assert result is not None
        assert 'metrics' in result
        assert 'trades' in result
        assert result['metrics']['total_trades'] >= 0
        
        # Verify data integrity maintained
        assert len(processed_data) == len(raw_data)
        
    @pytest.mark.asyncio
    async def test_pipeline_with_multiple_pairs(
        self, test_config, sample_ohlcv_data, test_pairs
    ):
        """
        Test pipeline with multiple trading pairs.
        
        Verifies system can handle multi-pair processing.
        """
        # Setup data for multiple pairs
        pair_data = {}
        for pair in test_pairs[:3]:  # Use first 3 pairs
            pair_data[pair] = sample_ohlcv_data.copy()
        
        # Process all pairs
        processor = DataProcessor(test_config['strategies'])
        processed_pairs = {}
        
        for pair, data in pair_data.items():
            processed_pairs[pair] = processor.add_indicators(data.copy())
            
            # Verify each pair processed correctly
            assert len(processed_pairs[pair]) == len(data)
            assert 'atr' in processed_pairs[pair].columns
        
        # Run backtest on all pairs
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        # Test each pair
        for pair, data in processed_pairs.items():
            result = backtester.run_backtest(
                strategy=strategy,
                ohlcv_data=data,
                pairs=[pair],
                initial_capital=10000.0
            )
            
            assert result is not None
            assert result['metrics']['total_trades'] >= 0
    
    @pytest.mark.asyncio
    async def test_backtest_to_execution_flow(
        self, test_config, sample_ohlcv_data, mock_broker, mock_risk_manager
    ):
        """
        Test flow from backtest validation to live execution.
        
        Verifies backtest results can be used to configure live trading.
        """
        # Stage 1: Run backtest
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        backtester = Backtester(test_config['strategies']['backtesting'])
        backtest_result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        # Stage 2: Validate backtest meets criteria
        metrics = backtest_result['metrics']
        
        # Check if strategy is profitable enough to trade live
        is_valid_for_live = (
            metrics.get('sharpe_ratio', 0) > 1.0 and
            metrics.get('max_drawdown', 1.0) < 0.20 and
            metrics.get('total_trades', 0) > 10
        )
        
        if not is_valid_for_live:
            pytest.skip("Backtest results not suitable for live trading simulation")
        
        # Stage 3: Simulate live signal generation
        latest_data = processed_data.iloc[-100:]  # Last 100 bars
        signal = strategy.generate_signal(
            ohlcv=latest_data,
            pair="EUR/USD"
        )
        
        # Stage 4: Risk check
        if signal.signal_type.value != 'none':
            risk_check = mock_risk_manager.check_trade(
                pair="EUR/USD",
                entry_price=signal.entry_price,
                stop_loss=signal.stop_loss,
                signal_type=signal.signal_type.value,
                account_balance=10000.0,
                current_positions={}
            )
            
            # Stage 5: Mock execution
            if risk_check.approved:
                order_result = await mock_broker.place_order(
                    pair="EUR/USD",
                    side="buy" if signal.signal_type.value == 'long' else "sell",
                    size=risk_check.position_size,
                    order_type="market"
                )
                
                assert order_result['status'] == 'accepted'
    
    def test_performance_benchmark_full_pipeline(
        self, test_config, sample_ohlcv_multiday, benchmark_config
    ):
        """
        Test pipeline performance with large dataset.
        
        Ensures processing stays within acceptable time limits.
        """
        # Setup large dataset (90 days of hourly data)
        data = sample_ohlcv_multiday.copy()
        
        # Measure processing time
        start_time = time.time()
        
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(data)
        
        processing_time = time.time() - start_time
        
        # Verify performance
        assert processing_time < 5.0, f"Processing took {processing_time:.2f}s, expected < 5s"
        
        # Measure backtest time
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        start_time = time.time()
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        backtest_time = time.time() - start_time
        
        # For 90 days, should complete quickly
        assert backtest_time < 10.0, f"Backtest took {backtest_time:.2f}s, expected < 10s"
    
    @pytest.mark.asyncio
    async def test_data_quality_through_pipeline(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test data quality is maintained throughout pipeline.
        
        Verifies no data corruption or quality degradation.
        """
        original_data = sample_ohlcv_data.copy()
        
        # Stage 1: Process data
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(original_data.copy())
        
        # Verify no NaN in critical columns after warm-up period
        warmup = 200  # Standard warmup period
        critical_cols = ['open', 'high', 'low', 'close', 'volume']
        
        for col in critical_cols:
            assert not processed_data[col].iloc[warmup:].isnull().any(), \
                f"NaN found in {col} after warmup"
        
        # Verify price relationships maintained
        assert (processed_data['high'] >= processed_data['low']).all()
        assert (processed_data['high'] >= processed_data['close']).all()
        assert (processed_data['low'] <= processed_data['close']).all()
        
        # Verify indicators are reasonable
        if 'atr' in processed_data.columns:
            atr_values = processed_data['atr'].iloc[warmup:]
            assert (atr_values > 0).all(), "ATR should be positive"
            assert not (atr_values > 0.1).any(), "ATR seems unreasonably high"
        
        if 'rsi' in processed_data.columns:
            rsi_values = processed_data['rsi'].iloc[warmup:]
            assert (rsi_values >= 0).all() and (rsi_values <= 100).all(), \
                "RSI should be between 0-100"
    
    def test_pipeline_handles_edge_cases(
        self, test_config, sample_ohlcv_crisis
    ):
        """
        Test pipeline handles edge cases like flash crashes.
        
        Verifies system robustness during market stress.
        """
        # Use crisis data with flash crash
        crisis_data = sample_ohlcv_crisis.copy()
        
        # Process data (should not fail)
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(crisis_data)
        
        assert processed_data is not None
        assert len(processed_data) == len(crisis_data)
        
        # Run backtest (should handle volatility)
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        backtester = Backtester(test_config['strategies']['backtesting'])
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        # System should complete without errors
        assert result is not None
        
        # Check if risk management prevented catastrophic loss
        if result['metrics']['total_trades'] > 0:
            # Max drawdown should be within limits (risk management working)
            assert result['metrics']['max_drawdown'] < 0.30, \
                "Risk management failed during crisis"
    
    @pytest.mark.asyncio
    async def test_pipeline_error_handling(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test pipeline handles errors gracefully.
        
        Verifies error propagation and recovery.
        """
        # Test with corrupted data
        corrupted_data = sample_ohlcv_data.copy()
        corrupted_data.loc[corrupted_data.index[100], 'close'] = np.nan
        
        processor = DataProcessor(test_config['strategies'])
        
        # Should handle NaN gracefully
        try:
            processed_data = processor.add_indicators(corrupted_data)
            # Processor should either fix or handle NaN
            assert processed_data is not None
        except Exception as e:
            # If it raises, should be informative
            assert "NaN" in str(e) or "missing" in str(e).lower()
    
    def test_pipeline_memory_efficiency(
        self, test_config, sample_ohlcv_multiday
    ):
        """
        Test pipeline memory usage is reasonable.
        
        Verifies system can handle large datasets without excessive memory.
        """
        import psutil
        import os
        
        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB
        
        # Process large dataset
        data = sample_ohlcv_multiday.copy()
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(data)
        
        # Run backtest
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        backtester = Backtester(test_config['strategies']['backtesting'])
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        final_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_increase = final_memory - initial_memory
        
        # Memory increase should be reasonable (< 500MB for this test)
        assert memory_increase < 500, \
            f"Memory increased by {memory_increase:.2f}MB, expected < 500MB"
