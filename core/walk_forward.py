"""
Walk-Forward Optimization Engine.

Splits data into train/test windows and optimizes strategy parameters
on in-sample data, then validates on out-of-sample data.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Callable
from datetime import datetime, timedelta
import warnings

import pandas as pd
import numpy as np
from tqdm import tqdm
import matplotlib.pyplot as plt
import seaborn as sns

from core.backtester import Backtester, BacktestResult

warnings.filterwarnings('ignore')


@dataclass
class WalkForwardWindow:
    """
    Represents a single walk-forward window.
    
    Attributes:
        train_start: Training period start date
        train_end: Training period end date
        test_start: Testing period start date
        test_end: Testing period end date
        best_params: Best parameters found during optimization
        is_performance: In-sample performance metrics
        oos_performance: Out-of-sample performance metrics
    """
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    best_params: Optional[Dict] = None
    is_performance: Optional[Dict] = None
    oos_performance: Optional[Dict] = None


@dataclass
class WalkForwardResult:
    """
    Results from walk-forward optimization.
    
    Attributes:
        windows: List of walk-forward windows
        combined_equity: Combined equity curve from all OOS periods
        metrics: Aggregate performance metrics
        is_oos_ratio: In-sample to out-of-sample performance ratio
        parameter_stability: Parameter stability metrics
    """
    windows: List[WalkForwardWindow]
    combined_equity: pd.Series
    metrics: Dict
    is_oos_ratio: float
    parameter_stability: Dict = field(default_factory=dict)
    
    def plot_windows(self, save_path: Optional[str] = None) -> None:
        """Plot walk-forward windows timeline."""
        fig, ax = plt.subplots(figsize=(14, 6))
        
        for i, window in enumerate(self.windows):
            # Training period
            ax.barh(i, (window.train_end - window.train_start).days,
                   left=window.train_start, height=0.4, 
                   color='blue', alpha=0.6, label='Train' if i == 0 else '')
            
            # Testing period
            ax.barh(i, (window.test_end - window.test_start).days,
                   left=window.test_start, height=0.4,
                   color='green', alpha=0.6, label='Test' if i == 0 else '')
        
        ax.set_xlabel('Date', fontsize=12)
        ax.set_ylabel('Window #', fontsize=12)
        ax.set_title('Walk-Forward Windows', fontsize=14, fontweight='bold')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_is_vs_oos(self, save_path: Optional[str] = None) -> None:
        """Plot in-sample vs out-of-sample performance."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        
        # Extract IS and OOS sharpe ratios
        is_sharpes = [w.is_performance.get('sharpe_ratio', 0) 
                     for w in self.windows if w.is_performance]
        oos_sharpes = [w.oos_performance.get('sharpe_ratio', 0) 
                      for w in self.windows if w.oos_performance]
        
        # Sharpe ratio comparison
        x = list(range(len(is_sharpes)))
        ax1.plot(x, is_sharpes, marker='o', label='In-Sample', linewidth=2)
        ax1.plot(x, oos_sharpes, marker='s', label='Out-of-Sample', linewidth=2)
        ax1.axhline(y=0, color='r', linestyle='--', alpha=0.5)
        ax1.set_xlabel('Window #', fontsize=12)
        ax1.set_ylabel('Sharpe Ratio', fontsize=12)
        ax1.set_title('Sharpe Ratio: IS vs OOS', fontsize=12, fontweight='bold')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # IS vs OOS scatter
        ax2.scatter(is_sharpes, oos_sharpes, s=100, alpha=0.6)
        
        # Add diagonal line (perfect correlation)
        max_val = max(max(is_sharpes), max(oos_sharpes))
        min_val = min(min(is_sharpes), min(oos_sharpes))
        ax2.plot([min_val, max_val], [min_val, max_val], 
                'r--', label='Perfect Correlation', alpha=0.5)
        
        ax2.set_xlabel('In-Sample Sharpe', fontsize=12)
        ax2.set_ylabel('Out-of-Sample Sharpe', fontsize=12)
        ax2.set_title('IS vs OOS Correlation', fontsize=12, fontweight='bold')
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def summary(self) -> str:
        """Generate summary report."""
        lines = [
            "=" * 60,
            "WALK-FORWARD OPTIMIZATION RESULTS",
            "=" * 60,
            "",
            f"Total Windows: {len(self.windows)}",
            f"IS/OOS Ratio: {self.is_oos_ratio:.2f}",
            "",
            "Aggregate Performance (OOS):",
            f"  Sharpe Ratio: {self.metrics.get('sharpe_ratio', 0):.2f}",
            f"  Max Drawdown: {self.metrics.get('max_drawdown', 0):.2%}",
            f"  Win Rate: {self.metrics.get('win_rate', 0):.2%}",
            f"  Profit Factor: {self.metrics.get('profit_factor', 0):.2f}",
            "",
            "Parameter Stability:",
        ]
        
        for param, stability in self.parameter_stability.items():
            lines.append(f"  {param}: {stability:.2f}")
        
        lines.append("")
        lines.append("=" * 60)
        
        return "\n".join(lines)


class WalkForwardOptimizer:
    """
    Walk-forward optimization engine.
    
    Process:
    1. Split data into overlapping or rolling train/test windows
    2. Optimize parameters on training data
    3. Test with best parameters on out-of-sample data
    4. Roll forward and repeat
    5. Combine all OOS results for final performance
    """
    
    def __init__(
        self,
        backtester: Backtester,
        train_months: int = 6,
        test_months: int = 1,
        anchored: bool = False,
        step_months: Optional[int] = None
    ):
        """
        Initialize walk-forward optimizer.
        
        Args:
            backtester: Backtester instance
            train_months: Training window size in months
            test_months: Testing window size in months
            anchored: If True, use anchored window (expanding), else rolling
            step_months: Step size in months (default: test_months)
        """
        self.backtester = backtester
        self.train_months = train_months
        self.test_months = test_months
        self.anchored = anchored
        self.step_months = step_months or test_months
    
    def optimize(
        self,
        strategy_class,
        base_config: Dict,
        param_ranges: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str = 'sharpe_ratio',
        **kwargs
    ) -> WalkForwardResult:
        """
        Run walk-forward optimization.
        
        Args:
            strategy_class: Strategy class (not instance)
            base_config: Base strategy configuration
            param_ranges: Dictionary of parameter ranges to optimize
            ohlcv_data: Dictionary of OHLCV data by pair
            pairs: List of pairs to trade
            objective_metric: Metric to optimize (sharpe_ratio, calmar_ratio, etc.)
            **kwargs: Additional parameters
            
        Returns:
            WalkForwardResult with all windows and combined performance
        """
        print("Starting walk-forward optimization...")
        
        # Create windows
        windows = self._create_windows(ohlcv_data, pairs)
        print(f"Created {len(windows)} walk-forward windows")
        
        # Optimize each window
        optimized_windows = []
        all_oos_results = []
        
        for i, window in enumerate(tqdm(windows, desc="Optimizing windows")):
            print(f"\nWindow {i+1}/{len(windows)}")
            print(f"  Train: {window.train_start.date()} to {window.train_end.date()}")
            print(f"  Test:  {window.test_start.date()} to {window.test_end.date()}")
            
            # Filter data for training window
            train_data = self._filter_data(
                ohlcv_data, window.train_start, window.train_end
            )
            
            # Optimize on training data
            best_params, is_performance = self._optimize_window(
                strategy_class, base_config, param_ranges,
                train_data, pairs, objective_metric
            )
            
            window.best_params = best_params
            window.is_performance = is_performance
            
            print(f"  Best params: {best_params}")
            print(f"  IS Sharpe: {is_performance.get('sharpe_ratio', 0):.2f}")
            
            # Test on out-of-sample data
            test_data = self._filter_data(
                ohlcv_data, window.test_start, window.test_end
            )
            
            oos_result = self._test_window(
                strategy_class, base_config, best_params,
                test_data, pairs
            )
            
            window.oos_performance = oos_result.metrics
            print(f"  OOS Sharpe: {oos_result.metrics.get('sharpe_ratio', 0):.2f}")
            
            optimized_windows.append(window)
            all_oos_results.append(oos_result)
        
        # Combine all OOS results
        combined_equity = self._combine_oos_results(all_oos_results)
        
        # Calculate aggregate metrics
        aggregate_metrics = self._calculate_aggregate_metrics(all_oos_results)
        
        # Calculate IS/OOS ratio
        is_oos_ratio = self._calculate_is_oos_ratio(optimized_windows)
        
        # Calculate parameter stability
        param_stability = self._calculate_parameter_stability(optimized_windows)
        
        print("\n" + "="*60)
        print("Walk-Forward Optimization Complete!")
        print(f"IS/OOS Ratio: {is_oos_ratio:.2f}")
        print(f"Aggregate Sharpe (OOS): {aggregate_metrics.get('sharpe_ratio', 0):.2f}")
        print("="*60)
        
        return WalkForwardResult(
            windows=optimized_windows,
            combined_equity=combined_equity,
            metrics=aggregate_metrics,
            is_oos_ratio=is_oos_ratio,
            parameter_stability=param_stability
        )
    
    def _create_windows(
        self,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str]
    ) -> List[WalkForwardWindow]:
        """Create train/test windows."""
        # Get date range from first pair
        first_pair = pairs[0]
        all_dates = ohlcv_data[first_pair].index
        start_date = all_dates[0]
        end_date = all_dates[-1]
        
        windows = []
        current_date = start_date
        
        while True:
            # Training window
            train_start = current_date
            train_end = train_start + pd.DateOffset(months=self.train_months)
            
            # Testing window
            test_start = train_end
            test_end = test_start + pd.DateOffset(months=self.test_months)
            
            # Check if we have enough data
            if test_end > end_date:
                break
            
            window = WalkForwardWindow(
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end
            )
            windows.append(window)
            
            # Move to next window
            if self.anchored:
                # Anchored: keep same start, extend train period
                current_date = start_date
            else:
                # Rolling: step forward
                current_date = current_date + pd.DateOffset(months=self.step_months)
        
        return windows
    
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
            filtered_data[pair] = filtered
        
        return filtered_data
    
    def _optimize_window(
        self,
        strategy_class,
        base_config: Dict,
        param_ranges: Dict,
        train_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str
    ) -> Tuple[Dict, Dict]:
        """
        Optimize parameters on training data.
        
        Returns:
            Tuple of (best_params, is_performance)
        """
        from core.optimizer import ParameterOptimizer
        
        # Create optimizer
        optimizer = ParameterOptimizer(
            backtester=self.backtester,
            strategy_class=strategy_class,
            base_config=base_config
        )
        
        # Run optimization
        result = optimizer.optimize(
            param_ranges=param_ranges,
            ohlcv_data=train_data,
            pairs=pairs,
            objective_metric=objective_metric,
            method='grid_search'
        )
        
        return result.best_params, result.best_performance
    
    def _test_window(
        self,
        strategy_class,
        base_config: Dict,
        params: Dict,
        test_data: Dict[str, pd.DataFrame],
        pairs: List[str]
    ) -> BacktestResult:
        """Test parameters on out-of-sample data."""
        # Create strategy with optimized parameters
        config = {**base_config, **params}
        strategy = strategy_class(config)
        
        # Run backtest
        result = self.backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=test_data,
            pairs=pairs
        )
        
        return result
    
    def _combine_oos_results(
        self,
        oos_results: List[BacktestResult]
    ) -> pd.Series:
        """Combine equity curves from all OOS periods."""
        equity_curves = [result.equity_curve for result in oos_results]
        
        if not equity_curves:
            return pd.Series()
        
        # Concatenate all equity curves
        combined = pd.concat(equity_curves)
        
        # Remove duplicates and sort
        combined = combined[~combined.index.duplicated(keep='first')]
        combined = combined.sort_index()
        
        return combined
    
    def _calculate_aggregate_metrics(
        self,
        oos_results: List[BacktestResult]
    ) -> Dict:
        """Calculate aggregate metrics from all OOS periods."""
        if not oos_results:
            return {}
        
        # Combine equity curves
        combined_equity = self._combine_oos_results(oos_results)
        
        # Combine trades
        all_trades = pd.concat([r.trades for r in oos_results], ignore_index=True)
        
        # Calculate metrics on combined data
        returns = combined_equity.pct_change().dropna()
        metrics = self.backtester._calculate_metrics(
            combined_equity, all_trades, returns
        )
        
        return metrics
    
    def _calculate_is_oos_ratio(
        self,
        windows: List[WalkForwardWindow]
    ) -> float:
        """
        Calculate IS/OOS ratio.
        
        Ratio > 1.5 indicates potential overfitting.
        """
        is_sharpes = []
        oos_sharpes = []
        
        for window in windows:
            if window.is_performance and window.oos_performance:
                is_sharpes.append(window.is_performance.get('sharpe_ratio', 0))
                oos_sharpes.append(window.oos_performance.get('sharpe_ratio', 0))
        
        if not is_sharpes or not oos_sharpes:
            return 0.0
        
        avg_is = np.mean(is_sharpes)
        avg_oos = np.mean(oos_sharpes)
        
        if avg_oos == 0:
            return float('inf')
        
        ratio = avg_is / avg_oos
        
        return ratio
    
    def _calculate_parameter_stability(
        self,
        windows: List[WalkForwardWindow]
    ) -> Dict[str, float]:
        """
        Calculate parameter stability across windows.
        
        Lower coefficient of variation = more stable.
        """
        # Collect all parameter values
        param_values = {}
        
        for window in windows:
            if window.best_params:
                for param, value in window.best_params.items():
                    if param not in param_values:
                        param_values[param] = []
                    param_values[param].append(value)
        
        # Calculate stability (inverse of coefficient of variation)
        stability = {}
        
        for param, values in param_values.items():
            if len(values) > 1:
                mean = np.mean(values)
                std = np.std(values)
                
                if mean != 0:
                    cv = std / abs(mean)  # Coefficient of variation
                    stability[param] = 1.0 / (1.0 + cv)  # Convert to stability score
                else:
                    stability[param] = 0.0
            else:
                stability[param] = 1.0
        
        return stability
