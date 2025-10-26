"""
Execution Monitor for Real-time Tracking.

Handles:
- Real-time order status monitoring
- Fill rate tracking
- Slippage analysis
- Rejection rate monitoring
- Latency measurement
- Execution quality scoring
- Alerts on execution issues
"""

import asyncio
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
from loguru import logger
import numpy as np


@dataclass
class ExecutionMetrics:
    """Execution metrics for a period."""
    period_start: datetime
    period_end: datetime
    total_orders: int = 0
    filled_orders: int = 0
    rejected_orders: int = 0
    cancelled_orders: int = 0
    partial_fills: int = 0
    fill_rate: float = 0.0
    rejection_rate: float = 0.0
    avg_latency_ms: float = 0.0
    avg_slippage_pips: float = 0.0
    total_commission: float = 0.0
    execution_quality_score: float = 0.0


@dataclass
class Alert:
    """Execution alert."""
    timestamp: datetime
    severity: str  # 'info', 'warning', 'error', 'critical'
    message: str
    category: str  # 'latency', 'slippage', 'rejection', 'fill_rate'
    data: Dict = field(default_factory=dict)


class ExecutionMonitor:
    """
    Real-time execution monitoring and quality analysis.
    
    Features:
    - Order status tracking
    - Fill rate analysis
    - Slippage tracking
    - Latency measurement
    - Rejection rate monitoring
    - Execution quality scoring
    - Alert system
    """
    
    def __init__(self, config: Dict):
        """
        Initialize execution monitor.
        
        Args:
            config: Monitoring configuration
        """
        self.config = config
        
        # Tracking data
        self.order_submissions: Dict[str, float] = {}  # order_id -> submission_time
        self.order_fills: Dict[str, float] = {}  # order_id -> fill_time
        self.order_latencies: deque = deque(maxlen=1000)
        self.order_slippages: deque = deque(maxlen=1000)
        self.order_statuses: deque = deque(maxlen=1000)
        
        # Per-broker metrics
        self.broker_metrics: Dict[str, Dict] = defaultdict(lambda: {
            "total_orders": 0,
            "filled_orders": 0,
            "rejected_orders": 0,
            "latencies": deque(maxlen=100),
            "slippages": deque(maxlen=100),
        })
        
        # Per-pair metrics
        self.pair_metrics: Dict[str, Dict] = defaultdict(lambda: {
            "total_orders": 0,
            "filled_orders": 0,
            "avg_slippage": 0.0,
            "avg_fill_time": 0.0
        })
        
        # Alerts
        self.alerts: deque = deque(maxlen=100)
        self.alert_callbacks: List[Callable] = []
        
        # Thresholds for alerts
        self.latency_threshold_ms = 200
        self.slippage_threshold_pips = 3.0
        self.rejection_rate_threshold = 0.1  # 10%
        self.fill_rate_threshold = 0.9  # 90%
        
        # Monitoring state
        self.is_running = False
        self.monitoring_task: Optional[asyncio.Task] = None
        
        # Current period metrics
        self.current_period_start = datetime.now()
        self.current_metrics = ExecutionMetrics(
            period_start=self.current_period_start,
            period_end=datetime.now()
        )
        
        logger.info("Execution monitor initialized")
    
    def record_order_submission(
        self,
        order_id: str,
        broker: str,
        pair: str,
        side: str,
        size: float
    ):
        """
        Record order submission.
        
        Args:
            order_id: Order ID
            broker: Broker name
            pair: Trading pair
            side: 'buy' or 'sell'
            size: Order size
        """
        self.order_submissions[order_id] = time.time()
        
        # Update metrics
        self.current_metrics.total_orders += 1
        self.broker_metrics[broker]["total_orders"] += 1
        self.pair_metrics[pair]["total_orders"] += 1
    
    def record_order_fill(
        self,
        order_id: str,
        broker: str,
        pair: str,
        fill_price: float,
        expected_price: Optional[float] = None,
        slippage_pips: float = 0.0,
        commission: float = 0.0
    ):
        """
        Record order fill.
        
        Args:
            order_id: Order ID
            broker: Broker name
            pair: Trading pair
            fill_price: Fill price
            expected_price: Expected price (for slippage calculation)
            slippage_pips: Slippage in pips
            commission: Commission paid
        """
        fill_time = time.time()
        self.order_fills[order_id] = fill_time
        
        # Calculate latency
        if order_id in self.order_submissions:
            latency_ms = (fill_time - self.order_submissions[order_id]) * 1000
            self.order_latencies.append(latency_ms)
            self.broker_metrics[broker]["latencies"].append(latency_ms)
            
            # Check latency alert
            if latency_ms > self.latency_threshold_ms:
                self._create_alert(
                    severity="warning",
                    message=f"High latency: {latency_ms:.0f}ms for {broker}",
                    category="latency",
                    data={
                        "latency_ms": latency_ms,
                        "broker": broker,
                        "order_id": order_id
                    }
                )
        
        # Record slippage
        self.order_slippages.append(slippage_pips)
        self.broker_metrics[broker]["slippages"].append(slippage_pips)
        
        # Check slippage alert
        if abs(slippage_pips) > self.slippage_threshold_pips:
            self._create_alert(
                severity="warning",
                message=f"High slippage: {slippage_pips:.2f} pips on {pair}",
                category="slippage",
                data={
                    "slippage_pips": slippage_pips,
                    "pair": pair,
                    "broker": broker,
                    "order_id": order_id
                }
            )
        
        # Update metrics
        self.current_metrics.filled_orders += 1
        self.current_metrics.total_commission += commission
        self.broker_metrics[broker]["filled_orders"] += 1
        self.pair_metrics[pair]["filled_orders"] += 1
        
        self.order_statuses.append("filled")
    
    def record_order_rejection(
        self,
        order_id: str,
        broker: str,
        pair: str,
        reason: str
    ):
        """
        Record order rejection.
        
        Args:
            order_id: Order ID
            broker: Broker name
            pair: Trading pair
            reason: Rejection reason
        """
        # Update metrics
        self.current_metrics.rejected_orders += 1
        self.broker_metrics[broker]["rejected_orders"] += 1
        
        self.order_statuses.append("rejected")
        
        # Create alert
        self._create_alert(
            severity="warning",
            message=f"Order rejected: {reason}",
            category="rejection",
            data={
                "broker": broker,
                "pair": pair,
                "reason": reason,
                "order_id": order_id
            }
        )
        
        # Check rejection rate
        self._check_rejection_rate(broker)
    
    def record_order_cancellation(
        self,
        order_id: str,
        broker: str,
        reason: str
    ):
        """
        Record order cancellation.
        
        Args:
            order_id: Order ID
            broker: Broker name
            reason: Cancellation reason
        """
        self.current_metrics.cancelled_orders += 1
        self.order_statuses.append("cancelled")
    
    def record_partial_fill(
        self,
        order_id: str,
        broker: str,
        pair: str,
        filled_size: float,
        total_size: float
    ):
        """
        Record partial fill.
        
        Args:
            order_id: Order ID
            broker: Broker name
            pair: Trading pair
            filled_size: Filled size
            total_size: Total order size
        """
        self.current_metrics.partial_fills += 1
        
        fill_rate = filled_size / total_size if total_size > 0 else 0
        
        # Alert if fill rate is very low
        if fill_rate < 0.5:
            self._create_alert(
                severity="warning",
                message=f"Low fill rate: {fill_rate*100:.1f}% for {pair}",
                category="fill_rate",
                data={
                    "fill_rate": fill_rate,
                    "filled_size": filled_size,
                    "total_size": total_size,
                    "pair": pair,
                    "broker": broker
                }
            )
    
    def _check_rejection_rate(self, broker: str):
        """Check and alert on high rejection rate."""
        metrics = self.broker_metrics[broker]
        total = metrics["total_orders"]
        rejected = metrics["rejected_orders"]
        
        if total > 10:  # Only check after 10+ orders
            rejection_rate = rejected / total
            
            if rejection_rate > self.rejection_rate_threshold:
                self._create_alert(
                    severity="error",
                    message=f"High rejection rate: {rejection_rate*100:.1f}% for {broker}",
                    category="rejection",
                    data={
                        "rejection_rate": rejection_rate,
                        "broker": broker,
                        "total_orders": total,
                        "rejected_orders": rejected
                    }
                )
    
    def _create_alert(
        self,
        severity: str,
        message: str,
        category: str,
        data: Dict
    ):
        """Create and store an alert."""
        alert = Alert(
            timestamp=datetime.now(),
            severity=severity,
            message=message,
            category=category,
            data=data
        )
        
        self.alerts.append(alert)
        
        # Log alert
        if severity == "critical":
            logger.critical(message)
        elif severity == "error":
            logger.error(message)
        elif severity == "warning":
            logger.warning(message)
        else:
            logger.info(message)
        
        # Trigger callbacks
        asyncio.create_task(self._trigger_alert_callbacks(alert))
    
    async def _trigger_alert_callbacks(self, alert: Alert):
        """Trigger alert callbacks."""
        for callback in self.alert_callbacks:
            try:
                await callback(alert)
            except Exception as e:
                logger.error(f"Error in alert callback: {e}")
    
    def register_alert_callback(self, callback: Callable):
        """
        Register callback for alerts.
        
        Args:
            callback: Async callback function
        """
        self.alert_callbacks.append(callback)
    
    def calculate_current_metrics(self) -> ExecutionMetrics:
        """
        Calculate current period metrics.
        
        Returns:
            ExecutionMetrics object
        """
        metrics = self.current_metrics
        metrics.period_end = datetime.now()
        
        # Calculate rates
        if metrics.total_orders > 0:
            metrics.fill_rate = metrics.filled_orders / metrics.total_orders
            metrics.rejection_rate = metrics.rejected_orders / metrics.total_orders
        
        # Calculate averages
        if self.order_latencies:
            metrics.avg_latency_ms = np.mean(list(self.order_latencies))
        
        if self.order_slippages:
            metrics.avg_slippage_pips = np.mean(list(self.order_slippages))
        
        # Calculate execution quality score (0-100)
        # Factors: fill rate, low latency, low slippage, low rejection rate
        score = 100.0
        
        # Fill rate component (40 points)
        score -= (1 - metrics.fill_rate) * 40
        
        # Latency component (20 points)
        if metrics.avg_latency_ms > 0:
            latency_penalty = min(metrics.avg_latency_ms / self.latency_threshold_ms, 1.0) * 20
            score -= latency_penalty
        
        # Slippage component (20 points)
        if abs(metrics.avg_slippage_pips) > 0:
            slippage_penalty = min(abs(metrics.avg_slippage_pips) / self.slippage_threshold_pips, 1.0) * 20
            score -= slippage_penalty
        
        # Rejection rate component (20 points)
        score -= metrics.rejection_rate * 20
        
        metrics.execution_quality_score = max(0, min(100, score))
        
        return metrics
    
    def get_broker_metrics(self, broker: str) -> Dict:
        """
        Get metrics for a specific broker.
        
        Args:
            broker: Broker name
            
        Returns:
            Dictionary with broker metrics
        """
        metrics = self.broker_metrics[broker]
        
        result = {
            "broker": broker,
            "total_orders": metrics["total_orders"],
            "filled_orders": metrics["filled_orders"],
            "rejected_orders": metrics["rejected_orders"],
            "fill_rate": 0.0,
            "rejection_rate": 0.0,
            "avg_latency_ms": 0.0,
            "avg_slippage_pips": 0.0
        }
        
        if metrics["total_orders"] > 0:
            result["fill_rate"] = metrics["filled_orders"] / metrics["total_orders"]
            result["rejection_rate"] = metrics["rejected_orders"] / metrics["total_orders"]
        
        if metrics["latencies"]:
            result["avg_latency_ms"] = np.mean(list(metrics["latencies"]))
        
        if metrics["slippages"]:
            result["avg_slippage_pips"] = np.mean(list(metrics["slippages"]))
        
        return result
    
    def get_pair_metrics(self, pair: str) -> Dict:
        """
        Get metrics for a specific pair.
        
        Args:
            pair: Trading pair
            
        Returns:
            Dictionary with pair metrics
        """
        metrics = self.pair_metrics[pair]
        
        result = {
            "pair": pair,
            "total_orders": metrics["total_orders"],
            "filled_orders": metrics["filled_orders"],
            "fill_rate": 0.0
        }
        
        if metrics["total_orders"] > 0:
            result["fill_rate"] = metrics["filled_orders"] / metrics["total_orders"]
        
        return result
    
    def get_all_broker_metrics(self) -> List[Dict]:
        """
        Get metrics for all brokers.
        
        Returns:
            List of broker metrics
        """
        return [
            self.get_broker_metrics(broker)
            for broker in self.broker_metrics.keys()
        ]
    
    def get_recent_alerts(
        self,
        limit: int = 10,
        severity: Optional[str] = None,
        category: Optional[str] = None
    ) -> List[Alert]:
        """
        Get recent alerts.
        
        Args:
            limit: Maximum number of alerts
            severity: Filter by severity
            category: Filter by category
            
        Returns:
            List of alerts
        """
        alerts = list(self.alerts)
        
        # Filter
        if severity:
            alerts = [a for a in alerts if a.severity == severity]
        
        if category:
            alerts = [a for a in alerts if a.category == category]
        
        # Sort by timestamp descending
        alerts.sort(key=lambda a: a.timestamp, reverse=True)
        
        return alerts[:limit]
    
    async def start_monitoring(self):
        """Start monitoring task."""
        if self.is_running:
            return
        
        self.is_running = True
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())
        
        logger.info("Execution monitoring started")
    
    async def stop_monitoring(self):
        """Stop monitoring task."""
        self.is_running = False
        
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Execution monitoring stopped")
    
    async def _monitoring_loop(self):
        """Periodic monitoring loop."""
        while self.is_running:
            try:
                await asyncio.sleep(60)  # Check every minute
                
                # Calculate and log metrics
                metrics = self.calculate_current_metrics()
                
                logger.info(
                    f"Execution metrics: "
                    f"Orders: {metrics.total_orders}, "
                    f"Fill rate: {metrics.fill_rate*100:.1f}%, "
                    f"Avg latency: {metrics.avg_latency_ms:.0f}ms, "
                    f"Quality: {metrics.execution_quality_score:.1f}/100"
                )
                
                # Check for issues
                if metrics.fill_rate < self.fill_rate_threshold and metrics.total_orders > 10:
                    self._create_alert(
                        severity="warning",
                        message=f"Low fill rate: {metrics.fill_rate*100:.1f}%",
                        category="fill_rate",
                        data={"fill_rate": metrics.fill_rate}
                    )
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
    
    def reset_period(self):
        """Reset metrics for new period."""
        self.current_period_start = datetime.now()
        self.current_metrics = ExecutionMetrics(
            period_start=self.current_period_start,
            period_end=datetime.now()
        )
        
        logger.info("Execution metrics period reset")
    
    def get_summary(self) -> Dict:
        """
        Get execution summary.
        
        Returns:
            Dictionary with summary statistics
        """
        metrics = self.calculate_current_metrics()
        
        return {
            "period_start": metrics.period_start.isoformat(),
            "period_end": metrics.period_end.isoformat(),
            "total_orders": metrics.total_orders,
            "filled_orders": metrics.filled_orders,
            "rejected_orders": metrics.rejected_orders,
            "cancelled_orders": metrics.cancelled_orders,
            "partial_fills": metrics.partial_fills,
            "fill_rate": round(metrics.fill_rate, 4),
            "rejection_rate": round(metrics.rejection_rate, 4),
            "avg_latency_ms": round(metrics.avg_latency_ms, 2),
            "avg_slippage_pips": round(metrics.avg_slippage_pips, 2),
            "total_commission": round(metrics.total_commission, 2),
            "execution_quality_score": round(metrics.execution_quality_score, 1),
            "active_alerts": len(self.get_recent_alerts(severity="warning")) + 
                           len(self.get_recent_alerts(severity="error"))
        }
