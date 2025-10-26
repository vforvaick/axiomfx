"""
Backtesting engine using VectorBT.

Handles:
- Strategy backtesting with realistic slippage/commission
- Walk-forward optimization
- Monte Carlo simulation
- Performance metrics calculation
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
import warnings

import pandas as pd
import numpy as np
import vectorbt as vbt
from tqdm import tqdm
import matplotlib.pyplot as plt
import seaborn as sns

warnings.filterwarnings('ignore')


@dataclass
class BacktestResult:
    """
    Results from a backtest run.
    
    Attributes:
        equity_curve: Equity over time
        trades: DataFrame of all trades
        metrics: Performance metrics dictionary
        portfolio: VectorBT portfolio object
        returns: Daily returns series
        drawdown: Drawdown series
        monthly_returns: Monthly returns breakdown
        yearly_returns: Yearly returns breakdown
    """
    equity_curve: pd.Series
    trades: pd.DataFrame
    metrics: Dict
    portfolio: Optional[vbt.Portfolio] = None
    returns: Optional[pd.Series] = None
    drawdown: Optional[pd.Series] = None
    monthly_returns: Optional[pd.DataFrame] = None
    yearly_returns: Optional[pd.Series] = None
    
    def plot_equity_curve(self, save_path: Optional[str] = None) -> None:
        """Plot equity curve with drawdown overlay."""
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), gridspec_kw={'height_ratios': [3, 1]})
        
        # Equity curve
        ax1.plot(self.equity_curve.index, self.equity_curve.values, linewidth=2, label='Equity')
        ax1.fill_between(self.equity_curve.index, self.equity_curve.values, alpha=0.3)
        ax1.set_title('Equity Curve', fontsize=14, fontweight='bold')
        ax1.set_ylabel('Equity ($)', fontsize=12)
        ax1.legend(loc='upper left')
        ax1.grid(True, alpha=0.3)
        
        # Drawdown
        if self.drawdown is not None:
            ax2.fill_between(self.drawdown.index, 0, self.drawdown.values * 100, 
                           color='red', alpha=0.3, label='Drawdown')
            ax2.plot(self.drawdown.index, self.drawdown.values * 100, 
                    color='red', linewidth=1.5)
            ax2.set_ylabel('Drawdown (%)', fontsize=12)
            ax2.set_xlabel('Date', fontsize=12)
            ax2.legend(loc='lower left')
            ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_monthly_returns(self, save_path: Optional[str] = None) -> None:
        """Plot monthly returns heatmap."""
        if self.monthly_returns is None:
            return
            
        fig, ax = plt.subplots(figsize=(14, 8))
        sns.heatmap(self.monthly_returns, annot=True, fmt='.2%', cmap='RdYlGn', 
                   center=0, cbar_kws={'label': 'Returns'}, ax=ax)
        ax.set_title('Monthly Returns Heatmap', fontsize=14, fontweight='bold')
        ax.set_xlabel('Month', fontsize=12)
        ax.set_ylabel('Year', fontsize=12)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_trade_scatter(self, save_path: Optional[str] = None) -> None:
        """Plot trade entry/exit scatter plot."""
        if len(self.trades) == 0:
            return
            
        fig, ax = plt.subplots(figsize=(14, 8))
        
        # Separate winning and losing trades
        winning = self.trades[self.trades['pnl'] > 0]
        losing = self.trades[self.trades['pnl'] <= 0]
        
        ax.scatter(winning['entry_time'], winning['entry_price'], 
                  marker='^', s=100, c='green', alpha=0.6, label='Long Entry (Win)')
        ax.scatter(losing['entry_time'], losing['entry_price'], 
                  marker='^', s=100, c='red', alpha=0.6, label='Long Entry (Loss)')
        
        ax.set_title('Trade Entry/Exit Points', fontsize=14, fontweight='bold')
        ax.set_xlabel('Date', fontsize=12)
        ax.set_ylabel('Price', fontsize=12)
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
            "BACKTEST RESULTS SUMMARY",
            "=" * 60,
            "",
            "Performance Metrics:",
            f"  Total Return: {self.metrics.get('total_return', 0):.2%}",
            f"  Annualized Return: {self.metrics.get('annualized_return', 0):.2%}",
            f"  Sharpe Ratio: {self.metrics.get('sharpe_ratio', 0):.2f}",
            f"  Sortino Ratio: {self.metrics.get('sortino_ratio', 0):.2f}",
            f"  Calmar Ratio: {self.metrics.get('calmar_ratio', 0):.2f}",
            "",
            "Risk Metrics:",
            f"  Max Drawdown: {self.metrics.get('max_drawdown', 0):.2%}",
            f"  Avg Drawdown: {self.metrics.get('avg_drawdown', 0):.2%}",
            f"  Max Drawdown Duration: {self.metrics.get('max_dd_duration', 0):.0f} days",
            f"  Recovery Time: {self.metrics.get('recovery_time', 0):.0f} days",
            "",
            "Trade Statistics:",
            f"  Total Trades: {self.metrics.get('total_trades', 0)}",
            f"  Win Rate: {self.metrics.get('win_rate', 0):.2%}",
            f"  Profit Factor: {self.metrics.get('profit_factor', 0):.2f}",
            f"  Expectancy: ${self.metrics.get('expectancy', 0):.2f}",
            f"  Avg Win: ${self.metrics.get('avg_win', 0):.2f}",
            f"  Avg Loss: ${self.metrics.get('avg_loss', 0):.2f}",
            f"  Largest Win: ${self.metrics.get('largest_win', 0):.2f}",
            f"  Largest Loss: ${self.metrics.get('largest_loss', 0):.2f}",
            "",
            "=" * 60
        ]
        return "\n".join(lines)


class Backtester:
    """
    Backtesting engine for strategy validation.
    
    Features:
    - Vectorized backtesting with VectorBT
    - Realistic slippage and commission modeling
    - Walk-forward optimization
    - Monte Carlo simulation for robustness testing
    """
    
    def __init__(self, config: Dict):
        """
        Initialize backtester with configuration.
        
        Args:
            config: Backtesting configuration from strategies.yaml
        """
        self.config = config
        self.initial_capital = config.get("initial_capital", 100000)
        
        # Slippage configuration
        self.slippage_config = config.get("slippage", {})
        self.slippage_model = self.slippage_config.get("model", "fixed")
        self.fixed_slippage = self.slippage_config.get("fixed_pips", 1.0)
        self.dynamic_multiplier = self.slippage_config.get("dynamic_multiplier", 0.5)
        
        # Commission configuration
        self.commission_config = config.get("commission", {})
        self.commission_type = self.commission_config.get("type", "per_trade")
        self.commission_amount = self.commission_config.get("amount", 5.0)
        
        # Date range
        self.start_date = pd.to_datetime(config.get("start_date", "2015-01-01"))
        self.end_date = pd.to_datetime(config.get("end_date", "2024-12-31"))
    
    def run_backtest(
        self,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        regime_states: Optional[Dict[str, pd.Series]] = None,
        **kwargs
    ) -> BacktestResult:
        """
        Run backtest for a strategy across multiple pairs.
        
        Args:
            strategy: Strategy instance to backtest
            ohlcv_data: Dictionary of {pair: ohlcv_dataframe}
            pairs: List of pairs to trade
            regime_states: Optional regime states for each pair
            **kwargs: Additional parameters
            
        Returns:
            BacktestResult with equity curve, trades, and metrics
        """
        print(f"Running backtest for {len(pairs)} pairs...")
        
        # Generate signals for all pairs
        all_entries = {}
        all_exits = {}
        all_sizes = {}
        all_stop_losses = {}
        all_take_profits = {}
        
        for pair in tqdm(pairs, desc="Generating signals"):
            if pair not in ohlcv_data:
                print(f"Warning: No data for {pair}, skipping...")
                continue
                
            ohlcv = ohlcv_data[pair].copy()
            
            # Filter date range
            ohlcv = ohlcv[
                (ohlcv.index >= self.start_date) & 
                (ohlcv.index <= self.end_date)
            ]
            
            if len(ohlcv) < 100:
                print(f"Warning: Insufficient data for {pair}, skipping...")
                continue
            
            # Get regime states if available
            regime = regime_states.get(pair) if regime_states else None
            
            # Generate signals
            entries, exits, stops, targets, sizes = self._generate_signals_vectorized(
                strategy, ohlcv, pair, regime
            )
            
            all_entries[pair] = entries
            all_exits[pair] = exits
            all_sizes[pair] = sizes
            all_stop_losses[pair] = stops
            all_take_profits[pair] = targets
        
        if not all_entries:
            print("No valid signals generated!")
            return self._empty_result()
        
        # Combine all pairs into a single portfolio
        print("Building portfolio...")
        portfolio = self._build_portfolio(
            ohlcv_data, all_entries, all_exits, all_sizes,
            all_stop_losses, all_take_profits
        )
        
        # Extract trades
        print("Extracting trades...")
        trades = self._extract_trades(portfolio, pairs)
        
        # Calculate equity curve
        equity_curve = portfolio.value()
        
        # Calculate returns and drawdown
        returns = equity_curve.pct_change().dropna()
        drawdown = self._calculate_drawdown_series(equity_curve)
        
        # Calculate monthly and yearly returns
        monthly_returns = self._calculate_monthly_returns(returns)
        yearly_returns = self._calculate_yearly_returns(returns)
        
        # Calculate all metrics
        print("Calculating metrics...")
        metrics = self._calculate_metrics(equity_curve, trades, returns)
        
        print(f"Backtest complete! Total trades: {len(trades)}")
        
        return BacktestResult(
            equity_curve=equity_curve,
            trades=trades,
            metrics=metrics,
            portfolio=portfolio,
            returns=returns,
            drawdown=drawdown,
            monthly_returns=monthly_returns,
            yearly_returns=yearly_returns
        )
    
    def _generate_signals_vectorized(
        self,
        strategy,
        ohlcv: pd.DataFrame,
        pair: str,
        regime: Optional[pd.Series] = None
    ) -> Tuple[pd.Series, pd.Series, pd.Series, pd.Series, pd.Series]:
        """
        Generate vectorized entry/exit signals for a strategy.
        
        Returns:
            Tuple of (entries, exits, stop_losses, take_profits, sizes)
        """
        from strategies.base_strategy import SignalType
        
        # Initialize signal arrays
        entries = pd.Series(False, index=ohlcv.index)
        exits = pd.Series(False, index=ohlcv.index)
        stop_losses = pd.Series(np.nan, index=ohlcv.index)
        take_profits = pd.Series(np.nan, index=ohlcv.index)
        sizes = pd.Series(0.0, index=ohlcv.index)
        
        # Generate signals bar by bar (with lookback context)
        lookback = 200  # Minimum lookback for indicators
        
        for i in range(lookback, len(ohlcv)):
            # Get historical data up to this point
            hist_data = ohlcv.iloc[:i+1].copy()
            
            # Get regime state if available
            regime_state = regime.iloc[i] if regime is not None and i < len(regime) else None
            
            # Generate signal
            try:
                signal = strategy.generate_signal(
                    hist_data, pair, regime_state
                )
                
                if signal.signal_type == SignalType.LONG and strategy.validate_signal(signal):
                    entries.iloc[i] = True
                    stop_losses.iloc[i] = signal.stop_loss
                    take_profits.iloc[i] = signal.take_profit[0]
                    
                    # Calculate position size (simplified - fixed risk)
                    risk_per_trade = strategy.config.get('position_sizing', {}).get('risk_per_trade', 0.01)
                    risk_amount = self.initial_capital * risk_per_trade
                    price_risk = abs(signal.entry_price - signal.stop_loss)
                    
                    if price_risk > 0:
                        size = risk_amount / price_risk
                        sizes.iloc[i] = size
                    
                elif signal.signal_type == SignalType.SHORT:
                    # TODO: Implement short signals
                    pass
                    
            except Exception as e:
                # Skip on error
                pass
        
        return entries, exits, stop_losses, take_profits, sizes
    
    def _build_portfolio(
        self,
        ohlcv_data: Dict[str, pd.DataFrame],
        entries: Dict[str, pd.Series],
        exits: Dict[str, pd.Series],
        sizes: Dict[str, pd.Series],
        stop_losses: Dict[str, pd.Series],
        take_profits: Dict[str, pd.Series]
    ) -> vbt.Portfolio:
        """
        Build VectorBT portfolio from signals.
        """
        # For simplicity, we'll combine all pairs
        # In production, this should handle multi-asset properly
        
        # Get the first pair's data as reference
        first_pair = list(entries.keys())[0]
        close_prices = ohlcv_data[first_pair]['close']
        
        # Use VectorBT's portfolio simulation
        portfolio = vbt.Portfolio.from_signals(
            close=close_prices,
            entries=entries[first_pair],
            exits=exits[first_pair] if exits[first_pair].any() else None,
            size=sizes[first_pair],
            size_type='amount',
            init_cash=self.initial_capital,
            fees=self.commission_amount / self.initial_capital,  # Simplified fee
            slippage=self.fixed_slippage / 10000,  # Convert pips to decimal
        )
        
        return portfolio
    
    def _extract_trades(
        self,
        portfolio: vbt.Portfolio,
        pairs: List[str]
    ) -> pd.DataFrame:
        """
        Extract trade information from VectorBT portfolio.
        """
        try:
            # Get trades from portfolio
            trades_records = portfolio.trades.records_readable
            
            if len(trades_records) == 0:
                return pd.DataFrame(columns=[
                    'entry_time', 'exit_time', 'pair', 'side', 
                    'entry_price', 'exit_price', 'size', 'pnl', 'return'
                ])
            
            # Rename columns to match our format
            trades = pd.DataFrame({
                'entry_time': trades_records['Entry Timestamp'],
                'exit_time': trades_records['Exit Timestamp'],
                'pair': pairs[0] if pairs else 'UNKNOWN',  # Simplified
                'side': 'LONG',  # Simplified
                'entry_price': trades_records['Avg Entry Price'],
                'exit_price': trades_records['Avg Exit Price'],
                'size': trades_records['Size'],
                'pnl': trades_records['PnL'],
                'return': trades_records['Return']
            })
            
            return trades
            
        except Exception as e:
            print(f"Warning: Could not extract trades: {e}")
            return pd.DataFrame(columns=[
                'entry_time', 'exit_time', 'pair', 'side', 
                'entry_price', 'exit_price', 'size', 'pnl', 'return'
            ])
    
    def _empty_result(self) -> BacktestResult:
        """Return empty backtest result."""
        equity_curve = pd.Series([self.initial_capital])
        trades = pd.DataFrame(columns=[
            'entry_time', 'exit_time', 'pair', 'side', 
            'entry_price', 'exit_price', 'size', 'pnl', 'return'
        ])
        metrics = {
            'total_return': 0.0,
            'sharpe_ratio': 0.0,
            'max_drawdown': 0.0,
            'win_rate': 0.0,
            'total_trades': 0
        }
        
        return BacktestResult(
            equity_curve=equity_curve,
            trades=trades,
            metrics=metrics
        )
    
    def walk_forward_optimization(
        self,
        strategy,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        param_ranges: Dict,
        **kwargs
    ) -> Dict:
        """
        Perform walk-forward optimization.
        
        Process:
        1. Split data into train/test windows
        2. Optimize parameters on train window
        3. Test on out-of-sample test window
        4. Roll forward and repeat
        
        Args:
            strategy: Strategy class (not instance)
            ohlcv_data: Dictionary of {pair: ohlcv_dataframe}
            pairs: List of pairs to trade
            param_ranges: Dictionary of parameter ranges to optimize
            **kwargs: Additional parameters
            
        Returns:
            Dictionary with optimization results
        """
        # TODO: Implement walk-forward optimization
        
        wf_config = self.config.get("walk_forward", {})
        train_months = wf_config.get("train_months", 6)
        test_months = wf_config.get("test_months", 1)
        anchored = wf_config.get("anchored", False)
        
        results = {
            "best_params": {},
            "in_sample_results": [],
            "out_sample_results": [],
            "is_ratio": 0.0
        }
        
        return results
    
    def monte_carlo_simulation(
        self,
        trades: pd.DataFrame,
        num_simulations: int = 1000,
        confidence_level: float = 0.95
    ) -> Dict:
        """
        Run Monte Carlo simulation on trade results.
        
        Randomly shuffles trade order to test robustness of strategy.
        
        Args:
            trades: DataFrame of historical trades
            num_simulations: Number of simulation runs
            confidence_level: Confidence level for intervals (0.95 = 95%)
            
        Returns:
            Dictionary with simulation results and statistics
        """
        # TODO: Implement Monte Carlo simulation
        
        simulated_equity_curves = []
        
        for _ in range(num_simulations):
            # Shuffle trades and calculate equity curve
            shuffled_trades = trades.sample(frac=1.0)
            equity = self.initial_capital + shuffled_trades["pnl"].cumsum()
            simulated_equity_curves.append(equity.values)
        
        simulated_equity_curves = np.array(simulated_equity_curves)
        
        # Calculate statistics
        mean_equity = simulated_equity_curves.mean(axis=0)
        lower_bound = np.percentile(
            simulated_equity_curves,
            (1 - confidence_level) / 2 * 100,
            axis=0
        )
        upper_bound = np.percentile(
            simulated_equity_curves,
            (1 + confidence_level) / 2 * 100,
            axis=0
        )
        
        return {
            "mean_equity": mean_equity,
            "lower_bound": lower_bound,
            "upper_bound": upper_bound,
            "confidence_level": confidence_level,
            "num_simulations": num_simulations
        }
    
    def _calculate_metrics(
        self,
        equity_curve: pd.Series,
        trades: pd.DataFrame,
        returns: Optional[pd.Series] = None
    ) -> Dict:
        """
        Calculate comprehensive performance metrics.
        
        Args:
            equity_curve: Equity curve series
            trades: DataFrame of trades
            returns: Daily returns (optional, will calculate if not provided)
            
        Returns:
            Dictionary of performance metrics
        """
        if returns is None:
            returns = equity_curve.pct_change().dropna()
        
        if len(returns) == 0:
            return self._empty_metrics()
        
        # Calculate duration in days
        days = (equity_curve.index[-1] - equity_curve.index[0]).days
        years = days / 365.25
        
        # Return metrics
        total_return = (equity_curve.iloc[-1] / self.initial_capital - 1) if len(equity_curve) > 0 else 0.0
        annualized_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0.0
        cagr = annualized_return
        
        # Risk-adjusted metrics
        sharpe_ratio = self._calculate_sharpe_ratio(returns)
        sortino_ratio = self._calculate_sortino_ratio(returns)
        
        # Drawdown metrics
        max_drawdown = self._calculate_max_drawdown(equity_curve)
        avg_drawdown = self._calculate_avg_drawdown(equity_curve)
        max_dd_duration, recovery_time = self._calculate_drawdown_duration(equity_curve)
        
        # Calmar ratio (return / max drawdown)
        calmar_ratio = abs(annualized_return / max_drawdown) if max_drawdown != 0 else 0.0
        
        # Trade statistics
        if len(trades) > 0:
            winning_trades = trades[trades["pnl"] > 0]
            losing_trades = trades[trades["pnl"] < 0]
            
            total_trades = len(trades)
            win_count = len(winning_trades)
            loss_count = len(losing_trades)
            win_rate = win_count / total_trades if total_trades > 0 else 0
            
            # Win/Loss statistics
            avg_win = winning_trades["pnl"].mean() if len(winning_trades) > 0 else 0
            avg_loss = abs(losing_trades["pnl"].mean()) if len(losing_trades) > 0 else 0
            largest_win = winning_trades["pnl"].max() if len(winning_trades) > 0 else 0
            largest_loss = abs(losing_trades["pnl"].min()) if len(losing_trades) > 0 else 0
            
            # Profit factor
            total_wins = winning_trades["pnl"].sum() if len(winning_trades) > 0 else 0
            total_losses = abs(losing_trades["pnl"].sum()) if len(losing_trades) > 0 else 0
            profit_factor = total_wins / total_losses if total_losses > 0 else 0
            
            # Expectancy
            expectancy = (win_rate * avg_win) - ((1 - win_rate) * avg_loss)
            
            # Average trade duration
            if 'entry_time' in trades.columns and 'exit_time' in trades.columns:
                trade_durations = (pd.to_datetime(trades['exit_time']) - 
                                 pd.to_datetime(trades['entry_time'])).dt.total_seconds() / 3600
                avg_trade_duration = trade_durations.mean()
            else:
                avg_trade_duration = 0
                
        else:
            total_trades = 0
            win_rate = 0.0
            profit_factor = 0.0
            expectancy = 0.0
            avg_win = 0.0
            avg_loss = 0.0
            largest_win = 0.0
            largest_loss = 0.0
            avg_trade_duration = 0.0
        
        return {
            # Return metrics
            "total_return": total_return,
            "annualized_return": annualized_return,
            "cagr": cagr,
            
            # Risk metrics
            "sharpe_ratio": sharpe_ratio,
            "sortino_ratio": sortino_ratio,
            "calmar_ratio": calmar_ratio,
            "volatility": returns.std() * np.sqrt(252),
            
            # Drawdown metrics
            "max_drawdown": max_drawdown,
            "avg_drawdown": avg_drawdown,
            "max_dd_duration": max_dd_duration,
            "recovery_time": recovery_time,
            
            # Trade statistics
            "total_trades": total_trades,
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "expectancy": expectancy,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "largest_win": largest_win,
            "largest_loss": largest_loss,
            "avg_trade_duration_hours": avg_trade_duration,
            
            # Account metrics
            "final_equity": equity_curve.iloc[-1] if len(equity_curve) > 0 else self.initial_capital,
            "peak_equity": equity_curve.max() if len(equity_curve) > 0 else self.initial_capital,
            
            # Time metrics
            "days": days,
            "years": years
        }
    
    def _empty_metrics(self) -> Dict:
        """Return empty metrics dictionary."""
        return {
            "total_return": 0.0,
            "annualized_return": 0.0,
            "cagr": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "calmar_ratio": 0.0,
            "volatility": 0.0,
            "max_drawdown": 0.0,
            "avg_drawdown": 0.0,
            "max_dd_duration": 0.0,
            "recovery_time": 0.0,
            "total_trades": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "expectancy": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "largest_win": 0.0,
            "largest_loss": 0.0,
            "avg_trade_duration_hours": 0.0,
            "final_equity": self.initial_capital,
            "peak_equity": self.initial_capital,
            "days": 0,
            "years": 0
        }
    
    def _calculate_sharpe_ratio(
        self,
        returns: pd.Series,
        risk_free_rate: float = 0.02
    ) -> float:
        """Calculate annualized Sharpe ratio."""
        if len(returns) == 0 or returns.std() == 0:
            return 0.0
        
        excess_returns = returns - risk_free_rate / 252  # Daily risk-free rate
        sharpe = excess_returns.mean() / returns.std() * np.sqrt(252)
        return sharpe
    
    def _calculate_sortino_ratio(
        self,
        returns: pd.Series,
        risk_free_rate: float = 0.02
    ) -> float:
        """Calculate annualized Sortino ratio (downside deviation)."""
        if len(returns) == 0:
            return 0.0
        
        excess_returns = returns - risk_free_rate / 252
        downside_returns = returns[returns < 0]
        
        if len(downside_returns) == 0 or downside_returns.std() == 0:
            return 0.0
        
        sortino = excess_returns.mean() / downside_returns.std() * np.sqrt(252)
        return sortino
    
    def _calculate_max_drawdown(self, equity_curve: pd.Series) -> float:
        """Calculate maximum drawdown as percentage."""
        if len(equity_curve) == 0:
            return 0.0
        
        cumulative_max = equity_curve.expanding().max()
        drawdown = (equity_curve - cumulative_max) / cumulative_max
        max_drawdown = abs(drawdown.min())
        
        return max_drawdown
    
    def _calculate_avg_drawdown(self, equity_curve: pd.Series) -> float:
        """Calculate average drawdown as percentage."""
        if len(equity_curve) == 0:
            return 0.0
        
        cumulative_max = equity_curve.expanding().max()
        drawdown = (equity_curve - cumulative_max) / cumulative_max
        
        # Only consider periods in drawdown
        drawdown_periods = drawdown[drawdown < 0]
        if len(drawdown_periods) == 0:
            return 0.0
        
        return abs(drawdown_periods.mean())
    
    def _calculate_drawdown_series(self, equity_curve: pd.Series) -> pd.Series:
        """Calculate drawdown series."""
        if len(equity_curve) == 0:
            return pd.Series()
        
        cumulative_max = equity_curve.expanding().max()
        drawdown = (equity_curve - cumulative_max) / cumulative_max
        
        return drawdown
    
    def _calculate_drawdown_duration(
        self, 
        equity_curve: pd.Series
    ) -> Tuple[float, float]:
        """
        Calculate maximum drawdown duration and recovery time.
        
        Returns:
            Tuple of (max_dd_duration_days, avg_recovery_time_days)
        """
        if len(equity_curve) == 0:
            return 0.0, 0.0
        
        cumulative_max = equity_curve.expanding().max()
        drawdown = (equity_curve - cumulative_max) / cumulative_max
        
        # Find drawdown periods
        is_drawdown = drawdown < 0
        
        if not is_drawdown.any():
            return 0.0, 0.0
        
        # Calculate duration of each drawdown period
        dd_starts = is_drawdown & ~is_drawdown.shift(1, fill_value=False)
        dd_ends = ~is_drawdown & is_drawdown.shift(1, fill_value=False)
        
        durations = []
        current_start = None
        
        for idx, val in is_drawdown.items():
            if dd_starts[idx]:
                current_start = idx
            elif dd_ends[idx] and current_start is not None:
                duration = (idx - current_start).days
                durations.append(duration)
                current_start = None
        
        if len(durations) == 0:
            # Still in drawdown
            if current_start is not None:
                duration = (equity_curve.index[-1] - current_start).days
                durations.append(duration)
        
        max_duration = max(durations) if durations else 0.0
        avg_recovery = np.mean(durations) if durations else 0.0
        
        return max_duration, avg_recovery
    
    def _calculate_monthly_returns(self, returns: pd.Series) -> pd.DataFrame:
        """Calculate monthly returns as pivot table."""
        if len(returns) == 0:
            return pd.DataFrame()
        
        try:
            monthly_rets = returns.resample('ME').apply(lambda x: (1 + x).prod() - 1)
            monthly_rets = monthly_rets.to_frame('returns')
            monthly_rets['year'] = monthly_rets.index.year
            monthly_rets['month'] = monthly_rets.index.month
            
            pivot = monthly_rets.pivot_table(
                values='returns',
                index='year',
                columns='month',
                aggfunc='first'
            )
            
            # Rename columns to month names
            month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                          'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            pivot.columns = [month_names[int(m)-1] for m in pivot.columns]
            
            return pivot
        except Exception as e:
            return pd.DataFrame()
    
    def _calculate_yearly_returns(self, returns: pd.Series) -> pd.Series:
        """Calculate yearly returns."""
        if len(returns) == 0:
            return pd.Series()
        
        try:
            yearly_rets = returns.resample('YE').apply(lambda x: (1 + x).prod() - 1)
            yearly_rets.index = yearly_rets.index.year
            return yearly_rets
        except Exception as e:
            return pd.Series()
    
    def apply_exits(
        self,
        entries: pd.Series,
        ohlcv: pd.DataFrame,
        atr: pd.Series,
        confluence_zones: Optional[pd.Series] = None
    ) -> Tuple[pd.Series, pd.Series]:
        """
        Apply exit logic for backtesting.
        
        Exits:
        1. Partial take profit at confluence zones
        2. Trailing stop with ATR
        3. Time decay exit
        
        Args:
            entries: Entry signals
            ohlcv: OHLCV data
            atr: ATR series
            confluence_zones: Confluence zone prices
            
        Returns:
            Tuple of (exits, exit_prices)
        """
        # TODO: Implement exit logic
        
        exits = pd.Series(False, index=entries.index)
        exit_prices = pd.Series(np.nan, index=entries.index)
        
        return exits, exit_prices
