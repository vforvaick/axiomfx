"""
Tests for Alert System.
"""

import pytest
import asyncio
from datetime import datetime

try:
    from monitoring.alert_system import AlertSystem, AlertRule, AlertLevel, AlertChannel
    ALERT_AVAILABLE = True
except ImportError:
    ALERT_AVAILABLE = False
    pytestmark = pytest.mark.skip("Alert system not available")


@pytest.mark.skipif(not ALERT_AVAILABLE, reason="Alert system not available")
class TestAlertSystem:
    """Test alert system functionality."""
    
    @pytest.fixture
    def alert_config(self):
        """Alert configuration fixture."""
        return {}
    
    @pytest.fixture
    def alert_system(self, alert_config):
        """Alert system instance fixture."""
        return AlertSystem(alert_config)
    
    def test_alert_system_init(self, alert_system):
        """Test alert system initialization."""
        assert alert_system.rules is not None
        assert alert_system.channels is not None
        assert len(alert_system.rules) > 0  # Default rules should be registered
    
    def test_add_rule(self, alert_system):
        """Test adding alert rule."""
        rule = AlertRule(
            name="test_rule",
            condition=lambda data: data.get("value", 0) > 100,
            level=AlertLevel.WARNING,
            channels=[AlertChannel.TELEGRAM],
            message_template="Test alert: {value}"
        )
        
        alert_system.add_rule(rule)
        
        assert "test_rule" in alert_system.rules
    
    def test_remove_rule(self, alert_system):
        """Test removing alert rule."""
        rule = AlertRule(
            name="test_rule",
            condition=lambda data: True,
            level=AlertLevel.INFO,
            channels=[AlertChannel.LOG],
            message_template="Test"
        )
        
        alert_system.add_rule(rule)
        assert "test_rule" in alert_system.rules
        
        alert_system.remove_rule("test_rule")
        assert "test_rule" not in alert_system.rules
    
    @pytest.mark.asyncio
    async def test_check_rules(self, alert_system):
        """Test checking rules."""
        # Add test rule
        rule = AlertRule(
            name="test_rule",
            condition=lambda data: data.get("value", 0) > 100,
            level=AlertLevel.WARNING,
            channels=[AlertChannel.LOG],
            message_template="Value exceeded: {value}"
        )
        
        alert_system.add_rule(rule)
        
        # Check with data that should trigger
        await alert_system.check_rules({"value": 150})
        
        # Alert should be generated
        assert alert_system.stats["total_alerts"] > 0
    
    def test_suppression(self, alert_system):
        """Test alert suppression."""
        rule = AlertRule(
            name="test_rule",
            condition=lambda data: True,
            level=AlertLevel.INFO,
            channels=[AlertChannel.LOG],
            message_template="Test",
            cooldown_seconds=60
        )
        
        alert_system.add_rule(rule)
        
        # First check should not be suppressed
        assert alert_system._should_suppress(rule) == False
        
        # Simulate triggered
        rule.last_triggered = datetime.now()
        
        # Second check should be suppressed
        assert alert_system._should_suppress(rule) == True
    
    def test_stats(self, alert_system):
        """Test statistics."""
        stats = alert_system.get_stats()
        
        assert "total_alerts" in stats
        assert "alerts_by_level" in stats
        assert "suppressed_alerts" in stats
