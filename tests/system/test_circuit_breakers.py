"""Test circuit breaker activation."""

import pytest
from datetime import datetime, timedelta
from core.circuit_breaker import CircuitBreaker


class TestCircuitBreakers:
    """Test circuit breaker functionality."""
    
    def test_consecutive_loss_breaker(self):
        """Test circuit breaker on consecutive losses."""
        breaker_config = {
            'max_consecutive_losses': 3,
            'pause_duration_hours': 24
        }
        
        breaker = CircuitBreaker(breaker_config)
        
        # Record losses
        for i in range(3):
            breaker.record_trade(pnl=-100, pair="EUR/USD")
        
        # Should trigger
        assert breaker.is_triggered() == True
        assert breaker.should_pause_trading() == True
    
    def test_drawdown_breaker(self):
        """Test circuit breaker on drawdown threshold."""
        breaker_config = {
            'max_daily_drawdown': 0.03  # 3%
        }
        
        breaker = CircuitBreaker(breaker_config)
        
        # Simulate 5% drawdown
        breaker.update_drawdown(current_balance=9500, peak_balance=10000)
        
        # Should trigger
        assert breaker.is_triggered() == True
    
    def test_volatility_breaker(self, sample_ohlcv_volatile):
        """Test circuit breaker on volatility spike."""
        breaker_config = {
            'volatility_threshold': 2.0  # 2x normal
        }
        
        breaker = CircuitBreaker(breaker_config)
        
        # Calculate volatility
        data = sample_ohlcv_volatile.copy()
        recent_vol = data['close'].pct_change().iloc[-20:].std()
        normal_vol = data['close'].pct_change().iloc[-100:-20].std()
        
        if recent_vol > normal_vol * 2.0:
            breaker.trigger_volatility_breaker()
            assert breaker.is_triggered() == True
    
    def test_breaker_reset_after_cooldown(self):
        """Test circuit breaker resets after cooldown."""
        breaker_config = {
            'max_consecutive_losses': 3,
            'pause_duration_hours': 1  # 1 hour for test
        }
        
        breaker = CircuitBreaker(breaker_config)
        
        # Trigger breaker
        for i in range(3):
            breaker.record_trade(pnl=-100, pair="EUR/USD")
        
        assert breaker.is_triggered() == True
        
        # Simulate time passing
        breaker.trigger_time = datetime.now() - timedelta(hours=2)
        
        # Should reset
        breaker.check_reset()
        assert breaker.is_triggered() == False
