"""
Circuit breaker system for trading protection.

Implements multiple circuit breaker types:
- Daily loss limit breaker
- Total drawdown breaker
- Losing streak breaker
- Volatility spike breaker
- Correlation overload breaker
- Time-based news event breaker
- Recovery protocol
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from enum import Enum
import logging

import numpy as np

logger = logging.getLogger(__name__)


class BreakerType(Enum):
    """Circuit breaker types."""
    DAILY_LOSS = "daily_loss"
    TOTAL_DRAWDOWN = "total_drawdown"
    LOSING_STREAK = "losing_streak"
    VOLATILITY = "volatility"
    CORRELATION = "correlation"
    NEWS_EVENT = "news_event"
    WIN_RATE = "win_rate"


class BreakerStatus(Enum):
    """Circuit breaker status."""
    ACTIVE = "active"
    TRIPPED = "tripped"
    RECOVERING = "recovering"


@dataclass
class BreakerEvent:
    """Circuit breaker event record."""
    breaker_type: BreakerType
    triggered_at: datetime
    reason: str
    metric_value: float
    threshold_value: float
    resume_at: Optional[datetime] = None
    auto_resume: bool = True


@dataclass
class NewsEvent:
    """News event definition."""
    name: str
    scheduled_time: datetime
    impact: str  # 'high', 'medium', 'low'
    affected_pairs: List[str] = field(default_factory=list)


class CircuitBreaker:
    """
    Circuit breaker system to protect trading account.
    
    Features:
    - Multiple breaker types with configurable thresholds
    - Automatic pause with configurable duration
    - Recovery protocol with gradual re-entry
    - Event logging and tracking
    - Notification system for breaker trips
    """
    
    def __init__(self, config: Dict):
        """
        Initialize circuit breaker system.
        
        Args:
            config: Circuit breaker configuration from risk.yaml
        """
        self.config = config
        
        # Breaker configurations
        self.circuit_breakers_config = config.get("account_protection", {}).get("circuit_breakers", {})
        self.max_drawdown_config = config.get("account_protection", {}).get("max_drawdown", {})
        
        # Breaker states
        self.breakers: Dict[BreakerType, BreakerStatus] = {
            bt: BreakerStatus.ACTIVE for bt in BreakerType
        }
        
        # Event history
        self.events: List[BreakerEvent] = []
        
        # Trading pause state
        self.trading_paused = False
        self.pause_until: Optional[datetime] = None
        self.pause_reason: str = ""
        
        # Recovery state
        self.in_recovery = False
        self.recovery_start: Optional[datetime] = None
        
        # News events calendar (would be loaded from external source)
        self.news_events: List[NewsEvent] = []
        
        logger.info("CircuitBreaker initialized")
    
    def check_all_breakers(
        self,
        daily_pnl: float,
        total_drawdown: float,
        consecutive_losses: int,
        current_volatility: float,
        avg_volatility: float,
        correlation_count: int,
        recent_trades: List,
        account_balance: float,
        current_time: Optional[datetime] = None
    ) -> Tuple[bool, List[str]]:
        """
        Check all circuit breakers.
        
        Args:
            daily_pnl: Today's P&L
            total_drawdown: Total account drawdown
            consecutive_losses: Number of consecutive losing trades
            current_volatility: Current volatility (ATR)
            avg_volatility: Average volatility
            correlation_count: Number of correlated positions
            recent_trades: List of recent trades
            account_balance: Current account balance
            current_time: Current time (defaults to now)
            
        Returns:
            Tuple of (trading_allowed, list_of_reasons)
        """
        if current_time is None:
            current_time = datetime.now()
        
        # Check if currently paused
        if self.trading_paused:
            if self.pause_until and current_time >= self.pause_until:
                # Pause expired
                self._resume_trading(current_time)
            else:
                return False, [f"Trading paused: {self.pause_reason}"]
        
        warnings = []
        
        # 1. Check daily loss limit
        daily_check, daily_reason = self._check_daily_loss(daily_pnl, account_balance)
        if not daily_check:
            self._trip_breaker(BreakerType.DAILY_LOSS, daily_reason, 
                             abs(daily_pnl) / account_balance,
                             self.max_drawdown_config.get("daily", 0.03),
                             current_time)
            return False, [daily_reason]
        
        # 2. Check total drawdown
        dd_check, dd_reason = self._check_total_drawdown(total_drawdown)
        if not dd_check:
            self._trip_breaker(BreakerType.TOTAL_DRAWDOWN, dd_reason,
                             total_drawdown,
                             self.max_drawdown_config.get("total", 0.15),
                             current_time)
            return False, [dd_reason]
        
        # 3. Check losing streak
        streak_check, streak_reason = self._check_losing_streak(consecutive_losses, current_time)
        if not streak_check:
            self._trip_breaker(BreakerType.LOSING_STREAK, streak_reason,
                             consecutive_losses,
                             self.circuit_breakers_config.get("max_consecutive_losses", 3),
                             current_time)
            return False, [streak_reason]
        
        # 4. Check volatility spike
        vol_check, vol_reason = self._check_volatility(current_volatility, avg_volatility)
        if not vol_check:
            self._trip_breaker(BreakerType.VOLATILITY, vol_reason,
                             current_volatility / avg_volatility if avg_volatility > 0 else 0,
                             self.circuit_breakers_config.get("volatility_spike_multiplier", 2.0),
                             current_time)
            return False, [vol_reason]
        
        # 5. Check correlation overload
        corr_check, corr_reason = self._check_correlation_overload(correlation_count)
        if not corr_check:
            warnings.append(corr_reason)
        
        # 6. Check win rate (if enough trades)
        if len(recent_trades) >= self.circuit_breakers_config.get("min_trades_for_check", 20):
            wr_check, wr_reason = self._check_win_rate(recent_trades, current_time)
            if not wr_check:
                self._trip_breaker(BreakerType.WIN_RATE, wr_reason,
                                 sum(1 for t in recent_trades if t.pnl > 0) / len(recent_trades),
                                 self.circuit_breakers_config.get("min_win_rate", 0.30),
                                 current_time)
                return False, [wr_reason]
        
        # 7. Check news events
        news_check, news_reason = self._check_news_events(current_time)
        if not news_check:
            warnings.append(news_reason)
            # Don't trip breaker, just warn
        
        return True, warnings
    
    def _check_daily_loss(self, daily_pnl: float, account_balance: float) -> Tuple[bool, str]:
        """Check daily loss limit."""
        if daily_pnl >= 0:
            return True, ""
        
        daily_loss_pct = abs(daily_pnl) / account_balance
        daily_limit = self.max_drawdown_config.get("daily", 0.03)
        
        if daily_loss_pct >= daily_limit:
            return False, f"Daily loss limit exceeded: {daily_loss_pct:.2%} >= {daily_limit:.2%}"
        
        return True, ""
    
    def _check_total_drawdown(self, total_drawdown: float) -> Tuple[bool, str]:
        """Check total drawdown limit."""
        total_limit = self.max_drawdown_config.get("total", 0.15)
        
        if total_drawdown >= total_limit:
            return False, f"Total drawdown limit exceeded: {total_drawdown:.2%} >= {total_limit:.2%}"
        
        return True, ""
    
    def _check_losing_streak(self, consecutive_losses: int, current_time: datetime) -> Tuple[bool, str]:
        """Check losing streak limit."""
        max_losses = self.circuit_breakers_config.get("max_consecutive_losses", 3)
        
        if consecutive_losses >= max_losses:
            return False, f"Losing streak limit reached: {consecutive_losses} consecutive losses"
        
        return True, ""
    
    def _check_volatility(self, current_vol: float, avg_vol: float) -> Tuple[bool, str]:
        """Check for volatility spike."""
        if avg_vol == 0:
            return True, ""
        
        vol_multiplier = current_vol / avg_vol
        spike_threshold = self.circuit_breakers_config.get("volatility_spike_multiplier", 2.0)
        
        if vol_multiplier >= spike_threshold:
            return False, f"Volatility spike detected: {vol_multiplier:.2f}x normal"
        
        return True, ""
    
    def _check_correlation_overload(self, correlation_count: int) -> Tuple[bool, str]:
        """Check for too many correlated positions."""
        max_corr = 3  # Maximum correlated positions
        
        if correlation_count > max_corr:
            return False, f"Too many correlated positions: {correlation_count} > {max_corr}"
        
        return True, ""
    
    def _check_win_rate(self, recent_trades: List, current_time: datetime) -> Tuple[bool, str]:
        """Check win rate threshold."""
        if not recent_trades:
            return True, ""
        
        wins = sum(1 for t in recent_trades if t.pnl > 0)
        win_rate = wins / len(recent_trades)
        
        min_win_rate = self.circuit_breakers_config.get("min_win_rate", 0.30)
        
        if win_rate < min_win_rate:
            return False, f"Win rate too low: {win_rate:.1%} < {min_win_rate:.1%}"
        
        return True, ""
    
    def _check_news_events(self, current_time: datetime) -> Tuple[bool, str]:
        """Check for upcoming high-impact news events."""
        # Check for news events within 2 hours
        buffer_hours = 2
        
        for event in self.news_events:
            time_until_event = (event.scheduled_time - current_time).total_seconds() / 3600
            
            if event.impact == 'high' and 0 <= time_until_event <= buffer_hours:
                return False, f"High-impact news event '{event.name}' in {time_until_event:.1f} hours"
        
        return True, ""
    
    def _trip_breaker(
        self,
        breaker_type: BreakerType,
        reason: str,
        metric_value: float,
        threshold_value: float,
        current_time: datetime
    ):
        """Trip a circuit breaker."""
        # Update breaker status
        self.breakers[breaker_type] = BreakerStatus.TRIPPED
        
        # Calculate pause duration
        pause_hours = self.circuit_breakers_config.get("pause_duration_hours", 24)
        resume_at = current_time + timedelta(hours=pause_hours)
        
        # Create event
        event = BreakerEvent(
            breaker_type=breaker_type,
            triggered_at=current_time,
            reason=reason,
            metric_value=metric_value,
            threshold_value=threshold_value,
            resume_at=resume_at,
            auto_resume=True
        )
        
        self.events.append(event)
        
        # Pause trading
        self.trading_paused = True
        self.pause_until = resume_at
        self.pause_reason = reason
        
        logger.error(f"Circuit breaker tripped: {breaker_type.value} - {reason}. "
                    f"Trading paused until {resume_at}")
    
    def _resume_trading(self, current_time: datetime):
        """Resume trading after pause."""
        self.trading_paused = False
        self.pause_until = None
        self.pause_reason = ""
        
        # Reset tripped breakers
        for breaker_type in self.breakers:
            if self.breakers[breaker_type] == BreakerStatus.TRIPPED:
                self.breakers[breaker_type] = BreakerStatus.ACTIVE
        
        # Enter recovery mode
        self.in_recovery = True
        self.recovery_start = current_time
        
        logger.info("Trading resumed. Entering recovery mode.")
    
    def manual_pause(self, reason: str, duration_hours: int = 24):
        """Manually pause trading."""
        self.trading_paused = True
        self.pause_until = datetime.now() + timedelta(hours=duration_hours)
        self.pause_reason = f"Manual pause: {reason}"
        
        logger.warning(f"Trading manually paused: {reason}. Resume at {self.pause_until}")
    
    def manual_resume(self):
        """Manually resume trading."""
        self.trading_paused = False
        self.pause_until = None
        self.pause_reason = ""
        
        logger.info("Trading manually resumed")
    
    def add_news_event(
        self,
        name: str,
        scheduled_time: datetime,
        impact: str = 'high',
        affected_pairs: Optional[List[str]] = None
    ):
        """
        Add a news event to the calendar.
        
        Args:
            name: Event name (e.g., "NFP", "FOMC")
            scheduled_time: When the event occurs
            impact: 'high', 'medium', or 'low'
            affected_pairs: List of affected currency pairs
        """
        event = NewsEvent(
            name=name,
            scheduled_time=scheduled_time,
            impact=impact,
            affected_pairs=affected_pairs or []
        )
        
        self.news_events.append(event)
        
        # Clean up old events
        now = datetime.now()
        self.news_events = [e for e in self.news_events if e.scheduled_time > now]
        
        logger.info(f"News event added: {name} at {scheduled_time} ({impact} impact)")
    
    def get_status(self) -> Dict:
        """Get current circuit breaker status."""
        return {
            "trading_paused": self.trading_paused,
            "pause_until": self.pause_until.isoformat() if self.pause_until else None,
            "pause_reason": self.pause_reason,
            "in_recovery": self.in_recovery,
            "recovery_start": self.recovery_start.isoformat() if self.recovery_start else None,
            "breaker_states": {bt.value: bs.value for bt, bs in self.breakers.items()},
            "total_events": len(self.events),
            "upcoming_news": len([e for e in self.news_events 
                                  if e.scheduled_time > datetime.now()])
        }
    
    def get_recent_events(self, hours: int = 24) -> List[BreakerEvent]:
        """Get recent breaker events."""
        cutoff = datetime.now() - timedelta(hours=hours)
        return [e for e in self.events if e.triggered_at > cutoff]
    
    def get_recovery_factor(self) -> float:
        """
        Get recovery factor for gradual re-entry.
        
        Returns value between 0 and 1:
        - 0.5 immediately after recovery starts
        - 1.0 after full recovery period (e.g., 7 days)
        """
        if not self.in_recovery or not self.recovery_start:
            return 1.0
        
        # Recovery period in days
        recovery_period_days = 7
        
        # Time in recovery
        time_in_recovery = (datetime.now() - self.recovery_start).total_seconds() / 86400  # days
        
        # Gradual increase from 0.5 to 1.0
        factor = 0.5 + 0.5 * min(time_in_recovery / recovery_period_days, 1.0)
        
        return factor
    
    def exit_recovery_mode(self):
        """Exit recovery mode."""
        self.in_recovery = False
        self.recovery_start = None
        logger.info("Recovery mode exited")
