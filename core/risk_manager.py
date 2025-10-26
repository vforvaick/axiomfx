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
from datetime import datetime, timedelta, date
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
    - Dynamic position sizing (fixed, Kelly, volatility-adjusted, correlation-adjusted)
    - Multi-level drawdown protection
    - Circuit breakers for anomalies
    - Correlation-based exposure management
    - Account protection mechanisms
    - Real-time performance tracking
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
        
        # Recovery mode
        self.recovery_mode_config = self.account_protection.get("recovery_mode", {})
        self.in_recovery_mode = False
        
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
        account_balance: Optional[float] = None,
        current_positions: Optional[Dict] = None,
        **kwargs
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
        7. Spread and minimum distance checks
        8. Time-based restrictions
        
        Args:
            pair: Trading pair
            entry_price: Entry price
            stop_loss: Stop loss price
            signal_type: 'long' or 'short'
            account_balance: Current account balance (uses self.current_balance if None)
            current_positions: Dictionary of current positions (uses self.positions if None)
            **kwargs: Additional parameters (atr, spread, current_time, etc.)
            
        Returns:
            RiskCheck object with approval status and position size
        """
        warnings = []
        risk_metrics = {}
        
        # Use internal tracking if not provided
        if account_balance is None:
            account_balance = self.current_balance
        if current_positions is None:
            current_positions = self.positions
        
        # 1. Check if trading is paused
        if not self._check_account_status():
            return RiskCheck(
                approved=False,
                reason=f"Trading paused until {self.pause_until}",
                risk_metrics={"risk_status": self.risk_status.value}
            )
        
        # 2. Check drawdown limits
        drawdown_check, drawdown = self._check_drawdown_limits()
        if not drawdown_check:
            return RiskCheck(
                approved=False,
                reason=f"Drawdown limit exceeded: {drawdown:.2%}",
                risk_metrics={"current_drawdown": drawdown}
            )
        
        if drawdown > 0.10:  # Warning threshold
            warnings.append(f"Drawdown at {drawdown:.2%}")
        
        # 3. Check position count
        max_concurrent = self.exposure_limits.get("max_concurrent_positions", 5)
        if not self._check_position_count(current_positions, max_concurrent):
            return RiskCheck(
                approved=False,
                reason=f"Maximum position count reached: {len(current_positions)}/{max_concurrent}"
            )
        
        # 4. Check minimum distance to stop
        min_stop_distance = kwargs.get("min_stop_distance_pips", 10)
        stop_distance_pips = abs(entry_price - stop_loss) * 10000  # For FX pairs
        if stop_distance_pips < min_stop_distance:
            return RiskCheck(
                approved=False,
                reason=f"Stop loss too tight: {stop_distance_pips:.1f} pips < {min_stop_distance} pips"
            )
        
        # 5. Check spread
        spread = kwargs.get("spread", 0)
        max_spread = kwargs.get("max_spread_pips", 0.8)
        if spread > max_spread:
            warnings.append(f"Spread high: {spread:.2f} pips > {max_spread} pips")
        
        # 6. Check correlation
        correlation_check, corr_value = self._check_correlation(pair, current_positions)
        if not correlation_check:
            return RiskCheck(
                approved=False,
                reason=f"High correlation with existing positions: {corr_value:.2f}",
                risk_metrics={"max_correlation": corr_value}
            )
        
        if corr_value > 0.5:
            warnings.append(f"Moderate correlation detected: {corr_value:.2f}")
        
        # 7. Calculate position size
        position_size = self.calculate_position_size(
            entry_price=entry_price,
            stop_loss=stop_loss,
            account_balance=account_balance,
            signal_type=signal_type,
            **kwargs
        )
        
        if position_size <= 0:
            return RiskCheck(
                approved=False,
                reason="Position size too small or invalid"
            )
        
        risk_metrics["base_position_size"] = position_size
        
        # 8. Adjust for correlation
        if corr_value > 0.5:
            correlation_adjustment = 1.0 - (corr_value - 0.5) * 0.5  # Reduce by up to 25%
            position_size *= correlation_adjustment
            warnings.append(f"Position size reduced {(1-correlation_adjustment)*100:.1f}% due to correlation")
            risk_metrics["correlation_adjusted_size"] = position_size
        
        # 9. Check total exposure
        exposure_ok, total_exposure = self._check_exposure_limits(
            position_size, entry_price, account_balance, current_positions
        )
        if not exposure_ok:
            # Try reducing position size
            position_size *= 0.5
            warnings.append("Position size reduced 50% due to exposure limits")
            
            # Re-check exposure
            exposure_ok, total_exposure = self._check_exposure_limits(
                position_size, entry_price, account_balance, current_positions
            )
            if not exposure_ok:
                return RiskCheck(
                    approved=False,
                    reason=f"Exposure limit exceeded: {total_exposure:.2%}",
                    risk_metrics={"total_exposure": total_exposure}
                )
        
        risk_metrics["total_exposure"] = total_exposure
        
        # 10. Check leverage
        leverage_ok, leverage = self._check_leverage_limits(
            position_size, entry_price, account_balance, current_positions
        )
        if not leverage_ok:
            return RiskCheck(
                approved=False,
                reason=f"Leverage limit exceeded: {leverage:.1f}:1",
                risk_metrics={"leverage": leverage}
            )
        
        risk_metrics["leverage"] = leverage
        
        # 11. Calculate portfolio heat
        portfolio_heat = self._calculate_portfolio_heat(
            position_size, entry_price, stop_loss, account_balance, current_positions
        )
        max_portfolio_heat = 0.05  # 5% maximum
        
        if portfolio_heat > max_portfolio_heat:
            return RiskCheck(
                approved=False,
                reason=f"Portfolio heat too high: {portfolio_heat:.2%} > {max_portfolio_heat:.2%}",
                risk_metrics={"portfolio_heat": portfolio_heat}
            )
        
        risk_metrics["portfolio_heat"] = portfolio_heat
        
        # 12. Check time-based limits
        current_time = kwargs.get("current_time", datetime.now())
        if not self._check_time_restrictions(current_time):
            return RiskCheck(
                approved=False,
                reason="Time-based restrictions active (news event or trading hours)"
            )
        
        # Calculate risk metrics for approved trade
        risk_amount = abs(entry_price - stop_loss) * position_size
        risk_pct = risk_amount / account_balance
        
        risk_metrics.update({
            "position_size": position_size,
            "risk_amount": risk_amount,
            "risk_pct": risk_pct,
            "stop_distance_pips": stop_distance_pips,
            "correlation": corr_value,
            "recovery_mode": self.in_recovery_mode
        })
        
        logger.info(f"Trade approved: {pair} {signal_type} @ {entry_price:.5f}, "
                   f"Size: {position_size:.2f}, Risk: {risk_pct:.2%}")
        
        return RiskCheck(
            approved=True,
            position_size=position_size,
            reason="All risk checks passed",
            warnings=warnings,
            risk_metrics=risk_metrics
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
        
        # Adjust risk if in recovery mode
        risk_per_trade = self.risk_per_trade
        if self.in_recovery_mode:
            risk_per_trade = self.recovery_mode_config.get("reduced_risk", 0.005)
            logger.info(f"Recovery mode active: risk reduced to {risk_per_trade:.2%}")
        
        if method == "fixed_risk":
            size = self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, risk_per_trade
            )
        elif method == "kelly":
            size = self._kelly_sizing(
                entry_price, stop_loss, account_balance, signal_type, **kwargs
            )
        elif method == "volatility_adjusted":
            size = self._volatility_adjusted_sizing(
                entry_price, stop_loss, account_balance, signal_type, **kwargs
            )
        else:
            size = self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, risk_per_trade
            )
        
        # Ensure size is positive
        return max(0, size)
    
    def _fixed_risk_sizing(
        self,
        entry_price: float,
        stop_loss: float,
        account_balance: float,
        risk_per_trade: float
    ) -> float:
        """Calculate position size using fixed risk method."""
        # Risk amount in currency
        risk_amount = account_balance * risk_per_trade
        
        # Risk per unit
        risk_per_unit = abs(entry_price - stop_loss)
        
        if risk_per_unit == 0:
            return 0.0
        
        # Position size
        position_size = risk_amount / risk_per_unit
        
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
        # Need sufficient trade history
        min_trades = self.sizing_config.get("kelly", {}).get("min_trades_required", 100)
        if len(self.trades) < min_trades:
            # Fall back to fixed risk
            return self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, self.risk_per_trade
            )
        
        # Calculate win rate and avg win/loss from history
        wins = [t for t in self.trades if t.pnl > 0]
        losses = [t for t in self.trades if t.pnl < 0]
        
        if not wins or not losses:
            return self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, self.risk_per_trade
            )
        
        win_rate = len(wins) / len(self.trades)
        avg_win = np.mean([t.pnl for t in wins])
        avg_loss = abs(np.mean([t.pnl for t in losses]))
        
        # Kelly formula: f = (p * b - q) / b
        # where p = win rate, q = loss rate, b = avg_win/avg_loss
        b = avg_win / avg_loss if avg_loss > 0 else 1.0
        q = 1 - win_rate
        
        kelly_pct = (win_rate * b - q) / b if b > 0 else 0
        kelly_pct = max(0, kelly_pct)
        
        # Use fraction of Kelly to be conservative
        kelly_fraction = self.sizing_config.get("kelly", {}).get("fraction", 0.25)
        kelly_pct *= kelly_fraction
        
        # Convert to position size
        risk_amount = account_balance * kelly_pct
        risk_per_unit = abs(entry_price - stop_loss)
        
        if risk_per_unit == 0:
            return 0.0
        
        position_size = risk_amount / risk_per_unit
        
        # Apply max position size limit
        max_size = account_balance * self.max_position_size / entry_price
        position_size = min(position_size, max_size)
        
        logger.debug(f"Kelly sizing: win_rate={win_rate:.2%}, kelly%={kelly_pct:.2%}, size={position_size:.2f}")
        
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
        atr = kwargs.get("atr", abs(entry_price - stop_loss))
        base_risk = self.sizing_config.get("volatility_adjusted", {}).get("base_risk", 0.01)
        
        if atr == 0:
            return self._fixed_risk_sizing(
                entry_price, stop_loss, account_balance, base_risk
            )
        
        # Adjust risk based on volatility
        # Lower volatility = larger position, higher volatility = smaller position
        stop_distance = abs(entry_price - stop_loss)
        volatility_factor = stop_distance / atr
        
        # Clamp volatility factor to reasonable range
        volatility_factor = np.clip(volatility_factor, 0.5, 2.0)
        
        adjusted_risk = base_risk / volatility_factor
        
        return self._fixed_risk_sizing(
            entry_price, stop_loss, account_balance, adjusted_risk
        )
    
    def _check_account_status(self) -> bool:
        """Check if trading is paused."""
        if self.pause_until and datetime.now() < self.pause_until:
            return False
        
        # Reset pause if expired
        if self.pause_until and datetime.now() >= self.pause_until:
            self.pause_until = None
            self.risk_status = RiskStatus.RECOVERY if self.in_recovery_mode else RiskStatus.NORMAL
            logger.info("Trading pause expired, resuming trading")
        
        return True
    
    def _check_drawdown_limits(self) -> Tuple[bool, float]:
        """Check if drawdown limits are exceeded. Returns (passed, current_drawdown)."""
        # Calculate current drawdown
        drawdown = (self.peak_balance - self.current_balance) / self.peak_balance
        
        # Check limits
        daily_limit = self.max_drawdown.get("daily", 0.03)
        total_limit = self.max_drawdown.get("total", 0.15)
        
        # Get today's P&L
        today = date.today().isoformat()
        daily_pnl = self.daily_pnl.get(today, 0.0)
        daily_drawdown = abs(daily_pnl) / self.peak_balance if daily_pnl < 0 else 0
        
        # Check daily limit
        if daily_drawdown > daily_limit:
            logger.warning(f"Daily drawdown limit exceeded: {daily_drawdown:.2%} > {daily_limit:.2%}")
            self.risk_status = RiskStatus.PAUSED
            self.pause_until = datetime.now() + timedelta(hours=24)
            return False, daily_drawdown
        
        # Check total drawdown
        if drawdown > total_limit:
            logger.error(f"Total drawdown limit exceeded: {drawdown:.2%} > {total_limit:.2%}")
            self.risk_status = RiskStatus.PAUSED
            return False, drawdown
        
        # Check if should enter recovery mode
        recovery_trigger = self.recovery_mode_config.get("trigger_drawdown", 0.10)
        recovery_exit = self.recovery_mode_config.get("exit_drawdown", 0.05)
        
        if self.recovery_mode_config.get("enabled", True):
            if drawdown > recovery_trigger and not self.in_recovery_mode:
                self.in_recovery_mode = True
                self.risk_status = RiskStatus.RECOVERY
                logger.warning(f"Entering recovery mode at {drawdown:.2%} drawdown")
            elif drawdown < recovery_exit and self.in_recovery_mode:
                self.in_recovery_mode = False
                self.risk_status = RiskStatus.NORMAL
                logger.info(f"Exiting recovery mode at {drawdown:.2%} drawdown")
        
        return True, drawdown
    
    def _check_position_count(self, current_positions: Dict, max_count: int = 5) -> bool:
        """Check if maximum position count is reached."""
        return len(current_positions) < max_count
    
    def _check_correlation(self, pair: str, current_positions: Dict) -> Tuple[bool, float]:
        """
        Check correlation with existing positions.
        Returns (passed, max_correlation).
        """
        if not current_positions or len(self.price_history) < 2:
            return True, 0.0
        
        max_corr = 0.0
        
        # Check correlation with each existing position
        for pos_pair, position in current_positions.items():
            if pos_pair == pair:
                continue
            
            # Need price history for both pairs
            if pair not in self.price_history or pos_pair not in self.price_history:
                continue
            
            # Get price series
            prices1 = list(self.price_history[pair])
            prices2 = list(self.price_history[pos_pair])
            
            # Need at least 10 data points for correlation
            min_length = min(len(prices1), len(prices2))
            if min_length < 10:
                continue
            
            # Align lengths
            prices1 = prices1[-min_length:]
            prices2 = prices2[-min_length:]
            
            # Calculate correlation
            try:
                corr = np.corrcoef(prices1, prices2)[0, 1]
                max_corr = max(max_corr, abs(corr))
            except:
                continue
        
        # Check against limit
        passed = max_corr < self.max_correlation
        
        if not passed:
            logger.warning(f"High correlation detected: {max_corr:.2f} > {self.max_correlation}")
        
        return passed, max_corr
    
    def _check_exposure_limits(
        self,
        position_size: float,
        entry_price: float,
        account_balance: float,
        current_positions: Dict
    ) -> Tuple[bool, float]:
        """
        Check if exposure limits are exceeded.
        Returns (passed, total_exposure).
        """
        # Calculate new position value
        new_position_value = position_size * entry_price
        
        # Calculate total existing exposure
        existing_exposure = sum(
            pos.size * pos.entry_price for pos in current_positions.values()
        )
        
        # Total exposure
        total_exposure = (existing_exposure + new_position_value) / account_balance
        
        # Check limit
        max_total_exposure = self.exposure_limits.get("max_total_exposure", 0.30)
        
        if total_exposure > max_total_exposure:
            logger.warning(f"Total exposure limit exceeded: {total_exposure:.2%} > {max_total_exposure:.2%}")
            return False, total_exposure
        
        return True, total_exposure
    
    def _check_leverage_limits(
        self,
        position_size: float,
        entry_price: float,
        account_balance: float,
        current_positions: Dict
    ) -> Tuple[bool, float]:
        """
        Check if leverage limits are exceeded.
        Returns (passed, total_leverage).
        """
        # Calculate new position value
        new_position_value = position_size * entry_price
        
        # Calculate total existing position value
        existing_value = sum(
            pos.size * pos.entry_price for pos in current_positions.values()
        )
        
        # Total leverage
        total_value = existing_value + new_position_value
        leverage = total_value / account_balance
        
        # Check limit
        max_leverage = self.exposure_limits.get("max_leverage", 10.0)
        
        if leverage > max_leverage:
            logger.warning(f"Leverage limit exceeded: {leverage:.1f}:1 > {max_leverage}:1")
            return False, leverage
        
        return True, leverage
    
    def _calculate_portfolio_heat(
        self,
        position_size: float,
        entry_price: float,
        stop_loss: float,
        account_balance: float,
        current_positions: Dict
    ) -> float:
        """Calculate total portfolio heat (risk at risk)."""
        # Risk on new position
        new_risk = abs(entry_price - stop_loss) * position_size
        
        # Risk on existing positions
        existing_risk = sum(
            abs(pos.entry_price - pos.stop_loss) * pos.size
            for pos in current_positions.values()
        )
        
        # Total risk as % of account
        total_heat = (existing_risk + new_risk) / account_balance
        
        return total_heat
    
    def _check_time_restrictions(self, current_time: datetime) -> bool:
        """Check time-based trading restrictions."""
        # TODO: Implement news event checking
        # For now, allow all times
        return True
    
    def update_position(
        self,
        pair: str,
        current_price: float
    ):
        """
        Update position with current price to track MAE/MFE.
        
        Args:
            pair: Trading pair
            current_price: Current market price
        """
        if pair not in self.positions:
            return
        
        position = self.positions[pair]
        
        # Calculate unrealized P&L
        if position.side == "long":
            position.unrealized_pnl = (current_price - position.entry_price) * position.size
            # MAE is maximum loss
            if current_price < position.entry_price:
                position.mae = max(position.mae, abs(current_price - position.entry_price) * position.size)
            # MFE is maximum profit
            if current_price > position.entry_price:
                position.mfe = max(position.mfe, (current_price - position.entry_price) * position.size)
        else:  # short
            position.unrealized_pnl = (position.entry_price - current_price) * position.size
            # MAE is maximum loss
            if current_price > position.entry_price:
                position.mae = max(position.mae, abs(current_price - position.entry_price) * position.size)
            # MFE is maximum profit
            if current_price < position.entry_price:
                position.mfe = max(position.mfe, (position.entry_price - current_price) * position.size)
        
        # Update price history for correlation
        self.price_history[pair].append(current_price)
    
    def open_position(
        self,
        pair: str,
        side: str,
        entry_price: float,
        size: float,
        stop_loss: float,
        take_profit: Optional[float] = None
    ):
        """
        Register a new open position.
        
        Args:
            pair: Trading pair
            side: 'long' or 'short'
            entry_price: Entry price
            size: Position size
            stop_loss: Stop loss price
            take_profit: Take profit price (optional)
        """
        position = Position(
            pair=pair,
            side=side,
            entry_price=entry_price,
            size=size,
            stop_loss=stop_loss,
            take_profit=take_profit,
            entry_time=datetime.now()
        )
        
        self.positions[pair] = position
        
        # Update price history
        self.price_history[pair].append(entry_price)
        
        logger.info(f"Position opened: {pair} {side} @ {entry_price:.5f}, size={size:.2f}")
    
    def close_position(
        self,
        pair: str,
        exit_price: float,
        exit_reason: str = "manual"
    ):
        """
        Close an open position and record trade.
        
        Args:
            pair: Trading pair
            exit_price: Exit price
            exit_reason: Reason for exit
        """
        if pair not in self.positions:
            logger.warning(f"Attempted to close non-existent position: {pair}")
            return
        
        position = self.positions[pair]
        
        # Calculate P&L
        if position.side == "long":
            pnl = (exit_price - position.entry_price) * position.size
        else:  # short
            pnl = (position.entry_price - exit_price) * position.size
        
        pnl_pct = pnl / (position.entry_price * position.size)
        
        # Calculate R-multiple
        risk_amount = abs(position.entry_price - position.stop_loss) * position.size
        r_multiple = pnl / risk_amount if risk_amount > 0 else 0
        
        # Create trade record
        trade = Trade(
            pair=pair,
            side=position.side,
            entry_price=position.entry_price,
            exit_price=exit_price,
            size=position.size,
            entry_time=position.entry_time,
            exit_time=datetime.now(),
            pnl=pnl,
            pnl_pct=pnl_pct,
            r_multiple=r_multiple,
            mae=position.mae,
            mfe=position.mfe,
            exit_reason=exit_reason
        )
        
        # Update tracking
        self.trades.append(trade)
        self.r_multiples.append(r_multiple)
        self.mae_history.append(position.mae)
        self.mfe_history.append(position.mfe)
        
        # Update balance
        self.current_balance += pnl
        if self.current_balance > self.peak_balance:
            self.peak_balance = self.current_balance
        
        # Update equity curve
        self.equity_curve.append((datetime.now(), self.current_balance))
        
        # Update drawdown curve
        drawdown = (self.peak_balance - self.current_balance) / self.peak_balance
        self.drawdown_curve.append((datetime.now(), drawdown))
        
        # Update daily/weekly/monthly P&L
        today = date.today().isoformat()
        self.daily_pnl[today] += pnl
        
        week = datetime.now().strftime("%Y-W%W")
        self.weekly_pnl[week] += pnl
        
        month = datetime.now().strftime("%Y-%m")
        self.monthly_pnl[month] += pnl
        
        # Update win/loss streak
        if pnl > 0:
            self.consecutive_wins += 1
            self.consecutive_losses = 0
        else:
            self.consecutive_losses += 1
            self.consecutive_wins = 0
        
        # Remove position
        del self.positions[pair]
        
        # Check circuit breakers
        self._check_circuit_breakers()
        
        # Invalidate metrics cache
        self._cache_time = None
        
        logger.info(f"Position closed: {pair} @ {exit_price:.5f}, P&L: ${pnl:.2f} ({r_multiple:.2f}R), "
                   f"Balance: ${self.current_balance:.2f}")
    
    def _check_circuit_breakers(self):
        """Check and trigger circuit breakers if necessary."""
        # Consecutive losses breaker
        max_consecutive_losses = self.circuit_breakers.get("max_consecutive_losses", 3)
        pause_hours = self.circuit_breakers.get("pause_duration_hours", 24)
        
        if self.consecutive_losses >= max_consecutive_losses:
            self.risk_status = RiskStatus.PAUSED
            self.pause_until = datetime.now() + timedelta(hours=pause_hours)
            logger.warning(f"Circuit breaker triggered: {self.consecutive_losses} consecutive losses. "
                          f"Trading paused until {self.pause_until}")
        
        # Win rate breaker (if enough trades)
        min_trades = self.circuit_breakers.get("min_trades_for_check", 20)
        if len(self.trades) >= min_trades:
            recent_trades = self.trades[-min_trades:]
            wins = sum(1 for t in recent_trades if t.pnl > 0)
            win_rate = wins / len(recent_trades)
            
            min_win_rate = self.circuit_breakers.get("min_win_rate", 0.30)
            if win_rate < min_win_rate:
                self.risk_status = RiskStatus.PAUSED
                self.pause_until = datetime.now() + timedelta(hours=pause_hours)
                logger.warning(f"Circuit breaker triggered: win rate {win_rate:.1%} < {min_win_rate:.1%}. "
                              f"Trading paused until {self.pause_until}")
    
    def get_risk_metrics(self) -> Dict[str, Any]:
        """
        Calculate current risk metrics.
        
        Returns:
            Dictionary of comprehensive risk metrics
        """
        # Check cache
        if self._cache_time and (datetime.now() - self._cache_time).total_seconds() < self._cache_ttl:
            return self._metrics_cache.copy()
        
        metrics = {}
        
        # Account metrics
        metrics["initial_balance"] = self.initial_balance
        metrics["current_balance"] = self.current_balance
        metrics["peak_balance"] = self.peak_balance
        metrics["total_return"] = (self.current_balance - self.initial_balance) / self.initial_balance
        metrics["total_return_pct"] = metrics["total_return"] * 100
        
        # Drawdown metrics
        current_drawdown = (self.peak_balance - self.current_balance) / self.peak_balance
        metrics["current_drawdown"] = current_drawdown
        metrics["current_drawdown_pct"] = current_drawdown * 100
        
        # Risk status
        metrics["risk_status"] = self.risk_status.value
        metrics["consecutive_losses"] = self.consecutive_losses
        metrics["consecutive_wins"] = self.consecutive_wins
        metrics["pause_until"] = self.pause_until.isoformat() if self.pause_until else None
        metrics["in_recovery_mode"] = self.in_recovery_mode
        
        # Position metrics
        metrics["open_positions"] = len(self.positions)
        metrics["total_unrealized_pnl"] = sum(p.unrealized_pnl for p in self.positions.values())
        
        # Trade metrics
        metrics["total_trades"] = len(self.trades)
        
        if self.trades:
            wins = [t for t in self.trades if t.pnl > 0]
            losses = [t for t in self.trades if t.pnl < 0]
            
            metrics["winning_trades"] = len(wins)
            metrics["losing_trades"] = len(losses)
            metrics["win_rate"] = len(wins) / len(self.trades) if self.trades else 0
            metrics["win_rate_pct"] = metrics["win_rate"] * 100
            
            # P&L metrics
            total_pnl = sum(t.pnl for t in self.trades)
            metrics["total_pnl"] = total_pnl
            
            if wins:
                metrics["avg_win"] = np.mean([t.pnl for t in wins])
                metrics["max_win"] = max(t.pnl for t in wins)
            else:
                metrics["avg_win"] = 0
                metrics["max_win"] = 0
            
            if losses:
                metrics["avg_loss"] = np.mean([t.pnl for t in losses])
                metrics["max_loss"] = min(t.pnl for t in losses)
            else:
                metrics["avg_loss"] = 0
                metrics["max_loss"] = 0
            
            # Profit factor
            gross_profit = sum(t.pnl for t in wins) if wins else 0
            gross_loss = abs(sum(t.pnl for t in losses)) if losses else 0
            metrics["profit_factor"] = gross_profit / gross_loss if gross_loss > 0 else float('inf')
            
            # Expectancy
            if self.trades:
                metrics["expectancy"] = np.mean([t.pnl for t in self.trades])
            else:
                metrics["expectancy"] = 0
            
            # R-multiple metrics
            if self.r_multiples:
                metrics["avg_r_multiple"] = np.mean(self.r_multiples)
                metrics["median_r_multiple"] = np.median(self.r_multiples)
                metrics["total_r"] = sum(self.r_multiples)
            
            # MAE/MFE metrics
            if self.mae_history:
                metrics["avg_mae"] = np.mean(self.mae_history)
                metrics["max_mae"] = max(self.mae_history)
            
            if self.mfe_history:
                metrics["avg_mfe"] = np.mean(self.mfe_history)
                metrics["max_mfe"] = max(self.mfe_history)
            
            # Risk-adjusted metrics
            if len(self.trades) > 1:
                returns = pd.Series([t.pnl_pct for t in self.trades])
                
                # Sharpe ratio (assuming daily trades, annualized)
                if returns.std() > 0:
                    sharpe = (returns.mean() / returns.std()) * np.sqrt(252)
                    metrics["sharpe_ratio"] = sharpe
                
                # Sortino ratio (downside deviation)
                downside_returns = returns[returns < 0]
                if len(downside_returns) > 0 and downside_returns.std() > 0:
                    sortino = (returns.mean() / downside_returns.std()) * np.sqrt(252)
                    metrics["sortino_ratio"] = sortino
            
            # Maximum drawdown from equity curve
            if len(self.equity_curve) > 1:
                equity_values = [e[1] for e in self.equity_curve]
                max_dd = 0
                peak = equity_values[0]
                
                for value in equity_values:
                    if value > peak:
                        peak = value
                    dd = (peak - value) / peak
                    max_dd = max(max_dd, dd)
                
                metrics["max_drawdown"] = max_dd
                metrics["max_drawdown_pct"] = max_dd * 100
        
        # Daily metrics
        today = date.today().isoformat()
        metrics["today_pnl"] = self.daily_pnl.get(today, 0.0)
        
        # Cache results
        self._metrics_cache = metrics.copy()
        self._cache_time = datetime.now()
        
        return metrics
    
    def get_summary(self) -> str:
        """Get a text summary of risk metrics."""
        metrics = self.get_risk_metrics()
        
        summary = f"""
Risk Management Summary
======================
Account: ${metrics['current_balance']:,.2f} (${metrics['total_return_pct']:+.2f}%)
Status: {metrics['risk_status'].upper()}
Drawdown: {metrics['current_drawdown_pct']:.2f}%

Positions:
- Open: {metrics['open_positions']}
- Unrealized P&L: ${metrics['total_unrealized_pnl']:+,.2f}

Performance:
- Total Trades: {metrics['total_trades']}
- Win Rate: {metrics.get('win_rate_pct', 0):.1f}%
- Profit Factor: {metrics.get('profit_factor', 0):.2f}
- Avg R: {metrics.get('avg_r_multiple', 0):+.2f}R
- Sharpe Ratio: {metrics.get('sharpe_ratio', 0):.2f}

Streaks:
- Consecutive Wins: {metrics['consecutive_wins']}
- Consecutive Losses: {metrics['consecutive_losses']}
"""
        
        return summary.strip()
