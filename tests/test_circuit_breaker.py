"""
Tests for CircuitBreaker.
"""

import pytest
from datetime import datetime, timedelta
import yaml

from core.circuit_breaker import CircuitBreaker, BreakerType, BreakerStatus, BreakerEvent, NewsEvent


@pytest.fixture
def risk_config():
    """Load risk configuration."""
    with open('config/risk.yaml', 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def circuit_breaker(risk_config):
    """Create circuit breaker instance."""
    return CircuitBreaker(risk_config)


class TestCircuitBreaker:
    """Test CircuitBreaker functionality."""
    
    def test_initialization(self, circuit_breaker):
        """Test circuit breaker initializes correctly."""
        assert not circuit_breaker.trading_paused
        assert circuit_breaker.pause_until is None
        assert len(circuit_breaker.breakers) == len(BreakerType)
        
        for breaker_type, status in circuit_breaker.breakers.items():
            assert status == BreakerStatus.ACTIVE
    
    def test_daily_loss_breaker(self, circuit_breaker):
        """Test daily loss circuit breaker."""
        # Simulate 4% daily loss (exceeds 3% limit)
        daily_pnl = -400.0
        account_balance = 10000.0
        
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=daily_pnl,
            total_drawdown=0.05,
            consecutive_losses=0,
            current_volatility=1.0,
            avg_volatility=1.0,
            correlation_count=0,
            recent_trades=[],
            account_balance=account_balance
        )
        
        assert not allowed
        assert circuit_breaker.trading_paused
        assert circuit_breaker.pause_until is not None
    
    def test_total_drawdown_breaker(self, circuit_breaker):
        """Test total drawdown circuit breaker."""
        # Simulate 16% drawdown (exceeds 15% limit)
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=0.0,
            total_drawdown=0.16,
            consecutive_losses=0,
            current_volatility=1.0,
            avg_volatility=1.0,
            correlation_count=0,
            recent_trades=[],
            account_balance=10000.0
        )
        
        assert not allowed
        assert "drawdown" in warnings[0].lower()
    
    def test_losing_streak_breaker(self, circuit_breaker):
        """Test losing streak circuit breaker."""
        # Simulate 3 consecutive losses
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=0.0,
            total_drawdown=0.05,
            consecutive_losses=3,
            current_volatility=1.0,
            avg_volatility=1.0,
            correlation_count=0,
            recent_trades=[],
            account_balance=10000.0
        )
        
        assert not allowed
        assert "streak" in warnings[0].lower()
    
    def test_volatility_breaker(self, circuit_breaker):
        """Test volatility spike circuit breaker."""
        # Simulate 2.5x volatility spike
        current_vol = 0.0025
        avg_vol = 0.0010
        
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=0.0,
            total_drawdown=0.05,
            consecutive_losses=0,
            current_volatility=current_vol,
            avg_volatility=avg_vol,
            correlation_count=0,
            recent_trades=[],
            account_balance=10000.0
        )
        
        assert not allowed
        assert "volatility" in warnings[0].lower()
    
    def test_win_rate_breaker(self, circuit_breaker):
        """Test win rate circuit breaker."""
        # Create 20 trades with 25% win rate (below 30% threshold)
        from core.risk_manager import Trade
        
        trades = []
        for i in range(20):
            pnl = 10.0 if i < 5 else -10.0  # 5 wins, 15 losses = 25%
            trade = Trade(
                pair="EUR/USD",
                side="long",
                entry_price=1.1000,
                exit_price=1.1010 if pnl > 0 else 1.0990,
                size=1000,
                entry_time=datetime.now(),
                exit_time=datetime.now(),
                pnl=pnl,
                pnl_pct=pnl / 1100,
                r_multiple=pnl / 10
            )
            trades.append(trade)
        
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=0.0,
            total_drawdown=0.05,
            consecutive_losses=0,
            current_volatility=1.0,
            avg_volatility=1.0,
            correlation_count=0,
            recent_trades=trades,
            account_balance=10000.0
        )
        
        assert not allowed
    
    def test_pause_and_resume(self, circuit_breaker):
        """Test manual pause and resume."""
        # Manual pause
        circuit_breaker.manual_pause("Testing pause", duration_hours=1)
        
        assert circuit_breaker.trading_paused
        assert "Testing pause" in circuit_breaker.pause_reason
        
        # Manual resume
        circuit_breaker.manual_resume()
        
        assert not circuit_breaker.trading_paused
        assert circuit_breaker.pause_until is None
    
    def test_auto_resume_after_pause(self, circuit_breaker):
        """Test automatic resume after pause expires."""
        # Set pause in the past
        circuit_breaker.trading_paused = True
        circuit_breaker.pause_until = datetime.now() - timedelta(hours=1)
        
        # Check should clear the pause
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=0.0,
            total_drawdown=0.05,
            consecutive_losses=0,
            current_volatility=1.0,
            avg_volatility=1.0,
            correlation_count=0,
            recent_trades=[],
            account_balance=10000.0
        )
        
        assert allowed
        assert not circuit_breaker.trading_paused
    
    def test_news_event_breaker(self, circuit_breaker):
        """Test news event circuit breaker."""
        # Add high-impact news event in 1 hour
        circuit_breaker.add_news_event(
            name="NFP",
            scheduled_time=datetime.now() + timedelta(hours=1),
            impact='high',
            affected_pairs=["EUR/USD", "GBP/USD"]
        )
        
        assert len(circuit_breaker.news_events) == 1
        
        # Check should warn about upcoming news
        allowed, warnings = circuit_breaker.check_all_breakers(
            daily_pnl=0.0,
            total_drawdown=0.05,
            consecutive_losses=0,
            current_volatility=1.0,
            avg_volatility=1.0,
            correlation_count=0,
            recent_trades=[],
            account_balance=10000.0
        )
        
        # Should get warning about news event
        assert any("news event" in w.lower() for w in warnings)
    
    def test_recovery_factor(self, circuit_breaker):
        """Test recovery factor calculation."""
        # Start recovery
        circuit_breaker.in_recovery = True
        circuit_breaker.recovery_start = datetime.now()
        
        # Immediately after, should be 0.5
        factor = circuit_breaker.get_recovery_factor()
        assert factor == pytest.approx(0.5, rel=0.01)
        
        # Simulate 3.5 days in recovery (50% of 7-day period)
        circuit_breaker.recovery_start = datetime.now() - timedelta(days=3.5)
        factor = circuit_breaker.get_recovery_factor()
        assert factor == pytest.approx(0.75, rel=0.05)
    
    def test_get_status(self, circuit_breaker):
        """Test getting circuit breaker status."""
        status = circuit_breaker.get_status()
        
        assert 'trading_paused' in status
        assert 'pause_until' in status
        assert 'in_recovery' in status
        assert 'breaker_states' in status
        assert 'total_events' in status
    
    def test_get_recent_events(self, circuit_breaker):
        """Test getting recent breaker events."""
        # Trip a breaker
        circuit_breaker._trip_breaker(
            BreakerType.DAILY_LOSS,
            "Test trip",
            0.04,
            0.03,
            datetime.now()
        )
        
        recent = circuit_breaker.get_recent_events(24)
        assert len(recent) == 1
        assert recent[0].breaker_type == BreakerType.DAILY_LOSS


class TestBreakerEvent:
    """Test BreakerEvent dataclass."""
    
    def test_breaker_event_creation(self):
        """Test creating BreakerEvent."""
        event = BreakerEvent(
            breaker_type=BreakerType.DAILY_LOSS,
            triggered_at=datetime.now(),
            reason="Daily loss exceeded",
            metric_value=0.04,
            threshold_value=0.03,
            resume_at=datetime.now() + timedelta(hours=24)
        )
        
        assert event.breaker_type == BreakerType.DAILY_LOSS
        assert event.metric_value == 0.04
        assert event.threshold_value == 0.03


class TestNewsEvent:
    """Test NewsEvent dataclass."""
    
    def test_news_event_creation(self):
        """Test creating NewsEvent."""
        event = NewsEvent(
            name="NFP",
            scheduled_time=datetime.now() + timedelta(hours=2),
            impact='high',
            affected_pairs=["EUR/USD", "GBP/USD"]
        )
        
        assert event.name == "NFP"
        assert event.impact == 'high'
        assert len(event.affected_pairs) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
