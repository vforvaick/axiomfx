"""
Drawdown monitoring system for trading account.

Features:
- Real-time drawdown calculation
- Peak equity tracking
- Drawdown duration tracking
- Underwater equity curve
- Recovery time estimation
- Historical drawdown analysis
- Risk of ruin calculation
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class DrawdownPeriod:
    """A drawdown period from peak to recovery."""
    peak_value: float
    peak_time: datetime
    trough_value: float
    trough_time: datetime
    recovery_value: Optional[float] = None
    recovery_time: Optional[datetime] = None
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    duration_days: float = 0.0
    recovery_days: Optional[float] = None
    still_underwater: bool = True


@dataclass
class DrawdownAlert:
    """Alert for drawdown thresholds."""
    level: str  # 'warning', 'critical', 'severe'
    drawdown_pct: float
    threshold_pct: float
    timestamp: datetime
    message: str


class DrawdownMonitor:
    """
    Monitors and analyzes account drawdowns.
    
    Features:
    - Real-time drawdown tracking
    - Multiple drawdown metrics (daily, weekly, monthly, total)
    - Peak equity tracking
    - Underwater equity analysis
    - Drawdown alerts and warnings
    - Risk of ruin calculation
    - Recovery time estimation
    """
    
    def __init__(self, config: Dict, initial_balance: float):
        """
        Initialize drawdown monitor.
        
        Args:
            config: Configuration from risk.yaml
            initial_balance: Initial account balance
        """
        self.config = config.get("account_protection", {}).get("max_drawdown", {})
        
        # Drawdown limits
        self.daily_limit = self.config.get("daily", 0.03)
        self.weekly_limit = self.config.get("weekly", 0.05)
        self.monthly_limit = self.config.get("monthly", 0.10)
        self.total_limit = self.config.get("total", 0.15)
        
        # Account tracking
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.peak_balance = initial_balance
        self.peak_time = datetime.now()
        
        # Equity curve
        self.equity_curve: List[Tuple[datetime, float]] = [(datetime.now(), initial_balance)]
        
        # Drawdown history
        self.drawdown_periods: List[DrawdownPeriod] = []
        self.current_drawdown_period: Optional[DrawdownPeriod] = None
        
        # Alerts
        self.alerts: List[DrawdownAlert] = []
        
        # Time-based balances for period tracking
        self.daily_peaks: Dict[str, float] = {}  # date -> peak balance
        self.weekly_peaks: Dict[str, float] = {}  # week -> peak balance
        self.monthly_peaks: Dict[str, float] = {}  # month -> peak balance
        
        logger.info(f"DrawdownMonitor initialized with balance: ${initial_balance:,.2f}")
    
    def update_balance(self, new_balance: float, timestamp: Optional[datetime] = None):
        """
        Update account balance and recalculate drawdown.
        
        Args:
            new_balance: New account balance
            timestamp: Timestamp of update (defaults to now)
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        self.current_balance = new_balance
        
        # Update equity curve
        self.equity_curve.append((timestamp, new_balance))
        
        # Update peak tracking
        if new_balance > self.peak_balance:
            # New peak reached
            self._handle_new_peak(new_balance, timestamp)
        else:
            # In drawdown
            self._handle_drawdown(new_balance, timestamp)
        
        # Update time-based peaks
        self._update_period_peaks(new_balance, timestamp)
        
        # Check for alerts
        self._check_drawdown_alerts(timestamp)
    
    def _handle_new_peak(self, new_balance: float, timestamp: datetime):
        """Handle reaching a new peak balance."""
        old_peak = self.peak_balance
        self.peak_balance = new_balance
        self.peak_time = timestamp
        
        # If we were in a drawdown period, close it
        if self.current_drawdown_period and self.current_drawdown_period.still_underwater:
            self.current_drawdown_period.recovery_value = new_balance
            self.current_drawdown_period.recovery_time = timestamp
            self.current_drawdown_period.still_underwater = False
            
            # Calculate recovery time
            if self.current_drawdown_period.trough_time:
                recovery_delta = timestamp - self.current_drawdown_period.trough_time
                self.current_drawdown_period.recovery_days = recovery_delta.total_seconds() / 86400
            
            # Archive the period
            self.drawdown_periods.append(self.current_drawdown_period)
            self.current_drawdown_period = None
            
            logger.info(f"Drawdown recovered. New peak: ${new_balance:,.2f} "
                       f"(+{(new_balance-old_peak)/old_peak:.2%})")
    
    def _handle_drawdown(self, new_balance: float, timestamp: datetime):
        """Handle being in drawdown."""
        drawdown = self.peak_balance - new_balance
        drawdown_pct = drawdown / self.peak_balance
        
        # Create or update current drawdown period
        if self.current_drawdown_period is None:
            self.current_drawdown_period = DrawdownPeriod(
                peak_value=self.peak_balance,
                peak_time=self.peak_time,
                trough_value=new_balance,
                trough_time=timestamp,
                max_drawdown=drawdown,
                max_drawdown_pct=drawdown_pct
            )
        else:
            # Update if new trough
            if new_balance < self.current_drawdown_period.trough_value:
                self.current_drawdown_period.trough_value = new_balance
                self.current_drawdown_period.trough_time = timestamp
                self.current_drawdown_period.max_drawdown = drawdown
                self.current_drawdown_period.max_drawdown_pct = drawdown_pct
        
        # Update duration
        if self.current_drawdown_period:
            duration = timestamp - self.current_drawdown_period.peak_time
            self.current_drawdown_period.duration_days = duration.total_seconds() / 86400
    
    def _update_period_peaks(self, new_balance: float, timestamp: datetime):
        """Update daily/weekly/monthly peak tracking."""
        # Daily peak
        date_key = timestamp.date().isoformat()
        if date_key not in self.daily_peaks or new_balance > self.daily_peaks[date_key]:
            self.daily_peaks[date_key] = new_balance
        
        # Weekly peak
        week_key = timestamp.strftime("%Y-W%W")
        if week_key not in self.weekly_peaks or new_balance > self.weekly_peaks[week_key]:
            self.weekly_peaks[week_key] = new_balance
        
        # Monthly peak
        month_key = timestamp.strftime("%Y-%m")
        if month_key not in self.monthly_peaks or new_balance > self.monthly_peaks[month_key]:
            self.monthly_peaks[month_key] = new_balance
    
    def _check_drawdown_alerts(self, timestamp: datetime):
        """Check and generate drawdown alerts."""
        current_dd = self.get_current_drawdown()
        
        # Check warning levels
        warning_threshold = self.total_limit * 0.5  # Warning at 50% of limit
        critical_threshold = self.total_limit * 0.8  # Critical at 80% of limit
        
        if current_dd >= self.total_limit:
            self._add_alert('severe', current_dd, self.total_limit, timestamp,
                          f"SEVERE: Drawdown {current_dd:.2%} exceeds limit {self.total_limit:.2%}")
        elif current_dd >= critical_threshold:
            self._add_alert('critical', current_dd, critical_threshold, timestamp,
                          f"CRITICAL: Drawdown {current_dd:.2%} approaching limit {self.total_limit:.2%}")
        elif current_dd >= warning_threshold:
            self._add_alert('warning', current_dd, warning_threshold, timestamp,
                          f"WARNING: Drawdown {current_dd:.2%} detected")
    
    def _add_alert(self, level: str, drawdown_pct: float, threshold_pct: float,
                   timestamp: datetime, message: str):
        """Add a drawdown alert."""
        # Avoid duplicate alerts (same level within 1 hour)
        recent_alerts = [a for a in self.alerts 
                        if a.level == level and 
                        (timestamp - a.timestamp).total_seconds() < 3600]
        
        if recent_alerts:
            return
        
        alert = DrawdownAlert(
            level=level,
            drawdown_pct=drawdown_pct,
            threshold_pct=threshold_pct,
            timestamp=timestamp,
            message=message
        )
        
        self.alerts.append(alert)
        
        log_func = logger.error if level == 'severe' else logger.warning
        log_func(message)
    
    def get_current_drawdown(self) -> float:
        """Get current drawdown as percentage."""
        if self.peak_balance == 0:
            return 0.0
        
        return (self.peak_balance - self.current_balance) / self.peak_balance
    
    def get_current_drawdown_abs(self) -> float:
        """Get current drawdown in absolute currency."""
        return self.peak_balance - self.current_balance
    
    def get_daily_drawdown(self) -> float:
        """Get today's drawdown."""
        today = datetime.now().date().isoformat()
        
        if today not in self.daily_peaks:
            return 0.0
        
        peak = self.daily_peaks[today]
        if peak == 0:
            return 0.0
        
        return (peak - self.current_balance) / peak
    
    def get_weekly_drawdown(self) -> float:
        """Get this week's drawdown."""
        week = datetime.now().strftime("%Y-W%W")
        
        if week not in self.weekly_peaks:
            return 0.0
        
        peak = self.weekly_peaks[week]
        if peak == 0:
            return 0.0
        
        return (peak - self.current_balance) / peak
    
    def get_monthly_drawdown(self) -> float:
        """Get this month's drawdown."""
        month = datetime.now().strftime("%Y-%m")
        
        if month not in self.monthly_peaks:
            return 0.0
        
        peak = self.monthly_peaks[month]
        if peak == 0:
            return 0.0
        
        return (peak - self.current_balance) / peak
    
    def is_underwater(self) -> bool:
        """Check if currently in drawdown."""
        return self.current_balance < self.peak_balance
    
    def get_underwater_days(self) -> Optional[float]:
        """Get number of days underwater in current drawdown."""
        if not self.current_drawdown_period:
            return None
        
        return self.current_drawdown_period.duration_days
    
    def get_max_drawdown(self) -> Tuple[float, float]:
        """
        Get maximum drawdown from all periods.
        
        Returns:
            Tuple of (max_drawdown_pct, max_drawdown_abs)
        """
        if not self.drawdown_periods:
            # Check current period
            if self.current_drawdown_period:
                return (self.current_drawdown_period.max_drawdown_pct,
                       self.current_drawdown_period.max_drawdown)
            return 0.0, 0.0
        
        max_period = max(self.drawdown_periods, key=lambda p: p.max_drawdown_pct)
        
        # Also check current period
        if self.current_drawdown_period:
            if self.current_drawdown_period.max_drawdown_pct > max_period.max_drawdown_pct:
                return (self.current_drawdown_period.max_drawdown_pct,
                       self.current_drawdown_period.max_drawdown)
        
        return max_period.max_drawdown_pct, max_period.max_drawdown
    
    def get_avg_drawdown_duration(self) -> Optional[float]:
        """Get average drawdown duration in days."""
        completed_periods = [p for p in self.drawdown_periods if not p.still_underwater]
        
        if not completed_periods:
            return None
        
        durations = [p.duration_days for p in completed_periods]
        return np.mean(durations)
    
    def get_avg_recovery_time(self) -> Optional[float]:
        """Get average recovery time in days."""
        recovered_periods = [p for p in self.drawdown_periods 
                           if p.recovery_days is not None]
        
        if not recovered_periods:
            return None
        
        recovery_times = [p.recovery_days for p in recovered_periods]
        return np.mean(recovery_times)
    
    def estimate_recovery_time(self) -> Optional[float]:
        """
        Estimate time to recover from current drawdown.
        
        Uses historical average recovery time scaled by current drawdown depth.
        
        Returns:
            Estimated days to recovery or None
        """
        if not self.is_underwater():
            return 0.0
        
        avg_recovery = self.get_avg_recovery_time()
        if avg_recovery is None:
            # No history, use rough estimate
            # Assume 2 days per 1% drawdown
            current_dd = self.get_current_drawdown()
            return current_dd * 200  # days
        
        # Scale by drawdown depth
        current_dd = self.get_current_drawdown()
        
        if self.drawdown_periods:
            avg_dd = np.mean([p.max_drawdown_pct for p in self.drawdown_periods])
            if avg_dd > 0:
                scale_factor = current_dd / avg_dd
                return avg_recovery * scale_factor
        
        return avg_recovery
    
    def calculate_risk_of_ruin(
        self,
        risk_per_trade: float = 0.01,
        win_rate: float = 0.5,
        avg_win: float = 1.0,
        avg_loss: float = 1.0,
        target_ruin_level: float = 0.20
    ) -> float:
        """
        Calculate risk of ruin using simplified formula.
        
        Risk of ruin is the probability of losing a percentage of capital.
        
        Args:
            risk_per_trade: Risk per trade as fraction (default 0.01 = 1%)
            win_rate: Win rate (default 0.5)
            avg_win: Average win in R-multiples (default 1.0)
            avg_loss: Average loss in R-multiples (default 1.0)
            target_ruin_level: Target ruin level as fraction (default 0.20 = 20%)
            
        Returns:
            Probability of ruin (0-1)
        """
        # Calculate expectancy
        expectancy = (win_rate * avg_win) - ((1 - win_rate) * avg_loss)
        
        if expectancy <= 0:
            return 1.0  # Negative expectancy = certain ruin
        
        # Number of trades to ruin
        trades_to_ruin = target_ruin_level / risk_per_trade
        
        # Simplified risk of ruin formula
        # ROR ≈ ((1-W)/W)^(N*E) where W=win rate, N=trades, E=expectancy
        
        if win_rate >= 1.0:
            return 0.0
        
        q = 1 - win_rate
        ratio = q / win_rate if win_rate > 0 else float('inf')
        
        # Avoid overflow
        exponent = min(100, trades_to_ruin * expectancy)
        
        try:
            ror = ratio ** exponent
            return min(1.0, ror)
        except:
            return 1.0 if expectancy <= 0 else 0.0
    
    def get_underwater_equity_curve(self) -> pd.DataFrame:
        """
        Get underwater equity curve (drawdown over time).
        
        Returns:
            DataFrame with timestamp and drawdown percentage
        """
        if len(self.equity_curve) < 2:
            return pd.DataFrame(columns=['timestamp', 'drawdown'])
        
        data = []
        peak = self.equity_curve[0][1]
        
        for timestamp, equity in self.equity_curve:
            if equity > peak:
                peak = equity
            
            dd = (peak - equity) / peak if peak > 0 else 0.0
            data.append({'timestamp': timestamp, 'drawdown': dd})
        
        return pd.DataFrame(data)
    
    def get_metrics(self) -> Dict:
        """Get comprehensive drawdown metrics."""
        current_dd = self.get_current_drawdown()
        max_dd_pct, max_dd_abs = self.get_max_drawdown()
        
        metrics = {
            # Current state
            "current_balance": self.current_balance,
            "peak_balance": self.peak_balance,
            "current_drawdown": current_dd,
            "current_drawdown_pct": current_dd * 100,
            "current_drawdown_abs": self.get_current_drawdown_abs(),
            "is_underwater": self.is_underwater(),
            
            # Time-based drawdowns
            "daily_drawdown": self.get_daily_drawdown(),
            "daily_drawdown_pct": self.get_daily_drawdown() * 100,
            "weekly_drawdown": self.get_weekly_drawdown(),
            "weekly_drawdown_pct": self.get_weekly_drawdown() * 100,
            "monthly_drawdown": self.get_monthly_drawdown(),
            "monthly_drawdown_pct": self.get_monthly_drawdown() * 100,
            
            # Limits
            "daily_limit": self.daily_limit,
            "daily_limit_pct": self.daily_limit * 100,
            "weekly_limit": self.weekly_limit,
            "weekly_limit_pct": self.weekly_limit * 100,
            "monthly_limit": self.monthly_limit,
            "monthly_limit_pct": self.monthly_limit * 100,
            "total_limit": self.total_limit,
            "total_limit_pct": self.total_limit * 100,
            
            # Historical
            "max_drawdown": max_dd_pct,
            "max_drawdown_pct": max_dd_pct * 100,
            "max_drawdown_abs": max_dd_abs,
            "total_drawdown_periods": len(self.drawdown_periods),
            
            # Duration
            "underwater_days": self.get_underwater_days(),
            "avg_drawdown_duration_days": self.get_avg_drawdown_duration(),
            "avg_recovery_time_days": self.get_avg_recovery_time(),
            "estimated_recovery_days": self.estimate_recovery_time(),
            
            # Alerts
            "total_alerts": len(self.alerts),
            "recent_alerts": len(self.get_recent_alerts(24))
        }
        
        # Add limit violations
        metrics["daily_limit_violated"] = metrics["daily_drawdown"] >= self.daily_limit
        metrics["weekly_limit_violated"] = metrics["weekly_drawdown"] >= self.weekly_limit
        metrics["monthly_limit_violated"] = metrics["monthly_drawdown"] >= self.monthly_limit
        metrics["total_limit_violated"] = current_dd >= self.total_limit
        
        return metrics
    
    def get_recent_alerts(self, hours: int = 24) -> List[DrawdownAlert]:
        """Get recent drawdown alerts."""
        cutoff = datetime.now() - timedelta(hours=hours)
        return [a for a in self.alerts if a.timestamp > cutoff]
    
    def get_status_summary(self) -> str:
        """Get text summary of drawdown status."""
        metrics = self.get_metrics()
        
        status = "🟢 HEALTHY"
        if metrics["current_drawdown"] >= self.total_limit:
            status = "🔴 CRITICAL"
        elif metrics["current_drawdown"] >= self.total_limit * 0.8:
            status = "🟠 WARNING"
        
        summary = f"""
Drawdown Monitor Status: {status}
================================
Current: {metrics['current_drawdown_pct']:.2f}% (${metrics['current_drawdown_abs']:,.2f})
Peak: ${metrics['peak_balance']:,.2f}
Max Historical: {metrics['max_drawdown_pct']:.2f}%

Period Drawdowns:
- Today: {metrics['daily_drawdown_pct']:.2f}% / {metrics['daily_limit_pct']:.2f}% limit
- This Week: {metrics['weekly_drawdown_pct']:.2f}% / {metrics['weekly_limit_pct']:.2f}% limit
- This Month: {metrics['monthly_drawdown_pct']:.2f}% / {metrics['monthly_limit_pct']:.2f}% limit
"""
        
        if metrics["is_underwater"]:
            summary += f"\n⚠️  Underwater for {metrics['underwater_days']:.1f} days"
            if metrics["estimated_recovery_days"]:
                summary += f"\n   Estimated recovery: {metrics['estimated_recovery_days']:.1f} days"
        
        return summary.strip()
