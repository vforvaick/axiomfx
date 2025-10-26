"""
Performance tracking system for trading analysis.

Features:
- Real-time equity curve
- Daily/weekly/monthly returns
- Sharpe ratio tracking (rolling)
- Win rate and profit factor
- Average win/loss
- R-multiple distribution
- Trade quality metrics
- Performance alerts (degradation detection)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta, date
from collections import defaultdict
import logging

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class PerformanceMetrics:
    """Comprehensive performance metrics."""
    # Return metrics
    total_return: float
    total_return_pct: float
    daily_return: float
    weekly_return: float
    monthly_return: float
    annualized_return: float
    
    # Trade metrics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    win_rate_pct: float
    
    # P&L metrics
    total_pnl: float
    gross_profit: float
    gross_loss: float
    avg_win: float
    avg_loss: float
    largest_win: float
    largest_loss: float
    
    # Risk-adjusted metrics
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    profit_factor: float
    
    # R-multiple metrics
    avg_r_multiple: float
    median_r_multiple: float
    total_r: float
    expectancy: float
    
    # Streak metrics
    current_win_streak: int
    current_loss_streak: int
    max_win_streak: int
    max_loss_streak: int
    
    # Time metrics
    avg_trade_duration_hours: float
    total_trading_days: int
    
    # Quality metrics
    trade_quality_score: float  # 0-100
    consistency_score: float  # 0-100


@dataclass
class PerformanceAlert:
    """Alert for performance degradation."""
    alert_type: str  # 'win_rate', 'sharpe', 'drawdown', 'streak'
    severity: str  # 'info', 'warning', 'critical'
    message: str
    current_value: float
    threshold_value: float
    timestamp: datetime


class PerformanceTracker:
    """
    Tracks and analyzes trading performance.
    
    Features:
    - Comprehensive performance metrics
    - Real-time equity curve
    - Rolling risk-adjusted metrics
    - Performance degradation detection
    - Trade quality scoring
    - Consistency analysis
    """
    
    def __init__(self, config: Dict, initial_balance: float):
        """
        Initialize performance tracker.
        
        Args:
            config: Configuration from risk.yaml
            initial_balance: Initial account balance
        """
        self.config = config.get("risk_metrics", {})
        
        # Targets
        self.min_sharpe_ratio = self.config.get("min_sharpe_ratio", 1.2)
        self.min_sortino_ratio = self.config.get("min_sortino_ratio", 1.5)
        self.min_profit_factor = self.config.get("min_profit_factor", 1.5)
        
        # Account tracking
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.start_date = datetime.now()
        
        # Trade history
        self.trades: List[dict] = []
        
        # Equity curve
        self.equity_curve: List[Tuple[datetime, float]] = [(datetime.now(), initial_balance)]
        
        # Performance history
        self.daily_returns: Dict[str, float] = defaultdict(float)  # date -> return
        self.weekly_returns: Dict[str, float] = defaultdict(float)  # week -> return
        self.monthly_returns: Dict[str, float] = defaultdict(float)  # month -> return
        
        # Alerts
        self.alerts: List[PerformanceAlert] = []
        
        # Streak tracking
        self.current_win_streak = 0
        self.current_loss_streak = 0
        self.max_win_streak = 0
        self.max_loss_streak = 0
        
        # Cache
        self._metrics_cache: Optional[PerformanceMetrics] = None
        self._cache_time: Optional[datetime] = None
        self._cache_ttl = 60  # seconds
        
        logger.info(f"PerformanceTracker initialized with balance: ${initial_balance:,.2f}")
    
    def add_trade(
        self,
        pair: str,
        side: str,
        entry_price: float,
        exit_price: float,
        size: float,
        entry_time: datetime,
        exit_time: datetime,
        pnl: float,
        r_multiple: float,
        **kwargs
    ):
        """
        Add a completed trade.
        
        Args:
            pair: Trading pair
            side: 'long' or 'short'
            entry_price: Entry price
            exit_price: Exit price
            size: Position size
            entry_time: Entry timestamp
            exit_time: Exit timestamp
            pnl: Profit/loss
            r_multiple: R-multiple
            **kwargs: Additional trade data
        """
        trade = {
            'pair': pair,
            'side': side,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'size': size,
            'entry_time': entry_time,
            'exit_time': exit_time,
            'pnl': pnl,
            'r_multiple': r_multiple,
            'pnl_pct': pnl / (entry_price * size) if (entry_price * size) > 0 else 0,
            'duration_hours': (exit_time - entry_time).total_seconds() / 3600,
            **kwargs
        }
        
        self.trades.append(trade)
        
        # Update balance
        self.current_balance += pnl
        
        # Update equity curve
        self.equity_curve.append((exit_time, self.current_balance))
        
        # Update period returns
        self._update_period_returns(exit_time, pnl)
        
        # Update streaks
        self._update_streaks(pnl)
        
        # Invalidate cache
        self._cache_time = None
        
        # Check for alerts
        self._check_performance_alerts()
        
        logger.debug(f"Trade added: {pair} {side}, P&L: ${pnl:.2f}, R: {r_multiple:.2f}R")
    
    def _update_period_returns(self, timestamp: datetime, pnl: float):
        """Update daily/weekly/monthly returns."""
        # Daily
        day = timestamp.date().isoformat()
        self.daily_returns[day] += pnl
        
        # Weekly
        week = timestamp.strftime("%Y-W%W")
        self.weekly_returns[week] += pnl
        
        # Monthly
        month = timestamp.strftime("%Y-%m")
        self.monthly_returns[month] += pnl
    
    def _update_streaks(self, pnl: float):
        """Update win/loss streaks."""
        if pnl > 0:
            self.current_win_streak += 1
            self.current_loss_streak = 0
            self.max_win_streak = max(self.max_win_streak, self.current_win_streak)
        else:
            self.current_loss_streak += 1
            self.current_win_streak = 0
            self.max_loss_streak = max(self.max_loss_streak, self.current_loss_streak)
    
    def _check_performance_alerts(self):
        """Check for performance degradation."""
        now = datetime.now()
        
        # Need minimum trades
        if len(self.trades) < 20:
            return
        
        # Get recent metrics
        recent_trades = self.trades[-20:]
        
        # Check win rate
        wins = sum(1 for t in recent_trades if t['pnl'] > 0)
        win_rate = wins / len(recent_trades)
        
        if win_rate < 0.30:
            self._add_alert(
                'win_rate',
                'critical',
                f"Win rate degraded to {win_rate:.1%}",
                win_rate,
                0.30,
                now
            )
        
        # Check profit factor
        recent_pnl = [t['pnl'] for t in recent_trades]
        gross_profit = sum(p for p in recent_pnl if p > 0)
        gross_loss = abs(sum(p for p in recent_pnl if p < 0))
        
        if gross_loss > 0:
            profit_factor = gross_profit / gross_loss
            
            if profit_factor < self.min_profit_factor:
                self._add_alert(
                    'profit_factor',
                    'warning',
                    f"Profit factor {profit_factor:.2f} below target {self.min_profit_factor:.2f}",
                    profit_factor,
                    self.min_profit_factor,
                    now
                )
        
        # Check consecutive losses
        if self.current_loss_streak >= 5:
            self._add_alert(
                'streak',
                'warning',
                f"{self.current_loss_streak} consecutive losses",
                self.current_loss_streak,
                5,
                now
            )
    
    def _add_alert(
        self,
        alert_type: str,
        severity: str,
        message: str,
        current_value: float,
        threshold_value: float,
        timestamp: datetime
    ):
        """Add a performance alert."""
        # Avoid duplicates within 1 hour
        recent_similar = [
            a for a in self.alerts
            if a.alert_type == alert_type and a.severity == severity
            and (timestamp - a.timestamp).total_seconds() < 3600
        ]
        
        if recent_similar:
            return
        
        alert = PerformanceAlert(
            alert_type=alert_type,
            severity=severity,
            message=message,
            current_value=current_value,
            threshold_value=threshold_value,
            timestamp=timestamp
        )
        
        self.alerts.append(alert)
        
        log_func = logger.error if severity == 'critical' else logger.warning
        log_func(f"Performance alert: {message}")
    
    def calculate_metrics(self) -> PerformanceMetrics:
        """
        Calculate comprehensive performance metrics.
        
        Returns:
            PerformanceMetrics object
        """
        # Check cache
        if self._cache_time and (datetime.now() - self._cache_time).total_seconds() < self._cache_ttl:
            return self._metrics_cache
        
        # Return metrics
        total_return = self.current_balance - self.initial_balance
        total_return_pct = total_return / self.initial_balance if self.initial_balance > 0 else 0
        
        # Period returns
        today = date.today().isoformat()
        daily_return = self.daily_returns.get(today, 0.0)
        
        week = datetime.now().strftime("%Y-W%W")
        weekly_return = self.weekly_returns.get(week, 0.0)
        
        month = datetime.now().strftime("%Y-%m")
        monthly_return = self.monthly_returns.get(month, 0.0)
        
        # Annualized return
        days_elapsed = (datetime.now() - self.start_date).days
        if days_elapsed > 0:
            daily_return_pct = total_return_pct / days_elapsed
            annualized_return = daily_return_pct * 252  # Trading days per year
        else:
            annualized_return = 0.0
        
        # Trade metrics
        total_trades = len(self.trades)
        winning_trades = sum(1 for t in self.trades if t['pnl'] > 0)
        losing_trades = sum(1 for t in self.trades if t['pnl'] < 0)
        win_rate = winning_trades / total_trades if total_trades > 0 else 0.0
        
        # P&L metrics
        total_pnl = sum(t['pnl'] for t in self.trades)
        wins = [t['pnl'] for t in self.trades if t['pnl'] > 0]
        losses = [t['pnl'] for t in self.trades if t['pnl'] < 0]
        
        gross_profit = sum(wins) if wins else 0.0
        gross_loss = abs(sum(losses)) if losses else 0.0
        avg_win = np.mean(wins) if wins else 0.0
        avg_loss = np.mean(losses) if losses else 0.0
        largest_win = max(wins) if wins else 0.0
        largest_loss = min(losses) if losses else 0.0
        
        # Risk-adjusted metrics
        sharpe_ratio = self._calculate_sharpe_ratio()
        sortino_ratio = self._calculate_sortino_ratio()
        calmar_ratio = self._calculate_calmar_ratio()
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
        
        # R-multiple metrics
        r_multiples = [t['r_multiple'] for t in self.trades]
        avg_r = np.mean(r_multiples) if r_multiples else 0.0
        median_r = np.median(r_multiples) if r_multiples else 0.0
        total_r = sum(r_multiples) if r_multiples else 0.0
        
        # Expectancy
        expectancy = (win_rate * avg_win) - ((1 - win_rate) * abs(avg_loss)) if total_trades > 0 else 0.0
        
        # Time metrics
        durations = [t['duration_hours'] for t in self.trades]
        avg_duration = np.mean(durations) if durations else 0.0
        total_days = (datetime.now() - self.start_date).days
        
        # Quality metrics
        trade_quality_score = self._calculate_trade_quality_score()
        consistency_score = self._calculate_consistency_score()
        
        metrics = PerformanceMetrics(
            total_return=total_return,
            total_return_pct=total_return_pct,
            daily_return=daily_return,
            weekly_return=weekly_return,
            monthly_return=monthly_return,
            annualized_return=annualized_return,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            win_rate_pct=win_rate * 100,
            total_pnl=total_pnl,
            gross_profit=gross_profit,
            gross_loss=gross_loss,
            avg_win=avg_win,
            avg_loss=avg_loss,
            largest_win=largest_win,
            largest_loss=largest_loss,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            calmar_ratio=calmar_ratio,
            profit_factor=profit_factor,
            avg_r_multiple=avg_r,
            median_r_multiple=median_r,
            total_r=total_r,
            expectancy=expectancy,
            current_win_streak=self.current_win_streak,
            current_loss_streak=self.current_loss_streak,
            max_win_streak=self.max_win_streak,
            max_loss_streak=self.max_loss_streak,
            avg_trade_duration_hours=avg_duration,
            total_trading_days=total_days,
            trade_quality_score=trade_quality_score,
            consistency_score=consistency_score
        )
        
        # Cache
        self._metrics_cache = metrics
        self._cache_time = datetime.now()
        
        return metrics
    
    def _calculate_sharpe_ratio(self) -> float:
        """Calculate Sharpe ratio."""
        if len(self.trades) < 2:
            return 0.0
        
        returns = pd.Series([t['pnl_pct'] for t in self.trades])
        
        if returns.std() == 0:
            return 0.0
        
        # Annualized Sharpe ratio
        sharpe = (returns.mean() / returns.std()) * np.sqrt(252)
        
        return sharpe
    
    def _calculate_sortino_ratio(self) -> float:
        """Calculate Sortino ratio (uses downside deviation)."""
        if len(self.trades) < 2:
            return 0.0
        
        returns = pd.Series([t['pnl_pct'] for t in self.trades])
        downside_returns = returns[returns < 0]
        
        if len(downside_returns) == 0 or downside_returns.std() == 0:
            return 0.0
        
        # Annualized Sortino ratio
        sortino = (returns.mean() / downside_returns.std()) * np.sqrt(252)
        
        return sortino
    
    def _calculate_calmar_ratio(self) -> float:
        """Calculate Calmar ratio (return / max drawdown)."""
        if len(self.equity_curve) < 2:
            return 0.0
        
        # Calculate max drawdown
        equity_values = [e[1] for e in self.equity_curve]
        max_dd = 0.0
        peak = equity_values[0]
        
        for value in equity_values:
            if value > peak:
                peak = value
            dd = (peak - value) / peak if peak > 0 else 0.0
            max_dd = max(max_dd, dd)
        
        if max_dd == 0:
            return 0.0
        
        # Annualized return
        total_return_pct = (self.current_balance - self.initial_balance) / self.initial_balance
        days = (datetime.now() - self.start_date).days
        if days > 0:
            annualized_return = (total_return_pct / days) * 252
        else:
            annualized_return = 0.0
        
        calmar = annualized_return / max_dd if max_dd > 0 else 0.0
        
        return calmar
    
    def _calculate_trade_quality_score(self) -> float:
        """
        Calculate trade quality score (0-100).
        
        Considers:
        - Positive expectancy
        - High profit factor
        - Consistent R-multiples
        - Good win rate
        """
        if len(self.trades) < 10:
            return 50.0  # Neutral score with insufficient data
        
        score = 0.0
        
        # Win rate score (0-20 points)
        win_rate = sum(1 for t in self.trades if t['pnl'] > 0) / len(self.trades)
        if win_rate >= 0.6:
            score += 20
        elif win_rate >= 0.5:
            score += 15
        elif win_rate >= 0.4:
            score += 10
        elif win_rate >= 0.3:
            score += 5
        
        # Profit factor score (0-20 points)
        wins = [t['pnl'] for t in self.trades if t['pnl'] > 0]
        losses = [t['pnl'] for t in self.trades if t['pnl'] < 0]
        if wins and losses:
            pf = sum(wins) / abs(sum(losses))
            if pf >= 2.0:
                score += 20
            elif pf >= 1.5:
                score += 15
            elif pf >= 1.2:
                score += 10
            elif pf >= 1.0:
                score += 5
        
        # R-multiple consistency (0-20 points)
        r_multiples = [t['r_multiple'] for t in self.trades]
        if r_multiples:
            std_r = np.std(r_multiples)
            if std_r < 0.5:
                score += 20
            elif std_r < 1.0:
                score += 15
            elif std_r < 1.5:
                score += 10
            elif std_r < 2.0:
                score += 5
        
        # Average R score (0-20 points)
        if r_multiples:
            avg_r = np.mean(r_multiples)
            if avg_r >= 1.0:
                score += 20
            elif avg_r >= 0.5:
                score += 15
            elif avg_r >= 0.2:
                score += 10
            elif avg_r >= 0.0:
                score += 5
        
        # Expectancy score (0-20 points)
        pnl = [t['pnl'] for t in self.trades]
        if pnl:
            expectancy = np.mean(pnl)
            if expectancy >= self.initial_balance * 0.02:  # 2% per trade
                score += 20
            elif expectancy >= self.initial_balance * 0.01:
                score += 15
            elif expectancy >= self.initial_balance * 0.005:
                score += 10
            elif expectancy > 0:
                score += 5
        
        return score
    
    def _calculate_consistency_score(self) -> float:
        """
        Calculate consistency score (0-100).
        
        Measures how consistent the returns are over time.
        """
        if len(self.daily_returns) < 10:
            return 50.0
        
        score = 0.0
        
        # Get daily returns as series
        returns = list(self.daily_returns.values())
        
        # Positive days ratio (0-30 points)
        positive_days = sum(1 for r in returns if r > 0)
        positive_ratio = positive_days / len(returns)
        if positive_ratio >= 0.6:
            score += 30
        elif positive_ratio >= 0.5:
            score += 20
        elif positive_ratio >= 0.4:
            score += 10
        
        # Return volatility (0-30 points) - lower is better
        if returns:
            std = np.std(returns)
            mean_abs = np.mean([abs(r) for r in returns])
            if mean_abs > 0:
                cv = std / mean_abs  # Coefficient of variation
                if cv < 0.5:
                    score += 30
                elif cv < 1.0:
                    score += 20
                elif cv < 1.5:
                    score += 10
        
        # No extreme outliers (0-20 points)
        if returns:
            q1, q3 = np.percentile(returns, [25, 75])
            iqr = q3 - q1
            outliers = [r for r in returns if r < q1 - 3*iqr or r > q3 + 3*iqr]
            outlier_ratio = len(outliers) / len(returns)
            if outlier_ratio < 0.05:
                score += 20
            elif outlier_ratio < 0.10:
                score += 10
        
        # Drawdown recovery (0-20 points)
        # Measures ability to recover from drawdowns quickly
        # This would require more complex analysis, simplified here
        if len(self.equity_curve) > 10:
            score += 10  # Placeholder
        
        return score
    
    def get_equity_curve_df(self) -> pd.DataFrame:
        """Get equity curve as DataFrame."""
        return pd.DataFrame(self.equity_curve, columns=['timestamp', 'equity'])
    
    def get_returns_df(self) -> pd.DataFrame:
        """Get returns by period as DataFrame."""
        data = []
        
        for day, pnl in sorted(self.daily_returns.items()):
            data.append({
                'date': day,
                'period': 'daily',
                'pnl': pnl,
                'return_pct': (pnl / self.initial_balance) * 100
            })
        
        return pd.DataFrame(data)
    
    def get_trade_distribution(self) -> Dict:
        """Get distribution of trade outcomes."""
        if not self.trades:
            return {}
        
        r_multiples = [t['r_multiple'] for t in self.trades]
        
        return {
            'total': len(r_multiples),
            'mean': np.mean(r_multiples),
            'median': np.median(r_multiples),
            'std': np.std(r_multiples),
            'min': np.min(r_multiples),
            'max': np.max(r_multiples),
            'percentile_25': np.percentile(r_multiples, 25),
            'percentile_75': np.percentile(r_multiples, 75),
            'positive': sum(1 for r in r_multiples if r > 0),
            'negative': sum(1 for r in r_multiples if r < 0),
            'breakeven': sum(1 for r in r_multiples if r == 0)
        }
    
    def get_summary(self) -> str:
        """Get text summary of performance."""
        metrics = self.calculate_metrics()
        
        status = "🟢 EXCELLENT"
        if metrics.sharpe_ratio < self.min_sharpe_ratio:
            status = "🟠 NEEDS IMPROVEMENT"
        if metrics.profit_factor < self.min_profit_factor:
            status = "🔴 UNDERPERFORMING"
        
        summary = f"""
Performance Tracker: {status}
==============================
Balance: ${self.current_balance:,.2f} ({metrics.total_return_pct:+.2%})
Sharpe: {metrics.sharpe_ratio:.2f} | Sortino: {metrics.sortino_ratio:.2f}

Trades: {metrics.total_trades} ({metrics.win_rate_pct:.1f}% win rate)
- Wins: {metrics.winning_trades} (Avg: ${metrics.avg_win:+,.2f})
- Losses: {metrics.losing_trades} (Avg: ${metrics.avg_loss:+,.2f})
- Profit Factor: {metrics.profit_factor:.2f}

R-Multiples:
- Average: {metrics.avg_r_multiple:+.2f}R
- Total: {metrics.total_r:+.2f}R
- Expectancy: ${metrics.expectancy:+,.2f}

Quality:
- Trade Quality: {metrics.trade_quality_score:.0f}/100
- Consistency: {metrics.consistency_score:.0f}/100

Streaks:
- Current: {metrics.current_win_streak}W / {metrics.current_loss_streak}L
- Max: {metrics.max_win_streak}W / {metrics.max_loss_streak}L
"""
        
        return summary.strip()
