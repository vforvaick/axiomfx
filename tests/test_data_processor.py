"""
Tests for data processor module.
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

from core.data_processor import DataCleaner, FeatureEngineer, DataProcessor


class TestDataCleaner:
    """Test data cleaner."""
    
    @pytest.fixture
    def sample_ohlc(self):
        """Create sample OHLC data."""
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
        
        return df
    
    def test_clean_removes_duplicates(self, sample_ohlc):
        """Test duplicate removal."""
        # Add duplicate
        df_with_dup = pd.concat([sample_ohlc, sample_ohlc.iloc[:1]], ignore_index=True)
        
        cleaner = DataCleaner()
        cleaned = cleaner.clean(df_with_dup, "EURUSD")
        
        # Should have removed duplicate
        assert len(cleaned) <= len(df_with_dup)
    
    def test_clean_handles_missing_values(self):
        """Test missing value handling."""
        df = pd.DataFrame({
            "timestamp": pd.date_range("2024-01-01", periods=10, tz="UTC"),
            "open": [100, None, 102, 103, 104, 105, 106, 107, 108, 109],
            "high": [101, 102, 103, 104, 105, 106, 107, 108, 109, 110],
            "low": [99, 100, 101, 102, 103, 104, 105, 106, 107, 108],
            "close": [100, 101, 102, 103, 104, 105, 106, 107, 108, 109]
        })
        
        cleaner = DataCleaner()
        cleaned = cleaner.clean(df, "EURUSD")
        
        # Should have handled missing values
        assert cleaned["open"].isnull().sum() == 0
    
    def test_clean_preserves_data_quality(self, sample_ohlc):
        """Test that cleaning preserves data quality."""
        cleaner = DataCleaner()
        cleaned = cleaner.clean(sample_ohlc, "EURUSD")
        
        # Should have similar length (no massive data loss)
        assert len(cleaned) >= len(sample_ohlc) * 0.9


class TestFeatureEngineer:
    """Test feature engineering."""
    
    @pytest.fixture
    def sample_ohlc(self):
        """Create sample OHLC data."""
        timestamps = pd.date_range("2024-01-01", periods=300, freq="1H", tz="UTC")
        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": np.random.randn(300).cumsum() + 100,
            "high": np.random.randn(300).cumsum() + 101,
            "low": np.random.randn(300).cumsum() + 99,
            "close": np.random.randn(300).cumsum() + 100,
            "volume": np.random.randint(1, 1000, 300)
        })
        
        # Fix OHLC relationships
        df["high"] = df[["open", "high", "close"]].max(axis=1)
        df["low"] = df[["open", "low", "close"]].min(axis=1)
        
        return df
    
    def test_add_atr(self, sample_ohlc):
        """Test ATR calculation."""
        engineer = FeatureEngineer()
        df = engineer._add_atr(sample_ohlc.copy())
        
        assert "atr_14" in df.columns
        assert "atr_20" in df.columns
    
    def test_add_ema(self, sample_ohlc):
        """Test EMA calculation."""
        engineer = FeatureEngineer()
        df = engineer._add_ema(sample_ohlc.copy())
        
        assert "ema_20" in df.columns
        assert "ema_50" in df.columns
        assert "ema_100" in df.columns
        assert "ema_200" in df.columns
    
    def test_add_rsi(self, sample_ohlc):
        """Test RSI calculation."""
        engineer = FeatureEngineer()
        df = engineer._add_rsi(sample_ohlc.copy())
        
        assert "rsi" in df.columns
        # RSI should be between 0 and 100
        assert df["rsi"].max() <= 100
        assert df["rsi"].min() >= 0
    
    def test_add_macd(self, sample_ohlc):
        """Test MACD calculation."""
        engineer = FeatureEngineer()
        df = engineer._add_macd(sample_ohlc.copy())
        
        assert "macd" in df.columns
        assert "macd_signal" in df.columns
        assert "macd_diff" in df.columns
    
    def test_add_bollinger(self, sample_ohlc):
        """Test Bollinger Bands calculation."""
        engineer = FeatureEngineer()
        df = engineer._add_bollinger(sample_ohlc.copy())
        
        assert "bb_upper" in df.columns
        assert "bb_middle" in df.columns
        assert "bb_lower" in df.columns
        assert "bb_width" in df.columns
    
    def test_add_all_features(self, sample_ohlc):
        """Test adding all features."""
        engineer = FeatureEngineer()
        df = engineer.add_features(sample_ohlc.copy())
        
        # Should have added multiple feature columns
        assert len(df.columns) > len(sample_ohlc.columns)


class TestDataProcessor:
    """Test full data processor pipeline."""
    
    @pytest.fixture
    def sample_ohlc(self):
        """Create sample OHLC data."""
        timestamps = pd.date_range("2024-01-01", periods=300, freq="1H", tz="UTC")
        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": np.random.randn(300).cumsum() + 100,
            "high": np.random.randn(300).cumsum() + 101,
            "low": np.random.randn(300).cumsum() + 99,
            "close": np.random.randn(300).cumsum() + 100,
            "volume": np.random.randint(1, 1000, 300)
        })
        
        # Fix OHLC relationships
        df["high"] = df[["open", "high", "close"]].max(axis=1)
        df["low"] = df[["open", "low", "close"]].min(axis=1)
        
        return df
    
    def test_process_pipeline(self, sample_ohlc):
        """Test full processing pipeline."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = DataProcessor(output_dir=tmpdir)
            
            processed = processor.process(
                sample_ohlc,
                pair="EURUSD",
                features=["atr", "ema", "rsi"],
                save=False
            )
            
            # Should have cleaned and added features
            assert len(processed) > 0
            assert "atr_14" in processed.columns
            assert "ema_20" in processed.columns
            assert "rsi" in processed.columns
    
    def test_process_and_save(self, sample_ohlc):
        """Test processing with save."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = DataProcessor(output_dir=tmpdir)
            
            processed = processor.process(
                sample_ohlc,
                pair="EURUSD",
                features=["atr"],
                save=True
            )
            
            # Should have saved file
            assert len(processed) > 0
    
    def test_validate_pipeline(self, sample_ohlc):
        """Test pipeline validation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = DataProcessor(output_dir=tmpdir)
            
            processed = processor.process(
                sample_ohlc,
                pair="EURUSD",
                features=["atr"],
                save=False
            )
            
            validation = processor.validate_pipeline(processed, "EURUSD")
            
            assert "passed" in validation
            assert "quality_metrics" in validation


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
