"""
Unit tests for trading strategies.
"""

import pytest
import pandas as pd
import numpy as np
import yaml

from strategies.confluence_flow import ConfluenceFlowStrategy
from strategies.mean_reversion import MeanReversionStrategy
from strategies.base_strategy import SignalType


@pytest.fixture
def sample_ohlcv():
    """Create sample OHLCV data for testing."""
    np.random.seed(42)
    
    # Generate synthetic price data with trend
    n_bars = 500
    base_price = 1.1000
    
    # Create trending data
    trend = np.linspace(0, 0.02, n_bars)  # 2% uptrend
    noise = np.random.normal(0, 0.001, n_bars)
    returns = trend + noise
    
    prices = base_price * (1 + returns)
    
    # Create OHLC from close prices
    data = pd.DataFrame({
        'open': prices * (1 + np.random.uniform(-0.0005, 0.0005, n_bars)),
        'high': prices * (1 + np.random.uniform(0, 0.002, n_bars)),
        'low': prices * (1 - np.random.uniform(0, 0.002, n_bars)),
        'close': prices,
        'volume': np.random.uniform(1000, 10000, n_bars)
    })
    
    # Ensure high is highest and low is lowest
    data['high'] = data[['open', 'high', 'close']].max(axis=1)
    data['low'] = data[['open', 'low', 'close']].min(axis=1)
    
    return data


@pytest.fixture
def confluence_config():
    """Load ConfluenceFlow strategy configuration."""
    return {
        "name": "confluence_flow",
        "enabled": True,
        "timeframe": "4H",
        "entry": {
            "liquidity_sweep": {
                "enabled": True,
                "lookback_periods": 50,
                "sweep_threshold_pips": 5
            },
            "reversal_candle": {
                "min_body_size": 0.6,
                "rejection_wick_ratio": 1.5
            },
            "confluence_zone": {
                "sr_levels": {
                    "enabled": True,
                    "lookback_days": 90,
                    "touch_tolerance_pips": 10,
                    "min_touches": 3
                },
                "fibonacci": {
                    "enabled": True,
                    "levels": [0.382, 0.5, 0.618, 0.786],
                    "tolerance_pips": 10,
                    "swing_lookback": 100
                },
                "moving_averages": {
                    "enabled": True,
                    "periods": [50, 100, 200],
                    "ma_type": "EMA",
                    "touch_tolerance_pips": 5
                },
                "min_confluence_score": 2
            },
            "regime_filter": {
                "enabled": False,  # Disable for testing
                "method": "hmm",
                "hmm": {
                    "states": ["low_vol", "trending", "high_vol"],
                    "allowed_states": ["trending"]
                }
            }
        },
        "exit": {
            "stop_loss": {
                "method": "atr",
                "atr_period": 14,
                "atr_multiplier": 1.2,
                "min_rr_ratio": 2.5
            },
            "trailing_stop": {
                "enabled": True,
                "atr_multiplier": 1.8
            }
        }
    }


@pytest.fixture
def mean_reversion_config():
    """Load Mean Reversion strategy configuration."""
    return {
        "name": "mean_reversion",
        "enabled": True,
        "timeframe": "1H",
        "entry": {
            "bollinger_bands": {
                "period": 20,
                "std_dev": 2.0,
                "entry_level": 2.0
            },
            "rsi": {
                "period": 14,
                "oversold": 30,
                "overbought": 70
            },
            "regime_filter": {
                "enabled": False,  # Disable for testing
                "method": "volatility",
                "allowed_regimes": ["low_vol", "ranging"]
            }
        },
        "exit": {
            "targets": [
                {"percentage": 50, "trigger": "middle_band"},
                {"percentage": 50, "trigger": "opposite_band"}
            ],
            "stop_loss": {
                "method": "atr",
                "atr_multiplier": 2.0
            }
        }
    }


class TestConfluenceFlowStrategy:
    """Test ConfluenceFlow strategy."""
    
    def test_strategy_initialization(self, confluence_config):
        """Test strategy initializes correctly."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        assert strategy.name == "confluence_flow"
        assert strategy.enabled is True
        assert strategy.sweep_lookback == 50
        assert strategy.min_confluence_score == 2
    
    def test_signal_generation_basic(self, confluence_config, sample_ohlcv):
        """Test basic signal generation."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        signal = strategy.generate_signal(sample_ohlcv, "EUR/USD")
        
        assert signal is not None
        assert signal.signal_type in [SignalType.LONG, SignalType.SHORT, SignalType.NONE]
        assert 0 <= signal.confidence <= 1
    
    def test_signal_with_insufficient_data(self, confluence_config):
        """Test signal generation with insufficient data."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        # Create small dataset
        small_data = pd.DataFrame({
            'open': [1.1] * 50,
            'high': [1.101] * 50,
            'low': [1.099] * 50,
            'close': [1.1] * 50,
            'volume': [1000] * 50
        })
        
        signal = strategy.generate_signal(small_data, "EUR/USD")
        
        assert signal.signal_type == SignalType.NONE
        assert signal.metadata.get("reason") == "insufficient_data"
    
    def test_should_trade(self, confluence_config):
        """Test should_trade filter."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        # Normal spread
        assert strategy.should_trade("EUR/USD", {"spread": 0.0001, "max_spread": 0.0008})
        
        # High spread
        assert not strategy.should_trade("EUR/USD", {"spread": 0.0010, "max_spread": 0.0008})
    
    def test_calculate_stop_loss(self, confluence_config, sample_ohlcv):
        """Test stop loss calculation."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        entry_price = 1.1000
        stop_loss_long = strategy.calculate_stop_loss(
            entry_price, SignalType.LONG, sample_ohlcv, pair="EUR/USD"
        )
        stop_loss_short = strategy.calculate_stop_loss(
            entry_price, SignalType.SHORT, sample_ohlcv, pair="EUR/USD"
        )
        
        # LONG: stop should be below entry
        assert stop_loss_long < entry_price
        
        # SHORT: stop should be above entry
        assert stop_loss_short > entry_price
    
    def test_calculate_take_profit(self, confluence_config, sample_ohlcv):
        """Test take profit calculation."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        entry_price = 1.1000
        stop_loss = 1.0950
        
        take_profits = strategy.calculate_take_profit(
            entry_price, stop_loss, SignalType.LONG, sample_ohlcv, pair="EUR/USD"
        )
        
        # Should return multiple targets
        assert len(take_profits) >= 1
        
        # All targets should be above entry for LONG
        for tp in take_profits:
            assert tp > entry_price
    
    def test_risk_reward_ratio(self, confluence_config, sample_ohlcv):
        """Test that signals meet minimum R:R ratio."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        signal = strategy.generate_signal(sample_ohlcv, "EUR/USD")
        
        if signal.signal_type != SignalType.NONE:
            # Check R:R ratio
            rr_ratio = signal.risk_reward_ratio
            assert rr_ratio >= 1.0  # At least 1:1


class TestMeanReversionStrategy:
    """Test Mean Reversion strategy."""
    
    def test_strategy_initialization(self, mean_reversion_config):
        """Test strategy initializes correctly."""
        strategy = MeanReversionStrategy(mean_reversion_config)
        
        assert strategy.name == "mean_reversion"
        assert strategy.enabled is True
        assert strategy.bb_period == 20
        assert strategy.rsi_period == 14
    
    def test_signal_generation_basic(self, mean_reversion_config, sample_ohlcv):
        """Test basic signal generation."""
        strategy = MeanReversionStrategy(mean_reversion_config)
        
        signal = strategy.generate_signal(sample_ohlcv, "EUR/USD")
        
        assert signal is not None
        assert signal.signal_type in [SignalType.LONG, SignalType.SHORT, SignalType.NONE]
        assert 0 <= signal.confidence <= 1
    
    def test_signal_with_oversold_condition(self, mean_reversion_config):
        """Test signal generation with oversold condition."""
        strategy = MeanReversionStrategy(mean_reversion_config)
        
        # Create oversold scenario
        n_bars = 200
        prices = np.linspace(1.1000, 1.0900, n_bars)  # Downtrend
        
        data = pd.DataFrame({
            'open': prices,
            'high': prices * 1.001,
            'low': prices * 0.999,
            'close': prices,
            'volume': [1000] * n_bars
        })
        
        signal = strategy.generate_signal(data, "EUR/USD")
        
        # Should potentially generate LONG signal or NONE
        assert signal.signal_type in [SignalType.LONG, SignalType.NONE]
    
    def test_signal_with_overbought_condition(self, mean_reversion_config):
        """Test signal generation with overbought condition."""
        strategy = MeanReversionStrategy(mean_reversion_config)
        
        # Create overbought scenario
        n_bars = 200
        prices = np.linspace(1.1000, 1.1100, n_bars)  # Uptrend
        
        data = pd.DataFrame({
            'open': prices,
            'high': prices * 1.001,
            'low': prices * 0.999,
            'close': prices,
            'volume': [1000] * n_bars
        })
        
        signal = strategy.generate_signal(data, "EUR/USD")
        
        # Should potentially generate SHORT signal or NONE
        assert signal.signal_type in [SignalType.SHORT, SignalType.NONE]
    
    def test_calculate_stop_loss(self, mean_reversion_config, sample_ohlcv):
        """Test stop loss calculation."""
        strategy = MeanReversionStrategy(mean_reversion_config)
        
        entry_price = 1.1000
        stop_loss_long = strategy.calculate_stop_loss(
            entry_price, SignalType.LONG, sample_ohlcv, pair="EUR/USD"
        )
        stop_loss_short = strategy.calculate_stop_loss(
            entry_price, SignalType.SHORT, sample_ohlcv, pair="EUR/USD"
        )
        
        # LONG: stop should be below entry
        assert stop_loss_long < entry_price
        
        # SHORT: stop should be above entry
        assert stop_loss_short > entry_price
    
    def test_calculate_take_profit(self, mean_reversion_config, sample_ohlcv):
        """Test take profit calculation."""
        strategy = MeanReversionStrategy(mean_reversion_config)
        
        entry_price = 1.1000
        stop_loss = 1.0950
        
        take_profits = strategy.calculate_take_profit(
            entry_price, stop_loss, SignalType.LONG, sample_ohlcv,
            middle_band=1.1020, upper_band=1.1040, lower_band=1.0980,
            pair="EUR/USD"
        )
        
        # Should return targets
        assert len(take_profits) >= 1
        
        # Targets should be above entry for LONG
        for tp in take_profits:
            assert tp > entry_price


class TestStrategyComparison:
    """Compare strategies side-by-side."""
    
    def test_both_strategies_run(self, confluence_config, mean_reversion_config, sample_ohlcv):
        """Test that both strategies can run on same data."""
        cf_strategy = ConfluenceFlowStrategy(confluence_config)
        mr_strategy = MeanReversionStrategy(mean_reversion_config)
        
        cf_signal = cf_strategy.generate_signal(sample_ohlcv, "EUR/USD")
        mr_signal = mr_strategy.generate_signal(sample_ohlcv, "EUR/USD")
        
        # Both should return valid signals (even if NONE)
        assert cf_signal is not None
        assert mr_signal is not None
    
    def test_strategies_have_different_logic(
        self, confluence_config, mean_reversion_config, sample_ohlcv
    ):
        """Test that strategies can produce different signals."""
        cf_strategy = ConfluenceFlowStrategy(confluence_config)
        mr_strategy = MeanReversionStrategy(mean_reversion_config)
        
        # Run on multiple time periods
        signals_match = 0
        total_comparisons = 0
        
        for i in range(250, min(len(sample_ohlcv), 400), 20):
            data_subset = sample_ohlcv.iloc[:i]
            
            cf_signal = cf_strategy.generate_signal(data_subset, "EUR/USD")
            mr_signal = mr_strategy.generate_signal(data_subset, "EUR/USD")
            
            if cf_signal.signal_type != SignalType.NONE or mr_signal.signal_type != SignalType.NONE:
                total_comparisons += 1
                if cf_signal.signal_type == mr_signal.signal_type:
                    signals_match += 1
        
        # Strategies should not always agree (they have different logic)
        if total_comparisons > 0:
            agreement_rate = signals_match / total_comparisons
            # Allow some agreement, but not 100%
            assert agreement_rate < 1.0 or total_comparisons < 3


class TestSignalValidation:
    """Test signal validation logic."""
    
    def test_valid_signal_structure(self, confluence_config, sample_ohlcv):
        """Test that signals have valid structure."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        signal = strategy.generate_signal(sample_ohlcv, "EUR/USD")
        
        # Check required attributes exist
        assert hasattr(signal, 'signal_type')
        assert hasattr(signal, 'entry_price')
        assert hasattr(signal, 'stop_loss')
        assert hasattr(signal, 'take_profit')
        assert hasattr(signal, 'confidence')
        assert hasattr(signal, 'metadata')
        
        # Check types
        assert isinstance(signal.signal_type, SignalType)
        assert isinstance(signal.entry_price, (int, float))
        assert isinstance(signal.stop_loss, (int, float))
        assert isinstance(signal.take_profit, list)
        assert isinstance(signal.confidence, (int, float))
        assert isinstance(signal.metadata, dict)
    
    def test_signal_stop_loss_direction(self, confluence_config, sample_ohlcv):
        """Test that stop loss is on correct side of entry."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        # Generate multiple signals
        for i in range(250, min(len(sample_ohlcv), 400), 30):
            data_subset = sample_ohlcv.iloc[:i]
            signal = strategy.generate_signal(data_subset, "EUR/USD")
            
            if signal.signal_type == SignalType.LONG:
                assert signal.stop_loss < signal.entry_price, \
                    "LONG signal should have stop loss below entry"
            elif signal.signal_type == SignalType.SHORT:
                assert signal.stop_loss > signal.entry_price, \
                    "SHORT signal should have stop loss above entry"
    
    def test_signal_take_profit_direction(self, confluence_config, sample_ohlcv):
        """Test that take profits are on correct side of entry."""
        strategy = ConfluenceFlowStrategy(confluence_config)
        
        # Generate multiple signals
        for i in range(250, min(len(sample_ohlcv), 400), 30):
            data_subset = sample_ohlcv.iloc[:i]
            signal = strategy.generate_signal(data_subset, "EUR/USD")
            
            if signal.signal_type == SignalType.LONG:
                for tp in signal.take_profit:
                    assert tp > signal.entry_price, \
                        "LONG signal should have take profits above entry"
            elif signal.signal_type == SignalType.SHORT:
                for tp in signal.take_profit:
                    assert tp < signal.entry_price, \
                        "SHORT signal should have take profits below entry"
