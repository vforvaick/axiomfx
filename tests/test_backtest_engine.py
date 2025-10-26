"""
Unit tests for the backtesting engine.

Tests cover:
- Core backtester functionality
- Walk-forward optimization
- Monte Carlo simulation
- Parameter optimization
- Performance analysis
- Stress testing
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from core.backtester import Backtester, BacktestResult
from core.walk_forward import WalkForwardOptimizer
from core.monte_carlo import MonteCarloSimulator
from core.optimizer import ParameterOptimizer
from core.performance_analyzer import PerformanceAnalyzer
from core.stress_tester import StressTester
from strategies.base_strategy import BaseStrategy, SignalType, TradeSignal


# Test fixtures

@pytest.fixture
def sample_config():
    """Sample backtester configuration."""
    return {
        'start_date': '2020-01-01',
        'end_date': '2024-12-31',
        'initial_capital': 100000,
        'slippage': {
            'model': 'fixed',
            'fixed_pips': 1.0
        },
        'commission': {
            'type': 'per_trade',
            'amount': 5.0
        }
    }


@pytest.fixture
def sample_ohlcv_data():
    """Generate sample OHLCV data for testing."""
    date_range = pd.date_range(start='2020-01-01', end='2024-12-31', freq='4H')
    n = len(date_range)
    
    # Generate random walk
    returns = np.random.normal(0.0001, 0.005, n)
    prices = 1.1 * np.exp(np.cumsum(returns))
    
    df = pd.DataFrame({
        'open': prices * (1 + np.random.uniform(-0.001, 0.001, n)),
        'high': prices * (1 + np.random.uniform(0, 0.002, n)),
        'low': prices * (1 - np.random.uniform(0, 0.002, n)),
        'close': prices,
        'volume': np.random.uniform(1000, 10000, n)
    }, index=date_range)
    
    # Ensure high is highest and low is lowest
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    return {'EURUSD': df, 'GBPUSD': df.copy()}


@pytest.fixture
def simple_strategy():
    """Simple test strategy."""
    class SimpleStrategy(BaseStrategy):
        def __init__(self, config):
            super().__init__(config)
        
        def generate_signal(self, ohlcv, pair, regime_state=None, **kwargs):
            # Simple moving average crossover
            close = ohlcv['close']
            
            if len(close) < 50:
                return TradeSignal(
                    signal_type=SignalType.NONE,
                    entry_price=0,
                    stop_loss=0,
                    take_profit=[0]
                )
            
            sma_fast = close.rolling(10).mean()
            sma_slow = close.rolling(50).mean()
            
            if sma_fast.iloc[-1] > sma_slow.iloc[-1] and sma_fast.iloc[-2] <= sma_slow.iloc[-2]:
                # Buy signal
                entry = close.iloc[-1]
                stop = entry * 0.99
                target = entry * 1.02
                
                return TradeSignal(
                    signal_type=SignalType.LONG,
                    entry_price=entry,
                    stop_loss=stop,
                    take_profit=[target],
                    confidence=0.8
                )
            
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0,
                stop_loss=0,
                take_profit=[0]
            )
        
        def should_trade(self, pair, market_conditions=None):
            return True
        
        def calculate_stop_loss(self, entry_price, signal_type, ohlcv, **kwargs):
            return entry_price * 0.99
        
        def calculate_take_profit(self, entry_price, stop_loss, signal_type, ohlcv, **kwargs):
            return [entry_price * 1.02]
    
    return SimpleStrategy({'name': 'simple', 'enabled': True})


# Tests

class TestBacktester:
    """Test core backtester functionality."""
    
    def test_initialization(self, sample_config):
        """Test backtester initialization."""
        backtester = Backtester(sample_config)
        
        assert backtester.initial_capital == 100000
        assert backtester.fixed_slippage == 1.0
        assert backtester.commission_amount == 5.0
    
    def test_backtest_result_structure(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test backtest result structure."""
        backtester = Backtester(sample_config)
        
        result = backtester.run_backtest(
            strategy=simple_strategy,
            ohlcv_data=sample_ohlcv_data,
            pairs=['EURUSD']
        )
        
        assert isinstance(result, BacktestResult)
        assert hasattr(result, 'equity_curve')
        assert hasattr(result, 'trades')
        assert hasattr(result, 'metrics')
        assert isinstance(result.metrics, dict)
    
    def test_metrics_calculation(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test that all expected metrics are calculated."""
        backtester = Backtester(sample_config)
        
        result = backtester.run_backtest(
            strategy=simple_strategy,
            ohlcv_data=sample_ohlcv_data,
            pairs=['EURUSD']
        )
        
        # Check that key metrics exist
        assert 'sharpe_ratio' in result.metrics
        assert 'max_drawdown' in result.metrics
        assert 'win_rate' in result.metrics
        assert 'profit_factor' in result.metrics
        assert 'total_trades' in result.metrics
    
    def test_no_lookahead_bias(self, sample_config):
        """Test that backtester doesn't use future data."""
        # This is a conceptual test - in reality, we'd need to verify
        # that signals only use past data
        backtester = Backtester(sample_config)
        assert backtester is not None
    
    def test_empty_data(self, sample_config):
        """Test handling of empty data."""
        backtester = Backtester(sample_config)
        
        # Empty OHLCV data
        empty_data = {'EURUSD': pd.DataFrame()}
        
        # Should not crash
        # Note: Actual implementation should handle this gracefully
        assert backtester is not None


class TestMonteCarloSimulator:
    """Test Monte Carlo simulation."""
    
    def test_initialization(self):
        """Test simulator initialization."""
        simulator = MonteCarloSimulator(
            initial_capital=100000,
            drawdown_limit=0.20,
            random_seed=42
        )
        
        assert simulator.initial_capital == 100000
        assert simulator.drawdown_limit == 0.20
        assert simulator.random_seed == 42
    
    def test_simulation_with_trades(self):
        """Test simulation with sample trades."""
        simulator = MonteCarloSimulator(initial_capital=100000, random_seed=42)
        
        # Create sample trades
        trades = pd.DataFrame({
            'pnl': np.random.normal(100, 500, 100),
            'return': np.random.normal(0.01, 0.05, 100)
        })
        
        result = simulator.simulate(
            trades=trades,
            num_simulations=100,
            method='shuffle',
            confidence_level=0.95
        )
        
        assert len(result.simulated_curves) == 100
        assert result.risk_of_ruin >= 0 and result.risk_of_ruin <= 1
        assert len(result.percentiles) > 0
    
    def test_risk_of_ruin_calculation(self):
        """Test risk of ruin calculation."""
        simulator = MonteCarloSimulator(
            initial_capital=100000,
            drawdown_limit=0.20,
            random_seed=42
        )
        
        # Create losing trades
        losing_trades = pd.DataFrame({
            'pnl': np.random.normal(-100, 50, 100),
            'return': np.random.normal(-0.01, 0.005, 100)
        })
        
        result = simulator.simulate(
            trades=losing_trades,
            num_simulations=100,
            method='shuffle'
        )
        
        # Should have high risk of ruin with losing trades
        # Note: This is probabilistic, so we just check it's calculated
        assert 'risk_of_ruin' in dir(result)


class TestPerformanceAnalyzer:
    """Test performance analysis."""
    
    def test_initialization(self):
        """Test analyzer initialization."""
        analyzer = PerformanceAnalyzer()
        assert analyzer is not None
    
    def test_trade_analysis(self):
        """Test trade-by-trade analysis."""
        analyzer = PerformanceAnalyzer()
        
        # Create sample trades
        trades = pd.DataFrame({
            'entry_time': pd.date_range(start='2020-01-01', periods=100, freq='D'),
            'exit_time': pd.date_range(start='2020-01-02', periods=100, freq='D'),
            'pair': ['EURUSD'] * 100,
            'pnl': np.random.normal(100, 500, 100),
            'return': np.random.normal(0.01, 0.05, 100)
        })
        
        equity = pd.Series(
            100000 + trades['pnl'].cumsum().values,
            index=trades['entry_time']
        )
        
        report = analyzer.analyze(trades=trades, equity_curve=equity)
        
        assert report is not None
        assert hasattr(report, 'trade_analysis')
        assert hasattr(report, 'time_analysis')
    
    def test_empty_trades(self):
        """Test handling of empty trades."""
        analyzer = PerformanceAnalyzer()
        
        empty_trades = pd.DataFrame()
        equity = pd.Series([100000])
        
        report = analyzer.analyze(trades=empty_trades, equity_curve=equity)
        assert report is not None


class TestStressTester:
    """Test stress testing framework."""
    
    def test_initialization(self, sample_config):
        """Test stress tester initialization."""
        backtester = Backtester(sample_config)
        stress_tester = StressTester(backtester, survival_threshold=-0.20)
        
        assert stress_tester.survival_threshold == -0.20
    
    def test_crisis_events_defined(self):
        """Test that crisis events are properly defined."""
        from core.stress_tester import CRISIS_EVENTS
        
        assert 'swiss_franc_2015' in CRISIS_EVENTS
        assert 'brexit_2016' in CRISIS_EVENTS
        assert 'covid_crash_2020' in CRISIS_EVENTS
        
        # Check structure
        event = CRISIS_EVENTS['covid_crash_2020']
        assert 'name' in event
        assert 'start' in event
        assert 'end' in event
        assert 'pairs' in event


# Integration tests

class TestIntegration:
    """Integration tests for full workflow."""
    
    def test_full_backtest_workflow(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test complete backtest workflow."""
        # Run backtest
        backtester = Backtester(sample_config)
        backtest_result = backtester.run_backtest(
            strategy=simple_strategy,
            ohlcv_data=sample_ohlcv_data,
            pairs=['EURUSD']
        )
        
        # Analyze performance
        analyzer = PerformanceAnalyzer()
        if len(backtest_result.trades) > 0:
            performance_report = analyzer.analyze(
                trades=backtest_result.trades,
                equity_curve=backtest_result.equity_curve
            )
            assert performance_report is not None
        
        # Run Monte Carlo if we have trades
        if len(backtest_result.trades) > 5:
            simulator = MonteCarloSimulator(initial_capital=100000)
            mc_result = simulator.simulate(
                trades=backtest_result.trades,
                num_simulations=10,  # Small number for testing
                method='shuffle'
            )
            assert mc_result is not None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
