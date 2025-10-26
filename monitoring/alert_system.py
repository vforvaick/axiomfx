"""
Alert System for AxiomFX.

Manages alert rules, channels, priorities, and delivery.
"""

from typing import Dict, List, Optional, Callable, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import asyncio
import logging
from collections import defaultdict, deque

logger = logging.getLogger(__name__)


class AlertLevel(Enum):
    """Alert priority levels."""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertChannel(Enum):
    """Alert delivery channels."""
    TELEGRAM = "telegram"
    EMAIL = "email"
    WEBHOOK = "webhook"
    LOG = "log"


@dataclass
class AlertRule:
    """Alert rule definition."""
    name: str
    condition: Callable[[Dict], bool]
    level: AlertLevel
    channels: List[AlertChannel]
    message_template: str
    cooldown_seconds: int = 300  # 5 minutes default
    max_per_hour: int = 10
    enabled: bool = True
    last_triggered: Optional[datetime] = None
    trigger_count: int = 0


@dataclass
class Alert:
    """Alert instance."""
    id: str
    rule_name: str
    level: AlertLevel
    message: str
    data: Dict
    timestamp: datetime = field(default_factory=datetime.now)
    delivered: bool = False
    acknowledged: bool = False
    channels_delivered: List[AlertChannel] = field(default_factory=list)


class AlertSystem:
    """
    Comprehensive alert management system.
    
    Features:
    - Rule-based alert generation
    - Multiple delivery channels
    - Alert suppression and aggregation
    - Priority-based routing
    - Alert history and acknowledgment
    """
    
    def __init__(self, config: Dict):
        """
        Initialize alert system.
        
        Args:
            config: Alert system configuration
        """
        self.config = config
        
        # Alert rules
        self.rules: Dict[str, AlertRule] = {}
        
        # Alert channels
        self.channels: Dict[AlertChannel, Any] = {}
        
        # Alert history
        self.alert_history: deque = deque(maxlen=1000)
        self.pending_alerts: asyncio.Queue = asyncio.Queue()
        
        # Suppression tracking
        self.suppression_tracker: Dict[str, List[datetime]] = defaultdict(list)
        
        # Statistics
        self.stats = {
            "total_alerts": 0,
            "alerts_by_level": {level: 0 for level in AlertLevel},
            "alerts_by_rule": defaultdict(int),
            "suppressed_alerts": 0
        }
        
        # Background tasks
        self._processor_task: Optional[asyncio.Task] = None
        self._running = False
        
        # Register default rules
        self._register_default_rules()
    
    def _register_default_rules(self):
        """Register default alert rules."""
        # High drawdown alert
        self.add_rule(AlertRule(
            name="high_drawdown",
            condition=lambda data: data.get("current_drawdown", 0) > 0.15,
            level=AlertLevel.CRITICAL,
            channels=[AlertChannel.TELEGRAM, AlertChannel.EMAIL],
            message_template="⚠️ High Drawdown Alert: {current_drawdown:.1%}",
            cooldown_seconds=1800  # 30 minutes
        ))
        
        # Daily loss limit
        self.add_rule(AlertRule(
            name="daily_loss_limit",
            condition=lambda data: data.get("daily_pnl", 0) < data.get("daily_loss_limit", -2000),
            level=AlertLevel.CRITICAL,
            channels=[AlertChannel.TELEGRAM, AlertChannel.EMAIL],
            message_template="🚨 Daily Loss Limit Reached: ${daily_pnl:.2f}",
            cooldown_seconds=3600  # 1 hour
        ))
        
        # Consecutive losses
        self.add_rule(AlertRule(
            name="consecutive_losses",
            condition=lambda data: data.get("consecutive_losses", 0) >= 5,
            level=AlertLevel.WARNING,
            channels=[AlertChannel.TELEGRAM],
            message_template="⚠️ {consecutive_losses} consecutive losses detected",
            cooldown_seconds=1800
        ))
        
        # Circuit breaker triggered
        self.add_rule(AlertRule(
            name="circuit_breaker",
            condition=lambda data: data.get("circuit_breaker_active", False),
            level=AlertLevel.CRITICAL,
            channels=[AlertChannel.TELEGRAM, AlertChannel.EMAIL],
            message_template="🚨 Circuit Breaker Activated",
            cooldown_seconds=600
        ))
        
        # High exposure
        self.add_rule(AlertRule(
            name="high_exposure",
            condition=lambda data: data.get("total_exposure", 0) > 0.7,
            level=AlertLevel.WARNING,
            channels=[AlertChannel.TELEGRAM],
            message_template="⚠️ High Exposure: {total_exposure:.1%}",
            cooldown_seconds=600
        ))
        
        # System error
        self.add_rule(AlertRule(
            name="system_error",
            condition=lambda data: data.get("error_rate", 0) > 0.1,
            level=AlertLevel.CRITICAL,
            channels=[AlertChannel.TELEGRAM, AlertChannel.LOG],
            message_template="🚨 High Error Rate: {error_rate:.1%}",
            cooldown_seconds=300
        ))
        
        # Connection lost
        self.add_rule(AlertRule(
            name="connection_lost",
            condition=lambda data: not data.get("broker_connected", True),
            level=AlertLevel.CRITICAL,
            channels=[AlertChannel.TELEGRAM, AlertChannel.EMAIL],
            message_template="🚨 Broker Connection Lost",
            cooldown_seconds=300
        ))
    
    async def start(self):
        """Start alert processor."""
        self._running = True
        self._processor_task = asyncio.create_task(self._process_alerts())
        logger.info("Alert system started")
    
    async def stop(self):
        """Stop alert processor."""
        self._running = False
        
        if self._processor_task:
            self._processor_task.cancel()
            try:
                await self._processor_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Alert system stopped")
    
    def add_rule(self, rule: AlertRule):
        """Add alert rule."""
        self.rules[rule.name] = rule
        logger.info(f"Alert rule added: {rule.name}")
    
    def remove_rule(self, rule_name: str):
        """Remove alert rule."""
        if rule_name in self.rules:
            del self.rules[rule_name]
            logger.info(f"Alert rule removed: {rule_name}")
    
    def register_channel(self, channel: AlertChannel, handler: Any):
        """Register alert channel handler."""
        self.channels[channel] = handler
        logger.info(f"Alert channel registered: {channel.value}")
    
    async def check_rules(self, data: Dict):
        """
        Check alert rules against data.
        
        Args:
            data: Data to check against rules
        """
        for rule in self.rules.values():
            if not rule.enabled:
                continue
            
            try:
                # Check condition
                if rule.condition(data):
                    # Check suppression
                    if self._should_suppress(rule):
                        self.stats["suppressed_alerts"] += 1
                        continue
                    
                    # Generate alert
                    await self._generate_alert(rule, data)
                    
            except Exception as e:
                logger.error(f"Error checking rule {rule.name}: {e}")
    
    def _should_suppress(self, rule: AlertRule) -> bool:
        """Check if alert should be suppressed."""
        now = datetime.now()
        
        # Check cooldown
        if rule.last_triggered:
            elapsed = (now - rule.last_triggered).total_seconds()
            if elapsed < rule.cooldown_seconds:
                return True
        
        # Check rate limit
        rule_triggers = self.suppression_tracker[rule.name]
        
        # Remove old triggers (older than 1 hour)
        cutoff = now - timedelta(hours=1)
        rule_triggers = [t for t in rule_triggers if t > cutoff]
        self.suppression_tracker[rule.name] = rule_triggers
        
        if len(rule_triggers) >= rule.max_per_hour:
            return True
        
        return False
    
    async def _generate_alert(self, rule: AlertRule, data: Dict):
        """Generate alert from rule."""
        # Format message
        message = rule.message_template.format(**data)
        
        # Create alert
        alert = Alert(
            id=f"{rule.name}_{datetime.now().timestamp()}",
            rule_name=rule.name,
            level=rule.level,
            message=message,
            data=data.copy()
        )
        
        # Update rule tracking
        rule.last_triggered = datetime.now()
        rule.trigger_count += 1
        self.suppression_tracker[rule.name].append(datetime.now())
        
        # Update stats
        self.stats["total_alerts"] += 1
        self.stats["alerts_by_level"][rule.level] += 1
        self.stats["alerts_by_rule"][rule.name] += 1
        
        # Add to history
        self.alert_history.append(alert)
        
        # Queue for delivery
        await self.pending_alerts.put((alert, rule.channels))
        
        logger.info(f"Alert generated: {rule.name} - {message}")
    
    async def _process_alerts(self):
        """Process pending alerts."""
        while self._running:
            try:
                # Get alert from queue
                try:
                    alert, channels = await asyncio.wait_for(
                        self.pending_alerts.get(),
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue
                
                # Deliver to channels
                await self._deliver_alert(alert, channels)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error processing alert: {e}")
    
    async def _deliver_alert(self, alert: Alert, channels: List[AlertChannel]):
        """Deliver alert to channels."""
        for channel in channels:
            if channel not in self.channels:
                logger.warning(f"Channel not registered: {channel.value}")
                continue
            
            try:
                handler = self.channels[channel]
                
                # Deliver based on channel type
                if channel == AlertChannel.TELEGRAM:
                    await handler.send_alert(alert.message, alert.level.value)
                elif channel == AlertChannel.EMAIL:
                    await self._send_email_alert(handler, alert)
                elif channel == AlertChannel.WEBHOOK:
                    await self._send_webhook_alert(handler, alert)
                elif channel == AlertChannel.LOG:
                    self._log_alert(alert)
                
                alert.channels_delivered.append(channel)
                
            except Exception as e:
                logger.error(f"Failed to deliver alert to {channel.value}: {e}")
        
        alert.delivered = True
    
    async def _send_email_alert(self, handler, alert: Alert):
        """Send email alert."""
        # Placeholder for email sending
        logger.info(f"Email alert: {alert.message}")
    
    async def _send_webhook_alert(self, handler, alert: Alert):
        """Send webhook alert."""
        # Placeholder for webhook
        logger.info(f"Webhook alert: {alert.message}")
    
    def _log_alert(self, alert: Alert):
        """Log alert."""
        if alert.level == AlertLevel.CRITICAL:
            logger.critical(f"ALERT: {alert.message}")
        elif alert.level == AlertLevel.WARNING:
            logger.warning(f"ALERT: {alert.message}")
        else:
            logger.info(f"ALERT: {alert.message}")
    
    async def send_custom_alert(
        self, 
        message: str, 
        level: AlertLevel = AlertLevel.INFO,
        channels: List[AlertChannel] = None
    ):
        """
        Send custom alert.
        
        Args:
            message: Alert message
            level: Alert level
            channels: Delivery channels (defaults to Telegram)
        """
        if channels is None:
            channels = [AlertChannel.TELEGRAM]
        
        alert = Alert(
            id=f"custom_{datetime.now().timestamp()}",
            rule_name="custom",
            level=level,
            message=message,
            data={}
        )
        
        self.alert_history.append(alert)
        await self.pending_alerts.put((alert, channels))
    
    def acknowledge_alert(self, alert_id: str):
        """Acknowledge alert."""
        for alert in self.alert_history:
            if alert.id == alert_id:
                alert.acknowledged = True
                logger.info(f"Alert acknowledged: {alert_id}")
                break
    
    def get_unacknowledged_alerts(self) -> List[Alert]:
        """Get unacknowledged alerts."""
        return [a for a in self.alert_history if not a.acknowledged]
    
    def get_recent_alerts(self, hours: int = 24) -> List[Alert]:
        """Get recent alerts."""
        cutoff = datetime.now() - timedelta(hours=hours)
        return [a for a in self.alert_history if a.timestamp > cutoff]
    
    def get_stats(self) -> Dict:
        """Get alert statistics."""
        return {
            **self.stats,
            "unacknowledged_count": len(self.get_unacknowledged_alerts()),
            "recent_24h": len(self.get_recent_alerts(24))
        }
