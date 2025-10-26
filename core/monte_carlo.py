"""
Monte Carlo Simulation Engine.

Runs thousands of simulations by randomizing trade order and timing
to test strategy robustness and calculate risk metrics.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import warnings

import pandas as pd
import numpy as np
from tqdm import tqdm
import matplotlib.pyplot as plt
import seaborn as sns

warnings.filterwarnings('ignore')


@dataclass
class MonteCarloResult:
    """
    Results from Monte Carlo simulation.
    
    Attributes:
        simulated_curves: Array of simulated equity curves
        mean_equity: Mean equity curve across simulations
        median_equity: Median equity curve
        percentiles: Dictionary of percentile curves
        metrics: Aggregate risk metrics
        risk_of_ruin: Probability of hitting drawdown limit
        confidence_intervals: Confidence intervals for key metrics
    """
    simulated_curves: np.ndarray
    mean_equity: np.ndarray
    median_equity: np.ndarray
    percentiles: Dict[int, np.ndarray]
    metrics: Dict
    risk_of_ruin: float
    confidence_intervals: Dict = field(default_factory=dict)
    
    def plot_equity_fan(self, save_path: Optional[str] = None) -> None:
        """Plot equity curve fan chart with percentiles."""
        fig, ax = plt.subplots(figsize=(14, 8))
        
        # Plot individual curves (sample for visibility)
        sample_size = min(100, len(self.simulated_curves))
        sample_indices = np.random.choice(
            len(self.simulated_curves), sample_size, replace=False
        )
        
        for idx in sample_indices:
            ax.plot(self.simulated_curves[idx], 
                   color='gray', alpha=0.1, linewidth=0.5)
        
        # Plot percentiles
        ax.plot(self.percentiles[5], 
               color='red', linewidth=2, label='5th Percentile')
        ax.plot(self.percentiles[50], 
               color='blue', linewidth=2, label='Median')
        ax.plot(self.percentiles[95], 
               color='green', linewidth=2, label='95th Percentile')
        ax.plot(self.mean_equity, 
               color='black', linewidth=2, linestyle='--', label='Mean')
        
        # Fill between percentiles
        ax.fill_between(
            range(len(self.mean_equity)),
            self.percentiles[5], self.percentiles[95],
            alpha=0.2, color='blue', label='90% Confidence Band'
        )
        
        ax.set_xlabel('Trade #', fontsize=12)
        ax.set_ylabel('Equity ($)', fontsize=12)
        ax.set_title('Monte Carlo Equity Curves', fontsize=14, fontweight='bold')
        ax.legend(loc='upper left')
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_drawdown_distribution(self, save_path: Optional[str] = None) -> None:
        """Plot distribution of maximum drawdowns."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        
        # Calculate max drawdown for each curve
        max_drawdowns = []
        for curve in self.simulated_curves:
            cummax = np.maximum.accumulate(curve)
            drawdown = (curve - cummax) / cummax
            max_dd = abs(np.min(drawdown))
            max_drawdowns.append(max_dd)
        
        # Histogram
        ax1.hist(max_drawdowns, bins=50, color='red', alpha=0.7, edgecolor='black')
        ax1.axvline(np.mean(max_drawdowns), color='blue', 
                   linestyle='--', linewidth=2, label=f'Mean: {np.mean(max_drawdowns):.2%}')
        ax1.axvline(np.median(max_drawdowns), color='green', 
                   linestyle='--', linewidth=2, label=f'Median: {np.median(max_drawdowns):.2%}')
        ax1.set_xlabel('Maximum Drawdown', fontsize=12)
        ax1.set_ylabel('Frequency', fontsize=12)
        ax1.set_title('Drawdown Distribution', fontsize=12, fontweight='bold')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # CDF
        sorted_dd = np.sort(max_drawdowns)
        cdf = np.arange(1, len(sorted_dd) + 1) / len(sorted_dd)
        ax2.plot(sorted_dd, cdf, linewidth=2)
        ax2.set_xlabel('Maximum Drawdown', fontsize=12)
        ax2.set_ylabel('Cumulative Probability', fontsize=12)
        ax2.set_title('Drawdown CDF', fontsize=12, fontweight='bold')
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_returns_distribution(self, save_path: Optional[str] = None) -> None:
        """Plot distribution of final returns."""
        fig, ax = plt.subplots(figsize=(14, 8))
        
        # Calculate final returns for each curve
        final_returns = []
        for curve in self.simulated_curves:
            initial = curve[0]
            final = curve[-1]
            ret = (final - initial) / initial
            final_returns.append(ret)
        
        # Histogram with KDE
        ax.hist(final_returns, bins=50, color='blue', alpha=0.7, 
               edgecolor='black', density=True, label='Distribution')
        
        # Add KDE
        from scipy import stats
        kde = stats.gaussian_kde(final_returns)
        x_range = np.linspace(min(final_returns), max(final_returns), 200)
        ax.plot(x_range, kde(x_range), 'r-', linewidth=2, label='KDE')
        
        # Add mean and median
        ax.axvline(np.mean(final_returns), color='green', 
                  linestyle='--', linewidth=2, label=f'Mean: {np.mean(final_returns):.2%}')
        ax.axvline(np.median(final_returns), color='orange', 
                  linestyle='--', linewidth=2, label=f'Median: {np.median(final_returns):.2%}')
        
        ax.set_xlabel('Final Return', fontsize=12)
        ax.set_ylabel('Density', fontsize=12)
        ax.set_title('Returns Distribution', fontsize=14, fontweight='bold')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def summary(self) -> str:
        """Generate summary report."""
        lines = [
            "=" * 60,
            "MONTE CARLO SIMULATION RESULTS",
            "=" * 60,
            "",
            f"Number of Simulations: {len(self.simulated_curves)}",
            "",
            "Expected Performance:",
            f"  Mean Final Equity: ${self.mean_equity[-1]:,.2f}",
            f"  Median Final Equity: ${self.median_equity[-1]:,.2f}",
            f"  5th Percentile: ${self.percentiles[5][-1]:,.2f}",
            f"  95th Percentile: ${self.percentiles[95][-1]:,.2f}",
            "",
            "Risk Metrics:",
            f"  Risk of Ruin: {self.risk_of_ruin:.2%}",
            f"  Expected Max Drawdown: {self.metrics.get('expected_max_dd', 0):.2%}",
            f"  Worst-Case Drawdown (5%): {self.metrics.get('worst_case_dd', 0):.2%}",
            "",
            "Confidence Intervals (95%):",
        ]
        
        for metric, (lower, upper) in self.confidence_intervals.items():
            lines.append(f"  {metric}: [{lower:.2f}, {upper:.2f}]")
        
        lines.append("")
        lines.append("=" * 60)
        
        return "\n".join(lines)


class MonteCarloSimulator:
    """
    Monte Carlo simulation engine for strategy robustness testing.
    
    Methods:
    1. Trade Randomization: Shuffle trade order
    2. Timing Randomization: Vary entry/exit timing
    3. Parameter Uncertainty: Test parameter sensitivity
    """
    
    def __init__(
        self,
        initial_capital: float = 100000,
        drawdown_limit: float = 0.20,
        random_seed: Optional[int] = None
    ):
        """
        Initialize Monte Carlo simulator.
        
        Args:
            initial_capital: Starting capital
            drawdown_limit: Drawdown limit for risk of ruin calculation
            random_seed: Random seed for reproducibility
        """
        self.initial_capital = initial_capital
        self.drawdown_limit = drawdown_limit
        self.random_seed = random_seed
        
        if random_seed is not None:
            np.random.seed(random_seed)
    
    def simulate(
        self,
        trades: pd.DataFrame,
        num_simulations: int = 1000,
        method: str = 'shuffle',
        confidence_level: float = 0.95,
        **kwargs
    ) -> MonteCarloResult:
        """
        Run Monte Carlo simulation.
        
        Args:
            trades: DataFrame of historical trades
            num_simulations: Number of simulation runs
            method: Simulation method ('shuffle', 'bootstrap', 'parametric')
            confidence_level: Confidence level for intervals
            **kwargs: Additional parameters
            
        Returns:
            MonteCarloResult with simulation results
        """
        if len(trades) == 0:
            raise ValueError("No trades provided for simulation")
        
        print(f"Running {num_simulations} Monte Carlo simulations...")
        print(f"Method: {method}")
        print(f"Trades: {len(trades)}")
        
        # Run simulations
        simulated_curves = []
        
        for i in tqdm(range(num_simulations), desc="Simulating"):
            equity_curve = self._run_single_simulation(
                trades, method, **kwargs
            )
            simulated_curves.append(equity_curve)
        
        simulated_curves = np.array(simulated_curves)
        
        # Calculate statistics
        mean_equity = simulated_curves.mean(axis=0)
        median_equity = np.median(simulated_curves, axis=0)
        
        # Calculate percentiles
        percentiles = {}
        for p in [5, 10, 25, 50, 75, 90, 95]:
            percentiles[p] = np.percentile(simulated_curves, p, axis=0)
        
        # Calculate risk of ruin
        risk_of_ruin = self._calculate_risk_of_ruin(simulated_curves)
        
        # Calculate aggregate metrics
        metrics = self._calculate_metrics(simulated_curves)
        
        # Calculate confidence intervals
        confidence_intervals = self._calculate_confidence_intervals(
            simulated_curves, confidence_level
        )
        
        print(f"\nSimulation complete!")
        print(f"Risk of Ruin: {risk_of_ruin:.2%}")
        print(f"Expected Max Drawdown: {metrics.get('expected_max_dd', 0):.2%}")
        
        return MonteCarloResult(
            simulated_curves=simulated_curves,
            mean_equity=mean_equity,
            median_equity=median_equity,
            percentiles=percentiles,
            metrics=metrics,
            risk_of_ruin=risk_of_ruin,
            confidence_intervals=confidence_intervals
        )
    
    def _run_single_simulation(
        self,
        trades: pd.DataFrame,
        method: str,
        **kwargs
    ) -> np.ndarray:
        """Run a single simulation."""
        if method == 'shuffle':
            return self._simulate_shuffle(trades)
        elif method == 'bootstrap':
            return self._simulate_bootstrap(trades)
        elif method == 'parametric':
            return self._simulate_parametric(trades, **kwargs)
        else:
            raise ValueError(f"Unknown simulation method: {method}")
    
    def _simulate_shuffle(self, trades: pd.DataFrame) -> np.ndarray:
        """
        Shuffle trade order.
        
        Tests if strategy results depend on specific trade sequence.
        """
        # Shuffle trades
        shuffled = trades.sample(frac=1.0).reset_index(drop=True)
        
        # Calculate equity curve
        equity = self.initial_capital + shuffled['pnl'].cumsum().values
        equity = np.insert(equity, 0, self.initial_capital)
        
        return equity
    
    def _simulate_bootstrap(self, trades: pd.DataFrame) -> np.ndarray:
        """
        Bootstrap sampling of trades.
        
        Samples trades with replacement to test robustness.
        """
        # Sample with replacement
        n_trades = len(trades)
        sampled_indices = np.random.choice(n_trades, size=n_trades, replace=True)
        sampled_trades = trades.iloc[sampled_indices].reset_index(drop=True)
        
        # Calculate equity curve
        equity = self.initial_capital + sampled_trades['pnl'].cumsum().values
        equity = np.insert(equity, 0, self.initial_capital)
        
        return equity
    
    def _simulate_parametric(
        self,
        trades: pd.DataFrame,
        distribution: str = 'normal',
        **kwargs
    ) -> np.ndarray:
        """
        Parametric simulation using fitted distribution.
        
        Fits returns distribution and samples from it.
        """
        returns = trades['return'].values
        
        if distribution == 'normal':
            # Fit normal distribution
            mean = returns.mean()
            std = returns.std()
            
            # Generate random returns
            simulated_returns = np.random.normal(mean, std, size=len(returns))
            
        elif distribution == 't':
            # Fit Student's t-distribution (better for fat tails)
            from scipy import stats
            df, loc, scale = stats.t.fit(returns)
            simulated_returns = stats.t.rvs(df, loc, scale, size=len(returns))
            
        else:
            raise ValueError(f"Unknown distribution: {distribution}")
        
        # Calculate equity curve from simulated returns
        equity = self.initial_capital * np.cumprod(1 + simulated_returns)
        equity = np.insert(equity, 0, self.initial_capital)
        
        return equity
    
    def _calculate_risk_of_ruin(
        self,
        simulated_curves: np.ndarray
    ) -> float:
        """
        Calculate risk of ruin (probability of hitting drawdown limit).
        """
        ruin_count = 0
        
        for curve in simulated_curves:
            # Calculate drawdown
            cummax = np.maximum.accumulate(curve)
            drawdown = (curve - cummax) / cummax
            max_dd = abs(np.min(drawdown))
            
            # Check if hit limit
            if max_dd >= self.drawdown_limit:
                ruin_count += 1
        
        risk = ruin_count / len(simulated_curves)
        
        return risk
    
    def _calculate_metrics(
        self,
        simulated_curves: np.ndarray
    ) -> Dict:
        """Calculate aggregate risk metrics."""
        # Calculate max drawdown for each simulation
        max_drawdowns = []
        final_returns = []
        
        for curve in simulated_curves:
            # Max drawdown
            cummax = np.maximum.accumulate(curve)
            drawdown = (curve - cummax) / cummax
            max_dd = abs(np.min(drawdown))
            max_drawdowns.append(max_dd)
            
            # Final return
            ret = (curve[-1] - self.initial_capital) / self.initial_capital
            final_returns.append(ret)
        
        # Calculate statistics
        metrics = {
            'expected_max_dd': np.mean(max_drawdowns),
            'median_max_dd': np.median(max_drawdowns),
            'worst_case_dd': np.percentile(max_drawdowns, 95),
            'best_case_dd': np.percentile(max_drawdowns, 5),
            
            'expected_return': np.mean(final_returns),
            'median_return': np.median(final_returns),
            'worst_case_return': np.percentile(final_returns, 5),
            'best_case_return': np.percentile(final_returns, 95),
            
            'return_std': np.std(final_returns),
            'return_skew': pd.Series(final_returns).skew(),
            'return_kurtosis': pd.Series(final_returns).kurtosis()
        }
        
        return metrics
    
    def _calculate_confidence_intervals(
        self,
        simulated_curves: np.ndarray,
        confidence_level: float
    ) -> Dict[str, Tuple[float, float]]:
        """Calculate confidence intervals for key metrics."""
        alpha = 1 - confidence_level
        lower_percentile = (alpha / 2) * 100
        upper_percentile = (1 - alpha / 2) * 100
        
        # Final equity
        final_equities = simulated_curves[:, -1]
        
        # Returns
        returns = (final_equities - self.initial_capital) / self.initial_capital
        
        # Max drawdowns
        max_drawdowns = []
        for curve in simulated_curves:
            cummax = np.maximum.accumulate(curve)
            drawdown = (curve - cummax) / cummax
            max_dd = abs(np.min(drawdown))
            max_drawdowns.append(max_dd)
        
        intervals = {
            'final_equity': (
                np.percentile(final_equities, lower_percentile),
                np.percentile(final_equities, upper_percentile)
            ),
            'return': (
                np.percentile(returns, lower_percentile),
                np.percentile(returns, upper_percentile)
            ),
            'max_drawdown': (
                np.percentile(max_drawdowns, lower_percentile),
                np.percentile(max_drawdowns, upper_percentile)
            )
        }
        
        return intervals
    
    def estimate_capital_requirements(
        self,
        trades: pd.DataFrame,
        target_probability: float = 0.95,
        num_simulations: int = 1000
    ) -> Dict[str, float]:
        """
        Estimate capital requirements to achieve target success probability.
        
        Args:
            trades: Historical trades
            target_probability: Target probability of success (e.g., 0.95 = 95%)
            num_simulations: Number of Monte Carlo simulations
            
        Returns:
            Dictionary with capital requirements
        """
        print(f"Estimating capital requirements for {target_probability:.1%} success probability...")
        
        # Test different capital levels
        capital_levels = np.linspace(
            self.initial_capital * 0.5,
            self.initial_capital * 3.0,
            20
        )
        
        success_rates = []
        
        for capital in tqdm(capital_levels, desc="Testing capital levels"):
            # Temporarily set capital
            original_capital = self.initial_capital
            self.initial_capital = capital
            
            # Run simulations
            result = self.simulate(trades, num_simulations, method='shuffle')
            
            # Calculate success rate (not hitting drawdown limit)
            success_rate = 1.0 - result.risk_of_ruin
            success_rates.append(success_rate)
            
            # Restore original capital
            self.initial_capital = original_capital
        
        # Find capital level that achieves target probability
        success_rates = np.array(success_rates)
        idx = np.argmin(np.abs(success_rates - target_probability))
        required_capital = capital_levels[idx]
        achieved_probability = success_rates[idx]
        
        print(f"\nRequired capital: ${required_capital:,.2f}")
        print(f"Achieved probability: {achieved_probability:.2%}")
        
        return {
            'required_capital': required_capital,
            'achieved_probability': achieved_probability,
            'capital_levels': capital_levels,
            'success_rates': success_rates
        }
