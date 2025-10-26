"""
Strategy modules for AxiomFX trading system.

This package contains all trading strategy implementations.
All strategies must inherit from BaseStrategy.
"""

from .base_strategy import BaseStrategy, SignalType, TradeSignal
from .confluence_flow import ConfluenceFlowStrategy
from .mean_reversion import MeanReversionStrategy
from .indicators import TechnicalIndicators
from .strategy_validator import StrategyValidator, validate_all_strategies, print_validation_report

__all__ = [
    "BaseStrategy",
    "SignalType",
    "TradeSignal",
    "ConfluenceFlowStrategy",
    "MeanReversionStrategy",
    "TechnicalIndicators",
    "StrategyValidator",
    "validate_all_strategies",
    "print_validation_report",
]
