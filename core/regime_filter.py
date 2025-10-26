"""
Market regime detection and filtering.

Methods:
- Hidden Markov Model (HMM)
- Volatility-based regimes
- Trend strength (ADX)
"""

from enum import Enum
from typing import Dict, List, Optional, Tuple

import pandas as pd
import numpy as np
from hmmlearn import hmm
from sklearn.preprocessing import StandardScaler


class RegimeState(Enum):
    """Market regime states."""
    LOW_VOL = "low_vol"
    TRENDING = "trending"
    HIGH_VOL = "high_vol"
    RANGING = "ranging"
    UNKNOWN = "unknown"


class RegimeFilter:
    """
    Market regime detection for strategy filtering.
    
    Features:
    - HMM-based regime detection
    - Volatility regime classification
    - Trend strength analysis
    - Multi-timeframe regime consensus
    """
    
    def __init__(self, config: Dict):
        """
        Initialize regime filter with configuration.
        
        Args:
            config: Regime filter configuration
        """
        self.config = config
        self.method = config.get("method", "hmm")
        
        # HMM configuration
        self.hmm_config = config.get("hmm", {})
        self.n_states = len(self.hmm_config.get("states", ["low_vol", "trending", "high_vol"]))
        self.lookback_days = self.hmm_config.get("lookback_days", 60)
        
        # Volatility configuration
        self.vol_config = config.get("volatility", {})
        self.atr_period = self.vol_config.get("period", 14)
        self.low_threshold = self.vol_config.get("low_threshold", 0.5)
        self.high_threshold = self.vol_config.get("high_threshold", 1.5)
        
        # Trend configuration
        self.trend_config = config.get("trend_strength", {})
        self.adx_period = self.trend_config.get("period", 14)
        self.min_trend_strength = self.trend_config.get("min_strength", 25)
        
        # HMM model
        self.hmm_model = None
        self.scaler = StandardScaler()
    
    def detect_regime(
        self,
        ohlcv: pd.DataFrame,
        method: Optional[str] = None
    ) -> RegimeState:
        """
        Detect current market regime.
        
        Args:
            ohlcv: OHLCV dataframe
            method: Detection method (None = use config default)
            
        Returns:
            Current regime state
        """
        if method is None:
            method = self.method
        
        if method == "hmm":
            return self._detect_hmm_regime(ohlcv)
        elif method == "volatility":
            return self._detect_volatility_regime(ohlcv)
        elif method == "trend_strength":
            return self._detect_trend_regime(ohlcv)
        else:
            return RegimeState.UNKNOWN
    
    def _detect_hmm_regime(self, ohlcv: pd.DataFrame) -> RegimeState:
        """
        Detect regime using Hidden Markov Model.
        
        Features used:
        - Returns
        - Volatility (ATR)
        - Volume
        - Trend (price relative to MA)
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Detected regime state
        """
        # TODO: Implement full HMM regime detection
        
        if len(ohlcv) < self.lookback_days:
            return RegimeState.UNKNOWN
        
        # Calculate features
        features = self._calculate_hmm_features(ohlcv)
        
        # Train or update HMM model
        if self.hmm_model is None:
            self._train_hmm_model(features)
        
        # Predict current regime
        if self.hmm_model is None:
            return RegimeState.UNKNOWN
        
        # Scale features
        scaled_features = self.scaler.transform(features.tail(1).values)
        
        # Predict state
        try:
            state = self.hmm_model.predict(scaled_features)[0]
            
            # Map state to regime
            state_map = {
                0: RegimeState.LOW_VOL,
                1: RegimeState.TRENDING,
                2: RegimeState.HIGH_VOL
            }
            
            return state_map.get(state, RegimeState.UNKNOWN)
        except:
            return RegimeState.UNKNOWN
    
    def _detect_volatility_regime(self, ohlcv: pd.DataFrame) -> RegimeState:
        """
        Detect regime based on volatility levels.
        
        Regimes:
        - LOW_VOL: ATR < 0.5x rolling mean
        - RANGING: 0.5x <= ATR <= 1.5x rolling mean
        - HIGH_VOL: ATR > 1.5x rolling mean
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Volatility-based regime
        """
        # Calculate ATR
        atr = self._calculate_atr(ohlcv, self.atr_period)
        
        if len(atr) < 20:
            return RegimeState.UNKNOWN
        
        # Rolling mean ATR
        atr_mean = atr.rolling(window=20).mean()
        
        # Current ATR relative to mean
        current_atr = atr.iloc[-1]
        mean_atr = atr_mean.iloc[-1]
        
        if mean_atr == 0:
            return RegimeState.UNKNOWN
        
        atr_ratio = current_atr / mean_atr
        
        if atr_ratio < self.low_threshold:
            return RegimeState.LOW_VOL
        elif atr_ratio > self.high_threshold:
            return RegimeState.HIGH_VOL
        else:
            return RegimeState.RANGING
    
    def _detect_trend_regime(self, ohlcv: pd.DataFrame) -> RegimeState:
        """
        Detect regime based on trend strength (ADX).
        
        Regimes:
        - TRENDING: ADX > min_strength
        - RANGING: ADX <= min_strength
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Trend-based regime
        """
        # Calculate ADX
        adx = self._calculate_adx(ohlcv, self.adx_period)
        
        if len(adx) == 0:
            return RegimeState.UNKNOWN
        
        current_adx = adx.iloc[-1]
        
        if current_adx > self.min_trend_strength:
            return RegimeState.TRENDING
        else:
            return RegimeState.RANGING
    
    def _calculate_hmm_features(self, ohlcv: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate features for HMM model.
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Features dataframe
        """
        features = pd.DataFrame(index=ohlcv.index)
        
        # Returns
        features["returns"] = ohlcv["close"].pct_change()
        
        # Volatility (ATR normalized)
        atr = self._calculate_atr(ohlcv, 14)
        features["volatility"] = atr / ohlcv["close"]
        
        # Volume (normalized)
        features["volume"] = ohlcv["volume"] / ohlcv["volume"].rolling(20).mean()
        
        # Trend (price relative to MA)
        ma_50 = ohlcv["close"].rolling(50).mean()
        features["trend"] = (ohlcv["close"] - ma_50) / ma_50
        
        # Drop NaN
        features = features.dropna()
        
        return features
    
    def _train_hmm_model(self, features: pd.DataFrame):
        """
        Train HMM model on features.
        
        Args:
            features: Features dataframe
        """
        if len(features) < 100:
            return
        
        try:
            # Scale features
            scaled_features = self.scaler.fit_transform(features.values)
            
            # Initialize and train HMM
            self.hmm_model = hmm.GaussianHMM(
                n_components=self.n_states,
                covariance_type="full",
                n_iter=100,
                random_state=42
            )
            
            self.hmm_model.fit(scaled_features)
            
        except Exception as e:
            print(f"Failed to train HMM model: {e}")
            self.hmm_model = None
    
    def _calculate_atr(self, ohlcv: pd.DataFrame, period: int) -> pd.Series:
        """Calculate Average True Range."""
        high = ohlcv["high"]
        low = ohlcv["low"]
        close = ohlcv["close"]
        
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        
        return atr
    
    def _calculate_adx(self, ohlcv: pd.DataFrame, period: int) -> pd.Series:
        """
        Calculate Average Directional Index (ADX).
        
        Args:
            ohlcv: OHLCV dataframe
            period: ADX period
            
        Returns:
            ADX series
        """
        high = ohlcv["high"]
        low = ohlcv["low"]
        close = ohlcv["close"]
        
        # Calculate +DM and -DM
        high_diff = high.diff()
        low_diff = -low.diff()
        
        plus_dm = pd.Series(0.0, index=ohlcv.index)
        minus_dm = pd.Series(0.0, index=ohlcv.index)
        
        plus_dm[high_diff > low_diff] = high_diff
        minus_dm[low_diff > high_diff] = low_diff
        
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        
        # Calculate TR
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        # Smooth TR and DMs
        atr = tr.rolling(window=period).mean()
        plus_di = 100 * (plus_dm.rolling(window=period).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(window=period).mean() / atr)
        
        # Calculate DX and ADX
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        adx = dx.rolling(window=period).mean()
        
        return adx
    
    def get_regime_probability(self, ohlcv: pd.DataFrame) -> Dict[RegimeState, float]:
        """
        Get probability distribution over regime states.
        
        Only applicable for HMM method.
        
        Args:
            ohlcv: OHLCV dataframe
            
        Returns:
            Dictionary of regime probabilities
        """
        if self.method != "hmm" or self.hmm_model is None:
            current_regime = self.detect_regime(ohlcv)
            return {current_regime: 1.0}
        
        # Calculate features
        features = self._calculate_hmm_features(ohlcv)
        if len(features) == 0:
            return {RegimeState.UNKNOWN: 1.0}
        
        # Scale features
        scaled_features = self.scaler.transform(features.tail(1).values)
        
        try:
            # Get probabilities
            log_prob, posteriors = self.hmm_model.score_samples(scaled_features)
            probs = posteriors[0]
            
            # Map to regime states
            state_map = {
                0: RegimeState.LOW_VOL,
                1: RegimeState.TRENDING,
                2: RegimeState.HIGH_VOL
            }
            
            return {state_map[i]: probs[i] for i in range(len(probs))}
        except:
            return {RegimeState.UNKNOWN: 1.0}
