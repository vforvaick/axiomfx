"""
Data manager for AxiomFX trading system.

Provides unified interface for historical and real-time data with caching.
"""

import os
from typing import Optional, Dict, List, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
import pickle

import pandas as pd
import numpy as np
from loguru import logger

from .data_utils import (
    format_pair, 
    DateTimeUtils, 
    DataConverter, 
    StorageUtils,
    parse_timeframe
)
from .data_feed import DataFeedBase, TickData


class DataCache:
    """
    In-memory cache for frequently accessed data.
    
    Uses LRU eviction when cache size limit is reached.
    """
    
    def __init__(self, max_size_mb: int = 500):
        """
        Initialize cache.
        
        Args:
            max_size_mb: Maximum cache size in megabytes
        """
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.access_times: Dict[str, datetime] = {}
        self.sizes: Dict[str, int] = {}
        self.total_size = 0
    
    def get(self, key: str) -> Optional[pd.DataFrame]:
        """Get item from cache."""
        if key in self.cache:
            self.access_times[key] = datetime.utcnow()
            return self.cache[key]["data"].copy()
        return None
    
    def put(self, key: str, data: pd.DataFrame) -> None:
        """Put item in cache."""
        # Calculate size
        size = data.memory_usage(deep=True).sum()
        
        # Evict if necessary
        while self.total_size + size > self.max_size_bytes and self.cache:
            self._evict_lru()
        
        # Add to cache
        self.cache[key] = {
            "data": data.copy(),
            "timestamp": datetime.utcnow()
        }
        self.access_times[key] = datetime.utcnow()
        self.sizes[key] = size
        self.total_size += size
        
        logger.debug(f"Cached {key}: {size / 1024 / 1024:.2f} MB")
    
    def _evict_lru(self) -> None:
        """Evict least recently used item."""
        if not self.access_times:
            return
        
        # Find LRU key
        lru_key = min(self.access_times.items(), key=lambda x: x[1])[0]
        
        # Remove
        self.total_size -= self.sizes[lru_key]
        del self.cache[lru_key]
        del self.access_times[lru_key]
        del self.sizes[lru_key]
        
        logger.debug(f"Evicted {lru_key} from cache")
    
    def invalidate(self, key: str) -> None:
        """Remove item from cache."""
        if key in self.cache:
            self.total_size -= self.sizes[key]
            del self.cache[key]
            del self.access_times[key]
            del self.sizes[key]
    
    def clear(self) -> None:
        """Clear entire cache."""
        self.cache.clear()
        self.access_times.clear()
        self.sizes.clear()
        self.total_size = 0
        logger.info("Cache cleared")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "num_items": len(self.cache),
            "total_size_mb": self.total_size / 1024 / 1024,
            "max_size_mb": self.max_size_bytes / 1024 / 1024,
            "utilization_pct": (self.total_size / self.max_size_bytes) * 100
        }


class DataManager:
    """
    Unified interface for historical and real-time market data.
    
    Features:
    - Load historical data from Parquet files
    - Access real-time data from feeds
    - Intelligent caching for performance
    - Data versioning and integrity checks
    - Memory-efficient loading for large datasets
    """
    
    def __init__(
        self,
        data_dir: str = "./data",
        cache_size_mb: int = 500,
        enable_cache: bool = True
    ):
        """
        Initialize data manager.
        
        Args:
            data_dir: Base directory for data storage
            cache_size_mb: Maximum cache size in MB
            enable_cache: Enable in-memory caching
        """
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / "processed"
        self.raw_dir = self.data_dir / "raw"
        
        # Create directories
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        
        # Cache
        self.enable_cache = enable_cache
        self.cache = DataCache(max_size_mb=cache_size_mb) if enable_cache else None
        
        # Data feeds (optional)
        self.feeds: Dict[str, DataFeedBase] = {}
        
        logger.info(f"DataManager initialized (data_dir={data_dir}, cache={enable_cache})")
    
    def add_feed(self, name: str, feed: DataFeedBase) -> None:
        """
        Add real-time data feed.
        
        Args:
            name: Feed identifier
            feed: DataFeedBase instance
        """
        self.feeds[name] = feed
        logger.info(f"Added feed: {name}")
    
    def get_historical_data(
        self,
        pair: str,
        timeframe: str = "1H",
        start: Optional[Union[str, datetime]] = None,
        end: Optional[Union[str, datetime]] = None,
        columns: Optional[List[str]] = None
    ) -> pd.DataFrame:
        """
        Load historical OHLC data.
        
        Args:
            pair: Trading pair (e.g., 'EUR/USD')
            timeframe: Timeframe (e.g., '1min', '1H', '1D')
            start: Start date (YYYY-MM-DD or datetime)
            end: End date (YYYY-MM-DD or datetime)
            columns: Specific columns to load (for memory efficiency)
            
        Returns:
            DataFrame with historical data
        """
        pair = format_pair(pair)
        
        # Check cache
        cache_key = f"{pair}_{timeframe}_{start}_{end}"
        if self.cache and self.enable_cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                logger.debug(f"Cache hit: {cache_key}")
                return cached
        
        # Load from disk
        logger.info(f"Loading historical data: {pair} {timeframe} from {start} to {end}")
        
        # Find data files
        pair_dir = self.processed_dir / pair / timeframe
        
        if not pair_dir.exists():
            logger.warning(f"No data found for {pair} {timeframe}")
            return pd.DataFrame()
        
        # Load partitioned data
        dataframes = []
        
        for year_dir in pair_dir.glob("year=*"):
            for month_dir in year_dir.glob("month=*"):
                parquet_file = month_dir / "data.parquet"
                
                if parquet_file.exists():
                    try:
                        df = DataConverter.from_parquet(str(parquet_file))
                        
                        # Filter by date range
                        if start or end:
                            mask = pd.Series([True] * len(df))
                            
                            if start:
                                start_dt = pd.to_datetime(start, utc=True)
                                mask &= df["timestamp"] >= start_dt
                            
                            if end:
                                end_dt = pd.to_datetime(end, utc=True)
                                mask &= df["timestamp"] <= end_dt
                            
                            df = df[mask]
                        
                        # Select specific columns
                        if columns and len(df) > 0:
                            available_cols = [c for c in columns if c in df.columns]
                            if "timestamp" not in available_cols:
                                available_cols.insert(0, "timestamp")
                            df = df[available_cols]
                        
                        if len(df) > 0:
                            dataframes.append(df)
                    
                    except Exception as e:
                        logger.error(f"Error loading {parquet_file}: {e}")
        
        if not dataframes:
            logger.warning(f"No data found for {pair} {timeframe} in date range")
            return pd.DataFrame()
        
        # Concatenate and sort
        result = pd.concat(dataframes, ignore_index=True)
        result = result.sort_values("timestamp").reset_index(drop=True)
        
        # Remove duplicates
        result = result.drop_duplicates(subset=["timestamp"], keep="first")
        
        logger.info(f"Loaded {len(result)} rows for {pair} {timeframe}")
        
        # Cache result
        if self.cache and self.enable_cache:
            self.cache.put(cache_key, result)
        
        return result
    
    def get_realtime_data(
        self,
        pair: str,
        n: int = 100
    ) -> pd.DataFrame:
        """
        Get recent real-time ticks.
        
        Args:
            pair: Trading pair
            n: Number of recent ticks
            
        Returns:
            DataFrame with tick data
        """
        pair = format_pair(pair)
        
        # Try each feed
        for name, feed in self.feeds.items():
            df = feed.get_ticks_as_dataframe(pair, n)
            if len(df) > 0:
                return df
        
        logger.warning(f"No real-time data available for {pair}")
        return pd.DataFrame()
    
    def get_latest_tick(self, pair: str) -> Optional[TickData]:
        """
        Get most recent tick.
        
        Args:
            pair: Trading pair
            
        Returns:
            Latest TickData or None
        """
        pair = format_pair(pair)
        
        for feed in self.feeds.values():
            tick = feed.get_latest_tick(pair)
            if tick:
                return tick
        
        return None
    
    def get_data_for_backtest(
        self,
        pairs: List[str],
        timeframe: str,
        start: Union[str, datetime],
        end: Union[str, datetime],
        features: Optional[List[str]] = None
    ) -> Dict[str, pd.DataFrame]:
        """
        Load optimized data for backtesting.
        
        Args:
            pairs: List of trading pairs
            timeframe: Timeframe
            start: Start date
            end: End date
            features: Required features (for memory efficiency)
            
        Returns:
            Dictionary mapping pair to DataFrame
        """
        logger.info(f"Loading backtest data: {len(pairs)} pairs, {timeframe}, {start} to {end}")
        
        results = {}
        
        for pair in pairs:
            df = self.get_historical_data(
                pair=pair,
                timeframe=timeframe,
                start=start,
                end=end,
                columns=features
            )
            
            if len(df) > 0:
                results[format_pair(pair)] = df
            else:
                logger.warning(f"No data loaded for {pair}")
        
        return results
    
    def get_data_summary(self, pair: str) -> Dict[str, Any]:
        """
        Get summary of available data for pair.
        
        Args:
            pair: Trading pair
            
        Returns:
            Dictionary with data availability info
        """
        pair = format_pair(pair)
        pair_dir = self.processed_dir / pair
        
        if not pair_dir.exists():
            return {
                "pair": pair,
                "available": False
            }
        
        timeframes = []
        total_size = 0
        date_ranges = {}
        
        for timeframe_dir in pair_dir.iterdir():
            if timeframe_dir.is_dir():
                timeframe = timeframe_dir.name
                
                # Find date range
                min_date = None
                max_date = None
                
                for year_dir in timeframe_dir.glob("year=*"):
                    for month_dir in year_dir.glob("month=*"):
                        parquet_file = month_dir / "data.parquet"
                        
                        if parquet_file.exists():
                            total_size += parquet_file.stat().st_size
                            
                            # Quick load to get date range
                            try:
                                df = DataConverter.from_parquet(str(parquet_file))
                                
                                if min_date is None or df["timestamp"].min() < min_date:
                                    min_date = df["timestamp"].min()
                                
                                if max_date is None or df["timestamp"].max() > max_date:
                                    max_date = df["timestamp"].max()
                            
                            except Exception as e:
                                logger.error(f"Error reading {parquet_file}: {e}")
                
                timeframes.append(timeframe)
                date_ranges[timeframe] = {
                    "start": str(min_date) if min_date else None,
                    "end": str(max_date) if max_date else None
                }
        
        # Human readable size
        size_mb = total_size / 1024 / 1024
        
        return {
            "pair": pair,
            "available": True,
            "timeframes": timeframes,
            "date_ranges": date_ranges,
            "total_size_mb": round(size_mb, 2)
        }
    
    def get_all_pairs(self) -> List[str]:
        """Get list of all available pairs."""
        if not self.processed_dir.exists():
            return []
        
        pairs = []
        for pair_dir in self.processed_dir.iterdir():
            if pair_dir.is_dir():
                pairs.append(pair_dir.name)
        
        return sorted(pairs)
    
    def verify_data_integrity(
        self,
        pair: str,
        timeframe: str,
        start: Optional[str] = None,
        end: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Verify data integrity for pair/timeframe.
        
        Args:
            pair: Trading pair
            timeframe: Timeframe
            start: Start date (optional)
            end: End date (optional)
            
        Returns:
            Dictionary with integrity check results
        """
        logger.info(f"Verifying data integrity: {pair} {timeframe}")
        
        df = self.get_historical_data(pair, timeframe, start, end)
        
        if len(df) == 0:
            return {
                "pair": pair,
                "timeframe": timeframe,
                "status": "no_data",
                "issues": ["No data found"]
            }
        
        from .data_utils import DataQuality
        
        issues = []
        
        # Check for gaps
        gaps = DataQuality.check_gaps(df, max_gap_minutes=60)
        if gaps:
            issues.append(f"Found {len(gaps)} gaps > 1 hour")
        
        # Check for missing values
        missing = DataQuality.check_missing_data(df)
        if missing:
            for col, pct in missing.items():
                if pct > 0.1:
                    issues.append(f"Column {col}: {pct:.2f}% missing")
        
        # Check for invalid prices
        invalid = DataQuality.check_price_validity(df)
        if len(invalid) > 0:
            issues.append(f"Found {len(invalid)} invalid price records")
        
        # Overall quality score
        quality = DataQuality.calculate_quality_score(df)
        
        return {
            "pair": pair,
            "timeframe": timeframe,
            "status": "ok" if len(issues) == 0 else "issues",
            "num_records": len(df),
            "date_range": {
                "start": str(df["timestamp"].min()),
                "end": str(df["timestamp"].max())
            },
            "quality_score": quality["overall_score"],
            "issues": issues
        }
    
    def clear_cache(self) -> None:
        """Clear data cache."""
        if self.cache:
            self.cache.clear()
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        if self.cache:
            return self.cache.get_stats()
        return {"cache_enabled": False}
    
    def get_storage_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        raw_size = StorageUtils.get_storage_size(str(self.raw_dir))
        processed_size = StorageUtils.get_storage_size(str(self.processed_dir))
        
        return {
            "raw_data": raw_size,
            "processed_data": processed_size,
            "total_bytes": raw_size["bytes"] + processed_size["bytes"]
        }


class DataStream:
    """
    Memory-efficient streaming interface for large datasets.
    
    Useful for backtesting on large date ranges without loading everything into memory.
    """
    
    def __init__(
        self,
        data_manager: DataManager,
        pair: str,
        timeframe: str,
        start: Union[str, datetime],
        end: Union[str, datetime],
        chunk_size: int = 10000
    ):
        """
        Initialize data stream.
        
        Args:
            data_manager: DataManager instance
            pair: Trading pair
            timeframe: Timeframe
            start: Start date
            end: End date
            chunk_size: Number of rows to load per chunk
        """
        self.data_manager = data_manager
        self.pair = format_pair(pair)
        self.timeframe = timeframe
        self.start = pd.to_datetime(start, utc=True)
        self.end = pd.to_datetime(end, utc=True)
        self.chunk_size = chunk_size
        
        self.current_start = self.start
        self.exhausted = False
    
    def __iter__(self):
        """Make iterable."""
        return self
    
    def __next__(self) -> pd.DataFrame:
        """Get next chunk."""
        if self.exhausted or self.current_start >= self.end:
            raise StopIteration
        
        # Calculate chunk end
        chunk_end = self.current_start + timedelta(days=30)  # 30-day chunks
        if chunk_end > self.end:
            chunk_end = self.end
        
        # Load chunk
        df = self.data_manager.get_historical_data(
            pair=self.pair,
            timeframe=self.timeframe,
            start=self.current_start,
            end=chunk_end
        )
        
        if len(df) == 0:
            self.exhausted = True
            raise StopIteration
        
        # Update position
        self.current_start = df["timestamp"].max() + timedelta(seconds=1)
        
        return df


# Example usage
def example_usage():
    """Example: Using DataManager."""
    # Initialize manager
    manager = DataManager(
        data_dir="./data",
        cache_size_mb=500,
        enable_cache=True
    )
    
    # Load historical data
    df = manager.get_historical_data(
        pair="EUR/USD",
        timeframe="1H",
        start="2023-01-01",
        end="2023-12-31"
    )
    
    print(f"Loaded {len(df)} rows")
    print(df.head())
    
    # Get data summary
    summary = manager.get_data_summary("EURUSD")
    print(f"\nData summary: {summary}")
    
    # Verify integrity
    integrity = manager.verify_data_integrity("EURUSD", "1H")
    print(f"\nIntegrity check: {integrity}")
    
    # Get cache stats
    cache_stats = manager.get_cache_stats()
    print(f"\nCache stats: {cache_stats}")


if __name__ == "__main__":
    example_usage()
