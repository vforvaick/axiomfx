"""
ConfluenceFlow Strategy Implementation.

High-conviction asymmetric strategy based on:
- Liquidity sweeps at swing points
- Reversal candles at confluence zones
- Multiple timeframe alignment
- Regime filtering
"""

from typing import Dict, List, Optional

import pandas as pd
import numpy as np

from .base_strategy import BaseStrategy, SignalType, TradeSignal
from .indicators import TechnicalIndicators


class ConfluenceFlowStrategy(BaseStrategy):
    """
    ConfluenceFlow strategy for asymmetric, high-conviction trades.
    
    Entry Criteria (ALL must be true):
    1. Price sweeps liquidity void (recent swing high/low)
    2. Reversal candle forms at confluence zone
    3. Confluence zone contains multiple factors (S/R, Fib, MA)
    4. Macro regime is trending
    5. Spread is within acceptable limits
    """
    
    def __init__(self, config: Dict):
        """
        Initialize ConfluenceFlow strategy.
        
        Args:
            config: Strategy configuration from strategies.yaml
        """
        super().__init__(config)
        
        # Entry configuration
        self.entry_config = config.get("entry", {})
        self.exit_config = config.get("exit", {})
        
        # Liquidity sweep parameters
        self.sweep_lookback = self.entry_config.get("liquidity_sweep", {}).get("lookback_periods", 50)
        self.sweep_threshold = self.entry_config.get("liquidity_sweep", {}).get("sweep_threshold_pips", 5)
        
        # Confluence requirements
        self.min_confluence_score = self.entry_config.get("confluence_zone", {}).get("min_confluence_score", 3)
        
        # Stop loss and take profit
        self.atr_period = self.exit_config.get("stop_loss", {}).get("atr_period", 14)
        self.atr_multiplier = self.exit_config.get("stop_loss", {}).get("atr_multiplier", 1.2)
        self.min_rr_ratio = self.exit_config.get("stop_loss", {}).get("min_rr_ratio", 2.5)
    
    def generate_signal(
        self,
        ohlcv: pd.DataFrame,
        pair: str,
        regime_state: Optional[str] = None,
        **kwargs
    ) -> TradeSignal:
        """
        Generate ConfluenceFlow trading signal.
        
        Implementation steps:
        1. Check regime filter (must be trending)
        2. Detect liquidity sweeps
        3. Identify confluence zones
        4. Detect reversal candles
        5. Calculate entry, stop, and targets
        
        Args:
            ohlcv: OHLCV dataframe
            pair: Trading pair symbol
            regime_state: Current market regime
            **kwargs: Additional parameters
            
        Returns:
            TradeSignal with entry/stop/target information
        """
        # Check minimum data requirement
        if len(ohlcv) < 200:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "insufficient_data"}
            )
        
        # 1. Check regime filter
        if self.entry_config.get("regime_filter", {}).get("enabled", True):
            allowed_states = self.entry_config.get("regime_filter", {}).get("hmm", {}).get("allowed_states", ["trending"])
            if regime_state and regime_state not in allowed_states:
                return TradeSignal(
                    signal_type=SignalType.NONE,
                    entry_price=0.0,
                    stop_loss=0.0,
                    take_profit=[],
                    confidence=0.0,
                    metadata={"reason": "regime_filter", "regime": regime_state}
                )
            
            # Additional regime checks (ADX, volatility)
            if not self._check_regime_conditions(ohlcv):
                return TradeSignal(
                    signal_type=SignalType.NONE,
                    entry_price=0.0,
                    stop_loss=0.0,
                    take_profit=[],
                    confidence=0.0,
                    metadata={"reason": "regime_conditions_failed"}
                )
        
        # 2. Detect liquidity sweep
        sweep_detected, sweep_direction, sweep_price = self._detect_liquidity_sweep(ohlcv, pair)
        if not sweep_detected:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "no_liquidity_sweep"}
            )
        
        # 3. Identify confluence zones
        confluence_score, confluence_factors = self._identify_confluence_zones(ohlcv)
        if confluence_score < self.min_confluence_score:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "low_confluence_score", "score": confluence_score}
            )
        
        # 4. Detect reversal candle
        reversal_direction, reversal_confidence = self._detect_reversal_candle(ohlcv)
        if reversal_direction is None:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "no_reversal_candle"}
            )
        
        # Check alignment between sweep and reversal
        if sweep_direction != reversal_direction:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "sweep_reversal_misalignment"}
            )
        
        # 5. Determine signal type
        signal_type = SignalType.LONG if reversal_direction == "bullish" else SignalType.SHORT
        
        # Calculate entry, stop loss, and take profit
        entry_price = ohlcv["close"].iloc[-1]
        stop_loss = self.calculate_stop_loss(entry_price, signal_type, ohlcv, pair=pair)
        take_profit = self.calculate_take_profit(
            entry_price, stop_loss, signal_type, ohlcv, 
            confluence_factors=confluence_factors, pair=pair
        )
        
        # Calculate overall confidence
        confidence = min((confluence_score / 5.0) * reversal_confidence, 1.0)
        
        return TradeSignal(
            signal_type=signal_type,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            confidence=confidence,
            metadata={
                "confluence_score": confluence_score,
                "confluence_factors": confluence_factors,
                "sweep_detected": True,
                "sweep_price": sweep_price,
                "reversal_confidence": reversal_confidence
            }
        )
    
    def should_trade(
        self,
        pair: str,
        market_conditions: Optional[Dict] = None
    ) -> bool:
        """
        Determine if strategy should trade this pair.
        
        Checks:
        - Pair is enabled in configuration
        - Spread is within acceptable limits
        - Trading session is active
        - No news blackout period
        
        Args:
            pair: Trading pair symbol
            market_conditions: Current market conditions
            
        Returns:
            True if pair should be traded
        """
        # TODO: Implement full trading filter logic
        
        if not market_conditions:
            return True
        
        # Check spread
        spread = market_conditions.get("spread", 0)
        max_spread = market_conditions.get("max_spread", float("inf"))
        if spread > max_spread * 0.8:  # 0.8 multiplier from config
            return False
        
        # Check volatility for specific pairs (e.g., XAU/USD)
        if pair == "XAU/USD":
            atr = market_conditions.get("atr", 0)
            max_atr = 15.0  # From pair configuration
            if atr > max_atr:
                return False
        
        return True
    
    def calculate_stop_loss(
        self,
        entry_price: float,
        signal_type: SignalType,
        ohlcv: pd.DataFrame,
        **kwargs
    ) -> float:
        """
        Calculate ATR-based stop loss.
        
        Args:
            entry_price: Entry price
            signal_type: LONG or SHORT
            ohlcv: OHLCV dataframe
            **kwargs: Additional parameters
            
        Returns:
            Stop loss price
        """
        atr = self.calculate_atr(ohlcv, self.atr_period).iloc[-1]
        
        if signal_type == SignalType.LONG:
            stop_loss = entry_price - (atr * self.atr_multiplier)
        else:  # SHORT
            stop_loss = entry_price + (atr * self.atr_multiplier)
        
        return stop_loss
    
    def calculate_take_profit(
        self,
        entry_price: float,
        stop_loss: float,
        signal_type: SignalType,
        ohlcv: pd.DataFrame,
        **kwargs
    ) -> List[float]:
        """
        Calculate take profit targets based on risk-reward ratios.
        
        Multiple targets:
        - TP1: 1.5R (50% position)
        - TP2: 2.5R (30% position)
        - TP3: 4.0R (20% position - runner)
        
        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            signal_type: LONG or SHORT
            ohlcv: OHLCV dataframe
            **kwargs: Additional parameters (confluence_zones, etc.)
            
        Returns:
            List of take profit prices
        """
        risk = abs(entry_price - stop_loss)
        
        # Multiple RR targets
        rr_targets = [1.5, 2.5, 4.0]
        take_profits = []
        
        for rr in rr_targets:
            if signal_type == SignalType.LONG:
                tp = entry_price + (risk * rr)
            else:  # SHORT
                tp = entry_price - (risk * rr)
            take_profits.append(tp)
        
        return take_profits
    
    def _detect_liquidity_sweep(
        self, 
        ohlcv: pd.DataFrame, 
        pair: str
    ) -> Tuple[bool, Optional[str], Optional[float]]:
        """
        Detect liquidity sweep at recent swing points.
        
        A liquidity sweep occurs when price takes out a recent swing high/low
        and then reverses, indicating stop-loss hunting or liquidity grab.
        
        Args:
            ohlcv: OHLCV dataframe
            pair: Trading pair symbol
            
        Returns:
            Tuple of (sweep_detected, direction, sweep_price)
        """
        pip_value = TechnicalIndicators.calculate_pip_value(pair)
        
        sweep_detected, direction, sweep_price = TechnicalIndicators.detect_liquidity_sweep(
            ohlcv=ohlcv,
            lookback=self.sweep_lookback,
            sweep_threshold_pips=self.sweep_threshold,
            pip_value=pip_value
        )
        
        return sweep_detected, direction, sweep_price
    
    def _identify_confluence_zones(
        self,
        ohlcv: pd.DataFrame
    ) -> Tuple[int, Dict]:
        """
        Identify confluence zones where multiple factors align.
        
        Factors:
        - Support/Resistance levels
        - Fibonacci retracements
        - Key moving averages (50, 100, 200 EMA)
        - Previous swing points
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Tuple of (confluence_score, confluence_factors)
        """
        confluence_score = 0
        confluence_factors = {}
        current_price = ohlcv["close"].iloc[-1]
        
        # Get configuration
        sr_config = self.entry_config.get("confluence_zone", {}).get("sr_levels", {})
        fib_config = self.entry_config.get("confluence_zone", {}).get("fibonacci", {})
        ma_config = self.entry_config.get("confluence_zone", {}).get("moving_averages", {})
        
        # 1. Check Support/Resistance levels
        if sr_config.get("enabled", True):
            support_levels, resistance_levels = TechnicalIndicators.detect_support_resistance(
                ohlcv=ohlcv,
                lookback=sr_config.get("lookback_days", 90),
                tolerance_pct=sr_config.get("touch_tolerance_pips", 10) * 0.0001 / current_price,
                min_touches=sr_config.get("min_touches", 3)
            )
            
            # Check if current price is near S/R
            tolerance = current_price * 0.001  # 0.1%
            near_support = any(abs(current_price - level) < tolerance for level in support_levels)
            near_resistance = any(abs(current_price - level) < tolerance for level in resistance_levels)
            
            if near_support or near_resistance:
                confluence_score += 1
                confluence_factors["sr_level"] = True
        
        # 2. Check Fibonacci retracements
        if fib_config.get("enabled", True):
            # Find recent swing high and low
            swing_highs, swing_lows = TechnicalIndicators.identify_swing_points(ohlcv, lookback=5)
            
            if swing_highs.any() and swing_lows.any():
                recent_high_idx = swing_highs[swing_highs].index[-1] if len(swing_highs[swing_highs]) > 0 else None
                recent_low_idx = swing_lows[swing_lows].index[-1] if len(swing_lows[swing_lows]) > 0 else None
                
                if recent_high_idx is not None and recent_low_idx is not None:
                    recent_high = ohlcv.loc[recent_high_idx, "high"]
                    recent_low = ohlcv.loc[recent_low_idx, "low"]
                    
                    # Determine trend direction
                    direction = "up" if recent_low_idx < recent_high_idx else "down"
                    
                    # Calculate Fibonacci levels
                    fib_levels = TechnicalIndicators.fibonacci_retracements(
                        high=recent_high,
                        low=recent_low,
                        direction=direction
                    )
                    
                    # Check if current price is near key Fib levels
                    key_levels = ["0.618", "0.786"]
                    tolerance = current_price * 0.001
                    
                    for level_name in key_levels:
                        if abs(current_price - fib_levels[level_name]) < tolerance:
                            confluence_score += 1
                            confluence_factors["fib_level"] = level_name
                            break
        
        # 3. Check Moving Averages
        if ma_config.get("enabled", True):
            ma_type = ma_config.get("ma_type", "EMA")
            periods = ma_config.get("periods", [50, 100, 200])
            
            for period in periods:
                if ma_type == "EMA":
                    ma = TechnicalIndicators.ema(ohlcv["close"], period)
                else:
                    ma = TechnicalIndicators.sma(ohlcv["close"], period)
                
                if len(ma) > 0:
                    ma_value = ma.iloc[-1]
                    tolerance = current_price * 0.001
                    
                    if abs(current_price - ma_value) < tolerance:
                        confluence_score += 1
                        confluence_factors[f"{ma_type}_{period}"] = True
        
        return confluence_score, confluence_factors
    
    def _detect_reversal_candle(
        self, 
        ohlcv: pd.DataFrame
    ) -> Tuple[Optional[str], float]:
        """
        Detect reversal candle patterns.
        
        Criteria:
        - Strong body (>60% of total range)
        - Rejection wick (wick > 1.5x body)
        - Closes near high/low
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Tuple of (direction, confidence)
            - direction: "bullish", "bearish", or None
            - confidence: 0.0 to 1.0
        """
        reversal_config = self.entry_config.get("reversal_candle", {})
        min_body_ratio = reversal_config.get("min_body_size", 0.6)
        rejection_wick_ratio = reversal_config.get("rejection_wick_ratio", 1.5)
        
        direction, confidence = TechnicalIndicators.detect_reversal_candle(
            ohlcv=ohlcv,
            min_body_ratio=min_body_ratio,
            rejection_wick_ratio=rejection_wick_ratio
        )
        
        return direction, confidence
    
    def _check_regime_conditions(self, ohlcv: pd.DataFrame) -> bool:
        """
        Check additional regime conditions (ADX, volatility).
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            True if regime conditions are met
        """
        regime_config = self.entry_config.get("regime_filter", {})
        
        # Check ADX if enabled
        trend_config = regime_config.get("trend_strength", {})
        if "adx" in trend_config.get("indicator", ""):
            min_adx = trend_config.get("min_strength", 25)
            adx = TechnicalIndicators.adx(ohlcv, period=trend_config.get("period", 14))
            
            if len(adx) > 0 and adx.iloc[-1] < min_adx:
                return False
        
        # Check volatility if enabled
        vol_config = regime_config.get("volatility", {})
        if vol_config.get("enabled", False):
            volatility_percentile = TechnicalIndicators.calculate_volatility_percentile(
                ohlcv, 
                period=vol_config.get("period", 14),
                lookback=100
            )
            
            # Check if volatility is within allowed range
            high_threshold = vol_config.get("high_threshold", 1.5) * 100  # Convert to percentile
            if volatility_percentile > high_threshold:
                return False
        
        return True
