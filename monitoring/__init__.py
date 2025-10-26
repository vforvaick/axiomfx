"""
Monitoring and alerting components for AxiomFX.

Includes:
- Telegram bot for notifications
- Metrics logging to InfluxDB
- Performance monitoring
- Alert system
- System health monitoring
- Report generation
- Notification management
- Health checking
"""

try:
    from .telegram_bot import TelegramBot
except ImportError:
    TelegramBot = None

try:
    from .metrics_logger import MetricsLogger, MetricsBatcher
except ImportError:
    MetricsLogger = MetricsBatcher = None

try:
    from .dashboard_builder import DashboardBuilder
except ImportError:
    DashboardBuilder = None

try:
    from .alert_system import AlertSystem, AlertRule, Alert, AlertLevel, AlertChannel
except ImportError:
    AlertSystem = AlertRule = Alert = AlertLevel = AlertChannel = None

try:
    from .system_monitor import SystemMonitor, SystemMetrics, ComponentHealth as SystemComponentHealth
except ImportError:
    SystemMonitor = SystemMetrics = SystemComponentHealth = None

try:
    from .report_generator import ReportGenerator, ReportData
except ImportError:
    ReportGenerator = ReportData = None

try:
    from .notification_manager import NotificationManager, NotificationChannel, NotificationFormat, Notification
except ImportError:
    NotificationManager = NotificationChannel = NotificationFormat = Notification = None

try:
    from .health_checker import HealthChecker, HealthCheck, HealthStatus, ComponentHealth
except ImportError:
    HealthChecker = HealthCheck = HealthStatus = ComponentHealth = None

__all__ = [
    # Core monitoring
    "TelegramBot",
    "MetricsLogger",
    "MetricsBatcher",
    
    # Dashboards
    "DashboardBuilder",
    
    # Alerts
    "AlertSystem",
    "AlertRule",
    "Alert",
    "AlertLevel",
    "AlertChannel",
    
    # System monitoring
    "SystemMonitor",
    "SystemMetrics",
    "SystemComponentHealth",
    
    # Reporting
    "ReportGenerator",
    "ReportData",
    
    # Notifications
    "NotificationManager",
    "NotificationChannel",
    "NotificationFormat",
    "Notification",
    
    # Health checking
    "HealthChecker",
    "HealthCheck",
    "HealthStatus",
    "ComponentHealth",
]
