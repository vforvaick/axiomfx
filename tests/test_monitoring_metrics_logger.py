"""
Tests for Metrics Logger.
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch

try:
    from monitoring.metrics_logger import MetricsLogger, MetricsBatcher
    METRICS_AVAILABLE = True
except ImportError:
    METRICS_AVAILABLE = False
    pytestmark = pytest.mark.skip("Metrics logger not available")


@pytest.mark.skipif(not METRICS_AVAILABLE, reason="Metrics logger not available")
class TestMetricsBatcher:
    """Test metrics batcher functionality."""
    
    @pytest.mark.asyncio
    async def test_batcher_init(self):
        """Test batcher initialization."""
        batcher = MetricsBatcher(max_batch_size=100, max_wait_seconds=10.0)
        
        assert batcher.max_batch_size == 100
        assert batcher.max_wait_seconds == 10.0
        assert len(batcher.batch) == 0
    
    @pytest.mark.asyncio
    async def test_batcher_add_point(self):
        """Test adding points to batch."""
        batcher = MetricsBatcher(max_batch_size=3, max_wait_seconds=10.0)
        
        # Mock point
        point = Mock()
        
        # Should not flush yet
        assert await batcher.add(point) == False
        assert await batcher.add(point) == False
        
        # Should flush on third point
        assert await batcher.add(point) == True
    
    @pytest.mark.asyncio
    async def test_batcher_get_batch(self):
        """Test getting batch."""
        batcher = MetricsBatcher(max_batch_size=10, max_wait_seconds=10.0)
        
        point = Mock()
        await batcher.add(point)
        await batcher.add(point)
        
        batch = await batcher.get_batch()
        
        assert len(batch) == 2
        assert await batcher.size() == 0  # Batch should be cleared


@pytest.mark.skipif(not METRICS_AVAILABLE, reason="Metrics logger not available")
class TestMetricsLogger:
    """Test metrics logger functionality."""
    
    @pytest.fixture
    def logger_config(self):
        """Logger configuration fixture."""
        return {
            "url": "http://localhost:8086",
            "token": "test_token",
            "org": "test_org",
            "bucket": "test_bucket",
            "enabled": False,  # Disabled for testing
            "batching": {
                "size": 100,
                "interval": 10.0
            }
        }
    
    @pytest.fixture
    def logger(self, logger_config):
        """Logger instance fixture."""
        return MetricsLogger(logger_config)
    
    def test_logger_initialization(self, logger, logger_config):
        """Test logger initialization."""
        assert logger.url == "http://localhost:8086"
        assert logger.bucket == "test_bucket"
        assert logger.enabled == False
        assert logger.batcher is not None
    
    @pytest.mark.asyncio
    async def test_log_trade(self, logger):
        """Test logging trade."""
        trade_info = {
            "pair": "EURUSD",
            "side": "long",
            "strategy": "test",
            "entry_price": 1.0850,
            "size": 100000,
            "stop_loss": 1.0830,
            "take_profit": 1.0890,
            "risk_reward": 2.0
        }
        
        # Should not raise error even if disabled
        await logger.log_trade(trade_info)
    
    @pytest.mark.asyncio
    async def test_log_account_metrics(self, logger):
        """Test logging account metrics."""
        metrics = {
            "balance": 100000.0,
            "equity": 102000.0,
            "unrealized_pnl": 2000.0,
            "open_positions": 2
        }
        
        await logger.log_account_metrics(metrics)
    
    def test_stats_tracking(self, logger):
        """Test statistics tracking."""
        assert "points_written" in logger.stats
        assert "batches_written" in logger.stats
        assert logger.stats["points_written"] == 0
