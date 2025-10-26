"""
Exposure management system for portfolio risk control.

Features:
- Total portfolio exposure tracking
- Currency exposure breakdown
- Net directional exposure
- Gross vs net exposure
- Leverage calculation
- Exposure limits by currency
- Rebalancing recommendations
- Hedging suggestions
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set
from datetime import datetime
from collections import defaultdict
import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class CurrencyExposure:
    """Exposure to a single currency."""
    currency: str
    long_exposure: float  # Total long exposure in USD
    short_exposure: float  # Total short exposure in USD
    net_exposure: float  # Net exposure (long - short)
    gross_exposure: float  # Gross exposure (long + short)
    position_count: int  # Number of positions with this currency
    pairs: List[str] = field(default_factory=list)


@dataclass
class ExposureAlert:
    """Alert for exposure limit violations."""
    alert_type: str  # 'currency', 'total', 'leverage', 'concentration'
    severity: str  # 'warning', 'critical'
    message: str
    current_value: float
    limit_value: float
    timestamp: datetime


class ExposureManager:
    """
    Manages portfolio exposure and leverage.
    
    Features:
    - Real-time exposure tracking by currency
    - Gross and net exposure calculation
    - Leverage monitoring
    - Currency concentration limits
    - Directional bias analysis
    - Hedging recommendations
    - Exposure rebalancing suggestions
    """
    
    def __init__(self, config: Dict):
        """
        Initialize exposure manager.
        
        Args:
            config: Configuration from risk.yaml
        """
        self.config = config.get("exposure_limits", {})
        
        # Exposure limits
        self.max_total_exposure = self.config.get("max_total_exposure", 0.30)
        self.max_per_currency = self.config.get("max_per_currency", 0.20)
        self.max_leverage = self.config.get("max_leverage", 10.0)
        
        # Position tracking
        self.positions: Dict[str, dict] = {}
        
        # Exposure tracking
        self.currency_exposures: Dict[str, CurrencyExposure] = {}
        
        # Alerts
        self.alerts: List[ExposureAlert] = []
        
        # Account balance
        self.account_balance: float = 10000.0
        
        logger.info(f"ExposureManager initialized with max_total={self.max_total_exposure:.1%}, "
                   f"max_per_currency={self.max_per_currency:.1%}, max_leverage={self.max_leverage}:1")
    
    def set_account_balance(self, balance: float):
        """Update account balance."""
        self.account_balance = balance
    
    def add_position(
        self,
        pair: str,
        side: str,
        size: float,
        entry_price: float,
        position_id: Optional[str] = None
    ):
        """
        Add a position to exposure tracking.
        
        Args:
            pair: Trading pair (e.g., "EUR/USD")
            side: 'long' or 'short'
            size: Position size
            entry_price: Entry price
            position_id: Unique position identifier
        """
        if position_id is None:
            position_id = f"{pair}_{datetime.now().timestamp()}"
        
        position = {
            "pair": pair,
            "side": side,
            "size": size,
            "entry_price": entry_price,
            "value": size * entry_price
        }
        
        self.positions[position_id] = position
        
        # Recalculate exposures
        self._recalculate_exposures()
        
        logger.debug(f"Position added: {pair} {side} size={size:.2f}")
    
    def remove_position(self, position_id: str):
        """
        Remove a position from exposure tracking.
        
        Args:
            position_id: Position identifier
        """
        if position_id in self.positions:
            del self.positions[position_id]
            self._recalculate_exposures()
            logger.debug(f"Position removed: {position_id}")
    
    def update_position(
        self,
        position_id: str,
        size: Optional[float] = None,
        entry_price: Optional[float] = None
    ):
        """
        Update a position.
        
        Args:
            position_id: Position identifier
            size: New size (optional)
            entry_price: New entry price (optional)
        """
        if position_id not in self.positions:
            logger.warning(f"Position not found: {position_id}")
            return
        
        if size is not None:
            self.positions[position_id]["size"] = size
        
        if entry_price is not None:
            self.positions[position_id]["entry_price"] = entry_price
        
        # Recalculate value
        pos = self.positions[position_id]
        pos["value"] = pos["size"] * pos["entry_price"]
        
        # Recalculate exposures
        self._recalculate_exposures()
    
    def _recalculate_exposures(self):
        """Recalculate all currency exposures."""
        # Reset exposures
        self.currency_exposures = {}
        
        # Calculate exposure for each position
        for pos_id, pos in self.positions.items():
            pair = pos["pair"]
            side = pos["side"]
            value = pos["value"]
            
            # Parse currency pair (e.g., "EUR/USD" -> base=EUR, quote=USD)
            base, quote = self._parse_pair(pair)
            
            # Calculate exposures
            if side == "long":
                # Long EUR/USD = long EUR, short USD
                self._add_currency_exposure(base, value, 0, pair)
                self._add_currency_exposure(quote, 0, value, pair)
            else:  # short
                # Short EUR/USD = short EUR, long USD
                self._add_currency_exposure(base, 0, value, pair)
                self._add_currency_exposure(quote, value, 0, pair)
        
        # Calculate net and gross for each currency
        for currency in self.currency_exposures:
            exp = self.currency_exposures[currency]
            exp.net_exposure = exp.long_exposure - exp.short_exposure
            exp.gross_exposure = exp.long_exposure + exp.short_exposure
        
        # Check for alerts
        self._check_exposure_alerts()
    
    def _parse_pair(self, pair: str) -> Tuple[str, str]:
        """Parse trading pair into base and quote currencies."""
        # Handle different formats: EUR/USD, EURUSD, EUR_USD
        pair = pair.replace("_", "/")
        
        if "/" in pair:
            parts = pair.split("/")
            return parts[0], parts[1]
        else:
            # Assume 6 character format: EURUSD
            return pair[:3], pair[3:6]
    
    def _add_currency_exposure(
        self,
        currency: str,
        long_exp: float,
        short_exp: float,
        pair: str
    ):
        """Add exposure for a currency."""
        if currency not in self.currency_exposures:
            self.currency_exposures[currency] = CurrencyExposure(
                currency=currency,
                long_exposure=0.0,
                short_exposure=0.0,
                net_exposure=0.0,
                gross_exposure=0.0,
                position_count=0,
                pairs=[]
            )
        
        exp = self.currency_exposures[currency]
        exp.long_exposure += long_exp
        exp.short_exposure += short_exp
        exp.position_count += 1
        
        if pair not in exp.pairs:
            exp.pairs.append(pair)
    
    def _check_exposure_alerts(self):
        """Check for exposure limit violations."""
        now = datetime.now()
        
        # Check total exposure
        total_exposure_pct = self.get_total_exposure_pct()
        if total_exposure_pct > self.max_total_exposure:
            self._add_alert(
                'total',
                'critical' if total_exposure_pct > self.max_total_exposure * 1.2 else 'warning',
                f"Total exposure {total_exposure_pct:.1%} exceeds limit {self.max_total_exposure:.1%}",
                total_exposure_pct,
                self.max_total_exposure,
                now
            )
        
        # Check per-currency exposure
        for currency, exp in self.currency_exposures.items():
            net_exp_pct = abs(exp.net_exposure) / self.account_balance
            
            if net_exp_pct > self.max_per_currency:
                self._add_alert(
                    'currency',
                    'critical' if net_exp_pct > self.max_per_currency * 1.2 else 'warning',
                    f"{currency} exposure {net_exp_pct:.1%} exceeds limit {self.max_per_currency:.1%}",
                    net_exp_pct,
                    self.max_per_currency,
                    now
                )
        
        # Check leverage
        leverage = self.get_leverage()
        if leverage > self.max_leverage:
            self._add_alert(
                'leverage',
                'critical',
                f"Leverage {leverage:.1f}:1 exceeds limit {self.max_leverage}:1",
                leverage,
                self.max_leverage,
                now
            )
    
    def _add_alert(
        self,
        alert_type: str,
        severity: str,
        message: str,
        current_value: float,
        limit_value: float,
        timestamp: datetime
    ):
        """Add an exposure alert."""
        # Avoid duplicate alerts
        recent_similar = [
            a for a in self.alerts
            if a.alert_type == alert_type and a.severity == severity
            and (timestamp - a.timestamp).total_seconds() < 300  # Within 5 minutes
        ]
        
        if recent_similar:
            return
        
        alert = ExposureAlert(
            alert_type=alert_type,
            severity=severity,
            message=message,
            current_value=current_value,
            limit_value=limit_value,
            timestamp=timestamp
        )
        
        self.alerts.append(alert)
        
        log_func = logger.error if severity == 'critical' else logger.warning
        log_func(f"Exposure alert: {message}")
    
    def get_total_exposure(self) -> float:
        """Get total portfolio exposure (sum of all position values)."""
        return sum(pos["value"] for pos in self.positions.values())
    
    def get_total_exposure_pct(self) -> float:
        """Get total exposure as percentage of account."""
        if self.account_balance == 0:
            return 0.0
        
        return self.get_total_exposure() / self.account_balance
    
    def get_net_exposure(self) -> float:
        """Get net portfolio exposure (sum of net currency exposures)."""
        return sum(exp.net_exposure for exp in self.currency_exposures.values())
    
    def get_gross_exposure(self) -> float:
        """Get gross portfolio exposure (sum of gross currency exposures)."""
        return sum(exp.gross_exposure for exp in self.currency_exposures.values())
    
    def get_leverage(self) -> float:
        """Calculate current leverage."""
        if self.account_balance == 0:
            return 0.0
        
        total_value = self.get_total_exposure()
        return total_value / self.account_balance
    
    def get_currency_exposure(self, currency: str) -> Optional[CurrencyExposure]:
        """Get exposure for a specific currency."""
        return self.currency_exposures.get(currency)
    
    def get_currency_exposure_pct(self, currency: str) -> float:
        """Get currency exposure as percentage of account."""
        exp = self.get_currency_exposure(currency)
        if exp is None or self.account_balance == 0:
            return 0.0
        
        return abs(exp.net_exposure) / self.account_balance
    
    def get_directional_bias(self) -> Dict[str, str]:
        """
        Get directional bias for each currency.
        
        Returns:
            Dictionary of currency -> 'long', 'short', or 'neutral'
        """
        bias = {}
        
        for currency, exp in self.currency_exposures.items():
            if abs(exp.net_exposure) < self.account_balance * 0.01:  # < 1% is neutral
                bias[currency] = 'neutral'
            elif exp.net_exposure > 0:
                bias[currency] = 'long'
            else:
                bias[currency] = 'short'
        
        return bias
    
    def get_concentration_risk(self) -> Dict[str, float]:
        """
        Calculate concentration risk by currency.
        
        Returns:
            Dictionary of currency -> concentration score (0-1)
        """
        total_exposure = self.get_total_exposure()
        
        if total_exposure == 0:
            return {}
        
        concentration = {}
        
        for currency, exp in self.currency_exposures.items():
            # Concentration = currency gross exposure / total exposure
            concentration[currency] = exp.gross_exposure / total_exposure
        
        return concentration
    
    def check_new_position(
        self,
        pair: str,
        side: str,
        size: float,
        entry_price: float
    ) -> Tuple[bool, List[str]]:
        """
        Check if a new position would violate exposure limits.
        
        Args:
            pair: Trading pair
            side: 'long' or 'short'
            size: Position size
            entry_price: Entry price
            
        Returns:
            Tuple of (allowed, list of warnings/reasons)
        """
        # Simulate adding the position
        temp_id = "temp_check"
        self.add_position(pair, side, size, entry_price, temp_id)
        
        warnings = []
        allowed = True
        
        # Check total exposure
        total_exp_pct = self.get_total_exposure_pct()
        if total_exp_pct > self.max_total_exposure:
            allowed = False
            warnings.append(f"Total exposure would be {total_exp_pct:.1%} > {self.max_total_exposure:.1%}")
        
        # Check currency exposures
        base, quote = self._parse_pair(pair)
        
        for currency in [base, quote]:
            exp_pct = self.get_currency_exposure_pct(currency)
            if exp_pct > self.max_per_currency:
                allowed = False
                warnings.append(f"{currency} exposure would be {exp_pct:.1%} > {self.max_per_currency:.1%}")
        
        # Check leverage
        leverage = self.get_leverage()
        if leverage > self.max_leverage:
            allowed = False
            warnings.append(f"Leverage would be {leverage:.1f}:1 > {self.max_leverage}:1")
        
        # Remove temp position
        self.remove_position(temp_id)
        
        return allowed, warnings
    
    def get_hedge_suggestions(self) -> List[Dict]:
        """
        Get hedging suggestions for overexposed currencies.
        
        Returns:
            List of hedge suggestions
        """
        suggestions = []
        
        for currency, exp in self.currency_exposures.items():
            exp_pct = abs(exp.net_exposure) / self.account_balance
            
            # Suggest hedge if > 80% of limit
            if exp_pct > self.max_per_currency * 0.8:
                # Determine hedge direction
                hedge_side = 'short' if exp.net_exposure > 0 else 'long'
                
                # Calculate hedge size
                excess_exposure = abs(exp.net_exposure) - (self.account_balance * self.max_per_currency * 0.5)
                
                suggestion = {
                    'currency': currency,
                    'current_exposure_pct': exp_pct,
                    'limit_pct': self.max_per_currency,
                    'hedge_side': hedge_side,
                    'hedge_size_usd': excess_exposure,
                    'reason': f'{currency} exposure at {exp_pct:.1%} approaching limit {self.max_per_currency:.1%}'
                }
                
                suggestions.append(suggestion)
        
        return suggestions
    
    def get_rebalancing_suggestions(self) -> List[Dict]:
        """
        Get suggestions for rebalancing the portfolio.
        
        Returns:
            List of rebalancing suggestions
        """
        suggestions = []
        
        # Check for concentration
        concentration = self.get_concentration_risk()
        
        for currency, conc in concentration.items():
            if conc > 0.4:  # More than 40% of total exposure
                exp = self.currency_exposures[currency]
                
                suggestion = {
                    'type': 'reduce_concentration',
                    'currency': currency,
                    'concentration': conc,
                    'pairs': exp.pairs,
                    'action': f'Reduce {currency} positions to improve diversification',
                    'current_positions': exp.position_count
                }
                
                suggestions.append(suggestion)
        
        # Check for directional bias
        bias = self.get_directional_bias()
        long_currencies = [c for c, b in bias.items() if b == 'long']
        short_currencies = [c for c, b in bias.items() if b == 'short']
        
        # Suggest balance if heavily skewed
        if len(long_currencies) > len(short_currencies) * 2:
            suggestion = {
                'type': 'balance_direction',
                'issue': 'Portfolio is heavily long',
                'action': f'Consider adding short positions or reducing long exposure',
                'long_currencies': long_currencies,
                'short_currencies': short_currencies
            }
            suggestions.append(suggestion)
        elif len(short_currencies) > len(long_currencies) * 2:
            suggestion = {
                'type': 'balance_direction',
                'issue': 'Portfolio is heavily short',
                'action': f'Consider adding long positions or reducing short exposure',
                'long_currencies': long_currencies,
                'short_currencies': short_currencies
            }
            suggestions.append(suggestion)
        
        return suggestions
    
    def get_exposure_breakdown(self) -> pd.DataFrame:
        """
        Get exposure breakdown as DataFrame.
        
        Returns:
            DataFrame with currency exposure details
        """
        data = []
        
        for currency, exp in self.currency_exposures.items():
            exp_pct = abs(exp.net_exposure) / self.account_balance if self.account_balance > 0 else 0
            
            data.append({
                'currency': currency,
                'long_exposure': exp.long_exposure,
                'short_exposure': exp.short_exposure,
                'net_exposure': exp.net_exposure,
                'gross_exposure': exp.gross_exposure,
                'net_exposure_pct': exp_pct,
                'position_count': exp.position_count,
                'pairs': ', '.join(exp.pairs)
            })
        
        return pd.DataFrame(data)
    
    def get_metrics(self) -> Dict:
        """Get comprehensive exposure metrics."""
        return {
            'account_balance': self.account_balance,
            'total_positions': len(self.positions),
            'total_exposure': self.get_total_exposure(),
            'total_exposure_pct': self.get_total_exposure_pct() * 100,
            'net_exposure': self.get_net_exposure(),
            'gross_exposure': self.get_gross_exposure(),
            'leverage': self.get_leverage(),
            'max_leverage': self.max_leverage,
            'currencies_exposed': len(self.currency_exposures),
            'total_alerts': len(self.alerts),
            'directional_bias': self.get_directional_bias(),
            'concentration_risk': self.get_concentration_risk()
        }
    
    def get_status_summary(self) -> str:
        """Get text summary of exposure status."""
        metrics = self.get_metrics()
        
        status = "🟢 HEALTHY"
        if metrics['leverage'] > self.max_leverage:
            status = "🔴 CRITICAL"
        elif metrics['total_exposure_pct'] > self.max_total_exposure * 100:
            status = "🟠 WARNING"
        
        summary = f"""
Exposure Manager Status: {status}
=================================
Account: ${metrics['account_balance']:,.2f}
Positions: {metrics['total_positions']}

Exposure:
- Total: ${metrics['total_exposure']:,.2f} ({metrics['total_exposure_pct']:.1f}%)
- Leverage: {metrics['leverage']:.2f}:1 / {metrics['max_leverage']}:1
- Net: ${metrics['net_exposure']:,.2f}
- Gross: ${metrics['gross_exposure']:,.2f}

Currencies: {metrics['currencies_exposed']} exposed
Alerts: {metrics['total_alerts']}
"""
        
        return summary.strip()
