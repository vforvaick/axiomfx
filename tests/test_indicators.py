"""
Unit tests for technical indicators.
"""

import pytest
import pandas as pd
import numpy as np
from strategies.indicators import TechnicalIndicators


@pytest.fixture
def sample_ohlcv():
    """Create sample OHLCV data for testing."""
    np.random.seed(42)
    
    # Generate synthetic price data
    n_bars = 300
    base_price = 1.1000
    
    returns = np.random.normal(0, 0.001, n_bars)
    prices = base_price * np.exp(np.cumsum(returns))
    
    # Create OHLC from close prices with some variance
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


class TestATR:
    """Test Average True Range calculation."""
    
    def test_atr_basic(self, sample_ohlcv):
        """Test basic ATR calculation."""
        atr = TechnicalIndicators.atr(sample_ohlcv, period=14)
        
        assert isinstance(atr, pd.Series)
        assert len(atr) == len(sample_ohlcv)
        assert not atr.isna().all()
        assert (atr >= 0).all()
    
    def test_atr_values_reasonable(self, sample_ohlcv):
        """Test that ATR values are reasonable."""
        atr = TechnicalIndicators.atr(sample_ohlcv, period=14)
        
        # ATR should be positive
        atr_valid = atr.dropna()
        assert (atr_valid > 0).all()
        
        # ATR should be much smaller than price
        avg_price = sample_ohlcv['close'].mean()
        avg_atr = atr.mean()
        assert avg_atr < avg_price * 0.1  # ATR < 10% of price
    
    def test_atr_period_effect(self, sample_ohlcv):
        """Test that longer periods smooth ATR more."""
        atr_short = TechnicalIndicators.atr(sample_ohlcv, period=7)
        atr_long = TechnicalIndicators.atr(sample_ohlcv, period=28)
        
        # Longer period should have less variance
        std_short = atr_short.dropna().std()
        std_long = atr_long.dropna().std()
        assert std_long < std_short


class TestEMA:
    """Test Exponential Moving Average calculation."""
    
    def test_ema_basic(self, sample_ohlcv):
        """Test basic EMA calculation."""
        ema = TechnicalIndicators.ema(sample_ohlcv['close'], period=20)
        
        assert isinstance(ema, pd.Series)
        assert len(ema) == len(sample_ohlcv)
        assert not ema.isna().all()
    
    def test_ema_follows_price(self, sample_ohlcv):
        """Test that EMA follows price."""
        ema = TechnicalIndicators.ema(sample_ohlcv['close'], period=20)
        
        # EMA should be close to price
        price = sample_ohlcv['close']
        diff = (ema - price).dropna()
        
        # Most differences should be less than 1% of price
        assert (diff.abs() < price.mean() * 0.01).mean() > 0.9


class TestRSI:
    """Test Relative Strength Index calculation."""
    
    def test_rsi_basic(self, sample_ohlcv):
        """Test basic RSI calculation."""
        rsi = TechnicalIndicators.rsi(sample_ohlcv['close'], period=14)
        
        assert isinstance(rsi, pd.Series)
        assert len(rsi) == len(sample_ohlcv)
    
    def test_rsi_range(self, sample_ohlcv):
        """Test that RSI is in valid range [0, 100]."""
        rsi = TechnicalIndicators.rsi(sample_ohlcv['close'], period=14)
        rsi_valid = rsi.dropna()
        
        assert (rsi_valid >= 0).all()
        assert (rsi_valid <= 100).all()
    
    def test_rsi_extreme_values(self):
        """Test RSI with extreme price movements."""
        # Uptrend: RSI should be high
        uptrend = pd.Series([100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110] * 5)
        rsi_up = TechnicalIndicators.rsi(uptrend, period=14)
        assert rsi_up.iloc[-1] > 70
        
        # Downtrend: RSI should be low
        downtrend = pd.Series([110, 109, 108, 107, 106, 105, 104, 103, 102, 101, 100] * 5)
        rsi_down = TechnicalIndicators.rsi(downtrend, period=14)
        assert rsi_down.iloc[-1] < 30


class TestADX:
    """Test Average Directional Index calculation."""
    
    def test_adx_basic(self, sample_ohlcv):
        """Test basic ADX calculation."""
        adx = TechnicalIndicators.adx(sample_ohlcv, period=14)
        
        assert isinstance(adx, pd.Series)
        assert len(adx) == len(sample_ohlcv)
    
    def test_adx_range(self, sample_ohlcv):
        """Test that ADX is in valid range [0, 100]."""
        adx = TechnicalIndicators.adx(sample_ohlcv, period=14)
        adx_valid = adx.dropna()
        
        assert (adx_valid >= 0).all()
        assert (adx_valid <= 100).all()


class TestBollingerBands:
    """Test Bollinger Bands calculation."""
    
    def test_bb_basic(self, sample_ohlcv):
        """Test basic Bollinger Bands calculation."""
        upper, middle, lower = TechnicalIndicators.bollinger_bands(
            sample_ohlcv['close'], period=20, std_dev=2.0
        )
        
        assert isinstance(upper, pd.Series)
        assert isinstance(middle, pd.Series)
        assert isinstance(lower, pd.Series)
        assert len(upper) == len(sample_ohlcv)
    
    def test_bb_order(self, sample_ohlcv):
        """Test that upper > middle > lower."""
        upper, middle, lower = TechnicalIndicators.bollinger_bands(
            sample_ohlcv['close'], period=20, std_dev=2.0
        )
        
        # Drop NaN values
        valid_idx = ~(upper.isna() | middle.isna() | lower.isna())
        upper_valid = upper[valid_idx]
        middle_valid = middle[valid_idx]
        lower_valid = lower[valid_idx]
        
        assert (upper_valid >= middle_valid).all()
        assert (middle_valid >= lower_valid).all()
    
    def test_bb_contains_price(self, sample_ohlcv):
        """Test that most prices are within bands."""
        upper, middle, lower = TechnicalIndicators.bollinger_bands(
            sample_ohlcv['close'], period=20, std_dev=2.0
        )
        
        price = sample_ohlcv['close']
        valid_idx = ~(upper.isna() | lower.isna())
        
        within_bands = (price[valid_idx] <= upper[valid_idx]) & (price[valid_idx] >= lower[valid_idx])
        
        # With 2 std dev, ~95% of prices should be within bands
        assert within_bands.mean() > 0.90


class TestFibonacciRetracements:
    """Test Fibonacci retracement levels."""
    
    def test_fib_basic(self):
        """Test basic Fibonacci calculation."""
        high = 1.2000
        low = 1.1000
        
        levels = TechnicalIndicators.fibonacci_retracements(high, low, direction="up")
        
        assert isinstance(levels, dict)
        assert "0.618" in levels
        assert "0.786" in levels
    
    def test_fib_levels_order_uptrend(self):
        """Test Fibonacci levels are in correct order for uptrend."""
        high = 1.2000
        low = 1.1000
        
        levels = TechnicalIndicators.fibonacci_retracements(high, low, direction="up")
        
        # In uptrend: 0% should be at high, 100% at low
        assert levels["0.0"] == high
        assert levels["1.0"] == low
        assert levels["0.618"] < high
        assert levels["0.618"] > low
    
    def test_fib_levels_order_downtrend(self):
        """Test Fibonacci levels are in correct order for downtrend."""
        high = 1.2000
        low = 1.1000
        
        levels = TechnicalIndicators.fibonacci_retracements(high, low, direction="down")
        
        # In downtrend: 0% should be at low, 100% at high
        assert levels["0.0"] == low
        assert levels["1.0"] == high


class TestSwingPoints:
    """Test swing point identification."""
    
    def test_swing_points_basic(self, sample_ohlcv):
        """Test basic swing point detection."""
        swing_highs, swing_lows = TechnicalIndicators.identify_swing_points(
            sample_ohlcv, lookback=5
        )
        
        assert isinstance(swing_highs, pd.Series)
        assert isinstance(swing_lows, pd.Series)
        assert len(swing_highs) == len(sample_ohlcv)
        assert len(swing_lows) == len(sample_ohlcv)
    
    def test_swing_points_are_boolean(self, sample_ohlcv):
        """Test that swing points are boolean series."""
        swing_highs, swing_lows = TechnicalIndicators.identify_swing_points(
            sample_ohlcv, lookback=5
        )
        
        assert swing_highs.dtype == bool
        assert swing_lows.dtype == bool
    
    def test_swing_points_exist(self, sample_ohlcv):
        """Test that some swing points are detected."""
        swing_highs, swing_lows = TechnicalIndicators.identify_swing_points(
            sample_ohlcv, lookback=5
        )
        
        # Should find at least a few swing points in 300 bars
        assert swing_highs.sum() > 0
        assert swing_lows.sum() > 0


class TestSupportResistance:
    """Test support and resistance detection."""
    
    def test_sr_basic(self, sample_ohlcv):
        """Test basic S/R detection."""
        support, resistance = TechnicalIndicators.detect_support_resistance(
            sample_ohlcv, lookback=100, tolerance_pct=0.001, min_touches=2
        )
        
        assert isinstance(support, list)
        assert isinstance(resistance, list)
    
    def test_sr_levels_are_numbers(self, sample_ohlcv):
        """Test that S/R levels are valid numbers."""
        support, resistance = TechnicalIndicators.detect_support_resistance(
            sample_ohlcv, lookback=100, tolerance_pct=0.001, min_touches=2
        )
        
        for level in support:
            assert isinstance(level, (int, float))
            assert level > 0
        
        for level in resistance:
            assert isinstance(level, (int, float))
            assert level > 0


class TestLiquiditySweep:
    """Test liquidity sweep detection."""
    
    def test_liquidity_sweep_basic(self, sample_ohlcv):
        """Test basic liquidity sweep detection."""
        sweep_detected, direction, price = TechnicalIndicators.detect_liquidity_sweep(
            sample_ohlcv, lookback=50, sweep_threshold_pips=5.0, pip_value=0.0001
        )
        
        assert isinstance(sweep_detected, bool)
        assert direction in ["bullish", "bearish", None]
        assert price is None or isinstance(price, (int, float))


class TestReversalCandle:
    """Test reversal candle detection."""
    
    def test_reversal_candle_basic(self, sample_ohlcv):
        """Test basic reversal candle detection."""
        direction, confidence = TechnicalIndicators.detect_reversal_candle(
            sample_ohlcv, min_body_ratio=0.6, rejection_wick_ratio=1.5
        )
        
        assert direction in ["bullish", "bearish", None]
        assert 0 <= confidence <= 1
    
    def test_bullish_reversal_candle(self):
        """Test detection of bullish reversal candle."""
        # Create clear bullish reversal (hammer)
        data = pd.DataFrame({
            'open': [1.1000, 1.1000, 1.1000, 1.0950],
            'high': [1.1020, 1.1020, 1.1020, 1.1010],
            'low': [1.0980, 1.0980, 1.0980, 1.0900],  # Long lower wick
            'close': [1.1000, 1.1000, 1.1000, 1.1005],
            'volume': [1000, 1000, 1000, 1000]
        })
        
        direction, confidence = TechnicalIndicators.detect_reversal_candle(
            data, min_body_ratio=0.5, rejection_wick_ratio=1.5
        )
        
        assert direction == "bullish"
        assert confidence > 0
    
    def test_bearish_reversal_candle(self):
        """Test detection of bearish reversal candle."""
        # Create clear bearish reversal (shooting star)
        data = pd.DataFrame({
            'open': [1.1000, 1.1000, 1.1000, 1.1005],
            'high': [1.1020, 1.1020, 1.1020, 1.1100],  # Long upper wick
            'low': [1.0980, 1.0980, 1.0980, 1.0990],
            'close': [1.1000, 1.1000, 1.1000, 1.0995],
            'volume': [1000, 1000, 1000, 1000]
        })
        
        direction, confidence = TechnicalIndicators.detect_reversal_candle(
            data, min_body_ratio=0.5, rejection_wick_ratio=1.5
        )
        
        assert direction == "bearish"
        assert confidence > 0


class TestVolatilityPercentile:
    """Test volatility percentile calculation."""
    
    def test_volatility_percentile_basic(self, sample_ohlcv):
        """Test basic volatility percentile calculation."""
        percentile = TechnicalIndicators.calculate_volatility_percentile(
            sample_ohlcv, period=14, lookback=100
        )
        
        assert isinstance(percentile, float)
        assert 0 <= percentile <= 100
    
    def test_volatility_percentile_range(self, sample_ohlcv):
        """Test volatility percentile is in valid range."""
        percentile = TechnicalIndicators.calculate_volatility_percentile(
            sample_ohlcv, period=14, lookback=100
        )
        
        # Should be somewhere in the range, not at extremes every time
        assert 0 <= percentile <= 100


class TestPipValue:
    """Test pip value calculation."""
    
    def test_pip_value_major_pairs(self):
        """Test pip values for major FX pairs."""
        # Most major pairs
        assert TechnicalIndicators.calculate_pip_value("EUR/USD") == 0.0001
        assert TechnicalIndicators.calculate_pip_value("GBP/USD") == 0.0001
        assert TechnicalIndicators.calculate_pip_value("EURUSD") == 0.0001
        
        # JPY pairs
        assert TechnicalIndicators.calculate_pip_value("USD/JPY") == 0.01
        assert TechnicalIndicators.calculate_pip_value("USDJPY") == 0.01
        assert TechnicalIndicators.calculate_pip_value("EUR/JPY") == 0.01
