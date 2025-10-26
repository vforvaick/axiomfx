# AxiomFX Monitoring Setup Guide

Complete guide for setting up the AxiomFX monitoring and alerting system.

## Table of Contents

1. [Overview](#overview)
2. [Components](#components)
3. [Prerequisites](#prerequisites)
4. [Installation](#installation)
5. [Configuration](#configuration)
6. [Telegram Bot Setup](#telegram-bot-setup)
7. [InfluxDB Setup](#influxdb-setup)
8. [Grafana Setup](#grafana-setup)
9. [Alert Configuration](#alert-configuration)
10. [Usage Examples](#usage-examples)
11. [Troubleshooting](#troubleshooting)

## Overview

The AxiomFX monitoring system provides comprehensive real-time monitoring, alerting, and reporting for your trading operations.

### Key Features

- **Real-time Telegram Bot** - Interactive commands and automatic notifications
- **Metrics Logging** - Time-series data stored in InfluxDB
- **Grafana Dashboards** - Visual monitoring of performance
- **Alert System** - Multi-level alerts with multiple delivery channels
- **System Health Monitoring** - Track system resources and component health
- **Report Generation** - Automated daily/weekly/monthly reports
- **Health Checks** - Automatic health monitoring with recovery actions

## Components

### Core Components

1. **Telegram Bot** (`monitoring/telegram_bot.py`)
   - Interactive command interface
   - Real-time trade notifications
   - Daily/weekly summaries
   - Emergency controls

2. **Metrics Logger** (`monitoring/metrics_logger.py`)
   - InfluxDB integration
   - Batched writes for performance
   - Multiple metric types
   - Query capabilities

3. **Dashboard Builder** (`monitoring/dashboard_builder.py`)
   - Grafana dashboard generation
   - Customizable panels
   - Export to JSON

4. **Alert System** (`monitoring/alert_system.py`)
   - Rule-based alerts
   - Multiple channels
   - Suppression and aggregation
   - Priority routing

5. **System Monitor** (`monitoring/system_monitor.py`)
   - CPU/memory/disk tracking
   - Network connectivity checks
   - Performance degradation detection

6. **Report Generator** (`monitoring/report_generator.py`)
   - HTML/PDF reports
   - Trade journal
   - Performance analysis

7. **Notification Manager** (`monitoring/notification_manager.py`)
   - Unified notification interface
   - Multiple channels (Telegram, Email, SMS, Webhook)
   - Template system
   - Retry logic

8. **Health Checker** (`monitoring/health_checker.py`)
   - Periodic health checks
   - Auto-recovery actions
   - Health score calculation

## Prerequisites

### Required Software

```bash
# Python 3.12+
python3 --version

# Docker and Docker Compose (for InfluxDB and Grafana)
docker --version
docker-compose --version
```

### Python Dependencies

```bash
# Install required packages
pip install python-telegram-bot>=20.7
pip install influxdb-client>=1.38.0
pip install psutil>=5.9.0
pip install aiohttp>=3.9.0
pip install pandas>=2.1.0
pip install matplotlib>=3.8.0
pip install seaborn>=0.13.0
```

## Installation

### 1. Install Python Dependencies

```bash
cd /path/to/axiomfx-droid-orc
pip install -r requirements.txt
```

### 2. Start Infrastructure Services

```bash
# Start InfluxDB and Grafana
docker-compose up -d influxdb grafana
```

### 3. Verify Services

```bash
# Check if services are running
docker-compose ps

# InfluxDB should be accessible at http://localhost:8086
# Grafana should be accessible at http://localhost:3000
```

## Configuration

### Environment Variables

Create a `.env` file in the project root:

```bash
# Telegram Bot
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_ADMIN_USERS=123456789,987654321
TELEGRAM_ALLOWED_USERS=123456789,987654321,555555555

# InfluxDB
INFLUXDB_URL=http://localhost:8086
INFLUXDB_TOKEN=your_influxdb_token
INFLUXDB_ORG=axiomfx
INFLUXDB_BUCKET=trading_metrics

# Email (optional)
EMAIL_ENABLED=false
EMAIL_SMTP_SERVER=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_USERNAME=your_email@gmail.com
EMAIL_PASSWORD=your_app_password
EMAIL_RECIPIENTS=recipient1@example.com,recipient2@example.com

# Monitoring Settings
MONITORING_CHECK_INTERVAL=60
MONITORING_AUTO_RECOVERY=true
MONITORING_HEALTH_CHECK_INTERVAL=60
```

### Configuration Files

The monitoring system uses the following configuration structure:

```yaml
# config/monitoring.yaml (example)
telegram:
  enabled: true
  token: ${TELEGRAM_BOT_TOKEN}
  admin_users: ${TELEGRAM_ADMIN_USERS}
  allowed_users: ${TELEGRAM_ALLOWED_USERS}
  whitelist_enabled: true
  rate_limit:
    max_requests: 10
    time_window: 60

influxdb:
  enabled: true
  url: ${INFLUXDB_URL}
  token: ${INFLUXDB_TOKEN}
  org: ${INFLUXDB_ORG}
  bucket: ${INFLUXDB_BUCKET}
  batching:
    size: 100
    interval: 10.0
  retry:
    max_attempts: 3
    delay: 1.0

alerts:
  enabled: true
  channels:
    - telegram
    - email
  
email:
  enabled: ${EMAIL_ENABLED}
  smtp_server: ${EMAIL_SMTP_SERVER}
  smtp_port: ${EMAIL_SMTP_PORT}
  username: ${EMAIL_USERNAME}
  password: ${EMAIL_PASSWORD}
  from_address: ${EMAIL_USERNAME}
  recipients: ${EMAIL_RECIPIENTS}

system_monitor:
  check_interval: 60
  thresholds:
    cpu_percent: 80.0
    memory_percent: 85.0
    disk_percent: 90.0
    latency_ms: 1000.0

health_checker:
  check_interval: 60
  auto_recovery: true

reports:
  enabled: true
  output_dir: reports
  timezone: UTC
```

## Telegram Bot Setup

### 1. Create Telegram Bot

1. Talk to [@BotFather](https://t.me/botfather) on Telegram
2. Send `/newbot` command
3. Follow instructions to create your bot
4. Save the bot token

### 2. Get Your User ID

1. Talk to [@userinfobot](https://t.me/userinfobot)
2. Send any message to get your user ID
3. Add your user ID to `TELEGRAM_ADMIN_USERS` in `.env`

### 3. Configure Bot

Update `.env` with your bot token and user IDs:

```bash
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_ADMIN_USERS=123456789
TELEGRAM_ALLOWED_USERS=123456789,987654321
```

### 4. Test Bot

```python
import asyncio
from monitoring import TelegramBot

config = {
    "token": "your_bot_token",
    "enabled": True,
    "admin_users": [123456789],
    "allowed_users": [123456789],
}

bot = TelegramBot(config)

async def main():
    await bot.start()
    await bot.send_alert("Bot is online!", level="info")
    await asyncio.sleep(60)
    await bot.stop()

asyncio.run(main())
```

### Available Commands

```
/start - Welcome message
/help - Show all commands
/status - Current system status
/positions - Open positions
/today - Today's performance
/week - This week's performance
/month - This month's performance
/equity - Equity curve chart
/pause <pair> - Pause trading (admin only)
/resume <pair> - Resume trading (admin only)
/risk - Risk metrics
/emergency_stop - Emergency stop (admin only)
/logs - Recent system logs (admin only)
/config - Current configuration (admin only)
```

## InfluxDB Setup

### 1. Initial Setup

```bash
# Access InfluxDB UI
open http://localhost:8086

# Default credentials:
# Username: admin
# Password: admin123  (change this!)
```

### 2. Create Organization and Bucket

1. Log in to InfluxDB
2. Go to Settings → Organizations
3. Create organization: `axiomfx`
4. Go to Load Data → Buckets
5. Create bucket: `trading_metrics`
6. Go to Load Data → API Tokens
7. Generate token with read/write access
8. Copy token to `.env` file

### 3. Verify Connection

```python
from monitoring import MetricsLogger

config = {
    "url": "http://localhost:8086",
    "token": "your_influxdb_token",
    "org": "axiomfx",
    "bucket": "trading_metrics",
    "enabled": True
}

logger = MetricsLogger(config)

# Log test metric
import asyncio
asyncio.run(logger.log_account_metrics({
    "balance": 100000.0,
    "equity": 102000.0,
    "unrealized_pnl": 2000.0,
    "open_positions": 2
}))
```

## Grafana Setup

### 1. Initial Login

```bash
# Access Grafana
open http://localhost:3000

# Default credentials:
# Username: admin
# Password: admin  (change on first login)
```

### 2. Add InfluxDB Data Source

1. Go to Configuration → Data Sources
2. Click "Add data source"
3. Select "InfluxDB"
4. Configure:
   - **Name**: InfluxDB
   - **Query Language**: Flux
   - **URL**: http://influxdb:8086
   - **Organization**: axiomfx
   - **Token**: (your InfluxDB token)
   - **Default Bucket**: trading_metrics
5. Click "Save & Test"

### 3. Import Dashboard

```bash
# Dashboard is located at:
grafana/dashboards/axiomfx.json

# Import steps:
1. Go to Dashboards → Import
2. Upload axiomfx.json
3. Select InfluxDB as data source
4. Click "Import"
```

### 4. Customize Dashboard

- Adjust time ranges
- Modify refresh intervals
- Add custom panels
- Set up alerts

## Alert Configuration

### Default Alert Rules

The system includes several default alert rules:

1. **High Drawdown** - Triggers at 15% drawdown
2. **Daily Loss Limit** - Triggers when daily loss exceeds limit
3. **Consecutive Losses** - Triggers after 5 consecutive losses
4. **Circuit Breaker** - Triggers when circuit breaker activates
5. **High Exposure** - Triggers at 70% exposure
6. **System Error** - Triggers on high error rate
7. **Connection Lost** - Triggers on broker disconnection

### Custom Alert Rules

```python
from monitoring import AlertSystem, AlertRule, AlertLevel, AlertChannel

alert_system = AlertSystem(config)

# Create custom rule
custom_rule = AlertRule(
    name="large_position",
    condition=lambda data: data.get("position_size", 0) > 1000000,
    level=AlertLevel.WARNING,
    channels=[AlertChannel.TELEGRAM],
    message_template="Large position detected: {position_size:,} units",
    cooldown_seconds=300
)

alert_system.add_rule(custom_rule)

# Check rules against data
import asyncio
asyncio.run(alert_system.check_rules({
    "position_size": 1500000
}))
```

## Usage Examples

### Complete Monitoring System

```python
import asyncio
from monitoring import (
    TelegramBot,
    MetricsLogger,
    AlertSystem,
    SystemMonitor,
    NotificationManager,
    HealthChecker
)

async def main():
    # Initialize components
    telegram_bot = TelegramBot(telegram_config)
    metrics_logger = MetricsLogger(influxdb_config)
    alert_system = AlertSystem(alert_config)
    system_monitor = SystemMonitor(monitor_config)
    notification_manager = NotificationManager(notification_config)
    health_checker = HealthChecker(health_config)
    
    # Link components
    notification_manager.set_telegram_bot(telegram_bot)
    alert_system.register_channel(AlertChannel.TELEGRAM, telegram_bot)
    
    # Start all components
    await telegram_bot.start()
    await metrics_logger.start()
    await alert_system.start()
    await system_monitor.start()
    await notification_manager.start()
    await health_checker.start()
    
    # Log metrics periodically
    while True:
        # Log account metrics
        await metrics_logger.log_account_metrics({
            "balance": 100000.0,
            "equity": 102000.0,
            "unrealized_pnl": 2000.0,
            "open_positions": 2
        })
        
        # Log system metrics
        await metrics_logger.log_system_metrics()
        
        # Check alerts
        await alert_system.check_rules({
            "current_drawdown": 0.05,
            "total_exposure": 0.3
        })
        
        # Check health
        health_summary = health_checker.get_health_summary()
        print(f"Health Score: {health_summary['health_score']:.1f}")
        
        await asyncio.sleep(60)

asyncio.run(main())
```

### Sending Trade Notifications

```python
import asyncio
from monitoring import TelegramBot

bot = TelegramBot(config)

async def main():
    await bot.start()
    
    # Trade opened notification
    await bot.send_trade_alert({
        "type": "entry",
        "pair": "EURUSD",
        "side": "long",
        "strategy": "confluence_flow",
        "size": 100000,
        "entry_price": 1.0850,
        "stop_loss": 1.0830,
        "take_profit": 1.0890,
        "risk_reward": 2.0
    })
    
    # Trade closed notification
    await bot.send_trade_alert({
        "type": "exit",
        "pair": "EURUSD",
        "side": "long",
        "strategy": "confluence_flow",
        "entry_price": 1.0850,
        "exit_price": 1.0880,
        "pnl": 300.0,
        "return_pct": 0.0028,
        "duration_hours": 3.5,
        "r_multiple": 1.5
    })
    
    await bot.stop()

asyncio.run(main())
```

### Generating Reports

```python
from monitoring import ReportGenerator, ReportData
import pandas as pd
from datetime import datetime, timedelta

# Prepare report data
trades_df = pd.DataFrame([
    {
        "pair": "EURUSD",
        "side": "long",
        "entry_price": 1.0850,
        "exit_price": 1.0880,
        "pnl": 300.0,
        "return_pct": 0.0028,
        "exit_time": datetime.now(),
        "strategy": "confluence_flow"
    }
])

equity_curve = pd.Series([100000, 100300, 100500], 
                         index=pd.date_range(start=datetime.now() - timedelta(days=2), periods=3, freq='D'))

metrics = {
    "net_pnl": 500.0,
    "total_trades": 3,
    "win_rate": 0.667,
    "sharpe_ratio": 1.8,
    "profit_factor": 2.5,
    "max_drawdown": 0.02
}

report_data = ReportData(
    period_start=datetime.now() - timedelta(days=7),
    period_end=datetime.now(),
    trades=trades_df,
    equity_curve=equity_curve,
    metrics=metrics
)

# Generate report
report_gen = ReportGenerator({"output_dir": "reports"})
html = report_gen.generate_daily_report(report_data)
report_gen.save_report(html, "daily_report.html")
```

## Troubleshooting

### Telegram Bot Not Responding

```bash
# Check bot token
echo $TELEGRAM_BOT_TOKEN

# Test bot token
curl https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getMe

# Check if bot is running
ps aux | grep telegram
```

### InfluxDB Connection Failed

```bash
# Check if InfluxDB is running
docker ps | grep influxdb

# Check InfluxDB logs
docker logs influxdb

# Test connection
curl http://localhost:8086/health

# Verify token
curl -H "Authorization: Token $INFLUXDB_TOKEN" \
     http://localhost:8086/api/v2/buckets
```

### Grafana Dashboard Not Loading

```bash
# Check if Grafana is running
docker ps | grep grafana

# Check Grafana logs
docker logs grafana

# Verify data source connection
# Go to Grafana → Configuration → Data Sources → InfluxDB → Test
```

### High Memory Usage

```python
# Check metrics logger batch size
from monitoring import MetricsLogger

config = {
    "batching": {
        "size": 50,  # Reduce from 100
        "interval": 5.0  # Reduce from 10.0
    }
}
```

### Alerts Not Being Sent

```python
# Check alert system stats
from monitoring import AlertSystem

alert_system = AlertSystem(config)
stats = alert_system.get_stats()
print(f"Total alerts: {stats['total_alerts']}")
print(f"Suppressed: {stats['suppressed_alerts']}")

# Check if channels are registered
print(f"Channels: {list(alert_system.channels.keys())}")
```

## Performance Tuning

### Metrics Logger

```python
# Optimize batch settings
config = {
    "batching": {
        "size": 100,  # Increase for higher throughput
        "interval": 10.0  # Increase to reduce write frequency
    }
}
```

### Telegram Bot

```python
# Adjust rate limits
config = {
    "rate_limit": {
        "max_requests": 20,  # Increase for more active users
        "time_window": 60
    }
}
```

### Alert System

```python
# Configure suppression
alert_rule = AlertRule(
    cooldown_seconds=300,  # Increase to reduce duplicate alerts
    max_per_hour=5  # Limit maximum alerts per hour
)
```

## Monitoring Best Practices

1. **Start Simple** - Enable core monitoring first, add complexity gradually
2. **Set Appropriate Thresholds** - Adjust alert thresholds based on your risk tolerance
3. **Review Regularly** - Check dashboard and reports daily
4. **Test Alerts** - Verify alerts are delivered correctly
5. **Monitor the Monitor** - Track system health metrics
6. **Backup Configuration** - Keep backups of monitoring configs
7. **Document Changes** - Record configuration changes
8. **Regular Maintenance** - Clean up old data, optimize queries

## Support

For issues and questions:
- Check logs: `docker logs axiomfx`
- Review documentation: `docs/`
- Check component health: `health_checker.get_health_summary()`

## License

See LICENSE file for details.
