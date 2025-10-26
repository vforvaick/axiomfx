"""Test data integrity and quality."""

import pytest
import numpy as np


class TestDataIntegrity:
    """Test data quality and integrity."""
    
    def test_ohlc_relationships(self, sample_ohlcv_data):
        """Test OHLC data maintains proper relationships."""
        data = sample_ohlcv_data.copy()
        
        # High should be highest
        assert (data['high'] >= data['open']).all()
        assert (data['high'] >= data['close']).all()
        assert (data['high'] >= data['low']).all()
        
        # Low should be lowest
        assert (data['low'] <= data['open']).all()
        assert (data['low'] <= data['close']).all()
        assert (data['low'] <= data['high']).all()
    
    def test_no_negative_prices(self, sample_ohlcv_data):
        """Test no negative prices in data."""
        data = sample_ohlcv_data.copy()
        
        assert (data['open'] > 0).all()
        assert (data['high'] > 0).all()
        assert (data['low'] > 0).all()
        assert (data['close'] > 0).all()
    
    def test_no_missing_data_in_range(self, sample_ohlcv_data):
        """Test no gaps in data within range."""
        data = sample_ohlcv_data.copy()
        
        # After warmup period, should have no NaN in price data
        warmup = 200
        
        assert not data['open'].iloc[warmup:].isnull().any()
        assert not data['high'].iloc[warmup:].isnull().any()
        assert not data['low'].iloc[warmup:].isnull().any()
        assert not data['close'].iloc[warmup:].isnull().any()
    
    def test_reasonable_price_changes(self, sample_ohlcv_data):
        """Test price changes are within reasonable bounds."""
        data = sample_ohlcv_data.copy()
        
        # Calculate returns
        returns = data['close'].pct_change().dropna()
        
        # Returns should be within reasonable range (±10% per bar is extreme)
        assert (returns.abs() < 0.10).all(), "Unrealistic price changes detected"
    
    def test_volume_positive(self, sample_ohlcv_data):
        """Test volume is always positive."""
        data = sample_ohlcv_data.copy()
        
        assert (data['volume'] >= 0).all()
