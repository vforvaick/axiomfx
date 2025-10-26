"""
Trade Logger for Audit Trail and Compliance.

Handles:
- Log all trade events
- Execution timestamps with microsecond precision
- Fill prices and slippage tracking
- Commission and fee tracking
- Order modifications and cancellations
- Errors and rejections
- Compliance audit trail
"""

import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Any
from loguru import logger
import pandas as pd


class EventType(Enum):
    """Trade event types."""
    ORDER_SUBMITTED = "order_submitted"
    ORDER_ACCEPTED = "order_accepted"
    ORDER_REJECTED = "order_rejected"
    ORDER_MODIFIED = "order_modified"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_FILLED = "order_filled"
    ORDER_PARTIAL_FILL = "order_partial_fill"
    POSITION_OPENED = "position_opened"
    POSITION_CLOSED = "position_closed"
    POSITION_MODIFIED = "position_modified"
    STOP_LOSS_HIT = "stop_loss_hit"
    TAKE_PROFIT_HIT = "take_profit_hit"
    ERROR = "error"
    BALANCE_UPDATE = "balance_update"
    MARGIN_CALL = "margin_call"
    RISK_CHECK_FAILED = "risk_check_failed"


@dataclass
class TradeEvent:
    """
    Represents a trade event for logging.
    
    Attributes:
        timestamp: Event timestamp with microsecond precision
        event_type: Type of event
        broker: Broker name
        pair: Trading pair
        order_id: Order ID (if applicable)
        side: 'buy' or 'sell'
        order_type: Order type
        size: Order size
        price: Order/fill price
        filled_size: Filled size (for partial fills)
        filled_price: Average fill price
        commission: Commission paid
        slippage: Slippage in pips
        stop_loss: Stop loss price
        take_profit: Take profit price
        reason: Reason for event (rejection, error, etc.)
        metadata: Additional metadata
    """
    timestamp: datetime
    event_type: EventType
    broker: str
    pair: str = ""
    order_id: Optional[str] = None
    side: Optional[str] = None
    order_type: Optional[str] = None
    size: float = 0.0
    price: float = 0.0
    filled_size: float = 0.0
    filled_price: float = 0.0
    commission: float = 0.0
    slippage: float = 0.0
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    reason: str = ""
    metadata: Dict = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class TradeLogger:
    """
    Comprehensive trade logging system.
    
    Features:
    - Log all trade events to file and database
    - Structured logging with JSON format
    - Audit trail for compliance
    - Performance metrics tracking
    - Query and analysis capabilities
    - Configurable retention periods
    """
    
    def __init__(self, config: Dict):
        """
        Initialize trade logger.
        
        Args:
            config: Logging configuration
        """
        self.config = config
        self.log_config = config.get("logging", {})
        self.audit_config = self.log_config.get("audit_trail", {})
        
        # Logging settings
        self.log_orders = self.log_config.get("log_orders", True)
        self.log_fills = self.log_config.get("log_fills", True)
        self.log_balance_updates = self.log_config.get("log_balance_updates", True)
        
        # Audit trail settings
        self.audit_enabled = self.audit_config.get("enabled", True)
        self.audit_directory = self.audit_config.get("directory", "logs/audit")
        self.retention_days = self.audit_config.get("retention_days", 365)
        
        # Performance logging
        self.perf_config = self.log_config.get("performance_logging", {})
        self.perf_enabled = self.perf_config.get("enabled", True)
        self.perf_directory = self.perf_config.get("directory", "logs/performance")
        
        # Create directories
        self._create_directories()
        
        # In-memory event buffer
        self.events: List[TradeEvent] = []
        self.max_buffer_size = 10000
        
        # Daily log files
        self.current_date = datetime.now().date()
        self.current_log_file = None
        self.current_perf_file = None
        
        # Initialize log files
        self._init_log_files()
        
        logger.info("Trade logger initialized")
    
    def _create_directories(self):
        """Create logging directories if they don't exist."""
        if self.audit_enabled:
            Path(self.audit_directory).mkdir(parents=True, exist_ok=True)
        
        if self.perf_enabled:
            Path(self.perf_directory).mkdir(parents=True, exist_ok=True)
    
    def _init_log_files(self):
        """Initialize daily log files."""
        date_str = self.current_date.strftime("%Y-%m-%d")
        
        if self.audit_enabled:
            self.current_log_file = os.path.join(
                self.audit_directory,
                f"trades_{date_str}.jsonl"
            )
        
        if self.perf_enabled:
            self.current_perf_file = os.path.join(
                self.perf_directory,
                f"performance_{date_str}.csv"
            )
            
            # Create CSV header if file doesn't exist
            if not os.path.exists(self.current_perf_file):
                df = pd.DataFrame(columns=[
                    "timestamp", "broker", "pair", "order_id",
                    "latency_ms", "slippage_pips", "commission",
                    "fill_rate", "event_type"
                ])
                df.to_csv(self.current_perf_file, index=False)
    
    def _check_date_rollover(self):
        """Check if date has changed and rotate log files."""
        today = datetime.now().date()
        if today != self.current_date:
            logger.info(f"Date rollover: {self.current_date} -> {today}")
            self.current_date = today
            self._init_log_files()
    
    def log_event(self, event: TradeEvent):
        """
        Log a trade event.
        
        Args:
            event: TradeEvent object
        """
        try:
            # Check for date rollover
            self._check_date_rollover()
            
            # Add to buffer
            self.events.append(event)
            
            # Trim buffer if too large
            if len(self.events) > self.max_buffer_size:
                self.events = self.events[-self.max_buffer_size:]
            
            # Write to log file
            if self.audit_enabled:
                self._write_to_log_file(event)
            
            # Write performance metrics
            if self.perf_enabled and self._should_log_performance(event):
                self._write_performance_metrics(event)
            
            # Console logging
            self._log_to_console(event)
            
        except Exception as e:
            logger.error(f"Error logging event: {e}")
    
    def _write_to_log_file(self, event: TradeEvent):
        """Write event to JSON Lines log file."""
        try:
            event_dict = asdict(event)
            event_dict["timestamp"] = event.timestamp.isoformat()
            event_dict["event_type"] = event.event_type.value
            
            with open(self.current_log_file, 'a') as f:
                f.write(json.dumps(event_dict) + '\n')
                
        except Exception as e:
            logger.error(f"Error writing to log file: {e}")
    
    def _should_log_performance(self, event: TradeEvent) -> bool:
        """Check if event should be logged to performance metrics."""
        perf_event_types = {
            EventType.ORDER_FILLED,
            EventType.ORDER_PARTIAL_FILL,
            EventType.ORDER_REJECTED
        }
        return event.event_type in perf_event_types
    
    def _write_performance_metrics(self, event: TradeEvent):
        """Write performance metrics to CSV file."""
        try:
            metrics = {
                "timestamp": event.timestamp.isoformat(),
                "broker": event.broker,
                "pair": event.pair,
                "order_id": event.order_id or "",
                "latency_ms": event.metadata.get("latency_ms", 0),
                "slippage_pips": event.slippage,
                "commission": event.commission,
                "fill_rate": event.filled_size / event.size if event.size > 0 else 0,
                "event_type": event.event_type.value
            }
            
            df = pd.DataFrame([metrics])
            df.to_csv(self.current_perf_file, mode='a', header=False, index=False)
            
        except Exception as e:
            logger.error(f"Error writing performance metrics: {e}")
    
    def _log_to_console(self, event: TradeEvent):
        """Log event to console with appropriate log level."""
        msg = self._format_event_message(event)
        
        if event.event_type == EventType.ERROR:
            logger.error(msg)
        elif event.event_type in [EventType.ORDER_REJECTED, EventType.RISK_CHECK_FAILED]:
            logger.warning(msg)
        elif event.event_type in [EventType.ORDER_FILLED, EventType.POSITION_CLOSED]:
            logger.success(msg)
        else:
            logger.info(msg)
    
    def _format_event_message(self, event: TradeEvent) -> str:
        """Format event message for console logging."""
        msg_parts = [
            f"[{event.event_type.value.upper()}]",
            f"Broker: {event.broker}",
        ]
        
        if event.pair:
            msg_parts.append(f"Pair: {event.pair}")
        
        if event.order_id:
            msg_parts.append(f"Order: {event.order_id}")
        
        if event.side:
            msg_parts.append(f"Side: {event.side}")
        
        if event.size > 0:
            msg_parts.append(f"Size: {event.size}")
        
        if event.price > 0:
            msg_parts.append(f"Price: {event.price}")
        
        if event.filled_size > 0:
            msg_parts.append(f"Filled: {event.filled_size}")
        
        if event.slippage != 0:
            msg_parts.append(f"Slippage: {event.slippage:.2f} pips")
        
        if event.commission > 0:
            msg_parts.append(f"Commission: ${event.commission:.2f}")
        
        if event.reason:
            msg_parts.append(f"Reason: {event.reason}")
        
        return " | ".join(msg_parts)
    
    def log_order_submitted(
        self,
        broker: str,
        pair: str,
        order_id: str,
        side: str,
        order_type: str,
        size: float,
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        metadata: Optional[Dict] = None
    ):
        """Log order submission."""
        if not self.log_orders:
            return
        
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_SUBMITTED,
            broker=broker,
            pair=pair,
            order_id=order_id,
            side=side,
            order_type=order_type,
            size=size,
            price=price or 0.0,
            stop_loss=stop_loss,
            take_profit=take_profit,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_order_filled(
        self,
        broker: str,
        pair: str,
        order_id: str,
        side: str,
        size: float,
        price: float,
        commission: float = 0.0,
        slippage: float = 0.0,
        metadata: Optional[Dict] = None
    ):
        """Log order fill."""
        if not self.log_fills:
            return
        
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_FILLED,
            broker=broker,
            pair=pair,
            order_id=order_id,
            side=side,
            size=size,
            price=price,
            filled_size=size,
            filled_price=price,
            commission=commission,
            slippage=slippage,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_order_partial_fill(
        self,
        broker: str,
        pair: str,
        order_id: str,
        side: str,
        total_size: float,
        filled_size: float,
        avg_price: float,
        commission: float = 0.0,
        metadata: Optional[Dict] = None
    ):
        """Log partial fill."""
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_PARTIAL_FILL,
            broker=broker,
            pair=pair,
            order_id=order_id,
            side=side,
            size=total_size,
            filled_size=filled_size,
            filled_price=avg_price,
            commission=commission,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_order_rejected(
        self,
        broker: str,
        pair: str,
        order_id: str,
        side: str,
        size: float,
        reason: str,
        metadata: Optional[Dict] = None
    ):
        """Log order rejection."""
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_REJECTED,
            broker=broker,
            pair=pair,
            order_id=order_id,
            side=side,
            size=size,
            reason=reason,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_order_cancelled(
        self,
        broker: str,
        pair: str,
        order_id: str,
        reason: str = "",
        metadata: Optional[Dict] = None
    ):
        """Log order cancellation."""
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_CANCELLED,
            broker=broker,
            pair=pair,
            order_id=order_id,
            reason=reason,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_order_modified(
        self,
        broker: str,
        pair: str,
        order_id: str,
        modifications: Dict,
        metadata: Optional[Dict] = None
    ):
        """Log order modification."""
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_MODIFIED,
            broker=broker,
            pair=pair,
            order_id=order_id,
            reason=f"Modified: {modifications}",
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_error(
        self,
        broker: str,
        error_message: str,
        pair: str = "",
        order_id: Optional[str] = None,
        metadata: Optional[Dict] = None
    ):
        """Log an error."""
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.ERROR,
            broker=broker,
            pair=pair,
            order_id=order_id,
            reason=error_message,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def log_balance_update(
        self,
        broker: str,
        balance: float,
        equity: float,
        margin_used: float,
        metadata: Optional[Dict] = None
    ):
        """Log balance update."""
        if not self.log_balance_updates:
            return
        
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.BALANCE_UPDATE,
            broker=broker,
            metadata={
                **(metadata or {}),
                "balance": balance,
                "equity": equity,
                "margin_used": margin_used
            }
        )
        
        self.log_event(event)
    
    def log_risk_check_failed(
        self,
        broker: str,
        pair: str,
        reason: str,
        metadata: Optional[Dict] = None
    ):
        """Log failed risk check."""
        event = TradeEvent(
            timestamp=datetime.now(),
            event_type=EventType.RISK_CHECK_FAILED,
            broker=broker,
            pair=pair,
            reason=reason,
            metadata=metadata or {}
        )
        
        self.log_event(event)
    
    def get_events(
        self,
        event_type: Optional[EventType] = None,
        broker: Optional[str] = None,
        pair: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 1000
    ) -> List[TradeEvent]:
        """
        Query trade events.
        
        Args:
            event_type: Filter by event type
            broker: Filter by broker
            pair: Filter by pair
            start_time: Start time filter
            end_time: End time filter
            limit: Maximum number of events
            
        Returns:
            List of trade events
        """
        filtered_events = self.events
        
        # Apply filters
        if event_type:
            filtered_events = [e for e in filtered_events if e.event_type == event_type]
        
        if broker:
            filtered_events = [e for e in filtered_events if e.broker == broker]
        
        if pair:
            filtered_events = [e for e in filtered_events if e.pair == pair]
        
        if start_time:
            filtered_events = [e for e in filtered_events if e.timestamp >= start_time]
        
        if end_time:
            filtered_events = [e for e in filtered_events if e.timestamp <= end_time]
        
        # Sort by timestamp descending and limit
        filtered_events.sort(key=lambda e: e.timestamp, reverse=True)
        
        return filtered_events[:limit]
    
    def get_execution_stats(
        self,
        broker: Optional[str] = None,
        pair: Optional[str] = None,
        lookback_hours: int = 24
    ) -> Dict:
        """
        Get execution statistics.
        
        Args:
            broker: Filter by broker
            pair: Filter by pair
            lookback_hours: Hours to look back
            
        Returns:
            Dictionary with execution statistics
        """
        start_time = datetime.now() - pd.Timedelta(hours=lookback_hours)
        
        events = self.get_events(
            broker=broker,
            pair=pair,
            start_time=start_time,
            limit=10000
        )
        
        # Calculate stats
        total_orders = len([e for e in events if e.event_type == EventType.ORDER_SUBMITTED])
        filled_orders = len([e for e in events if e.event_type == EventType.ORDER_FILLED])
        rejected_orders = len([e for e in events if e.event_type == EventType.ORDER_REJECTED])
        
        fill_rate = filled_orders / total_orders if total_orders > 0 else 0
        
        # Slippage stats
        fill_events = [e for e in events if e.event_type == EventType.ORDER_FILLED]
        avg_slippage = sum(e.slippage for e in fill_events) / len(fill_events) if fill_events else 0
        
        # Commission stats
        total_commission = sum(e.commission for e in fill_events)
        
        return {
            "period_hours": lookback_hours,
            "total_orders": total_orders,
            "filled_orders": filled_orders,
            "rejected_orders": rejected_orders,
            "fill_rate": round(fill_rate, 4),
            "avg_slippage_pips": round(avg_slippage, 2),
            "total_commission": round(total_commission, 2)
        }
    
    def export_to_csv(
        self,
        output_file: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ):
        """
        Export events to CSV file.
        
        Args:
            output_file: Output CSV file path
            start_date: Start date filter
            end_date: End date filter
        """
        events = self.get_events(
            start_time=start_date,
            end_time=end_date,
            limit=1000000
        )
        
        # Convert to DataFrame
        df = pd.DataFrame([asdict(e) for e in events])
        
        # Convert enums and timestamps
        df['event_type'] = df['event_type'].apply(lambda x: x.value)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # Save to CSV
        df.to_csv(output_file, index=False)
        
        logger.info(f"Exported {len(events)} events to {output_file}")
    
    def cleanup_old_logs(self):
        """Remove log files older than retention period."""
        if not self.audit_enabled:
            return
        
        try:
            cutoff_date = datetime.now() - pd.Timedelta(days=self.retention_days)
            
            # Cleanup audit logs
            for log_file in Path(self.audit_directory).glob("trades_*.jsonl"):
                # Extract date from filename
                date_str = log_file.stem.replace("trades_", "")
                try:
                    file_date = datetime.strptime(date_str, "%Y-%m-%d")
                    if file_date < cutoff_date:
                        log_file.unlink()
                        logger.info(f"Deleted old log file: {log_file}")
                except ValueError:
                    pass
            
            # Cleanup performance logs
            if self.perf_enabled:
                for perf_file in Path(self.perf_directory).glob("performance_*.csv"):
                    date_str = perf_file.stem.replace("performance_", "")
                    try:
                        file_date = datetime.strptime(date_str, "%Y-%m-%d")
                        if file_date < cutoff_date:
                            perf_file.unlink()
                            logger.info(f"Deleted old performance file: {perf_file}")
                    except ValueError:
                        pass
                        
        except Exception as e:
            logger.error(f"Error cleaning up old logs: {e}")
