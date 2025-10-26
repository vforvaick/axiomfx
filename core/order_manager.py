"""
Order Manager for Order Lifecycle Management.

Handles:
- Order lifecycle (pending → open → filled/cancelled/rejected)
- Order book tracking
- Fill notifications
- Slippage tracking
- Execution quality metrics
- Order history persistence
- Reconciliation with broker
- Order state machine
"""

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Callable, Tuple
from loguru import logger
import pandas as pd


class OrderStatus(Enum):
    """Order status states."""
    PENDING = "pending"          # Created but not submitted
    SUBMITTED = "submitted"      # Submitted to broker
    ACCEPTED = "accepted"        # Accepted by broker
    OPEN = "open"               # Active in market
    PARTIALLY_FILLED = "partially_filled"  # Partially filled
    FILLED = "filled"           # Completely filled
    CANCELLED = "cancelled"     # Cancelled by user/system
    REJECTED = "rejected"       # Rejected by broker
    EXPIRED = "expired"         # Expired (time-based)
    ERROR = "error"            # Error state


class OrderType(Enum):
    """Order types."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"
    TRAILING_STOP = "trailing_stop"
    OCO = "oco"  # One-Cancels-Other
    BRACKET = "bracket"  # Entry + SL + TP


@dataclass
class Fill:
    """Represents a fill (execution) of an order."""
    fill_id: str
    order_id: str
    timestamp: datetime
    size: float
    price: float
    commission: float = 0.0
    fee: float = 0.0
    liquidity: str = ""  # 'maker' or 'taker'


@dataclass
class Order:
    """
    Comprehensive order representation.
    
    Attributes:
        order_id: Unique order ID
        broker_order_id: Broker's order ID
        broker: Broker name
        pair: Trading pair
        side: 'buy' or 'sell'
        order_type: Order type
        size: Order size
        price: Order price (for limit orders)
        stop_price: Stop price (for stop orders)
        trailing_amount: Trailing amount (for trailing stops)
        time_in_force: 'GTC', 'IOC', 'FOK', 'DAY'
        stop_loss: Stop loss price
        take_profit: Take profit price(s)
        parent_order_id: Parent order ID (for bracket/OCO)
        child_order_ids: Child order IDs
        status: Current order status
        filled_size: Filled size
        remaining_size: Remaining size
        avg_fill_price: Average fill price
        fills: List of fills
        created_at: Creation timestamp
        submitted_at: Submission timestamp
        updated_at: Last update timestamp
        completed_at: Completion timestamp
        commission_paid: Total commission paid
        slippage_pips: Slippage in pips
        reject_reason: Rejection reason
        cancel_reason: Cancellation reason
        metadata: Additional metadata
    """
    order_id: str
    broker: str
    pair: str
    side: str
    order_type: OrderType
    size: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    trailing_amount: Optional[float] = None
    time_in_force: str = "GTC"
    stop_loss: Optional[float] = None
    take_profit: Optional[List[float]] = None
    parent_order_id: Optional[str] = None
    child_order_ids: List[str] = field(default_factory=list)
    broker_order_id: Optional[str] = None
    status: OrderStatus = OrderStatus.PENDING
    filled_size: float = 0.0
    remaining_size: float = 0.0
    avg_fill_price: float = 0.0
    fills: List[Fill] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    submitted_at: Optional[datetime] = None
    updated_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    commission_paid: float = 0.0
    slippage_pips: float = 0.0
    reject_reason: str = ""
    cancel_reason: str = ""
    metadata: Dict = field(default_factory=dict)
    
    def __post_init__(self):
        if self.remaining_size == 0:
            self.remaining_size = self.size
        if self.take_profit and not isinstance(self.take_profit, list):
            self.take_profit = [self.take_profit]
    
    def is_active(self) -> bool:
        """Check if order is in an active state."""
        return self.status in [
            OrderStatus.SUBMITTED,
            OrderStatus.ACCEPTED,
            OrderStatus.OPEN,
            OrderStatus.PARTIALLY_FILLED
        ]
    
    def is_completed(self) -> bool:
        """Check if order is in a completed state."""
        return self.status in [
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
            OrderStatus.EXPIRED
        ]
    
    def fill_rate(self) -> float:
        """Calculate fill rate."""
        return self.filled_size / self.size if self.size > 0 else 0.0


class OrderManager:
    """
    Manages order lifecycle and tracking.
    
    Features:
    - Order state machine
    - Fill tracking
    - Slippage calculation
    - Execution quality metrics
    - Order history
    - Broker reconciliation
    - Automatic order expiration
    """
    
    def __init__(self, config: Dict, trade_logger=None):
        """
        Initialize order manager.
        
        Args:
            config: Order execution configuration
            trade_logger: Trade logger instance
        """
        self.config = config
        self.trade_logger = trade_logger
        
        # Execution config
        self.exec_config = config.get("execution", {})
        self.market_order_config = self.exec_config.get("market_orders", {})
        self.limit_order_config = self.exec_config.get("limit_orders", {})
        
        # Order storage
        self.orders: Dict[str, Order] = {}
        self.order_counter = 0
        
        # Order expiration
        self.cancel_after_seconds = self.limit_order_config.get("cancel_after_seconds", 300)
        self.max_order_age_seconds = 3600  # Auto-expire orders older than 1 hour
        
        # Monitoring
        self.monitoring_task: Optional[asyncio.Task] = None
        self.is_running = False
        
        # Callbacks
        self.on_fill_callbacks: List[Callable] = []
        self.on_status_change_callbacks: List[Callable] = []
        
        # Metrics
        self.total_orders = 0
        self.total_fills = 0
        self.total_rejections = 0
        
        logger.info("Order manager initialized")
    
    def create_order(
        self,
        broker: str,
        pair: str,
        side: str,
        order_type: OrderType,
        size: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[List[float]] = None,
        time_in_force: str = "GTC",
        metadata: Optional[Dict] = None
    ) -> Order:
        """
        Create a new order.
        
        Args:
            broker: Broker name
            pair: Trading pair
            side: 'buy' or 'sell'
            order_type: Order type
            size: Order size
            price: Limit price (optional)
            stop_price: Stop price (optional)
            stop_loss: Stop loss price (optional)
            take_profit: Take profit prices (optional)
            time_in_force: Time in force
            metadata: Additional metadata
            
        Returns:
            Order object
        """
        self.order_counter += 1
        order_id = f"ORD_{int(time.time())}_{self.order_counter}"
        
        order = Order(
            order_id=order_id,
            broker=broker,
            pair=pair,
            side=side,
            order_type=order_type,
            size=size,
            price=price,
            stop_price=stop_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            time_in_force=time_in_force,
            metadata=metadata or {}
        )
        
        self.orders[order_id] = order
        self.total_orders += 1
        
        logger.debug(f"Created order {order_id}: {side} {size} {pair}")
        
        return order
    
    def create_bracket_order(
        self,
        broker: str,
        pair: str,
        side: str,
        size: float,
        entry_price: Optional[float],
        stop_loss: float,
        take_profit: float
    ) -> Tuple[Order, Order, Order]:
        """
        Create a bracket order (entry + SL + TP).
        
        Args:
            broker: Broker name
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            entry_price: Entry price (None for market)
            stop_loss: Stop loss price
            take_profit: Take profit price
            
        Returns:
            Tuple of (entry_order, sl_order, tp_order)
        """
        # Create entry order
        entry_order = self.create_order(
            broker=broker,
            pair=pair,
            side=side,
            order_type=OrderType.LIMIT if entry_price else OrderType.MARKET,
            size=size,
            price=entry_price,
            metadata={"bracket": True}
        )
        
        # Create SL order (opposite side)
        sl_side = "sell" if side == "buy" else "buy"
        sl_order = self.create_order(
            broker=broker,
            pair=pair,
            side=sl_side,
            order_type=OrderType.STOP,
            size=size,
            stop_price=stop_loss,
            parent_order_id=entry_order.order_id,
            metadata={"bracket": True, "order_role": "stop_loss"}
        )
        
        # Create TP order (opposite side)
        tp_order = self.create_order(
            broker=broker,
            pair=pair,
            side=sl_side,
            order_type=OrderType.LIMIT,
            size=size,
            price=take_profit,
            parent_order_id=entry_order.order_id,
            metadata={"bracket": True, "order_role": "take_profit"}
        )
        
        # Link orders
        entry_order.child_order_ids = [sl_order.order_id, tp_order.order_id]
        
        logger.info(f"Created bracket order: {entry_order.order_id}")
        
        return entry_order, sl_order, tp_order
    
    async def submit_order(self, order_id: str) -> bool:
        """
        Mark order as submitted to broker.
        
        Args:
            order_id: Order ID
            
        Returns:
            True if successful
        """
        if order_id not in self.orders:
            logger.error(f"Order {order_id} not found")
            return False
        
        order = self.orders[order_id]
        order.status = OrderStatus.SUBMITTED
        order.submitted_at = datetime.now()
        order.updated_at = datetime.now()
        
        # Log submission
        if self.trade_logger:
            self.trade_logger.log_order_submitted(
                broker=order.broker,
                pair=order.pair,
                order_id=order_id,
                side=order.side,
                order_type=order.order_type.value,
                size=order.size,
                price=order.price,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit
            )
        
        await self._trigger_status_change_callbacks(order)
        
        return True
    
    async def update_broker_order_id(
        self,
        order_id: str,
        broker_order_id: str
    ):
        """
        Update order with broker's order ID.
        
        Args:
            order_id: Our order ID
            broker_order_id: Broker's order ID
        """
        if order_id not in self.orders:
            logger.error(f"Order {order_id} not found")
            return
        
        order = self.orders[order_id]
        order.broker_order_id = broker_order_id
        order.updated_at = datetime.now()
        
        logger.debug(f"Updated order {order_id} with broker ID {broker_order_id}")
    
    async def mark_accepted(self, order_id: str):
        """
        Mark order as accepted by broker.
        
        Args:
            order_id: Order ID
        """
        if order_id not in self.orders:
            return
        
        order = self.orders[order_id]
        order.status = OrderStatus.ACCEPTED
        order.updated_at = datetime.now()
        
        await self._trigger_status_change_callbacks(order)
    
    async def mark_open(self, order_id: str):
        """
        Mark order as open in market.
        
        Args:
            order_id: Order ID
        """
        if order_id not in self.orders:
            return
        
        order = self.orders[order_id]
        order.status = OrderStatus.OPEN
        order.updated_at = datetime.now()
        
        await self._trigger_status_change_callbacks(order)
    
    async def add_fill(
        self,
        order_id: str,
        fill_size: float,
        fill_price: float,
        commission: float = 0.0,
        fee: float = 0.0,
        fill_id: Optional[str] = None,
        liquidity: str = ""
    ) -> bool:
        """
        Add a fill to an order.
        
        Args:
            order_id: Order ID
            fill_size: Size filled
            fill_price: Fill price
            commission: Commission paid
            fee: Additional fee
            fill_id: Fill ID from broker
            liquidity: 'maker' or 'taker'
            
        Returns:
            True if successful
        """
        if order_id not in self.orders:
            logger.error(f"Order {order_id} not found")
            return False
        
        order = self.orders[order_id]
        
        # Create fill
        fill = Fill(
            fill_id=fill_id or f"FILL_{int(time.time())}_{len(order.fills) + 1}",
            order_id=order_id,
            timestamp=datetime.now(),
            size=fill_size,
            price=fill_price,
            commission=commission,
            fee=fee,
            liquidity=liquidity
        )
        
        order.fills.append(fill)
        
        # Update order
        order.filled_size += fill_size
        order.remaining_size = order.size - order.filled_size
        order.commission_paid += commission + fee
        
        # Calculate average fill price
        total_value = sum(f.size * f.price for f in order.fills)
        order.avg_fill_price = total_value / order.filled_size if order.filled_size > 0 else 0
        
        # Calculate slippage (if we have expected price)
        if order.price and order.price > 0:
            pip_size = 0.0001  # TODO: Get from pair config
            if order.side == "buy":
                order.slippage_pips = (fill_price - order.price) / pip_size
            else:
                order.slippage_pips = (order.price - fill_price) / pip_size
        
        # Update status
        if order.filled_size >= order.size:
            order.status = OrderStatus.FILLED
            order.completed_at = datetime.now()
        elif order.filled_size > 0:
            order.status = OrderStatus.PARTIALLY_FILLED
        
        order.updated_at = datetime.now()
        
        self.total_fills += 1
        
        # Log fill
        if self.trade_logger:
            if order.status == OrderStatus.FILLED:
                self.trade_logger.log_order_filled(
                    broker=order.broker,
                    pair=order.pair,
                    order_id=order_id,
                    side=order.side,
                    size=order.size,
                    price=order.avg_fill_price,
                    commission=order.commission_paid,
                    slippage=order.slippage_pips
                )
            else:
                self.trade_logger.log_order_partial_fill(
                    broker=order.broker,
                    pair=order.pair,
                    order_id=order_id,
                    side=order.side,
                    total_size=order.size,
                    filled_size=order.filled_size,
                    avg_price=order.avg_fill_price,
                    commission=order.commission_paid
                )
        
        # Trigger callbacks
        await self._trigger_fill_callbacks(order, fill)
        await self._trigger_status_change_callbacks(order)
        
        # Handle bracket order children
        if order.status == OrderStatus.FILLED and order.child_order_ids:
            await self._activate_child_orders(order_id)
        
        return True
    
    async def _activate_child_orders(self, parent_order_id: str):
        """Activate child orders when parent is filled."""
        parent = self.orders.get(parent_order_id)
        if not parent:
            return
        
        for child_id in parent.child_order_ids:
            if child_id in self.orders:
                child = self.orders[child_id]
                child.status = OrderStatus.PENDING
                logger.info(f"Activated child order {child_id} (parent {parent_order_id} filled)")
    
    async def mark_cancelled(
        self,
        order_id: str,
        reason: str = ""
    ):
        """
        Mark order as cancelled.
        
        Args:
            order_id: Order ID
            reason: Cancellation reason
        """
        if order_id not in self.orders:
            return
        
        order = self.orders[order_id]
        order.status = OrderStatus.CANCELLED
        order.cancel_reason = reason
        order.completed_at = datetime.now()
        order.updated_at = datetime.now()
        
        # Log cancellation
        if self.trade_logger:
            self.trade_logger.log_order_cancelled(
                broker=order.broker,
                pair=order.pair,
                order_id=order_id,
                reason=reason
            )
        
        await self._trigger_status_change_callbacks(order)
        
        # Cancel child orders (for bracket/OCO)
        if order.child_order_ids:
            for child_id in order.child_order_ids:
                if child_id in self.orders:
                    await self.mark_cancelled(child_id, reason="Parent order cancelled")
    
    async def mark_rejected(
        self,
        order_id: str,
        reason: str
    ):
        """
        Mark order as rejected.
        
        Args:
            order_id: Order ID
            reason: Rejection reason
        """
        if order_id not in self.orders:
            return
        
        order = self.orders[order_id]
        order.status = OrderStatus.REJECTED
        order.reject_reason = reason
        order.completed_at = datetime.now()
        order.updated_at = datetime.now()
        
        self.total_rejections += 1
        
        # Log rejection
        if self.trade_logger:
            self.trade_logger.log_order_rejected(
                broker=order.broker,
                pair=order.pair,
                order_id=order_id,
                side=order.side,
                size=order.size,
                reason=reason
            )
        
        await self._trigger_status_change_callbacks(order)
    
    async def mark_expired(self, order_id: str):
        """
        Mark order as expired.
        
        Args:
            order_id: Order ID
        """
        if order_id not in self.orders:
            return
        
        order = self.orders[order_id]
        order.status = OrderStatus.EXPIRED
        order.cancel_reason = "Order expired"
        order.completed_at = datetime.now()
        order.updated_at = datetime.now()
        
        await self._trigger_status_change_callbacks(order)
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order by ID."""
        return self.orders.get(order_id)
    
    def get_active_orders(
        self,
        broker: Optional[str] = None,
        pair: Optional[str] = None
    ) -> List[Order]:
        """
        Get active orders.
        
        Args:
            broker: Filter by broker
            pair: Filter by pair
            
        Returns:
            List of active orders
        """
        orders = [o for o in self.orders.values() if o.is_active()]
        
        if broker:
            orders = [o for o in orders if o.broker == broker]
        
        if pair:
            orders = [o for o in orders if o.pair == pair]
        
        return orders
    
    def get_completed_orders(
        self,
        broker: Optional[str] = None,
        pair: Optional[str] = None,
        limit: int = 100
    ) -> List[Order]:
        """
        Get completed orders.
        
        Args:
            broker: Filter by broker
            pair: Filter by pair
            limit: Maximum number of orders
            
        Returns:
            List of completed orders
        """
        orders = [o for o in self.orders.values() if o.is_completed()]
        
        if broker:
            orders = [o for o in orders if o.broker == broker]
        
        if pair:
            orders = [o for o in orders if o.pair == pair]
        
        # Sort by completion time descending
        orders.sort(key=lambda o: o.completed_at or datetime.min, reverse=True)
        
        return orders[:limit]
    
    async def start_monitoring(self):
        """Start order monitoring task."""
        if self.is_running:
            return
        
        self.is_running = True
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())
        
        logger.info("Order monitoring started")
    
    async def stop_monitoring(self):
        """Stop order monitoring task."""
        self.is_running = False
        
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Order monitoring stopped")
    
    async def _monitoring_loop(self):
        """Periodic monitoring loop for order expiration."""
        while self.is_running:
            try:
                await asyncio.sleep(10)  # Check every 10 seconds
                await self._check_expired_orders()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in order monitoring loop: {e}")
    
    async def _check_expired_orders(self):
        """Check and expire old orders."""
        now = datetime.now()
        
        for order in self.get_active_orders():
            # Check limit order expiration
            if order.order_type == OrderType.LIMIT and order.submitted_at:
                age = (now - order.submitted_at).total_seconds()
                if age > self.cancel_after_seconds:
                    logger.warning(f"Expiring limit order {order.order_id} (age: {age:.0f}s)")
                    await self.mark_expired(order.order_id)
            
            # Check max order age
            age = (now - order.created_at).total_seconds()
            if age > self.max_order_age_seconds:
                logger.warning(f"Expiring stale order {order.order_id} (age: {age:.0f}s)")
                await self.mark_expired(order.order_id)
    
    def register_callback(
        self,
        callback_type: str,
        callback: Callable
    ):
        """
        Register a callback.
        
        Args:
            callback_type: 'fill' or 'status_change'
            callback: Async callback function
        """
        if callback_type == "fill":
            self.on_fill_callbacks.append(callback)
        elif callback_type == "status_change":
            self.on_status_change_callbacks.append(callback)
    
    async def _trigger_fill_callbacks(self, order: Order, fill: Fill):
        """Trigger fill callbacks."""
        for callback in self.on_fill_callbacks:
            try:
                await callback(order, fill)
            except Exception as e:
                logger.error(f"Error in fill callback: {e}")
    
    async def _trigger_status_change_callbacks(self, order: Order):
        """Trigger status change callbacks."""
        for callback in self.on_status_change_callbacks:
            try:
                await callback(order)
            except Exception as e:
                logger.error(f"Error in status change callback: {e}")
    
    def get_execution_metrics(self) -> Dict:
        """
        Get execution metrics.
        
        Returns:
            Dictionary with execution metrics
        """
        filled_orders = [o for o in self.orders.values() if o.status == OrderStatus.FILLED]
        
        fill_rate = len(filled_orders) / self.total_orders if self.total_orders > 0 else 0
        
        avg_slippage = sum(o.slippage_pips for o in filled_orders) / len(filled_orders) if filled_orders else 0
        
        total_commission = sum(o.commission_paid for o in filled_orders)
        
        return {
            "total_orders": self.total_orders,
            "active_orders": len(self.get_active_orders()),
            "filled_orders": len(filled_orders),
            "rejected_orders": self.total_rejections,
            "fill_rate": round(fill_rate, 4),
            "avg_slippage_pips": round(avg_slippage, 2),
            "total_commission": round(total_commission, 2)
        }
    
    def export_orders_to_csv(self, output_file: str):
        """
        Export order history to CSV.
        
        Args:
            output_file: Output CSV file path
        """
        orders_data = []
        
        for order in self.orders.values():
            orders_data.append({
                "order_id": order.order_id,
                "broker_order_id": order.broker_order_id,
                "broker": order.broker,
                "pair": order.pair,
                "side": order.side,
                "order_type": order.order_type.value,
                "size": order.size,
                "price": order.price,
                "status": order.status.value,
                "filled_size": order.filled_size,
                "avg_fill_price": order.avg_fill_price,
                "commission_paid": order.commission_paid,
                "slippage_pips": order.slippage_pips,
                "created_at": order.created_at.isoformat(),
                "submitted_at": order.submitted_at.isoformat() if order.submitted_at else "",
                "completed_at": order.completed_at.isoformat() if order.completed_at else "",
                "reject_reason": order.reject_reason,
                "cancel_reason": order.cancel_reason
            })
        
        df = pd.DataFrame(orders_data)
        df.to_csv(output_file, index=False)
        
        logger.info(f"Exported {len(orders_data)} orders to {output_file}")
