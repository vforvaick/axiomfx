"""
Parameter Optimization Engine.

Optimizes strategy parameters using various methods:
- Grid search
- Random search  
- Genetic algorithms
- Bayesian optimization
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Callable, Any
import warnings
from itertools import product
from concurrent.futures import ProcessPoolExecutor, as_completed

import pandas as pd
import numpy as np
from tqdm import tqdm
import matplotlib.pyplot as plt
import seaborn as sns

from core.backtester import Backtester, BacktestResult

warnings.filterwarnings('ignore')


@dataclass
class OptimizationResult:
    """
    Results from parameter optimization.
    
    Attributes:
        best_params: Best parameter combination found
        best_performance: Performance metrics for best parameters
        all_results: DataFrame of all tested parameter combinations
        optimization_time: Time taken for optimization
    """
    best_params: Dict
    best_performance: Dict
    all_results: pd.DataFrame
    optimization_time: float = 0.0
    
    def plot_heatmap(
        self,
        param1: str,
        param2: str,
        metric: str = 'sharpe_ratio',
        save_path: Optional[str] = None
    ) -> None:
        """Plot heatmap of optimization results for two parameters."""
        if param1 not in self.all_results.columns or param2 not in self.all_results.columns:
            print(f"Parameters {param1} or {param2} not found in results")
            return
        
        # Pivot data for heatmap
        pivot = self.all_results.pivot_table(
            values=metric,
            index=param1,
            columns=param2,
            aggfunc='mean'
        )
        
        fig, ax = plt.subplots(figsize=(12, 8))
        sns.heatmap(pivot, annot=True, fmt='.2f', cmap='RdYlGn', 
                   center=0, cbar_kws={'label': metric}, ax=ax)
        ax.set_title(f'{metric} Heatmap', fontsize=14, fontweight='bold')
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_parameter_importance(
        self,
        metric: str = 'sharpe_ratio',
        save_path: Optional[str] = None
    ) -> None:
        """Plot parameter importance based on correlation with metric."""
        fig, ax = plt.subplots(figsize=(10, 6))
        
        # Calculate correlation with metric
        param_cols = [c for c in self.all_results.columns 
                     if c not in [metric, 'optimization_time']]
        
        correlations = {}
        for param in param_cols:
            try:
                corr = self.all_results[[param, metric]].corr().iloc[0, 1]
                correlations[param] = abs(corr)
            except:
                pass
        
        # Sort by importance
        sorted_params = sorted(correlations.items(), key=lambda x: x[1], reverse=True)
        params, importances = zip(*sorted_params)
        
        # Plot
        ax.barh(params, importances, color='steelblue')
        ax.set_xlabel('Absolute Correlation with ' + metric, fontsize=12)
        ax.set_title('Parameter Importance', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
    
    def summary(self) -> str:
        """Generate summary report."""
        lines = [
            "=" * 60,
            "OPTIMIZATION RESULTS",
            "=" * 60,
            "",
            "Best Parameters:",
        ]
        
        for param, value in self.best_params.items():
            lines.append(f"  {param}: {value}")
        
        lines.append("")
        lines.append("Best Performance:")
        for metric, value in self.best_performance.items():
            if isinstance(value, float):
                lines.append(f"  {metric}: {value:.4f}")
            else:
                lines.append(f"  {metric}: {value}")
        
        lines.append("")
        lines.append(f"Total Combinations Tested: {len(self.all_results)}")
        lines.append(f"Optimization Time: {self.optimization_time:.2f}s")
        lines.append("")
        lines.append("=" * 60)
        
        return "\n".join(lines)


class ParameterOptimizer:
    """
    Parameter optimization engine.
    
    Supports multiple optimization methods:
    - Grid search: Exhaustive search over parameter grid
    - Random search: Random sampling from parameter space
    - Genetic algorithm: Evolutionary optimization
    - Bayesian optimization: Sequential model-based optimization
    """
    
    def __init__(
        self,
        backtester: Backtester,
        strategy_class,
        base_config: Dict
    ):
        """
        Initialize parameter optimizer.
        
        Args:
            backtester: Backtester instance
            strategy_class: Strategy class to optimize
            base_config: Base configuration for strategy
        """
        self.backtester = backtester
        self.strategy_class = strategy_class
        self.base_config = base_config
    
    def optimize(
        self,
        param_ranges: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str = 'sharpe_ratio',
        method: str = 'grid_search',
        constraints: Optional[Dict] = None,
        n_jobs: int = 1,
        **kwargs
    ) -> OptimizationResult:
        """
        Optimize strategy parameters.
        
        Args:
            param_ranges: Dictionary of parameter ranges
            ohlcv_data: OHLCV data by pair
            pairs: List of pairs to trade
            objective_metric: Metric to optimize
            method: Optimization method
            constraints: Performance constraints
            n_jobs: Number of parallel jobs
            **kwargs: Method-specific parameters
            
        Returns:
            OptimizationResult with best parameters and results
        """
        import time
        start_time = time.time()
        
        print(f"Starting optimization using {method}...")
        print(f"Parameter ranges: {param_ranges}")
        print(f"Objective: Maximize {objective_metric}")
        
        if method == 'grid_search':
            result = self._grid_search(
                param_ranges, ohlcv_data, pairs, 
                objective_metric, constraints, n_jobs
            )
        elif method == 'random_search':
            result = self._random_search(
                param_ranges, ohlcv_data, pairs,
                objective_metric, constraints, n_jobs,
                **kwargs
            )
        elif method == 'genetic':
            result = self._genetic_algorithm(
                param_ranges, ohlcv_data, pairs,
                objective_metric, constraints,
                **kwargs
            )
        elif method == 'bayesian':
            result = self._bayesian_optimization(
                param_ranges, ohlcv_data, pairs,
                objective_metric, constraints,
                **kwargs
            )
        else:
            raise ValueError(f"Unknown optimization method: {method}")
        
        optimization_time = time.time() - start_time
        result.optimization_time = optimization_time
        
        print(f"\nOptimization complete in {optimization_time:.2f}s")
        print(f"Best {objective_metric}: {result.best_performance.get(objective_metric, 0):.4f}")
        
        return result
    
    def _grid_search(
        self,
        param_ranges: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str,
        constraints: Optional[Dict],
        n_jobs: int
    ) -> OptimizationResult:
        """
        Grid search optimization.
        
        Tests all combinations of parameters.
        """
        # Generate parameter grid
        param_grid = self._generate_parameter_grid(param_ranges)
        
        print(f"Testing {len(param_grid)} parameter combinations...")
        
        # Test all combinations
        results = []
        
        if n_jobs > 1:
            # Parallel execution
            with ProcessPoolExecutor(max_workers=n_jobs) as executor:
                futures = []
                for params in param_grid:
                    future = executor.submit(
                        self._evaluate_parameters,
                        params, ohlcv_data, pairs, objective_metric, constraints
                    )
                    futures.append((params, future))
                
                for params, future in tqdm(futures, desc="Evaluating"):
                    try:
                        result = future.result(timeout=300)  # 5 min timeout
                        results.append(result)
                    except Exception as e:
                        print(f"Error evaluating {params}: {e}")
        else:
            # Sequential execution
            for params in tqdm(param_grid, desc="Evaluating"):
                try:
                    result = self._evaluate_parameters(
                        params, ohlcv_data, pairs, objective_metric, constraints
                    )
                    results.append(result)
                except Exception as e:
                    print(f"Error evaluating {params}: {e}")
        
        # Convert to DataFrame
        results_df = pd.DataFrame(results)
        
        # Find best parameters
        valid_results = results_df[results_df[objective_metric].notna()]
        
        if len(valid_results) == 0:
            raise ValueError("No valid results found")
        
        best_idx = valid_results[objective_metric].idxmax()
        best_row = valid_results.loc[best_idx]
        
        # Extract best params and performance
        param_names = list(param_ranges.keys())
        best_params = {p: best_row[p] for p in param_names}
        best_performance = {k: v for k, v in best_row.items() if k not in param_names}
        
        return OptimizationResult(
            best_params=best_params,
            best_performance=best_performance,
            all_results=results_df
        )
    
    def _random_search(
        self,
        param_ranges: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str,
        constraints: Optional[Dict],
        n_jobs: int,
        n_iterations: int = 100,
        **kwargs
    ) -> OptimizationResult:
        """
        Random search optimization.
        
        Randomly samples from parameter space.
        """
        print(f"Testing {n_iterations} random parameter combinations...")
        
        # Generate random parameter combinations
        param_samples = self._sample_parameters(param_ranges, n_iterations)
        
        # Evaluate samples
        results = []
        
        for params in tqdm(param_samples, desc="Evaluating"):
            try:
                result = self._evaluate_parameters(
                    params, ohlcv_data, pairs, objective_metric, constraints
                )
                results.append(result)
            except Exception as e:
                print(f"Error evaluating {params}: {e}")
        
        # Convert to DataFrame and find best
        results_df = pd.DataFrame(results)
        valid_results = results_df[results_df[objective_metric].notna()]
        
        if len(valid_results) == 0:
            raise ValueError("No valid results found")
        
        best_idx = valid_results[objective_metric].idxmax()
        best_row = valid_results.loc[best_idx]
        
        param_names = list(param_ranges.keys())
        best_params = {p: best_row[p] for p in param_names}
        best_performance = {k: v for k, v in best_row.items() if k not in param_names}
        
        return OptimizationResult(
            best_params=best_params,
            best_performance=best_performance,
            all_results=results_df
        )
    
    def _genetic_algorithm(
        self,
        param_ranges: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str,
        constraints: Optional[Dict],
        population_size: int = 20,
        generations: int = 10,
        mutation_rate: float = 0.1,
        crossover_rate: float = 0.7,
        **kwargs
    ) -> OptimizationResult:
        """
        Genetic algorithm optimization.
        
        Uses evolutionary approach with selection, crossover, and mutation.
        """
        print(f"Running genetic algorithm: {generations} generations, population {population_size}")
        
        # Initialize population
        population = self._sample_parameters(param_ranges, population_size)
        
        all_results = []
        best_individual = None
        best_fitness = float('-inf')
        
        for gen in range(generations):
            print(f"\nGeneration {gen + 1}/{generations}")
            
            # Evaluate population
            fitness_scores = []
            
            for params in tqdm(population, desc="Evaluating population"):
                try:
                    result = self._evaluate_parameters(
                        params, ohlcv_data, pairs, objective_metric, constraints
                    )
                    fitness = result.get(objective_metric, float('-inf'))
                    fitness_scores.append(fitness)
                    all_results.append(result)
                    
                    # Track best
                    if fitness > best_fitness:
                        best_fitness = fitness
                        best_individual = params.copy()
                        
                except Exception as e:
                    fitness_scores.append(float('-inf'))
            
            print(f"  Best fitness: {best_fitness:.4f}")
            
            # Selection (tournament)
            selected = self._tournament_selection(
                population, fitness_scores, population_size
            )
            
            # Crossover
            offspring = []
            for i in range(0, len(selected), 2):
                if i + 1 < len(selected):
                    if np.random.random() < crossover_rate:
                        child1, child2 = self._crossover(
                            selected[i], selected[i+1], param_ranges
                        )
                        offspring.extend([child1, child2])
                    else:
                        offspring.extend([selected[i], selected[i+1]])
                else:
                    offspring.append(selected[i])
            
            # Mutation
            population = []
            for individual in offspring:
                if np.random.random() < mutation_rate:
                    mutated = self._mutate(individual, param_ranges)
                    population.append(mutated)
                else:
                    population.append(individual)
        
        # Final evaluation
        results_df = pd.DataFrame(all_results)
        
        param_names = list(param_ranges.keys())
        best_performance = self._evaluate_parameters(
            best_individual, ohlcv_data, pairs, objective_metric, constraints
        )
        
        return OptimizationResult(
            best_params=best_individual,
            best_performance=best_performance,
            all_results=results_df
        )
    
    def _bayesian_optimization(
        self,
        param_ranges: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str,
        constraints: Optional[Dict],
        n_iterations: int = 50,
        n_initial: int = 10,
        **kwargs
    ) -> OptimizationResult:
        """
        Bayesian optimization using Gaussian processes.
        
        Sequentially selects promising parameters based on acquisition function.
        """
        try:
            from sklearn.gaussian_process import GaussianProcessRegressor
            from sklearn.gaussian_process.kernels import Matern
            from scipy.stats import norm
        except ImportError:
            print("Warning: scikit-learn required for Bayesian optimization")
            print("Falling back to random search")
            return self._random_search(
                param_ranges, ohlcv_data, pairs, objective_metric,
                constraints, 1, n_iterations
            )
        
        print(f"Running Bayesian optimization: {n_iterations} iterations")
        
        # Initial random samples
        X_samples = []
        y_samples = []
        all_results = []
        
        print(f"Initial random sampling: {n_initial} points")
        initial_params = self._sample_parameters(param_ranges, n_initial)
        
        for params in tqdm(initial_params, desc="Initial evaluation"):
            try:
                result = self._evaluate_parameters(
                    params, ohlcv_data, pairs, objective_metric, constraints
                )
                
                X_samples.append(self._params_to_array(params, param_ranges))
                y_samples.append(result.get(objective_metric, 0))
                all_results.append(result)
                
            except Exception as e:
                print(f"Error: {e}")
        
        # Optimization loop
        for i in range(n_iterations - n_initial):
            print(f"\nIteration {i + 1 + n_initial}/{n_iterations}")
            
            # Fit GP model
            gp = GaussianProcessRegressor(
                kernel=Matern(nu=2.5),
                n_restarts_optimizer=10,
                normalize_y=True
            )
            gp.fit(np.array(X_samples), np.array(y_samples))
            
            # Find next point using acquisition function
            next_params = self._acquisition_function(
                gp, param_ranges, X_samples, method='ei'
            )
            
            # Evaluate
            try:
                result = self._evaluate_parameters(
                    next_params, ohlcv_data, pairs, objective_metric, constraints
                )
                
                X_samples.append(self._params_to_array(next_params, param_ranges))
                y_samples.append(result.get(objective_metric, 0))
                all_results.append(result)
                
                print(f"  {objective_metric}: {result.get(objective_metric, 0):.4f}")
                
            except Exception as e:
                print(f"Error: {e}")
        
        # Find best
        results_df = pd.DataFrame(all_results)
        valid_results = results_df[results_df[objective_metric].notna()]
        
        best_idx = valid_results[objective_metric].idxmax()
        best_row = valid_results.loc[best_idx]
        
        param_names = list(param_ranges.keys())
        best_params = {p: best_row[p] for p in param_names}
        best_performance = {k: v for k, v in best_row.items() if k not in param_names}
        
        return OptimizationResult(
            best_params=best_params,
            best_performance=best_performance,
            all_results=results_df
        )
    
    def _evaluate_parameters(
        self,
        params: Dict,
        ohlcv_data: Dict[str, pd.DataFrame],
        pairs: List[str],
        objective_metric: str,
        constraints: Optional[Dict]
    ) -> Dict:
        """Evaluate a single parameter combination."""
        # Create strategy with parameters
        config = {**self.base_config, **params}
        strategy = self.strategy_class(config)
        
        # Run backtest
        result = self.backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=ohlcv_data,
            pairs=pairs
        )
        
        # Check constraints
        if constraints:
            for metric, (min_val, max_val) in constraints.items():
                value = result.metrics.get(metric, 0)
                if value < min_val or value > max_val:
                    # Penalize constraint violation
                    result.metrics[objective_metric] = float('-inf')
                    break
        
        # Combine params and metrics
        return {**params, **result.metrics}
    
    def _generate_parameter_grid(self, param_ranges: Dict) -> List[Dict]:
        """Generate all combinations of parameters."""
        param_names = list(param_ranges.keys())
        param_values = []
        
        for param, range_def in param_ranges.items():
            if isinstance(range_def, dict):
                # Range with min/max/step
                min_val = range_def['min']
                max_val = range_def['max']
                step = range_def.get('step', (max_val - min_val) / 10)
                
                if isinstance(min_val, int) and isinstance(max_val, int):
                    values = list(range(int(min_val), int(max_val) + 1, int(step)))
                else:
                    values = list(np.arange(min_val, max_val + step, step))
                    
                param_values.append(values)
            else:
                # List of values
                param_values.append(range_def)
        
        # Generate all combinations
        combinations = list(product(*param_values))
        grid = [dict(zip(param_names, combo)) for combo in combinations]
        
        return grid
    
    def _sample_parameters(
        self,
        param_ranges: Dict,
        n_samples: int
    ) -> List[Dict]:
        """Sample random parameter combinations."""
        samples = []
        
        for _ in range(n_samples):
            sample = {}
            
            for param, range_def in param_ranges.items():
                if isinstance(range_def, dict):
                    min_val = range_def['min']
                    max_val = range_def['max']
                    
                    if isinstance(min_val, int) and isinstance(max_val, int):
                        value = np.random.randint(min_val, max_val + 1)
                    else:
                        value = np.random.uniform(min_val, max_val)
                        
                    sample[param] = value
                else:
                    sample[param] = np.random.choice(range_def)
            
            samples.append(sample)
        
        return samples
    
    def _tournament_selection(
        self,
        population: List[Dict],
        fitness_scores: List[float],
        n_select: int,
        tournament_size: int = 3
    ) -> List[Dict]:
        """Tournament selection for genetic algorithm."""
        selected = []
        
        for _ in range(n_select):
            # Random tournament
            indices = np.random.choice(len(population), tournament_size, replace=False)
            tournament_fitness = [fitness_scores[i] for i in indices]
            winner_idx = indices[np.argmax(tournament_fitness)]
            
            selected.append(population[winner_idx].copy())
        
        return selected
    
    def _crossover(
        self,
        parent1: Dict,
        parent2: Dict,
        param_ranges: Dict
    ) -> Tuple[Dict, Dict]:
        """Crossover operation for genetic algorithm."""
        child1 = parent1.copy()
        child2 = parent2.copy()
        
        # Single-point crossover
        params = list(param_ranges.keys())
        crossover_point = np.random.randint(1, len(params))
        
        for i in range(crossover_point, len(params)):
            param = params[i]
            child1[param] = parent2[param]
            child2[param] = parent1[param]
        
        return child1, child2
    
    def _mutate(
        self,
        individual: Dict,
        param_ranges: Dict,
        mutation_strength: float = 0.1
    ) -> Dict:
        """Mutation operation for genetic algorithm."""
        mutated = individual.copy()
        
        # Mutate one random parameter
        param = np.random.choice(list(param_ranges.keys()))
        range_def = param_ranges[param]
        
        if isinstance(range_def, dict):
            min_val = range_def['min']
            max_val = range_def['max']
            current = individual[param]
            
            # Add random noise
            if isinstance(min_val, int):
                mutation = np.random.randint(-1, 2)
                mutated[param] = np.clip(current + mutation, min_val, max_val)
            else:
                range_width = max_val - min_val
                mutation = np.random.normal(0, range_width * mutation_strength)
                mutated[param] = np.clip(current + mutation, min_val, max_val)
        else:
            # Random choice from list
            mutated[param] = np.random.choice(range_def)
        
        return mutated
    
    def _params_to_array(self, params: Dict, param_ranges: Dict) -> np.ndarray:
        """Convert parameter dict to normalized array."""
        array = []
        
        for param, range_def in param_ranges.items():
            value = params[param]
            
            if isinstance(range_def, dict):
                min_val = range_def['min']
                max_val = range_def['max']
                normalized = (value - min_val) / (max_val - min_val)
            else:
                normalized = range_def.index(value) / len(range_def)
            
            array.append(normalized)
        
        return np.array(array)
    
    def _array_to_params(
        self,
        array: np.ndarray,
        param_ranges: Dict
    ) -> Dict:
        """Convert normalized array back to parameter dict."""
        params = {}
        
        for i, (param, range_def) in enumerate(param_ranges.items()):
            normalized = array[i]
            
            if isinstance(range_def, dict):
                min_val = range_def['min']
                max_val = range_def['max']
                value = min_val + normalized * (max_val - min_val)
                
                if isinstance(min_val, int):
                    value = int(round(value))
                    
                params[param] = value
            else:
                idx = int(round(normalized * (len(range_def) - 1)))
                params[param] = range_def[idx]
        
        return params
    
    def _acquisition_function(
        self,
        gp,
        param_ranges: Dict,
        X_samples: List,
        method: str = 'ei',
        n_candidates: int = 1000
    ) -> Dict:
        """
        Acquisition function for Bayesian optimization.
        
        Methods:
        - ei: Expected Improvement
        - ucb: Upper Confidence Bound
        - pi: Probability of Improvement
        """
        # Generate candidate points
        candidates = self._sample_parameters(param_ranges, n_candidates)
        X_candidates = np.array([
            self._params_to_array(c, param_ranges) for c in candidates
        ])
        
        # Predict with GP
        mu, sigma = gp.predict(X_candidates, return_std=True)
        
        if method == 'ei':
            # Expected Improvement
            best_y = max([y for y in gp.y_train_])
            
            with np.errstate(divide='warn'):
                improvement = mu - best_y
                Z = improvement / (sigma + 1e-9)
                
                from scipy.stats import norm
                ei = improvement * norm.cdf(Z) + sigma * norm.pdf(Z)
                ei[sigma == 0] = 0.0
                
            best_idx = np.argmax(ei)
            
        elif method == 'ucb':
            # Upper Confidence Bound
            kappa = 2.0
            ucb = mu + kappa * sigma
            best_idx = np.argmax(ucb)
            
        else:
            raise ValueError(f"Unknown acquisition method: {method}")
        
        return candidates[best_idx]
