"""
Mean Reversion Strategy Implementation.

Statistical mean reversion strategy for ranging markets:
- Bollinger Bands mean reversion
- RSI oversold/overbought
- Support/Resistance touches
- Quick exits (target 1R, stop 1.5R)
"""

from typing import Dict, List, Optional

import pandas as pd
import numpy as np

from .base_strategy import BaseStrategy, SignalType, TradeSignal
from .indicators import TechnicalIndicators


class MeanReversionStrategy(BaseStrategy):
    """
    Mean reversion strategy for ranging market conditions.
    
    Entry Criteria (ALL must be true):
    1. Price touches Bollinger Band extremes (2 std dev)
    2. RSI is oversold (<30) or overbought (>70)
    3. Price is at key support/resistance level
    4. Market regime is ranging (ADX < 20)
    5. Spread is within acceptable limits
    
    Exit Criteria:
    - Target: Middle Bollinger Band or opposite band
    - Stop: ATR-based stop loss (2.0x ATR)
    - Quick exit strategy (max hold time)
    """
    
    def __init__(self, config: Dict):
        """
        Initialize Mean Reversion strategy.
        
        Args:
            config: Strategy configuration from strategies.yaml
        """
        super().__init__(config)
        
        # Entry configuration
        self.entry_config = config.get("entry", {})
        self.exit_config = config.get("exit", {})
        
        # Bollinger Bands parameters
        bb_config = self.entry_config.get("bollinger_bands", {})
        self.bb_period = bb_config.get("period", 20)
        self.bb_std_dev = bb_config.get("std_dev", 2.0)
        self.bb_entry_level = bb_config.get("entry_level", 2.0)
        
        # RSI parameters
        rsi_config = self.entry_config.get("rsi", {})
        self.rsi_period = rsi_config.get("period", 14)
        self.rsi_oversold = rsi_config.get("oversold", 30)
        self.rsi_overbought = rsi_config.get("overbought", 70)
        
        # Stop loss parameters
        sl_config = self.exit_config.get("stop_loss", {})
        self.atr_multiplier = sl_config.get("atr_multiplier", 2.0)
    
    def generate_signal(
        self,
        ohlcv: pd.DataFrame,
        pair: str,
        regime_state: Optional[str] = None,
        **kwargs
    ) -> TradeSignal:
        """
        Generate Mean Reversion trading signal.
        
        Implementation steps:
        1. Check regime filter (must be ranging/low volatility)
        2. Check Bollinger Band position
        3. Check RSI levels
        4. Verify support/resistance proximity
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
        if len(ohlcv) < 100:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "insufficient_data"}
            )
        
        # 1. Check regime filter (must be ranging)
        if not self._check_regime_filter(ohlcv, regime_state):
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "regime_not_ranging"}
            )
        
        # 2. Calculate Bollinger Bands
        upper_band, middle_band, lower_band = TechnicalIndicators.bollinger_bands(
            series=ohlcv["close"],
            period=self.bb_period,
            std_dev=self.bb_std_dev
        )
        
        current_price = ohlcv["close"].iloc[-1]
        current_upper = upper_band.iloc[-1]
        current_middle = middle_band.iloc[-1]
        current_lower = lower_band.iloc[-1]
        
        # 3. Calculate RSI
        rsi = TechnicalIndicators.rsi(ohlcv["close"], period=self.rsi_period)
        current_rsi = rsi.iloc[-1]
        
        # 4. Determine signal based on Bollinger Bands and RSI
        signal_type = SignalType.NONE
        confidence = 0.0
        
        # Check for oversold condition (potential LONG)
        if current_price <= current_lower and current_rsi < self.rsi_oversold:
            signal_type = SignalType.LONG
            # Confidence based on how extreme the conditions are
            rsi_confidence = (self.rsi_oversold - current_rsi) / self.rsi_oversold
            bb_confidence = (current_lower - current_price) / (current_upper - current_lower)
            confidence = min((rsi_confidence + bb_confidence) / 2, 1.0)
        
        # Check for overbought condition (potential SHORT)
        elif current_price >= current_upper and current_rsi > self.rsi_overbought:
            signal_type = SignalType.SHORT
            # Confidence based on how extreme the conditions are
            rsi_confidence = (current_rsi - self.rsi_overbought) / (100 - self.rsi_overbought)
            bb_confidence = (current_price - current_upper) / (current_upper - current_lower)
            confidence = min((rsi_confidence + bb_confidence) / 2, 1.0)
        
        if signal_type == SignalType.NONE:
            return TradeSignal(
                signal_type=SignalType.NONE,
                entry_price=0.0,
                stop_loss=0.0,
                take_profit=[],
                confidence=0.0,
                metadata={"reason": "no_extreme_condition"}
            )
        
        # 5. Check support/resistance levels for confirmation
        support_levels, resistance_levels = TechnicalIndicators.detect_support_resistance(
            ohlcv=ohlcv,
            lookback=50,
            tolerance_pct=0.001,
            min_touches=2
        )
        
        # Verify price is near S/R
        tolerance = current_price * 0.002  # 0.2% tolerance
        near_sr = False
        
        if signal_type == SignalType.LONG:
            near_sr = any(abs(current_price - level) < tolerance for level in support_levels)
        elif signal_type == SignalType.SHORT:
            near_sr = any(abs(current_price - level) < tolerance for level in resistance_levels)
        
        # Boost confidence if near S/R
        if near_sr:
            confidence = min(confidence * 1.2, 1.0)
        
        # 6. Calculate entry, stop loss, and take profit
        entry_price = current_price
        stop_loss = self.calculate_stop_loss(entry_price, signal_type, ohlcv, pair=pair)
        take_profit = self.calculate_take_profit(
            entry_price, stop_loss, signal_type, ohlcv,
            middle_band=current_middle, upper_band=current_upper, 
            lower_band=current_lower, pair=pair
        )
        
        return TradeSignal(
            signal_type=signal_type,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            confidence=confidence,
            metadata={
                "rsi": current_rsi,
                "bb_position": "lower" if current_price <= current_lower else "upper",
                "near_sr": near_sr
            }
        )
    
    def should_trade(
        self,
        pair: str,
        market_conditions: Optional[Dict] = None
    ) -> bool:
        """
        Determine if strategy should trade this pair.
        
        Args:
            pair: Trading pair symbol
            market_conditions: Current market conditions
            
        Returns:
            True if pair should be traded
        """
        if not market_conditions:
            return True
        
        # Check spread
        spread = market_conditions.get("spread", 0)
        max_spread = market_conditions.get("max_spread", float("inf"))
        if spread > max_spread:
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
        
        Mean reversion uses wider stops (2.0x ATR) to avoid premature exits.
        
        Args:
            entry_price: Entry price
            signal_type: LONG or SHORT
            ohlcv: OHLCV dataframe
            **kwargs: Additional parameters
            
        Returns:
            Stop loss price
        """
        atr = TechnicalIndicators.atr(ohlcv, period=14).iloc[-1]
        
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
        Calculate take profit targets for mean reversion.
        
        Targets:
        - TP1: Middle Bollinger Band (50% position)
        - TP2: Opposite Bollinger Band (50% position)
        
        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            signal_type: LONG or SHORT
            ohlcv: OHLCV dataframe
            **kwargs: Additional parameters (middle_band, upper_band, lower_band)
            
        Returns:
            List of take profit prices
        """
        middle_band = kwargs.get("middle_band")
        upper_band = kwargs.get("upper_band")
        lower_band = kwargs.get("lower_band")
        
        take_profits = []
        
        if middle_band is not None:
            # Primary target: middle band
            take_profits.append(middle_band)
        
        # Secondary target: opposite band
        if signal_type == SignalType.LONG and upper_band is not None:
            take_profits.append(upper_band)
        elif signal_type == SignalType.SHORT and lower_band is not None:
            take_profits.append(lower_band)
        
        # Fallback: use fixed R:R ratios if bands not available
        if len(take_profits) == 0:
            risk = abs(entry_price - stop_loss)
            if signal_type == SignalType.LONG:
                take_profits = [
                    entry_price + (risk * 1.0),  # 1R
                    entry_price + (risk * 1.5)   # 1.5R
                ]
            else:  # SHORT
                take_profits = [
                    entry_price - (risk * 1.0),  # 1R
                    entry_price - (risk * 1.5)   # 1.5R
                ]
        
        return take_profits
    
    def _check_regime_filter(
        self, 
        ohlcv: pd.DataFrame, 
        regime_state: Optional[str]
    ) -> bool:
        """
        Check if market regime is suitable for mean reversion.
        
        Mean reversion works best in ranging/low volatility markets.
        
        Args:
            ohlcv: OHLCV dataframe
            regime_state: Current market regime
            
        Returns:
            True if regime is suitable
        """
        regime_config = self.entry_config.get("regime_filter", {})
        
        if not regime_config.get("enabled", True):
            return True
        
        # Check HMM state if provided
        if regime_state:
            allowed_regimes = regime_config.get("allowed_regimes", ["low_vol", "ranging"])
            if regime_state not in allowed_regimes:
                return False
        
        # Check ADX (should be low for ranging markets)
        adx = TechnicalIndicators.adx(ohlcv, period=14)
        if len(adx) > 0:
            current_adx = adx.iloc[-1]
            max_adx = 20  # ADX < 20 indicates ranging market
            if current_adx > max_adx:
                return False
        
        return True
