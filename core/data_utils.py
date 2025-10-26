"""
Data utilities for AxiomFX trading system.

Provides timezone handling, data format conversion, quality metrics, and storage optimization.
"""

import os
from datetime import datetime, time, timedelta
from typing import Optional, Dict, List, Tuple, Any
from pathlib import Path

import pandas as pd
import numpy as np
import pytz
from loguru import logger


class DateTimeUtils:
    """Utilities for date/time handling and timezone conversions."""
    
    # Trading session times (in UTC)
    SESSIONS = {
        "tokyo": {"start": time(0, 0), "end": time(9, 0)},
        "london": {"start": time(8, 0), "end": time(17, 0)},
        "new_york": {"start": time(13, 0), "end": time(22, 0)},
        "sydney": {"start": time(22, 0), "end": time(7, 0)},
    }
    
    @staticmethod
    def to_utc(dt: datetime, tz_name: str = "UTC") -> datetime:
        """
        Convert datetime to UTC.
        
        Args:
            dt: Datetime object
            tz_name: Source timezone name (e.g., 'America/New_York')
            
        Returns:
            UTC datetime
        """
        if dt.tzinfo is None:
            # Naive datetime - assume it's in specified timezone
            source_tz = pytz.timezone(tz_name)
            dt = source_tz.localize(dt)
        return dt.astimezone(pytz.UTC)
    
    @staticmethod
    def from_utc(dt: datetime, tz_name: str) -> datetime:
        """
        Convert UTC datetime to target timezone.
        
        Args:
            dt: UTC datetime
            tz_name: Target timezone name
            
        Returns:
            Localized datetime
        """
        if dt.tzinfo is None:
            dt = pytz.UTC.localize(dt)
        target_tz = pytz.timezone(tz_name)
        return dt.astimezone(target_tz)
    
    @staticmethod
    def get_session(dt: datetime) -> Optional[str]:
        """
        Determine which trading session a datetime falls in.
        
        Args:
            dt: Datetime in UTC
            
        Returns:
            Session name or None if not in any major session
        """
        dt_time = dt.time()
        
        for session_name, times in DateTimeUtils.SESSIONS.items():
            start_time = times["start"]
            end_time = times["end"]
            
            # Handle sessions that cross midnight
            if start_time > end_time:
                if dt_time >= start_time or dt_time < end_time:
                    return session_name
            else:
                if start_time <= dt_time < end_time:
                    return session_name
        
        return None
    
    @staticmethod
    def filter_by_session(
        df: pd.DataFrame, 
        sessions: List[str],
        timestamp_col: str = "timestamp"
    ) -> pd.DataFrame:
        """
        Filter dataframe by trading sessions.
        
        Args:
            df: DataFrame with timestamp column
            sessions: List of session names to include
            timestamp_col: Name of timestamp column
            
        Returns:
            Filtered dataframe
        """
        if timestamp_col not in df.columns:
            raise ValueError(f"Column '{timestamp_col}' not found in dataframe")
        
        # Ensure timezone-aware
        if df[timestamp_col].dt.tz is None:
            df[timestamp_col] = pd.to_datetime(df[timestamp_col], utc=True)
        
        mask = df[timestamp_col].apply(
            lambda x: DateTimeUtils.get_session(x) in sessions
        )
        
        return df[mask].copy()
    
    @staticmethod
    def is_trading_hours(dt: datetime, sessions: List[str]) -> bool:
        """
        Check if datetime falls within specified trading sessions.
        
        Args:
            dt: Datetime to check (UTC)
            sessions: List of session names
            
        Returns:
            True if in trading hours
        """
        current_session = DateTimeUtils.get_session(dt)
        return current_session in sessions if current_session else False
    
    @staticmethod
    def date_range(
        start: str, 
        end: str, 
        freq: str = "D"
    ) -> pd.DatetimeIndex:
        """
        Generate date range.
        
        Args:
            start: Start date (YYYY-MM-DD)
            end: End date (YYYY-MM-DD)
            freq: Frequency ('D', 'H', etc.)
            
        Returns:
            DatetimeIndex
        """
        return pd.date_range(start=start, end=end, freq=freq, tz="UTC")


class DataConverter:
    """Utilities for data format conversion."""
    
    @staticmethod
    def tick_to_ohlc(
        tick_data: pd.DataFrame,
        timeframe: str = "1min",
        price_col: str = "price",
        volume_col: Optional[str] = "volume"
    ) -> pd.DataFrame:
        """
        Convert tick data to OHLC format.
        
        Args:
            tick_data: DataFrame with tick data (must have timestamp and price)
            timeframe: Resampling timeframe (e.g., '1min', '5min', '1H')
            price_col: Name of price column
            volume_col: Name of volume column (optional)
            
        Returns:
            OHLC dataframe
        """
        if "timestamp" not in tick_data.columns:
            raise ValueError("tick_data must have 'timestamp' column")
        if price_col not in tick_data.columns:
            raise ValueError(f"tick_data must have '{price_col}' column")
        
        # Set timestamp as index
        df = tick_data.set_index("timestamp")
        
        # Resample
        ohlc_dict = {
            price_col: ["first", "max", "min", "last"]
        }
        
        if volume_col and volume_col in df.columns:
            ohlc_dict[volume_col] = "sum"
        
        ohlc = df.resample(timeframe).agg(ohlc_dict)
        
        # Flatten column names
        if volume_col and volume_col in df.columns:
            ohlc.columns = ["open", "high", "low", "close", "volume"]
        else:
            ohlc.columns = ["open", "high", "low", "close"]
        
        # Remove rows with NaN (no ticks in that period)
        ohlc = ohlc.dropna()
        
        return ohlc.reset_index()
    
    @staticmethod
    def resample_ohlc(
        ohlc_data: pd.DataFrame,
        target_timeframe: str
    ) -> pd.DataFrame:
        """
        Resample OHLC data to different timeframe.
        
        Args:
            ohlc_data: OHLC dataframe
            target_timeframe: Target timeframe (e.g., '5min', '1H')
            
        Returns:
            Resampled OHLC dataframe
        """
        required_cols = ["timestamp", "open", "high", "low", "close"]
        for col in required_cols:
            if col not in ohlc_data.columns:
                raise ValueError(f"Missing required column: {col}")
        
        df = ohlc_data.set_index("timestamp")
        
        agg_dict = {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last"
        }
        
        if "volume" in df.columns:
            agg_dict["volume"] = "sum"
        
        resampled = df.resample(target_timeframe).agg(agg_dict)
        resampled = resampled.dropna()
        
        return resampled.reset_index()
    
    @staticmethod
    def to_csv(df: pd.DataFrame, filepath: str) -> None:
        """Save dataframe to CSV."""
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(filepath, index=False)
        logger.info(f"Saved {len(df)} rows to {filepath}")
    
    @staticmethod
    def from_csv(filepath: str) -> pd.DataFrame:
        """Load dataframe from CSV."""
        df = pd.read_csv(filepath)
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df
    
    @staticmethod
    def to_parquet(
        df: pd.DataFrame, 
        filepath: str,
        compression: str = "snappy"
    ) -> None:
        """
        Save dataframe to Parquet format.
        
        Args:
            df: DataFrame to save
            filepath: Output file path
            compression: Compression algorithm ('snappy', 'gzip', 'brotli')
        """
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(filepath, compression=compression, index=False)
        logger.info(f"Saved {len(df)} rows to {filepath}")
    
    @staticmethod
    def from_parquet(filepath: str) -> pd.DataFrame:
        """Load dataframe from Parquet format."""
        df = pd.read_parquet(filepath)
        if "timestamp" in df.columns and df["timestamp"].dt.tz is None:
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df


class DataQuality:
    """Utilities for data quality validation and metrics."""
    
    @staticmethod
    def check_missing_data(df: pd.DataFrame) -> Dict[str, float]:
        """
        Calculate percentage of missing values per column.
        
        Returns:
            Dictionary with column names and missing percentages
        """
        missing = df.isnull().sum()
        total = len(df)
        percentages = (missing / total * 100).to_dict()
        return {k: v for k, v in percentages.items() if v > 0}
    
    @staticmethod
    def check_gaps(
        df: pd.DataFrame,
        expected_freq: str = "1min",
        timestamp_col: str = "timestamp",
        max_gap_minutes: int = 60
    ) -> List[Dict[str, Any]]:
        """
        Detect gaps in time series data.
        
        Args:
            df: DataFrame with timestamp column
            expected_freq: Expected frequency
            timestamp_col: Name of timestamp column
            max_gap_minutes: Maximum acceptable gap in minutes
            
        Returns:
            List of gaps detected (start, end, duration)
        """
        if timestamp_col not in df.columns:
            raise ValueError(f"Column '{timestamp_col}' not found")
        
        df = df.sort_values(timestamp_col)
        time_diffs = df[timestamp_col].diff()
        
        # Find gaps larger than expected
        max_gap = timedelta(minutes=max_gap_minutes)
        gaps = []
        
        for idx, diff in enumerate(time_diffs):
            if pd.notna(diff) and diff > max_gap:
                gap_info = {
                    "start": df[timestamp_col].iloc[idx - 1],
                    "end": df[timestamp_col].iloc[idx],
                    "duration": diff,
                    "index": idx
                }
                gaps.append(gap_info)
        
        return gaps
    
    @staticmethod
    def check_price_validity(
        df: pd.DataFrame,
        price_cols: List[str] = ["open", "high", "low", "close"],
        max_deviation_pct: float = 5.0
    ) -> pd.DataFrame:
        """
        Check for invalid price movements.
        
        Args:
            df: OHLC dataframe
            price_cols: Price columns to check
            max_deviation_pct: Maximum % price change considered valid
            
        Returns:
            DataFrame with invalid rows
        """
        invalid_rows = []
        
        for col in price_cols:
            if col not in df.columns:
                continue
            
            # Check for negative prices
            negative = df[df[col] <= 0]
            if len(negative) > 0:
                invalid_rows.append(negative)
            
            # Check for extreme price changes
            pct_change = df[col].pct_change().abs() * 100
            extreme = df[pct_change > max_deviation_pct]
            if len(extreme) > 0:
                invalid_rows.append(extreme)
        
        # Check OHLC relationships
        if all(col in df.columns for col in ["open", "high", "low", "close"]):
            invalid_ohlc = df[
                (df["high"] < df["low"]) |
                (df["high"] < df["open"]) |
                (df["high"] < df["close"]) |
                (df["low"] > df["open"]) |
                (df["low"] > df["close"])
            ]
            if len(invalid_ohlc) > 0:
                invalid_rows.append(invalid_ohlc)
        
        if invalid_rows:
            return pd.concat(invalid_rows).drop_duplicates()
        else:
            return pd.DataFrame()
    
    @staticmethod
    def check_spread_validity(
        df: pd.DataFrame,
        bid_col: str = "bid",
        ask_col: str = "ask",
        max_spread_multiplier: float = 3.0
    ) -> pd.DataFrame:
        """
        Check for invalid spreads.
        
        Args:
            df: DataFrame with bid/ask columns
            bid_col: Bid price column
            ask_col: Ask price column
            max_spread_multiplier: Maximum spread as multiple of normal
            
        Returns:
            DataFrame with invalid spreads
        """
        if bid_col not in df.columns or ask_col not in df.columns:
            return pd.DataFrame()
        
        df_copy = df.copy()
        df_copy["spread"] = df_copy[ask_col] - df_copy[bid_col]
        
        # Calculate normal spread (median)
        normal_spread = df_copy["spread"].median()
        max_spread = normal_spread * max_spread_multiplier
        
        # Find invalid spreads
        invalid = df_copy[
            (df_copy["spread"] < 0) |  # Negative spread
            (df_copy["spread"] > max_spread)  # Too wide
        ]
        
        return invalid
    
    @staticmethod
    def calculate_quality_score(df: pd.DataFrame) -> Dict[str, Any]:
        """
        Calculate overall data quality score.
        
        Returns:
            Dictionary with quality metrics and overall score
        """
        metrics = {}
        
        # Missing data
        missing = DataQuality.check_missing_data(df)
        metrics["missing_pct"] = max(missing.values()) if missing else 0.0
        
        # Gaps (if timestamp column exists)
        if "timestamp" in df.columns:
            gaps = DataQuality.check_gaps(df, max_gap_minutes=60)
            metrics["num_gaps"] = len(gaps)
            metrics["gap_impact_pct"] = (len(gaps) / len(df) * 100) if len(df) > 0 else 0
        else:
            metrics["num_gaps"] = 0
            metrics["gap_impact_pct"] = 0
        
        # Invalid prices
        price_cols = [c for c in ["open", "high", "low", "close"] if c in df.columns]
        if price_cols:
            invalid_prices = DataQuality.check_price_validity(df)
            metrics["invalid_prices_pct"] = (len(invalid_prices) / len(df) * 100) if len(df) > 0 else 0
        else:
            metrics["invalid_prices_pct"] = 0
        
        # Calculate overall score (0-100)
        # Penalize for missing data, gaps, and invalid prices
        score = 100.0
        score -= min(metrics["missing_pct"], 30)  # Max 30 point deduction
        score -= min(metrics["gap_impact_pct"] * 2, 30)  # Max 30 point deduction
        score -= min(metrics["invalid_prices_pct"] * 10, 40)  # Max 40 point deduction
        
        metrics["overall_score"] = max(score, 0)
        
        return metrics


class StorageUtils:
    """Utilities for data storage optimization."""
    
    @staticmethod
    def get_partitioned_path(
        base_path: str,
        pair: str,
        timestamp: datetime,
        file_format: str = "parquet"
    ) -> str:
        """
        Generate partitioned file path.
        
        Format: base_path/pair/year=YYYY/month=MM/data.parquet
        
        Args:
            base_path: Base directory path
            pair: Trading pair (e.g., 'EURUSD')
            timestamp: Datetime for partitioning
            file_format: File format extension
            
        Returns:
            Full file path
        """
        year = timestamp.year
        month = f"{timestamp.month:02d}"
        
        path = Path(base_path) / pair / f"year={year}" / f"month={month}"
        path.mkdir(parents=True, exist_ok=True)
        
        filename = f"data.{file_format}"
        return str(path / filename)
    
    @staticmethod
    def get_storage_size(directory: str) -> Dict[str, int]:
        """
        Calculate storage size for directory.
        
        Returns:
            Dictionary with size in bytes and human-readable format
        """
        total_size = 0
        
        for dirpath, dirnames, filenames in os.walk(directory):
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                if os.path.exists(filepath):
                    total_size += os.path.getsize(filepath)
        
        # Human readable
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if total_size < 1024.0:
                size_str = f"{total_size:.2f} {unit}"
                break
            total_size /= 1024.0
        else:
            size_str = f"{total_size:.2f} PB"
        
        return {
            "bytes": total_size,
            "human_readable": size_str
        }
    
    @staticmethod
    def optimize_dtypes(df: pd.DataFrame) -> pd.DataFrame:
        """
        Optimize dataframe dtypes to reduce memory usage.
        
        Args:
            df: DataFrame to optimize
            
        Returns:
            Optimized dataframe
        """
        df_opt = df.copy()
        
        for col in df_opt.columns:
            col_type = df_opt[col].dtype
            
            if col_type != object and col != "timestamp":
                # Numeric columns
                c_min = df_opt[col].min()
                c_max = df_opt[col].max()
                
                # Integer columns
                if str(col_type)[:3] == 'int':
                    if c_min > np.iinfo(np.int8).min and c_max < np.iinfo(np.int8).max:
                        df_opt[col] = df_opt[col].astype(np.int8)
                    elif c_min > np.iinfo(np.int16).min and c_max < np.iinfo(np.int16).max:
                        df_opt[col] = df_opt[col].astype(np.int16)
                    elif c_min > np.iinfo(np.int32).min and c_max < np.iinfo(np.int32).max:
                        df_opt[col] = df_opt[col].astype(np.int32)
                
                # Float columns
                else:
                    if c_min > np.finfo(np.float32).min and c_max < np.finfo(np.float32).max:
                        df_opt[col] = df_opt[col].astype(np.float32)
        
        return df_opt


def format_pair(pair: str) -> str:
    """
    Normalize pair format (e.g., 'EUR/USD' -> 'EURUSD').
    
    Args:
        pair: Trading pair
        
    Returns:
        Normalized pair string
    """
    return pair.replace("/", "").replace("-", "").replace("_", "").upper()


def parse_timeframe(timeframe: str) -> Tuple[int, str]:
    """
    Parse timeframe string to value and unit.
    
    Args:
        timeframe: Timeframe string (e.g., '5min', '1H', '1D')
        
    Returns:
        Tuple of (value, unit)
        
    Examples:
        '5min' -> (5, 'min')
        '1H' -> (1, 'H')
        'D1' -> (1, 'D')
    """
    import re
    
    # Handle both formats: '5min' and 'M5'
    match = re.match(r'(\d+)([a-zA-Z]+)', timeframe)
    if match:
        return int(match.group(1)), match.group(2)
    
    match = re.match(r'([a-zA-Z]+)(\d+)', timeframe)
    if match:
        return int(match.group(2)), match.group(1)
    
    raise ValueError(f"Invalid timeframe format: {timeframe}")
