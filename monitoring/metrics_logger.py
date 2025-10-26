"""
Complete Metrics logging to InfluxDB for Grafana visualization.

Features:
- Comprehensive metrics tracking
- Batched writes for performance
- Error handling and retries
- Multiple metric types (trades, account, performance, risk, system)
- Automatic tagging and field management
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import deque
import asyncio
import logging
import traceback

from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS, ASYNCHRONOUS
from influxdb_client.client.exceptions import InfluxDBError
import psutil

logger = logging.getLogger(__name__)


class MetricsBatcher:
    """Batches metrics for efficient writes to InfluxDB."""
    
    def __init__(self, max_batch_size: int = 100, max_wait_seconds: float = 10.0):
        """
        Initialize metrics batcher.
        
        Args:
            max_batch_size: Maximum points per batch
            max_wait_seconds: Maximum time to wait before flushing
        """
        self.max_batch_size = max_batch_size
        self.max_wait_seconds = max_wait_seconds
        
        self.batch: List[Point] = []
        self.last_flush = datetime.now()
        
        self._lock = asyncio.Lock()
    
    async def add(self, point: Point) -> bool:
        """
        Add point to batch.
        
        Returns:
            True if batch should be flushed
        """
        async with self._lock:
            self.batch.append(point)
            
            # Check if should flush
            should_flush = (
                len(self.batch) >= self.max_batch_size or
                (datetime.now() - self.last_flush).total_seconds() >= self.max_wait_seconds
            )
            
            return should_flush
    
    async def get_batch(self) -> List[Point]:
        """Get current batch and reset."""
        async with self._lock:
            batch = self.batch.copy()
            self.batch = []
            self.last_flush = datetime.now()
            return batch
    
    async def size(self) -> int:
        """Get current batch size."""
        async with self._lock:
            return len(self.batch)


class MetricsLogger:
    """
    Comprehensive metrics logger for AxiomFX system.
    
    Logs trading metrics to InfluxDB for visualization in Grafana.
    Supports batched writes, automatic retries, and multiple metric types.
    """
    
    def __init__(self, config: Dict):
        """
        Initialize metrics logger.
        
        Args:
            config: InfluxDB configuration
        """
        self.config = config
        
        self.url = config.get("url", "http://localhost:8086")
        self.token = config.get("token", "")
        self.org = config.get("org", "axiomfx")
        self.bucket = config.get("bucket", "trading_metrics")
        self.enabled = config.get("enabled", True)
        
        # Batching configuration
        batch_config = config.get("batching", {})
        self.batch_size = batch_config.get("size", 100)
        self.batch_interval = batch_config.get("interval", 10.0)
        
        # Retry configuration
        retry_config = config.get("retry", {})
        self.max_retries = retry_config.get("max_attempts", 3)
        self.retry_delay = retry_config.get("delay", 1.0)
        
        self.client: Optional[InfluxDBClient] = None
        self.write_api = None
        self.query_api = None
        
        # Batcher
        self.batcher = MetricsBatcher(self.batch_size, self.batch_interval)
        
        # Background tasks
        self._flush_task: Optional[asyncio.Task] = None
        self._running = False
        
        # Statistics
        self.stats = {
            "points_written": 0,
            "batches_written": 0,
            "write_errors": 0,
            "last_write": None
        }
        
        if self.enabled:
            self._connect()
    
    def _connect(self):
        """Connect to InfluxDB."""
        try:
            self.client = InfluxDBClient(
                url=self.url,
                token=self.token,
                org=self.org,
                timeout=10000  # 10 seconds
            )
            
            # Test connection
            ready = self.client.ping()
            if not ready:
                raise ConnectionError("InfluxDB not ready")
            
            self.write_api = self.client.write_api(write_options=SYNCHRONOUS)
            self.query_api = self.client.query_api()
            
            logger.info(f"Connected to InfluxDB at {self.url}")
            
        except Exception as e:
            logger.error(f"Failed to connect to InfluxDB: {e}")
            logger.debug(traceback.format_exc())
            self.enabled = False
    
    async def start(self):
        """Start background flush task."""
        if not self.enabled:
            return
        
        self._running = True
        self._flush_task = asyncio.create_task(self._flush_loop())
        logger.info("Metrics logger started")
    
    async def stop(self):
        """Stop background flush task and close connection."""
        self._running = False
        
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        
        # Flush remaining points
        await self._flush_batch()
        
        if self.client:
            self.client.close()
            logger.info("Metrics logger stopped")
    
    async def _flush_loop(self):
        """Background task to flush batches periodically."""
        while self._running:
            try:
                await asyncio.sleep(1.0)  # Check every second
                
                # Check if should flush
                elapsed = (datetime.now() - self.batcher.last_flush).total_seconds()
                batch_size = await self.batcher.size()
                
                if batch_size > 0 and (
                    batch_size >= self.batch_size or 
                    elapsed >= self.batch_interval
                ):
                    await self._flush_batch()
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in flush loop: {e}")
                logger.debug(traceback.format_exc())
    
    async def _flush_batch(self):
        """Flush current batch to InfluxDB."""
        if not self.enabled or not self.write_api:
            return
        
        batch = await self.batcher.get_batch()
        
        if not batch:
            return
        
        # Retry logic
        for attempt in range(self.max_retries):
            try:
                # Write batch
                self.write_api.write(
                    bucket=self.bucket,
                    record=batch
                )
                
                # Update stats
                self.stats["points_written"] += len(batch)
                self.stats["batches_written"] += 1
                self.stats["last_write"] = datetime.now()
                
                logger.debug(f"Wrote batch of {len(batch)} points to InfluxDB")
                break
                
            except InfluxDBError as e:
                logger.error(f"InfluxDB write error (attempt {attempt + 1}/{self.max_retries}): {e}")
                self.stats["write_errors"] += 1
                
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                else:
                    logger.error(f"Failed to write batch after {self.max_retries} attempts")
            
            except Exception as e:
                logger.error(f"Unexpected error writing to InfluxDB: {e}")
                logger.debug(traceback.format_exc())
                self.stats["write_errors"] += 1
                break
    
    async def _write_point(self, point: Point):
        """Write point to batch."""
        if not self.enabled:
            return
        
        should_flush = await self.batcher.add(point)
        
        if should_flush:
            await self._flush_batch()
    
    # ============= TRADE METRICS =============
    
    async def log_trade(self, trade_info: Dict):
        """
        Log a trade execution.
        
        Args:
            trade_info: Trade information dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("trade")
                .tag("pair", trade_info.get("pair", ""))
                .tag("side", trade_info.get("side", ""))
                .tag("strategy", trade_info.get("strategy", ""))
                .tag("broker", trade_info.get("broker", ""))
                .field("entry_price", float(trade_info.get("entry_price", 0)))
                .field("size", float(trade_info.get("size", 0)))
                .field("stop_loss", float(trade_info.get("stop_loss", 0)))
                .field("take_profit", float(trade_info.get("take_profit", 0)))
                .field("risk_reward", float(trade_info.get("risk_reward", 0)))
                .field("risk_amount", float(trade_info.get("risk_amount", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log trade: {e}")
            logger.debug(traceback.format_exc())
    
    async def log_trade_close(self, trade_info: Dict):
        """
        Log a trade closure.
        
        Args:
            trade_info: Trade closure information
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("trade_close")
                .tag("pair", trade_info.get("pair", ""))
                .tag("side", trade_info.get("side", ""))
                .tag("strategy", trade_info.get("strategy", ""))
                .tag("exit_reason", trade_info.get("exit_reason", ""))
                .tag("broker", trade_info.get("broker", ""))
                .field("entry_price", float(trade_info.get("entry_price", 0)))
                .field("exit_price", float(trade_info.get("exit_price", 0)))
                .field("pnl", float(trade_info.get("pnl", 0)))
                .field("return_pct", float(trade_info.get("return_pct", 0)))
                .field("hold_time_hours", float(trade_info.get("hold_time_hours", 0)))
                .field("r_multiple", float(trade_info.get("r_multiple", 0)))
                .field("mae", float(trade_info.get("mae", 0)))  # Maximum Adverse Excursion
                .field("mfe", float(trade_info.get("mfe", 0)))  # Maximum Favorable Excursion
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log trade close: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= ACCOUNT METRICS =============
    
    async def log_account_metrics(self, metrics: Dict):
        """
        Log account-level metrics.
        
        Args:
            metrics: Account metrics dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("account")
                .tag("broker", metrics.get("broker", ""))
                .tag("environment", metrics.get("environment", "live"))
                .field("balance", float(metrics.get("balance", 0)))
                .field("equity", float(metrics.get("equity", 0)))
                .field("unrealized_pnl", float(metrics.get("unrealized_pnl", 0)))
                .field("realized_pnl", float(metrics.get("realized_pnl", 0)))
                .field("margin_used", float(metrics.get("margin_used", 0)))
                .field("margin_available", float(metrics.get("margin_available", 0)))
                .field("margin_level", float(metrics.get("margin_level", 0)))
                .field("open_positions", int(metrics.get("open_positions", 0)))
                .field("pending_orders", int(metrics.get("pending_orders", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log account metrics: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= PERFORMANCE METRICS =============
    
    async def log_performance_metrics(self, metrics: Dict):
        """
        Log performance metrics.
        
        Args:
            metrics: Performance metrics dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("performance")
                .tag("strategy", metrics.get("strategy", "all"))
                .tag("timeframe", metrics.get("timeframe", "all"))
                .field("sharpe_ratio", float(metrics.get("sharpe_ratio", 0)))
                .field("sortino_ratio", float(metrics.get("sortino_ratio", 0)))
                .field("calmar_ratio", float(metrics.get("calmar_ratio", 0)))
                .field("max_drawdown", float(metrics.get("max_drawdown", 0)))
                .field("current_drawdown", float(metrics.get("current_drawdown", 0)))
                .field("win_rate", float(metrics.get("win_rate", 0)))
                .field("profit_factor", float(metrics.get("profit_factor", 0)))
                .field("expectancy", float(metrics.get("expectancy", 0)))
                .field("total_trades", int(metrics.get("total_trades", 0)))
                .field("winning_trades", int(metrics.get("winning_trades", 0)))
                .field("losing_trades", int(metrics.get("losing_trades", 0)))
                .field("avg_win", float(metrics.get("avg_win", 0)))
                .field("avg_loss", float(metrics.get("avg_loss", 0)))
                .field("avg_hold_time", float(metrics.get("avg_hold_time", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log performance metrics: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= RISK METRICS =============
    
    async def log_risk_metrics(self, metrics: Dict):
        """
        Log risk metrics.
        
        Args:
            metrics: Risk metrics dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("risk")
                .tag("status", metrics.get("risk_status", "normal"))
                .tag("circuit_breaker", str(metrics.get("circuit_breaker_active", False)))
                .field("daily_pnl", float(metrics.get("daily_pnl", 0)))
                .field("weekly_pnl", float(metrics.get("weekly_pnl", 0)))
                .field("monthly_pnl", float(metrics.get("monthly_pnl", 0)))
                .field("current_drawdown", float(metrics.get("current_drawdown", 0)))
                .field("consecutive_wins", int(metrics.get("consecutive_wins", 0)))
                .field("consecutive_losses", int(metrics.get("consecutive_losses", 0)))
                .field("total_exposure", float(metrics.get("total_exposure", 0)))
                .field("portfolio_heat", float(metrics.get("portfolio_heat", 0)))
                .field("leverage", float(metrics.get("leverage", 0)))
                .field("var_95", float(metrics.get("var_95", 0)))
                .field("cvar_95", float(metrics.get("cvar_95", 0)))
                .field("correlation_risk", float(metrics.get("correlation_risk", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log risk metrics: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= PAIR METRICS =============
    
    async def log_pair_metrics(self, pair: str, metrics: Dict):
        """
        Log pair-specific metrics.
        
        Args:
            pair: Trading pair
            metrics: Pair metrics dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("pair_metrics")
                .tag("pair", pair)
                .tag("session", metrics.get("session", ""))
                .field("bid", float(metrics.get("bid", 0)))
                .field("ask", float(metrics.get("ask", 0)))
                .field("spread", float(metrics.get("spread", 0)))
                .field("atr", float(metrics.get("atr", 0)))
                .field("volatility", float(metrics.get("volatility", 0)))
                .field("volume", float(metrics.get("volume", 0)))
                .field("position_size", float(metrics.get("position_size", 0)))
                .field("unrealized_pnl", float(metrics.get("unrealized_pnl", 0)))
                .field("correlation_exposure", float(metrics.get("correlation_exposure", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log pair metrics: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= STRATEGY METRICS =============
    
    async def log_strategy_metrics(self, strategy: str, metrics: Dict):
        """
        Log strategy-specific metrics.
        
        Args:
            strategy: Strategy name
            metrics: Strategy metrics dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("strategy_metrics")
                .tag("strategy", strategy)
                .tag("enabled", str(metrics.get("enabled", True)))
                .field("signals_generated", int(metrics.get("signals_generated", 0)))
                .field("trades_taken", int(metrics.get("trades_taken", 0)))
                .field("trades_rejected", int(metrics.get("trades_rejected", 0)))
                .field("win_rate", float(metrics.get("win_rate", 0)))
                .field("profit_factor", float(metrics.get("profit_factor", 0)))
                .field("sharpe_ratio", float(metrics.get("sharpe_ratio", 0)))
                .field("pnl", float(metrics.get("pnl", 0)))
                .field("open_positions", int(metrics.get("open_positions", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log strategy metrics: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= MARKET METRICS =============
    
    async def log_regime(self, pair: str, regime: str, confidence: float = 1.0, metrics: Dict = None):
        """
        Log market regime detection.
        
        Args:
            pair: Trading pair
            regime: Detected regime
            confidence: Regime confidence (0-1)
            metrics: Additional regime metrics
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("regime")
                .tag("pair", pair)
                .tag("regime", regime)
                .field("confidence", float(confidence))
            )
            
            # Add additional metrics if provided
            if metrics:
                for key, value in metrics.items():
                    if isinstance(value, (int, float)):
                        point = point.field(key, float(value))
            
            point = point.time(datetime.utcnow(), WritePrecision.NS)
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log regime: {e}")
            logger.debug(traceback.format_exc())
    
    async def log_market_conditions(self, pair: str, conditions: Dict):
        """
        Log market conditions.
        
        Args:
            pair: Trading pair
            conditions: Market conditions dictionary
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("market_conditions")
                .tag("pair", pair)
                .tag("trend", conditions.get("trend", "neutral"))
                .tag("volatility_level", conditions.get("volatility_level", "normal"))
                .field("adr", float(conditions.get("adr", 0)))
                .field("atr_20", float(conditions.get("atr_20", 0)))
                .field("realized_volatility", float(conditions.get("realized_volatility", 0)))
                .field("implied_volatility", float(conditions.get("implied_volatility", 0)))
                .field("momentum", float(conditions.get("momentum", 0)))
                .field("rsi", float(conditions.get("rsi", 50)))
                .field("support", float(conditions.get("support", 0)))
                .field("resistance", float(conditions.get("resistance", 0)))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log market conditions: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= SYSTEM METRICS =============
    
    async def log_system_metrics(self):
        """Log system health metrics (CPU, memory, disk)."""
        if not self.enabled:
            return
        
        try:
            # Get system metrics
            cpu_percent = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            point = (
                Point("system")
                .field("cpu_percent", float(cpu_percent))
                .field("memory_percent", float(memory.percent))
                .field("memory_used_mb", float(memory.used / 1024 / 1024))
                .field("memory_available_mb", float(memory.available / 1024 / 1024))
                .field("disk_percent", float(disk.percent))
                .field("disk_used_gb", float(disk.used / 1024 / 1024 / 1024))
                .field("disk_free_gb", float(disk.free / 1024 / 1024 / 1024))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log system metrics: {e}")
            logger.debug(traceback.format_exc())
    
    async def log_latency(self, operation: str, latency_ms: float, success: bool = True):
        """
        Log operation latency.
        
        Args:
            operation: Operation name
            latency_ms: Latency in milliseconds
            success: Whether operation succeeded
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("latency")
                .tag("operation", operation)
                .tag("success", str(success))
                .field("latency_ms", float(latency_ms))
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log latency: {e}")
            logger.debug(traceback.format_exc())
    
    async def log_error(self, error_type: str, error_message: str, severity: str = "error"):
        """
        Log error event.
        
        Args:
            error_type: Type of error
            error_message: Error message
            severity: Error severity (info, warning, error, critical)
        """
        if not self.enabled:
            return
        
        try:
            point = (
                Point("errors")
                .tag("error_type", error_type)
                .tag("severity", severity)
                .field("message", error_message)
                .field("count", 1)
                .time(datetime.utcnow(), WritePrecision.NS)
            )
            
            await self._write_point(point)
            
        except Exception as e:
            logger.error(f"Failed to log error: {e}")
            logger.debug(traceback.format_exc())
    
    # ============= QUERY METHODS =============
    
    async def query_equity_curve(self, start: datetime, end: datetime = None) -> List[Dict]:
        """
        Query equity curve data.
        
        Args:
            start: Start time
            end: End time (defaults to now)
            
        Returns:
            List of equity data points
        """
        if not self.enabled or not self.query_api:
            return []
        
        if end is None:
            end = datetime.utcnow()
        
        try:
            query = f'''
            from(bucket: "{self.bucket}")
              |> range(start: {start.isoformat()}Z, stop: {end.isoformat()}Z)
              |> filter(fn: (r) => r["_measurement"] == "account")
              |> filter(fn: (r) => r["_field"] == "equity")
              |> sort(columns: ["_time"])
            '''
            
            result = self.query_api.query(query=query, org=self.org)
            
            data = []
            for table in result:
                for record in table.records:
                    data.append({
                        "time": record.get_time(),
                        "equity": record.get_value()
                    })
            
            return data
            
        except Exception as e:
            logger.error(f"Failed to query equity curve: {e}")
            logger.debug(traceback.format_exc())
            return []
    
    async def query_trade_history(
        self, 
        start: datetime, 
        end: datetime = None,
        pair: str = None,
        strategy: str = None
    ) -> List[Dict]:
        """
        Query trade history.
        
        Args:
            start: Start time
            end: End time (defaults to now)
            pair: Filter by pair
            strategy: Filter by strategy
            
        Returns:
            List of trade data
        """
        if not self.enabled or not self.query_api:
            return []
        
        if end is None:
            end = datetime.utcnow()
        
        try:
            query = f'''
            from(bucket: "{self.bucket}")
              |> range(start: {start.isoformat()}Z, stop: {end.isoformat()}Z)
              |> filter(fn: (r) => r["_measurement"] == "trade_close")
            '''
            
            if pair:
                query += f'''
              |> filter(fn: (r) => r["pair"] == "{pair}")
                '''
            
            if strategy:
                query += f'''
              |> filter(fn: (r) => r["strategy"] == "{strategy}")
                '''
            
            query += '''
              |> sort(columns: ["_time"])
            '''
            
            result = self.query_api.query(query=query, org=self.org)
            
            # Group by time to get full trade records
            trades = {}
            for table in result:
                for record in table.records:
                    time_key = record.get_time().isoformat()
                    if time_key not in trades:
                        trades[time_key] = {
                            "time": record.get_time(),
                            "pair": record.values.get("pair"),
                            "strategy": record.values.get("strategy"),
                            "side": record.values.get("side"),
                        }
                    
                    field = record.get_field()
                    value = record.get_value()
                    trades[time_key][field] = value
            
            return list(trades.values())
            
        except Exception as e:
            logger.error(f"Failed to query trade history: {e}")
            logger.debug(traceback.format_exc())
            return []
    
    def get_stats(self) -> Dict:
        """Get logger statistics."""
        return self.stats.copy()
