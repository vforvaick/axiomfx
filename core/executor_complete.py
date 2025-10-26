"""
Complete Order Execution Engine with Full Integration.

This file provides a fully integrated executor that ties together:
- Connection Manager
- Order Manager
- Trade Logger
- Execution Safety
- Paper Trading
- Execution Algorithms
- Execution Monitor
"""

import asyncio
import time
from datetime import datetime
from typing import Dict, List, Optional
from loguru import logger
import yaml

# Import all components
from core.connection_manager import ConnectionManager
from core.order_manager import OrderManager, Order as OrderManagerOrder, OrderType, OrderStatus
from core.trade_logger import TradeLogger
from core.execution_safety import ExecutionSafety, SafetyStatus
from core.paper_trading import PaperTrading
from core.execution_algos import ExecutionAlgoManager
from core.execution_monitor import ExecutionMonitor
from core.risk_manager import RiskManager

try:
    from ib_insync import IB, Contract, Order as IBOrder, MarketOrder, LimitOrder, StopOrder
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False


# Re-export order classes for convenience
Order = OrderManagerOrder


class CompleteExecutor:
    """
    Complete execution engine with all features integrated.
    
    Features:
    - Multi-broker support (CCXT, Interactive Brokers)
    - Connection management with auto-reconnect
    - Order lifecycle management
    - Trade logging and audit trail
    - Multi-layer safety system
    - Paper trading mode
    - Execution algorithms (TWAP, VWAP, Iceberg, etc.)
    - Real-time monitoring
    - Risk management integration
    """
    
    def __init__(
        self,
        config: Dict,
        risk_manager: Optional[RiskManager] = None,
        paper_trading: bool = True,
        paper_balance: float = 100000.0
    ):
        """
        Initialize complete executor.
        
        Args:
            config: Full configuration dictionary
            risk_manager: Risk manager instance
            paper_trading: Use paper trading mode
            paper_balance: Initial paper trading balance
        """
        self.config = config
        self.is_paper_trading = paper_trading
        
        # Initialize all components
        logger.info("Initializing complete execution engine...")
        
        # Connection Manager
        self.connection_manager = ConnectionManager(config)
        
        # Trade Logger
        self.trade_logger = TradeLogger(config)
        
        # Order Manager
        self.order_manager = OrderManager(config, self.trade_logger)
        
        # Execution Safety
        self.safety = ExecutionSafety(config)
        
        # Paper Trading (if enabled)
        if paper_trading:
            self.paper_trading = PaperTrading(config, paper_balance)
        else:
            self.paper_trading = None
        
        # Execution Algorithms
        self.algo_manager = ExecutionAlgoManager(config)
        
        # Execution Monitor
        self.monitor = ExecutionMonitor(config)
        
        # Risk Manager
        self.risk_manager = risk_manager
        
        # State
        self.is_initialized = False
        self.is_running = False
        
        logger.info(f"Executor initialized (paper_trading={paper_trading})")
    
    async def initialize(self):
        """Initialize all components and connections."""
        if self.is_initialized:
            logger.warning("Executor already initialized")
            return
        
        logger.info("Initializing executor components...")
        
        # Initialize connections
        if not self.is_paper_trading:
            await self.connection_manager.initialize_connections()
        
        # Start monitoring tasks
        await self.order_manager.start_monitoring()
        await self.monitor.start_monitoring()
        
        self.is_initialized = True
        self.is_running = True
        
        logger.success("Executor fully initialized and ready")
    
    async def shutdown(self):
        """Shutdown executor and clean up resources."""
        logger.info("Shutting down executor...")
        
        self.is_running = False
        
        # Stop monitoring
        await self.order_manager.stop_monitoring()
        await self.monitor.stop_monitoring()
        
        # Disconnect from brokers
        if not self.is_paper_trading:
            await self.connection_manager.disconnect_all()
        
        logger.info("Executor shutdown complete")
    
    async def execute_order(
        self,
        pair: str,
        side: str,
        size: float,
        order_type: str = "market",
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        broker: Optional[str] = None,
        execution_algo: Optional[str] = None
    ) -> Order:
        """
        Execute a trading order with full safety checks.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            order_type: 'market', 'limit', 'stop'
            price: Limit price (for limit orders)
            stop_loss: Stop loss price
            take_profit: Take profit price
            broker: Specific broker (optional)
            execution_algo: Execution algorithm (optional)
            
        Returns:
            Order object with execution results
        """
        if not self.is_running:
            raise RuntimeError("Executor not running - call initialize() first")
        
        # Get market price for checks
        market_price = await self._get_market_price(pair, broker)
        
        # 1. Safety checks
        logger.debug(f"Running safety checks for {side} {size} {pair}")
        
        safety_check = self.safety.check_order(
            broker=broker or self._select_broker(pair),
            pair=pair,
            side=side,
            size=size,
            price=price or market_price,
            market_price=market_price,
            current_positions=self._get_current_positions(),
            account_balance=await self._get_account_balance(broker)
        )
        
        if not safety_check.passed:
            logger.error(f"Safety check failed: {safety_check.reason}")
            
            # Create rejected order
            order = self.order_manager.create_order(
                broker=broker or self._select_broker(pair),
                pair=pair,
                side=side,
                order_type=OrderType[order_type.upper()],
                size=size,
                price=price,
                stop_loss=stop_loss,
                take_profit=take_profit
            )
            
            await self.order_manager.mark_rejected(order.order_id, safety_check.reason)
            
            return order
        
        # Log safety warnings
        for warning in safety_check.warnings:
            logger.warning(f"Safety warning: {warning}")
        
        # 2. Risk management checks
        if self.risk_manager:
            logger.debug("Running risk management checks")
            
            risk_check = self.risk_manager.check_trade(
                pair=pair,
                entry_price=price or market_price,
                stop_loss=stop_loss or market_price * 0.98,  # Default 2% SL
                signal_type=side,
                account_balance=await self._get_account_balance(broker),
                current_positions=self._get_current_positions()
            )
            
            if not risk_check.approved:
                logger.error(f"Risk check failed: {risk_check.reason}")
                
                self.trade_logger.log_risk_check_failed(
                    broker=broker or self._select_broker(pair),
                    pair=pair,
                    reason=risk_check.reason
                )
                
                # Create rejected order
                order = self.order_manager.create_order(
                    broker=broker or self._select_broker(pair),
                    pair=pair,
                    side=side,
                    order_type=OrderType[order_type.upper()],
                    size=size,
                    price=price,
                    stop_loss=stop_loss,
                    take_profit=take_profit
                )
                
                await self.order_manager.mark_rejected(order.order_id, risk_check.reason)
                
                return order
            
            # Use risk manager's position size
            size = risk_check.position_size
            logger.info(f"Risk manager approved size: {size}")
        
        # 3. Create order
        selected_broker = broker or self._select_broker(pair)
        
        order = self.order_manager.create_order(
            broker=selected_broker,
            pair=pair,
            side=side,
            order_type=OrderType[order_type.upper()],
            size=size,
            price=price,
            stop_loss=stop_loss,
            take_profit=take_profit
        )
        
        logger.info(f"Created order {order.order_id}: {side} {size} {pair}")
        
        # 4. Record submission for monitoring
        self.monitor.record_order_submission(
            order_id=order.order_id,
            broker=selected_broker,
            pair=pair,
            side=side,
            size=size
        )
        
        # 5. Execute order
        if execution_algo:
            # Use execution algorithm
            logger.info(f"Using execution algorithm: {execution_algo}")
            result = await self.algo_manager.execute(
                algo_name=execution_algo,
                pair=pair,
                side=side,
                size=size,
                executor=self
            )
            
            # Update order with results
            if result.success:
                await self.order_manager.add_fill(
                    order_id=order.order_id,
                    fill_size=result.total_filled,
                    fill_price=result.avg_fill_price
                )
        else:
            # Direct execution
            await self.order_manager.submit_order(order.order_id)
            
            try:
                if self.is_paper_trading:
                    # Paper trading execution
                    result = await self.paper_trading.execute_order(
                        pair=pair,
                        side=side,
                        order_type=order_type,
                        size=size,
                        price=price,
                        stop_loss=stop_loss,
                        take_profit=take_profit
                    )
                else:
                    # Live execution
                    result = await self._execute_live_order(
                        order=order,
                        broker=selected_broker
                    )
                
                # Process result
                if result["status"] == "filled":
                    await self.order_manager.add_fill(
                        order_id=order.order_id,
                        fill_size=result.get("filled_size", size),
                        fill_price=result["price"],
                        commission=result.get("commission", 0.0)
                    )
                    
                    # Record fill in monitor
                    self.monitor.record_order_fill(
                        order_id=order.order_id,
                        broker=selected_broker,
                        pair=pair,
                        fill_price=result["price"],
                        slippage_pips=result.get("slippage_pips", 0.0),
                        commission=result.get("commission", 0.0)
                    )
                    
                elif result["status"] == "rejected":
                    await self.order_manager.mark_rejected(
                        order_id=order.order_id,
                        reason=result.get("reason", "Unknown")
                    )
                    
                    # Record rejection in monitor
                    self.monitor.record_order_rejection(
                        order_id=order.order_id,
                        broker=selected_broker,
                        pair=pair,
                        reason=result.get("reason", "Unknown")
                    )
                    
            except Exception as e:
                logger.error(f"Order execution failed: {e}")
                await self.order_manager.mark_rejected(order.order_id, str(e))
                
                self.trade_logger.log_error(
                    broker=selected_broker,
                    error_message=str(e),
                    pair=pair,
                    order_id=order.order_id
                )
        
        return order
    
    async def _execute_live_order(
        self,
        order: Order,
        broker: str
    ) -> Dict:
        """
        Execute order on live broker.
        
        Args:
            order: Order object
            broker: Broker name
            
        Returns:
            Execution result dictionary
        """
        connection = self.connection_manager.get_connection(broker)
        
        if not connection:
            return {
                "status": "rejected",
                "reason": f"Broker {broker} not connected"
            }
        
        start_time = time.time()
        
        try:
            # CCXT execution
            if hasattr(connection, 'create_order'):
                result = await connection.create_order(
                    symbol=order.pair,
                    type=order.order_type.value,
                    side=order.side,
                    amount=order.size,
                    price=order.price
                )
                
                # Update with broker order ID
                await self.order_manager.update_broker_order_id(
                    order.order_id,
                    result.get('id', '')
                )
                
                return {
                    "status": "filled",
                    "price": result.get('average', result.get('price', 0)),
                    "filled_size": result.get('filled', order.size),
                    "commission": result.get('fee', {}).get('cost', 0),
                    "latency_ms": (time.time() - start_time) * 1000
                }
            
            # Interactive Brokers execution
            elif IB_AVAILABLE and isinstance(connection, IB):
                contract = Contract()
                contract.symbol = order.pair.split('/')[0]
                contract.secType = 'CASH'
                contract.exchange = 'IDEALPRO'
                contract.currency = order.pair.split('/')[1]
                
                if order.order_type == OrderType.MARKET:
                    ib_order = MarketOrder(order.side.upper(), order.size)
                elif order.order_type == OrderType.LIMIT:
                    ib_order = LimitOrder(order.side.upper(), order.size, order.price)
                else:
                    return {
                        "status": "rejected",
                        "reason": f"Order type {order.order_type} not supported for IB"
                    }
                
                trade = connection.placeOrder(contract, ib_order)
                
                # Wait for fill (with timeout)
                timeout = 30
                elapsed = 0
                while not trade.isDone() and elapsed < timeout:
                    await asyncio.sleep(0.1)
                    elapsed += 0.1
                
                if trade.isDone() and trade.orderStatus.status == 'Filled':
                    return {
                        "status": "filled",
                        "price": trade.orderStatus.avgFillPrice,
                        "filled_size": trade.orderStatus.filled,
                        "commission": trade.orderStatus.commission or 0,
                        "latency_ms": (time.time() - start_time) * 1000
                    }
                else:
                    return {
                        "status": "rejected",
                        "reason": f"Order timeout or failed: {trade.orderStatus.status}"
                    }
            
            else:
                return {
                    "status": "rejected",
                    "reason": "Unknown connection type"
                }
                
        except Exception as e:
            logger.error(f"Live order execution error: {e}")
            return {
                "status": "rejected",
                "reason": str(e)
            }
    
    async def _get_market_price(
        self,
        pair: str,
        broker: Optional[str] = None
    ) -> float:
        """Get current market price for a pair."""
        if self.is_paper_trading:
            market_data = self.paper_trading.get_market_data(pair)
            if market_data:
                return market_data.mid
            return 1.0  # Fallback
        
        # Get from live broker
        selected_broker = broker or self._select_broker(pair)
        connection = self.connection_manager.get_connection(selected_broker)
        
        if connection and hasattr(connection, 'fetch_ticker'):
            try:
                ticker = await connection.fetch_ticker(pair)
                return ticker.get('last', ticker.get('close', 1.0))
            except Exception as e:
                logger.error(f"Failed to get market price: {e}")
                return 1.0
        
        return 1.0
    
    async def _get_account_balance(self, broker: Optional[str] = None) -> float:
        """Get account balance."""
        if self.is_paper_trading:
            balance = self.paper_trading.get_account_balance()
            return balance["balance"]
        
        # Get from live broker
        selected_broker = broker or self._select_broker("")
        connection = self.connection_manager.get_connection(selected_broker)
        
        if connection and hasattr(connection, 'fetch_balance'):
            try:
                balance = await connection.fetch_balance()
                return balance.get('total', {}).get('USD', 100000)
            except Exception as e:
                logger.error(f"Failed to get balance: {e}")
                return 100000
        
        return 100000
    
    def _get_current_positions(self) -> Dict:
        """Get current positions."""
        if self.is_paper_trading:
            return self.paper_trading.get_positions()
        
        # Get from order manager
        positions = {}
        for order in self.order_manager.orders.values():
            if order.status == OrderStatus.FILLED:
                if order.pair not in positions:
                    positions[order.pair] = {"size": 0.0, "avg_price": 0.0}
                
                if order.side == "buy":
                    positions[order.pair]["size"] += order.filled_size
                else:
                    positions[order.pair]["size"] -= order.filled_size
        
        return positions
    
    def _select_broker(self, pair: str) -> str:
        """Select broker for execution."""
        broker_selection = self.config.get("broker_selection", {})
        primary = broker_selection.get("primary", "paper_broker")
        
        # Check pair-specific routing
        routing_rules = broker_selection.get("routing_rules", {})
        pair_routing = routing_rules.get("pair_routing", {})
        
        if pair in pair_routing:
            return pair_routing[pair]
        
        return primary
    
    # Convenience methods
    
    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an order."""
        order = self.order_manager.get_order(order_id)
        if not order:
            return False
        
        await self.order_manager.mark_cancelled(order_id, "User cancelled")
        
        self.monitor.record_order_cancellation(
            order_id=order_id,
            broker=order.broker,
            reason="User cancelled"
        )
        
        return True
    
    async def close_position(self, pair: str) -> Optional[Order]:
        """Close a position."""
        positions = self._get_current_positions()
        
        if pair not in positions or positions[pair]["size"] == 0:
            logger.warning(f"No open position for {pair}")
            return None
        
        position_size = positions[pair]["size"]
        side = "sell" if position_size > 0 else "buy"
        size = abs(position_size)
        
        return await self.execute_order(
            pair=pair,
            side=side,
            size=size,
            order_type="market"
        )
    
    async def close_all_positions(self):
        """Close all open positions."""
        positions = self._get_current_positions()
        
        for pair in positions.keys():
            if positions[pair]["size"] != 0:
                await self.close_position(pair)
    
    def activate_kill_switch(self, reason: str):
        """Activate kill switch - stop all trading."""
        self.safety.activate_kill_switch(reason)
        logger.critical(f"KILL SWITCH ACTIVATED: {reason}")
    
    def deactivate_kill_switch(self):
        """Deactivate kill switch."""
        self.safety.deactivate_kill_switch()
    
    def get_status(self) -> Dict:
        """Get executor status."""
        return {
            "running": self.is_running,
            "paper_trading": self.is_paper_trading,
            "safety_status": self.safety.get_status(),
            "connection_status": self.connection_manager.get_status_summary() if not self.is_paper_trading else {},
            "execution_metrics": self.monitor.get_summary(),
            "order_metrics": self.order_manager.get_execution_metrics()
        }
