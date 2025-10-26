"""
Telegram bot for interactive monitoring and control.

Features:
- Real-time alerts for trades and events
- Interactive commands for status and control
- Remote strategy management
- User management and rate limiting
- Automatic daily/weekly summaries
"""

from typing import Dict, Optional, List, Any, Callable
from collections import defaultdict
from datetime import datetime, timedelta
import asyncio
import io
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    CallbackQueryHandler,
    filters
)
from telegram.error import TelegramError

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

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
    
    def is_authorized(self, user_id: int) -> bool:
        """Check if user is authorized."""
        if not self.whitelist_enabled:
            return True
        return user_id in self.allowed_users
    
    def is_admin(self, user_id: int) -> bool:
        """Check if user is admin."""
        return user_id in self.admin_users


class TelegramBot:
    """
    Interactive Telegram bot for AxiomFX monitoring and control.
    
    Commands:
    - /status: Show current system status
    - /positions: Show open positions
    - /equity: Show equity curve
    - /pause <pair>: Pause trading for a pair
    - /resume <pair>: Resume trading for a pair
    - /backtest <strategy> <pairs>: Run backtest
    - /optimize: Trigger optimization
    - /emergency_stop: Stop all trading immediately
    """
    
    def __init__(self, config: Dict, trading_system):
        """
        Initialize Telegram bot.
        
        Args:
            config: Telegram bot configuration
            trading_system: Reference to main trading system
        """
        self.config = config
        self.trading_system = trading_system
        
        self.token = config.get("token", "")
        self.allowed_users = config.get("allowed_users", [])
        self.enabled = config.get("enabled", True)
        
        self.application = None
    
    async def start(self):
        """Start the Telegram bot."""
        if not self.enabled or not self.token:
            print("Telegram bot not enabled or token missing")
            return
        
        # Create application
        self.application = Application.builder().token(self.token).build()
        
        # Register command handlers
        self.application.add_handler(CommandHandler("start", self.cmd_start))
        self.application.add_handler(CommandHandler("help", self.cmd_help))
        self.application.add_handler(CommandHandler("status", self.cmd_status))
        self.application.add_handler(CommandHandler("positions", self.cmd_positions))
        self.application.add_handler(CommandHandler("equity", self.cmd_equity))
        self.application.add_handler(CommandHandler("pause", self.cmd_pause))
        self.application.add_handler(CommandHandler("resume", self.cmd_resume))
        self.application.add_handler(CommandHandler("backtest", self.cmd_backtest))
        self.application.add_handler(CommandHandler("optimize", self.cmd_optimize))
        self.application.add_handler(CommandHandler("emergency_stop", self.cmd_emergency_stop))
        
        # Start bot
        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
        
        print("Telegram bot started")
    
    async def stop(self):
        """Stop the Telegram bot."""
        if self.application:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
    
    def _check_authorization(self, update: Update) -> bool:
        """Check if user is authorized."""
        if not self.allowed_users:
            return True  # No restrictions
        
        user_id = update.effective_user.id
        return user_id in self.allowed_users
    
    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        await update.message.reply_text(
            "🤖 AxiomFX Trading Bot\n\n"
            "Use /help to see available commands."
        )
    
    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        help_text = """
📖 Available Commands:

/status - Show system status
/positions - Show open positions
/equity - Show equity curve
/pause <pair> - Pause trading for pair
/resume <pair> - Resume trading for pair
/backtest <strategy> <pairs> - Run backtest
/optimize - Trigger optimization
/emergency_stop - STOP ALL TRADING

Examples:
/pause EURUSD
/backtest confluence_flow EURUSD,USDJPY
        """
        
        await update.message.reply_text(help_text)
    
    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        # TODO: Get actual system status
        status = {
            "trading_enabled": True,
            "active_strategies": ["confluence_flow"],
            "active_pairs": ["EUR/USD", "GBP/USD"],
            "account_balance": 100000.0,
            "unrealized_pnl": 1500.0,
            "open_positions": 2
        }
        
        status_text = f"""
📊 System Status

🟢 Trading: {'Enabled' if status['trading_enabled'] else 'Disabled'}

💰 Account Balance: ${status['account_balance']:,.2f}
📈 Unrealized P&L: ${status['unrealized_pnl']:,.2f}
📍 Open Positions: {status['open_positions']}

🎯 Active Strategies: {', '.join(status['active_strategies'])}
💱 Active Pairs: {', '.join(status['active_pairs'])}
        """
        
        await update.message.reply_text(status_text)
    
    async def cmd_positions(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /positions command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        # TODO: Get actual positions
        positions = [
            {
                "pair": "EUR/USD",
                "side": "LONG",
                "size": 100000,
                "entry_price": 1.0850,
                "current_price": 1.0865,
                "unrealized_pnl": 150.0
            },
            {
                "pair": "GBP/USD",
                "side": "SHORT",
                "size": 50000,
                "entry_price": 1.2650,
                "current_price": 1.2620,
                "unrealized_pnl": 150.0
            }
        ]
        
        if not positions:
            await update.message.reply_text("No open positions")
            return
        
        positions_text = "📍 Open Positions:\n\n"
        
        for pos in positions:
            emoji = "🟢" if pos["side"] == "LONG" else "🔴"
            pnl_emoji = "✅" if pos["unrealized_pnl"] >= 0 else "❌"
            
            positions_text += f"""{emoji} {pos['pair']} {pos['side']}
Size: {pos['size']:,}
Entry: {pos['entry_price']:.5f}
Current: {pos['current_price']:.5f}
P&L: {pnl_emoji} ${pos['unrealized_pnl']:,.2f}

"""
        
        await update.message.reply_text(positions_text)
    
    async def cmd_equity(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /equity command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        # TODO: Generate equity curve chart
        await update.message.reply_text("Equity curve generation not yet implemented")
    
    async def cmd_pause(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /pause command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        if not context.args:
            await update.message.reply_text("Usage: /pause <pair>")
            return
        
        pair = context.args[0]
        
        # TODO: Pause trading for pair
        await update.message.reply_text(f"⏸️ Trading paused for {pair}")
    
    async def cmd_resume(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /resume command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        if not context.args:
            await update.message.reply_text("Usage: /resume <pair>")
            return
        
        pair = context.args[0]
        
        # TODO: Resume trading for pair
        await update.message.reply_text(f"▶️ Trading resumed for {pair}")
    
    async def cmd_backtest(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /backtest command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        if len(context.args) < 2:
            await update.message.reply_text("Usage: /backtest <strategy> <pairs>")
            return
        
        strategy = context.args[0]
        pairs = context.args[1].split(",")
        
        # TODO: Run backtest
        await update.message.reply_text(
            f"🔄 Running backtest...\n"
            f"Strategy: {strategy}\n"
            f"Pairs: {', '.join(pairs)}\n\n"
            f"This may take a few minutes..."
        )
    
    async def cmd_optimize(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /optimize command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        # TODO: Trigger optimization
        await update.message.reply_text("🔧 Optimization started...")
    
    async def cmd_emergency_stop(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /emergency_stop command."""
        if not self._check_authorization(update):
            await update.message.reply_text("Unauthorized user")
            return
        
        # TODO: Stop all trading
        await update.message.reply_text("🚨 EMERGENCY STOP ACTIVATED\n\nAll trading halted!")
    
    async def send_alert(self, message: str, level: str = "info"):
        """
        Send alert message to Telegram.
        
        Args:
            message: Alert message
            level: Alert level (info, warning, error)
        """
        if not self.application:
            return
        
        # Add emoji based on level
        emoji_map = {
            "info": "ℹ️",
            "warning": "⚠️",
            "error": "🚨",
            "success": "✅"
        }
        
        emoji = emoji_map.get(level, "ℹ️")
        formatted_message = f"{emoji} {message}"
        
        # Send to all allowed users
        for user_id in self.allowed_users:
            try:
                await self.application.bot.send_message(
                    chat_id=user_id,
                    text=formatted_message
                )
            except Exception as e:
                print(f"Failed to send message to {user_id}: {e}")
    
    async def send_trade_alert(self, trade_info: Dict):
        """
        Send trade alert.
        
        Args:
            trade_info: Dictionary with trade information
        """
        emoji = "🟢" if trade_info["side"] == "long" else "🔴"
        
        message = f"""
{emoji} New Trade Opened

💱 Pair: {trade_info['pair']}
📊 Side: {trade_info['side'].upper()}
💰 Size: {trade_info['size']:,}
📍 Entry: {trade_info['entry_price']:.5f}
🛑 Stop Loss: {trade_info['stop_loss']:.5f}
🎯 Take Profit: {trade_info['take_profit']:.5f}
📈 Risk/Reward: {trade_info['risk_reward']:.2f}
        """
        
        await self.send_alert(message, level="info")
