"""
Risk dashboard for visualizing and monitoring risk metrics.

Features:
- Current risk metrics display
- Position heat map
- Correlation matrix visualization
- Drawdown chart
- Exposure breakdown
- Circuit breaker status
- Performance summary
- Risk alerts feed
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import logging

import pandas as pd
import numpy as np

# Optional visualization imports
try:
    import matplotlib.pyplot as plt
    import seaborn as sns
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

try:
    import plotly.graph_objects as go
    import plotly.express as px
    from plotly.subplots import make_subplots
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False

logger = logging.getLogger(__name__)


class RiskDashboard:
    """
    Comprehensive risk dashboard for monitoring and visualization.
    
    Features:
    - Real-time risk metrics
    - Visual analytics
    - Alert monitoring
    - Position tracking
    - Performance visualization
    """
    
    def __init__(
        self,
        risk_manager,
        circuit_breaker,
        correlation_manager,
        drawdown_monitor,
        exposure_manager,
        performance_tracker
    ):
        """
        Initialize risk dashboard.
        
        Args:
            risk_manager: RiskManager instance
            circuit_breaker: CircuitBreaker instance
            correlation_manager: CorrelationManager instance
            drawdown_monitor: DrawdownMonitor instance
            exposure_manager: ExposureManager instance
            performance_tracker: PerformanceTracker instance
        """
        self.risk_manager = risk_manager
        self.circuit_breaker = circuit_breaker
        self.correlation_manager = correlation_manager
        self.drawdown_monitor = drawdown_monitor
        self.exposure_manager = exposure_manager
        self.performance_tracker = performance_tracker
        
        logger.info("RiskDashboard initialized")
    
    def get_dashboard_data(self) -> Dict[str, Any]:
        """
        Get all dashboard data in a structured format.
        
        Returns:
            Dictionary with all dashboard sections
        """
        data = {
            'timestamp': datetime.now().isoformat(),
            'risk_metrics': self.risk_manager.get_risk_metrics(),
            'circuit_breaker_status': self.circuit_breaker.get_status(),
            'correlation_status': self.correlation_manager.get_status(),
            'drawdown_metrics': self.drawdown_monitor.get_metrics(),
            'exposure_metrics': self.exposure_manager.get_metrics(),
            'performance_metrics': self.performance_tracker.calculate_metrics().__dict__,
            'alerts': self._get_all_alerts()
        }
        
        return data
    
    def _get_all_alerts(self) -> List[Dict]:
        """Get all alerts from all components."""
        alerts = []
        
        # Drawdown alerts
        for alert in self.drawdown_monitor.get_recent_alerts(24):
            alerts.append({
                'source': 'drawdown_monitor',
                'level': alert.level,
                'message': alert.message,
                'timestamp': alert.timestamp.isoformat()
            })
        
        # Correlation alerts
        for alert in self.correlation_manager.get_recent_alerts(24):
            alerts.append({
                'source': 'correlation_manager',
                'level': 'warning',
                'message': f"Correlation change: {alert.pair1}/{alert.pair2} "
                          f"{alert.old_correlation:.2f} -> {alert.new_correlation:.2f}",
                'timestamp': alert.timestamp.isoformat()
            })
        
        # Exposure alerts
        for alert in self.exposure_manager.alerts[-10:]:  # Last 10 alerts
            alerts.append({
                'source': 'exposure_manager',
                'level': alert.severity,
                'message': alert.message,
                'timestamp': alert.timestamp.isoformat()
            })
        
        # Performance alerts
        for alert in self.performance_tracker.alerts[-10:]:
            alerts.append({
                'source': 'performance_tracker',
                'level': alert.severity,
                'message': alert.message,
                'timestamp': alert.timestamp.isoformat()
            })
        
        # Circuit breaker events
        for event in self.circuit_breaker.get_recent_events(24):
            alerts.append({
                'source': 'circuit_breaker',
                'level': 'critical',
                'message': f"{event.breaker_type.value}: {event.reason}",
                'timestamp': event.triggered_at.isoformat()
            })
        
        # Sort by timestamp
        alerts.sort(key=lambda x: x['timestamp'], reverse=True)
        
        return alerts
    
    def print_dashboard(self):
        """Print text-based dashboard to console."""
        print("\n" + "=" * 80)
        print(" " * 25 + "AXIOMFX RISK DASHBOARD")
        print("=" * 80)
        print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 80)
        
        # Section 1: Account Status
        print("\n📊 ACCOUNT STATUS")
        print("-" * 80)
        metrics = self.risk_manager.get_risk_metrics()
        print(f"Balance:         ${metrics['current_balance']:>15,.2f}")
        print(f"Peak Balance:    ${metrics['peak_balance']:>15,.2f}")
        print(f"Total Return:    {metrics['total_return_pct']:>15.2f}%")
        print(f"Risk Status:     {metrics['risk_status']:>15}")
        
        # Section 2: Risk Metrics
        print("\n⚠️  RISK METRICS")
        print("-" * 80)
        dd_metrics = self.drawdown_monitor.get_metrics()
        exp_metrics = self.exposure_manager.get_metrics()
        
        print(f"Current Drawdown:    {dd_metrics['current_drawdown_pct']:>10.2f}% / {dd_metrics['total_limit_pct']:>6.2f}%")
        print(f"Daily Drawdown:      {dd_metrics['daily_drawdown_pct']:>10.2f}% / {dd_metrics['daily_limit_pct']:>6.2f}%")
        print(f"Total Exposure:      {exp_metrics['total_exposure_pct']:>10.1f}%")
        print(f"Leverage:            {exp_metrics['leverage']:>10.2f}:1 / {exp_metrics['max_leverage']:>4.0f}:1")
        print(f"Open Positions:      {metrics['open_positions']:>10}")
        
        # Section 3: Circuit Breakers
        print("\n🔴 CIRCUIT BREAKERS")
        print("-" * 80)
        cb_status = self.circuit_breaker.get_status()
        status_icon = "🔴 PAUSED" if cb_status['trading_paused'] else "🟢 ACTIVE"
        print(f"Trading Status:      {status_icon}")
        
        if cb_status['trading_paused']:
            print(f"Pause Reason:        {cb_status['pause_reason']}")
            print(f"Resume At:           {cb_status['pause_until']}")
        
        if cb_status['in_recovery']:
            recovery_factor = self.circuit_breaker.get_recovery_factor()
            print(f"Recovery Mode:       🟠 ACTIVE ({recovery_factor:.0%} capacity)")
        
        # Section 4: Performance
        print("\n📈 PERFORMANCE")
        print("-" * 80)
        perf = self.performance_tracker.calculate_metrics()
        print(f"Total Trades:        {perf.total_trades:>10}")
        print(f"Win Rate:            {perf.win_rate_pct:>10.1f}%")
        print(f"Profit Factor:       {perf.profit_factor:>10.2f}")
        print(f"Sharpe Ratio:        {perf.sharpe_ratio:>10.2f}")
        print(f"Avg R-Multiple:      {perf.avg_r_multiple:>10.2f}R")
        print(f"Expectancy:          ${perf.expectancy:>10.2f}")
        
        # Section 5: Positions
        print("\n💼 POSITIONS")
        print("-" * 80)
        if self.risk_manager.positions:
            print(f"{'Pair':<12} {'Side':<6} {'Size':>10} {'Entry':>10} {'Stop':>10} {'UnrlPnL':>10}")
            print("-" * 80)
            for pair, pos in self.risk_manager.positions.items():
                print(f"{pair:<12} {pos.side:<6} {pos.size:>10.2f} "
                      f"{pos.entry_price:>10.5f} {pos.stop_loss:>10.5f} "
                      f"${pos.unrealized_pnl:>9.2f}")
        else:
            print("No open positions")
        
        # Section 6: Exposure Breakdown
        print("\n💱 CURRENCY EXPOSURE")
        print("-" * 80)
        if self.exposure_manager.currency_exposures:
            print(f"{'Currency':<10} {'Net Exp':>12} {'% of Acc':>10} {'Positions':>10}")
            print("-" * 80)
            for currency, exp in sorted(
                self.exposure_manager.currency_exposures.items(),
                key=lambda x: abs(x[1].net_exposure),
                reverse=True
            ):
                exp_pct = abs(exp.net_exposure) / self.exposure_manager.account_balance * 100
                print(f"{currency:<10} ${exp.net_exposure:>11,.0f} {exp_pct:>9.1f}% {exp.position_count:>10}")
        else:
            print("No currency exposure")
        
        # Section 7: Recent Alerts
        print("\n🚨 RECENT ALERTS (Last 24h)")
        print("-" * 80)
        alerts = self._get_all_alerts()[:10]  # Top 10 alerts
        
        if alerts:
            for i, alert in enumerate(alerts, 1):
                icon = "🔴" if alert['level'] == 'critical' else "🟠" if alert['level'] == 'warning' else "ℹ️"
                print(f"{i}. {icon} [{alert['source']}] {alert['message']}")
        else:
            print("No recent alerts 🎉")
        
        print("\n" + "=" * 80)
    
    def generate_risk_summary(self) -> str:
        """Generate a comprehensive risk summary report."""
        lines = []
        lines.append("=" * 80)
        lines.append("AXIOMFX RISK MANAGEMENT SUMMARY")
        lines.append("=" * 80)
        lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        
        # Risk Manager Summary
        lines.append(self.risk_manager.get_summary())
        lines.append("")
        
        # Drawdown Summary
        lines.append(self.drawdown_monitor.get_status_summary())
        lines.append("")
        
        # Exposure Summary
        lines.append(self.exposure_manager.get_status_summary())
        lines.append("")
        
        # Performance Summary
        lines.append(self.performance_tracker.get_summary())
        lines.append("")
        
        # Circuit Breaker Status
        cb_status = self.circuit_breaker.get_status()
        lines.append("Circuit Breaker Status")
        lines.append("=" * 40)
        lines.append(f"Trading: {'PAUSED' if cb_status['trading_paused'] else 'ACTIVE'}")
        if cb_status['in_recovery']:
            lines.append(f"Recovery Mode: ACTIVE ({self.circuit_breaker.get_recovery_factor():.0%})")
        lines.append("")
        
        # Recommendations
        lines.append("Recommendations")
        lines.append("=" * 40)
        recommendations = self._generate_recommendations()
        for rec in recommendations:
            lines.append(f"• {rec}")
        
        lines.append("=" * 80)
        
        return "\n".join(lines)
    
    def _generate_recommendations(self) -> List[str]:
        """Generate actionable recommendations based on current state."""
        recommendations = []
        
        # Check drawdown
        dd_metrics = self.drawdown_monitor.get_metrics()
        if dd_metrics['current_drawdown_pct'] > 5:
            recommendations.append(
                f"⚠️  Reduce position sizes - drawdown at {dd_metrics['current_drawdown_pct']:.1f}%"
            )
        
        # Check exposure
        exp_metrics = self.exposure_manager.get_metrics()
        if exp_metrics['leverage'] > exp_metrics['max_leverage'] * 0.8:
            recommendations.append(
                f"⚠️  Leverage approaching limit: {exp_metrics['leverage']:.1f}:1"
            )
        
        # Check performance
        perf = self.performance_tracker.calculate_metrics()
        if perf.win_rate < 0.4:
            recommendations.append(
                f"⚠️  Win rate low at {perf.win_rate_pct:.1f}% - review strategy"
            )
        
        if perf.profit_factor < 1.5:
            recommendations.append(
                f"⚠️  Profit factor {perf.profit_factor:.2f} below target - improve trade selection"
            )
        
        # Check correlation
        corr_status = self.correlation_manager.get_status()
        if corr_status['recent_alerts'] > 0:
            recommendations.append(
                "⚠️  Correlation alerts detected - review position diversification"
            )
        
        # Check hedging
        hedge_suggestions = self.exposure_manager.get_hedge_suggestions()
        if hedge_suggestions:
            recommendations.append(
                f"💡 Consider hedging {len(hedge_suggestions)} overexposed currencies"
            )
        
        # Check rebalancing
        rebal_suggestions = self.exposure_manager.get_rebalancing_suggestions()
        if rebal_suggestions:
            recommendations.append(
                f"💡 Portfolio rebalancing recommended ({len(rebal_suggestions)} actions)"
            )
        
        if not recommendations:
            recommendations.append("✅ All metrics within acceptable ranges")
        
        return recommendations
    
    def export_metrics_csv(self, filepath: str):
        """Export current metrics to CSV file."""
        data = self.get_dashboard_data()
        
        # Flatten the nested dictionary
        flat_data = {}
        for key, value in data.items():
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    flat_data[f"{key}_{sub_key}"] = sub_value
            elif isinstance(value, list):
                flat_data[key] = len(value)
            else:
                flat_data[key] = value
        
        # Convert to DataFrame
        df = pd.DataFrame([flat_data])
        
        # Save to CSV
        df.to_csv(filepath, index=False)
        logger.info(f"Metrics exported to {filepath}")
    
    def export_summary_json(self, filepath: str):
        """Export dashboard summary to JSON file."""
        import json
        
        data = self.get_dashboard_data()
        
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        
        logger.info(f"Summary exported to {filepath}")
    
    def plot_equity_curve(self, filepath: Optional[str] = None):
        """
        Plot equity curve.
        
        Args:
            filepath: Path to save plot (shows if None)
        """
        if not MATPLOTLIB_AVAILABLE:
            logger.warning("Matplotlib not available for plotting")
            return
        
        equity_df = self.performance_tracker.get_equity_curve_df()
        
        plt.figure(figsize=(12, 6))
        plt.plot(equity_df['timestamp'], equity_df['equity'], linewidth=2)
        plt.title('Equity Curve', fontsize=16, fontweight='bold')
        plt.xlabel('Time')
        plt.ylabel('Account Balance ($)')
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        
        if filepath:
            plt.savefig(filepath, dpi=150, bbox_inches='tight')
            logger.info(f"Equity curve saved to {filepath}")
        else:
            plt.show()
        
        plt.close()
    
    def plot_drawdown_chart(self, filepath: Optional[str] = None):
        """
        Plot drawdown over time.
        
        Args:
            filepath: Path to save plot (shows if None)
        """
        if not MATPLOTLIB_AVAILABLE:
            logger.warning("Matplotlib not available for plotting")
            return
        
        dd_df = self.drawdown_monitor.get_underwater_equity_curve()
        
        plt.figure(figsize=(12, 6))
        plt.fill_between(
            dd_df['timestamp'],
            0,
            -dd_df['drawdown'] * 100,
            color='red',
            alpha=0.3
        )
        plt.plot(
            dd_df['timestamp'],
            -dd_df['drawdown'] * 100,
            color='red',
            linewidth=2
        )
        plt.title('Drawdown Chart', fontsize=16, fontweight='bold')
        plt.xlabel('Time')
        plt.ylabel('Drawdown (%)')
        plt.grid(True, alpha=0.3)
        plt.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
        plt.tight_layout()
        
        if filepath:
            plt.savefig(filepath, dpi=150, bbox_inches='tight')
            logger.info(f"Drawdown chart saved to {filepath}")
        else:
            plt.show()
        
        plt.close()
    
    def plot_correlation_matrix(self, filepath: Optional[str] = None):
        """
        Plot correlation matrix heatmap.
        
        Args:
            filepath: Path to save plot (shows if None)
        """
        if not MATPLOTLIB_AVAILABLE:
            logger.warning("Matplotlib not available for plotting")
            return
        
        # Get correlation matrix
        pairs = list(self.risk_manager.positions.keys())
        
        if len(pairs) < 2:
            logger.info("Need at least 2 positions for correlation matrix")
            return
        
        corr_df = self.correlation_manager.get_correlation_matrix_df(pairs)
        
        plt.figure(figsize=(10, 8))
        sns.heatmap(
            corr_df,
            annot=True,
            fmt='.2f',
            cmap='RdYlGn',
            center=0,
            vmin=-1,
            vmax=1,
            square=True,
            linewidths=0.5
        )
        plt.title('Position Correlation Matrix', fontsize=16, fontweight='bold')
        plt.tight_layout()
        
        if filepath:
            plt.savefig(filepath, dpi=150, bbox_inches='tight')
            logger.info(f"Correlation matrix saved to {filepath}")
        else:
            plt.show()
        
        plt.close()
    
    def create_interactive_dashboard(self, filepath: str = "risk_dashboard.html"):
        """
        Create an interactive HTML dashboard using Plotly.
        
        Args:
            filepath: Path to save HTML file
        """
        if not PLOTLY_AVAILABLE:
            logger.warning("Plotly not available for interactive dashboard")
            return
        
        # Create subplots
        fig = make_subplots(
            rows=3,
            cols=2,
            subplot_titles=(
                'Equity Curve',
                'Drawdown',
                'Currency Exposure',
                'Performance Metrics',
                'R-Multiple Distribution',
                'Win/Loss by Day'
            ),
            specs=[
                [{"type": "scatter"}, {"type": "scatter"}],
                [{"type": "bar"}, {"type": "indicator"}],
                [{"type": "histogram"}, {"type": "bar"}]
            ]
        )
        
        # 1. Equity Curve
        equity_df = self.performance_tracker.get_equity_curve_df()
        fig.add_trace(
            go.Scatter(
                x=equity_df['timestamp'],
                y=equity_df['equity'],
                mode='lines',
                name='Equity',
                line=dict(color='blue', width=2)
            ),
            row=1, col=1
        )
        
        # 2. Drawdown
        dd_df = self.drawdown_monitor.get_underwater_equity_curve()
        fig.add_trace(
            go.Scatter(
                x=dd_df['timestamp'],
                y=-dd_df['drawdown'] * 100,
                mode='lines',
                name='Drawdown',
                fill='tozeroy',
                line=dict(color='red', width=2)
            ),
            row=1, col=2
        )
        
        # 3. Currency Exposure
        exp_df = self.exposure_manager.get_exposure_breakdown()
        if not exp_df.empty:
            fig.add_trace(
                go.Bar(
                    x=exp_df['currency'],
                    y=exp_df['net_exposure'],
                    name='Net Exposure',
                    marker_color=['green' if x > 0 else 'red' for x in exp_df['net_exposure']]
                ),
                row=2, col=1
            )
        
        # 4. Performance Metrics (Gauge)
        perf = self.performance_tracker.calculate_metrics()
        fig.add_trace(
            go.Indicator(
                mode="gauge+number+delta",
                value=perf.win_rate_pct,
                title={'text': "Win Rate (%)"},
                delta={'reference': 50},
                gauge={
                    'axis': {'range': [None, 100]},
                    'bar': {'color': "darkblue"},
                    'steps': [
                        {'range': [0, 30], 'color': "lightgray"},
                        {'range': [30, 50], 'color': "gray"},
                        {'range': [50, 100], 'color': "lightgreen"}
                    ],
                    'threshold': {
                        'line': {'color': "red", 'width': 4},
                        'thickness': 0.75,
                        'value': 40
                    }
                }
            ),
            row=2, col=2
        )
        
        # 5. R-Multiple Distribution
        r_multiples = [t['r_multiple'] for t in self.performance_tracker.trades]
        if r_multiples:
            fig.add_trace(
                go.Histogram(
                    x=r_multiples,
                    nbinsx=30,
                    name='R-Multiples',
                    marker_color='blue'
                ),
                row=3, col=1
            )
        
        # 6. Win/Loss by Day
        returns_df = self.performance_tracker.get_returns_df()
        if not returns_df.empty:
            colors = ['green' if x > 0 else 'red' for x in returns_df['pnl']]
            fig.add_trace(
                go.Bar(
                    x=returns_df['date'],
                    y=returns_df['pnl'],
                    name='Daily P&L',
                    marker_color=colors
                ),
                row=3, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="AxiomFX Risk Dashboard",
            showlegend=False,
            height=1200
        )
        
        # Save to HTML
        fig.write_html(filepath)
        logger.info(f"Interactive dashboard saved to {filepath}")
