"""
Pytest configuration and shared fixtures for AxiomFX test suite.

This module provides common test fixtures, mock objects, and utilities
used across all test modules.
"""

import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from unittest.mock import Mock, AsyncMock, MagicMock
import warnings

import pytest
import pandas as pd
import numpy as np
import yaml

# Suppress deprecation warnings during tests
warnings.filterwarnings("ignore", category=DeprecationWarning)


# ============================================================================
# Test Configuration
# ============================================================================

@pytest.fixture(scope="session")
def test_config():
    """
    Load test configuration from config files.
    
    Returns:
        Dict containing all configuration for testing
    """
    config = {}
    config_dir = "config"
    
    # Load all config files
    for config_file in ["pairs.yaml", "risk.yaml", "brokers.yaml", "strategies.yaml"]:
        config_path = os.path.join(config_dir, config_file)
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                config_name = config_file.replace('.yaml', '')
                config[config_name] = yaml.safe_load(f)
    
    return config


@pytest.fixture
def test_account_balance():
    """Default test account balance."""
    return 10000.0


@pytest.fixture
def test_pairs():
    """List of test trading pairs."""
    return ["EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD"]


# ============================================================================
# Sample OHLC Data Generators
# ============================================================================

@pytest.fixture
def sample_ohlcv_data():
    """
    Generate sample OHLCV data for testing.
    
    Returns:
        DataFrame with OHLCV columns
    """
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=1000, freq='1H')
    
    # Generate realistic price data with trends
    initial_price = 1.1000
    returns = np.random.normal(0.0001, 0.001, len(dates))
    close_prices = initial_price * np.exp(np.cumsum(returns))
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': close_prices * (1 + np.random.uniform(-0.0005, 0.0005, len(dates))),
        'high': close_prices * (1 + np.random.uniform(0.0005, 0.0015, len(dates))),
        'low': close_prices * (1 - np.random.uniform(0.0005, 0.0015, len(dates))),
        'close': close_prices,
        'volume': np.random.randint(100, 10000, len(dates)),
    })
    
    # Ensure high is highest and low is lowest
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    df.set_index('timestamp', inplace=True)
    return df


@pytest.fixture
def sample_ohlcv_trending():
    """
    Generate trending OHLCV data for testing trend strategies.
    
    Returns:
        DataFrame with strong uptrend
    """
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=500, freq='1H')
    
    # Strong uptrend with noise
    trend = np.linspace(0, 0.1, len(dates))
    noise = np.random.normal(0, 0.002, len(dates))
    returns = trend + noise
    
    initial_price = 1.1000
    close_prices = initial_price * np.exp(np.cumsum(returns))
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': close_prices * (1 + np.random.uniform(-0.0005, 0.0005, len(dates))),
        'high': close_prices * (1 + np.random.uniform(0.0005, 0.0015, len(dates))),
        'low': close_prices * (1 - np.random.uniform(0.0005, 0.0015, len(dates))),
        'close': close_prices,
        'volume': np.random.randint(100, 10000, len(dates)),
    })
    
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    df.set_index('timestamp', inplace=True)
    return df


@pytest.fixture
def sample_ohlcv_ranging():
    """
    Generate ranging/sideways OHLCV data.
    
    Returns:
        DataFrame with no clear trend
    """
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=500, freq='1H')
    
    # Mean-reverting process
    initial_price = 1.1000
    mean_level = 0
    prices = [initial_price]
    
    for _ in range(len(dates) - 1):
        # Mean reversion with noise
        current = prices[-1]
        mean_rev = -0.1 * (current - initial_price) / initial_price
        noise = np.random.normal(0, 0.001)
        new_price = current * (1 + mean_rev + noise)
        prices.append(new_price)
    
    close_prices = np.array(prices)
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': close_prices * (1 + np.random.uniform(-0.0005, 0.0005, len(dates))),
        'high': close_prices * (1 + np.random.uniform(0.0005, 0.0015, len(dates))),
        'low': close_prices * (1 - np.random.uniform(0.0005, 0.0015, len(dates))),
        'close': close_prices,
        'volume': np.random.randint(100, 10000, len(dates)),
    })
    
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    df.set_index('timestamp', inplace=True)
    return df


@pytest.fixture
def sample_ohlcv_volatile():
    """
    Generate highly volatile OHLCV data.
    
    Returns:
        DataFrame with high volatility
    """
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=500, freq='1H')
    
    # High volatility returns
    initial_price = 1.1000
    returns = np.random.normal(0, 0.005, len(dates))  # 5x normal volatility
    close_prices = initial_price * np.exp(np.cumsum(returns))
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': close_prices * (1 + np.random.uniform(-0.002, 0.002, len(dates))),
        'high': close_prices * (1 + np.random.uniform(0.002, 0.005, len(dates))),
        'low': close_prices * (1 - np.random.uniform(0.002, 0.005, len(dates))),
        'close': close_prices,
        'volume': np.random.randint(100, 10000, len(dates)),
    })
    
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    df.set_index('timestamp', inplace=True)
    return df


@pytest.fixture
def sample_ohlcv_crisis():
    """
    Generate crisis-period OHLCV data (flash crash scenario).
    
    Returns:
        DataFrame with sudden large drop
    """
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=500, freq='1H')
    
    # Normal period followed by crash
    initial_price = 1.1000
    returns = np.random.normal(0.0001, 0.001, len(dates))
    
    # Insert crash at midpoint
    crash_idx = len(dates) // 2
    returns[crash_idx] = -0.15  # 15% drop in one bar
    returns[crash_idx + 1:crash_idx + 10] = np.random.normal(-0.01, 0.005, 9)  # High volatility after
    
    close_prices = initial_price * np.exp(np.cumsum(returns))
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': close_prices * (1 + np.random.uniform(-0.001, 0.001, len(dates))),
        'high': close_prices * (1 + np.random.uniform(0.001, 0.003, len(dates))),
        'low': close_prices * (1 - np.random.uniform(0.001, 0.003, len(dates))),
        'close': close_prices,
        'volume': np.random.randint(100, 10000, len(dates)),
    })
    
    # Extra volatility during crash
    df.loc[df.index[crash_idx]:df.index[crash_idx + 10], 'volume'] *= 5
    
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    df.set_index('timestamp', inplace=True)
    return df


@pytest.fixture
def sample_ohlcv_multiday():
    """
    Generate multi-day OHLCV data with realistic daily patterns.
    
    Returns:
        DataFrame with 90 days of hourly data
    """
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=90*24, freq='1H')
    
    initial_price = 1.1000
    returns = np.random.normal(0.00001, 0.001, len(dates))
    close_prices = initial_price * np.exp(np.cumsum(returns))
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': close_prices * (1 + np.random.uniform(-0.0005, 0.0005, len(dates))),
        'high': close_prices * (1 + np.random.uniform(0.0005, 0.0015, len(dates))),
        'low': close_prices * (1 - np.random.uniform(0.0005, 0.0015, len(dates))),
        'close': close_prices,
        'volume': np.random.randint(100, 10000, len(dates)),
    })
    
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    df.set_index('timestamp', inplace=True)
    return df


# ============================================================================
# Mock Broker Connections
# ============================================================================

@pytest.fixture
def mock_broker():
    """
    Create a mock broker for testing order execution.
    
    Returns:
        Mock broker with typical methods
    """
    broker = Mock()
    
    # Mock balance
    broker.get_account_balance = Mock(return_value=10000.0)
    broker.get_equity = Mock(return_value=10000.0)
    
    # Mock order methods
    broker.place_order = AsyncMock(return_value={
        'order_id': 'TEST-12345',
        'status': 'accepted',
        'fill_price': 1.1000,
    })
    
    broker.cancel_order = AsyncMock(return_value={'status': 'cancelled'})
    broker.get_order_status = AsyncMock(return_value='filled')
    broker.get_open_orders = AsyncMock(return_value=[])
    
    # Mock position methods
    broker.get_positions = AsyncMock(return_value=[])
    broker.get_position = AsyncMock(return_value=None)
    broker.close_position = AsyncMock(return_value={'status': 'closed'})
    
    # Mock market data
    broker.get_current_price = AsyncMock(return_value=1.1000)
    broker.get_bid_ask = AsyncMock(return_value={'bid': 1.0995, 'ask': 1.1005})
    
    # Mock connection status
    broker.is_connected = Mock(return_value=True)
    broker.connect = AsyncMock(return_value=True)
    broker.disconnect = AsyncMock()
    
    return broker


@pytest.fixture
def mock_ccxt_broker():
    """
    Create a mock CCXT broker instance.
    
    Returns:
        Mock CCXT exchange
    """
    exchange = Mock()
    exchange.id = 'oanda'
    
    # Mock fetch methods
    exchange.fetch_balance = AsyncMock(return_value={
        'free': {'USD': 10000.0},
        'used': {'USD': 0.0},
        'total': {'USD': 10000.0},
    })
    
    exchange.fetch_ticker = AsyncMock(return_value={
        'symbol': 'EUR/USD',
        'bid': 1.0995,
        'ask': 1.1005,
        'last': 1.1000,
        'timestamp': int(datetime.now().timestamp() * 1000),
    })
    
    exchange.fetch_ohlcv = AsyncMock(return_value=[
        [int(datetime.now().timestamp() * 1000), 1.0990, 1.1010, 1.0985, 1.1000, 1000],
    ])
    
    exchange.create_order = AsyncMock(return_value={
        'id': 'TEST-12345',
        'status': 'closed',
        'filled': 100000,
        'average': 1.1000,
    })
    
    exchange.cancel_order = AsyncMock(return_value={'status': 'canceled'})
    exchange.fetch_order = AsyncMock(return_value={'status': 'closed', 'filled': 100000})
    exchange.fetch_open_orders = AsyncMock(return_value=[])
    
    return exchange


@pytest.fixture
def mock_ib_broker():
    """
    Create a mock Interactive Brokers connection.
    
    Returns:
        Mock IB client
    """
    ib = Mock()
    
    # Mock connection
    ib.isConnected = Mock(return_value=True)
    ib.connect = Mock(return_value=True)
    ib.disconnect = Mock()
    
    # Mock account info
    ib.accountValues = Mock(return_value=[
        Mock(tag='NetLiquidation', value='10000.0', currency='USD'),
    ])
    
    # Mock order methods
    ib.placeOrder = Mock(return_value=Mock(orderId=12345))
    ib.cancelOrder = Mock()
    ib.reqOpenOrders = Mock(return_value=[])
    
    # Mock positions
    ib.positions = Mock(return_value=[])
    
    return ib


# ============================================================================
# Mock Risk Manager
# ============================================================================

@pytest.fixture
def mock_risk_manager():
    """
    Create a mock risk manager for testing.
    
    Returns:
        Mock RiskManager instance
    """
    from core.risk_manager import RiskCheck, RiskStatus
    
    risk_manager = Mock()
    risk_manager.initial_balance = 10000.0
    risk_manager.current_balance = 10000.0
    risk_manager.peak_balance = 10000.0
    risk_manager.risk_status = RiskStatus.NORMAL
    risk_manager.positions = {}
    risk_manager.trades = []
    
    # Mock check_trade to always approve
    risk_manager.check_trade = Mock(return_value=RiskCheck(
        approved=True,
        position_size=100000,
        reason="All risk checks passed",
        stop_loss=1.0950,
        take_profit=[1.1075, 1.1125, 1.1200],
    ))
    
    # Mock other methods
    risk_manager.update_position = Mock()
    risk_manager.close_position = Mock()
    risk_manager.update_balance = Mock()
    risk_manager.check_account_protection = Mock(return_value=True)
    risk_manager.calculate_position_size = Mock(return_value=100000)
    
    return risk_manager


# ============================================================================
# Mock Execution Engine
# ============================================================================

@pytest.fixture
def mock_execution_engine():
    """
    Create a mock execution engine.
    
    Returns:
        Mock Executor instance
    """
    executor = Mock()
    
    # Mock execute_trade
    executor.execute_trade = AsyncMock(return_value={
        'success': True,
        'order_id': 'TEST-12345',
        'fill_price': 1.1000,
        'filled_size': 100000,
        'status': 'filled',
    })
    
    # Mock cancel_order
    executor.cancel_order = AsyncMock(return_value={'status': 'cancelled'})
    
    # Mock get methods
    executor.get_open_orders = AsyncMock(return_value=[])
    executor.get_positions = AsyncMock(return_value=[])
    executor.get_account_balance = Mock(return_value=10000.0)
    
    # Mock close_position
    executor.close_position = AsyncMock(return_value={'status': 'closed'})
    
    # Mock broker selection
    executor.select_broker = Mock(return_value='primary_broker')
    
    return executor


# ============================================================================
# Mock Monitoring Components
# ============================================================================

@pytest.fixture
def mock_telegram_bot():
    """
    Create a mock Telegram bot.
    
    Returns:
        Mock TelegramBot instance
    """
    bot = Mock()
    
    bot.send_message = AsyncMock()
    bot.send_alert = AsyncMock()
    bot.send_trade_notification = AsyncMock()
    bot.send_status_update = AsyncMock()
    bot.is_running = Mock(return_value=False)
    bot.start = AsyncMock()
    bot.stop = AsyncMock()
    
    return bot


@pytest.fixture
def mock_metrics_logger():
    """
    Create a mock metrics logger.
    
    Returns:
        Mock MetricsLogger instance
    """
    logger = Mock()
    
    logger.log_trade = AsyncMock()
    logger.log_position = AsyncMock()
    logger.log_balance = AsyncMock()
    logger.log_performance = AsyncMock()
    logger.log_risk_metrics = AsyncMock()
    logger.is_connected = Mock(return_value=True)
    logger.connect = AsyncMock()
    logger.disconnect = AsyncMock()
    
    return logger


@pytest.fixture
def mock_alert_system():
    """
    Create a mock alert system.
    
    Returns:
        Mock AlertSystem instance
    """
    alerts = Mock()
    
    alerts.send_alert = AsyncMock()
    alerts.check_thresholds = Mock(return_value=[])
    alerts.subscribe = Mock()
    alerts.unsubscribe = Mock()
    
    return alerts


# ============================================================================
# Test Database Setup
# ============================================================================

@pytest.fixture
def temp_test_db(tmp_path):
    """
    Create a temporary test database.
    
    Args:
        tmp_path: pytest tmp_path fixture
        
    Returns:
        Path to temporary database file
    """
    db_path = tmp_path / "test_trades.db"
    return str(db_path)


# ============================================================================
# Test Strategy Fixtures
# ============================================================================

@pytest.fixture
def sample_strategy_config():
    """
    Sample strategy configuration for testing.
    
    Returns:
        Dict with strategy parameters
    """
    return {
        'entry': {
            'min_confluence_score': 3,
            'liquidity_sweep_lookback': 20,
            'reversal_candle_threshold': 0.6,
        },
        'exit': {
            'trailing_stop': {
                'enabled': True,
                'atr_multiplier': 1.8,
            },
            'time_decay_hours': 72,
        },
        'risk': {
            'stop_loss_atr_multiplier': 1.2,
            'min_risk_reward': 2.5,
        },
    }


@pytest.fixture
def sample_trade_signal():
    """
    Sample trade signal for testing.
    
    Returns:
        TradeSignal object
    """
    from strategies.base_strategy import TradeSignal, SignalType
    
    return TradeSignal(
        signal_type=SignalType.LONG,
        entry_price=1.1000,
        stop_loss=1.0950,
        take_profit=[1.1075, 1.1125, 1.1200],
        confidence=0.85,
        metadata={
            'confluence_score': 4,
            'pattern': 'liquidity_sweep',
            'regime': 'trending',
        }
    )


# ============================================================================
# Utility Functions
# ============================================================================

def generate_sample_trades(n_trades: int, win_rate: float = 0.6) -> List[Dict]:
    """
    Generate sample trade records for testing.
    
    Args:
        n_trades: Number of trades to generate
        win_rate: Percentage of winning trades (0-1)
        
    Returns:
        List of trade dictionaries
    """
    np.random.seed(42)
    trades = []
    
    for i in range(n_trades):
        is_win = np.random.random() < win_rate
        entry_price = 1.1000 + np.random.uniform(-0.01, 0.01)
        
        if is_win:
            exit_price = entry_price * (1 + np.random.uniform(0.005, 0.02))
            pnl = (exit_price - entry_price) * 100000
        else:
            exit_price = entry_price * (1 - np.random.uniform(0.003, 0.008))
            pnl = (exit_price - entry_price) * 100000
        
        trades.append({
            'trade_id': f'TRADE-{i:05d}',
            'pair': np.random.choice(['EUR/USD', 'GBP/USD', 'USD/JPY']),
            'side': np.random.choice(['long', 'short']),
            'entry_time': datetime.now() - timedelta(hours=n_trades - i),
            'exit_time': datetime.now() - timedelta(hours=n_trades - i - 1),
            'entry_price': entry_price,
            'exit_price': exit_price,
            'size': 100000,
            'pnl': pnl,
            'status': 'closed',
        })
    
    return trades


@pytest.fixture
def sample_trades():
    """Fixture providing sample trade records."""
    return generate_sample_trades(50, win_rate=0.6)


# ============================================================================
# Performance Benchmarking
# ============================================================================

@pytest.fixture
def benchmark_config():
    """
    Configuration for performance benchmarks.
    
    Returns:
        Dict with benchmark thresholds
    """
    return {
        'backtest': {
            'max_time_10_years': 60.0,  # seconds
            'max_memory_mb': 500,
        },
        'execution': {
            'max_order_latency_ms': 100,
            'max_risk_check_ms': 100,
        },
        'data_processing': {
            'max_indicator_calc_ms': 50,
        }
    }


# ============================================================================
# Async Test Helpers
# ============================================================================

@pytest.fixture
def event_loop():
    """Create an event loop for async tests."""
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ============================================================================
# Cleanup Fixtures
# ============================================================================

@pytest.fixture(autouse=True)
def cleanup_after_test():
    """
    Cleanup fixture that runs after each test.
    
    Ensures no test artifacts remain after test execution.
    """
    yield
    # Cleanup code here if needed
    pass
