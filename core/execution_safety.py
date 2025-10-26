"""
Execution Safety Layer.

Handles:
- Kill switch (emergency stop all trading)
- Order size validation
- Price sanity checks
- Duplicate order prevention
- Fat-finger protection
- Confirmation for large orders
- Manual override capability
- Rate limiting
"""

import asyncio
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple
from loguru import logger


class SafetyStatus(Enum):
    """Safety system status."""
    ACTIVE = "active"              # Normal operation
    KILL_SWITCH = "kill_switch"    # All trading stopped
    SUSPENDED = "suspended"        # Temporarily suspended
    MANUAL_ONLY = "manual_only"    # Requires manual approval


@dataclass
class SafetyCheck:
    """Result of a safety check."""
    passed: bool
    reason: str = ""
    warnings: List[str] = None
    requires_confirmation: bool = False
    
    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []


class ExecutionSafety:
    """
    Multi-layered safety system for order execution.
    
    Features:
    - Kill switch for emergency stops
    - Order size validation
    - Price sanity checks
    - Duplicate detection
    - Fat-finger protection
    - Rate limiting
    - Large order confirmation
    - Manual override system
    """
    
    def __init__(self, config: Dict):
        """
        Initialize execution safety layer.
        
        Args:
            config: Safety configuration
        """
        self.config = config
        
        # Safety status
        self.status = SafetyStatus.ACTIVE
        self.kill_switch_reason = ""
        self.kill_switch_at: Optional[datetime] = None
        
        # Order limits
        self.max_order_size_usd = 10000  # Default max order size
        self.max_position_size_usd = 50000
        self.max_daily_loss_usd = 5000
        self.max_daily_trades = 100
        
        # Price sanity checks
        self.max_price_deviation_pct = 0.05  # 5% from market price
        self.max_spread_pct = 0.01  # 1% max spread
        
        # Rate limiting
        self.max_orders_per_minute = 10
        self.max_orders_per_hour = 100
        self.max_order_size_per_minute_usd = 50000
        
        # Duplicate detection
        self.recent_orders: deque = deque(maxlen=1000)
        self.duplicate_window_seconds = 60
        
        # Rate tracking
        self.orders_per_minute: deque = deque(maxlen=60)
        self.orders_per_hour: deque = deque(maxlen=3600)
        self.order_size_per_minute: deque = deque(maxlen=60)
        
        # Daily tracking
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.current_date = datetime.now().date()
        
        # Confirmation queue
        self.pending_confirmations: Dict[str, Dict] = {}
        
        # Manual overrides
        self.overrides: Dict[str, bool] = {}
        
        # Load config
        self._load_config()
        
        logger.info("Execution safety layer initialized")
    
    def _load_config(self):
        """Load safety configuration."""
        # Load from broker safety checks
        live_brokers = self.config.get("live_brokers", {})
        for broker_config in live_brokers.values():
            safety_checks = broker_config.get("safety_checks", {})
            
            if "max_order_size_usd" in safety_checks:
                self.max_order_size_usd = safety_checks["max_order_size_usd"]
            
            # Other safety parameters can be loaded here
        
        logger.debug(f"Safety limits: max_order=${self.max_order_size_usd}, max_daily_loss=${self.max_daily_loss_usd}")
    
    def check_order(
        self,
        broker: str,
        pair: str,
        side: str,
        size: float,
        price: Optional[float],
        market_price: float,
        current_positions: Dict,
        account_balance: float
    ) -> SafetyCheck:
        """
        Comprehensive safety check for an order.
        
        Checks:
        1. Kill switch status
        2. Order size limits
        3. Price sanity
        4. Duplicate detection
        5. Rate limits
        6. Daily limits
        7. Position limits
        
        Args:
            broker: Broker name
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            price: Order price (None for market orders)
            market_price: Current market price
            current_positions: Current positions
            account_balance: Account balance
            
        Returns:
            SafetyCheck result
        """
        warnings = []
        
        # Check date rollover
        self._check_date_rollover()
        
        # 1. Kill switch check
        if self.status == SafetyStatus.KILL_SWITCH:
            return SafetyCheck(
                passed=False,
                reason=f"Trading halted by kill switch: {self.kill_switch_reason}"
            )
        
        # 2. Manual mode check
        if self.status == SafetyStatus.MANUAL_ONLY:
            return SafetyCheck(
                passed=True,
                reason="Manual approval required",
                requires_confirmation=True,
                warnings=["System in manual-only mode"]
            )
        
        # 3. Order size validation
        order_value = size * market_price
        
        if order_value > self.max_order_size_usd:
            return SafetyCheck(
                passed=False,
                reason=f"Order size ${order_value:.0f} exceeds max ${self.max_order_size_usd}"
            )
        
        # 4. Fat-finger protection (unusually large orders)
        if order_value > self.max_order_size_usd * 0.5:
            warnings.append(f"Large order: ${order_value:.0f}")
        
        # 5. Price sanity check
        price_check = self._check_price_sanity(
            price or market_price,
            market_price,
            side
        )
        
        if not price_check.passed:
            return price_check
        
        warnings.extend(price_check.warnings)
        
        # 6. Duplicate detection
        duplicate_check = self._check_duplicate_order(
            pair, side, size, price or market_price
        )
        
        if not duplicate_check.passed:
            return duplicate_check
        
        # 7. Rate limiting
        rate_check = self._check_rate_limits(order_value)
        
        if not rate_check.passed:
            return rate_check
        
        warnings.extend(rate_check.warnings)
        
        # 8. Daily limits
        daily_check = self._check_daily_limits()
        
        if not daily_check.passed:
            return daily_check
        
        # 9. Position size limits
        position_check = self._check_position_limits(
            pair, side, size, market_price, current_positions
        )
        
        if not position_check.passed:
            return position_check
        
        warnings.extend(position_check.warnings)
        
        # 10. Large order confirmation
        requires_confirmation = order_value > self.max_order_size_usd * 0.8
        
        if requires_confirmation:
            warnings.append("Large order requires confirmation")
        
        # Record order attempt
        self._record_order_attempt(pair, side, size, price or market_price, order_value)
        
        return SafetyCheck(
            passed=True,
            reason="All safety checks passed",
            warnings=warnings,
            requires_confirmation=requires_confirmation
        )
    
    def _check_price_sanity(
        self,
        order_price: float,
        market_price: float,
        side: str
    ) -> SafetyCheck:
        """
        Check if order price is reasonable.
        
        Args:
            order_price: Order price
            market_price: Current market price
            side: 'buy' or 'sell'
            
        Returns:
            SafetyCheck result
        """
        if market_price <= 0:
            return SafetyCheck(
                passed=False,
                reason="Invalid market price"
            )
        
        # Calculate deviation
        deviation_pct = abs(order_price - market_price) / market_price
        
        # Check deviation
        if deviation_pct > self.max_price_deviation_pct:
            return SafetyCheck(
                passed=False,
                reason=f"Price deviation {deviation_pct*100:.2f}% exceeds limit {self.max_price_deviation_pct*100:.2f}%"
            )
        
        warnings = []
        
        # Warn if deviation is significant but within limits
        if deviation_pct > self.max_price_deviation_pct * 0.5:
            warnings.append(f"Price deviation: {deviation_pct*100:.2f}%")
        
        # Check if price is favorable (buying above or selling below market)
        if side == "buy" and order_price > market_price * (1 + self.max_price_deviation_pct * 0.2):
            warnings.append("Buying significantly above market price")
        elif side == "sell" and order_price < market_price * (1 - self.max_price_deviation_pct * 0.2):
            warnings.append("Selling significantly below market price")
        
        return SafetyCheck(
            passed=True,
            warnings=warnings
        )
    
    def _check_duplicate_order(
        self,
        pair: str,
        side: str,
        size: float,
        price: float
    ) -> SafetyCheck:
        """
        Check for duplicate orders.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            price: Order price
            
        Returns:
            SafetyCheck result
        """
        now = time.time()
        cutoff = now - self.duplicate_window_seconds
        
        # Check recent orders
        for order_time, order_data in self.recent_orders:
            if order_time < cutoff:
                continue
            
            # Check if order is very similar
            if (order_data["pair"] == pair and
                order_data["side"] == side and
                abs(order_data["size"] - size) / size < 0.01 and  # Within 1%
                abs(order_data["price"] - price) / price < 0.001):  # Within 0.1%
                
                return SafetyCheck(
                    passed=False,
                    reason=f"Duplicate order detected (similar order {now - order_time:.1f}s ago)"
                )
        
        return SafetyCheck(passed=True)
    
    def _check_rate_limits(self, order_value: float) -> SafetyCheck:
        """
        Check rate limits.
        
        Args:
            order_value: Order value in USD
            
        Returns:
            SafetyCheck result
        """
        now = time.time()
        warnings = []
        
        # Count recent orders
        minute_ago = now - 60
        hour_ago = now - 3600
        
        orders_last_minute = sum(1 for t in self.orders_per_minute if t > minute_ago)
        orders_last_hour = sum(1 for t in self.orders_per_hour if t > hour_ago)
        
        # Check per-minute limit
        if orders_last_minute >= self.max_orders_per_minute:
            return SafetyCheck(
                passed=False,
                reason=f"Rate limit exceeded: {orders_last_minute} orders in last minute (max: {self.max_orders_per_minute})"
            )
        
        # Check per-hour limit
        if orders_last_hour >= self.max_orders_per_hour:
            return SafetyCheck(
                passed=False,
                reason=f"Rate limit exceeded: {orders_last_hour} orders in last hour (max: {self.max_orders_per_hour})"
            )
        
        # Check order size per minute
        size_last_minute = sum(s for t, s in self.order_size_per_minute if t > minute_ago)
        
        if size_last_minute + order_value > self.max_order_size_per_minute_usd:
            return SafetyCheck(
                passed=False,
                reason=f"Order size rate limit: ${size_last_minute + order_value:.0f} in last minute (max: ${self.max_order_size_per_minute_usd})"
            )
        
        # Warnings
        if orders_last_minute > self.max_orders_per_minute * 0.7:
            warnings.append(f"High order rate: {orders_last_minute}/min")
        
        return SafetyCheck(
            passed=True,
            warnings=warnings
        )
    
    def _check_daily_limits(self) -> SafetyCheck:
        """
        Check daily limits.
        
        Returns:
            SafetyCheck result
        """
        # Check daily loss limit
        if self.daily_pnl < -self.max_daily_loss_usd:
            return SafetyCheck(
                passed=False,
                reason=f"Daily loss limit exceeded: ${abs(self.daily_pnl):.0f} (max: ${self.max_daily_loss_usd})"
            )
        
        # Check daily trade limit
        if self.daily_trades >= self.max_daily_trades:
            return SafetyCheck(
                passed=False,
                reason=f"Daily trade limit reached: {self.daily_trades} (max: {self.max_daily_trades})"
            )
        
        return SafetyCheck(passed=True)
    
    def _check_position_limits(
        self,
        pair: str,
        side: str,
        size: float,
        price: float,
        current_positions: Dict
    ) -> SafetyCheck:
        """
        Check position size limits.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            price: Order price
            current_positions: Current positions
            
        Returns:
            SafetyCheck result
        """
        warnings = []
        
        # Calculate total position value
        total_position_value = 0.0
        for pos_pair, position in current_positions.items():
            pos_value = abs(position.get("size", 0)) * position.get("avg_price", 0)
            total_position_value += pos_value
        
        # Add this order's value
        order_value = size * price
        new_total = total_position_value + order_value
        
        # Check total position limit
        if new_total > self.max_position_size_usd:
            return SafetyCheck(
                passed=False,
                reason=f"Position size limit exceeded: ${new_total:.0f} (max: ${self.max_position_size_usd})"
            )
        
        # Warn if approaching limit
        if new_total > self.max_position_size_usd * 0.8:
            warnings.append(f"Approaching position limit: ${new_total:.0f}")
        
        return SafetyCheck(
            passed=True,
            warnings=warnings
        )
    
    def _record_order_attempt(
        self,
        pair: str,
        side: str,
        size: float,
        price: float,
        value: float
    ):
        """Record an order attempt for rate limiting and duplicate detection."""
        now = time.time()
        
        # Record in recent orders
        self.recent_orders.append((now, {
            "pair": pair,
            "side": side,
            "size": size,
            "price": price
        }))
        
        # Record for rate limiting
        self.orders_per_minute.append(now)
        self.orders_per_hour.append(now)
        self.order_size_per_minute.append((now, value))
        
        # Increment daily counter
        self.daily_trades += 1
    
    def _check_date_rollover(self):
        """Check and reset daily counters on date change."""
        today = datetime.now().date()
        if today != self.current_date:
            logger.info(f"Date rollover: resetting daily counters")
            self.current_date = today
            self.daily_pnl = 0.0
            self.daily_trades = 0
    
    def activate_kill_switch(self, reason: str):
        """
        Activate kill switch - stop all trading.
        
        Args:
            reason: Reason for kill switch activation
        """
        self.status = SafetyStatus.KILL_SWITCH
        self.kill_switch_reason = reason
        self.kill_switch_at = datetime.now()
        
        logger.critical(f"🚨 KILL SWITCH ACTIVATED: {reason}")
    
    def deactivate_kill_switch(self):
        """Deactivate kill switch - resume trading."""
        if self.status != SafetyStatus.KILL_SWITCH:
            logger.warning("Kill switch is not active")
            return
        
        self.status = SafetyStatus.ACTIVE
        duration = (datetime.now() - self.kill_switch_at).total_seconds()
        
        logger.info(f"Kill switch deactivated (was active for {duration:.0f}s)")
        
        self.kill_switch_reason = ""
        self.kill_switch_at = None
    
    def set_manual_mode(self, enabled: bool):
        """
        Enable/disable manual-only mode.
        
        Args:
            enabled: True to require manual approval for all orders
        """
        if enabled:
            self.status = SafetyStatus.MANUAL_ONLY
            logger.warning("Manual-only mode enabled - all orders require confirmation")
        else:
            if self.status == SafetyStatus.MANUAL_ONLY:
                self.status = SafetyStatus.ACTIVE
                logger.info("Manual-only mode disabled")
    
    def request_confirmation(
        self,
        order_id: str,
        order_details: Dict,
        timeout_seconds: int = 60
    ) -> str:
        """
        Request manual confirmation for an order.
        
        Args:
            order_id: Order ID
            order_details: Order details
            timeout_seconds: Confirmation timeout
            
        Returns:
            Confirmation ID
        """
        confirmation_id = f"CONF_{int(time.time())}_{order_id}"
        
        self.pending_confirmations[confirmation_id] = {
            "order_id": order_id,
            "order_details": order_details,
            "requested_at": datetime.now(),
            "timeout_at": datetime.now() + timedelta(seconds=timeout_seconds),
            "confirmed": False
        }
        
        logger.warning(f"Confirmation requested for order {order_id} (timeout: {timeout_seconds}s)")
        
        return confirmation_id
    
    def confirm_order(self, confirmation_id: str) -> bool:
        """
        Manually confirm an order.
        
        Args:
            confirmation_id: Confirmation ID
            
        Returns:
            True if confirmed successfully
        """
        if confirmation_id not in self.pending_confirmations:
            logger.error(f"Confirmation {confirmation_id} not found")
            return False
        
        confirmation = self.pending_confirmations[confirmation_id]
        
        # Check timeout
        if datetime.now() > confirmation["timeout_at"]:
            logger.error(f"Confirmation {confirmation_id} has expired")
            del self.pending_confirmations[confirmation_id]
            return False
        
        # Mark as confirmed
        confirmation["confirmed"] = True
        confirmation["confirmed_at"] = datetime.now()
        
        logger.info(f"Order {confirmation['order_id']} confirmed")
        
        return True
    
    def is_confirmed(self, confirmation_id: str) -> bool:
        """
        Check if an order has been confirmed.
        
        Args:
            confirmation_id: Confirmation ID
            
        Returns:
            True if confirmed
        """
        if confirmation_id not in self.pending_confirmations:
            return False
        
        confirmation = self.pending_confirmations[confirmation_id]
        
        # Check timeout
        if datetime.now() > confirmation["timeout_at"]:
            del self.pending_confirmations[confirmation_id]
            return False
        
        return confirmation.get("confirmed", False)
    
    def set_override(self, override_name: str, enabled: bool):
        """
        Set a manual override.
        
        Args:
            override_name: Override name (e.g., 'skip_size_check')
            enabled: True to enable override
        """
        self.overrides[override_name] = enabled
        
        logger.warning(f"Override '{override_name}' {'enabled' if enabled else 'disabled'}")
    
    def has_override(self, override_name: str) -> bool:
        """
        Check if an override is enabled.
        
        Args:
            override_name: Override name
            
        Returns:
            True if override is enabled
        """
        return self.overrides.get(override_name, False)
    
    def update_daily_pnl(self, pnl: float):
        """
        Update daily P&L.
        
        Args:
            pnl: P&L amount
        """
        self.daily_pnl += pnl
        
        # Check if daily loss limit breached
        if self.daily_pnl < -self.max_daily_loss_usd:
            self.activate_kill_switch(
                f"Daily loss limit breached: ${abs(self.daily_pnl):.0f}"
            )
    
    def get_status(self) -> Dict:
        """
        Get safety system status.
        
        Returns:
            Dictionary with status information
        """
        return {
            "status": self.status.value,
            "kill_switch_active": self.status == SafetyStatus.KILL_SWITCH,
            "kill_switch_reason": self.kill_switch_reason,
            "kill_switch_at": self.kill_switch_at.isoformat() if self.kill_switch_at else None,
            "daily_pnl": round(self.daily_pnl, 2),
            "daily_trades": self.daily_trades,
            "daily_limit_remaining": self.max_daily_trades - self.daily_trades,
            "pending_confirmations": len(self.pending_confirmations),
            "active_overrides": [k for k, v in self.overrides.items() if v]
        }
    
    def get_limits(self) -> Dict:
        """
        Get current safety limits.
        
        Returns:
            Dictionary with limit values
        """
        return {
            "max_order_size_usd": self.max_order_size_usd,
            "max_position_size_usd": self.max_position_size_usd,
            "max_daily_loss_usd": self.max_daily_loss_usd,
            "max_daily_trades": self.max_daily_trades,
            "max_orders_per_minute": self.max_orders_per_minute,
            "max_orders_per_hour": self.max_orders_per_hour,
            "max_price_deviation_pct": self.max_price_deviation_pct * 100
        }
    
    def reset(self):
        """Reset safety system (for testing)."""
        self.status = SafetyStatus.ACTIVE
        self.kill_switch_reason = ""
        self.kill_switch_at = None
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.recent_orders.clear()
        self.orders_per_minute.clear()
        self.orders_per_hour.clear()
        self.order_size_per_minute.clear()
        self.pending_confirmations.clear()
        self.overrides.clear()
        
        logger.info("Safety system reset")
