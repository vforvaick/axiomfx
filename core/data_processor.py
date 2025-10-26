"""
Data processing pipeline for AxiomFX trading system.

Handles data cleaning, validation, feature engineering, and transformation.
"""

from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta

import pandas as pd
import numpy as np
import ta
from loguru import logger

from .data_utils import DataQuality, DataConverter, DateTimeUtils, StorageUtils


class DataCleaner:
    """Cleans and validates raw market data."""
    
    def __init__(
        self,
        max_gap_minutes: int = 60,
        max_price_deviation_pct: float = 5.0,
        max_spread_multiplier: float = 3.0
    ):
        """
        Initialize data cleaner.
        
        Args:
            max_gap_minutes: Maximum acceptable gap in minutes
            max_price_deviation_pct: Maximum price change percentage
            max_spread_multiplier: Maximum spread as multiple of normal
        """
        self.max_gap_minutes = max_gap_minutes
        self.max_price_deviation_pct = max_price_deviation_pct
        self.max_spread_multiplier = max_spread_multiplier
    
    def clean(self, df: pd.DataFrame, pair: str) -> pd.DataFrame:
        """
        Clean market data.
        
        Args:
            df: Raw OHLC dataframe
            pair: Trading pair name
            
        Returns:
            Cleaned dataframe
        """
        logger.info(f"Cleaning data for {pair}: {len(df)} rows")
        original_len = len(df)
        
        # Remove duplicates
        df = self._remove_duplicates(df)
        
        # Remove invalid prices
        df = self._remove_invalid_prices(df)
        
        # Handle missing values
        df = self._handle_missing_values(df)
        
        # Sort by timestamp
        if "timestamp" in df.columns:
            df = df.sort_values("timestamp").reset_index(drop=True)
        
        # Interpolate gaps
        df = self._interpolate_gaps(df)
        
        # Optimize dtypes
        df = StorageUtils.optimize_dtypes(df)
        
        rows_removed = original_len - len(df)
        logger.info(f"Cleaned data for {pair}: {len(df)} rows ({rows_removed} removed)")
        
        return df
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate timestamps."""
        if "timestamp" not in df.columns:
            return df
        
        before = len(df)
        df = df.drop_duplicates(subset=["timestamp"], keep="first")
        removed = before - len(df)
        
        if removed > 0:
            logger.warning(f"Removed {removed} duplicate timestamps")
        
        return df
    
    def _remove_invalid_prices(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove rows with invalid prices."""
        invalid = DataQuality.check_price_validity(
            df, 
            max_deviation_pct=self.max_price_deviation_pct
        )
        
        if len(invalid) > 0:
            logger.warning(f"Removing {len(invalid)} rows with invalid prices")
            df = df[~df.index.isin(invalid.index)]
        
        return df
    
    def _handle_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle missing values in dataset."""
        missing = DataQuality.check_missing_data(df)
        
        if missing:
            for col, pct in missing.items():
                logger.warning(f"Column '{col}' has {pct:.2f}% missing values")
                
                # If too many missing values, drop the column
                if pct > 50:
                    logger.warning(f"Dropping column '{col}' (>{pct:.1f}% missing)")
                    df = df.drop(columns=[col])
                else:
                    # Forward fill for price columns
                    if col in ["open", "high", "low", "close", "bid", "ask"]:
                        df[col] = df[col].fillna(method="ffill")
                    # Zero fill for volume
                    elif col == "volume":
                        df[col] = df[col].fillna(0)
        
        return df
    
    def _interpolate_gaps(self, df: pd.DataFrame) -> pd.DataFrame:
        """Interpolate small gaps in price data."""
        if "timestamp" not in df.columns or len(df) < 2:
            return df
        
        gaps = DataQuality.check_gaps(
            df, 
            max_gap_minutes=self.max_gap_minutes
        )
        
        if gaps:
            logger.info(f"Found {len(gaps)} gaps in data")
            
            # Only interpolate gaps smaller than max_gap_minutes
            small_gaps = [g for g in gaps if g["duration"] < timedelta(hours=1)]
            
            if small_gaps:
                logger.info(f"Interpolating {len(small_gaps)} small gaps")
                
                # Set timestamp as index for interpolation
                df = df.set_index("timestamp")
                
                # Reindex to fill gaps
                idx = pd.date_range(
                    start=df.index.min(),
                    end=df.index.max(),
                    freq="1min"
                )
                df = df.reindex(idx)
                
                # Interpolate price columns
                price_cols = [c for c in ["open", "high", "low", "close"] if c in df.columns]
                for col in price_cols:
                    df[col] = df[col].interpolate(method="time", limit=60)  # Max 60 minutes
                
                # Remove remaining NaN rows
                df = df.dropna(subset=price_cols)
                
                df = df.reset_index().rename(columns={"index": "timestamp"})
        
        return df


class FeatureEngineer:
    """Generates technical indicators and features for trading strategies."""
    
    def __init__(self):
        """Initialize feature engineer."""
        pass
    
    def add_features(
        self, 
        df: pd.DataFrame,
        features: Optional[List[str]] = None
    ) -> pd.DataFrame:
        """
        Add technical indicators to OHLC data.
        
        Args:
            df: OHLC dataframe
            features: List of features to add. If None, adds all.
            
        Returns:
            DataFrame with added features
        """
        if features is None:
            features = ["atr", "ema", "sma", "rsi", "macd", "bollinger"]
        
        logger.info(f"Adding features: {features}")
        
        df = df.copy()
        
        # Ensure required columns exist
        required = ["open", "high", "low", "close"]
        for col in required:
            if col not in df.columns:
                raise ValueError(f"Missing required column: {col}")
        
        # Add requested features
        if "atr" in features:
            df = self._add_atr(df)
        
        if "ema" in features:
            df = self._add_ema(df)
        
        if "sma" in features:
            df = self._add_sma(df)
        
        if "rsi" in features:
            df = self._add_rsi(df)
        
        if "macd" in features:
            df = self._add_macd(df)
        
        if "bollinger" in features:
            df = self._add_bollinger(df)
        
        if "fibonacci" in features:
            df = self._add_fibonacci(df)
        
        if "support_resistance" in features:
            df = self._add_support_resistance(df)
        
        # Remove NaN rows created by indicators
        original_len = len(df)
        df = df.dropna()
        removed = original_len - len(df)
        
        if removed > 0:
            logger.info(f"Removed {removed} rows with NaN after feature engineering")
        
        return df
    
    def _add_atr(self, df: pd.DataFrame, periods: List[int] = [14, 20]) -> pd.DataFrame:
        """Add Average True Range."""
        for period in periods:
            df[f"atr_{period}"] = ta.volatility.average_true_range(
                df["high"], df["low"], df["close"], window=period
            )
        return df
    
    def _add_ema(self, df: pd.DataFrame, periods: List[int] = [20, 50, 100, 200]) -> pd.DataFrame:
        """Add Exponential Moving Averages."""
        for period in periods:
            df[f"ema_{period}"] = ta.trend.ema_indicator(
                df["close"], window=period
            )
        return df
    
    def _add_sma(self, df: pd.DataFrame, periods: List[int] = [20, 50, 100, 200]) -> pd.DataFrame:
        """Add Simple Moving Averages."""
        for period in periods:
            df[f"sma_{period}"] = ta.trend.sma_indicator(
                df["close"], window=period
            )
        return df
    
    def _add_rsi(self, df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        """Add Relative Strength Index."""
        df["rsi"] = ta.momentum.rsi(df["close"], window=period)
        return df
    
    def _add_macd(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add MACD indicators."""
        macd = ta.trend.MACD(df["close"])
        df["macd"] = macd.macd()
        df["macd_signal"] = macd.macd_signal()
        df["macd_diff"] = macd.macd_diff()
        return df
    
    def _add_bollinger(self, df: pd.DataFrame, period: int = 20, std: int = 2) -> pd.DataFrame:
        """Add Bollinger Bands."""
        bollinger = ta.volatility.BollingerBands(
            df["close"], window=period, window_dev=std
        )
        df["bb_upper"] = bollinger.bollinger_hband()
        df["bb_middle"] = bollinger.bollinger_mavg()
        df["bb_lower"] = bollinger.bollinger_lband()
        df["bb_width"] = bollinger.bollinger_wband()
        return df
    
    def _add_fibonacci(
        self, 
        df: pd.DataFrame, 
        lookback: int = 100
    ) -> pd.DataFrame:
        """
        Add Fibonacci retracement levels.
        
        Uses rolling window to calculate recent swing high/low.
        """
        # Calculate rolling high/low
        df["swing_high"] = df["high"].rolling(window=lookback).max()
        df["swing_low"] = df["low"].rolling(window=lookback).min()
        
        # Calculate Fibonacci levels
        diff = df["swing_high"] - df["swing_low"]
        
        df["fib_0.236"] = df["swing_high"] - (diff * 0.236)
        df["fib_0.382"] = df["swing_high"] - (diff * 0.382)
        df["fib_0.500"] = df["swing_high"] - (diff * 0.500)
        df["fib_0.618"] = df["swing_high"] - (diff * 0.618)
        df["fib_0.786"] = df["swing_high"] - (diff * 0.786)
        
        return df
    
    def _add_support_resistance(
        self, 
        df: pd.DataFrame,
        lookback: int = 50,
        tolerance_pct: float = 0.001
    ) -> pd.DataFrame:
        """
        Identify support and resistance levels.
        
        Uses local minima/maxima within tolerance.
        """
        # Find local minima (support)
        df["local_min"] = df["low"].rolling(window=lookback, center=True).min()
        df["is_support"] = (df["low"] == df["local_min"]).astype(int)
        
        # Find local maxima (resistance)
        df["local_max"] = df["high"].rolling(window=lookback, center=True).max()
        df["is_resistance"] = (df["high"] == df["local_max"]).astype(int)
        
        # Calculate distance to nearest support/resistance
        support_levels = df[df["is_support"] == 1]["low"].values
        resistance_levels = df[df["is_resistance"] == 1]["high"].values
        
        if len(support_levels) > 0:
            df["distance_to_support"] = df["close"].apply(
                lambda x: min(abs(x - level) for level in support_levels)
            )
        else:
            df["distance_to_support"] = np.nan
        
        if len(resistance_levels) > 0:
            df["distance_to_resistance"] = df["close"].apply(
                lambda x: min(abs(x - level) for level in resistance_levels)
            )
        else:
            df["distance_to_resistance"] = np.nan
        
        # Clean up temporary columns
        df = df.drop(columns=["local_min", "local_max"])
        
        return df


class DataProcessor:
    """
    Main data processing pipeline.
    
    Orchestrates cleaning, validation, feature engineering, and storage.
    """
    
    def __init__(
        self,
        output_dir: str = "./data/processed",
        max_gap_minutes: int = 60,
        max_price_deviation_pct: float = 5.0
    ):
        """
        Initialize data processor.
        
        Args:
            output_dir: Output directory for processed data
            max_gap_minutes: Maximum acceptable gap in minutes
            max_price_deviation_pct: Maximum price change percentage
        """
        self.output_dir = output_dir
        self.cleaner = DataCleaner(
            max_gap_minutes=max_gap_minutes,
            max_price_deviation_pct=max_price_deviation_pct
        )
        self.feature_engineer = FeatureEngineer()
    
    def process(
        self,
        df: pd.DataFrame,
        pair: str,
        features: Optional[List[str]] = None,
        save: bool = True
    ) -> pd.DataFrame:
        """
        Process raw OHLC data through full pipeline.
        
        Args:
            df: Raw OHLC dataframe
            pair: Trading pair
            features: List of features to add
            save: Whether to save processed data
            
        Returns:
            Processed dataframe
        """
        logger.info(f"Processing data for {pair}")
        
        # Step 1: Clean data
        df_clean = self.cleaner.clean(df, pair)
        
        # Step 2: Validate data quality
        quality_score = DataQuality.calculate_quality_score(df_clean)
        logger.info(f"Data quality score for {pair}: {quality_score['overall_score']:.1f}/100")
        
        if quality_score["overall_score"] < 50:
            logger.warning(f"Low quality data for {pair}: {quality_score}")
        
        # Step 3: Add features
        df_processed = self.feature_engineer.add_features(df_clean, features)
        
        # Step 4: Save if requested
        if save:
            self.save_processed_data(df_processed, pair)
        
        logger.info(f"Processing complete for {pair}: {len(df_processed)} rows")
        
        return df_processed
    
    def process_tick_to_ohlc(
        self,
        tick_df: pd.DataFrame,
        pair: str,
        timeframes: List[str] = ["1min", "5min", "15min", "1H", "4H", "1D"],
        features: Optional[List[str]] = None,
        save: bool = True
    ) -> Dict[str, pd.DataFrame]:
        """
        Process tick data to multiple OHLC timeframes.
        
        Args:
            tick_df: Tick data dataframe
            pair: Trading pair
            timeframes: List of timeframes to generate
            features: List of features to add
            save: Whether to save processed data
            
        Returns:
            Dictionary mapping timeframe to processed dataframe
        """
        logger.info(f"Converting tick data to OHLC for {pair}")
        
        results = {}
        
        for timeframe in timeframes:
            logger.info(f"Processing {timeframe} timeframe")
            
            # Convert to OHLC
            ohlc = DataConverter.tick_to_ohlc(tick_df, timeframe)
            
            # Process
            processed = self.process(ohlc, pair, features, save=False)
            
            # Save
            if save:
                self.save_processed_data(processed, pair, timeframe)
            
            results[timeframe] = processed
        
        return results
    
    def save_processed_data(
        self,
        df: pd.DataFrame,
        pair: str,
        timeframe: Optional[str] = None
    ) -> str:
        """
        Save processed data to Parquet with partitioning.
        
        Args:
            df: Processed dataframe
            pair: Trading pair
            timeframe: Timeframe (optional, for filename)
            
        Returns:
            File path where data was saved
        """
        if "timestamp" not in df.columns:
            raise ValueError("DataFrame must have 'timestamp' column")
        
        # Get timestamp for partitioning (use most recent)
        timestamp = df["timestamp"].max()
        
        # Generate partitioned path
        base_path = f"{self.output_dir}/{pair}"
        if timeframe:
            base_path = f"{base_path}/{timeframe}"
        
        filepath = StorageUtils.get_partitioned_path(
            base_path,
            pair="",  # Already in base path
            timestamp=timestamp,
            file_format="parquet"
        )
        
        # Save
        DataConverter.to_parquet(df, filepath)
        
        return filepath
    
    def validate_pipeline(self, df: pd.DataFrame, pair: str) -> Dict[str, Any]:
        """
        Validate data meets quality standards.
        
        Args:
            df: Processed dataframe
            pair: Trading pair
            
        Returns:
            Validation results
        """
        logger.info(f"Validating data for {pair}")
        
        results = {
            "pair": pair,
            "passed": True,
            "issues": []
        }
        
        # Check 1: Missing values < 0.1%
        missing = DataQuality.check_missing_data(df)
        if missing:
            max_missing = max(missing.values())
            if max_missing > 0.1:
                results["passed"] = False
                results["issues"].append(f"Missing values: {max_missing:.2f}% (threshold: 0.1%)")
        
        # Check 2: No gaps > 1 hour
        if "timestamp" in df.columns:
            gaps = DataQuality.check_gaps(df, max_gap_minutes=60)
            if len(gaps) > 0:
                results["passed"] = False
                results["issues"].append(f"Found {len(gaps)} gaps > 1 hour")
        
        # Check 3: No invalid prices
        invalid_prices = DataQuality.check_price_validity(df)
        if len(invalid_prices) > 0:
            results["passed"] = False
            results["issues"].append(f"Found {len(invalid_prices)} invalid prices")
        
        # Check 4: Data quality score > 80
        quality = DataQuality.calculate_quality_score(df)
        if quality["overall_score"] < 80:
            results["passed"] = False
            results["issues"].append(
                f"Quality score: {quality['overall_score']:.1f}/100 (threshold: 80)"
            )
        
        results["quality_metrics"] = quality
        
        if results["passed"]:
            logger.info(f"Validation passed for {pair}")
        else:
            logger.warning(f"Validation failed for {pair}: {results['issues']}")
        
        return results
