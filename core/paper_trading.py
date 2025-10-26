"""
Paper Trading Simulator.

Handles:
- Simulated order execution
- Realistic fill simulation
- Slippage modeling
- Spread modeling
- Reject simulation
- Paper/live switching
- Performance comparison
"""

import asyncio
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from loguru import logger
import numpy as np


@dataclass
class PaperAccount:
    """Paper trading account."""
    initial_balance: float
    balance: float
    equity: float
    margin_used: float = 0.0
    positions: Dict = field(default_factory=dict)
    closed_trades: List = field(default_factory=list)
    
    def __post_init__(self):
        if self.equity == 0:
            self.equity = self.balance


@dataclass
class MarketData:
    """Market data for simulation."""
    pair: str
    bid: float
    ask: float
    last: float
    volume: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    
    @property
    def mid(self) -> float:
        """Mid price."""
        return (self.bid + self.ask) / 2
    
    @property
    def spread(self) -> float:
        """Spread in price units."""
        return self.ask - self.bid
    
    @property
    def spread_pct(self) -> float:
        """Spread as percentage."""
        return self.spread / self.mid if self.mid > 0 else 0


class PaperTrading:
    """
    Paper trading simulator with realistic execution.
    
    Features:
    - Simulated fills with latency
    - Slippage modeling
    - Spread costs
    - Partial fills
    - Rejection simulation
    - Market impact modeling
    - Commission simulation
    """
    
    def __init__(self, config: Dict, initial_balance: float = 100000.0):
        """
        Initialize paper trading simulator.
        
        Args:
            config: Trading configuration
            initial_balance: Starting balance
        """
        self.config = config
        self.account = PaperAccount(
            initial_balance=initial_balance,
            balance=initial_balance,
            equity=initial_balance
        )
        
        # Simulation parameters
        self.slippage_model = "normal"  # 'normal', 'fixed', 'variable'
        self.base_slippage_pips = 0.5
        self.slippage_std_pips = 0.3
        
        # Spread parameters
        self.base_spread_pips = {
            "EUR/USD": 0.8,
            "GBP/USD": 1.2,
            "USD/JPY": 0.9,
            "AUD/USD": 1.0,
            "USD/CHF": 1.1,
            "NZD/USD": 1.5,
            "USD/CAD": 1.3
        }
        self.default_spread_pips = 1.5
        
        # Fill simulation
        self.fill_probability = 0.98  # 98% fill rate
        self.partial_fill_probability = 0.05  # 5% partial fills
        self.fill_latency_ms = (10, 50)  # Min/max fill latency
        
        # Rejection simulation
        self.rejection_reasons = [
            "Insufficient margin",
            "Market closed",
            "Invalid price",
            "Size too large",
            "Connection error"
        ]
        self.rejection_probability = 0.02  # 2% rejection rate
        
        # Commission
        self.commission_per_lot = 5.0  # $5 per lot
        self.lot_size = 100000  # Standard lot size
        
        # Market data cache
        self.market_data: Dict[str, MarketData] = {}
        
        # Tracking
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        
        logger.info(f"Paper trading initialized with ${initial_balance:,.2f}")
    
    def set_market_data(
        self,
        pair: str,
        bid: float,
        ask: float,
        last: Optional[float] = None,
        volume: float = 0.0
    ):
        """
        Update market data for a pair.
        
        Args:
            pair: Trading pair
            bid: Bid price
            ask: Ask price
            last: Last price
            volume: Volume
        """
        self.market_data[pair] = MarketData(
            pair=pair,
            bid=bid,
            ask=ask,
            last=last or (bid + ask) / 2,
            volume=volume
        )
    
    def get_market_data(self, pair: str) -> Optional[MarketData]:
        """
        Get market data for a pair.
        
        Args:
            pair: Trading pair
            
        Returns:
            MarketData object or None
        """
        return self.market_data.get(pair)
    
    def _generate_spread(self, pair: str) -> float:
        """
        Generate realistic spread for a pair.
        
        Args:
            pair: Trading pair
            
        Returns:
            Spread in pips
        """
        base_spread = self.base_spread_pips.get(pair, self.default_spread_pips)
        
        # Add some randomness (volatility increases spread)
        spread_variation = random.gauss(0, base_spread * 0.2)
        
        return max(0.1, base_spread + spread_variation)
    
    def _calculate_slippage(
        self,
        pair: str,
        side: str,
        size: float,
        order_type: str
    ) -> float:
        """
        Calculate slippage for an order.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
            order_type: Order type
            
        Returns:
            Slippage in pips
        """
        if order_type == "limit":
            # Limit orders typically have no slippage (filled at limit or better)
            return 0.0
        
        # Market orders have slippage
        if self.slippage_model == "fixed":
            slippage = self.base_slippage_pips
        elif self.slippage_model == "normal":
            slippage = random.gauss(self.base_slippage_pips, self.slippage_std_pips)
            slippage = max(0, slippage)  # No negative slippage
        elif self.slippage_model == "variable":
            # Slippage increases with order size
            base_slippage = self.base_slippage_pips
            size_factor = 1 + (size / self.lot_size) * 0.1  # 10% increase per lot
            slippage = base_slippage * size_factor
            slippage += random.gauss(0, self.slippage_std_pips)
            slippage = max(0, slippage)
        else:
            slippage = self.base_slippage_pips
        
        # Slippage is always unfavorable
        return slippage
    
    def _calculate_commission(self, size: float) -> float:
        """
        Calculate commission for a trade.
        
        Args:
            size: Trade size
            
        Returns:
            Commission in USD
        """
        lots = size / self.lot_size
        return lots * self.commission_per_lot
    
    def _should_reject(self) -> Tuple[bool, str]:
        """
        Simulate order rejection.
        
        Returns:
            Tuple of (should_reject, reason)
        """
        if random.random() < self.rejection_probability:
            reason = random.choice(self.rejection_reasons)
            return True, reason
        
        return False, ""
    
    def _should_partial_fill(self) -> bool:
        """
        Simulate partial fill.
        
        Returns:
            True if order should be partially filled
        """
        return random.random() < self.partial_fill_probability
    
    async def execute_order(
        self,
        pair: str,
        side: str,
        order_type: str,
        size: float,
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None
    ) -> Dict:
        """
        Execute a paper trade.
        
        Args:
            pair: Trading pair
            side: 'buy' or 'sell'
            order_type: 'market' or 'limit'
            size: Order size
            price: Limit price (for limit orders)
            stop_loss: Stop loss price
            take_profit: Take profit price
            
        Returns:
            Execution result dictionary
        """
        # Get market data
        market_data = self.get_market_data(pair)
        if not market_data:
            return {
                "status": "rejected",
                "reason": f"No market data for {pair}"
            }
        
        # Simulate latency
        latency_ms = random.uniform(*self.fill_latency_ms)
        await asyncio.sleep(latency_ms / 1000)
        
        # Check for rejection
        should_reject, reject_reason = self._should_reject()
        if should_reject:
            logger.warning(f"Paper order rejected: {reject_reason}")
            return {
                "status": "rejected",
                "reason": reject_reason
            }
        
        # Calculate execution price
        pip_size = 0.0001  # TODO: Get from pair config
        
        if order_type == "market":
            # Market order - execute at bid/ask with slippage
            if side == "buy":
                base_price = market_data.ask
            else:
                base_price = market_data.bid
            
            # Add slippage
            slippage_pips = self._calculate_slippage(pair, side, size, order_type)
            slippage_price = slippage_pips * pip_size
            
            if side == "buy":
                fill_price = base_price + slippage_price
            else:
                fill_price = base_price - slippage_price
            
        else:  # limit order
            if price is None:
                return {
                    "status": "rejected",
                    "reason": "Limit order requires price"
                }
            
            # For paper trading, assume limit orders fill immediately at limit price
            fill_price = price
            slippage_pips = 0.0
        
        # Check for partial fill
        if self._should_partial_fill():
            fill_size = size * random.uniform(0.5, 0.9)
            logger.info(f"Paper order partially filled: {fill_size}/{size}")
        else:
            fill_size = size
        
        # Calculate commission
        commission = self._calculate_commission(fill_size)
        
        # Update account
        self._update_account(pair, side, fill_size, fill_price, stop_loss, take_profit)
        
        # Deduct commission
        self.account.balance -= commission
        
        self.total_trades += 1
        
        logger.info(
            f"Paper trade executed: {side} {fill_size} {pair} @ {fill_price:.5f} "
            f"(slippage: {slippage_pips:.2f} pips, commission: ${commission:.2f})"
        )
        
        return {
            "status": "filled",
            "pair": pair,
            "side": side,
            "size": fill_size,
            "filled_size": fill_size,
            "price": fill_price,
            "slippage_pips": slippage_pips,
            "commission": commission,
            "latency_ms": latency_ms
        }
    
    def _update_account(
        self,
        pair: str,
        side: str,
        size: float,
        price: float,
        stop_loss: Optional[float],
        take_profit: Optional[float]
    ):
        """Update account positions."""
        if pair not in self.account.positions:
            self.account.positions[pair] = {
                "size": 0.0,
                "avg_price": 0.0,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "unrealized_pnl": 0.0
            }
        
        position = self.account.positions[pair]
        
        if side == "buy":
            # Add to position
            new_size = position["size"] + size
            if new_size > 0:
                position["avg_price"] = (
                    (position["avg_price"] * position["size"] + price * size) / new_size
                )
            position["size"] = new_size
        else:  # sell
            # Reduce/close position or open short
            if position["size"] > 0:
                # Closing long position
                closed_size = min(size, position["size"])
                pnl = (price - position["avg_price"]) * closed_size
                
                self.account.balance += pnl
                self.account.closed_trades.append({
                    "pair": pair,
                    "side": "long",
                    "size": closed_size,
                    "entry_price": position["avg_price"],
                    "exit_price": price,
                    "pnl": pnl,
                    "timestamp": datetime.now()
                })
                
                if pnl > 0:
                    self.winning_trades += 1
                else:
                    self.losing_trades += 1
                
                position["size"] -= closed_size
                
                # If still have size left, open short
                if size > closed_size:
                    position["size"] = -(size - closed_size)
                    position["avg_price"] = price
            else:
                # Opening/adding to short position
                new_size = position["size"] - size
                if new_size < 0:
                    position["avg_price"] = (
                        (position["avg_price"] * abs(position["size"]) + price * size) /
                        abs(new_size)
                    )
                position["size"] = new_size
        
        # Update stop loss and take profit
        if stop_loss:
            position["stop_loss"] = stop_loss
        if take_profit:
            position["take_profit"] = take_profit
    
    def update_positions(self):
        """Update unrealized P&L for all positions."""
        total_unrealized_pnl = 0.0
        
        for pair, position in self.account.positions.items():
            if position["size"] == 0:
                continue
            
            market_data = self.get_market_data(pair)
            if not market_data:
                continue
            
            # Use bid for long, ask for short
            if position["size"] > 0:
                current_price = market_data.bid
            else:
                current_price = market_data.ask
            
            # Calculate unrealized P&L
            if position["size"] > 0:
                unrealized_pnl = (current_price - position["avg_price"]) * position["size"]
            else:
                unrealized_pnl = (position["avg_price"] - current_price) * abs(position["size"])
            
            position["unrealized_pnl"] = unrealized_pnl
            total_unrealized_pnl += unrealized_pnl
        
        # Update equity
        self.account.equity = self.account.balance + total_unrealized_pnl
    
    def close_position(self, pair: str) -> Optional[Dict]:
        """
        Close a position.
        
        Args:
            pair: Trading pair
            
        Returns:
            Trade result dictionary or None
        """
        if pair not in self.account.positions:
            return None
        
        position = self.account.positions[pair]
        
        if position["size"] == 0:
            return None
        
        market_data = self.get_market_data(pair)
        if not market_data:
            logger.error(f"Cannot close position - no market data for {pair}")
            return None
        
        # Determine side and price
        if position["size"] > 0:
            side = "sell"
            close_price = market_data.bid
        else:
            side = "buy"
            close_price = market_data.ask
        
        size = abs(position["size"])
        
        # Calculate P&L
        if position["size"] > 0:
            pnl = (close_price - position["avg_price"]) * size
        else:
            pnl = (position["avg_price"] - close_price) * size
        
        # Calculate commission
        commission = self._calculate_commission(size)
        pnl -= commission
        
        # Update balance
        self.account.balance += pnl
        
        # Record trade
        trade = {
            "pair": pair,
            "side": "long" if position["size"] > 0 else "short",
            "size": size,
            "entry_price": position["avg_price"],
            "exit_price": close_price,
            "pnl": pnl,
            "commission": commission,
            "timestamp": datetime.now()
        }
        
        self.account.closed_trades.append(trade)
        
        if pnl > 0:
            self.winning_trades += 1
        else:
            self.losing_trades += 1
        
        # Clear position
        position["size"] = 0.0
        position["avg_price"] = 0.0
        position["unrealized_pnl"] = 0.0
        
        logger.info(f"Closed position: {pair} | P&L: ${pnl:.2f}")
        
        return trade
    
    def close_all_positions(self) -> List[Dict]:
        """
        Close all open positions.
        
        Returns:
            List of trade results
        """
        trades = []
        
        for pair in list(self.account.positions.keys()):
            trade = self.close_position(pair)
            if trade:
                trades.append(trade)
        
        return trades
    
    def get_account_balance(self) -> Dict:
        """
        Get account balance and equity.
        
        Returns:
            Dictionary with balance information
        """
        self.update_positions()
        
        return {
            "balance": self.account.balance,
            "equity": self.account.equity,
            "margin_used": self.account.margin_used,
            "available": self.account.balance - self.account.margin_used,
            "unrealized_pnl": self.account.equity - self.account.balance
        }
    
    def get_positions(self) -> Dict:
        """
        Get all open positions.
        
        Returns:
            Dictionary of positions
        """
        self.update_positions()
        
        return {
            pair: pos for pair, pos in self.account.positions.items()
            if pos["size"] != 0
        }
    
    def get_performance_stats(self) -> Dict:
        """
        Get performance statistics.
        
        Returns:
            Dictionary with performance stats
        """
        total_pnl = sum(trade["pnl"] for trade in self.account.closed_trades)
        
        win_rate = (
            self.winning_trades / (self.winning_trades + self.losing_trades)
            if (self.winning_trades + self.losing_trades) > 0
            else 0
        )
        
        winning_pnl = sum(
            trade["pnl"] for trade in self.account.closed_trades
            if trade["pnl"] > 0
        )
        losing_pnl = sum(
            trade["pnl"] for trade in self.account.closed_trades
            if trade["pnl"] < 0
        )
        
        avg_win = (
            winning_pnl / self.winning_trades
            if self.winning_trades > 0
            else 0
        )
        avg_loss = (
            losing_pnl / self.losing_trades
            if self.losing_trades > 0
            else 0
        )
        
        profit_factor = (
            abs(winning_pnl / losing_pnl)
            if losing_pnl < 0
            else float('inf')
        )
        
        return {
            "initial_balance": self.account.initial_balance,
            "current_balance": self.account.balance,
            "current_equity": self.account.equity,
            "total_pnl": round(total_pnl, 2),
            "total_return_pct": round((total_pnl / self.account.initial_balance) * 100, 2),
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "win_rate": round(win_rate, 4),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "profit_factor": round(profit_factor, 2) if profit_factor != float('inf') else None,
            "open_positions": len(self.get_positions())
        }
    
    def reset(self, initial_balance: Optional[float] = None):
        """
        Reset paper trading account.
        
        Args:
            initial_balance: New initial balance (optional)
        """
        if initial_balance is None:
            initial_balance = self.account.initial_balance
        
        self.account = PaperAccount(
            initial_balance=initial_balance,
            balance=initial_balance,
            equity=initial_balance
        )
        
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        
        logger.info(f"Paper trading reset with ${initial_balance:,.2f}")
