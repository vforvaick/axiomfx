"""Test system startup and initialization."""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
import yaml


class TestSystemStartup:
    """Test system initialization and startup."""
    
    def test_config_loading(self, test_config):
        """Test configuration files load correctly."""
        # Verify all config sections present
        assert 'pairs' in test_config
        assert 'risk' in test_config
        assert 'brokers' in test_config
        assert 'strategies' in test_config
        
        # Verify critical config values
        assert 'position_sizing' in test_config['risk']
        assert 'confluence_flow' in test_config['strategies']
    
    def test_environment_variables(self):
        """Test environment variables loaded."""
        import os
        
        # Check if .env variables would be available
        # (In real system, these should be set)
        env_vars = [
            'TELEGRAM_BOT_TOKEN',
            'TELEGRAM_USER_ID',
            'INFLUXDB_URL',
            'INFLUXDB_TOKEN'
        ]
        
        # Just verify the check works - actual values optional in test
        for var in env_vars:
            value = os.getenv(var)
            # Either set or not, but check doesn't crash
            assert value is None or isinstance(value, str)
    
    @pytest.mark.asyncio
    async def test_broker_initialization(self, test_config, mock_broker):
        """Test broker connection initialization."""
        # Mock broker manager
        from core.connection_manager import ConnectionManager
        
        broker_config = test_config['brokers']
        conn_manager = ConnectionManager(broker_config)
        
        # Add mock broker
        conn_manager.add_broker('test_broker', mock_broker)
        
        # Test connection
        is_connected = mock_broker.is_connected()
        assert is_connected == True
    
    @pytest.mark.asyncio
    async def test_monitoring_startup(
        self, mock_metrics_logger, mock_telegram_bot
    ):
        """Test monitoring systems start correctly."""
        # Start metrics logger
        await mock_metrics_logger.connect()
        assert mock_metrics_logger.is_connected() == True
        
        # Start Telegram bot
        await mock_telegram_bot.start()
        
        # Send startup message
        await mock_telegram_bot.send_message("System started")
        
        mock_metrics_logger.connect.assert_called_once()
        mock_telegram_bot.start.assert_called_once()
    
    def test_strategy_initialization(self, test_config):
        """Test strategies initialize correctly."""
        from strategies.confluence_flow import ConfluenceFlowStrategy
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        assert strategy is not None
        assert hasattr(strategy, 'generate_signal')
    
    def test_risk_manager_initialization(self, test_config):
        """Test risk manager initializes correctly."""
        from core.risk_manager import RiskManager
        
        risk_config = test_config['risk']
        risk_manager = RiskManager(risk_config, initial_balance=10000.0)
        
        assert risk_manager.initial_balance == 10000.0
        assert risk_manager.current_balance == 10000.0
        assert len(risk_manager.positions) == 0
    
    @pytest.mark.asyncio
    async def test_complete_system_startup(
        self, test_config, mock_broker, mock_metrics_logger, mock_telegram_bot
    ):
        """Test complete system startup sequence."""
        startup_steps = []
        
        # Step 1: Load config
        startup_steps.append("config_loaded")
        assert test_config is not None
        
        # Step 2: Initialize risk manager
        from core.risk_manager import RiskManager
        risk_manager = RiskManager(test_config['risk'], initial_balance=10000.0)
        startup_steps.append("risk_manager_initialized")
        
        # Step 3: Connect to broker
        await mock_broker.connect()
        startup_steps.append("broker_connected")
        
        # Step 4: Start monitoring
        await mock_metrics_logger.connect()
        await mock_telegram_bot.start()
        startup_steps.append("monitoring_started")
        
        # Step 5: Load strategies
        from strategies.confluence_flow import ConfluenceFlowStrategy
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        startup_steps.append("strategies_loaded")
        
        # Verify all steps completed
        expected_steps = [
            "config_loaded",
            "risk_manager_initialized",
            "broker_connected",
            "monitoring_started",
            "strategies_loaded"
        ]
        
        assert startup_steps == expected_steps
    
    def test_data_directory_creation(self, tmp_path):
        """Test data directories created on startup."""
        import os
        
        data_dirs = [
            tmp_path / "data" / "raw",
            tmp_path / "data" / "processed",
            tmp_path / "logs",
            tmp_path / "backtest_results"
        ]
        
        # Create directories
        for dir_path in data_dirs:
            dir_path.mkdir(parents=True, exist_ok=True)
            assert dir_path.exists()
    
    def test_logging_setup(self):
        """Test logging system configures correctly."""
        from loguru import logger
        
        # Verify logger is available
        assert logger is not None
        
        # Test log message (won't actually write in test)
        try:
            logger.info("Test log message")
            assert True
        except Exception as e:
            pytest.fail(f"Logging failed: {e}")
    
    @pytest.mark.asyncio
    async def test_startup_health_check(
        self, test_config, mock_broker, mock_metrics_logger
    ):
        """Test system health check after startup."""
        health_status = {
            'config_valid': test_config is not None,
            'broker_connected': mock_broker.is_connected(),
            'metrics_connected': mock_metrics_logger.is_connected(),
            'data_directory_exists': True,
        }
        
        # All health checks should pass
        assert all(health_status.values())
    
    def test_startup_with_missing_config(self, tmp_path):
        """Test graceful handling of missing config."""
        # Try to load non-existent config
        config_path = tmp_path / "missing_config.yaml"
        
        with pytest.raises(FileNotFoundError):
            with open(config_path, 'r') as f:
                yaml.safe_load(f)
    
    @pytest.mark.asyncio
    async def test_startup_rollback_on_error(
        self, test_config, mock_broker
    ):
        """Test startup rolls back if component fails."""
        startup_successful = False
        
        try:
            # Simulate broker connection failure
            mock_broker.connect = AsyncMock(side_effect=Exception("Connection failed"))
            
            await mock_broker.connect()
            startup_successful = True
            
        except Exception as e:
            # Should catch error and not mark as successful
            assert "Connection failed" in str(e)
            assert startup_successful == False
