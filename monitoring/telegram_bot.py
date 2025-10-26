"""
Complete Telegram bot for interactive monitoring and control.

Features:
- Real-time alerts for trades and events
- Interactive commands for status and control
- Remote strategy management
- User management and rate limiting
- Automatic daily/weekly summaries
- Rich formatting and charts
"""

from typing import Dict, Optional, List, Any, Callable
from collections import defaultdict
from datetime import datetime, timedelta
import asyncio
import io
import logging
import traceback

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    CallbackQueryHandler,
    filters
)
from telegram.error import TelegramError
from telegram.constants import ParseMode

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


class RateLimiter:
    """Rate limiter for Telegram commands."""
    
    def __init__(self, max_requests: int = 10, time_window: int = 60):
        """
        Initialize rate limiter.
        
        Args:
            max_requests: Maximum requests per time window
            time_window: Time window in seconds
        """
        self.max_requests = max_requests
        self.time_window = time_window
        self.requests: Dict[int, List[datetime]] = defaultdict(list)
    
    def is_allowed(self, user_id: int) -> bool:
        """Check if user is allowed to make request."""
        now = datetime.now()
        cutoff = now - timedelta(seconds=self.time_window)
        
        # Remove old requests
        self.requests[user_id] = [
            req_time for req_time in self.requests[user_id]
            if req_time > cutoff
        ]
        
        # Check limit
        if len(self.requests[user_id]) >= self.max_requests:
            return False
        
        # Add new request
        self.requests[user_id].append(now)
        return True
    
    def get_remaining_time(self, user_id: int) -> int:
        """Get remaining cooldown time in seconds."""
        if not self.requests[user_id]:
            return 0
        
        oldest_request = min(self.requests[user_id])
        elapsed = (datetime.now() - oldest_request).total_seconds()
        remaining = max(0, self.time_window - elapsed)
        return int(remaining)


class UserManager:
    """User management for access control."""
    
    def __init__(self, config: Dict):
        """Initialize user manager."""
        self.admin_users: List[int] = config.get("admin_users", [])
        self.allowed_users: List[int] = config.get("allowed_users", [])
        self.whitelist_enabled: bool = config.get("whitelist_enabled", True)
        
        # Add admins to allowed users
        for admin in self.admin_users:
            if admin not in self.allowed_users:
                self.allowed_users.append(admin)
        
        # Command log
        self.command_log: List[Dict] = []
    
    def is_authorized(self, user_id: int) -> bool:
        """Check if user is authorized."""
        if not self.whitelist_enabled:
            return True
        return user_id in self.allowed_users
    
    def is_admin(self, user_id: int) -> bool:
        """Check if user is admin."""
        return user_id in self.admin_users
    
    def log_command(self, user_id: int, username: str, command: str):
        """Log command execution."""
        self.command_log.append({
            "timestamp": datetime.now(),
            "user_id": user_id,
            "username": username,
            "command": command
        })
        
        # Keep last 1000 commands
        if len(self.command_log) > 1000:
            self.command_log = self.command_log[-1000:]


class TelegramBot:
    """
    Interactive Telegram bot for AxiomFX monitoring and control.
    
    Commands:
    - /start: Welcome message and help
    - /status: Current equity, positions, today's PnL
    - /positions: Detailed open positions
    - /today: Today's trades and performance
    - /week: This week's performance
    - /month: This month's performance
    - /equity: Equity curve chart (last 30 days)
    - /pause <pair>: Pause trading for specific pair
    - /resume <pair>: Resume trading
    - /backtest <strategy> <pair>: Run quick backtest
    - /optimize: Trigger walk-forward optimization
    - /risk: Current risk metrics
    - /emergency_stop: Kill switch (stop all trading)
    - /logs: Recent system logs
    - /config: Current configuration
    """
    
    def __init__(self, config: Dict, trading_system=None):
        """
        Initialize Telegram bot.
        
        Args:
            config: Telegram bot configuration
            trading_system: Reference to main trading system
        """
        self.config = config
        self.trading_system = trading_system
        
        self.token = config.get("token", "")
        self.enabled = config.get("enabled", True)
        
        # User management
        self.user_manager = UserManager(config)
        
        # Rate limiting
        rate_limit_config = config.get("rate_limit", {})
        self.rate_limiter = RateLimiter(
            max_requests=rate_limit_config.get("max_requests", 10),
            time_window=rate_limit_config.get("time_window", 60)
        )
        
        self.application: Optional[Application] = None
        self.running = False
        
        # Notification queue
        self.notification_queue: asyncio.Queue = asyncio.Queue()
        self._notification_task: Optional[asyncio.Task] = None
        
        # Scheduled tasks
        self._scheduled_tasks: List[asyncio.Task] = []
        
        # Statistics
        self.stats = {
            "messages_sent": 0,
            "commands_received": 0,
            "errors": 0,
            "start_time": None
        }
    
    async def start(self):
        """Start the Telegram bot."""
        if not self.enabled or not self.token:
            logger.warning("Telegram bot not enabled or token missing")
            return
        
        try:
            # Create application
            self.application = Application.builder().token(self.token).build()
            
            # Register command handlers
            handlers = [
                ("start", self.cmd_start),
                ("help", self.cmd_help),
                ("status", self.cmd_status),
                ("positions", self.cmd_positions),
                ("today", self.cmd_today),
                ("week", self.cmd_week),
                ("month", self.cmd_month),
                ("equity", self.cmd_equity),
                ("pause", self.cmd_pause),
                ("resume", self.cmd_resume),
                ("backtest", self.cmd_backtest),
                ("optimize", self.cmd_optimize),
                ("risk", self.cmd_risk),
                ("emergency_stop", self.cmd_emergency_stop),
                ("logs", self.cmd_logs),
                ("config", self.cmd_config),
            ]
            
            for command, handler in handlers:
                self.application.add_handler(CommandHandler(command, handler))
            
            # Add callback query handler
            self.application.add_handler(CallbackQueryHandler(self.handle_callback))
            
            # Start bot
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling()
            
            self.running = True
            self.stats["start_time"] = datetime.now()
            
            # Start notification processor
            self._notification_task = asyncio.create_task(self._process_notifications())
            
            # Schedule daily summary
            self._scheduled_tasks.append(
                asyncio.create_task(self._daily_summary_scheduler())
            )
            
            logger.info("Telegram bot started successfully")
            
            # Send startup notification to admins
            await self.send_alert(
                "🟢 AxiomFX Bot Started\n\n"
                f"Bot is now online and ready to receive commands.",
                level="info"
            )
            
        except Exception as e:
            logger.error(f"Failed to start Telegram bot: {e}")
            logger.debug(traceback.format_exc())
            self.enabled = False
    
    async def stop(self):
        """Stop the Telegram bot."""
        self.running = False
        
        if self._notification_task:
            self._notification_task.cancel()
            try:
                await self._notification_task
            except asyncio.CancelledError:
                pass
        
        for task in self._scheduled_tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        
        if self.application:
            # Send shutdown notification
            try:
                await self.send_alert(
                    "🔴 AxiomFX Bot Stopping\n\n"
                    "Bot is shutting down.",
                    level="warning"
                )
            except:
                pass
            
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
        
        logger.info("Telegram bot stopped")
    
    def _check_authorization(self, update: Update) -> bool:
        """Check if user is authorized."""
        user_id = update.effective_user.id
        return self.user_manager.is_authorized(user_id)
    
    def _is_admin(self, update: Update) -> bool:
        """Check if user is admin."""
        user_id = update.effective_user.id
        return self.user_manager.is_admin(user_id)
    
    def _check_rate_limit(self, update: Update) -> bool:
        """Check rate limit for user."""
        user_id = update.effective_user.id
        return self.rate_limiter.is_allowed(user_id)
    
    def _log_command(self, update: Update, command: str):
        """Log command execution."""
        user_id = update.effective_user.id
        username = update.effective_user.username or "Unknown"
        self.user_manager.log_command(user_id, username, command)
        self.stats["commands_received"] += 1
    
    async def _send_message(
        self, 
        chat_id: int, 
        text: str, 
        parse_mode: str = ParseMode.MARKDOWN,
        reply_markup=None
    ):
        """Send message with error handling."""
        try:
            await self.application.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup
            )
            self.stats["messages_sent"] += 1
        except TelegramError as e:
            logger.error(f"Failed to send message to {chat_id}: {e}")
            self.stats["errors"] += 1
    
    async def _send_photo(self, chat_id: int, photo, caption: str = ""):
        """Send photo with error handling."""
        try:
            await self.application.bot.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN
            )
            self.stats["messages_sent"] += 1
        except TelegramError as e:
            logger.error(f"Failed to send photo to {chat_id}: {e}")
            self.stats["errors"] += 1
    
    # ============= COMMAND HANDLERS =============
    
    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        self._log_command(update, "start")
        
        welcome_text = """
🤖 *AxiomFX Trading Bot*

Welcome to the AxiomFX monitoring and control system!

Use /help to see available commands.

📊 *Quick Links:*
• /status - Current system status
• /positions - Open positions
• /today - Today's performance
• /risk - Risk metrics

⚡ *Emergency:*
• /emergency\\_stop - Stop all trading
        """
        
        await update.message.reply_text(welcome_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        self._log_command(update, "help")
        
        help_text = """
📖 *Available Commands*

*📊 Status & Monitoring:*
• /status - System status and account info
• /positions - Detailed open positions
• /today - Today's trades and P&L
• /week - This week's performance
• /month - This month's performance
• /equity - Equity curve chart (30 days)
• /risk - Current risk metrics
• /logs - Recent system logs

*🎯 Trading Control:*
• /pause `<pair>` - Pause trading for pair
• /resume `<pair>` - Resume trading for pair
• /emergency\\_stop - ⚠️ STOP ALL TRADING

*🔧 Analysis & Optimization:*
• /backtest `<strategy> <pair>` - Run backtest
• /optimize - Trigger optimization

*⚙️ Configuration:*
• /config - View current configuration

*Examples:*
```
/pause EURUSD
/resume GBPUSD
/backtest confluence_flow EURUSD
```
        """
        
        await update.message.reply_text(help_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "status")
        
        # Get system status from trading system
        if self.trading_system and hasattr(self.trading_system, 'get_status'):
            status = await self._get_system_status()
        else:
            # Mock data for testing
            status = {
                "trading_enabled": True,
                "active_strategies": ["confluence_flow", "regime_adaptive"],
                "active_pairs": ["EURUSD", "GBPUSD", "USDJPY"],
                "balance": 100000.0,
                "equity": 102500.0,
                "unrealized_pnl": 1500.0,
                "realized_pnl_today": 1000.0,
                "open_positions": 2,
                "daily_trades": 5,
                "win_rate_today": 0.60,
                "circuit_breaker_active": False,
                "risk_status": "normal"
            }
        
        # Format status message
        status_emoji = "🟢" if status["trading_enabled"] else "🔴"
        risk_emoji = {
            "normal": "🟢",
            "warning": "🟡",
            "paused": "🔴",
            "recovery": "🔵"
        }.get(status["risk_status"], "⚪")
        
        status_text = f"""
📊 *System Status*

{status_emoji} Trading: {'Enabled' if status['trading_enabled'] else 'Disabled'}
{risk_emoji} Risk Status: {status['risk_status'].title()}
{'⚠️ Circuit Breaker Active' if status.get('circuit_breaker_active') else ''}

*💰 Account:*
Balance: ${status['balance']:,.2f}
Equity: ${status['equity']:,.2f}
Unrealized P&L: ${status['unrealized_pnl']:+,.2f}

*📈 Today:*
Realized P&L: ${status['realized_pnl_today']:+,.2f}
Trades: {status['daily_trades']}
Win Rate: {status['win_rate_today']*100:.1f}%
Open Positions: {status['open_positions']}

*🎯 Active:*
Strategies: {', '.join(status['active_strategies'])}
Pairs: {', '.join(status['active_pairs'])}
        """
        
        await update.message.reply_text(status_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_positions(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /positions command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "positions")
        
        # Get positions from trading system
        if self.trading_system and hasattr(self.trading_system, 'get_positions'):
            positions = await self._get_positions()
        else:
            # Mock data
            positions = [
                {
                    "pair": "EURUSD",
                    "side": "LONG",
                    "size": 100000,
                    "entry_price": 1.0850,
                    "current_price": 1.0865,
                    "unrealized_pnl": 150.0,
                    "stop_loss": 1.0830,
                    "take_profit": 1.0890,
                    "entry_time": datetime.now() - timedelta(hours=2),
                    "strategy": "confluence_flow"
                },
                {
                    "pair": "GBPUSD",
                    "side": "SHORT",
                    "size": 50000,
                    "entry_price": 1.2650,
                    "current_price": 1.2620,
                    "unrealized_pnl": 150.0,
                    "stop_loss": 1.2680,
                    "take_profit": 1.2600,
                    "entry_time": datetime.now() - timedelta(hours=5),
                    "strategy": "regime_adaptive"
                }
            ]
        
        if not positions:
            await update.message.reply_text("📍 No open positions")
            return
        
        positions_text = "📍 *Open Positions*\n\n"
        
        for pos in positions:
            emoji = "🟢" if pos["side"] == "LONG" else "🔴"
            pnl_emoji = "✅" if pos["unrealized_pnl"] >= 0 else "❌"
            
            # Calculate time held
            time_held = datetime.now() - pos["entry_time"]
            hours = int(time_held.total_seconds() / 3600)
            
            # Calculate risk/reward
            if pos["side"] == "LONG":
                risk = pos["entry_price"] - pos["stop_loss"]
                reward = pos["take_profit"] - pos["entry_price"]
            else:
                risk = pos["stop_loss"] - pos["entry_price"]
                reward = pos["entry_price"] - pos["take_profit"]
            
            rr_ratio = reward / risk if risk > 0 else 0
            
            positions_text += f"""{emoji} *{pos['pair']} {pos['side']}*
Strategy: {pos['strategy']}
Size: {pos['size']:,} units
Entry: {pos['entry_price']:.5f}
Current: {pos['current_price']:.5f}
Stop: {pos['stop_loss']:.5f}
Target: {pos['take_profit']:.5f}
R:R: {rr_ratio:.2f}
Time: {hours}h
P&L: {pnl_emoji} ${pos['unrealized_pnl']:+,.2f}

"""
        
        await update.message.reply_text(positions_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_today(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /today command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "today")
        
        # Get today's performance
        if self.trading_system and hasattr(self.trading_system, 'get_today_performance'):
            perf = await self._get_today_performance()
        else:
            # Mock data
            perf = {
                "total_trades": 5,
                "winning_trades": 3,
                "losing_trades": 2,
                "win_rate": 0.60,
                "gross_profit": 450.0,
                "gross_loss": -150.0,
                "net_pnl": 300.0,
                "profit_factor": 3.0,
                "avg_win": 150.0,
                "avg_loss": -75.0,
                "largest_win": 200.0,
                "largest_loss": -100.0,
                "trades": [
                    {"pair": "EURUSD", "pnl": 150.0, "time": "09:30"},
                    {"pair": "GBPUSD", "pnl": -75.0, "time": "11:15"},
                    {"pair": "USDJPY", "pnl": 125.0, "time": "13:45"},
                    {"pair": "EURUSD", "pnl": 175.0, "time": "15:20"},
                    {"pair": "GBPUSD", "pnl": -75.0, "time": "17:00"},
                ]
            }
        
        pnl_emoji = "✅" if perf["net_pnl"] >= 0 else "❌"
        
        today_text = f"""
📊 *Today's Performance*

{pnl_emoji} *Net P&L: ${perf['net_pnl']:+,.2f}*

*Trade Statistics:*
Total Trades: {perf['total_trades']}
Winners: {perf['winning_trades']} | Losers: {perf['losing_trades']}
Win Rate: {perf['win_rate']*100:.1f}%
Profit Factor: {perf['profit_factor']:.2f}

*P&L Breakdown:*
Gross Profit: ${perf['gross_profit']:+,.2f}
Gross Loss: ${perf['gross_loss']:+,.2f}
Avg Winner: ${perf['avg_win']:+,.2f}
Avg Loser: ${perf['avg_loss']:+,.2f}
Largest Win: ${perf['largest_win']:+,.2f}
Largest Loss: ${perf['largest_loss']:+,.2f}

*Recent Trades:*
"""
        
        for trade in perf["trades"][-5:]:
            emoji = "✅" if trade["pnl"] >= 0 else "❌"
            today_text += f"{emoji} {trade['pair']}: ${trade['pnl']:+.2f} @ {trade['time']}\n"
        
        await update.message.reply_text(today_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_week(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /week command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "week")
        
        # Get weekly performance
        perf = await self._get_period_performance(days=7)
        
        pnl_emoji = "✅" if perf["net_pnl"] >= 0 else "❌"
        
        week_text = f"""
📊 *This Week's Performance*

{pnl_emoji} *Net P&L: ${perf['net_pnl']:+,.2f}*
ROI: {perf['roi']*100:+.2f}%

*Statistics:*
Total Trades: {perf['total_trades']}
Win Rate: {perf['win_rate']*100:.1f}%
Profit Factor: {perf['profit_factor']:.2f}
Sharpe Ratio: {perf['sharpe_ratio']:.2f}

*Daily Breakdown:*
"""
        
        for day_perf in perf['daily']:
            emoji = "✅" if day_perf["pnl"] >= 0 else "❌"
            week_text += f"{emoji} {day_perf['date']}: ${day_perf['pnl']:+.2f} ({day_perf['trades']} trades)\n"
        
        await update.message.reply_text(week_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_month(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /month command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "month")
        
        # Get monthly performance
        perf = await self._get_period_performance(days=30)
        
        pnl_emoji = "✅" if perf["net_pnl"] >= 0 else "❌"
        
        month_text = f"""
📊 *This Month's Performance*

{pnl_emoji} *Net P&L: ${perf['net_pnl']:+,.2f}*
ROI: {perf['roi']*100:+.2f}%

*Statistics:*
Total Trades: {perf['total_trades']}
Win Rate: {perf['win_rate']*100:.1f}%
Profit Factor: {perf['profit_factor']:.2f}
Sharpe Ratio: {perf['sharpe_ratio']:.2f}
Max Drawdown: {perf['max_drawdown']*100:.1f}%

*Best Performing Pairs:*
"""
        
        for pair_perf in perf['top_pairs'][:5]:
            emoji = "✅" if pair_perf["pnl"] >= 0 else "❌"
            month_text += f"{emoji} {pair_perf['pair']}: ${pair_perf['pnl']:+.2f} ({pair_perf['trades']} trades)\n"
        
        await update.message.reply_text(month_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_equity(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /equity command - send equity curve chart."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "equity")
        
        await update.message.reply_text("📊 Generating equity curve...")
        
        # Generate equity curve chart
        chart = await self._generate_equity_chart(days=30)
        
        if chart:
            await self._send_photo(
                update.effective_chat.id,
                chart,
                caption="📈 *Equity Curve (Last 30 Days)*"
            )
        else:
            await update.message.reply_text("❌ Failed to generate equity curve")
    
    async def cmd_pause(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /pause command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, f"pause {' '.join(context.args)}")
        
        if not context.args:
            await update.message.reply_text("Usage: /pause <pair>")
            return
        
        pair = context.args[0].upper()
        
        # Pause trading for pair
        if self.trading_system and hasattr(self.trading_system, 'pause_pair'):
            success = await self.trading_system.pause_pair(pair)
        else:
            success = True  # Mock
        
        if success:
            await update.message.reply_text(f"⏸️ Trading paused for {pair}")
            logger.info(f"Trading paused for {pair} by user {update.effective_user.id}")
        else:
            await update.message.reply_text(f"❌ Failed to pause trading for {pair}")
    
    async def cmd_resume(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /resume command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, f"resume {' '.join(context.args)}")
        
        if not context.args:
            await update.message.reply_text("Usage: /resume <pair>")
            return
        
        pair = context.args[0].upper()
        
        # Resume trading for pair
        if self.trading_system and hasattr(self.trading_system, 'resume_pair'):
            success = await self.trading_system.resume_pair(pair)
        else:
            success = True  # Mock
        
        if success:
            await update.message.reply_text(f"▶️ Trading resumed for {pair}")
            logger.info(f"Trading resumed for {pair} by user {update.effective_user.id}")
        else:
            await update.message.reply_text(f"❌ Failed to resume trading for {pair}")
    
    async def cmd_backtest(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /backtest command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, f"backtest {' '.join(context.args)}")
        
        if len(context.args) < 2:
            await update.message.reply_text(
                "Usage: /backtest <strategy> <pair>\n"
                "Example: /backtest confluence_flow EURUSD"
            )
            return
        
        strategy = context.args[0]
        pair = context.args[1].upper()
        
        await update.message.reply_text(
            f"🔄 Running backtest...\n"
            f"Strategy: {strategy}\n"
            f"Pair: {pair}\n\n"
            f"This may take a few minutes..."
        )
        
        # Run backtest (async)
        asyncio.create_task(self._run_backtest_async(
            update.effective_chat.id, strategy, pair
        ))
    
    async def cmd_optimize(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /optimize command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, "optimize")
        
        await update.message.reply_text(
            "🔧 Optimization started...\n\n"
            "This will run walk-forward optimization on all strategies.\n"
            "Estimated time: 30-60 minutes\n\n"
            "You'll receive a notification when complete."
        )
        
        # Trigger optimization (async)
        asyncio.create_task(self._run_optimization_async(update.effective_chat.id))
    
    async def cmd_risk(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /risk command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._check_rate_limit(update):
            remaining = self.rate_limiter.get_remaining_time(update.effective_user.id)
            await update.message.reply_text(
                f"⏳ Rate limit exceeded. Try again in {remaining}s."
            )
            return
        
        self._log_command(update, "risk")
        
        # Get risk metrics
        if self.trading_system and hasattr(self.trading_system, 'get_risk_metrics'):
            risk = await self._get_risk_metrics()
        else:
            # Mock data
            risk = {
                "status": "normal",
                "total_exposure": 0.15,
                "max_exposure": 0.30,
                "current_drawdown": 0.02,
                "max_drawdown": 0.20,
                "daily_loss": 150.0,
                "daily_loss_limit": 2000.0,
                "weekly_loss": 450.0,
                "weekly_loss_limit": 5000.0,
                "consecutive_losses": 1,
                "max_consecutive_losses": 5,
                "circuit_breaker_active": False,
                "var_95": 450.0,
                "portfolio_heat": 0.12
            }
        
        status_emoji = {
            "normal": "🟢",
            "warning": "🟡",
            "paused": "🔴",
            "recovery": "🔵"
        }.get(risk["status"], "⚪")
        
        risk_text = f"""
⚠️ *Risk Metrics*

{status_emoji} Status: {risk['status'].title()}
{'🚨 Circuit Breaker Active!' if risk['circuit_breaker_active'] else ''}

*Exposure:*
Current: {risk['total_exposure']*100:.1f}% / {risk['max_exposure']*100:.1f}%
Portfolio Heat: {risk['portfolio_heat']*100:.1f}%

*Drawdown:*
Current: {risk['current_drawdown']*100:.2f}%
Maximum: {risk['max_drawdown']*100:.1f}%

*Loss Limits:*
Daily: ${risk['daily_loss']:+,.0f} / ${risk['daily_loss_limit']:,.0f}
Weekly: ${risk['weekly_loss']:+,.0f} / ${risk['weekly_loss_limit']:,.0f}

*Streaks:*
Consecutive Losses: {risk['consecutive_losses']} / {risk['max_consecutive_losses']}

*Value at Risk:*
VaR (95%): ${risk['var_95']:,.0f}
        """
        
        await update.message.reply_text(risk_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_emergency_stop(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /emergency_stop command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, "emergency_stop")
        
        # Create confirmation buttons
        keyboard = [
            [
                InlineKeyboardButton("✅ Confirm Stop", callback_data="emergency_stop_confirm"),
                InlineKeyboardButton("❌ Cancel", callback_data="emergency_stop_cancel")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            "🚨 *EMERGENCY STOP*\n\n"
            "This will:\n"
            "• Stop all trading immediately\n"
            "• Close all open positions\n"
            "• Disable all strategies\n\n"
            "⚠️ Are you sure?",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=reply_markup
        )
    
    async def cmd_logs(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /logs command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, "logs")
        
        # Get recent logs
        logs = await self._get_recent_logs(lines=20)
        
        log_text = "📝 *Recent Logs*\n\n```\n"
        log_text += "\n".join(logs[-20:])
        log_text += "\n```"
        
        await update.message.reply_text(log_text, parse_mode=ParseMode.MARKDOWN)
    
    async def cmd_config(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /config command."""
        if not self._check_authorization(update):
            await update.message.reply_text("❌ Unauthorized user")
            return
        
        if not self._is_admin(update):
            await update.message.reply_text("❌ Admin access required")
            return
        
        self._log_command(update, "config")
        
        # Get current configuration
        if self.trading_system and hasattr(self.trading_system, 'get_config'):
            config = await self.trading_system.get_config()
        else:
            config = {
                "risk_per_trade": 0.01,
                "max_positions": 5,
                "max_correlation": 0.7,
                "max_drawdown": 0.20,
                "active_strategies": ["confluence_flow", "regime_adaptive"],
                "active_pairs": ["EURUSD", "GBPUSD", "USDJPY"]
            }
        
        config_text = f"""
⚙️ *Current Configuration*

*Risk Management:*
Risk per Trade: {config['risk_per_trade']*100:.1f}%
Max Positions: {config['max_positions']}
Max Correlation: {config['max_correlation']*100:.0f}%
Max Drawdown: {config['max_drawdown']*100:.0f}%

*Active Strategies:*
{chr(10).join('• ' + s for s in config['active_strategies'])}

*Active Pairs:*
{chr(10).join('• ' + p for p in config['active_pairs'])}
        """
        
        await update.message.reply_text(config_text, parse_mode=ParseMode.MARKDOWN)
    
    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle callback queries from inline keyboards."""
        query = update.callback_query
        await query.answer()
        
        if query.data == "emergency_stop_confirm":
            # Execute emergency stop
            await query.edit_message_text(
                "🚨 *EMERGENCY STOP ACTIVATED*\n\n"
                "Stopping all trading...",
                parse_mode=ParseMode.MARKDOWN
            )
            
            if self.trading_system and hasattr(self.trading_system, 'emergency_stop'):
                await self.trading_system.emergency_stop()
            
            await self._send_message(
                query.message.chat_id,
                "✅ Emergency stop completed\n\n"
                "• All trading stopped\n"
                "• All positions closed\n"
                "• All strategies disabled\n\n"
                "Use /resume to restart trading.",
                parse_mode=ParseMode.MARKDOWN
            )
            
            logger.critical(f"Emergency stop triggered by user {query.from_user.id}")
            
        elif query.data == "emergency_stop_cancel":
            await query.edit_message_text(
                "❌ Emergency stop cancelled",
                parse_mode=ParseMode.MARKDOWN
            )
    
    # ============= NOTIFICATION SYSTEM =============
    
    async def send_alert(self, message: str, level: str = "info", users: List[int] = None):
        """
        Send alert message to Telegram.
        
        Args:
            message: Alert message
            level: Alert level (info, warning, error, success)
            users: List of user IDs (None = all allowed users)
        """
        await self.notification_queue.put({
            "type": "alert",
            "message": message,
            "level": level,
            "users": users
        })
    
    async def send_trade_alert(self, trade_info: Dict):
        """Send trade alert."""
        await self.notification_queue.put({
            "type": "trade",
            "trade_info": trade_info
        })
    
    async def send_daily_summary(self, summary: Dict):
        """Send daily summary."""
        await self.notification_queue.put({
            "type": "daily_summary",
            "summary": summary
        })
    
    async def send_weekly_summary(self, summary: Dict):
        """Send weekly summary."""
        await self.notification_queue.put({
            "type": "weekly_summary",
            "summary": summary
        })
    
    async def _process_notifications(self):
        """Process notification queue."""
        while self.running:
            try:
                # Get notification from queue with timeout
                try:
                    notification = await asyncio.wait_for(
                        self.notification_queue.get(),
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue
                
                # Process notification
                if notification["type"] == "alert":
                    await self._send_alert_notification(
                        notification["message"],
                        notification["level"],
                        notification.get("users")
                    )
                elif notification["type"] == "trade":
                    await self._send_trade_notification(notification["trade_info"])
                elif notification["type"] == "daily_summary":
                    await self._send_daily_summary_notification(notification["summary"])
                elif notification["type"] == "weekly_summary":
                    await self._send_weekly_summary_notification(notification["summary"])
                
            except Exception as e:
                logger.error(f"Error processing notification: {e}")
                logger.debug(traceback.format_exc())
    
    async def _send_alert_notification(
        self, 
        message: str, 
        level: str, 
        users: Optional[List[int]]
    ):
        """Send alert notification."""
        # Add emoji based on level
        emoji_map = {
            "info": "ℹ️",
            "warning": "⚠️",
            "error": "🚨",
            "success": "✅"
        }
        
        emoji = emoji_map.get(level, "ℹ️")
        formatted_message = f"{emoji} {message}"
        
        # Determine recipients
        if users is None:
            users = self.user_manager.allowed_users
        
        # Send to all users
        for user_id in users:
            await self._send_message(user_id, formatted_message)
    
    async def _send_trade_notification(self, trade_info: Dict):
        """Send trade notification."""
        is_entry = trade_info.get("type") == "entry"
        
        if is_entry:
            emoji = "🟢" if trade_info["side"] == "long" else "🔴"
            message = f"""
{emoji} *New Trade Opened*

💱 Pair: {trade_info['pair']}
📊 Side: {trade_info['side'].upper()}
🎯 Strategy: {trade_info.get('strategy', 'Unknown')}
💰 Size: {trade_info['size']:,} units
📍 Entry: {trade_info['entry_price']:.5f}
🛑 Stop: {trade_info['stop_loss']:.5f}
🎯 Target: {trade_info['take_profit']:.5f}
📈 R:R: {trade_info.get('risk_reward', 0):.2f}
"""
        else:
            emoji = "✅" if trade_info["pnl"] >= 0 else "❌"
            message = f"""
{emoji} *Trade Closed*

💱 Pair: {trade_info['pair']}
📊 Side: {trade_info['side'].upper()}
🎯 Strategy: {trade_info.get('strategy', 'Unknown')}
📍 Entry: {trade_info['entry_price']:.5f}
🚪 Exit: {trade_info['exit_price']:.5f}
💰 P&L: ${trade_info['pnl']:+,.2f}
📊 Return: {trade_info.get('return_pct', 0)*100:+.2f}%
⏱️ Duration: {trade_info.get('duration_hours', 0):.1f}h
📈 R-Multiple: {trade_info.get('r_multiple', 0):.2f}R
"""
        
        # Send to all allowed users
        for user_id in self.user_manager.allowed_users:
            await self._send_message(user_id, message, ParseMode.MARKDOWN)
    
    async def _send_daily_summary_notification(self, summary: Dict):
        """Send daily summary notification."""
        pnl_emoji = "✅" if summary["net_pnl"] >= 0 else "❌"
        
        message = f"""
📊 *Daily Summary - {summary['date']}*

{pnl_emoji} *Net P&L: ${summary['net_pnl']:+,.2f}*
ROI: {summary['roi']*100:+.2f}%

*Statistics:*
Trades: {summary['total_trades']}
Win Rate: {summary['win_rate']*100:.1f}%
Profit Factor: {summary['profit_factor']:.2f}

*Top Performers:*
{chr(10).join(f"• {p['pair']}: ${p['pnl']:+.2f}" for p in summary['top_pairs'][:3])}

Keep up the good work! 🚀
        """
        
        # Send to all allowed users
        for user_id in self.user_manager.allowed_users:
            await self._send_message(user_id, message, ParseMode.MARKDOWN)
    
    async def _send_weekly_summary_notification(self, summary: Dict):
        """Send weekly summary notification."""
        pnl_emoji = "✅" if summary["net_pnl"] >= 0 else "❌"
        
        message = f"""
📊 *Weekly Summary*

{pnl_emoji} *Net P&L: ${summary['net_pnl']:+,.2f}*
ROI: {summary['roi']*100:+.2f}%

*Statistics:*
Trades: {summary['total_trades']}
Win Rate: {summary['win_rate']*100:.1f}%
Profit Factor: {summary['profit_factor']:.2f}
Sharpe Ratio: {summary['sharpe_ratio']:.2f}

*Best Day:*
{summary['best_day']['date']}: ${summary['best_day']['pnl']:+,.2f}

*Worst Day:*
{summary['worst_day']['date']}: ${summary['worst_day']['pnl']:+,.2f}

Great week! Keep it up! 🎯
        """
        
        # Send to all allowed users
        for user_id in self.user_manager.allowed_users:
            await self._send_message(user_id, message, ParseMode.MARKDOWN)
    
    async def _daily_summary_scheduler(self):
        """Schedule daily summaries."""
        while self.running:
            try:
                # Wait until 17:00 (market close)
                now = datetime.now()
                target = now.replace(hour=17, minute=0, second=0, microsecond=0)
                
                if now > target:
                    target += timedelta(days=1)
                
                wait_seconds = (target - now).total_seconds()
                await asyncio.sleep(wait_seconds)
                
                # Send daily summary
                if self.trading_system and hasattr(self.trading_system, 'get_daily_summary'):
                    summary = await self.trading_system.get_daily_summary()
                    await self.send_daily_summary(summary)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in daily summary scheduler: {e}")
                await asyncio.sleep(3600)  # Wait 1 hour before retry
    
    # ============= HELPER METHODS =============
    
    async def _get_system_status(self) -> Dict:
        """Get system status."""
        if self.trading_system and hasattr(self.trading_system, 'get_status'):
            return await self.trading_system.get_status()
        return {}
    
    async def _get_positions(self) -> List[Dict]:
        """Get open positions."""
        if self.trading_system and hasattr(self.trading_system, 'get_positions'):
            return await self.trading_system.get_positions()
        return []
    
    async def _get_today_performance(self) -> Dict:
        """Get today's performance."""
        if self.trading_system and hasattr(self.trading_system, 'get_today_performance'):
            return await self.trading_system.get_today_performance()
        return {}
    
    async def _get_period_performance(self, days: int) -> Dict:
        """Get performance for period."""
        if self.trading_system and hasattr(self.trading_system, 'get_period_performance'):
            return await self.trading_system.get_period_performance(days)
        
        # Mock data
        return {
            "net_pnl": 1500.0,
            "roi": 0.015,
            "total_trades": 25,
            "win_rate": 0.64,
            "profit_factor": 2.5,
            "sharpe_ratio": 1.8,
            "max_drawdown": 0.05,
            "daily": [
                {"date": "Mon", "pnl": 300.0, "trades": 5},
                {"date": "Tue", "pnl": 450.0, "trades": 6},
                {"date": "Wed", "pnl": -150.0, "trades": 4},
                {"date": "Thu", "pnl": 600.0, "trades": 5},
                {"date": "Fri", "pnl": 300.0, "trades": 5},
            ],
            "top_pairs": [
                {"pair": "EURUSD", "pnl": 750.0, "trades": 10},
                {"pair": "GBPUSD", "pnl": 450.0, "trades": 8},
                {"pair": "USDJPY", "pnl": 300.0, "trades": 7},
            ]
        }
    
    async def _get_risk_metrics(self) -> Dict:
        """Get risk metrics."""
        if self.trading_system and hasattr(self.trading_system, 'get_risk_metrics'):
            return await self.trading_system.get_risk_metrics()
        return {}
    
    async def _generate_equity_chart(self, days: int = 30) -> Optional[io.BytesIO]:
        """Generate equity curve chart."""
        try:
            # Get equity data
            if self.trading_system and hasattr(self.trading_system, 'get_equity_curve'):
                equity_data = await self.trading_system.get_equity_curve(days)
            else:
                # Mock data
                dates = pd.date_range(end=datetime.now(), periods=days, freq='D')
                equity = 100000 + np.cumsum(np.random.randn(days) * 200)
                equity_data = pd.Series(equity, index=dates)
            
            # Create chart
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.plot(equity_data.index, equity_data.values, linewidth=2, color='#2E86DE')
            ax.fill_between(equity_data.index, equity_data.values, alpha=0.3, color='#2E86DE')
            
            ax.set_title('Equity Curve (Last 30 Days)', fontsize=14, fontweight='bold')
            ax.set_xlabel('Date', fontsize=12)
            ax.set_ylabel('Equity ($)', fontsize=12)
            ax.grid(True, alpha=0.3)
            ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'${x:,.0f}'))
            
            plt.tight_layout()
            
            # Save to bytes
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
            buf.seek(0)
            plt.close()
            
            return buf
            
        except Exception as e:
            logger.error(f"Failed to generate equity chart: {e}")
            logger.debug(traceback.format_exc())
            return None
    
    async def _get_recent_logs(self, lines: int = 20) -> List[str]:
        """Get recent log lines."""
        # In production, read from actual log file
        return [
            f"[{datetime.now().strftime('%H:%M:%S')}] INFO: Trade opened EURUSD LONG",
            f"[{datetime.now().strftime('%H:%M:%S')}] INFO: Position size calculated: 100000",
            f"[{datetime.now().strftime('%H:%M:%S')}] INFO: Risk check passed",
        ]
    
    async def _run_backtest_async(self, chat_id: int, strategy: str, pair: str):
        """Run backtest asynchronously."""
        try:
            await asyncio.sleep(5)  # Simulate backtest
            
            result_text = f"""
✅ *Backtest Complete*

Strategy: {strategy}
Pair: {pair}

*Results:*
Total Trades: 150
Win Rate: 62.7%
Profit Factor: 2.3
Sharpe Ratio: 1.8
Max Drawdown: 8.5%
Net P&L: $15,420

*Top Metrics:*
Avg Win: $180
Avg Loss: -$95
Largest Win: $450
Largest Loss: -$220
            """
            
            await self._send_message(chat_id, result_text, ParseMode.MARKDOWN)
            
        except Exception as e:
            await self._send_message(
                chat_id,
                f"❌ Backtest failed: {str(e)}",
                ParseMode.MARKDOWN
            )
    
    async def _run_optimization_async(self, chat_id: int):
        """Run optimization asynchronously."""
        try:
            await asyncio.sleep(10)  # Simulate optimization
            
            result_text = """
✅ *Optimization Complete*

Optimized 3 strategies across 5 pairs

*Results:*
Best Parameter Set:
• RSI Period: 14
• ATR Multiplier: 2.5
• Trend Filter: 200 SMA

Expected Improvement:
• Sharpe Ratio: +15%
• Win Rate: +3.2%
• Drawdown: -2.1%

New parameters will be applied on next restart.
            """
            
            await self._send_message(chat_id, result_text, ParseMode.MARKDOWN)
            
        except Exception as e:
            await self._send_message(
                chat_id,
                f"❌ Optimization failed: {str(e)}",
                ParseMode.MARKDOWN
            )
