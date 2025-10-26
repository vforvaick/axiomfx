"""
Report Generator for AxiomFX.

Generates HTML/PDF performance reports and trade journals.
"""

from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import io
import logging

import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

logger = logging.getLogger(__name__)


@dataclass
class ReportData:
    """Report data container."""
    period_start: datetime
    period_end: datetime
    trades: pd.DataFrame
    equity_curve: pd.Series
    metrics: Dict


class ReportGenerator:
    """
    Generates comprehensive trading reports.
    
    Features:
    - Daily/weekly/monthly reports
    - Trade journal with analysis
    - Strategy performance comparison
    - Risk analysis
    - HTML and PDF output
    """
    
    def __init__(self, config: Dict):
        """
        Initialize report generator.
        
        Args:
            config: Report configuration
        """
        self.config = config
        
        self.output_dir = config.get("output_dir", "reports")
        self.timezone = config.get("timezone", "UTC")
        
        # Styling
        sns.set_style("darkgrid")
        plt.rcParams['figure.figsize'] = (12, 6)
    
    def generate_daily_report(self, data: ReportData) -> str:
        """
        Generate daily performance report.
        
        Args:
            data: Report data
            
        Returns:
            HTML report string
        """
        html = self._create_html_header("Daily Performance Report")
        
        # Summary section
        html += self._create_summary_section(data)
        
        # Equity chart
        html += self._create_equity_chart_section(data)
        
        # Trade table
        html += self._create_trade_table_section(data)
        
        # Performance metrics
        html += self._create_metrics_section(data)
        
        html += self._create_html_footer()
        
        return html
    
    def generate_weekly_report(self, data: ReportData) -> str:
        """Generate weekly summary report."""
        html = self._create_html_header("Weekly Performance Report")
        
        html += self._create_summary_section(data)
        html += self._create_equity_chart_section(data)
        html += self._create_daily_breakdown_section(data)
        html += self._create_pair_performance_section(data)
        html += self._create_metrics_section(data)
        
        html += self._create_html_footer()
        
        return html
    
    def generate_monthly_report(self, data: ReportData) -> str:
        """Generate monthly performance report."""
        html = self._create_html_header("Monthly Performance Report")
        
        html += self._create_summary_section(data)
        html += self._create_equity_chart_section(data)
        html += self._create_weekly_breakdown_section(data)
        html += self._create_strategy_comparison_section(data)
        html += self._create_pair_performance_section(data)
        html += self._create_risk_analysis_section(data)
        html += self._create_metrics_section(data)
        
        html += self._create_html_footer()
        
        return html
    
    def generate_trade_journal(self, data: ReportData) -> str:
        """Generate detailed trade journal."""
        html = self._create_html_header("Trade Journal")
        
        html += "<h2>Trade Journal</h2>"
        html += "<p>Detailed analysis of all trades</p>"
        
        # Individual trade analysis
        for idx, trade in data.trades.iterrows():
            html += self._create_trade_detail_section(trade)
        
        html += self._create_html_footer()
        
        return html
    
    def generate_strategy_report(self, data: ReportData, strategy: str) -> str:
        """Generate strategy-specific report."""
        # Filter trades for strategy
        strategy_trades = data.trades[data.trades['strategy'] == strategy]
        
        html = self._create_html_header(f"Strategy Report: {strategy}")
        
        html += f"<h2>{strategy} Performance</h2>"
        
        # Strategy-specific metrics
        html += self._create_strategy_metrics_section(strategy_trades)
        
        # Trade distribution
        html += self._create_trade_distribution_section(strategy_trades)
        
        # Performance by pair
        html += self._create_pair_performance_section(
            ReportData(
                period_start=data.period_start,
                period_end=data.period_end,
                trades=strategy_trades,
                equity_curve=data.equity_curve,
                metrics=data.metrics
            )
        )
        
        html += self._create_html_footer()
        
        return html
    
    def generate_risk_report(self, data: ReportData) -> str:
        """Generate risk analysis report."""
        html = self._create_html_header("Risk Analysis Report")
        
        html += "<h2>Risk Analysis</h2>"
        
        html += self._create_drawdown_analysis_section(data)
        html += self._create_risk_metrics_section(data)
        html += self._create_var_analysis_section(data)
        html += self._create_correlation_section(data)
        
        html += self._create_html_footer()
        
        return html
    
    # ============= SECTION BUILDERS =============
    
    def _create_html_header(self, title: str) -> str:
        """Create HTML header."""
        return f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            margin: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            box-shadow: 0 0 10px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #2c3e50;
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
        }}
        h2 {{
            color: #34495e;
            margin-top: 30px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th {{
            background-color: #3498db;
            color: white;
            padding: 12px;
            text-align: left;
        }}
        td {{
            padding: 10px;
            border-bottom: 1px solid #ddd;
        }}
        tr:hover {{
            background-color: #f5f5f5;
        }}
        .metric {{
            display: inline-block;
            margin: 10px 20px 10px 0;
            padding: 15px 25px;
            background-color: #ecf0f1;
            border-radius: 5px;
        }}
        .metric-label {{
            font-size: 12px;
            color: #7f8c8d;
            text-transform: uppercase;
        }}
        .metric-value {{
            font-size: 24px;
            font-weight: bold;
            color: #2c3e50;
        }}
        .positive {{
            color: #27ae60;
        }}
        .negative {{
            color: #e74c3c;
        }}
        .chart {{
            margin: 20px 0;
            text-align: center;
        }}
        img {{
            max-width: 100%;
            height: auto;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{title}</h1>
        <p>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
"""
    
    def _create_html_footer(self) -> str:
        """Create HTML footer."""
        return """
    </div>
</body>
</html>
"""
    
    def _create_summary_section(self, data: ReportData) -> str:
        """Create summary metrics section."""
        metrics = data.metrics
        
        net_pnl = metrics.get('net_pnl', 0)
        pnl_class = 'positive' if net_pnl >= 0 else 'negative'
        
        html = "<h2>Summary</h2>"
        html += f"""
        <div class="metric">
            <div class="metric-label">Period</div>
            <div class="metric-value">{data.period_start.strftime('%Y-%m-%d')} to {data.period_end.strftime('%Y-%m-%d')}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Net P&L</div>
            <div class="metric-value {pnl_class}">${net_pnl:,.2f}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Total Trades</div>
            <div class="metric-value">{metrics.get('total_trades', 0)}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Win Rate</div>
            <div class="metric-value">{metrics.get('win_rate', 0)*100:.1f}%</div>
        </div>
        <div class="metric">
            <div class="metric-label">Profit Factor</div>
            <div class="metric-value">{metrics.get('profit_factor', 0):.2f}</div>
        </div>
        """
        
        return html
    
    def _create_equity_chart_section(self, data: ReportData) -> str:
        """Create equity curve chart section."""
        html = "<h2>Equity Curve</h2>"
        html += '<div class="chart">'
        
        try:
            # Generate equity chart
            fig, ax = plt.subplots(figsize=(12, 6))
            ax.plot(data.equity_curve.index, data.equity_curve.values, linewidth=2)
            ax.fill_between(data.equity_curve.index, data.equity_curve.values, alpha=0.3)
            ax.set_title('Equity Curve', fontsize=14, fontweight='bold')
            ax.set_xlabel('Date')
            ax.set_ylabel('Equity ($)')
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            
            # Save to base64
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
            buf.seek(0)
            
            import base64
            img_data = base64.b64encode(buf.read()).decode()
            
            html += f'<img src="data:image/png;base64,{img_data}" alt="Equity Curve">'
            
            plt.close()
            
        except Exception as e:
            logger.error(f"Failed to generate equity chart: {e}")
            html += "<p>Failed to generate equity chart</p>"
        
        html += "</div>"
        
        return html
    
    def _create_trade_table_section(self, data: ReportData) -> str:
        """Create trade table section."""
        html = "<h2>Recent Trades</h2>"
        
        if data.trades.empty:
            html += "<p>No trades in this period</p>"
            return html
        
        html += "<table>"
        html += "<tr><th>Time</th><th>Pair</th><th>Side</th><th>Entry</th><th>Exit</th><th>P&L</th><th>Return</th></tr>"
        
        for idx, trade in data.trades.tail(20).iterrows():
            pnl = trade.get('pnl', 0)
            pnl_class = 'positive' if pnl >= 0 else 'negative'
            
            html += f"""
            <tr>
                <td>{trade.get('exit_time', '')}</td>
                <td>{trade.get('pair', '')}</td>
                <td>{trade.get('side', '').upper()}</td>
                <td>{trade.get('entry_price', 0):.5f}</td>
                <td>{trade.get('exit_price', 0):.5f}</td>
                <td class="{pnl_class}">${pnl:+,.2f}</td>
                <td class="{pnl_class}">{trade.get('return_pct', 0)*100:+.2f}%</td>
            </tr>
            """
        
        html += "</table>"
        
        return html
    
    def _create_metrics_section(self, data: ReportData) -> str:
        """Create detailed metrics section."""
        metrics = data.metrics
        
        html = "<h2>Performance Metrics</h2>"
        html += "<table>"
        html += "<tr><th>Metric</th><th>Value</th></tr>"
        
        metric_rows = [
            ("Sharpe Ratio", f"{metrics.get('sharpe_ratio', 0):.2f}"),
            ("Sortino Ratio", f"{metrics.get('sortino_ratio', 0):.2f}"),
            ("Max Drawdown", f"{metrics.get('max_drawdown', 0)*100:.2f}%"),
            ("Average Win", f"${metrics.get('avg_win', 0):,.2f}"),
            ("Average Loss", f"${metrics.get('avg_loss', 0):,.2f}"),
            ("Largest Win", f"${metrics.get('largest_win', 0):,.2f}"),
            ("Largest Loss", f"${metrics.get('largest_loss', 0):,.2f}"),
            ("Average Hold Time", f"{metrics.get('avg_hold_time', 0):.1f}h"),
            ("Expectancy", f"${metrics.get('expectancy', 0):,.2f}"),
        ]
        
        for label, value in metric_rows:
            html += f"<tr><td>{label}</td><td>{value}</td></tr>"
        
        html += "</table>"
        
        return html
    
    def _create_daily_breakdown_section(self, data: ReportData) -> str:
        """Create daily breakdown section."""
        html = "<h2>Daily Breakdown</h2>"
        
        if data.trades.empty:
            html += "<p>No trades in this period</p>"
            return html
        
        # Group by day
        data.trades['date'] = pd.to_datetime(data.trades['exit_time']).dt.date
        daily = data.trades.groupby('date').agg({
            'pnl': 'sum',
            'pair': 'count'
        }).rename(columns={'pair': 'trades'})
        
        html += "<table>"
        html += "<tr><th>Date</th><th>Trades</th><th>P&L</th></tr>"
        
        for date, row in daily.iterrows():
            pnl_class = 'positive' if row['pnl'] >= 0 else 'negative'
            html += f"""
            <tr>
                <td>{date}</td>
                <td>{row['trades']}</td>
                <td class="{pnl_class}">${row['pnl']:+,.2f}</td>
            </tr>
            """
        
        html += "</table>"
        
        return html
    
    def _create_weekly_breakdown_section(self, data: ReportData) -> str:
        """Create weekly breakdown section."""
        html = "<h2>Weekly Breakdown</h2>"
        
        if data.trades.empty:
            html += "<p>No trades in this period</p>"
            return html
        
        # Group by week
        data.trades['week'] = pd.to_datetime(data.trades['exit_time']).dt.isocalendar().week
        weekly = data.trades.groupby('week').agg({
            'pnl': 'sum',
            'pair': 'count'
        }).rename(columns={'pair': 'trades'})
        
        html += "<table>"
        html += "<tr><th>Week</th><th>Trades</th><th>P&L</th></tr>"
        
        for week, row in weekly.iterrows():
            pnl_class = 'positive' if row['pnl'] >= 0 else 'negative'
            html += f"""
            <tr>
                <td>Week {week}</td>
                <td>{row['trades']}</td>
                <td class="{pnl_class}">${row['pnl']:+,.2f}</td>
            </tr>
            """
        
        html += "</table>"
        
        return html
    
    def _create_pair_performance_section(self, data: ReportData) -> str:
        """Create pair performance section."""
        html = "<h2>Performance by Pair</h2>"
        
        if data.trades.empty:
            html += "<p>No trades in this period</p>"
            return html
        
        # Group by pair
        pair_perf = data.trades.groupby('pair').agg({
            'pnl': ['sum', 'count'],
        })
        pair_perf.columns = ['pnl', 'trades']
        pair_perf = pair_perf.sort_values('pnl', ascending=False)
        
        html += "<table>"
        html += "<tr><th>Pair</th><th>Trades</th><th>P&L</th></tr>"
        
        for pair, row in pair_perf.iterrows():
            pnl_class = 'positive' if row['pnl'] >= 0 else 'negative'
            html += f"""
            <tr>
                <td>{pair}</td>
                <td>{int(row['trades'])}</td>
                <td class="{pnl_class}">${row['pnl']:+,.2f}</td>
            </tr>
            """
        
        html += "</table>"
        
        return html
    
    def _create_strategy_comparison_section(self, data: ReportData) -> str:
        """Create strategy comparison section."""
        html = "<h2>Strategy Comparison</h2>"
        
        if data.trades.empty or 'strategy' not in data.trades.columns:
            html += "<p>No strategy data available</p>"
            return html
        
        # Group by strategy
        strategy_perf = data.trades.groupby('strategy').agg({
            'pnl': ['sum', 'count', 'mean'],
        })
        strategy_perf.columns = ['total_pnl', 'trades', 'avg_pnl']
        strategy_perf = strategy_perf.sort_values('total_pnl', ascending=False)
        
        html += "<table>"
        html += "<tr><th>Strategy</th><th>Trades</th><th>Total P&L</th><th>Avg P&L</th></tr>"
        
        for strategy, row in strategy_perf.iterrows():
            pnl_class = 'positive' if row['total_pnl'] >= 0 else 'negative'
            html += f"""
            <tr>
                <td>{strategy}</td>
                <td>{int(row['trades'])}</td>
                <td class="{pnl_class}">${row['total_pnl']:+,.2f}</td>
                <td class="{pnl_class}">${row['avg_pnl']:+,.2f}</td>
            </tr>
            """
        
        html += "</table>"
        
        return html
    
    def _create_risk_analysis_section(self, data: ReportData) -> str:
        """Create risk analysis section."""
        html = "<h2>Risk Analysis</h2>"
        
        metrics = data.metrics
        
        html += "<table>"
        html += "<tr><th>Metric</th><th>Value</th></tr>"
        
        risk_metrics = [
            ("Max Drawdown", f"{metrics.get('max_drawdown', 0)*100:.2f}%"),
            ("Current Drawdown", f"{metrics.get('current_drawdown', 0)*100:.2f}%"),
            ("VaR (95%)", f"${metrics.get('var_95', 0):,.2f}"),
            ("CVaR (95%)", f"${metrics.get('cvar_95', 0):,.2f}"),
            ("Max Consecutive Losses", f"{metrics.get('max_consecutive_losses', 0)}"),
            ("Downside Deviation", f"{metrics.get('downside_deviation', 0):.4f}"),
        ]
        
        for label, value in risk_metrics:
            html += f"<tr><td>{label}</td><td>{value}</td></tr>"
        
        html += "</table>"
        
        return html
    
    def _create_trade_detail_section(self, trade: pd.Series) -> str:
        """Create individual trade detail section."""
        pnl = trade.get('pnl', 0)
        pnl_class = 'positive' if pnl >= 0 else 'negative'
        
        html = f"""
        <div style="border: 1px solid #ddd; padding: 15px; margin: 20px 0; border-radius: 5px;">
            <h3>{trade.get('pair', '')} - {trade.get('side', '').upper()}</h3>
            <p><strong>Entry:</strong> {trade.get('entry_time', '')} @ {trade.get('entry_price', 0):.5f}</p>
            <p><strong>Exit:</strong> {trade.get('exit_time', '')} @ {trade.get('exit_price', 0):.5f}</p>
            <p><strong>P&L:</strong> <span class="{pnl_class}">${pnl:+,.2f}</span></p>
            <p><strong>Hold Time:</strong> {trade.get('hold_time_hours', 0):.1f} hours</p>
            <p><strong>Strategy:</strong> {trade.get('strategy', '')}</p>
        </div>
        """
        
        return html
    
    def _create_strategy_metrics_section(self, trades: pd.DataFrame) -> str:
        """Create strategy-specific metrics."""
        if trades.empty:
            return "<p>No trades for this strategy</p>"
        
        winning = trades[trades['pnl'] > 0]
        losing = trades[trades['pnl'] < 0]
        
        metrics = {
            'total_trades': len(trades),
            'winning_trades': len(winning),
            'losing_trades': len(losing),
            'win_rate': len(winning) / len(trades) if len(trades) > 0 else 0,
            'total_pnl': trades['pnl'].sum(),
            'avg_win': winning['pnl'].mean() if len(winning) > 0 else 0,
            'avg_loss': losing['pnl'].mean() if len(losing) > 0 else 0,
        }
        
        html = "<table>"
        html += "<tr><th>Metric</th><th>Value</th></tr>"
        html += f"<tr><td>Total Trades</td><td>{metrics['total_trades']}</td></tr>"
        html += f"<tr><td>Win Rate</td><td>{metrics['win_rate']*100:.1f}%</td></tr>"
        html += f"<tr><td>Total P&L</td><td>${metrics['total_pnl']:+,.2f}</td></tr>"
        html += f"<tr><td>Average Win</td><td>${metrics['avg_win']:+,.2f}</td></tr>"
        html += f"<tr><td>Average Loss</td><td>${metrics['avg_loss']:+,.2f}</td></tr>"
        html += "</table>"
        
        return html
    
    def _create_trade_distribution_section(self, trades: pd.DataFrame) -> str:
        """Create trade distribution analysis."""
        html = "<h3>Trade Distribution</h3>"
        
        if trades.empty:
            return html + "<p>No trades available</p>"
        
        # Hour of day distribution
        if 'exit_time' in trades.columns:
            trades['hour'] = pd.to_datetime(trades['exit_time']).dt.hour
            hourly = trades.groupby('hour')['pnl'].agg(['count', 'sum'])
            
            html += "<h4>Trades by Hour</h4>"
            html += "<table>"
            html += "<tr><th>Hour</th><th>Trades</th><th>P&L</th></tr>"
            
            for hour, row in hourly.iterrows():
                pnl_class = 'positive' if row['sum'] >= 0 else 'negative'
                html += f"""
                <tr>
                    <td>{hour:02d}:00</td>
                    <td>{int(row['count'])}</td>
                    <td class="{pnl_class}">${row['sum']:+,.2f}</td>
                </tr>
                """
            
            html += "</table>"
        
        return html
    
    def _create_drawdown_analysis_section(self, data: ReportData) -> str:
        """Create drawdown analysis section."""
        html = "<h3>Drawdown Analysis</h3>"
        
        # Calculate drawdown from equity curve
        if not data.equity_curve.empty:
            running_max = data.equity_curve.cummax()
            drawdown = (data.equity_curve - running_max) / running_max
            
            max_dd = drawdown.min()
            current_dd = drawdown.iloc[-1]
            
            html += f"<p><strong>Maximum Drawdown:</strong> {max_dd*100:.2f}%</p>"
            html += f"<p><strong>Current Drawdown:</strong> {current_dd*100:.2f}%</p>"
        
        return html
    
    def _create_risk_metrics_section(self, data: ReportData) -> str:
        """Create risk metrics section."""
        metrics = data.metrics
        
        html = "<h3>Risk Metrics</h3>"
        html += "<table>"
        html += "<tr><th>Metric</th><th>Value</th></tr>"
        html += f"<tr><td>Sharpe Ratio</td><td>{metrics.get('sharpe_ratio', 0):.2f}</td></tr>"
        html += f"<tr><td>Sortino Ratio</td><td>{metrics.get('sortino_ratio', 0):.2f}</td></tr>"
        html += f"<tr><td>Calmar Ratio</td><td>{metrics.get('calmar_ratio', 0):.2f}</td></tr>"
        html += "</table>"
        
        return html
    
    def _create_var_analysis_section(self, data: ReportData) -> str:
        """Create VaR analysis section."""
        html = "<h3>Value at Risk (VaR)</h3>"
        
        if data.trades.empty:
            return html + "<p>Insufficient data</p>"
        
        # Calculate VaR from returns
        returns = data.trades['pnl']
        var_95 = returns.quantile(0.05)
        var_99 = returns.quantile(0.01)
        
        html += f"<p><strong>VaR (95%):</strong> ${var_95:,.2f}</p>"
        html += f"<p><strong>VaR (99%):</strong> ${var_99:,.2f}</p>"
        
        return html
    
    def _create_correlation_section(self, data: ReportData) -> str:
        """Create correlation analysis section."""
        html = "<h3>Correlation Analysis</h3>"
        html += "<p>Correlation analysis requires multiple concurrent positions</p>"
        
        return html
    
    def save_report(self, html: str, filename: str):
        """
        Save HTML report to file.
        
        Args:
            html: HTML report string
            filename: Output filename
        """
        import os
        os.makedirs(self.output_dir, exist_ok=True)
        
        filepath = os.path.join(self.output_dir, filename)
        
        with open(filepath, 'w') as f:
            f.write(html)
        
        logger.info(f"Report saved to {filepath}")
        
        return filepath
