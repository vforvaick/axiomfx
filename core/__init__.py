"""
Core modules for AxiomFX trading system.

Contains backtesting engine, execution engine, risk manager, regime filter,
and data pipeline components.
"""

# Try to import trading engine components (may require additional dependencies like vectorbt)
try:
    from .backtester import Backtester, BacktestResult
except ImportError:
    Backtester = BacktestResult = None

try:
    from .executor import Executor, OrderType, Order
except ImportError:
    Executor = OrderType = Order = None

try:
    from .risk_manager import RiskManager, RiskCheck, RiskStatus, Position, Trade
    from .circuit_breaker import CircuitBreaker, BreakerType, BreakerStatus, BreakerEvent, NewsEvent
    from .correlation_manager import CorrelationManager, CorrelationPair, CorrelationAlert
    from .drawdown_monitor import DrawdownMonitor, DrawdownPeriod, DrawdownAlert
    from .exposure_manager import ExposureManager, CurrencyExposure, ExposureAlert
    from .performance_tracker import PerformanceTracker, PerformanceMetrics, PerformanceAlert
    from .risk_dashboard import RiskDashboard
except ImportError as e:
    import logging
    logging.warning(f"Failed to import risk management components: {e}")
    RiskManager = RiskCheck = RiskStatus = Position = Trade = None
    CircuitBreaker = BreakerType = BreakerStatus = BreakerEvent = NewsEvent = None
    CorrelationManager = CorrelationPair = CorrelationAlert = None
    DrawdownMonitor = DrawdownPeriod = DrawdownAlert = None
    ExposureManager = CurrencyExposure = ExposureAlert = None
    PerformanceTracker = PerformanceMetrics = PerformanceAlert = None
    RiskDashboard = None

try:
    from .regime_filter import RegimeFilter, RegimeState
except ImportError:
    RegimeFilter = RegimeState = None

try:
    from .walk_forward import WalkForwardOptimizer, WalkForwardResult
except ImportError:
    WalkForwardOptimizer = WalkForwardResult = None

try:
    from .monte_carlo import MonteCarloSimulator, MonteCarloResult
except ImportError:
    MonteCarloSimulator = MonteCarloResult = None

try:
    from .optimizer import ParameterOptimizer, OptimizationResult
except ImportError:
    ParameterOptimizer = OptimizationResult = None

try:
    from .performance_analyzer import PerformanceAnalyzer, PerformanceReport
except ImportError:
    PerformanceAnalyzer = PerformanceReport = None

try:
    from .stress_tester import StressTester, StressTestResult, StressTestReport
except ImportError:
    StressTester = StressTestResult = StressTestReport = None

# Data pipeline components (require only basic dependencies)
from .data_manager import DataManager, DataCache, DataStream
from .data_processor import DataProcessor, DataCleaner, FeatureEngineer
from .data_feed import (
    DataFeedBase, 
    DataFeedManager, 
    TrueFXFeed, 
    OANDAFeed,
    TickData
)
from .data_utils import (
    DateTimeUtils,
    DataConverter,
    DataQuality,
    StorageUtils,
    format_pair,
    parse_timeframe
)

__all__ = [
    # Trading engine
    "Backtester",
    "BacktestResult",
    "Executor",
    "OrderType",
    "Order",
    # Risk Management
    "RiskManager",
    "RiskCheck",
    "RiskStatus",
    "Position",
    "Trade",
    "CircuitBreaker",
    "BreakerType",
    "BreakerStatus",
    "BreakerEvent",
    "NewsEvent",
    "CorrelationManager",
    "CorrelationPair",
    "CorrelationAlert",
    "DrawdownMonitor",
    "DrawdownPeriod",
    "DrawdownAlert",
    "ExposureManager",
    "CurrencyExposure",
    "ExposureAlert",
    "PerformanceTracker",
    "PerformanceMetrics",
    "PerformanceAlert",
    "RiskDashboard",
    # Regime
    "RegimeFilter",
    "RegimeState",
    # Backtesting & Optimization
    "WalkForwardOptimizer",
    "WalkForwardResult",
    "MonteCarloSimulator",
    "MonteCarloResult",
    "ParameterOptimizer",
    "OptimizationResult",
    "PerformanceAnalyzer",
    "PerformanceReport",
    "StressTester",
    "StressTestResult",
    "StressTestReport",
    # Data management
    "DataManager",
    "DataCache",
    "DataStream",
    # Data processing
    "DataProcessor",
    "DataCleaner",
    "FeatureEngineer",
    # Data feeds
    "DataFeedBase",
    "DataFeedManager",
    "TrueFXFeed",
    "OANDAFeed",
    "TickData",
    # Data utilities
    "DateTimeUtils",
    "DataConverter",
    "DataQuality",
    "StorageUtils",
    "format_pair",
    "parse_timeframe",
]
