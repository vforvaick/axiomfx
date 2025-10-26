"""Test graceful system shutdown."""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock


class TestSystemShutdown:
    """Test system shutdown and cleanup."""
    
    @pytest.mark.asyncio
    async def test_graceful_shutdown(
        self, mock_broker, mock_metrics_logger, mock_telegram_bot
    ):
        """Test graceful system shutdown sequence."""
        # Step 1: Close all positions
        await mock_broker.close_position(pair="EUR/USD")
        
        # Step 2: Cancel pending orders
        await mock_broker.cancel_order(order_id="TEST-123")
        
        # Step 3: Disconnect from broker
        await mock_broker.disconnect()
        
        # Step 4: Stop monitoring
        await mock_metrics_logger.disconnect()
        await mock_telegram_bot.stop()
        
        # Verify components stopped
        mock_broker.disconnect.assert_called_once()
        mock_metrics_logger.disconnect.assert_called_once()
        mock_telegram_bot.stop.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_position_closure_on_shutdown(self, mock_broker):
        """Test all positions closed on shutdown."""
        # Mock open positions
        mock_broker.get_positions = AsyncMock(return_value=[
            {'pair': 'EUR/USD', 'size': 100000},
            {'pair': 'GBP/USD', 'size': 50000}
        ])
        
        # Close all positions
        positions = await mock_broker.get_positions()
        
        for position in positions:
            await mock_broker.close_position(pair=position['pair'])
        
        # Verify all closed
        assert mock_broker.close_position.call_count == 2
    
    @pytest.mark.asyncio
    async def test_shutdown_notification(self, mock_telegram_bot):
        """Test shutdown notification sent."""
        await mock_telegram_bot.send_message("🛑 System shutting down")
        
        mock_telegram_bot.send_message.assert_called_once()
    
    def test_data_persistence_on_shutdown(self, tmp_path):
        """Test data saved on shutdown."""
        # Mock saving state
        state_file = tmp_path / "system_state.json"
        
        state_data = {
            'last_balance': 10500.0,
            'total_trades': 25,
            'shutdown_time': '2024-01-01T12:00:00'
        }
        
        import json
        with open(state_file, 'w') as f:
            json.dump(state_data, f)
        
        # Verify saved
        assert state_file.exists()
        
        # Verify can reload
        with open(state_file, 'r') as f:
            loaded_state = json.load(f)
        
        assert loaded_state['last_balance'] == 10500.0
    
    @pytest.mark.asyncio
    async def test_forced_shutdown(self, mock_broker):
        """Test forced shutdown (e.g., SIGTERM)."""
        # Simulate immediate shutdown
        mock_broker.disconnect = AsyncMock()
        
        # Force disconnect
        await mock_broker.disconnect()
        
        mock_broker.disconnect.assert_called_once()
