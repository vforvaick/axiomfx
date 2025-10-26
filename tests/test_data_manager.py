"""
Tests for data manager module.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime
import tempfile
import sys
from pathlib import Path

# Add core to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.data_manager import DataManager, DataCache
from core.data_utils import DataConverter


class TestDataCache:
    """Test data cache."""
    
    def test_cache_put_get(self):
        """Test cache put and get."""
        cache = DataCache(max_size_mb=10)
        
        df = pd.DataFrame({"a": range(100), "b": range(100)})
        
        cache.put("test_key", df)
        retrieved = cache.get("test_key")
        
        assert retrieved is not None
        assert len(retrieved) == len(df)
        pd.testing.assert_frame_equal(retrieved, df)
    
    def test_cache_invalidate(self):
        """Test cache invalidation."""
        cache = DataCache(max_size_mb=10)
        
        df = pd.DataFrame({"a": range(100)})
        cache.put("test_key", df)
        
        cache.invalidate("test_key")
        
        assert cache.get("test_key") is None
    
    def test_cache_clear(self):
        """Test cache clear."""
        cache = DataCache(max_size_mb=10)
        
        cache.put("key1", pd.DataFrame({"a": range(100)}))
        cache.put("key2", pd.DataFrame({"b": range(100)}))
        
        cache.clear()
        
        assert cache.get("key1") is None
        assert cache.get("key2") is None
    
    def test_cache_lru_eviction(self):
        """Test LRU eviction."""
        # Small cache that will trigger eviction
        cache = DataCache(max_size_mb=1)
        
        # Add multiple items
        for i in range(10):
            df = pd.DataFrame({"a": range(10000)})  # Large enough to trigger eviction
            cache.put(f"key{i}", df)
        
        # Early keys should be evicted
        assert cache.get("key0") is None
    
    def test_cache_stats(self):
        """Test cache statistics."""
        cache = DataCache(max_size_mb=10)
        
        df = pd.DataFrame({"a": range(100)})
        cache.put("test_key", df)
        
        stats = cache.get_stats()
        
        assert "num_items" in stats
        assert "total_size_mb" in stats
        assert stats["num_items"] == 1


class TestDataManager:
    """Test data manager."""
    
    @pytest.fixture
    def temp_data_dir(self):
        """Create temporary data directory with sample data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create sample data
            timestamps = pd.date_range("2024-01-01", periods=100, freq="1H", tz="UTC")
            df = pd.DataFrame({
                "timestamp": timestamps,
                "open": np.random.randn(100).cumsum() + 100,
                "high": np.random.randn(100).cumsum() + 101,
                "low": np.random.randn(100).cumsum() + 99,
                "close": np.random.randn(100).cumsum() + 100,
                "volume": np.random.randint(1, 1000, 100)
            })
            
            # Fix OHLC relationships
            df["high"] = df[["open", "high", "close"]].max(axis=1)
            df["low"] = df[["open", "low", "close"]].min(axis=1)
            
            # Save to processed directory
            from core.data_utils import StorageUtils
            
            filepath = StorageUtils.get_partitioned_path(
                f"{tmpdir}/processed/EURUSD/1H",
                pair="",
                timestamp=df["timestamp"].max(),
                file_format="parquet"
            )
            
            DataConverter.to_parquet(df, filepath)
            
            yield tmpdir
    
    def test_initialization(self):
        """Test data manager initialization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = DataManager(data_dir=tmpdir, enable_cache=True)
            
            assert manager.data_dir.exists()
            assert manager.processed_dir.exists()
            assert manager.cache is not None
    
    def test_get_historical_data(self, temp_data_dir):
        """Test loading historical data."""
        manager = DataManager(data_dir=temp_data_dir, enable_cache=False)
        
        df = manager.get_historical_data(
            pair="EURUSD",
            timeframe="1H",
            start="2024-01-01",
            end="2024-01-05"
        )
        
        assert len(df) > 0
        assert "timestamp" in df.columns
        assert "open" in df.columns
        assert "close" in df.columns
    
    def test_cache_functionality(self, temp_data_dir):
        """Test caching works."""
        manager = DataManager(data_dir=temp_data_dir, enable_cache=True)
        
        # First load (cache miss)
        df1 = manager.get_historical_data(
            pair="EURUSD",
            timeframe="1H",
            start="2024-01-01",
            end="2024-01-05"
        )
        
        # Second load (cache hit)
        df2 = manager.get_historical_data(
            pair="EURUSD",
            timeframe="1H",
            start="2024-01-01",
            end="2024-01-05"
        )
        
        pd.testing.assert_frame_equal(df1, df2)
        
        # Check cache has data
        stats = manager.get_cache_stats()
        assert stats["num_items"] > 0
    
    def test_get_data_summary(self, temp_data_dir):
        """Test data summary."""
        manager = DataManager(data_dir=temp_data_dir)
        
        summary = manager.get_data_summary("EURUSD")
        
        assert summary["available"] is True
        assert "timeframes" in summary
        assert "1H" in summary["timeframes"]
    
    def test_verify_data_integrity(self, temp_data_dir):
        """Test data integrity verification."""
        manager = DataManager(data_dir=temp_data_dir)
        
        result = manager.verify_data_integrity(
            pair="EURUSD",
            timeframe="1H"
        )
        
        assert "status" in result
        assert "quality_score" in result
    
    def test_get_all_pairs(self, temp_data_dir):
        """Test getting all pairs."""
        manager = DataManager(data_dir=temp_data_dir)
        
        pairs = manager.get_all_pairs()
        
        assert "EURUSD" in pairs
    
    def test_clear_cache(self):
        """Test cache clearing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = DataManager(data_dir=tmpdir, enable_cache=True)
            
            # Add something to cache
            manager.cache.put("test", pd.DataFrame({"a": [1, 2, 3]}))
            
            # Clear
            manager.clear_cache()
            
            stats = manager.get_cache_stats()
            assert stats["num_items"] == 0
    
    def test_no_cache_mode(self):
        """Test manager without cache."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = DataManager(data_dir=tmpdir, enable_cache=False)
            
            assert manager.cache is None
            
            stats = manager.get_cache_stats()
            assert stats["cache_enabled"] is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
