"""
Correlation manager for tracking and managing correlated positions.

Features:
- Real-time correlation matrix calculation
- Correlation-based position sizing adjustment
- Diversification score calculation
- Alert on correlation changes
- Cross-asset correlation tracking
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set
from datetime import datetime, timedelta
from collections import defaultdict, deque
import logging

import pandas as pd
import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class CorrelationPair:
    """Correlation between two instruments."""
    pair1: str
    pair2: str
    correlation: float
    period: int
    calculated_at: datetime
    sample_size: int


@dataclass
class CorrelationAlert:
    """Alert for correlation changes."""
    pair1: str
    pair2: str
    old_correlation: float
    new_correlation: float
    change: float
    threshold: float
    timestamp: datetime


class CorrelationManager:
    """
    Manages correlation tracking and analysis for trading positions.
    
    Features:
    - Rolling correlation calculation
    - Correlation matrix maintenance
    - Position correlation analysis
    - Diversification scoring
    - Correlation-based position limits
    - Alert generation for correlation changes
    """
    
    def __init__(self, config: Dict):
        """
        Initialize correlation manager.
        
        Args:
            config: Configuration from risk.yaml
        """
        self.config = config.get("correlation_management", {})
        
        # Configuration
        self.max_correlation = self.config.get("max_position_correlation", 0.7)
        self.correlation_period = self.config.get("correlation_period", 20)
        self.max_per_group = self.config.get("max_per_group", 2)
        
        # Correlation groups (predefined)
        self.correlation_groups = self.config.get("high_correlation_groups", [
            ["EUR/USD", "GBP/USD", "EUR/GBP"],
            ["EUR/JPY", "GBP/JPY", "USD/JPY"],
            ["AUD/USD", "NZD/USD"]
        ])
        
        # Price history (pair -> deque of (timestamp, price))
        self.price_history: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=self.correlation_period)
        )
        
        # Correlation matrix (pair1, pair2) -> CorrelationPair
        self.correlation_matrix: Dict[Tuple[str, str], CorrelationPair] = {}
        
        # Correlation history for tracking changes
        self.correlation_history: Dict[Tuple[str, str], List[float]] = defaultdict(list)
        
        # Alerts
        self.alerts: List[CorrelationAlert] = []
        
        # Cache for expensive calculations
        self._cache: Dict[str, any] = {}
        self._cache_time: Optional[datetime] = None
        self._cache_ttl = 300  # 5 minutes
        
        logger.info(f"CorrelationManager initialized with period={self.correlation_period}, "
                   f"max_correlation={self.max_correlation}")
    
    def update_price(self, pair: str, price: float, timestamp: Optional[datetime] = None):
        """
        Update price for a trading pair.
        
        Args:
            pair: Trading pair
            price: Current price
            timestamp: Price timestamp (defaults to now)
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        self.price_history[pair].append((timestamp, price))
        
        # Invalidate cache
        self._cache_time = None
    
    def calculate_correlation(
        self,
        pair1: str,
        pair2: str,
        period: Optional[int] = None
    ) -> Optional[float]:
        """
        Calculate correlation between two pairs.
        
        Args:
            pair1: First trading pair
            pair2: Second trading pair
            period: Lookback period (uses default if None)
            
        Returns:
            Correlation coefficient (-1 to 1) or None if insufficient data
        """
        if period is None:
            period = self.correlation_period
        
        # Get price histories
        if pair1 not in self.price_history or pair2 not in self.price_history:
            return None
        
        history1 = list(self.price_history[pair1])
        history2 = list(self.price_history[pair2])
        
        # Need minimum data points
        if len(history1) < 10 or len(history2) < 10:
            return None
        
        # Align timestamps (take common timestamps)
        # For simplicity, just use the last N prices
        prices1 = [p[1] for p in history1[-period:]]
        prices2 = [p[1] for p in history2[-period:]]
        
        # Ensure same length
        min_len = min(len(prices1), len(prices2))
        if min_len < 10:
            return None
        
        prices1 = prices1[-min_len:]
        prices2 = prices2[-min_len:]
        
        # Calculate correlation
        try:
            corr = np.corrcoef(prices1, prices2)[0, 1]
            
            # Store in matrix
            key = tuple(sorted([pair1, pair2]))
            self.correlation_matrix[key] = CorrelationPair(
                pair1=pair1,
                pair2=pair2,
                correlation=corr,
                period=period,
                calculated_at=datetime.now(),
                sample_size=min_len
            )
            
            # Track history
            self.correlation_history[key].append(corr)
            
            # Check for significant changes
            if len(self.correlation_history[key]) > 1:
                old_corr = self.correlation_history[key][-2]
                change = abs(corr - old_corr)
                
                # Alert if significant change (e.g., > 0.3)
                if change > 0.3:
                    alert = CorrelationAlert(
                        pair1=pair1,
                        pair2=pair2,
                        old_correlation=old_corr,
                        new_correlation=corr,
                        change=change,
                        threshold=0.3,
                        timestamp=datetime.now()
                    )
                    self.alerts.append(alert)
                    logger.warning(f"Significant correlation change: {pair1}/{pair2} "
                                 f"{old_corr:.2f} -> {corr:.2f}")
            
            return corr
            
        except Exception as e:
            logger.error(f"Error calculating correlation: {e}")
            return None
    
    def update_correlation_matrix(self, pairs: List[str]):
        """
        Update correlation matrix for all pair combinations.
        
        Args:
            pairs: List of trading pairs to analyze
        """
        # Calculate correlation for all pairs
        for i, pair1 in enumerate(pairs):
            for pair2 in pairs[i+1:]:
                self.calculate_correlation(pair1, pair2)
        
        logger.debug(f"Correlation matrix updated for {len(pairs)} pairs")
    
    def get_correlation(self, pair1: str, pair2: str) -> Optional[float]:
        """
        Get correlation between two pairs from matrix.
        
        Args:
            pair1: First trading pair
            pair2: Second trading pair
            
        Returns:
            Correlation coefficient or None if not available
        """
        key = tuple(sorted([pair1, pair2]))
        
        if key in self.correlation_matrix:
            corr_pair = self.correlation_matrix[key]
            
            # Check if still fresh (< 1 hour old)
            age = (datetime.now() - corr_pair.calculated_at).total_seconds()
            if age < 3600:
                return corr_pair.correlation
        
        # Calculate if not available or stale
        return self.calculate_correlation(pair1, pair2)
    
    def get_correlations_for_pair(self, pair: str, pairs: List[str]) -> Dict[str, float]:
        """
        Get correlations of a pair with multiple other pairs.
        
        Args:
            pair: Trading pair
            pairs: List of pairs to compare with
            
        Returns:
            Dictionary of pair -> correlation
        """
        correlations = {}
        
        for other_pair in pairs:
            if other_pair == pair:
                continue
            
            corr = self.get_correlation(pair, other_pair)
            if corr is not None:
                correlations[other_pair] = corr
        
        return correlations
    
    def check_correlation_limit(
        self,
        new_pair: str,
        existing_positions: Dict[str, any]
    ) -> Tuple[bool, float, Optional[str]]:
        """
        Check if adding a new position would violate correlation limits.
        
        Args:
            new_pair: Pair to potentially add
            existing_positions: Dictionary of existing positions
            
        Returns:
            Tuple of (allowed, max_correlation, correlated_pair)
        """
        if not existing_positions:
            return True, 0.0, None
        
        max_corr = 0.0
        most_correlated_pair = None
        
        # Check correlation with each existing position
        for existing_pair in existing_positions.keys():
            corr = self.get_correlation(new_pair, existing_pair)
            
            if corr is not None and abs(corr) > abs(max_corr):
                max_corr = corr
                most_correlated_pair = existing_pair
        
        # Check limit
        allowed = abs(max_corr) < self.max_correlation
        
        if not allowed:
            logger.warning(f"Correlation limit exceeded: {new_pair} vs {most_correlated_pair} "
                         f"corr={max_corr:.2f} > {self.max_correlation}")
        
        return allowed, max_corr, most_correlated_pair
    
    def count_correlated_positions(
        self,
        pair: str,
        existing_positions: Dict[str, any],
        threshold: float = 0.5
    ) -> int:
        """
        Count how many existing positions are correlated with the pair.
        
        Args:
            pair: Trading pair
            existing_positions: Dictionary of existing positions
            threshold: Correlation threshold (default 0.5)
            
        Returns:
            Count of correlated positions
        """
        count = 0
        
        for existing_pair in existing_positions.keys():
            corr = self.get_correlation(pair, existing_pair)
            
            if corr is not None and abs(corr) > threshold:
                count += 1
        
        return count
    
    def get_correlation_groups(
        self,
        existing_positions: Dict[str, any]
    ) -> Dict[int, List[str]]:
        """
        Group existing positions by correlation.
        
        Args:
            existing_positions: Dictionary of existing positions
            
        Returns:
            Dictionary of group_id -> list of pairs
        """
        pairs = list(existing_positions.keys())
        
        if len(pairs) <= 1:
            return {0: pairs}
        
        # Simple clustering based on correlation threshold
        groups: Dict[int, List[str]] = {}
        group_id = 0
        assigned = set()
        
        for pair in pairs:
            if pair in assigned:
                continue
            
            # Start new group
            groups[group_id] = [pair]
            assigned.add(pair)
            
            # Find correlated pairs
            for other_pair in pairs:
                if other_pair in assigned:
                    continue
                
                corr = self.get_correlation(pair, other_pair)
                
                if corr is not None and abs(corr) > 0.5:
                    groups[group_id].append(other_pair)
                    assigned.add(other_pair)
            
            group_id += 1
        
        return groups
    
    def check_group_limits(
        self,
        new_pair: str,
        existing_positions: Dict[str, any]
    ) -> Tuple[bool, str]:
        """
        Check if adding new pair would exceed group limits.
        
        Args:
            new_pair: Pair to potentially add
            existing_positions: Dictionary of existing positions
            
        Returns:
            Tuple of (allowed, reason)
        """
        # Check predefined correlation groups
        for group in self.correlation_groups:
            if new_pair not in group:
                continue
            
            # Count existing positions in this group
            count_in_group = sum(1 for pair in existing_positions.keys() if pair in group)
            
            if count_in_group >= self.max_per_group:
                return False, f"Group limit reached: {count_in_group}/{self.max_per_group} positions in {group}"
        
        return True, ""
    
    def calculate_diversification_score(
        self,
        positions: Dict[str, any]
    ) -> float:
        """
        Calculate diversification score for a portfolio.
        
        Score ranges from 0 (fully correlated) to 1 (fully diversified).
        
        Args:
            positions: Dictionary of positions
            
        Returns:
            Diversification score (0-1)
        """
        pairs = list(positions.keys())
        
        if len(pairs) <= 1:
            return 1.0
        
        # Calculate average absolute correlation
        correlations = []
        
        for i, pair1 in enumerate(pairs):
            for pair2 in pairs[i+1:]:
                corr = self.get_correlation(pair1, pair2)
                if corr is not None:
                    correlations.append(abs(corr))
        
        if not correlations:
            return 1.0
        
        # Diversification score = 1 - average absolute correlation
        avg_corr = np.mean(correlations)
        score = 1.0 - avg_corr
        
        return max(0.0, min(1.0, score))
    
    def get_correlation_adjustment_factor(
        self,
        pair: str,
        existing_positions: Dict[str, any]
    ) -> float:
        """
        Get position size adjustment factor based on correlation.
        
        Returns factor between 0.5 and 1.0:
        - 1.0 for uncorrelated positions
        - 0.5 for highly correlated positions
        
        Args:
            pair: Trading pair
            existing_positions: Dictionary of existing positions
            
        Returns:
            Adjustment factor (0.5 - 1.0)
        """
        if not existing_positions:
            return 1.0
        
        # Get max correlation
        max_corr = 0.0
        
        for existing_pair in existing_positions.keys():
            corr = self.get_correlation(pair, existing_pair)
            if corr is not None:
                max_corr = max(max_corr, abs(corr))
        
        # Calculate adjustment factor
        # 0-0.5 correlation: factor = 1.0
        # 0.5-0.7 correlation: factor scales from 1.0 to 0.75
        # 0.7+ correlation: factor = 0.5
        
        if max_corr < 0.5:
            return 1.0
        elif max_corr < 0.7:
            # Linear interpolation from 1.0 to 0.75
            return 1.0 - (max_corr - 0.5) * 1.25
        else:
            return 0.5
    
    def get_correlation_matrix_df(self, pairs: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Get correlation matrix as pandas DataFrame.
        
        Args:
            pairs: List of pairs to include (uses all if None)
            
        Returns:
            DataFrame with correlation matrix
        """
        if pairs is None:
            # Get all unique pairs from matrix
            all_pairs = set()
            for key in self.correlation_matrix.keys():
                all_pairs.add(key[0])
                all_pairs.add(key[1])
            pairs = sorted(list(all_pairs))
        
        # Create correlation matrix
        n = len(pairs)
        matrix = np.eye(n)  # Diagonal is 1.0
        
        for i, pair1 in enumerate(pairs):
            for j, pair2 in enumerate(pairs):
                if i != j:
                    corr = self.get_correlation(pair1, pair2)
                    if corr is not None:
                        matrix[i, j] = corr
        
        # Create DataFrame
        df = pd.DataFrame(matrix, index=pairs, columns=pairs)
        
        return df
    
    def get_recent_alerts(self, hours: int = 24) -> List[CorrelationAlert]:
        """Get recent correlation alerts."""
        cutoff = datetime.now() - timedelta(hours=hours)
        return [a for a in self.alerts if a.timestamp > cutoff]
    
    def get_status(self) -> Dict:
        """Get current correlation manager status."""
        return {
            "tracked_pairs": len(self.price_history),
            "correlation_matrix_size": len(self.correlation_matrix),
            "max_correlation": self.max_correlation,
            "correlation_period": self.correlation_period,
            "total_alerts": len(self.alerts),
            "recent_alerts": len(self.get_recent_alerts(24))
        }
    
    def clear_old_data(self, days: int = 30):
        """Clear old correlation history data."""
        # Keep only recent correlation history
        for key in list(self.correlation_history.keys()):
            if len(self.correlation_history[key]) > 100:
                self.correlation_history[key] = self.correlation_history[key][-100:]
        
        # Clear old alerts
        cutoff = datetime.now() - timedelta(days=days)
        self.alerts = [a for a in self.alerts if a.timestamp > cutoff]
        
        logger.info(f"Cleared old correlation data (> {days} days)")
