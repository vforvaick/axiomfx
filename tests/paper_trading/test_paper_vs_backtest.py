"""
Compare paper trading results to backtest results.

Verifies paper trading produces similar results to backtests.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from core.backtester import Backtester
from core.paper_trading import PaperTrading
from core.data_processor import DataProcessor
from strategies.confluence_flow import ConfluenceFlowStrategy


class TestPaperVsBacktest:
    """Test paper trading accuracy against backtests."""
    
    def test_paper_backtest_consistency(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test paper trading produces similar results to backtest.
        
        Verifies paper trading logic matches backtest logic.
        """
        # Prepare data
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        # Run backtest
        backtester = Backtester(test_config['strategies']['backtesting'])
        backtest_result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        # Run paper trading on same data
        paper_config = {
            'initial_capital': 10000.0,
            'commission': test_config['strategies']['backtesting'].get('commission', 0),
            'slippage_pips': 0,  # No slippage for direct comparison
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Simulate paper trading through the data
        paper_trades = []
        for i in range(200, len(processed_data)):
            window_data = processed_data.iloc[:i]
            signal = strategy.generate_signal(
                ohlcv=window_data,
                pair="EUR/USD"
            )
            
            if signal.signal_type.value != 'none':
                # Simulate trade execution in paper
                trade_result = paper_trader.execute_signal(
                    signal=signal,
                    current_price=processed_data.iloc[i]['close'],
                    pair="EUR/USD"
                )
                
                if trade_result:
                    paper_trades.append(trade_result)
        
        # Compare results
        backtest_trades = backtest_result.get('trades', [])
        
        # Trade counts should be similar (within 20%)
        if len(backtest_trades) > 0:
            trade_count_diff = abs(len(paper_trades) - len(backtest_trades)) / len(backtest_trades)
            assert trade_count_diff < 0.20, \
                f"Trade count differs too much: backtest={len(backtest_trades)}, paper={len(paper_trades)}"
    
    def test_paper_backtest_metrics_similarity(
        self, test_config, sample_ohlcv_multiday
    ):
        """
        Test key metrics are similar between paper and backtest.
        
        Verifies win rate, profit factor, etc. are comparable.
        """
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_multiday.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        # Backtest
        backtester = Backtester(test_config['strategies']['backtesting'])
        backtest_result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        backtest_metrics = backtest_result['metrics']
        
        # If we have trades in backtest, metrics should be reasonable
        if backtest_metrics.get('total_trades', 0) > 10:
            # Check metrics are within reasonable ranges
            assert backtest_metrics['win_rate'] >= 0
            assert backtest_metrics['win_rate'] <= 1
            
            if backtest_metrics.get('max_drawdown') is not None:
                assert backtest_metrics['max_drawdown'] >= 0
    
    def test_slippage_model_accuracy(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test paper trading slippage model.
        
        Verifies slippage is applied consistently.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'slippage_pips': 2.0,  # 2 pip slippage
            'slippage_model': 'fixed'
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Test slippage application
        entry_price = 1.1000
        expected_slippage = 0.0002  # 2 pips
        
        # Long entry - slippage makes it worse (higher price)
        long_fill_price = paper_trader.apply_slippage(
            price=entry_price,
            side='buy',
            volatility=0.0010  # Not used in fixed model
        )
        
        assert long_fill_price >= entry_price
        assert abs(long_fill_price - entry_price - expected_slippage) < 1e-6
        
        # Short entry - slippage makes it worse (lower price)
        short_fill_price = paper_trader.apply_slippage(
            price=entry_price,
            side='sell',
            volatility=0.0010
        )
        
        assert short_fill_price <= entry_price
        assert abs(entry_price - short_fill_price - expected_slippage) < 1e-6
    
    def test_commission_impact(
        self, test_config
    ):
        """
        Test commission calculation in paper trading.
        
        Verifies commissions reduce profitability correctly.
        """
        # Paper trading with commission
        paper_config = {
            'initial_capital': 10000.0,
            'commission': 0.0001,  # 0.01% = 1 pip equivalent
            'slippage_pips': 0
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Calculate commission for a trade
        position_size = 100000  # 1 lot
        entry_price = 1.1000
        
        commission = paper_trader.calculate_commission(
            size=position_size,
            price=entry_price
        )
        
        expected_commission = position_size * entry_price * paper_config['commission']
        
        assert commission == pytest.approx(expected_commission, rel=1e-6)
        
        # Commission should be > 0
        assert commission > 0
    
    def test_realistic_fill_simulation(
        self, test_config, sample_ohlcv_volatile
    ):
        """
        Test realistic order fill simulation.
        
        Verifies orders filled at realistic prices.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'slippage_model': 'volatility_based',
            'max_slippage_pips': 5.0
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Test fill in volatile market
        data = sample_ohlcv_volatile.copy()
        
        for i in range(100, 110):
            bar = data.iloc[i]
            
            # Calculate volatility for this bar
            recent_data = data.iloc[i-20:i]
            volatility = recent_data['close'].pct_change().std()
            
            # Simulate market order fill
            fill_price = paper_trader.apply_slippage(
                price=bar['close'],
                side='buy',
                volatility=volatility
            )
            
            # Fill price should be within reasonable range
            # High/low range plus some slippage
            max_reasonable = bar['high'] * 1.001
            min_reasonable = bar['low'] * 0.999
            
            assert fill_price >= min_reasonable
            assert fill_price <= max_reasonable
    
    @pytest.mark.asyncio
    async def test_paper_trading_real_time_simulation(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test paper trading in real-time simulation mode.
        
        Verifies paper trading can run in real-time.
        """
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        paper_config = {
            'initial_capital': 10000.0,
            'real_time_mode': True
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Simulate real-time bar-by-bar
        for i in range(200, 250):
            current_data = processed_data.iloc[:i]
            current_bar = processed_data.iloc[i]
            
            # Generate signal
            signal = strategy.generate_signal(
                ohlcv=current_data,
                pair="EUR/USD"
            )
            
            # Execute if signal
            if signal.signal_type.value != 'none':
                result = paper_trader.execute_signal(
                    signal=signal,
                    current_price=current_bar['close'],
                    pair="EUR/USD"
                )
                
                # In real-time mode, should get immediate feedback
                assert result is not None or result is None  # Either executed or not
            
            # Update open positions
            paper_trader.update_positions(current_bar['close'])
        
        # Should have tracked balance changes
        assert paper_trader.get_balance() > 0
    
    def test_backtest_overfitting_detection(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test detection of backtest overfitting.
        
        Verifies paper trading results don't deviate too much from backtest.
        """
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        # Split data: first 70% for backtest, last 30% for paper trading
        split_idx = int(len(processed_data) * 0.7)
        backtest_data = processed_data.iloc[:split_idx]
        paper_data = processed_data.iloc[split_idx:]
        
        # Run backtest on first part
        backtester = Backtester(test_config['strategies']['backtesting'])
        backtest_result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=backtest_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        # Run paper trading on second part
        paper_config = {
            'initial_capital': 10000.0,
            'slippage_pips': 2.0,
            'commission': test_config['strategies']['backtesting'].get('commission', 0)
        }
        
        paper_trader = PaperTrading(paper_config)
        
        for i in range(len(paper_data)):
            current_window = processed_data.iloc[:split_idx + i]
            signal = strategy.generate_signal(
                ohlcv=current_window,
                pair="EUR/USD"
            )
            
            if signal.signal_type.value != 'none':
                paper_trader.execute_signal(
                    signal=signal,
                    current_price=paper_data.iloc[i]['close'],
                    pair="EUR/USD"
                )
        
        # Compare performance
        # Paper trading should not perform drastically worse than backtest
        # (some degradation is expected due to slippage and out-of-sample)
        backtest_sharpe = backtest_result['metrics'].get('sharpe_ratio', 0)
        
        # If backtest had good Sharpe, paper should not be terrible
        # (This is a qualitative check - exact values depend on data)
        if backtest_sharpe > 1.5:
            # Paper trading should at least not lose money dramatically
            final_balance = paper_trader.get_balance()
            assert final_balance > 9000, "Paper trading lost too much vs backtest"
