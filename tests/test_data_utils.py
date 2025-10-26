"""
Tests for data utilities module.
"""

import pytest
from datetime import datetime, time
import pandas as pd
import numpy as np
from pathlib import Path
import tempfile
import shutil
import sys

# Add core to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.data_utils import (
    DateTimeUtils,
    DataConverter,
    DataQuality,
    StorageUtils,
    format_pair,
    parse_timeframe
)


class TestDateTimeUtils:
    """Test date/time utilities."""
    
    def test_to_utc(self):
        """Test conversion to UTC."""
        dt = datetime(2024, 1, 1, 12, 0, 0)
        utc_dt = DateTimeUtils.to_utc(dt, "UTC")
        assert utc_dt.tzinfo is not None
    
    def test_get_session(self):
        """Test session detection."""
        # London session
        london_time = datetime(2024, 1, 1, 10, 0, 0)
        session = DateTimeUtils.get_session(london_time)
        assert session == "london"
        
        # New York session
        ny_time = datetime(2024, 1, 1, 15, 0, 0)
        session = DateTimeUtils.get_session(ny_time)
        assert session == "new_york"
    
    def test_filter_by_session(self):
        """Test filtering by trading session."""
        # Create sample data
        dates = pd.date_range("2024-01-01", periods=24, freq="H", tz="UTC")
        df = pd.DataFrame({"timestamp": dates, "value": range(24)})
        
        # Filter for London session
        filtered = DateTimeUtils.filter_by_session(df, ["london"])
        assert len(filtered) > 0
        assert len(filtered) < len(df)
    
    def test_date_range(self):
        """Test date range generation."""
        dates = DateTimeUtils.date_range("2024-01-01", "2024-01-10", freq="D")
        assert len(dates) == 10


class TestDataConverter:
    """Test data converter utilities."""
    
    def test_tick_to_ohlc(self):
        """Test tick to OHLC conversion."""
        # Create sample tick data
        timestamps = pd.date_range("2024-01-01", periods=100, freq="10S", tz="UTC")
        tick_data = pd.DataFrame({
            "timestamp": timestamps,
            "price": np.random.randn(100).cumsum() + 100,
            "volume": np.random.randint(1, 100, 100)
        })
        
        # Convert to 1-minute OHLC
        ohlc = DataConverter.tick_to_ohlc(tick_data, "1min")
        
        assert len(ohlc) > 0
        assert "open" in ohlc.columns
        assert "high" in ohlc.columns
        assert "low" in ohlc.columns
        assert "close" in ohlc.columns
        assert "volume" in ohlc.columns
    
    def test_resample_ohlc(self):
        """Test OHLC resampling."""
        # Create sample OHLC data
        timestamps = pd.date_range("2024-01-01", periods=100, freq="1min", tz="UTC")
        ohlc = pd.DataFrame({
            "timestamp": timestamps,
            "open": np.random.randn(100).cumsum() + 100,
            "high": np.random.randn(100).cumsum() + 101,
            "low": np.random.randn(100).cumsum() + 99,
            "close": np.random.randn(100).cumsum() + 100,
            "volume": np.random.randint(1, 100, 100)
        })
        
        # Resample to 5 minutes
        resampled = DataConverter.resample_ohlc(ohlc, "5min")
        
        assert len(resampled) < len(ohlc)
        assert len(resampled) == 20  # 100 minutes / 5
    
    def test_parquet_io(self):
        """Test Parquet save/load."""
        # Create sample data
        df = pd.DataFrame({
            "timestamp": pd.date_range("2024-01-01", periods=10, tz="UTC"),
            "value": range(10)
        })
        
        # Save and load
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = f"{tmpdir}/test.parquet"
            DataConverter.to_parquet(df, filepath)
            
            loaded = DataConverter.from_parquet(filepath)
            
            assert len(loaded) == len(df)
            assert list(loaded.columns) == list(df.columns)
    
    def test_csv_io(self):
        """Test CSV save/load."""
        df = pd.DataFrame({
            "timestamp": pd.date_range("2024-01-01", periods=10, tz="UTC"),
            "value": range(10)
        })
        
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = f"{tmpdir}/test.csv"
            DataConverter.to_csv(df, filepath)
            
            loaded = DataConverter.from_csv(filepath)
            
            assert len(loaded) == len(df)


class TestDataQuality:
    """Test data quality checks."""
    
    def test_check_missing_data(self):
        """Test missing data detection."""
        df = pd.DataFrame({
            "a": [1, 2, None, 4, 5],
            "b": [1, 2, 3, 4, 5],
            "c": [None, None, 3, 4, 5]
        })
        
        missing = DataQuality.check_missing_data(df)
        
        assert "a" in missing
        assert "c" in missing
        assert "b" not in missing
        assert missing["a"] == 20.0  # 1 out of 5 = 20%
        assert missing["c"] == 40.0  # 2 out of 5 = 40%
    
    def test_check_gaps(self):
        """Test gap detection."""
        # Create data with gaps
        timestamps = list(pd.date_range("2024-01-01 00:00", periods=10, freq="1min", tz="UTC"))
        # Add a 2-hour gap
        timestamps.extend(list(pd.date_range("2024-01-01 02:10", periods=10, freq="1min", tz="UTC")))
        
        df = pd.DataFrame({
            "timestamp": timestamps,
            "value": range(20)
        })
        
        gaps = DataQuality.check_gaps(df, max_gap_minutes=60)
        
        assert len(gaps) > 0
    
    def test_check_price_validity(self):
        """Test price validity checks."""
        # Create data with some invalid prices
        df = pd.DataFrame({
            "timestamp": pd.date_range("2024-01-01", periods=10, tz="UTC"),
            "open": [100, 101, 102, -5, 104, 105, 106, 107, 108, 109],  # Negative price
            "high": [101, 102, 103, 104, 105, 106, 107, 108, 109, 110],
            "low": [99, 100, 101, 102, 103, 104, 105, 106, 107, 108],
            "close": [100, 101, 102, 103, 104, 105, 106, 107, 108, 109]
        })
        
        invalid = DataQuality.check_price_validity(df)
        
        assert len(invalid) > 0
    
    def test_calculate_quality_score(self):
        """Test quality score calculation."""
        # Create good quality data
        df = pd.DataFrame({
            "timestamp": pd.date_range("2024-01-01", periods=100, freq="1min", tz="UTC"),
            "open": np.random.randn(100).cumsum() + 100,
            "high": np.random.randn(100).cumsum() + 101,
            "low": np.random.randn(100).cumsum() + 99,
            "close": np.random.randn(100).cumsum() + 100
        })
        
        # Ensure OHLC relationships are valid
        df["high"] = df[["open", "high", "close"]].max(axis=1)
        df["low"] = df[["open", "low", "close"]].min(axis=1)
        
        quality = DataQuality.calculate_quality_score(df)
        
        assert "overall_score" in quality
        assert quality["overall_score"] >= 0
        assert quality["overall_score"] <= 100


class TestStorageUtils:
    """Test storage utilities."""
    
    def test_get_partitioned_path(self):
        """Test partitioned path generation."""
        timestamp = datetime(2024, 1, 15, 12, 0, 0)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            path = StorageUtils.get_partitioned_path(
                tmpdir,
                "EURUSD",
                timestamp
            )
            
            assert "EURUSD" in path
            assert "year=2024" in path
            assert "month=01" in path
            assert path.endswith(".parquet")
    
    def test_optimize_dtypes(self):
        """Test dtype optimization."""
        df = pd.DataFrame({
            "small_int": [1, 2, 3, 4, 5],
            "large_int": [1000000, 2000000, 3000000, 4000000, 5000000],
            "float_col": [1.1, 2.2, 3.3, 4.4, 5.5]
        })
        
        original_size = df.memory_usage(deep=True).sum()
        
        optimized = StorageUtils.optimize_dtypes(df)
        
        optimized_size = optimized.memory_usage(deep=True).sum()
        
        # Optimized should be smaller or equal
        assert optimized_size <= original_size


class TestHelperFunctions:
    """Test helper functions."""
    
    def test_format_pair(self):
        """Test pair formatting."""
        assert format_pair("EUR/USD") == "EURUSD"
        assert format_pair("EUR-USD") == "EURUSD"
        assert format_pair("EUR_USD") == "EURUSD"
        assert format_pair("eurusd") == "EURUSD"
    
    def test_parse_timeframe(self):
        """Test timeframe parsing."""
        value, unit = parse_timeframe("5min")
        assert value == 5
        assert unit == "min"
        
        value, unit = parse_timeframe("1H")
        assert value == 1
        assert unit == "H"
        
        value, unit = parse_timeframe("D1")
        assert value == 1
        assert unit == "D"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
