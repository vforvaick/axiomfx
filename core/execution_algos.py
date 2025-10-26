"""
Execution Algorithms for Order Splitting and Optimization.

Implements:
- TWAP (Time-Weighted Average Price)
- VWAP (Volume-Weighted Average Price)
- Iceberg Orders (hide true size)
- Sniper (immediate execution)
- Slippage minimization
- Market impact reduction
"""

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
from loguru import logger
import numpy as np


@dataclass
class ExecutionSlice:
    """Represents a slice of an order to execute."""
    slice_id: int
    size: float
    scheduled_time: datetime
    max_price: Optional[float] = None
    min_price: Optional[float] = None
    executed: bool = False
    fill_price: Optional[float] = None
    fill_time: Optional[datetime] = None


@dataclass
class ExecutionResult:
    """Result of an execution algorithm."""
    success: bool
    total_filled: float
    avg_fill_price: float
    slices_executed: int
    total_slices: int
    total_time_seconds: float
    vwap: float = 0.0
    reason: str = ""


class ExecutionAlgorithm(ABC):
    """Base class for execution algorithms."""
    
    def __init__(self, config: Dict):
        """
        Initialize execution algorithm.
        
        Args:
            config: Algorithm configuration
        """
        self.config = config
    
    @abstractmethod
    async def execute(
        self,
        pair: str,
        side: str,
        total_size: float,
        executor: 'Executor',
        **kwargs
    ) -> ExecutionResult:
        """
        Execute order using this algorithm.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            total_size: Total size to execute
            executor: Executor instance
            **kwargs: Additional parameters
            
        Returns:
            ExecutionResult
        """
        pass


class TWAPAlgorithm(ExecutionAlgorithm):
    """
    Time-Weighted Average Price Algorithm.
    
    Splits an order into equal slices and executes them at regular intervals.
    
    Benefits:
    - Reduces market impact
    - Spreads execution risk over time
    - Simple and predictable
    
    Use cases:
    - Large orders
    - Low liquidity markets
    - Avoiding detection
    """
    
    async def execute(
        self,
        pair: str,
        side: str,
        total_size: float,
        executor: 'Executor',
        duration_minutes: int = 10,
        num_slices: int = 10,
        **kwargs
    ) -> ExecutionResult:
        """
        Execute using TWAP.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            total_size: Total size
            executor: Executor instance
            duration_minutes: Duration to spread execution
            num_slices: Number of slices
            
        Returns:
            ExecutionResult
        """
        logger.info(
            f"TWAP execution: {side} {total_size} {pair} over {duration_minutes}m in {num_slices} slices"
        )
        
        start_time = datetime.now()
        
        # Calculate slice size and interval
        slice_size = total_size / num_slices
        interval_seconds = (duration_minutes * 60) / num_slices
        
        # Create execution schedule
        slices = []
        for i in range(num_slices):
            scheduled_time = start_time + timedelta(seconds=i * interval_seconds)
            slices.append(ExecutionSlice(
                slice_id=i,
                size=slice_size,
                scheduled_time=scheduled_time
            ))
        
        # Execute slices
        total_filled = 0.0
        fill_prices = []
        executed_slices = 0
        
        for slice_obj in slices:
            # Wait until scheduled time
            now = datetime.now()
            if now < slice_obj.scheduled_time:
                wait_seconds = (slice_obj.scheduled_time - now).total_seconds()
                await asyncio.sleep(wait_seconds)
            
            # Execute slice
            try:
                from core.executor import Order, OrderType
                
                order = Order(
                    pair=pair,
                    side=side,
                    order_type=OrderType.MARKET,
                    size=slice_obj.size
                )
                
                result = await executor.execute_order(order)
                
                if result.status.value == "filled":
                    slice_obj.executed = True
                    slice_obj.fill_price = result.filled_price
                    slice_obj.fill_time = datetime.now()
                    
                    total_filled += result.filled_size
                    fill_prices.append(result.filled_price)
                    executed_slices += 1
                    
                    logger.debug(f"TWAP slice {slice_obj.slice_id + 1}/{num_slices} filled @ {result.filled_price:.5f}")
                else:
                    logger.warning(f"TWAP slice {slice_obj.slice_id + 1} failed: {result.status.value}")
                    
            except Exception as e:
                logger.error(f"Error executing TWAP slice {slice_obj.slice_id}: {e}")
        
        # Calculate results
        avg_fill_price = np.mean(fill_prices) if fill_prices else 0.0
        total_time = (datetime.now() - start_time).total_seconds()
        
        success = executed_slices == num_slices
        
        return ExecutionResult(
            success=success,
            total_filled=total_filled,
            avg_fill_price=avg_fill_price,
            slices_executed=executed_slices,
            total_slices=num_slices,
            total_time_seconds=total_time,
            vwap=avg_fill_price,
            reason="TWAP execution completed" if success else "Some slices failed"
        )


class VWAPAlgorithm(ExecutionAlgorithm):
    """
    Volume-Weighted Average Price Algorithm.
    
    Splits order based on expected volume patterns.
    
    Benefits:
    - Follows market volume
    - Reduces market impact
    - Better execution in liquid periods
    
    Use cases:
    - Large orders in liquid markets
    - Following market flow
    """
    
    async def execute(
        self,
        pair: str,
        side: str,
        total_size: float,
        executor: 'Executor',
        duration_minutes: int = 10,
        volume_profile: Optional[List[float]] = None,
        **kwargs
    ) -> ExecutionResult:
        """
        Execute using VWAP.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            total_size: Total size
            executor: Executor instance
            duration_minutes: Duration to spread execution
            volume_profile: Expected volume distribution (optional)
            
        Returns:
            ExecutionResult
        """
        logger.info(f"VWAP execution: {side} {total_size} {pair} over {duration_minutes}m")
        
        start_time = datetime.now()
        
        # Use default volume profile if not provided
        # Typical intraday volume pattern (higher at open/close, lower midday)
        if volume_profile is None:
            num_slices = 10
            volume_profile = [1.2, 1.1, 1.0, 0.8, 0.7, 0.7, 0.8, 1.0, 1.1, 1.3]
        else:
            num_slices = len(volume_profile)
        
        # Normalize volume profile
        total_volume = sum(volume_profile)
        volume_profile = [v / total_volume for v in volume_profile]
        
        # Calculate slice sizes based on volume
        interval_seconds = (duration_minutes * 60) / num_slices
        
        slices = []
        for i in range(num_slices):
            slice_size = total_size * volume_profile[i]
            scheduled_time = start_time + timedelta(seconds=i * interval_seconds)
            slices.append(ExecutionSlice(
                slice_id=i,
                size=slice_size,
                scheduled_time=scheduled_time
            ))
        
        # Execute slices
        total_filled = 0.0
        fill_prices = []
        fill_sizes = []
        executed_slices = 0
        
        for slice_obj in slices:
            # Wait until scheduled time
            now = datetime.now()
            if now < slice_obj.scheduled_time:
                wait_seconds = (slice_obj.scheduled_time - now).total_seconds()
                await asyncio.sleep(wait_seconds)
            
            # Execute slice
            try:
                from core.executor import Order, OrderType
                
                order = Order(
                    pair=pair,
                    side=side,
                    order_type=OrderType.MARKET,
                    size=slice_obj.size
                )
                
                result = await executor.execute_order(order)
                
                if result.status.value == "filled":
                    slice_obj.executed = True
                    slice_obj.fill_price = result.filled_price
                    slice_obj.fill_time = datetime.now()
                    
                    total_filled += result.filled_size
                    fill_prices.append(result.filled_price)
                    fill_sizes.append(result.filled_size)
                    executed_slices += 1
                    
                    logger.debug(f"VWAP slice {slice_obj.slice_id + 1}/{num_slices} filled @ {result.filled_price:.5f}")
                    
            except Exception as e:
                logger.error(f"Error executing VWAP slice {slice_obj.slice_id}: {e}")
        
        # Calculate VWAP
        if fill_prices and fill_sizes:
            vwap = sum(p * s for p, s in zip(fill_prices, fill_sizes)) / sum(fill_sizes)
        else:
            vwap = 0.0
        
        avg_fill_price = np.mean(fill_prices) if fill_prices else 0.0
        total_time = (datetime.now() - start_time).total_seconds()
        
        success = executed_slices == num_slices
        
        return ExecutionResult(
            success=success,
            total_filled=total_filled,
            avg_fill_price=avg_fill_price,
            slices_executed=executed_slices,
            total_slices=num_slices,
            total_time_seconds=total_time,
            vwap=vwap,
            reason="VWAP execution completed" if success else "Some slices failed"
        )


class IcebergAlgorithm(ExecutionAlgorithm):
    """
    Iceberg Order Algorithm.
    
    Shows only a small portion of the order to the market at a time.
    
    Benefits:
    - Hides true order size
    - Reduces market impact
    - Avoids front-running
    
    Use cases:
    - Very large orders
    - Avoiding detection
    - Thin markets
    """
    
    async def execute(
        self,
        pair: str,
        side: str,
        total_size: float,
        executor: 'Executor',
        visible_size: Optional[float] = None,
        max_slices: int = 20,
        **kwargs
    ) -> ExecutionResult:
        """
        Execute using Iceberg.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            total_size: Total size
            executor: Executor instance
            visible_size: Size of each visible slice
            max_slices: Maximum number of slices
            
        Returns:
            ExecutionResult
        """
        # Default visible size is 10% of total
        if visible_size is None:
            visible_size = total_size * 0.1
        
        num_slices = min(int(np.ceil(total_size / visible_size)), max_slices)
        actual_slice_size = total_size / num_slices
        
        logger.info(
            f"Iceberg execution: {side} {total_size} {pair} in {num_slices} slices of {actual_slice_size:.2f}"
        )
        
        start_time = datetime.now()
        
        # Execute slices sequentially with small delays
        total_filled = 0.0
        fill_prices = []
        executed_slices = 0
        
        for i in range(num_slices):
            try:
                from core.executor import Order, OrderType
                
                order = Order(
                    pair=pair,
                    side=side,
                    order_type=OrderType.MARKET,
                    size=actual_slice_size
                )
                
                result = await executor.execute_order(order)
                
                if result.status.value == "filled":
                    total_filled += result.filled_size
                    fill_prices.append(result.filled_price)
                    executed_slices += 1
                    
                    logger.debug(f"Iceberg slice {i + 1}/{num_slices} filled @ {result.filled_price:.5f}")
                else:
                    logger.warning(f"Iceberg slice {i + 1} failed: {result.status.value}")
                
                # Small delay between slices to avoid detection
                if i < num_slices - 1:
                    await asyncio.sleep(np.random.uniform(0.5, 2.0))
                    
            except Exception as e:
                logger.error(f"Error executing Iceberg slice {i}: {e}")
        
        avg_fill_price = np.mean(fill_prices) if fill_prices else 0.0
        total_time = (datetime.now() - start_time).total_seconds()
        
        success = executed_slices == num_slices
        
        return ExecutionResult(
            success=success,
            total_filled=total_filled,
            avg_fill_price=avg_fill_price,
            slices_executed=executed_slices,
            total_slices=num_slices,
            total_time_seconds=total_time,
            reason="Iceberg execution completed" if success else "Some slices failed"
        )


class SniperAlgorithm(ExecutionAlgorithm):
    """
    Sniper Algorithm.
    
    Executes immediately at best available price.
    
    Benefits:
    - Immediate execution
    - No slippage from delays
    - Simple and fast
    
    Use cases:
    - Small orders
    - Urgent execution
    - High urgency signals
    """
    
    async def execute(
        self,
        pair: str,
        side: str,
        total_size: float,
        executor: 'Executor',
        **kwargs
    ) -> ExecutionResult:
        """
        Execute using Sniper.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            total_size: Total size
            executor: Executor instance
            
        Returns:
            ExecutionResult
        """
        logger.info(f"Sniper execution: {side} {total_size} {pair}")
        
        start_time = datetime.now()
        
        try:
            from core.executor import Order, OrderType
            
            order = Order(
                pair=pair,
                side=side,
                order_type=OrderType.MARKET,
                size=total_size
            )
            
            result = await executor.execute_order(order)
            
            if result.status.value == "filled":
                total_filled = result.filled_size
                avg_fill_price = result.filled_price
                success = True
                reason = "Sniper execution completed"
            else:
                total_filled = result.filled_size
                avg_fill_price = result.filled_price if result.filled_size > 0 else 0.0
                success = False
                reason = f"Execution failed: {result.status.value}"
            
        except Exception as e:
            logger.error(f"Error in Sniper execution: {e}")
            total_filled = 0.0
            avg_fill_price = 0.0
            success = False
            reason = str(e)
        
        total_time = (datetime.now() - start_time).total_seconds()
        
        return ExecutionResult(
            success=success,
            total_filled=total_filled,
            avg_fill_price=avg_fill_price,
            slices_executed=1 if success else 0,
            total_slices=1,
            total_time_seconds=total_time,
            reason=reason
        )


class AdaptiveAlgorithm(ExecutionAlgorithm):
    """
    Adaptive Algorithm.
    
    Adjusts execution strategy based on market conditions.
    
    Benefits:
    - Dynamic adaptation
    - Optimizes for current conditions
    - Balances speed vs impact
    
    Use cases:
    - Variable market conditions
    - Medium to large orders
    - When optimal strategy is unclear
    """
    
    async def execute(
        self,
        pair: str,
        side: str,
        total_size: float,
        executor: 'Executor',
        urgency: str = "normal",  # 'low', 'normal', 'high'
        **kwargs
    ) -> ExecutionResult:
        """
        Execute using Adaptive strategy.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            total_size: Total size
            executor: Executor instance
            urgency: Execution urgency level
            
        Returns:
            ExecutionResult
        """
        logger.info(f"Adaptive execution: {side} {total_size} {pair} (urgency: {urgency})")
        
        # Select algorithm based on size and urgency
        if urgency == "high":
            # Use Sniper for urgent orders
            algo = SniperAlgorithm(self.config)
        elif total_size > 100000:  # Large order
            # Use TWAP for large orders
            algo = TWAPAlgorithm(self.config)
            kwargs["duration_minutes"] = 15
            kwargs["num_slices"] = 15
        elif total_size > 50000:  # Medium order
            # Use Iceberg
            algo = IcebergAlgorithm(self.config)
        else:
            # Use Sniper for small orders
            algo = SniperAlgorithm(self.config)
        
        return await algo.execute(pair, side, total_size, executor, **kwargs)


class ExecutionAlgoManager:
    """
    Manager for execution algorithms.
    
    Provides factory methods and configuration.
    """
    
    def __init__(self, config: Dict):
        """
        Initialize execution algorithm manager.
        
        Args:
            config: Configuration dictionary
        """
        self.config = config
        
        # Register algorithms
        self.algorithms = {
            "twap": TWAPAlgorithm,
            "vwap": VWAPAlgorithm,
            "iceberg": IcebergAlgorithm,
            "sniper": SniperAlgorithm,
            "adaptive": AdaptiveAlgorithm
        }
    
    def get_algorithm(self, algo_name: str) -> ExecutionAlgorithm:
        """
        Get an execution algorithm by name.
        
        Args:
            algo_name: Algorithm name
            
        Returns:
            ExecutionAlgorithm instance
        """
        if algo_name not in self.algorithms:
            logger.warning(f"Unknown algorithm '{algo_name}', using 'sniper'")
            algo_name = "sniper"
        
        algo_class = self.algorithms[algo_name]
        return algo_class(self.config)
    
    async def execute(
        self,
        algo_name: str,
        pair: str,
        side: str,
        size: float,
        executor: 'Executor',
        **kwargs
    ) -> ExecutionResult:
        """
        Execute using specified algorithm.
        
        Args:
            algo_name: Algorithm name
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            executor: Executor instance
            **kwargs: Algorithm-specific parameters
            
        Returns:
            ExecutionResult
        """
        algo = self.get_algorithm(algo_name)
        return await algo.execute(pair, side, size, executor, **kwargs)
    
    def list_algorithms(self) -> List[str]:
        """
        Get list of available algorithms.
        
        Returns:
            List of algorithm names
        """
        return list(self.algorithms.keys())
