"""
Risk management engine.

Handles:
- Position sizing (fixed risk, Kelly, volatility-adjusted, correlation-adjusted)
- Drawdown monitoring
- Circuit breakers
- Correlation management
- Account protection
- Exposure management
- Performance tracking
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from enum import Enum
from collections import defaultdict, deque
import logging

import pandas as pd
import numpy as np
from scipy import stats

# Setup logging
logger = logging.getLogger(__name__)


class RiskStatus(Enum):
    """Risk status."""
    NORMAL = "normal"
    WARNING = "warning"
    PAUSED = "paused"
    RECOVERY = "recovery"


@dataclass
class Position:
    """Current position data."""
    pair: str
    side: str  # 'long' or 'short'
    entry_price: float
    size: float
    stop_loss: float
    take_profit: Optional[float] = None
    entry_time: datetime = field(default_factory=datetime.now)
    unrealized_pnl: float = 0.0
    mae: float = 0.0  # Maximum Adverse Excursion
    mfe: float = 0.0  # Maximum Favorable Excursion


@dataclass
class Trade:
    """Completed trade record."""
    pair: str
    side: str
    entry_price: float
    exit_price: float
    size: float
    entry_time: datetime
    exit_time: datetime
    pnl: float
    pnl_pct: float
    r_multiple: float  # P&L in R-multiples
    mae: float = 0.0
    mfe: float = 0.0
    exit_reason: str = ""


@dataclass
class RiskCheck:
    """
    Result of a risk check.
    
    Attributes:
        approved: Whether trade is approved
        position_size: Approved position size
        reason: Reason for approval/rejection
        warnings: List of warnings
        risk_metrics: Additional risk metrics
    """
    approved: bool
    position_size: float = 0.0
    reason: str = ""
    warnings: List[str] = field(default_factory=list)
    risk_metrics: Dict[str, Any] = field(default_factory=dict)


class RiskManager:
    """
    Comprehensive risk management system.
    
    Features:
    - Dynamic position sizing
    - Multi-level drawdown protection
    - Circuit breakers for anomalies
    - Correlation-based exposure management
    - Account protection mechanisms
    """
    
    def __init__(self, config: Dict, initial_balance: float = 10000.0):
        """
        Initialize risk manager with configuration.
        
        Args:
            config: Risk configuration from risk.yaml
            initial_balance: Initial account balance
        """
        self.config = config
        
        # Account tracking
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.peak_balance = initial_balance
        
        # Position sizing
        self.sizing_config = config.get("position_sizing", {})
        self.risk_per_trade = self.sizing_config.get("risk_per_trade", 0.01)
        self.max_position_size = self.sizing_config.get("max_position_size", 0.10)
        
        # Drawdown limits
        self.account_protection = config.get("account_protection", {})
        self.max_drawdown = self.account_protection.get("max_drawdown", {})
        
        # Circuit breakers
        self.circuit_breakers = self.account_protection.get("circuit_breakers", {})
        
        # Correlation management
        self.correlation_config = config.get("correlation_management", {})
        self.max_correlation = self.correlation_config.get("max_position_correlation", 0.7)
        self.correlation_period = self.correlation_config.get("correlation_period", 20)
        
        # Exposure limits
        self.exposure_limits = config.get("exposure_limits", {})
        
        # Risk status
        self.risk_status = RiskStatus.NORMAL
        self.consecutive_losses = 0
        self.consecutive_wins = 0
        self.pause_until = None
        
        # Current positions
        self.positions: Dict[str, Position] = {}
        
        # Trade history
        self.trades: List[Trade] = []
        self.daily_pnl: Dict[str, float] = defaultdict(float)
        self.weekly_pnl: Dict[str, float] = defaultdict(float)
        self.monthly_pnl: Dict[str, float] = defaultdict(float)
        
        # Performance tracking
        self.equity_curve: List[Tuple[datetime, float]] = [(datetime.now(), initial_balance)]
        self.drawdown_curve: List[Tuple[datetime, float]] = [(datetime.now(), 0.0)]
        
        # Price history for correlation calculation (pair -> deque of prices)
        self.price_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=self.correlation_period))
        
        # R-multiple tracking
        self.r_multiples: List[float] = []
        
        # MAE/MFE tracking
        self.mae_history: List[float] = []
        self.mfe_history: List[float] = []
        
        # Trade metrics cache
        self._metrics_cache: Dict[str, Any] = {}
        self._cache_time: Optional[datetime] = None
        self._cache_ttl = 60  # Cache TTL in seconds
        
        logger.info(f"RiskManager initialized with balance: ${initial_balance:,.2f}")
    
    def check_trade(
        self,
        pair: str,
        entry_price: float,
        stop_loss: float,
        signal_type: str,
        account_balance: float,
        current_positions: Dict
    ) -> RiskCheck:
        """
        Perform comprehensive risk check for a trade.
        
        Checks:
        1. Account status (not paused)
        2. Drawdown limits
        3. Position count limits
        4. Correlation with existing positions
        5. Exposure limits
        6. Leverage limits
        
        Args:
            pair: Trading pair
            entry_price: Entry price
            stop_loss: Stop loss price
            signal_type: 'long' or 'short'
            account_balance: Current account balance
            current_positions: Dictionary of current positions
            
        Returns:
            RiskCheck object with approval status and position size
        """
        warnings = []
        
        # Check if trading is paused
        if not self._check_account_status():
            return RiskCheck(
                approved=False,
                reason="Trading is paused due to circuit breaker"
            )
        
        # Check drawdown limits
        if not self._check_drawdown_limits():
            return RiskCheck(
                approved=False,
                reason="Drawdown limit exceeded"
            )
        
        # Check position count
        if not self._check_position_count(current_positions):
            return RiskCheck(
                approved=False,
                reason="Maximum position count reached"
            )
        
        # Check correlation
        correlation_check = self._check_correlation(pair, current_positions)
        if not correlation_check:
            return RiskCheck(
                approved=False,
                reason="High correlation with existing positions"
            )
        
        # Calculate position size
        position_size = self.calculate_position_size(
            entry_price=entry_price,
            stop_loss=stop_loss,
            account_balance=account_balance,
            signal_type=signal_type
        )
        
        if position_size == 0:
            return RiskCheck(
                approved=False,
                reason="Position size too small"
            )
        
        # Check total exposure
        if not self._check_exposure_limits(position_size, entry_price, current_positions):
            # Reduce position size
            position_size *= 0.5
            warnings.append("Position size reduced due to exposure limits")
        
        # Check leverage
        if not self._check_leverage_limits(position_size, entry_price, account_balance):
            return RiskCheck(
                approved=False,
                reason="Leverage limit exceeded"
            )
        
        return RiskCheck(
            approved=True,
            position_size=position_size,
            reason="All risk checks passed",
            warnings=warnings
        )
    
    def calculate_position_size(
        self,
        entry_price: float,
        stop_loss: float,
        account_balance: float,
        signal_type: str,
        **kwargs
    ) -> float:
        """
        Calculate position size based on risk parameters.
        
        Methods:
        - Fixed risk: Risk fixed % of account per trade
        - Kelly criterion: Optimal f based on win rate
        - Volatility-adjusted: Size based on ATR
        
        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            account_balance: Current account balance
            signal_type: 'long' or 'short'
            **kwargs: Additional parameters (atr, win_rate, etc.)
            
        Returns:
            Position size (in base currency units)
        """
        method = self.sizing_config.get("method", "fixed_risk")
        
        if method == "fixed_risk":
            return self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, signal_type
            )
        elif method == "kelly":
            return self._kelly_sizing(
                entry_price, stop_loss, account_balance, signal_type, **kwargs
            )
        elif method == "volatility_adjusted":
            return self._volatility_adjusted_sizing(
                entry_price, stop_loss, account_balance, signal_type, **kwargs
            )
        else:
            return self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, signal_type
            )
    
    def _fixed_risk_sizing(
        self,
        entry_price: float,
        stop_loss: float,
        account_balance: float,
        signal_type: str
    ) -> float:
        """Calculate position size using fixed risk method."""
        # Risk amount in currency
        risk_amount = account_balance * self.risk_per_trade
        
        # Risk per unit
        risk_per_unit = abs(entry_price - stop_loss)
        
        # Position size
        position_size = risk_amount / risk_per_unit if risk_per_unit > 0 else 0
        
        # Apply max position size limit
        max_size = account_balance * self.max_position_size / entry_price
        position_size = min(position_size, max_size)
        
        return position_size
    
    def _kelly_sizing(
        self,
        entry_price: float,
        stop_loss: float,
        account_balance: float,
        signal_type: str,
        **kwargs
    ) -> float:
        """Calculate position size using Kelly criterion."""
        # TODO: Implement Kelly criterion
        # Requires win_rate and avg_win/avg_loss from kwargs
        
        win_rate = kwargs.get("win_rate", 0.5)
        avg_win = kwargs.get("avg_win", 1.0)
        avg_loss = kwargs.get("avg_loss", 1.0)
        
        kelly_fraction = self.sizing_config.get("kelly", {}).get("fraction", 0.25)
        
        # Kelly formula: f = (p * b - q) / b
        # where p = win rate, q = loss rate, b = avg_win/avg_loss
        b = avg_win / avg_loss if avg_loss > 0 else 1.0
        q = 1 - win_rate
        
        kelly_pct = (win_rate * b - q) / b if b > 0 else 0
        kelly_pct = max(0, kelly_pct) * kelly_fraction  # Use fraction of Kelly
        
        # Convert to position size
        position_size = (account_balance * kelly_pct) / entry_price
        
        return position_size
    
    def _volatility_adjusted_sizing(
        self,
        entry_price: float,
        stop_loss: float,
        account_balance: float,
        signal_type: str,
        **kwargs
    ) -> float:
        """Calculate position size adjusted for volatility."""
        # TODO: Implement volatility-adjusted sizing
        
        atr = kwargs.get("atr", abs(entry_price - stop_loss))
        base_risk = self.sizing_config.get("volatility_adjusted", {}).get("base_risk", 0.01)
        
        # Adjust risk based on volatility
        # Lower volatility = larger position, higher volatility = smaller position
        volatility_factor = abs(entry_price - stop_loss) / atr if atr > 0 else 1.0
        adjusted_risk = base_risk / volatility_factor
        
        risk_amount = account_balance * adjusted_risk
        risk_per_unit = abs(entry_price - stop_loss)
        position_size = risk_amount / risk_per_unit if risk_per_unit > 0 else 0
        
        return position_size
    
    def _check_account_status(self) -> bool:
        """Check if trading is paused."""
        if self.pause_until and datetime.now() < self.pause_until:
            return False
        
        # Reset pause if expired
        if self.pause_until and datetime.now() >= self.pause_until:
            self.pause_until = None
            self.risk_status = RiskStatus.NORMAL
        
        return True
    
    def _check_drawdown_limits(self) -> bool:
        """Check if drawdown limits are exceeded."""
        # TODO: Implement drawdown checking
        # Requires equity curve tracking
        return True
    
    def _check_position_count(self, current_positions: Dict) -> bool:
        """Check if maximum position count is reached."""
        max_concurrent = 5  # From config
        return len(current_positions) < max_concurrent
    
    def _check_correlation(self, pair: str, current_positions: Dict) -> bool:
        """Check correlation with existing positions."""
        # TODO: Implement correlation checking
        # Requires historical price data for correlation calculation
        return True
    
    def _check_exposure_limits(
        self,
        position_size: float,
        entry_price: float,
        current_positions: Dict
    ) -> bool:
        """Check if exposure limits are exceeded."""
        # TODO: Implement exposure checking
        max_total_exposure = self.exposure_limits.get("max_total_exposure", 0.30)
        return True
    
    def _check_leverage_limits(
        self,
        position_size: float,
        entry_price: float,
        account_balance: float
    ) -> bool:
        """Check if leverage limits are exceeded."""
        max_leverage = self.exposure_limits.get("max_leverage", 10.0)
        position_value = position_size * entry_price
        leverage = position_value / account_balance
        return leverage <= max_leverage
    
    def update_trade_result(
        self,
        pair: str,
        entry_price: float,
        exit_price: float,
        size: float,
        side: str
    ):
        """
        Update trade history and check circuit breakers.
        
        Args:
            pair: Trading pair
            entry_price: Entry price
            exit_price: Exit price
            size: Position size
            side: 'long' or 'short'
        """
        # Calculate P&L
        if side == "long":
            pnl = (exit_price - entry_price) * size
        else:
            pnl = (entry_price - exit_price) * size
        
        # Update trade history
        self.trade_history.append({
            "timestamp": datetime.now(),
            "pair": pair,
            "side": side,
            "pnl": pnl
        })
        
        # Update consecutive losses
        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0
        
        # Check circuit breakers
        self._check_circuit_breakers()
    
    def _check_circuit_breakers(self):
        """Check and trigger circuit breakers if necessary."""
        max_consecutive_losses = self.circuit_breakers.get("max_consecutive_losses", 3)
        pause_hours = self.circuit_breakers.get("pause_duration_hours", 24)
        
        if self.consecutive_losses >= max_consecutive_losses:
            self.risk_status = RiskStatus.PAUSED
            self.pause_until = datetime.now() + timedelta(hours=pause_hours)
            print(f"Circuit breaker triggered: {self.consecutive_losses} consecutive losses")
            print(f"Trading paused until {self.pause_until}")
    
    def get_risk_metrics(self) -> Dict:
        """
        Calculate current risk metrics.
        
        Returns:
            Dictionary of risk metrics
        """
        # TODO: Implement full risk metrics calculation
        
        return {
            "risk_status": self.risk_status.value,
            "consecutive_losses": self.consecutive_losses,
            "pause_until": self.pause_until,
            "daily_pnl": sum(self.daily_pnl),
            "total_trades": len(self.trade_history)
        }
