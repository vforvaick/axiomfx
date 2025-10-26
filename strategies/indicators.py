"""
Technical Indicator Library for AxiomFX.

Optimized for vectorized operations using numpy and pandas.
Includes all indicators needed for ConfluenceFlow and Mean Reversion strategies.
"""

from typing import Dict, List, Optional, Tuple

import pandas as pd
import numpy as np
from scipy.signal import find_peaks, argrelextrema


class TechnicalIndicators:
    """
    Collection of technical indicators optimized for trading strategies.
    
    All methods are static and designed for vectorized operations.
    """
    
    @staticmethod
    def atr(
        ohlcv: pd.DataFrame,
        period: int = 14
    ) -> pd.Series:
        """
        Calculate Average True Range (ATR).
        
        ATR measures market volatility by decomposing the entire range of an asset price.
        
        Args:
            ohlcv: OHLCV dataframe with columns [high, low, close]
            period: Number of periods for ATR calculation
            
        Returns:
            ATR series
            
        Formula:
            TR = max[(H-L), abs(H-C_prev), abs(L-C_prev)]
            ATR = EMA(TR, period)
        """
        high = ohlcv["high"]
        low = ohlcv["low"]
        close = ohlcv["close"]
        
        # True Range components
        tr1 = high - low  # High - Low
        tr2 = np.abs(high - close.shift(1))  # |High - Previous Close|
        tr3 = np.abs(low - close.shift(1))  # |Low - Previous Close|
        
        # True Range is the maximum of the three
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        # ATR is the rolling mean of True Range
        atr = tr.rolling(window=period, min_periods=period).mean()
        
        return atr
    
    @staticmethod
    def ema(
        series: pd.Series,
        period: int
    ) -> pd.Series:
        """
        Calculate Exponential Moving Average (EMA).
        
        EMA gives more weight to recent prices, making it more responsive.
        
        Args:
            series: Price series
            period: Number of periods for EMA
            
        Returns:
            EMA series
            
        Formula:
            EMA_t = (Price_t × α) + (EMA_{t-1} × (1 - α))
            where α = 2 / (period + 1)
        """
        return series.ewm(span=period, adjust=False, min_periods=period).mean()
    
    @staticmethod
    def sma(
        series: pd.Series,
        period: int
    ) -> pd.Series:
        """
        Calculate Simple Moving Average (SMA).
        
        Args:
            series: Price series
            period: Number of periods for SMA
            
        Returns:
            SMA series
        """
        return series.rolling(window=period, min_periods=period).mean()
    
    @staticmethod
    def rsi(
        series: pd.Series,
        period: int = 14
    ) -> pd.Series:
        """
        Calculate Relative Strength Index (RSI).
        
        RSI measures the speed and magnitude of price changes.
        
        Args:
            series: Price series
            period: Number of periods for RSI calculation
            
        Returns:
            RSI series (0-100)
            
        Formula:
            RS = Average Gain / Average Loss
            RSI = 100 - (100 / (1 + RS))
        """
        # Calculate price changes
        delta = series.diff()
        
        # Separate gains and losses
        gains = delta.where(delta > 0, 0.0)
        losses = -delta.where(delta < 0, 0.0)
        
        # Calculate average gains and losses using Wilder's smoothing
        avg_gains = gains.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
        avg_losses = losses.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
        
        # Calculate RS and RSI
        rs = avg_gains / avg_losses
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    @staticmethod
    def adx(
        ohlcv: pd.DataFrame,
        period: int = 14
    ) -> pd.Series:
        """
        Calculate Average Directional Index (ADX).
        
        ADX measures trend strength regardless of direction.
        
        Args:
            ohlcv: OHLCV dataframe with columns [high, low, close]
            period: Number of periods for ADX calculation
            
        Returns:
            ADX series (0-100)
            
        Formula:
            +DM = max(H_t - H_{t-1}, 0)
            -DM = max(L_{t-1} - L_t, 0)
            +DI = 100 × (+DM / ATR)
            -DI = 100 × (-DM / ATR)
            DX = 100 × |+DI - -DI| / (+DI + -DI)
            ADX = EMA(DX, period)
        """
        high = ohlcv["high"]
        low = ohlcv["low"]
        close = ohlcv["close"]
        
        # Calculate directional movements
        high_diff = high.diff()
        low_diff = -low.diff()
        
        # +DM and -DM
        plus_dm = pd.Series(0.0, index=ohlcv.index)
        minus_dm = pd.Series(0.0, index=ohlcv.index)
        
        # +DM when high difference > low difference
        plus_dm[high_diff > low_diff] = high_diff[high_diff > low_diff]
        plus_dm[plus_dm < 0] = 0
        
        # -DM when low difference > high difference
        minus_dm[low_diff > high_diff] = low_diff[low_diff > high_diff]
        minus_dm[minus_dm < 0] = 0
        
        # Calculate True Range
        atr = TechnicalIndicators.atr(ohlcv, period)
        
        # Smooth DMs
        plus_dm_smooth = plus_dm.rolling(window=period, min_periods=period).mean()
        minus_dm_smooth = minus_dm.rolling(window=period, min_periods=period).mean()
        
        # Calculate DIs
        plus_di = 100 * (plus_dm_smooth / atr)
        minus_di = 100 * (minus_dm_smooth / atr)
        
        # Calculate DX
        dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di)
        
        # Calculate ADX (smoothed DX)
        adx = dx.rolling(window=period, min_periods=period).mean()
        
        return adx
    
    @staticmethod
    def bollinger_bands(
        series: pd.Series,
        period: int = 20,
        std_dev: float = 2.0
    ) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        Calculate Bollinger Bands.
        
        Bollinger Bands measure volatility and potential overbought/oversold levels.
        
        Args:
            series: Price series
            period: Number of periods for moving average
            std_dev: Number of standard deviations for bands
            
        Returns:
            Tuple of (upper_band, middle_band, lower_band)
            
        Formula:
            Middle Band = SMA(price, period)
            Upper Band = Middle Band + (std_dev × σ)
            Lower Band = Middle Band - (std_dev × σ)
        """
        middle_band = series.rolling(window=period, min_periods=period).mean()
        std = series.rolling(window=period, min_periods=period).std()
        
        upper_band = middle_band + (std_dev * std)
        lower_band = middle_band - (std_dev * std)
        
        return upper_band, middle_band, lower_band
    
    @staticmethod
    def fibonacci_retracements(
        high: float,
        low: float,
        direction: str = "up"
    ) -> Dict[str, float]:
        """
        Calculate Fibonacci retracement levels.
        
        Fibonacci levels are used to identify potential support/resistance zones.
        
        Args:
            high: Swing high price
            low: Swing low price
            direction: "up" for uptrend, "down" for downtrend
            
        Returns:
            Dictionary of Fibonacci levels
            
        Levels:
            0.0 (0%), 0.236 (23.6%), 0.382 (38.2%), 0.5 (50%), 
            0.618 (61.8%), 0.786 (78.6%), 1.0 (100%)
        """
        diff = high - low
        
        levels = {
            "0.0": high if direction == "up" else low,
            "0.236": high - (0.236 * diff) if direction == "up" else low + (0.236 * diff),
            "0.382": high - (0.382 * diff) if direction == "up" else low + (0.382 * diff),
            "0.5": high - (0.5 * diff) if direction == "up" else low + (0.5 * diff),
            "0.618": high - (0.618 * diff) if direction == "up" else low + (0.618 * diff),
            "0.786": high - (0.786 * diff) if direction == "up" else low + (0.786 * diff),
            "1.0": low if direction == "up" else high,
        }
        
        return levels
    
    @staticmethod
    def identify_swing_points(
        ohlcv: pd.DataFrame,
        lookback: int = 5
    ) -> Tuple[pd.Series, pd.Series]:
        """
        Identify swing highs and swing lows.
        
        A swing high is a local maximum surrounded by lower highs.
        A swing low is a local minimum surrounded by higher lows.
        
        Args:
            ohlcv: OHLCV dataframe
            lookback: Number of periods to look back/forward
            
        Returns:
            Tuple of (swing_highs, swing_lows) as boolean series
        """
        high = ohlcv["high"].values
        low = ohlcv["low"].values
        
        # Find peaks (swing highs)
        swing_high_indices = argrelextrema(high, np.greater, order=lookback)[0]
        
        # Find troughs (swing lows)
        swing_low_indices = argrelextrema(low, np.less, order=lookback)[0]
        
        # Create boolean series
        swing_highs = pd.Series(False, index=ohlcv.index)
        swing_lows = pd.Series(False, index=ohlcv.index)
        
        swing_highs.iloc[swing_high_indices] = True
        swing_lows.iloc[swing_low_indices] = True
        
        return swing_highs, swing_lows
    
    @staticmethod
    def detect_support_resistance(
        ohlcv: pd.DataFrame,
        lookback: int = 100,
        tolerance_pct: float = 0.001,
        min_touches: int = 3
    ) -> Tuple[List[float], List[float]]:
        """
        Detect support and resistance levels.
        
        Identifies price levels with multiple touches that act as barriers.
        
        Args:
            ohlcv: OHLCV dataframe
            lookback: Number of bars to look back
            tolerance_pct: Tolerance for level matching (0.001 = 0.1%)
            min_touches: Minimum number of touches to qualify as S/R
            
        Returns:
            Tuple of (support_levels, resistance_levels)
        """
        # Use recent data
        recent_data = ohlcv.tail(lookback)
        
        # Get swing points
        swing_highs, swing_lows = TechnicalIndicators.identify_swing_points(
            recent_data, lookback=5
        )
        
        # Extract swing prices
        high_levels = recent_data.loc[swing_highs, "high"].values
        low_levels = recent_data.loc[swing_lows, "low"].values
        
        # Cluster nearby levels
        resistance_levels = TechnicalIndicators._cluster_levels(
            high_levels, tolerance_pct, min_touches
        )
        support_levels = TechnicalIndicators._cluster_levels(
            low_levels, tolerance_pct, min_touches
        )
        
        return support_levels, resistance_levels
    
    @staticmethod
    def _cluster_levels(
        levels: np.ndarray,
        tolerance_pct: float,
        min_touches: int
    ) -> List[float]:
        """
        Cluster price levels that are close together.
        
        Args:
            levels: Array of price levels
            tolerance_pct: Tolerance for clustering
            min_touches: Minimum touches to keep level
            
        Returns:
            List of clustered levels
        """
        if len(levels) == 0:
            return []
        
        # Sort levels
        sorted_levels = np.sort(levels)
        
        clusters = []
        current_cluster = [sorted_levels[0]]
        
        for level in sorted_levels[1:]:
            # Check if level is within tolerance of current cluster mean
            cluster_mean = np.mean(current_cluster)
            if abs(level - cluster_mean) / cluster_mean <= tolerance_pct:
                current_cluster.append(level)
            else:
                # Store cluster if it has enough touches
                if len(current_cluster) >= min_touches:
                    clusters.append(np.mean(current_cluster))
                current_cluster = [level]
        
        # Don't forget the last cluster
        if len(current_cluster) >= min_touches:
            clusters.append(np.mean(current_cluster))
        
        return clusters
    
    @staticmethod
    def detect_liquidity_sweep(
        ohlcv: pd.DataFrame,
        lookback: int = 50,
        sweep_threshold_pips: float = 5.0,
        pip_value: float = 0.0001
    ) -> Tuple[bool, Optional[str], Optional[float]]:
        """
        Detect liquidity sweeps at swing points.
        
        A liquidity sweep occurs when price takes out a recent swing high/low
        and then reverses, indicating stop-loss hunting.
        
        Args:
            ohlcv: OHLCV dataframe
            lookback: Number of bars to look back for swing points
            sweep_threshold_pips: Minimum pips beyond swing point
            pip_value: Value of one pip (0.0001 for most FX pairs)
            
        Returns:
            Tuple of (sweep_detected, direction, sweep_price)
            - sweep_detected: True if sweep found
            - direction: "bullish" or "bearish"
            - sweep_price: Price level that was swept
        """
        if len(ohlcv) < lookback + 10:
            return False, None, None
        
        # Get swing points from historical data (not including last 5 bars)
        historical_data = ohlcv.iloc[:-5]
        swing_highs, swing_lows = TechnicalIndicators.identify_swing_points(
            historical_data, lookback=5
        )
        
        # Get most recent swing high and low
        recent_swing_highs = historical_data.loc[swing_highs, "high"].tail(lookback)
        recent_swing_lows = historical_data.loc[swing_lows, "low"].tail(lookback)
        
        if len(recent_swing_highs) == 0 or len(recent_swing_lows) == 0:
            return False, None, None
        
        last_swing_high = recent_swing_highs.iloc[-1]
        last_swing_low = recent_swing_lows.iloc[-1]
        
        # Check recent price action (last 10 bars)
        recent_bars = ohlcv.tail(10)
        recent_high = recent_bars["high"].max()
        recent_low = recent_bars["low"].min()
        current_close = recent_bars["close"].iloc[-1]
        
        # Bullish sweep: price dips below swing low then recovers
        if recent_low < (last_swing_low - sweep_threshold_pips * pip_value):
            # Check if price has recovered (close above the swing low)
            if current_close > last_swing_low:
                return True, "bullish", last_swing_low
        
        # Bearish sweep: price spikes above swing high then drops
        if recent_high > (last_swing_high + sweep_threshold_pips * pip_value):
            # Check if price has dropped (close below the swing high)
            if current_close < last_swing_high:
                return True, "bearish", last_swing_high
        
        return False, None, None
    
    @staticmethod
    def detect_reversal_candle(
        ohlcv: pd.DataFrame,
        min_body_ratio: float = 0.6,
        rejection_wick_ratio: float = 1.5
    ) -> Tuple[Optional[str], float]:
        """
        Detect reversal candle patterns.
        
        A reversal candle has:
        - Strong body (>60% of total range)
        - Rejection wick (wick > 1.5x body size)
        - Closes near high (bullish) or low (bearish)
        
        Args:
            ohlcv: OHLCV dataframe
            min_body_ratio: Minimum body size as ratio of total range
            rejection_wick_ratio: Minimum rejection wick as ratio of body
            
        Returns:
            Tuple of (signal_type, confidence)
            - signal_type: "bullish", "bearish", or None
            - confidence: 0.0 to 1.0
        """
        if len(ohlcv) < 2:
            return None, 0.0
        
        last_candle = ohlcv.iloc[-1]
        open_price = last_candle["open"]
        close_price = last_candle["close"]
        high_price = last_candle["high"]
        low_price = last_candle["low"]
        
        # Calculate candle components
        body = abs(close_price - open_price)
        total_range = high_price - low_price
        
        if total_range == 0 or body == 0:
            return None, 0.0
        
        body_ratio = body / total_range
        
        # Check if body is strong enough
        if body_ratio < min_body_ratio:
            return None, 0.0
        
        # Bullish reversal candle
        if close_price > open_price:
            lower_wick = min(open_price, close_price) - low_price
            upper_wick = high_price - max(open_price, close_price)
            
            # Check for rejection wick at bottom
            if lower_wick > body * rejection_wick_ratio:
                # Calculate confidence based on wick size
                confidence = min(lower_wick / (body * rejection_wick_ratio * 2), 1.0)
                return "bullish", confidence
        
        # Bearish reversal candle
        if close_price < open_price:
            upper_wick = high_price - max(open_price, close_price)
            lower_wick = min(open_price, close_price) - low_price
            
            # Check for rejection wick at top
            if upper_wick > body * rejection_wick_ratio:
                # Calculate confidence based on wick size
                confidence = min(upper_wick / (body * rejection_wick_ratio * 2), 1.0)
                return "bearish", confidence
        
        return None, 0.0
    
    @staticmethod
    def calculate_volatility_percentile(
        ohlcv: pd.DataFrame,
        period: int = 14,
        lookback: int = 100
    ) -> float:
        """
        Calculate volatility percentile.
        
        Used for regime filtering - determines if current volatility is
        high or low relative to recent history.
        
        Args:
            ohlcv: OHLCV dataframe
            period: Period for ATR calculation
            lookback: Lookback period for percentile calculation
            
        Returns:
            Volatility percentile (0-100)
        """
        atr = TechnicalIndicators.atr(ohlcv, period)
        
        if len(atr) < lookback:
            return 50.0  # Default to median
        
        current_atr = atr.iloc[-1]
        historical_atr = atr.tail(lookback)
        
        # Calculate percentile
        percentile = (historical_atr < current_atr).sum() / len(historical_atr) * 100
        
        return percentile
    
    @staticmethod
    def calculate_pip_value(pair: str) -> float:
        """
        Get pip value for a currency pair.
        
        Args:
            pair: Currency pair symbol (e.g., "EUR/USD", "USD/JPY")
            
        Returns:
            Pip value
        """
        pair = pair.upper().replace("/", "")
        
        # JPY pairs have different pip values
        if "JPY" in pair:
            return 0.01
        
        # Most FX pairs
        return 0.0001
