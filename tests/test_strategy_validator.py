"""
Unit tests for strategy validator.
"""

import pytest
import pandas as pd
import numpy as np

from strategies.confluence_flow import ConfluenceFlowStrategy
from strategies.mean_reversion import MeanReversionStrategy
from strategies.strategy_validator import StrategyValidator, validate_all_strategies


@pytest.fixture
def sample_ohlcv():
    """Create sample OHLCV data for testing."""
    np.random.seed(42)
    
    n_bars = 500
    base_price = 1.1000
    
    # Generate realistic price data
    returns = np.random.normal(0, 0.001, n_bars)
    prices = base_price * np.exp(np.cumsum(returns))
    
    data = pd.DataFrame({
        'open': prices * (1 + np.random.uniform(-0.0005, 0.0005, n_bars)),
        'high': prices * (1 + np.random.uniform(0, 0.002, n_bars)),
        'low': prices * (1 - np.random.uniform(0, 0.002, n_bars)),
        'close': prices,
        'volume': np.random.uniform(1000, 10000, n_bars)
    })
    
    data['high'] = data[['open', 'high', 'close']].max(axis=1)
    data['low'] = data[['open', 'low', 'close']].min(axis=1)
    
    return data


@pytest.fixture
def test_strategy_config():
    """Create test strategy configuration."""
    return {
        "name": "test_strategy",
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
                "sr_levels": {"enabled": True, "lookback_days": 90, "min_touches": 2},
                "fibonacci": {"enabled": True},
                "moving_averages": {"enabled": True, "periods": [50, 200], "ma_type": "EMA"},
                "min_confluence_score": 2
            },
            "regime_filter": {"enabled": False}
        },
        "exit": {
            "stop_loss": {"method": "atr", "atr_period": 14, "atr_multiplier": 1.2},
            "trailing_stop": {"enabled": True, "atr_multiplier": 1.8}
        }
    }


class TestStrategyValidator:
    """Test strategy validator functionality."""
    
    def test_validator_initialization(self):
        """Test validator initializes correctly."""
        validator = StrategyValidator(min_rr_ratio=1.5)
        
        assert validator.min_rr_ratio == 1.5
    
    def test_validate_strategy_basic(self, test_strategy_config, sample_ohlcv):
        """Test basic strategy validation."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        result = validator.validate_strategy(strategy, sample_ohlcv, "EUR/USD")
        
        assert result is not None
        assert hasattr(result, 'passed')
        assert hasattr(result, 'errors')
        assert hasattr(result, 'warnings')
        assert hasattr(result, 'metrics')
        
        assert isinstance(result.passed, bool)
        assert isinstance(result.errors, list)
        assert isinstance(result.warnings, list)
        assert isinstance(result.metrics, dict)
    
    def test_lookahead_bias_check(self, test_strategy_config, sample_ohlcv):
        """Test lookahead bias detection."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        errors = validator._check_lookahead_bias(strategy, sample_ohlcv, "EUR/USD")
        
        # Should not have lookahead bias if implemented correctly
        assert isinstance(errors, list)
    
    def test_validate_signals(self, test_strategy_config, sample_ohlcv):
        """Test signal validation."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        errors, warnings = validator._validate_signals(strategy, sample_ohlcv, "EUR/USD")
        
        assert isinstance(errors, list)
        assert isinstance(warnings, list)
    
    def test_validate_risk_reward(self, test_strategy_config, sample_ohlcv):
        """Test risk/reward validation."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        errors, metrics = validator._validate_risk_reward(strategy, sample_ohlcv, "EUR/USD")
        
        assert isinstance(errors, list)
        assert isinstance(metrics, dict)
    
    def test_edge_cases(self, test_strategy_config, sample_ohlcv):
        """Test edge case handling."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        errors = validator._test_edge_cases(strategy, sample_ohlcv, "EUR/USD")
        
        assert isinstance(errors, list)
    
    def test_position_sizing_validation(self, test_strategy_config, sample_ohlcv):
        """Test position sizing validation."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        errors = validator._validate_position_sizing(strategy, sample_ohlcv, "EUR/USD")
        
        assert isinstance(errors, list)


class TestMultipleStrategiesValidation:
    """Test validation of multiple strategies."""
    
    def test_validate_all_strategies(self, sample_ohlcv):
        """Test validating multiple strategies at once."""
        # Create strategy configs
        cf_config = {
            "name": "confluence_flow",
            "enabled": True,
            "timeframe": "4H",
            "entry": {
                "liquidity_sweep": {"enabled": True, "lookback_periods": 50, "sweep_threshold_pips": 5},
                "reversal_candle": {"min_body_size": 0.6, "rejection_wick_ratio": 1.5},
                "confluence_zone": {
                    "sr_levels": {"enabled": True},
                    "fibonacci": {"enabled": True},
                    "moving_averages": {"enabled": True, "periods": [50, 200]},
                    "min_confluence_score": 2
                },
                "regime_filter": {"enabled": False}
            },
            "exit": {
                "stop_loss": {"atr_multiplier": 1.2},
                "trailing_stop": {"enabled": True}
            }
        }
        
        mr_config = {
            "name": "mean_reversion",
            "enabled": True,
            "timeframe": "1H",
            "entry": {
                "bollinger_bands": {"period": 20, "std_dev": 2.0},
                "rsi": {"period": 14, "oversold": 30, "overbought": 70},
                "regime_filter": {"enabled": False}
            },
            "exit": {
                "stop_loss": {"atr_multiplier": 2.0}
            }
        }
        
        strategies = [
            ConfluenceFlowStrategy(cf_config),
            MeanReversionStrategy(mr_config)
        ]
        
        results = validate_all_strategies(strategies, sample_ohlcv, "EUR/USD")
        
        assert isinstance(results, dict)
        assert len(results) == 2
        assert "confluence_flow" in results
        assert "mean_reversion" in results


class TestValidationReporting:
    """Test validation report generation."""
    
    def test_validation_result_structure(self):
        """Test ValidationResult structure."""
        from strategies.strategy_validator import ValidationResult
        
        result = ValidationResult(
            passed=True,
            errors=[],
            warnings=["Test warning"],
            metrics={"avg_rr_ratio": 2.5}
        )
        
        assert result.passed is True
        assert len(result.errors) == 0
        assert len(result.warnings) == 1
        assert result.metrics["avg_rr_ratio"] == 2.5
    
    def test_validation_result_with_errors(self):
        """Test ValidationResult with errors."""
        from strategies.strategy_validator import ValidationResult
        
        result = ValidationResult(
            passed=False,
            errors=["Error 1", "Error 2"],
            warnings=[],
            metrics={}
        )
        
        assert result.passed is False
        assert len(result.errors) == 2


class TestSpecificValidationScenarios:
    """Test specific validation scenarios."""
    
    def test_insufficient_data_handling(self, test_strategy_config):
        """Test validation with insufficient data."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        # Create very small dataset
        small_data = pd.DataFrame({
            'open': [1.1] * 50,
            'high': [1.101] * 50,
            'low': [1.099] * 50,
            'close': [1.1] * 50,
            'volume': [1000] * 50
        })
        
        # Should not crash, might have warnings
        result = validator.validate_strategy(strategy, small_data, "EUR/USD")
        
        assert result is not None
    
    def test_flat_price_data_handling(self, test_strategy_config):
        """Test validation with flat price data."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        # Create flat price data
        flat_data = pd.DataFrame({
            'open': [1.1] * 300,
            'high': [1.1] * 300,
            'low': [1.1] * 300,
            'close': [1.1] * 300,
            'volume': [1000] * 300
        })
        
        # Should handle gracefully
        result = validator.validate_strategy(strategy, flat_data, "EUR/USD")
        
        assert result is not None
        # Strategy should not generate signals on flat data
        if result.metrics.get("total_signals", 0) > 0:
            # If it does generate signals, they should be rejected
            assert not result.passed or "flat" in str(result.warnings).lower()
    
    def test_extreme_volatility_handling(self, test_strategy_config):
        """Test validation with extreme volatility."""
        strategy = ConfluenceFlowStrategy(test_strategy_config)
        validator = StrategyValidator()
        
        # Create highly volatile data
        np.random.seed(42)
        n_bars = 300
        prices = 1.1 + np.cumsum(np.random.normal(0, 0.01, n_bars))  # High volatility
        
        volatile_data = pd.DataFrame({
            'open': prices * 0.99,
            'high': prices * 1.02,
            'low': prices * 0.98,
            'close': prices,
            'volume': [1000] * n_bars
        })
        
        # Should handle without crashing
        result = validator.validate_strategy(strategy, volatile_data, "EUR/USD")
        
        assert result is not None
