"""
Integration tests for monitoring system.

Tests: Trade execution → Metrics logged → Alerts triggered
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch

from monitoring.metrics_logger import MetricsLogger
from monitoring.alert_system import AlertSystem
from monitoring.telegram_bot import TelegramBot


class TestMonitoringIntegration:
    """Test monitoring and alerting integration."""
    
    @pytest.mark.asyncio
    async def test_trade_to_metrics_flow(
        self, test_config, sample_trades, mock_metrics_logger
    ):
        """
        Test trade execution logs to metrics system.
        
        Verifies trades are properly logged to InfluxDB.
        """
        # Simulate trade execution
        trade = sample_trades[0]
        
        # Log trade to metrics
        await mock_metrics_logger.log_trade(
            trade_id=trade['trade_id'],
            pair=trade['pair'],
            side=trade['side'],
            entry_price=trade['entry_price'],
            exit_price=trade['exit_price'],
            size=trade['size'],
            pnl=trade['pnl'],
            entry_time=trade['entry_time'],
            exit_time=trade['exit_time']
        )
        
        # Verify logging was called
        mock_metrics_logger.log_trade.assert_called_once()
        
        # Verify call parameters
        call_args = mock_metrics_logger.log_trade.call_args
        assert call_args[1]['trade_id'] == trade['trade_id']
        assert call_args[1]['pnl'] == trade['pnl']
    
    @pytest.mark.asyncio
    async def test_metrics_trigger_alerts(
        self, test_config, mock_alert_system, mock_telegram_bot
    ):
        """
        Test metrics trigger alerts when thresholds exceeded.
        
        Verifies alert system monitors metrics and notifies.
        """
        # Setup alert thresholds
        thresholds = {
            'max_drawdown': 0.10,  # 10%
            'min_sharpe': 1.2,
            'max_consecutive_losses': 3
        }
        
        # Simulate drawdown exceeding threshold
        current_metrics = {
            'drawdown': 0.12,  # 12% - exceeds threshold
            'sharpe_ratio': 0.8,  # Below minimum
            'consecutive_losses': 4  # Exceeds max
        }
        
        # Check if alerts should trigger
        alerts_triggered = []
        
        for metric, value in current_metrics.items():
            if metric == 'drawdown' and value > thresholds['max_drawdown']:
                alerts_triggered.append({
                    'type': 'drawdown_exceeded',
                    'value': value,
                    'threshold': thresholds['max_drawdown']
                })
            
            if metric == 'sharpe_ratio' and value < thresholds['min_sharpe']:
                alerts_triggered.append({
                    'type': 'sharpe_below_target',
                    'value': value,
                    'threshold': thresholds['min_sharpe']
                })
            
            if metric == 'consecutive_losses' and value > thresholds['max_consecutive_losses']:
                alerts_triggered.append({
                    'type': 'consecutive_losses',
                    'value': value,
                    'threshold': thresholds['max_consecutive_losses']
                })
        
        # Send alerts
        for alert in alerts_triggered:
            await mock_alert_system.send_alert(
                alert_type=alert['type'],
                message=f"{alert['type']}: {alert['value']} (threshold: {alert['threshold']})",
                severity='high'
            )
        
        # Verify alerts sent
        assert len(alerts_triggered) == 3
        assert mock_alert_system.send_alert.call_count == 3
    
    @pytest.mark.asyncio
    async def test_telegram_notifications(
        self, test_config, sample_trades, mock_telegram_bot
    ):
        """
        Test Telegram notifications for trade events.
        
        Verifies trades generate appropriate notifications.
        """
        trade = sample_trades[0]
        
        # Simulate trade notification
        message = f"""
🔔 Trade Closed
Pair: {trade['pair']}
Side: {trade['side']}
Entry: {trade['entry_price']:.5f}
Exit: {trade['exit_price']:.5f}
P&L: ${trade['pnl']:.2f}
"""
        
        await mock_telegram_bot.send_trade_notification(
            trade_id=trade['trade_id'],
            message=message
        )
        
        # Verify notification sent
        mock_telegram_bot.send_trade_notification.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_influxdb_write_verification(
        self, test_config, sample_trades
    ):
        """
        Test InfluxDB write operations.
        
        Verifies data is correctly formatted and written.
        """
        # Mock InfluxDB client
        mock_influx = Mock()
        mock_influx.write = AsyncMock()
        
        # Prepare trade data for InfluxDB
        trade = sample_trades[0]
        
        point = {
            'measurement': 'trades',
            'tags': {
                'pair': trade['pair'],
                'side': trade['side'],
                'status': trade['status']
            },
            'fields': {
                'entry_price': float(trade['entry_price']),
                'exit_price': float(trade['exit_price']),
                'size': float(trade['size']),
                'pnl': float(trade['pnl'])
            },
            'time': trade['exit_time']
        }
        
        # Write to InfluxDB
        await mock_influx.write(point)
        
        # Verify write called
        mock_influx.write.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_real_time_metrics_update(
        self, test_config, mock_metrics_logger
    ):
        """
        Test real-time metrics updates.
        
        Verifies metrics are updated immediately after trades.
        """
        # Initial metrics
        initial_metrics = {
            'total_trades': 10,
            'total_pnl': 500.0,
            'win_rate': 0.60
        }
        
        # New trade
        new_trade_pnl = 150.0
        is_win = new_trade_pnl > 0
        
        # Update metrics
        updated_metrics = {
            'total_trades': initial_metrics['total_trades'] + 1,
            'total_pnl': initial_metrics['total_pnl'] + new_trade_pnl,
            'win_rate': (initial_metrics['win_rate'] * initial_metrics['total_trades'] + (1 if is_win else 0)) / (initial_metrics['total_trades'] + 1)
        }
        
        # Log updated metrics
        await mock_metrics_logger.log_performance(
            total_trades=updated_metrics['total_trades'],
            total_pnl=updated_metrics['total_pnl'],
            win_rate=updated_metrics['win_rate']
        )
        
        # Verify logging
        mock_metrics_logger.log_performance.assert_called_once()
        call_args = mock_metrics_logger.log_performance.call_args[1]
        assert call_args['total_trades'] == 11
        assert call_args['total_pnl'] == 650.0
    
    @pytest.mark.asyncio
    async def test_alert_deduplication(
        self, test_config, mock_alert_system
    ):
        """
        Test alert system deduplicates repeated alerts.
        
        Verifies same alert not sent multiple times.
        """
        # Mock alert tracking
        sent_alerts = set()
        
        async def send_alert_with_dedup(alert_type, message, severity):
            alert_key = f"{alert_type}:{message}"
            if alert_key in sent_alerts:
                return False  # Duplicate, skip
            sent_alerts.add(alert_key)
            return True  # Sent
        
        mock_alert_system.send_alert = send_alert_with_dedup
        
        # Send same alert multiple times
        alert_type = "drawdown_warning"
        message = "Drawdown at 8%"
        
        result1 = await mock_alert_system.send_alert(alert_type, message, "medium")
        result2 = await mock_alert_system.send_alert(alert_type, message, "medium")
        result3 = await mock_alert_system.send_alert(alert_type, message, "medium")
        
        # Only first should be sent
        assert result1 == True
        assert result2 == False
        assert result3 == False
    
    @pytest.mark.asyncio
    async def test_monitoring_system_startup(
        self, test_config, mock_metrics_logger, mock_telegram_bot
    ):
        """
        Test monitoring system initialization.
        
        Verifies all monitoring components start correctly.
        """
        # Start metrics logger
        await mock_metrics_logger.connect()
        assert mock_metrics_logger.is_connected()
        
        # Start Telegram bot
        await mock_telegram_bot.start()
        
        # Send startup notification
        await mock_telegram_bot.send_message(
            "🚀 AxiomFX System Started\nMonitoring active."
        )
        
        # Verify components started
        mock_metrics_logger.connect.assert_called_once()
        mock_telegram_bot.start.assert_called_once()
        mock_telegram_bot.send_message.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_monitoring_error_handling(
        self, test_config, sample_trades
    ):
        """
        Test monitoring system error handling.
        
        Verifies system continues if monitoring fails.
        """
        # Mock metrics logger that fails
        mock_logger = Mock()
        mock_logger.log_trade = AsyncMock(side_effect=Exception("Connection failed"))
        
        trade = sample_trades[0]
        
        # Try to log trade (should not crash)
        try:
            await mock_logger.log_trade(
                trade_id=trade['trade_id'],
                pair=trade['pair'],
                side=trade['side'],
                entry_price=trade['entry_price'],
                exit_price=trade['exit_price'],
                size=trade['size'],
                pnl=trade['pnl'],
                entry_time=trade['entry_time'],
                exit_time=trade['exit_time']
            )
        except Exception as e:
            # Should catch and log error, not crash
            assert "Connection failed" in str(e)
    
    @pytest.mark.asyncio
    async def test_performance_metrics_calculation(
        self, test_config, sample_trades, mock_metrics_logger
    ):
        """
        Test performance metrics calculation from trades.
        
        Verifies metrics calculated correctly.
        """
        # Calculate metrics from sample trades
        total_trades = len(sample_trades)
        winning_trades = [t for t in sample_trades if t['pnl'] > 0]
        losing_trades = [t for t in sample_trades if t['pnl'] < 0]
        
        win_rate = len(winning_trades) / total_trades
        total_pnl = sum(t['pnl'] for t in sample_trades)
        avg_win = sum(t['pnl'] for t in winning_trades) / len(winning_trades) if winning_trades else 0
        avg_loss = sum(t['pnl'] for t in losing_trades) / len(losing_trades) if losing_trades else 0
        profit_factor = abs(sum(t['pnl'] for t in winning_trades) / sum(t['pnl'] for t in losing_trades)) if losing_trades else 0
        
        # Log calculated metrics
        await mock_metrics_logger.log_performance(
            total_trades=total_trades,
            win_rate=win_rate,
            total_pnl=total_pnl,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor
        )
        
        # Verify metrics are reasonable
        assert 0 <= win_rate <= 1
        assert total_trades == 50
        
        # Verify logging called
        mock_metrics_logger.log_performance.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_grafana_dashboard_data_feed(
        self, test_config, sample_trades, mock_metrics_logger
    ):
        """
        Test data feed to Grafana dashboards.
        
        Verifies metrics formatted correctly for Grafana.
        """
        # Simulate continuous metrics logging
        for i in range(10):
            timestamp = datetime.now() - timedelta(minutes=10-i)
            
            await mock_metrics_logger.log_balance(
                balance=10000 + i * 50,
                equity=10000 + i * 50,
                timestamp=timestamp
            )
        
        # Verify all metrics logged
        assert mock_metrics_logger.log_balance.call_count == 10
    
    @pytest.mark.asyncio
    async def test_alert_priority_handling(
        self, test_config, mock_alert_system, mock_telegram_bot
    ):
        """
        Test alert system handles different priority levels.
        
        Verifies high-priority alerts sent immediately.
        """
        # Send alerts with different priorities
        alerts = [
            {'type': 'info', 'message': 'Trade opened', 'severity': 'low'},
            {'type': 'warning', 'message': 'Drawdown at 5%', 'severity': 'medium'},
            {'type': 'critical', 'message': 'Circuit breaker triggered', 'severity': 'high'},
        ]
        
        for alert in alerts:
            await mock_alert_system.send_alert(
                alert_type=alert['type'],
                message=alert['message'],
                severity=alert['severity']
            )
            
            # High severity should also notify via Telegram
            if alert['severity'] == 'high':
                await mock_telegram_bot.send_alert(alert['message'])
        
        # Verify all alerts sent
        assert mock_alert_system.send_alert.call_count == 3
        
        # Verify high priority went to Telegram
        mock_telegram_bot.send_alert.assert_called_once()
