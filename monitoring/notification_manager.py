"""
Notification Manager for AxiomFX.

Unified notification interface supporting multiple channels.
"""

from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass
from enum import Enum
import asyncio
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
import aiohttp

logger = logging.getLogger(__name__)


class NotificationChannel(Enum):
    """Notification channels."""
    TELEGRAM = "telegram"
    EMAIL = "email"
    SMS = "sms"
    WEBHOOK = "webhook"
    SLACK = "slack"


class NotificationFormat(Enum):
    """Message formats."""
    PLAIN = "plain"
    MARKDOWN = "markdown"
    HTML = "html"


@dataclass
class Notification:
    """Notification message."""
    channel: NotificationChannel
    message: str
    format: NotificationFormat = NotificationFormat.PLAIN
    subject: Optional[str] = None
    attachments: Optional[List[Any]] = None
    priority: str = "normal"
    retry_count: int = 0
    max_retries: int = 3


class NotificationManager:
    """
    Unified notification management system.
    
    Features:
    - Multiple notification channels
    - Template system
    - Retry logic
    - Delivery tracking
    - Format conversion
    """
    
    def __init__(self, config: Dict):
        """
        Initialize notification manager.
        
        Args:
            config: Notification configuration
        """
        self.config = config
        
        # Channel configurations
        self.telegram_config = config.get("telegram", {})
        self.email_config = config.get("email", {})
        self.sms_config = config.get("sms", {})
        self.webhook_config = config.get("webhook", {})
        self.slack_config = config.get("slack", {})
        
        # Channel handlers
        self.telegram_bot = None
        
        # Notification queue
        self.notification_queue: asyncio.Queue = asyncio.Queue()
        
        # Background tasks
        self._processor_task: Optional[asyncio.Task] = None
        self._running = False
        
        # Delivery tracking
        self.delivery_stats = {
            "total_sent": 0,
            "successful": 0,
            "failed": 0,
            "by_channel": {channel: {"sent": 0, "failed": 0} for channel in NotificationChannel}
        }
        
        # Message templates
        self.templates = {}
        self._load_default_templates()
    
    def _load_default_templates(self):
        """Load default message templates."""
        self.templates = {
            "trade_opened": "🟢 Trade Opened\n{pair} {side}\nEntry: {entry_price}\nStop: {stop_loss}\nTarget: {take_profit}",
            "trade_closed": "Trade Closed\n{pair} {side}\nP&L: ${pnl:+,.2f}\nReturn: {return_pct:+.2f}%",
            "daily_summary": "Daily Summary\nNet P&L: ${net_pnl:+,.2f}\nTrades: {total_trades}\nWin Rate: {win_rate:.1%}",
            "alert": "{level}: {message}",
        }
    
    async def start(self):
        """Start notification processor."""
        self._running = True
        self._processor_task = asyncio.create_task(self._process_notifications())
        logger.info("Notification manager started")
    
    async def stop(self):
        """Stop notification processor."""
        self._running = False
        
        if self._processor_task:
            self._processor_task.cancel()
            try:
                await self._processor_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Notification manager stopped")
    
    def set_telegram_bot(self, bot):
        """Set Telegram bot instance."""
        self.telegram_bot = bot
    
    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        format: NotificationFormat = NotificationFormat.PLAIN,
        **kwargs
    ):
        """
        Send notification.
        
        Args:
            channel: Notification channel
            message: Message content
            format: Message format
            **kwargs: Additional parameters
        """
        notification = Notification(
            channel=channel,
            message=message,
            format=format,
            subject=kwargs.get("subject"),
            attachments=kwargs.get("attachments"),
            priority=kwargs.get("priority", "normal")
        )
        
        await self.notification_queue.put(notification)
    
    async def send_multi(
        self,
        channels: List[NotificationChannel],
        message: str,
        **kwargs
    ):
        """Send notification to multiple channels."""
        for channel in channels:
            await self.send(channel, message, **kwargs)
    
    async def send_template(
        self,
        template_name: str,
        channel: NotificationChannel,
        data: Dict,
        **kwargs
    ):
        """
        Send notification using template.
        
        Args:
            template_name: Template name
            channel: Notification channel
            data: Template data
            **kwargs: Additional parameters
        """
        if template_name not in self.templates:
            logger.error(f"Template not found: {template_name}")
            return
        
        template = self.templates[template_name]
        message = template.format(**data)
        
        await self.send(channel, message, **kwargs)
    
    async def _process_notifications(self):
        """Process notification queue."""
        while self._running:
            try:
                # Get notification from queue
                try:
                    notification = await asyncio.wait_for(
                        self.notification_queue.get(),
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue
                
                # Deliver notification
                await self._deliver_notification(notification)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error processing notification: {e}")
    
    async def _deliver_notification(self, notification: Notification):
        """Deliver notification to channel."""
        try:
            # Route to appropriate channel
            if notification.channel == NotificationChannel.TELEGRAM:
                success = await self._send_telegram(notification)
            elif notification.channel == NotificationChannel.EMAIL:
                success = await self._send_email(notification)
            elif notification.channel == NotificationChannel.SMS:
                success = await self._send_sms(notification)
            elif notification.channel == NotificationChannel.WEBHOOK:
                success = await self._send_webhook(notification)
            elif notification.channel == NotificationChannel.SLACK:
                success = await self._send_slack(notification)
            else:
                logger.error(f"Unknown channel: {notification.channel}")
                success = False
            
            # Update stats
            self.delivery_stats["total_sent"] += 1
            self.delivery_stats["by_channel"][notification.channel]["sent"] += 1
            
            if success:
                self.delivery_stats["successful"] += 1
            else:
                self.delivery_stats["failed"] += 1
                self.delivery_stats["by_channel"][notification.channel]["failed"] += 1
                
                # Retry if needed
                if notification.retry_count < notification.max_retries:
                    notification.retry_count += 1
                    logger.info(f"Retrying notification (attempt {notification.retry_count})")
                    await asyncio.sleep(2 ** notification.retry_count)  # Exponential backoff
                    await self.notification_queue.put(notification)
            
        except Exception as e:
            logger.error(f"Failed to deliver notification: {e}")
            self.delivery_stats["failed"] += 1
    
    async def _send_telegram(self, notification: Notification) -> bool:
        """Send Telegram notification."""
        if not self.telegram_bot:
            logger.error("Telegram bot not configured")
            return False
        
        try:
            # Convert format if needed
            if notification.format == NotificationFormat.HTML:
                message = self._html_to_markdown(notification.message)
            else:
                message = notification.message
            
            # Send message
            await self.telegram_bot.send_alert(
                message,
                level=notification.priority
            )
            
            # Send attachments
            if notification.attachments:
                for attachment in notification.attachments:
                    # Handle image attachments
                    if hasattr(attachment, 'read'):
                        for chat_id in self.telegram_bot.user_manager.allowed_users:
                            await self.telegram_bot._send_photo(chat_id, attachment)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to send Telegram notification: {e}")
            return False
    
    async def _send_email(self, notification: Notification) -> bool:
        """Send email notification."""
        if not self.email_config.get("enabled", False):
            logger.debug("Email notifications not enabled")
            return False
        
        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = notification.subject or "AxiomFX Notification"
            msg['From'] = self.email_config.get("from_address")
            msg['To'] = ', '.join(self.email_config.get("recipients", []))
            
            # Add body
            if notification.format == NotificationFormat.HTML:
                part = MIMEText(notification.message, 'html')
            else:
                part = MIMEText(notification.message, 'plain')
            
            msg.attach(part)
            
            # Add attachments
            if notification.attachments:
                for attachment in notification.attachments:
                    if hasattr(attachment, 'read'):
                        img = MIMEImage(attachment.read())
                        msg.attach(img)
            
            # Send email
            with smtplib.SMTP(
                self.email_config.get("smtp_server"),
                self.email_config.get("smtp_port", 587)
            ) as server:
                server.starttls()
                server.login(
                    self.email_config.get("username"),
                    self.email_config.get("password")
                )
                server.send_message(msg)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return False
    
    async def _send_sms(self, notification: Notification) -> bool:
        """Send SMS notification."""
        if not self.sms_config.get("enabled", False):
            logger.debug("SMS notifications not enabled")
            return False
        
        try:
            # Use Twilio or similar service
            # Placeholder implementation
            logger.info(f"SMS notification: {notification.message}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send SMS: {e}")
            return False
    
    async def _send_webhook(self, notification: Notification) -> bool:
        """Send webhook notification."""
        if not self.webhook_config.get("enabled", False):
            logger.debug("Webhook notifications not enabled")
            return False
        
        try:
            url = self.webhook_config.get("url")
            if not url:
                return False
            
            payload = {
                "message": notification.message,
                "priority": notification.priority,
                "timestamp": datetime.now().isoformat()
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload) as response:
                    return response.status == 200
            
        except Exception as e:
            logger.error(f"Failed to send webhook: {e}")
            return False
    
    async def _send_slack(self, notification: Notification) -> bool:
        """Send Slack notification."""
        if not self.slack_config.get("enabled", False):
            logger.debug("Slack notifications not enabled")
            return False
        
        try:
            webhook_url = self.slack_config.get("webhook_url")
            if not webhook_url:
                return False
            
            # Convert format for Slack
            if notification.format == NotificationFormat.MARKDOWN:
                text = self._markdown_to_slack(notification.message)
            else:
                text = notification.message
            
            payload = {
                "text": text,
                "username": "AxiomFX Bot",
                "icon_emoji": ":chart_with_upwards_trend:"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(webhook_url, json=payload) as response:
                    return response.status == 200
            
        except Exception as e:
            logger.error(f"Failed to send Slack notification: {e}")
            return False
    
    def _html_to_markdown(self, html: str) -> str:
        """Convert HTML to Markdown (simple conversion)."""
        # Basic HTML to Markdown conversion
        markdown = html
        markdown = markdown.replace("<strong>", "*").replace("</strong>", "*")
        markdown = markdown.replace("<b>", "*").replace("</b>", "*")
        markdown = markdown.replace("<em>", "_").replace("</em>", "_")
        markdown = markdown.replace("<i>", "_").replace("</i>", "_")
        markdown = markdown.replace("<br>", "\n")
        markdown = markdown.replace("<p>", "").replace("</p>", "\n")
        
        return markdown
    
    def _markdown_to_slack(self, markdown: str) -> str:
        """Convert Markdown to Slack format."""
        # Slack uses slightly different markdown
        slack = markdown
        slack = slack.replace("**", "*")  # Slack uses single * for bold
        slack = slack.replace("__", "_")  # Slack uses single _ for italic
        
        return slack
    
    def add_template(self, name: str, template: str):
        """Add custom message template."""
        self.templates[name] = template
        logger.info(f"Template added: {name}")
    
    def get_stats(self) -> Dict:
        """Get delivery statistics."""
        return self.delivery_stats.copy()
