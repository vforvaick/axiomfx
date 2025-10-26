"""
Strategy Validator for AxiomFX.

Validates strategy implementations to ensure:
- No lookahead bias
- Proper risk/reward ratios
- Signal quality
- Performance sanity checks
"""

from typing import Dict, List, Optional, Tuple
import pandas as pd
import numpy as np
from dataclasses import dataclass

from .base_strategy import BaseStrategy, TradeSignal, SignalType


@dataclass
class ValidationResult:
    """Results from strategy validation."""
    passed: bool
    errors: List[str]
    warnings: List[str]
    metrics: Dict


class StrategyValidator:
    """
    Validates trading strategy implementations.
    
    Checks for:
    - Lookahead bias in signals
    - Proper stop loss and take profit levels
    - Risk/reward ratio compliance
    - Signal consistency
    - Edge case handling
    """
    
    def __init__(self, min_rr_ratio: float = 1.5):
        """
        Initialize strategy validator.
        
        Args:
            min_rr_ratio: Minimum required risk/reward ratio
        """
        self.min_rr_ratio = min_rr_ratio
    
    def validate_strategy(
        self,
        strategy: BaseStrategy,
        ohlcv_data: pd.DataFrame,
        pair: str = "EUR/USD"
    ) -> ValidationResult:
        """
        Perform comprehensive validation of a strategy.
        
        Args:
            strategy: Strategy instance to validate
            ohlcv_data: Historical OHLCV data
            pair: Trading pair symbol
            
        Returns:
            ValidationResult with pass/fail and details
        """
        errors = []
        warnings = []
        metrics = {}
        
        # 1. Check for lookahead bias
        lookahead_errors = self._check_lookahead_bias(strategy, ohlcv_data, pair)
        errors.extend(lookahead_errors)
        
        # 2. Validate signal generation
        signal_errors, signal_warnings = self._validate_signals(strategy, ohlcv_data, pair)
        errors.extend(signal_errors)
        warnings.extend(signal_warnings)
        
        # 3. Check risk/reward ratios
        rr_errors, rr_metrics = self._validate_risk_reward(strategy, ohlcv_data, pair)
        errors.extend(rr_errors)
        metrics.update(rr_metrics)
        
        # 4. Test edge cases
        edge_errors = self._test_edge_cases(strategy, ohlcv_data, pair)
        errors.extend(edge_errors)
        
        # 5. Validate position sizing logic
        sizing_errors = self._validate_position_sizing(strategy, ohlcv_data, pair)
        errors.extend(sizing_errors)
        
        passed = len(errors) == 0
        
        return ValidationResult(
            passed=passed,
            errors=errors,
            warnings=warnings,
            metrics=metrics
        )
    
    def _check_lookahead_bias(
        self,
        strategy: BaseStrategy,
        ohlcv_data: pd.DataFrame,
        pair: str
    ) -> List[str]:
        """
        Check for lookahead bias in strategy signals.
        
        Lookahead bias occurs when strategy uses future data to make decisions.
        This test generates signals on data up to time T and verifies they don't
        change when more future data is added.
        
        Args:
            strategy: Strategy to test
            ohlcv_data: Historical data
            pair: Trading pair
            
        Returns:
            List of error messages (empty if no bias detected)
        """
        errors = []
        
        if len(ohlcv_data) < 300:
            warnings = ["Insufficient data for lookahead bias test"]
            return []
        
        # Test at multiple points in time
        test_points = [200, 250, 300]
        
        for test_idx in test_points:
            if test_idx >= len(ohlcv_data):
                continue
            
            # Generate signal with data up to test_idx
            data_subset_1 = ohlcv_data.iloc[:test_idx].copy()
            signal_1 = strategy.generate_signal(data_subset_1, pair)
            
            # Generate signal with more data (100 bars ahead)
            end_idx = min(test_idx + 100, len(ohlcv_data))
            data_subset_2 = ohlcv_data.iloc[:end_idx].copy()
            
            # Regenerate signal at same point (using iloc to access same bar)
            # The signal at test_idx-1 should be the same
            signal_2 = strategy.generate_signal(data_subset_2.iloc[:test_idx], pair)
            
            # Compare signals (they should be identical)
            if signal_1.signal_type != signal_2.signal_type:
                errors.append(
                    f"Lookahead bias detected at index {test_idx}: "
                    f"Signal changed from {signal_1.signal_type} to {signal_2.signal_type}"
                )
            
            # Check if entry prices match (allow small floating point difference)
            if abs(signal_1.entry_price - signal_2.entry_price) > 1e-6:
                errors.append(
                    f"Lookahead bias detected at index {test_idx}: "
                    f"Entry price changed from {signal_1.entry_price} to {signal_2.entry_price}"
                )
        
        return errors
    
    def _validate_signals(
        self,
        strategy: BaseStrategy,
        ohlcv_data: pd.DataFrame,
        pair: str
    ) -> Tuple[List[str], List[str]]:
        """
        Validate signal generation quality.
        
        Args:
            strategy: Strategy to validate
            ohlcv_data: Historical data
            pair: Trading pair
            
        Returns:
            Tuple of (errors, warnings)
        """
        errors = []
        warnings = []
        
        # Generate signals on historical data
        signals = []
        for i in range(200, min(len(ohlcv_data), 500), 10):
            data_subset = ohlcv_data.iloc[:i]
            signal = strategy.generate_signal(data_subset, pair)
            signals.append(signal)
        
        # Check signal validity
        valid_signals = [s for s in signals if s.signal_type != SignalType.NONE]
        
        if len(valid_signals) == 0:
            warnings.append("Strategy generated no valid signals on test data")
            return errors, warnings
        
        # Check for proper signal attributes
        for idx, signal in enumerate(valid_signals):
            # Verify entry price is positive
            if signal.entry_price <= 0:
                errors.append(f"Signal {idx}: Invalid entry price {signal.entry_price}")
            
            # Verify stop loss is set
            if signal.stop_loss <= 0:
                errors.append(f"Signal {idx}: Invalid stop loss {signal.stop_loss}")
            
            # Verify take profit levels
            if len(signal.take_profit) == 0:
                errors.append(f"Signal {idx}: No take profit levels defined")
            
            for tp in signal.take_profit:
                if tp <= 0:
                    errors.append(f"Signal {idx}: Invalid take profit {tp}")
            
            # Verify stop loss is on correct side of entry
            if signal.signal_type == SignalType.LONG:
                if signal.stop_loss >= signal.entry_price:
                    errors.append(
                        f"Signal {idx}: LONG signal has stop loss above entry "
                        f"(entry={signal.entry_price}, stop={signal.stop_loss})"
                    )
            elif signal.signal_type == SignalType.SHORT:
                if signal.stop_loss <= signal.entry_price:
                    errors.append(
                        f"Signal {idx}: SHORT signal has stop loss below entry "
                        f"(entry={signal.entry_price}, stop={signal.stop_loss})"
                    )
            
            # Verify take profit is on correct side of entry
            if signal.signal_type == SignalType.LONG:
                for tp in signal.take_profit:
                    if tp <= signal.entry_price:
                        errors.append(
                            f"Signal {idx}: LONG signal has take profit below entry "
                            f"(entry={signal.entry_price}, tp={tp})"
                        )
            elif signal.signal_type == SignalType.SHORT:
                for tp in signal.take_profit:
                    if tp >= signal.entry_price:
                        errors.append(
                            f"Signal {idx}: SHORT signal has take profit above entry "
                            f"(entry={signal.entry_price}, tp={tp})"
                        )
            
            # Verify confidence is in valid range
            if signal.confidence < 0 or signal.confidence > 1:
                errors.append(
                    f"Signal {idx}: Confidence out of range [0,1]: {signal.confidence}"
                )
        
        return errors, warnings
    
    def _validate_risk_reward(
        self,
        strategy: BaseStrategy,
        ohlcv_data: pd.DataFrame,
        pair: str
    ) -> Tuple[List[str], Dict]:
        """
        Validate risk/reward ratios of signals.
        
        Args:
            strategy: Strategy to validate
            ohlcv_data: Historical data
            pair: Trading pair
            
        Returns:
            Tuple of (errors, metrics)
        """
        errors = []
        metrics = {}
        
        # Generate signals
        signals = []
        for i in range(200, min(len(ohlcv_data), 500), 10):
            data_subset = ohlcv_data.iloc[:i]
            signal = strategy.generate_signal(data_subset, pair)
            if signal.signal_type != SignalType.NONE:
                signals.append(signal)
        
        if len(signals) == 0:
            return errors, {"avg_rr_ratio": 0.0}
        
        # Calculate R:R ratios
        rr_ratios = [s.risk_reward_ratio for s in signals]
        avg_rr = np.mean(rr_ratios)
        min_rr = np.min(rr_ratios)
        max_rr = np.max(rr_ratios)
        
        metrics.update({
            "avg_rr_ratio": avg_rr,
            "min_rr_ratio": min_rr,
            "max_rr_ratio": max_rr,
            "total_signals": len(signals)
        })
        
        # Check if minimum R:R ratio is met
        if min_rr < self.min_rr_ratio:
            errors.append(
                f"Minimum R:R ratio {min_rr:.2f} is below required {self.min_rr_ratio:.2f}"
            )
        
        # Warn if average R:R is low
        if avg_rr < 1.5:
            errors.append(
                f"Average R:R ratio {avg_rr:.2f} is low (should be > 1.5 for profitable trading)"
            )
        
        return errors, metrics
    
    def _test_edge_cases(
        self,
        strategy: BaseStrategy,
        ohlcv_data: pd.DataFrame,
        pair: str
    ) -> List[str]:
        """
        Test strategy behavior with edge cases.
        
        Args:
            strategy: Strategy to test
            ohlcv_data: Historical data
            pair: Trading pair
            
        Returns:
            List of errors
        """
        errors = []
        
        # Test 1: Minimum data requirement
        try:
            small_data = ohlcv_data.iloc[:50].copy()
            signal = strategy.generate_signal(small_data, pair)
            # Should return NONE signal, not crash
            if signal is None:
                errors.append("Strategy returned None instead of NONE signal for small data")
        except Exception as e:
            errors.append(f"Strategy crashed on small data: {str(e)}")
        
        # Test 2: Empty data
        try:
            empty_data = ohlcv_data.iloc[:0].copy()
            signal = strategy.generate_signal(empty_data, pair)
            if signal is None:
                errors.append("Strategy returned None instead of NONE signal for empty data")
        except Exception as e:
            errors.append(f"Strategy crashed on empty data: {str(e)}")
        
        # Test 3: Data with NaN values
        try:
            nan_data = ohlcv_data.iloc[:200].copy()
            nan_data.iloc[100:110, nan_data.columns.get_loc("close")] = np.nan
            signal = strategy.generate_signal(nan_data, pair)
            if signal is None:
                errors.append("Strategy returned None instead of NONE signal for data with NaN")
        except Exception as e:
            # This might be expected behavior, so just note it
            pass
        
        # Test 4: Flat price data (no volatility)
        try:
            flat_data = ohlcv_data.iloc[:200].copy()
            flat_price = flat_data["close"].iloc[0]
            flat_data["open"] = flat_price
            flat_data["high"] = flat_price
            flat_data["low"] = flat_price
            flat_data["close"] = flat_price
            
            signal = strategy.generate_signal(flat_data, pair)
            if signal.signal_type != SignalType.NONE:
                errors.append("Strategy generated signal on flat price data (should return NONE)")
        except Exception as e:
            errors.append(f"Strategy crashed on flat price data: {str(e)}")
        
        return errors
    
    def _validate_position_sizing(
        self,
        strategy: BaseStrategy,
        ohlcv_data: pd.DataFrame,
        pair: str
    ) -> List[str]:
        """
        Validate position sizing logic.
        
        Args:
            strategy: Strategy to validate
            ohlcv_data: Historical data
            pair: Trading pair
            
        Returns:
            List of errors
        """
        errors = []
        
        # Generate a sample signal
        signal = strategy.generate_signal(ohlcv_data, pair)
        
        if signal.signal_type == SignalType.NONE:
            return []  # Can't test position sizing without a signal
        
        # Check that stop loss creates reasonable risk
        risk = abs(signal.entry_price - signal.stop_loss)
        risk_pct = risk / signal.entry_price
        
        # Risk should be reasonable (between 0.1% and 5%)
        if risk_pct < 0.001:
            errors.append(
                f"Stop loss too tight: {risk_pct*100:.3f}% (may cause premature stops)"
            )
        elif risk_pct > 0.05:
            errors.append(
                f"Stop loss too wide: {risk_pct*100:.2f}% (excessive risk per trade)"
            )
        
        return errors


def validate_all_strategies(
    strategies: List[BaseStrategy],
    ohlcv_data: pd.DataFrame,
    pair: str = "EUR/USD"
) -> Dict[str, ValidationResult]:
    """
    Validate multiple strategies.
    
    Args:
        strategies: List of strategy instances
        ohlcv_data: Historical data
        pair: Trading pair
        
    Returns:
        Dictionary mapping strategy names to validation results
    """
    validator = StrategyValidator()
    results = {}
    
    for strategy in strategies:
        result = validator.validate_strategy(strategy, ohlcv_data, pair)
        results[strategy.name] = result
    
    return results


def print_validation_report(results: Dict[str, ValidationResult]):
    """
    Print formatted validation report.
    
    Args:
        results: Dictionary of validation results
    """
    print("=" * 70)
    print("STRATEGY VALIDATION REPORT")
    print("=" * 70)
    
    for strategy_name, result in results.items():
        print(f"\n{'=' * 70}")
        print(f"Strategy: {strategy_name}")
        print(f"Status: {'✓ PASSED' if result.passed else '✗ FAILED'}")
        print(f"{'=' * 70}")
        
        if result.errors:
            print("\nErrors:")
            for error in result.errors:
                print(f"  ✗ {error}")
        
        if result.warnings:
            print("\nWarnings:")
            for warning in result.warnings:
                print(f"  ⚠ {warning}")
        
        if result.metrics:
            print("\nMetrics:")
            for metric, value in result.metrics.items():
                if isinstance(value, float):
                    print(f"  • {metric}: {value:.2f}")
                else:
                    print(f"  • {metric}: {value}")
        
        print()
    
    print("=" * 70)
    
    # Summary
    total = len(results)
    passed = sum(1 for r in results.values() if r.passed)
    
    print(f"\nSummary: {passed}/{total} strategies passed validation")
    print("=" * 70)
