"""
Tests for Telegram Bot.
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch

# Try importing the module
try:
    from monitoring.telegram_bot import TelegramBot, RateLimiter, UserManager
    TELEGRAM_AVAILABLE = True
except ImportError:
    TELEGRAM_AVAILABLE = False
    pytestmark = pytest.mark.skip("Telegram not available")


@pytest.mark.skipif(not TELEGRAM_AVAILABLE, reason="Telegram not available")
class TestRateLimiter:
    """Test rate limiter functionality."""
    
    def test_rate_limiter_init(self):
        """Test rate limiter initialization."""
        limiter = RateLimiter(max_requests=5, time_window=60)
        assert limiter.max_requests == 5
        assert limiter.time_window == 60
    
    def test_rate_limiter_allows_requests(self):
        """Test rate limiter allows requests within limit."""
        limiter = RateLimiter(max_requests=3, time_window=60)
        
        assert limiter.is_allowed(123) == True
        assert limiter.is_allowed(123) == True
        assert limiter.is_allowed(123) == True
        assert limiter.is_allowed(123) == False  # Exceeds limit
    
    def test_rate_limiter_per_user(self):
        """Test rate limiter is per user."""
        limiter = RateLimiter(max_requests=2, time_window=60)
        
        assert limiter.is_allowed(123) == True
        assert limiter.is_allowed(123) == True
        assert limiter.is_allowed(123) == False
        
        # Different user should not be affected
        assert limiter.is_allowed(456) == True


@pytest.mark.skipif(not TELEGRAM_AVAILABLE, reason="Telegram not available")
class TestUserManager:
    """Test user manager functionality."""
    
    def test_user_manager_init(self):
        """Test user manager initialization."""
        config = {
            "admin_users": [123, 456],
            "allowed_users": [789],
            "whitelist_enabled": True
        }
        
        manager = UserManager(config)
        
        assert 123 in manager.admin_users
        assert 456 in manager.admin_users
        assert 789 in manager.allowed_users
        # Admins should be added to allowed users
        assert 123 in manager.allowed_users
    
    def test_authorization(self):
        """Test authorization checking."""
        config = {
            "admin_users": [123],
            "allowed_users": [456],
            "whitelist_enabled": True
        }
        
        manager = UserManager(config)
        
        assert manager.is_authorized(123) == True  # Admin
        assert manager.is_authorized(456) == True  # Allowed
        assert manager.is_authorized(789) == False  # Not allowed
    
    def test_admin_check(self):
        """Test admin checking."""
        config = {
            "admin_users": [123],
            "allowed_users": [456],
        }
        
        manager = UserManager(config)
        
        assert manager.is_admin(123) == True
        assert manager.is_admin(456) == False
    
    def test_whitelist_disabled(self):
        """Test authorization when whitelist disabled."""
        config = {
            "admin_users": [123],
            "allowed_users": [456],
            "whitelist_enabled": False
        }
        
        manager = UserManager(config)
        
        # Everyone should be authorized
        assert manager.is_authorized(789) == True
    
    def test_command_logging(self):
        """Test command logging."""
        config = {"admin_users": [], "allowed_users": []}
        manager = UserManager(config)
        
        manager.log_command(123, "testuser", "/status")
        
        assert len(manager.command_log) == 1
        assert manager.command_log[0]["user_id"] == 123
        assert manager.command_log[0]["command"] == "/status"


@pytest.mark.skipif(not TELEGRAM_AVAILABLE, reason="Telegram not available")
class TestTelegramBot:
    """Test Telegram bot functionality."""
    
    @pytest.fixture
    def bot_config(self):
        """Bot configuration fixture."""
        return {
            "token": "test_token",
            "enabled": True,
            "admin_users": [123],
            "allowed_users": [123, 456],
            "rate_limit": {
                "max_requests": 10,
                "time_window": 60
            }
        }
    
    @pytest.fixture
    def bot(self, bot_config):
        """Bot instance fixture."""
        return TelegramBot(bot_config)
    
    def test_bot_initialization(self, bot, bot_config):
        """Test bot initialization."""
        assert bot.token == "test_token"
        assert bot.enabled == True
        assert bot.user_manager is not None
        assert bot.rate_limiter is not None
    
    @pytest.mark.asyncio
    async def test_send_alert(self, bot):
        """Test sending alert."""
        bot.application = Mock()
        bot.application.bot = AsyncMock()
        bot.user_manager.allowed_users = [123]
        
        await bot.send_alert("Test message", level="info")
        
        # Alert should be queued
        assert bot.notification_queue.qsize() > 0
    
    def test_stats_initialization(self, bot):
        """Test statistics initialization."""
        assert "messages_sent" in bot.stats
        assert "commands_received" in bot.stats
        assert bot.stats["messages_sent"] == 0
