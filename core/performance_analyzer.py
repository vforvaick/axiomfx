"""
Performance Analyzer for Deep Dive Analysis.

Analyzes strategy performance across multiple dimensions:
- Trade-by-trade analysis
- Time-of-day patterns
- Day-of-week patterns
- Session performance
- Pair-specific analysis
- Regime-specific analysis
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import warnings

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import time

warnings.filterwarnings('ignore')


@dataclass
class PerformanceReport:
    """
    Comprehensive performance analysis report.
    
    Attributes:
        trade_analysis: Trade-by-trade statistics
        time_analysis: Time-based performance patterns
        pair_analysis: Pair-specific performance
        pattern_analysis: Win/loss streak patterns
        slippage_analysis: Slippage and spread impact
    """
    trade_analysis: Dict
    time_analysis: Dict
    pair_analysis: Dict
    pattern_analysis: Dict
    slippage_analysis: Dict


class PerformanceAnalyzer:
    """
    Deep performance analysis engine.
    
    Provides detailed insights into strategy performance
    across various dimensions to identify strengths and weaknesses.
    """
    
    def __init__(self):
        """Initialize performance analyzer."""
        pass
    
    def analyze(
        self,
        trades: pd.DataFrame,
        equity_curve: pd.Series,
        **kwargs
    ) -> PerformanceReport:
        """
        Run comprehensive performance analysis.
        
        Args:
            trades: DataFrame of all trades
            equity_curve: Equity curve series
            **kwargs: Additional parameters
            
        Returns:
            PerformanceReport with detailed analysis
        """
        if len(trades) == 0:
            print("Warning: No trades to analyze")
            return self._empty_report()
        
        print("Running performance analysis...")
        
        # Convert timestamps if needed
        if 'entry_time' in trades.columns:
            trades['entry_time'] = pd.to_datetime(trades['entry_time'])
        if 'exit_time' in trades.columns:
            trades['exit_time'] = pd.to_datetime(trades['exit_time'])
        
        # Trade-by-trade analysis
        print("  Analyzing trades...")
        trade_analysis = self._analyze_trades(trades)
        
        # Time-based analysis
        print("  Analyzing time patterns...")
        time_analysis = self._analyze_time_patterns(trades)
        
        # Pair analysis
        print("  Analyzing pair performance...")
        pair_analysis = self._analyze_pairs(trades)
        
        # Pattern analysis
        print("  Analyzing win/loss patterns...")
        pattern_analysis = self._analyze_patterns(trades)
        
        # Slippage analysis
        print("  Analyzing slippage impact...")
        slippage_analysis = self._analyze_slippage(trades)
        
        print("Analysis complete!")
        
        return PerformanceReport(
            trade_analysis=trade_analysis,
            time_analysis=time_analysis,
            pair_analysis=pair_analysis,
            pattern_analysis=pattern_analysis,
            slippage_analysis=slippage_analysis
        )
    
    def _analyze_trades(self, trades: pd.DataFrame) -> Dict:
        """Analyze individual trades."""
        winning_trades = trades[trades['pnl'] > 0]
        losing_trades = trades[trades['pnl'] <= 0]
        
        # Calculate durations
        if 'entry_time' in trades.columns and 'exit_time' in trades.columns:
            durations = (trades['exit_time'] - trades['entry_time']).dt.total_seconds() / 3600
            trades['duration_hours'] = durations
            
            avg_duration = durations.mean()
            avg_win_duration = durations[trades['pnl'] > 0].mean() if len(winning_trades) > 0 else 0
            avg_loss_duration = durations[trades['pnl'] <= 0].mean() if len(losing_trades) > 0 else 0
        else:
            avg_duration = 0
            avg_win_duration = 0
            avg_loss_duration = 0
        
        # Calculate R-multiples if available
        if 'return' in trades.columns:
            r_multiples = trades['return'].values
        else:
            r_multiples = []
        
        analysis = {
            'total_trades': len(trades),
            'winning_trades': len(winning_trades),
            'losing_trades': len(losing_trades),
            'win_rate': len(winning_trades) / len(trades) if len(trades) > 0 else 0,
            
            # P&L statistics
            'total_pnl': trades['pnl'].sum(),
            'avg_pnl': trades['pnl'].mean(),
            'median_pnl': trades['pnl'].median(),
            'std_pnl': trades['pnl'].std(),
            
            # Win statistics
            'avg_win': winning_trades['pnl'].mean() if len(winning_trades) > 0 else 0,
            'median_win': winning_trades['pnl'].median() if len(winning_trades) > 0 else 0,
            'largest_win': winning_trades['pnl'].max() if len(winning_trades) > 0 else 0,
            'smallest_win': winning_trades['pnl'].min() if len(winning_trades) > 0 else 0,
            
            # Loss statistics
            'avg_loss': losing_trades['pnl'].mean() if len(losing_trades) > 0 else 0,
            'median_loss': losing_trades['pnl'].median() if len(losing_trades) > 0 else 0,
            'largest_loss': losing_trades['pnl'].min() if len(losing_trades) > 0 else 0,
            'smallest_loss': losing_trades['pnl'].max() if len(losing_trades) > 0 else 0,
            
            # Profit factor
            'total_wins': winning_trades['pnl'].sum() if len(winning_trades) > 0 else 0,
            'total_losses': abs(losing_trades['pnl'].sum()) if len(losing_trades) > 0 else 0,
            'profit_factor': (winning_trades['pnl'].sum() / abs(losing_trades['pnl'].sum()) 
                            if len(losing_trades) > 0 and losing_trades['pnl'].sum() != 0 else 0),
            
            # Expectancy
            'expectancy': trades['pnl'].mean(),
            
            # Duration statistics
            'avg_duration_hours': avg_duration,
            'avg_win_duration_hours': avg_win_duration,
            'avg_loss_duration_hours': avg_loss_duration,
            
            # R-multiples
            'r_multiples': r_multiples
        }
        
        return analysis
    
    def _analyze_time_patterns(self, trades: pd.DataFrame) -> Dict:
        """Analyze time-based performance patterns."""
        if 'entry_time' not in trades.columns:
            return {}
        
        # Add time features
        trades['hour'] = trades['entry_time'].dt.hour
        trades['day_of_week'] = trades['entry_time'].dt.dayofweek  # Monday=0
        trades['month'] = trades['entry_time'].dt.month
        
        # Hour-of-day analysis
        hour_stats = trades.groupby('hour').agg({
            'pnl': ['count', 'sum', 'mean'],
        }).round(2)
        
        # Day-of-week analysis
        day_stats = trades.groupby('day_of_week').agg({
            'pnl': ['count', 'sum', 'mean'],
        }).round(2)
        
        # Define trading sessions
        # Asian: 00:00-08:00 UTC
        # London: 08:00-16:00 UTC
        # NY: 13:00-21:00 UTC
        
        def get_session(hour):
            if 0 <= hour < 8:
                return 'Asian'
            elif 8 <= hour < 13:
                return 'London'
            elif 13 <= hour < 21:
                return 'NY/London Overlap' if hour < 16 else 'NY'
            else:
                return 'Off-hours'
        
        trades['session'] = trades['hour'].apply(get_session)
        
        # Session analysis
        session_stats = trades.groupby('session').agg({
            'pnl': ['count', 'sum', 'mean'],
        }).round(2)
        
        # Best/worst times
        hour_performance = trades.groupby('hour')['pnl'].sum()
        best_hour = hour_performance.idxmax() if len(hour_performance) > 0 else None
        worst_hour = hour_performance.idxmin() if len(hour_performance) > 0 else None
        
        day_performance = trades.groupby('day_of_week')['pnl'].sum()
        best_day = day_performance.idxmax() if len(day_performance) > 0 else None
        worst_day = day_performance.idxmin() if len(day_performance) > 0 else None
        
        day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        
        return {
            'hour_stats': hour_stats,
            'day_stats': day_stats,
            'session_stats': session_stats,
            'best_hour': best_hour,
            'worst_hour': worst_hour,
            'best_day': day_names[best_day] if best_day is not None else None,
            'worst_day': day_names[worst_day] if worst_day is not None else None,
        }
    
    def _analyze_pairs(self, trades: pd.DataFrame) -> Dict:
        """Analyze pair-specific performance."""
        if 'pair' not in trades.columns:
            return {}
        
        # Aggregate by pair
        pair_stats = trades.groupby('pair').agg({
            'pnl': ['count', 'sum', 'mean', 'std'],
        }).round(2)
        
        # Win rate by pair
        win_rates = {}
        for pair in trades['pair'].unique():
            pair_trades = trades[trades['pair'] == pair]
            wins = len(pair_trades[pair_trades['pnl'] > 0])
            win_rates[pair] = wins / len(pair_trades) if len(pair_trades) > 0 else 0
        
        # Best/worst pairs
        pair_pnl = trades.groupby('pair')['pnl'].sum().sort_values(ascending=False)
        best_pair = pair_pnl.idxmax() if len(pair_pnl) > 0 else None
        worst_pair = pair_pnl.idxmin() if len(pair_pnl) > 0 else None
        
        return {
            'pair_stats': pair_stats,
            'win_rates': win_rates,
            'pair_pnl': pair_pnl,
            'best_pair': best_pair,
            'worst_pair': worst_pair,
        }
    
    def _analyze_patterns(self, trades: pd.DataFrame) -> Dict:
        """Analyze win/loss streak patterns."""
        # Calculate streaks
        trades = trades.sort_values('entry_time') if 'entry_time' in trades.columns else trades
        trades['is_win'] = trades['pnl'] > 0
        
        # Find streak lengths
        streaks = []
        current_streak = 0
        current_type = None
        
        for is_win in trades['is_win']:
            if current_type is None:
                current_type = is_win
                current_streak = 1
            elif current_type == is_win:
                current_streak += 1
            else:
                streaks.append({
                    'type': 'win' if current_type else 'loss',
                    'length': current_streak
                })
                current_type = is_win
                current_streak = 1
        
        # Add final streak
        if current_type is not None:
            streaks.append({
                'type': 'win' if current_type else 'loss',
                'length': current_streak
            })
        
        streaks_df = pd.DataFrame(streaks)
        
        if len(streaks_df) == 0:
            return {
                'max_win_streak': 0,
                'max_loss_streak': 0,
                'avg_win_streak': 0,
                'avg_loss_streak': 0,
            }
        
        win_streaks = streaks_df[streaks_df['type'] == 'win']['length']
        loss_streaks = streaks_df[streaks_df['type'] == 'loss']['length']
        
        # Consecutive performance
        trades['cumulative_pnl'] = trades['pnl'].cumsum()
        
        # Identify drawdown periods
        trades['peak'] = trades['cumulative_pnl'].expanding().max()
        trades['drawdown'] = trades['cumulative_pnl'] - trades['peak']
        
        return {
            'max_win_streak': win_streaks.max() if len(win_streaks) > 0 else 0,
            'max_loss_streak': loss_streaks.max() if len(loss_streaks) > 0 else 0,
            'avg_win_streak': win_streaks.mean() if len(win_streaks) > 0 else 0,
            'avg_loss_streak': loss_streaks.mean() if len(loss_streaks) > 0 else 0,
            'streaks': streaks_df,
        }
    
    def _analyze_slippage(self, trades: pd.DataFrame) -> Dict:
        """Analyze slippage and spread impact."""
        # This would require actual vs expected prices
        # For now, provide template
        
        analysis = {
            'avg_slippage_pips': 0.0,
            'total_slippage_cost': 0.0,
            'slippage_impact_on_returns': 0.0,
        }
        
        # If we have actual slippage data, calculate it
        if 'slippage' in trades.columns:
            analysis['avg_slippage_pips'] = trades['slippage'].mean()
            analysis['total_slippage_cost'] = trades['slippage'].sum()
        
        return analysis
    
    def _empty_report(self) -> PerformanceReport:
        """Return empty report."""
        return PerformanceReport(
            trade_analysis={},
            time_analysis={},
            pair_analysis={},
            pattern_analysis={},
            slippage_analysis={}
        )
    
    def plot_trade_distribution(
        self,
        trades: pd.DataFrame,
        save_path: Optional[str] = None
    ) -> None:
        """Plot distribution of trade returns."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        
        # P&L histogram
        ax1.hist(trades['pnl'], bins=50, color='steelblue', 
                edgecolor='black', alpha=0.7)
        ax1.axvline(0, color='red', linestyle='--', linewidth=2)
        ax1.axvline(trades['pnl'].mean(), color='green', 
                   linestyle='--', linewidth=2, label=f"Mean: ${trades['pnl'].mean():.2f}")
        ax1.set_xlabel('P&L ($)', fontsize=12)
        ax1.set_ylabel('Frequency', fontsize=12)
        ax1.set_title('Trade P&L Distribution', fontsize=12, fontweight='bold')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # Returns histogram
        if 'return' in trades.columns:
            ax2.hist(trades['return'], bins=50, color='coral', 
                    edgecolor='black', alpha=0.7)
            ax2.axvline(0, color='red', linestyle='--', linewidth=2)
            ax2.axvline(trades['return'].mean(), color='green', 
                       linestyle='--', linewidth=2, label=f"Mean: {trades['return'].mean():.2%}")
            ax2.set_xlabel('Return (%)', fontsize=12)
            ax2.set_ylabel('Frequency', fontsize=12)
            ax2.set_title('Trade Returns Distribution', fontsize=12, fontweight='bold')
            ax2.legend()
            ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_time_analysis(
        self,
        trades: pd.DataFrame,
        save_path: Optional[str] = None
    ) -> None:
        """Plot time-based performance analysis."""
        if 'entry_time' not in trades.columns:
            return
        
        trades['hour'] = trades['entry_time'].dt.hour
        trades['day_of_week'] = trades['entry_time'].dt.dayofweek
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        
        # Hour of day
        hour_pnl = trades.groupby('hour')['pnl'].sum()
        ax1.bar(hour_pnl.index, hour_pnl.values, color='steelblue', alpha=0.7)
        ax1.axhline(0, color='red', linestyle='--', linewidth=1)
        ax1.set_xlabel('Hour of Day (UTC)', fontsize=12)
        ax1.set_ylabel('Total P&L ($)', fontsize=12)
        ax1.set_title('Performance by Hour', fontsize=12, fontweight='bold')
        ax1.grid(True, alpha=0.3)
        
        # Day of week
        day_pnl = trades.groupby('day_of_week')['pnl'].sum()
        day_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        ax2.bar(range(len(day_pnl)), day_pnl.values, color='coral', alpha=0.7)
        ax2.set_xticks(range(len(day_pnl)))
        ax2.set_xticklabels([day_names[int(i)] for i in day_pnl.index])
        ax2.axhline(0, color='red', linestyle='--', linewidth=1)
        ax2.set_xlabel('Day of Week', fontsize=12)
        ax2.set_ylabel('Total P&L ($)', fontsize=12)
        ax2.set_title('Performance by Day', fontsize=12, fontweight='bold')
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_pair_analysis(
        self,
        trades: pd.DataFrame,
        save_path: Optional[str] = None
    ) -> None:
        """Plot pair-specific performance."""
        if 'pair' not in trades.columns:
            return
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        
        # P&L by pair
        pair_pnl = trades.groupby('pair')['pnl'].sum().sort_values()
        colors = ['green' if x > 0 else 'red' for x in pair_pnl.values]
        ax1.barh(range(len(pair_pnl)), pair_pnl.values, color=colors, alpha=0.7)
        ax1.set_yticks(range(len(pair_pnl)))
        ax1.set_yticklabels(pair_pnl.index)
        ax1.axvline(0, color='black', linestyle='--', linewidth=1)
        ax1.set_xlabel('Total P&L ($)', fontsize=12)
        ax1.set_title('P&L by Pair', fontsize=12, fontweight='bold')
        ax1.grid(True, alpha=0.3)
        
        # Win rate by pair
        win_rates = {}
        for pair in trades['pair'].unique():
            pair_trades = trades[trades['pair'] == pair]
            wins = len(pair_trades[pair_trades['pnl'] > 0])
            win_rates[pair] = wins / len(pair_trades) if len(pair_trades) > 0 else 0
        
        pairs = list(win_rates.keys())
        rates = list(win_rates.values())
        
        ax2.barh(range(len(pairs)), rates, color='steelblue', alpha=0.7)
        ax2.set_yticks(range(len(pairs)))
        ax2.set_yticklabels(pairs)
        ax2.axvline(0.5, color='red', linestyle='--', linewidth=1, label='50%')
        ax2.set_xlabel('Win Rate', fontsize=12)
        ax2.set_title('Win Rate by Pair', fontsize=12, fontweight='bold')
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def generate_report(
        self,
        report: PerformanceReport,
        output_path: Optional[str] = None
    ) -> str:
        """Generate text report from analysis."""
        lines = [
            "=" * 80,
            "PERFORMANCE ANALYSIS REPORT",
            "=" * 80,
            "",
            "TRADE ANALYSIS",
            "-" * 80,
        ]
        
        # Trade statistics
        ta = report.trade_analysis
        if ta:
            lines.extend([
                f"Total Trades: {ta.get('total_trades', 0)}",
                f"Winning Trades: {ta.get('winning_trades', 0)} ({ta.get('win_rate', 0):.2%})",
                f"Losing Trades: {ta.get('losing_trades', 0)}",
                "",
                f"Total P&L: ${ta.get('total_pnl', 0):,.2f}",
                f"Average P&L: ${ta.get('avg_pnl', 0):.2f}",
                f"Profit Factor: {ta.get('profit_factor', 0):.2f}",
                f"Expectancy: ${ta.get('expectancy', 0):.2f}",
                "",
                f"Average Win: ${ta.get('avg_win', 0):.2f}",
                f"Average Loss: ${ta.get('avg_loss', 0):.2f}",
                f"Largest Win: ${ta.get('largest_win', 0):.2f}",
                f"Largest Loss: ${ta.get('largest_loss', 0):.2f}",
                "",
            ])
        
        # Time analysis
        tim = report.time_analysis
        if tim:
            lines.extend([
                "TIME ANALYSIS",
                "-" * 80,
                f"Best Hour: {tim.get('best_hour', 'N/A')}:00 UTC",
                f"Worst Hour: {tim.get('worst_hour', 'N/A')}:00 UTC",
                f"Best Day: {tim.get('best_day', 'N/A')}",
                f"Worst Day: {tim.get('worst_day', 'N/A')}",
                "",
            ])
        
        # Pair analysis
        pa = report.pair_analysis
        if pa:
            lines.extend([
                "PAIR ANALYSIS",
                "-" * 80,
                f"Best Pair: {pa.get('best_pair', 'N/A')}",
                f"Worst Pair: {pa.get('worst_pair', 'N/A')}",
                "",
            ])
        
        # Pattern analysis
        pat = report.pattern_analysis
        if pat:
            lines.extend([
                "STREAK ANALYSIS",
                "-" * 80,
                f"Max Win Streak: {pat.get('max_win_streak', 0)} trades",
                f"Max Loss Streak: {pat.get('max_loss_streak', 0)} trades",
                f"Average Win Streak: {pat.get('avg_win_streak', 0):.1f} trades",
                f"Average Loss Streak: {pat.get('avg_loss_streak', 0):.1f} trades",
                "",
            ])
        
        lines.append("=" * 80)
        
        report_text = "\n".join(lines)
        
        if output_path:
            with open(output_path, 'w') as f:
                f.write(report_text)
        
        return report_text
