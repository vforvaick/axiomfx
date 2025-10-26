"""
Stress Testing Framework.

Tests strategy performance during historical crisis events and extreme scenarios.

Crisis events include:
- 2015 Swiss Franc event
- 2016 Brexit vote
- 2020 COVID crash
- 2022 USD surge
- Flash crashes
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import warnings

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

from core.backtester import Backtester, BacktestResult

warnings.filterwarnings('ignore')


# Define historical crisis periods
CRISIS_EVENTS = {
    'swiss_franc_2015': {
        'name': 'Swiss Franc Unpegging',
        'start': '2015-01-15',
        'end': '2015-01-20',
        'pairs': ['EUR/CHF', 'USD/CHF', 'EUR/USD'],
        'description': 'SNB removed EUR/CHF floor causing 30% move in minutes'
    },
    'brexit_2016': {
        'name': 'Brexit Vote',
        'start': '2016-06-23',
        'end': '2016-06-27',
        'pairs': ['GBP/USD', 'EUR/GBP', 'GBP/JPY'],
        'description': 'UK voted to leave EU, GBP crashed 10%'
    },
    'covid_crash_2020': {
        'name': 'COVID-19 Crash',
        'start': '2020-03-09',
        'end': '2020-03-23',
        'pairs': ['EUR/USD', 'USD/JPY', 'GBP/USD', 'AUD/USD'],
        'description': 'Pandemic-driven market crash, extreme volatility'
    },
    'usd_surge_2022': {
        'name': 'USD Surge 2022',
        'start': '2022-03-01',
        'end': '2022-11-01',
        'pairs': ['EUR/USD', 'GBP/USD', 'USD/JPY'],
        'description': 'Fed rate hikes, USD strength to 20-year highs'
    },
    'flash_crash_2016': {
        'name': 'Sterling Flash Crash',
        'start': '2016-10-06',
        'end': '2016-10-07',
        'pairs': ['GBP/USD', 'GBP/JPY'],
        'description': 'GBP dropped 6% in minutes during Asian session'
    },
    'turkey_lira_2018': {
        'name': 'Turkish Lira Crisis',
        'start': '2018-08-10',
        'end': '2018-08-13',
        'pairs': ['USD/TRY'],
        'description': 'Lira crashed 20% in days on US sanctions'
    }
}


@dataclass
class StressTestResult:
    """
    Results from stress testing.
    
    Attributes:
        event_name: Name of crisis event
        event_period: Start and end dates
        baseline_performance: Normal period performance
        stress_performance: Crisis period performance
        impact_metrics: Impact comparison metrics
        survival: Whether strategy survived the event
    """
    event_name: str
    event_period: Tuple[datetime, datetime]
    baseline_performance: Dict
    stress_performance: Dict
    impact_metrics: Dict
    survival: bool
    
    def summary(self) -> str:
        """Generate summary report."""
        lines = [
            "=" * 60,
            f"STRESS TEST: {self.event_name}",
            "=" * 60,
            f"Period: {self.event_period[0].date()} to {self.event_period[1].date()}",
            f"Survived: {'YES' if self.survival else 'NO'}",
            "",
            "Baseline vs Stress Performance:",
            f"  Return: {self.baseline_performance.get('total_return', 0):.2%} → {self.stress_performance.get('total_return', 0):.2%}",
            f"  Sharpe: {self.baseline_performance.get('sharpe_ratio', 0):.2f} → {self.stress_performance.get('sharpe_ratio', 0):.2f}",
            f"  Max DD: {self.baseline_performance.get('max_drawdown', 0):.2%} → {self.stress_performance.get('max_drawdown', 0):.2%}",
            "",
            "Impact Metrics:",
            f"  Return Degradation: {self.impact_metrics.get('return_degradation', 0):.2%}",
            f"  Volatility Increase: {self.impact_metrics.get('volatility_increase', 0):.2f}x",
            f"  Max DD Increase: {self.impact_metrics.get('dd_increase', 0):.2f}x",
            "",
            "=" * 60
        ]
        
        return "\n".join(lines)


@dataclass
class StressTestReport:
    """
    Comprehensive stress test report.
    
    Attributes:
        results: List of stress test results for each event
        aggregate_metrics: Aggregate stress test metrics
        worst_event: Name of worst performing event
        recommendations: Risk management recommendations
    """
    results: List[StressTestResult]
    aggregate_metrics: Dict = field(default_factory=dict)
    worst_event: Optional[str] = None
    recommendations: List[str] = field(default_factory=list)


class StressTester:
    """
    Stress testing framework for strategy robustness.
    
    Tests strategy performance during:
    1. Historical crisis events
    2. Extreme volatility scenarios
    3. Liquidity stress (wide spreads)
    4. Gap risk scenarios
    """
    
    def __init__(
        self,
        backtester: Backtester,
        survival_threshold: float = -0.20  # -20% max loss
    ):
        """
        Initialize stress tester.
        
        Args:
            backtester: Backtester instance
            survival_threshold: Maximum acceptable loss threshold
        """
        self.backtester = backtester
        self.survival_threshold = survival_threshold
    
    def run_stress_tests(
        self,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        events: Optional[List[str]] = None,
        **kwargs
    ) -> StressTestReport:
        """
        Run stress tests on historical crisis events.
        
        Args:
            strategy: Strategy instance to test
            ohlcv_data: OHLCV data by pair
            pairs: List of pairs to test
            events: List of event names (default: all)
            **kwargs: Additional parameters
            
        Returns:
            StressTestReport with detailed results
        """
        print("Starting stress tests...")
        
        # Select events to test
        if events is None:
            events = list(CRISIS_EVENTS.keys())
        
        results = []
        
        for event_name in events:
            if event_name not in CRISIS_EVENTS:
                print(f"Warning: Unknown event '{event_name}', skipping...")
                continue
            
            event_info = CRISIS_EVENTS[event_name]
            print(f"\nTesting: {event_info['name']}")
            print(f"  Period: {event_info['start']} to {event_info['end']}")
            
            # Run stress test for this event
            result = self._test_event(
                event_name, event_info, strategy, 
                ohlcv_data, pairs, **kwargs
            )
            
            results.append(result)
            
            # Print quick summary
            print(f"  Survived: {'YES' if result.survival else 'NO'}")
            print(f"  Stress Return: {result.stress_performance.get('total_return', 0):.2%}")
            print(f"  Max DD: {result.stress_performance.get('max_drawdown', 0):.2%}")
        
        # Calculate aggregate metrics
        aggregate_metrics = self._calculate_aggregate_metrics(results)
        
        # Find worst event
        worst_event = self._find_worst_event(results)
        
        # Generate recommendations
        recommendations = self._generate_recommendations(results, aggregate_metrics)
        
        print("\n" + "="*60)
        print("Stress Testing Complete!")
        print(f"Events Tested: {len(results)}")
        print(f"Survival Rate: {aggregate_metrics.get('survival_rate', 0):.0%}")
        print(f"Worst Event: {worst_event}")
        print("="*60)
        
        return StressTestReport(
            results=results,
            aggregate_metrics=aggregate_metrics,
            worst_event=worst_event,
            recommendations=recommendations
        )
    
    def _test_event(
        self,
        event_name: str,
        event_info: Dict,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        **kwargs
    ) -> StressTestResult:
        """Test strategy on a single crisis event."""
        # Parse dates
        stress_start = pd.to_datetime(event_info['start'])
        stress_end = pd.to_datetime(event_info['end'])
        
        # Define baseline period (before crisis, same duration)
        duration = (stress_end - stress_start).days
        baseline_end = stress_start - pd.Timedelta(days=1)
        baseline_start = baseline_end - pd.Timedelta(days=duration)
        
        # Test on baseline period
        baseline_data = self._filter_data(ohlcv_data, baseline_start, baseline_end)
        baseline_result = self.backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=baseline_data,
            pairs=pairs
        )
        
        # Test on stress period
        stress_data = self._filter_data(ohlcv_data, stress_start, stress_end)
        stress_result = self.backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=stress_data,
            pairs=pairs
        )
        
        # Calculate impact metrics
        impact_metrics = self._calculate_impact(
            baseline_result.metrics,
            stress_result.metrics
        )
        
        # Check survival
        max_loss = stress_result.metrics.get('max_drawdown', 0)
        survival = max_loss > self.survival_threshold
        
        return StressTestResult(
            event_name=event_info['name'],
            event_period=(stress_start, stress_end),
            baseline_performance=baseline_result.metrics,
            stress_performance=stress_result.metrics,
            impact_metrics=impact_metrics,
            survival=survival
        )
    
    def test_volatility_stress(
        self,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        volatility_multipliers: List[float] = [1.5, 2.0, 3.0],
        **kwargs
    ) -> Dict:
        """
        Test strategy under increased volatility scenarios.
        
        Args:
            strategy: Strategy instance
            ohlcv_data: OHLCV data
            pairs: List of pairs
            volatility_multipliers: List of volatility multipliers to test
            
        Returns:
            Dictionary with results for each multiplier
        """
        print("\nTesting volatility stress scenarios...")
        
        results = {}
        
        for multiplier in volatility_multipliers:
            print(f"\nTesting {multiplier}x volatility...")
            
            # Amplify volatility
            stressed_data = self._amplify_volatility(ohlcv_data, multiplier)
            
            # Run backtest
            result = self.backtester.run_backtest(
                strategy=strategy,
                ohlcv_data=stressed_data,
                pairs=pairs
            )
            
            results[f"{multiplier}x"] = result.metrics
            
            print(f"  Sharpe: {result.metrics.get('sharpe_ratio', 0):.2f}")
            print(f"  Max DD: {result.metrics.get('max_drawdown', 0):.2%}")
        
        return results
    
    def test_spread_stress(
        self,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        spread_multipliers: List[float] = [2.0, 3.0, 5.0],
        **kwargs
    ) -> Dict:
        """
        Test strategy under widened spread scenarios.
        
        Simulates liquidity stress with wider bid-ask spreads.
        """
        print("\nTesting spread stress scenarios...")
        
        # Note: This would require modifying the backtester to accept
        # dynamic spread values. For now, return template
        
        results = {}
        
        for multiplier in spread_multipliers:
            print(f"\nTesting {multiplier}x spread...")
            
            # In production, modify backtester's slippage model
            # For now, adjust commission as proxy
            original_commission = self.backtester.commission_amount
            self.backtester.commission_amount = original_commission * multiplier
            
            result = self.backtester.run_backtest(
                strategy=strategy,
                ohlcv_data=ohlcv_data,
                pairs=pairs
            )
            
            results[f"{multiplier}x"] = result.metrics
            
            # Restore original commission
            self.backtester.commission_amount = original_commission
            
            print(f"  Return: {result.metrics.get('total_return', 0):.2%}")
            print(f"  Profit Factor: {result.metrics.get('profit_factor', 0):.2f}")
        
        return results
    
    def test_gap_scenarios(
        self,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        gap_sizes: List[float] = [0.01, 0.02, 0.05],  # 1%, 2%, 5%
        **kwargs
    ) -> Dict:
        """
        Test strategy under gap risk scenarios.
        
        Simulates weekend gaps and flash crashes.
        """
        print("\nTesting gap risk scenarios...")
        
        results = {}
        
        for gap_size in gap_sizes:
            print(f"\nTesting {gap_size:.1%} gaps...")
            
            # Insert random gaps into data
            gapped_data = self._insert_gaps(ohlcv_data, gap_size, frequency=0.05)
            
            result = self.backtester.run_backtest(
                strategy=strategy,
                ohlcv_data=gapped_data,
                pairs=pairs
            )
            
            results[f"{gap_size:.1%}_gaps"] = result.metrics
            
            print(f"  Max DD: {result.metrics.get('max_drawdown', 0):.2%}")
            print(f"  Win Rate: {result.metrics.get('win_rate', 0):.2%}")
        
        return results
    
    def _filter_data(
        self,
        ohlcv_data: Dict[str, pd.DataFrame],
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, pd.DataFrame]:
        """Filter OHLCV data by date range."""
        filtered_data = {}
        
        for pair, df in ohlcv_data.items():
            filtered = df[(df.index >= start_date) & (df.index <= end_date)].copy()
            if len(filtered) > 0:
                filtered_data[pair] = filtered
        
        return filtered_data
    
    def _calculate_impact(
        self,
        baseline_metrics: Dict,
        stress_metrics: Dict
    ) -> Dict:
        """Calculate impact of stress event."""
        baseline_return = baseline_metrics.get('total_return', 0)
        stress_return = stress_metrics.get('total_return', 0)
        
        baseline_vol = baseline_metrics.get('volatility', 1e-9)
        stress_vol = stress_metrics.get('volatility', 1e-9)
        
        baseline_dd = baseline_metrics.get('max_drawdown', 1e-9)
        stress_dd = stress_metrics.get('max_drawdown', 1e-9)
        
        return {
            'return_degradation': stress_return - baseline_return,
            'volatility_increase': stress_vol / baseline_vol if baseline_vol > 0 else 0,
            'dd_increase': stress_dd / baseline_dd if baseline_dd > 0 else 0,
            'sharpe_degradation': (stress_metrics.get('sharpe_ratio', 0) - 
                                  baseline_metrics.get('sharpe_ratio', 0))
        }
    
    def _calculate_aggregate_metrics(
        self,
        results: List[StressTestResult]
    ) -> Dict:
        """Calculate aggregate stress test metrics."""
        if not results:
            return {}
        
        survival_count = sum(1 for r in results if r.survival)
        
        avg_return_degradation = np.mean([
            r.impact_metrics.get('return_degradation', 0) for r in results
        ])
        
        avg_vol_increase = np.mean([
            r.impact_metrics.get('volatility_increase', 0) for r in results
        ])
        
        avg_dd_increase = np.mean([
            r.impact_metrics.get('dd_increase', 0) for r in results
        ])
        
        return {
            'events_tested': len(results),
            'survival_rate': survival_count / len(results),
            'avg_return_degradation': avg_return_degradation,
            'avg_volatility_increase': avg_vol_increase,
            'avg_dd_increase': avg_dd_increase
        }
    
    def _find_worst_event(self, results: List[StressTestResult]) -> str:
        """Find the worst performing crisis event."""
        if not results:
            return "None"
        
        worst = min(results, key=lambda r: r.stress_performance.get('total_return', 0))
        return worst.event_name
    
    def _generate_recommendations(
        self,
        results: List[StressTestResult],
        aggregate_metrics: Dict
    ) -> List[str]:
        """Generate risk management recommendations."""
        recommendations = []
        
        survival_rate = aggregate_metrics.get('survival_rate', 0)
        if survival_rate < 0.8:
            recommendations.append(
                f"⚠️  Low survival rate ({survival_rate:.0%}). Consider tighter stop losses."
            )
        
        avg_dd_increase = aggregate_metrics.get('avg_dd_increase', 0)
        if avg_dd_increase > 2.0:
            recommendations.append(
                f"⚠️  Drawdowns increase {avg_dd_increase:.1f}x during stress. "
                "Reduce position sizes during high volatility."
            )
        
        avg_vol_increase = aggregate_metrics.get('avg_volatility_increase', 0)
        if avg_vol_increase > 3.0:
            recommendations.append(
                f"⚠️  Volatility increases {avg_vol_increase:.1f}x during stress. "
                "Implement volatility-based position sizing."
            )
        
        # Check individual events
        for result in results:
            if not result.survival:
                recommendations.append(
                    f"❌ Failed to survive {result.event_name}. "
                    "Review strategy logic for extreme moves."
                )
        
        if not recommendations:
            recommendations.append(
                "✅ Strategy shows good resilience to stress events. Continue monitoring."
            )
        
        return recommendations
    
    def _amplify_volatility(
        self,
        ohlcv_data: Dict[str, pd.DataFrame],
        multiplier: float
    ) -> Dict[str, pd.DataFrame]:
        """Amplify volatility in OHLCV data."""
        stressed_data = {}
        
        for pair, df in ohlcv_data.items():
            df_copy = df.copy()
            
            # Calculate returns
            returns = df_copy['close'].pct_change()
            
            # Amplify returns
            amplified_returns = returns * multiplier
            
            # Reconstruct prices
            initial_price = df_copy['close'].iloc[0]
            new_prices = initial_price * (1 + amplified_returns).cumprod()
            
            # Scale OHLC proportionally
            price_ratio = new_prices / df_copy['close']
            
            df_copy['open'] = df_copy['open'] * price_ratio
            df_copy['high'] = df_copy['high'] * price_ratio
            df_copy['low'] = df_copy['low'] * price_ratio
            df_copy['close'] = new_prices
            
            stressed_data[pair] = df_copy
        
        return stressed_data
    
    def _insert_gaps(
        self,
        ohlcv_data: Dict[str, pd.DataFrame],
        gap_size: float,
        frequency: float = 0.05
    ) -> Dict[str, pd.DataFrame]:
        """Insert random gaps into OHLCV data."""
        gapped_data = {}
        
        for pair, df in ohlcv_data.items():
            df_copy = df.copy()
            
            # Randomly select bars to gap
            n_gaps = int(len(df) * frequency)
            gap_indices = np.random.choice(len(df), n_gaps, replace=False)
            
            for idx in gap_indices:
                if idx > 0:
                    # Create gap (up or down randomly)
                    direction = np.random.choice([-1, 1])
                    gap = gap_size * direction
                    
                    # Apply gap to all OHLC
                    df_copy.loc[df_copy.index[idx], 'open'] *= (1 + gap)
                    df_copy.loc[df_copy.index[idx], 'high'] *= (1 + gap)
                    df_copy.loc[df_copy.index[idx], 'low'] *= (1 + gap)
                    df_copy.loc[df_copy.index[idx], 'close'] *= (1 + gap)
            
            gapped_data[pair] = df_copy
        
        return gapped_data
    
    def plot_stress_comparison(
        self,
        report: StressTestReport,
        save_path: Optional[str] = None
    ) -> None:
        """Plot stress test comparison."""
        fig, ax = plt.subplots(figsize=(12, 8))
        
        event_names = [r.event_name for r in report.results]
        baseline_returns = [r.baseline_performance.get('total_return', 0) 
                          for r in report.results]
        stress_returns = [r.stress_performance.get('total_return', 0) 
                         for r in report.results]
        
        x = np.arange(len(event_names))
        width = 0.35
        
        ax.bar(x - width/2, baseline_returns, width, label='Baseline', color='blue', alpha=0.7)
        ax.bar(x + width/2, stress_returns, width, label='Stress', color='red', alpha=0.7)
        
        ax.set_xlabel('Crisis Event', fontsize=12)
        ax.set_ylabel('Return', fontsize=12)
        ax.set_title('Baseline vs Stress Performance', fontsize=14, fontweight='bold')
        ax.set_xticks(x)
        ax.set_xticklabels(event_names, rotation=45, ha='right')
        ax.axhline(0, color='black', linestyle='--', linewidth=1)
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
