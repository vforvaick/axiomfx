# AxiomFX Backtesting Engine - Comprehensive Guide

**Production-grade backtesting engine with walk-forward optimization, Monte Carlo simulation, and stress testing.**

---

## Table of Contents

1. [Overview](#overview)
2. [Quick Start](#quick-start)
3. [Core Components](#core-components)
4. [Usage Examples](#usage-examples)
5. [Advanced Features](#advanced-features)
6. [Best Practices](#best-practices)
7. [API Reference](#api-reference)

---

## Overview

The AxiomFX backtesting engine provides institutional-quality tools for strategy validation and optimization:

### Key Features

- **Vectorized Backtesting**: Fast execution using VectorBT (100x faster than loops)
- **Walk-Forward Optimization**: Out-of-sample validation to prevent overfitting
- **Monte Carlo Simulation**: Risk analysis with 1000+ simulations
- **Parameter Optimization**: Grid search, random search, genetic algorithms, Bayesian optimization
- **Performance Analysis**: Deep dive into trade patterns, time-of-day, pair-specific performance
- **Stress Testing**: Test on historical crisis events (Swiss Franc 2015, COVID crash, etc.)

### Performance Targets

| Metric | Target |
|--------|--------|
| Backtest Speed | 10 years of data in < 60 seconds |
| Monte Carlo | 1,000 simulations in < 5 minutes |
| Accuracy | No lookahead bias (verified by tests) |
| Reproducibility | Seed control for consistent results |

---

## Quick Start

### 1. Basic Backtest

```python
from core.backtester import Backtester
from strategies.confluence_flow import ConfluenceFlowStrategy
import yaml

# Load configuration
with open('config/strategies.yaml') as f:
    config = yaml.safe_load(f)

# Initialize backtester
backtester = Backtester(config['backtesting'])

# Create strategy
strategy = ConfluenceFlowStrategy(config['confluence_flow'])

# Load your OHLCV data
ohlcv_data = {
    'EURUSD': pd.read_parquet('data/processed/EURUSD.parquet'),
    'GBPUSD': pd.read_parquet('data/processed/GBPUSD.parquet')
}

# Run backtest
result = backtester.run_backtest(
    strategy=strategy,
    ohlcv_data=ohlcv_data,
    pairs=['EURUSD', 'GBPUSD']
)

# Print results
print(result.summary())
print(f"Sharpe Ratio: {result.metrics['sharpe_ratio']:.2f}")
print(f"Max Drawdown: {result.metrics['max_drawdown']:.2%}")

# Plot results
result.plot_equity_curve('equity_curve.png')
result.plot_monthly_returns('monthly_returns.png')
```

### 2. CLI Usage

```bash
# Simple backtest
python scripts/run_backtest_example.py \
    --mode backtest \
    --strategy confluence_flow \
    --pairs EURUSD,GBPUSD \
    --start 2020-01-01 \
    --end 2024-12-31 \
    --output results/

# Walk-forward optimization
python scripts/run_backtest_example.py \
    --mode walk-forward \
    --strategy confluence_flow \
    --pairs EURUSD \
    --output results/wf/

# Monte Carlo simulation
python scripts/run_backtest_example.py \
    --mode monte-carlo \
    --strategy confluence_flow \
    --pairs EURUSD \
    --output results/mc/

# Performance analysis
python scripts/run_backtest_example.py \
    --mode analysis \
    --strategy confluence_flow \
    --pairs EURUSD,GBPUSD \
    --output results/analysis/

# Stress testing
python scripts/run_backtest_example.py \
    --mode stress-test \
    --strategy confluence_flow \
    --pairs EURUSD \
    --output results/stress/
```

---

## Core Components

### 1. Backtester (`core/backtester.py`)

Main backtesting engine with VectorBT integration.

**Key Features:**
- Vectorized signal generation
- Realistic slippage modeling (0.5-1.0 pips)
- Commission modeling (broker-specific)
- Comprehensive performance metrics
- Equity curve visualization

**Example:**

```python
backtester = Backtester({
    'initial_capital': 100000,
    'start_date': '2020-01-01',
    'end_date': '2024-12-31',
    'slippage': {'model': 'dynamic', 'dynamic_multiplier': 0.5},
    'commission': {'type': 'per_trade', 'amount': 5.0}
})

result = backtester.run_backtest(strategy, ohlcv_data, pairs)
```

### 2. Walk-Forward Optimizer (`core/walk_forward.py`)

Prevents overfitting by optimizing on in-sample data and validating on out-of-sample data.

**Process:**
1. Split data into train/test windows (6 months train, 1 month test)
2. Optimize parameters on training data
3. Test on out-of-sample data
4. Roll forward and repeat
5. Combine all OOS results

**Example:**

```python
from core.walk_forward import WalkForwardOptimizer

optimizer = WalkForwardOptimizer(
    backtester=backtester,
    train_months=6,
    test_months=1,
    anchored=False  # Rolling window
)

# Define parameter ranges
param_ranges = {
    'atr_multiplier': {'min': 1.0, 'max': 2.0, 'step': 0.1},
    'min_confluence_score': {'min': 2, 'max': 4, 'step': 1}
}

result = optimizer.optimize(
    strategy_class=ConfluenceFlowStrategy,
    base_config=strategy_config,
    param_ranges=param_ranges,
    ohlcv_data=ohlcv_data,
    pairs=['EURUSD'],
    objective_metric='sharpe_ratio'
)

print(result.summary())
print(f"IS/OOS Ratio: {result.is_oos_ratio:.2f}")  # Should be < 1.5 to avoid overfitting

# Plot results
result.plot_windows('wf_windows.png')
result.plot_is_vs_oos('wf_is_vs_oos.png')
```

### 3. Monte Carlo Simulator (`core/monte_carlo.py`)

Tests strategy robustness by randomizing trade order and calculating risk metrics.

**Methods:**
- **Shuffle**: Randomize trade order
- **Bootstrap**: Sample trades with replacement
- **Parametric**: Fit distribution and sample

**Example:**

```python
from core.monte_carlo import MonteCarloSimulator

simulator = MonteCarloSimulator(
    initial_capital=100000,
    drawdown_limit=0.20,
    random_seed=42  # For reproducibility
)

mc_result = simulator.simulate(
    trades=backtest_result.trades,
    num_simulations=1000,
    method='shuffle',
    confidence_level=0.95
)

print(mc_result.summary())
print(f"Risk of Ruin: {mc_result.risk_of_ruin:.2%}")
print(f"Expected Max DD: {mc_result.metrics['expected_max_dd']:.2%}")

# Plot results
mc_result.plot_equity_fan('mc_equity_fan.png')
mc_result.plot_drawdown_distribution('mc_drawdown.png')
mc_result.plot_returns_distribution('mc_returns.png')
```

### 4. Parameter Optimizer (`core/optimizer.py`)

Finds optimal parameter combinations using various methods.

**Methods:**
- **Grid Search**: Exhaustive search (best for small parameter spaces)
- **Random Search**: Random sampling (faster for large spaces)
- **Genetic Algorithm**: Evolutionary optimization (good for complex landscapes)
- **Bayesian Optimization**: Sequential model-based (most efficient)

**Example:**

```python
from core.optimizer import ParameterOptimizer

optimizer = ParameterOptimizer(
    backtester=backtester,
    strategy_class=ConfluenceFlowStrategy,
    base_config=strategy_config
)

# Grid search
result = optimizer.optimize(
    param_ranges={
        'atr_multiplier': {'min': 1.0, 'max': 2.0, 'step': 0.2},
        'min_rr_ratio': {'min': 2.0, 'max': 4.0, 'step': 0.5}
    },
    ohlcv_data=ohlcv_data,
    pairs=['EURUSD'],
    objective_metric='sharpe_ratio',
    method='grid_search',
    constraints={
        'max_drawdown': (0, 0.15),  # Max 15% drawdown
        'total_trades': (50, float('inf'))  # Min 50 trades
    }
)

print(result.summary())
print(f"Best params: {result.best_params}")

# Plot parameter importance
result.plot_parameter_importance('param_importance.png')
result.plot_heatmap('atr_multiplier', 'min_rr_ratio', 'sharpe_ratio')
```

### 5. Performance Analyzer (`core/performance_analyzer.py`)

Deep dive into strategy performance across multiple dimensions.

**Analysis Types:**
- Trade-by-trade statistics
- Time-of-day patterns
- Day-of-week patterns
- Session performance (Asian/London/NY)
- Pair-specific performance
- Win/loss streak patterns

**Example:**

```python
from core.performance_analyzer import PerformanceAnalyzer

analyzer = PerformanceAnalyzer()

report = analyzer.analyze(
    trades=backtest_result.trades,
    equity_curve=backtest_result.equity_curve
)

# Generate text report
report_text = analyzer.generate_report(report)
print(report_text)

# Check best trading times
print(f"Best hour: {report.time_analysis['best_hour']}:00 UTC")
print(f"Best day: {report.time_analysis['best_day']}")
print(f"Best pair: {report.pair_analysis['best_pair']}")

# Plot detailed analysis
analyzer.plot_trade_distribution(trades, 'trade_dist.png')
analyzer.plot_time_analysis(trades, 'time_analysis.png')
analyzer.plot_pair_analysis(trades, 'pair_analysis.png')
```

### 6. Stress Tester (`core/stress_tester.py`)

Tests strategy on historical crisis events and extreme scenarios.

**Crisis Events:**
- Swiss Franc Unpegging (2015)
- Brexit Vote (2016)
- COVID-19 Crash (2020)
- USD Surge (2022)
- Sterling Flash Crash (2016)

**Stress Scenarios:**
- Volatility stress (1.5x, 2x, 3x normal)
- Spread stress (wider bid-ask spreads)
- Gap scenarios (weekend gaps, flash crashes)

**Example:**

```python
from core.stress_tester import StressTester

stress_tester = StressTester(
    backtester=backtester,
    survival_threshold=-0.20  # -20% max loss
)

# Test on historical crises
report = stress_tester.run_stress_tests(
    strategy=strategy,
    ohlcv_data=ohlcv_data,
    pairs=['EURUSD', 'GBPUSD'],
    events=['covid_crash_2020', 'brexit_2016', 'swiss_franc_2015']
)

# Print results
for result in report.results:
    print(result.summary())

print(f"\nSurvival Rate: {report.aggregate_metrics['survival_rate']:.0%}")
print(f"Worst Event: {report.worst_event}")

# Print recommendations
print("\nRecommendations:")
for rec in report.recommendations:
    print(f"  {rec}")

# Test volatility stress
vol_results = stress_tester.test_volatility_stress(
    strategy=strategy,
    ohlcv_data=ohlcv_data,
    pairs=['EURUSD'],
    volatility_multipliers=[1.5, 2.0, 3.0]
)

# Test spread stress
spread_results = stress_tester.test_spread_stress(
    strategy=strategy,
    ohlcv_data=ohlcv_data,
    pairs=['EURUSD'],
    spread_multipliers=[2.0, 3.0, 5.0]
)
```

---

## Advanced Features

### 1. Regime-Aware Backtesting

Filter trades based on market regime:

```python
from core.regime_filter import RegimeFilter

# Detect regimes
regime_filter = RegimeFilter(config['regime_detection'])

regime_states = {}
for pair, ohlcv in ohlcv_data.items():
    regime_states[pair] = regime_filter.detect_regime(ohlcv, method='hmm')

# Run backtest with regime filtering
result = backtester.run_backtest(
    strategy=strategy,
    ohlcv_data=ohlcv_data,
    pairs=pairs,
    regime_states=regime_states  # Pass regime states
)
```

### 2. Multi-Objective Optimization

Optimize multiple metrics simultaneously:

```python
# Define custom objective function
def multi_objective(metrics):
    sharpe = metrics.get('sharpe_ratio', 0)
    dd = metrics.get('max_drawdown', 1)
    win_rate = metrics.get('win_rate', 0)
    
    # Maximize sharpe and win rate, minimize drawdown
    score = sharpe * win_rate * (1 - dd)
    return score

# Note: This would require extending the optimizer
# For now, use constraints to enforce multiple criteria
```

### 3. Capital Requirements Estimation

Estimate required capital for target success probability:

```python
capital_requirements = simulator.estimate_capital_requirements(
    trades=backtest_result.trades,
    target_probability=0.95,  # 95% success rate
    num_simulations=1000
)

print(f"Required Capital: ${capital_requirements['required_capital']:,.2f}")
print(f"For: {capital_requirements['achieved_probability']:.1%} success rate")
```

### 4. Custom Metrics

Add custom performance metrics:

```python
# In your strategy or analyzer
def calculate_custom_metric(trades, equity_curve):
    # Example: Ulcer Index (alternative to drawdown)
    drawdown = (equity_curve - equity_curve.expanding().max()) / equity_curve.expanding().max()
    ulcer_index = np.sqrt((drawdown ** 2).mean())
    return ulcer_index

# Add to metrics dict
result.metrics['ulcer_index'] = calculate_custom_metric(
    result.trades, 
    result.equity_curve
)
```

---

## Best Practices

### 1. Avoiding Overfitting

- ✅ Use walk-forward optimization (IS/OOS ratio < 1.5)
- ✅ Test on multiple time periods
- ✅ Validate on different pairs
- ✅ Use Monte Carlo to test robustness
- ✅ Keep parameter ranges reasonable
- ❌ Don't optimize on full dataset
- ❌ Don't use too many parameters
- ❌ Don't cherry-pick time periods

### 2. Data Quality

- ✅ Use tick data or M1 bars
- ✅ Include realistic slippage (0.5-1.0 pips)
- ✅ Model spread variations (wider during off-hours)
- ✅ Include commission costs
- ✅ Handle gaps (weekends, holidays)
- ❌ Don't use only EOD data for intraday strategies
- ❌ Don't ignore transaction costs

### 3. Performance Validation

- ✅ Minimum 3 years of data
- ✅ Sharpe ratio > 1.2
- ✅ Max drawdown < 15%
- ✅ Win rate > 40%
- ✅ Profit factor > 1.5
- ✅ 100+ trades for statistical significance
- ❌ Don't trust results with < 50 trades
- ❌ Don't ignore drawdown duration

### 4. Risk Management

- ✅ Risk 1% per trade maximum
- ✅ Test with Monte Carlo (1000+ simulations)
- ✅ Stress test on crisis periods
- ✅ Set circuit breakers (daily loss limit)
- ✅ Use volatility-adjusted position sizing
- ❌ Don't risk > 2% per trade
- ❌ Don't ignore correlation between pairs

### 5. Paper Trading Validation

Before going live:

1. Run 90-day minimum paper trading
2. Compare paper results to backtest (±20% tolerance)
3. Verify execution quality (slippage, fills)
4. Test during different market conditions
5. Gradually ramp up capital (25% → 50% → 75% → 100%)

---

## API Reference

### Backtester

```python
Backtester(config: Dict)
    .run_backtest(strategy, ohlcv_data, pairs, regime_states=None) -> BacktestResult
```

### WalkForwardOptimizer

```python
WalkForwardOptimizer(backtester, train_months, test_months, anchored)
    .optimize(strategy_class, base_config, param_ranges, ohlcv_data, pairs, 
              objective_metric) -> WalkForwardResult
```

### MonteCarloSimulator

```python
MonteCarloSimulator(initial_capital, drawdown_limit, random_seed)
    .simulate(trades, num_simulations, method, confidence_level) -> MonteCarloResult
    .estimate_capital_requirements(trades, target_probability, num_simulations) -> Dict
```

### ParameterOptimizer

```python
ParameterOptimizer(backtester, strategy_class, base_config)
    .optimize(param_ranges, ohlcv_data, pairs, objective_metric, method, 
              constraints, n_jobs) -> OptimizationResult
```

### PerformanceAnalyzer

```python
PerformanceAnalyzer()
    .analyze(trades, equity_curve) -> PerformanceReport
    .generate_report(report, output_path) -> str
    .plot_trade_distribution(trades, save_path)
    .plot_time_analysis(trades, save_path)
    .plot_pair_analysis(trades, save_path)
```

### StressTester

```python
StressTester(backtester, survival_threshold)
    .run_stress_tests(strategy, ohlcv_data, pairs, events) -> StressTestReport
    .test_volatility_stress(strategy, ohlcv_data, pairs, multipliers) -> Dict
    .test_spread_stress(strategy, ohlcv_data, pairs, multipliers) -> Dict
    .test_gap_scenarios(strategy, ohlcv_data, pairs, gap_sizes) -> Dict
```

---

## Troubleshooting

### Issue: Backtest too slow

**Solutions:**
- Reduce data frequency (use 4H instead of 1H)
- Test on fewer pairs initially
- Use VectorBT's optimization features
- Implement Numba JIT for hot paths

### Issue: No trades generated

**Check:**
- Strategy signal generation logic
- Data has enough history for indicators
- Regime filter not blocking all trades
- Entry conditions not too strict

### Issue: Unrealistic results

**Check:**
- Slippage and commission included
- No lookahead bias in signals
- Realistic position sizing
- Proper stop loss execution

### Issue: High IS/OOS ratio (> 1.5)

**Solutions:**
- Reduce number of optimized parameters
- Use longer training periods
- Add robustness constraints
- Test on different pairs

---

## Performance Benchmarks

On a modern laptop (M1 MacBook Pro):

| Task | Data | Performance |
|------|------|-------------|
| Simple Backtest | 5 years, 4H bars | 10 seconds |
| Walk-Forward (10 windows) | 5 years | 3 minutes |
| Monte Carlo (1000 sims) | 100 trades | 30 seconds |
| Grid Search (100 combos) | 5 years | 15 minutes |
| Stress Test (6 events) | 10 years | 2 minutes |

---

## Support

For issues or questions:
- GitHub Issues: [github.com/axiomfx/issues](https://github.com/axiomfx/issues)
- Documentation: [docs.axiomfx.com](https://docs.axiomfx.com)
- Discord: [discord.gg/axiomfx](https://discord.gg/axiomfx)

---

**Built with ❤️ for quantitative traders**
