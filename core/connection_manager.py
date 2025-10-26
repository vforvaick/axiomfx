"""
Connection Manager for Broker Connections.

Handles:
- Maintain persistent connections to brokers
- Heartbeat monitoring and health checks
- Auto-reconnection with exponential backoff
- Connection pooling for multiple accounts
- WebSocket management
- Connection status monitoring
- Latency tracking
"""

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Callable, Any
from loguru import logger
import ccxt

try:
    from ib_insync import IB, util
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False
    logger.warning("ib_insync not available - Interactive Brokers support disabled")


class ConnectionStatus(Enum):
    """Connection status states."""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"
    UNHEALTHY = "unhealthy"


@dataclass
class ConnectionMetrics:
    """Connection metrics and health information."""
    broker_name: str
    status: ConnectionStatus
    connected_at: Optional[datetime] = None
    last_heartbeat: Optional[datetime] = None
    reconnect_attempts: int = 0
    total_reconnects: int = 0
    average_latency_ms: float = 0.0
    last_error: Optional[str] = None
    uptime_seconds: float = 0.0
    requests_sent: int = 0
    requests_failed: int = 0


@dataclass
class BrokerConnection:
    """Represents a broker connection."""
    name: str
    broker_type: str  # 'ccxt' or 'ib_insync'
    config: Dict
    connection: Any = None  # ccxt.Exchange or IB instance
    status: ConnectionStatus = ConnectionStatus.DISCONNECTED
    metrics: ConnectionMetrics = field(default_factory=lambda: ConnectionMetrics("", ConnectionStatus.DISCONNECTED))
    last_request_time: float = 0.0
    reconnect_task: Optional[asyncio.Task] = None


class ConnectionManager:
    """
    Manages all broker connections with health monitoring and auto-reconnection.
    
    Features:
    - Multiple broker connections
    - Health checks with heartbeat
    - Auto-reconnection with exponential backoff
    - Connection pooling
    - WebSocket management
    - Latency tracking
    """
    
    def __init__(self, config: Dict):
        """
        Initialize connection manager.
        
        Args:
            config: Broker and connection configuration
        """
        self.config = config
        self.connections: Dict[str, BrokerConnection] = {}
        self.monitoring_tasks: List[asyncio.Task] = []
        self.is_running = False
        
        # Connection management config
        self.conn_config = config.get("connection_management", {})
        self.health_check_config = self.conn_config.get("health_check", {})
        self.reconnect_config = self.conn_config.get("reconnection", {})
        
        # Health check settings
        self.health_check_enabled = self.health_check_config.get("enabled", True)
        self.health_check_interval = self.health_check_config.get("interval_seconds", 60)
        self.health_check_timeout = self.health_check_config.get("timeout_seconds", 10)
        
        # Reconnection settings
        self.max_reconnect_attempts = self.reconnect_config.get("max_attempts", 5)
        self.backoff_multiplier = self.reconnect_config.get("backoff_multiplier", 2)
        self.initial_delay = self.reconnect_config.get("initial_delay_seconds", 1)
        self.max_delay = self.reconnect_config.get("max_delay_seconds", 60)
        
        # Callbacks
        self.on_connect_callbacks: List[Callable] = []
        self.on_disconnect_callbacks: List[Callable] = []
        self.on_error_callbacks: List[Callable] = []
    
    async def initialize_connections(self):
        """Initialize all broker connections from configuration."""
        logger.info("Initializing broker connections")
        
        # Initialize paper broker
        paper_config = self.config.get("paper_broker", {})
        if paper_config.get("enabled", True):
            await self.add_connection(
                name="paper_broker",
                broker_type=paper_config.get("type", "ccxt"),
                config=paper_config
            )
        
        # Initialize live brokers
        live_brokers = self.config.get("live_brokers", {})
        for broker_name, broker_config in live_brokers.items():
            if broker_config.get("enabled", False):
                await self.add_connection(
                    name=broker_name,
                    broker_type=broker_config.get("type", "ccxt"),
                    config=broker_config
                )
        
        # Start monitoring
        if self.health_check_enabled:
            self.is_running = True
            self.monitoring_tasks.append(
                asyncio.create_task(self._health_check_loop())
            )
        
        logger.info(f"Initialized {len(self.connections)} broker connections")
    
    async def add_connection(
        self,
        name: str,
        broker_type: str,
        config: Dict
    ) -> bool:
        """
        Add a new broker connection.
        
        Args:
            name: Connection name
            broker_type: 'ccxt' or 'ib_insync'
            config: Broker configuration
            
        Returns:
            True if connection successful
        """
        if name in self.connections:
            logger.warning(f"Connection {name} already exists")
            return False
        
        connection = BrokerConnection(
            name=name,
            broker_type=broker_type,
            config=config,
            metrics=ConnectionMetrics(name, ConnectionStatus.DISCONNECTED)
        )
        
        self.connections[name] = connection
        
        # Attempt to connect
        success = await self.connect(name)
        
        return success
    
    async def connect(self, name: str) -> bool:
        """
        Connect to a broker.
        
        Args:
            name: Connection name
            
        Returns:
            True if connection successful
        """
        if name not in self.connections:
            logger.error(f"Connection {name} not found")
            return False
        
        connection = self.connections[name]
        connection.status = ConnectionStatus.CONNECTING
        connection.metrics.status = ConnectionStatus.CONNECTING
        
        try:
            if connection.broker_type == "ccxt":
                success = await self._connect_ccxt(connection)
            elif connection.broker_type == "ib_insync":
                success = await self._connect_ib(connection)
            else:
                logger.error(f"Unknown broker type: {connection.broker_type}")
                return False
            
            if success:
                connection.status = ConnectionStatus.CONNECTED
                connection.metrics.status = ConnectionStatus.CONNECTED
                connection.metrics.connected_at = datetime.now()
                connection.metrics.last_heartbeat = datetime.now()
                connection.metrics.reconnect_attempts = 0
                
                logger.info(f"Connected to {name}")
                
                # Trigger callbacks
                await self._trigger_callbacks(self.on_connect_callbacks, name)
                
                return True
            else:
                connection.status = ConnectionStatus.ERROR
                connection.metrics.status = ConnectionStatus.ERROR
                return False
                
        except Exception as e:
            logger.error(f"Failed to connect to {name}: {e}")
            connection.status = ConnectionStatus.ERROR
            connection.metrics.status = ConnectionStatus.ERROR
            connection.metrics.last_error = str(e)
            return False
    
    async def _connect_ccxt(self, connection: BrokerConnection) -> bool:
        """
        Connect to CCXT broker.
        
        Args:
            connection: Connection object
            
        Returns:
            True if successful
        """
        try:
            config = connection.config
            exchange_id = config.get("exchange", "oanda")
            
            # Get exchange class
            exchange_class = getattr(ccxt, exchange_id)
            
            # Create exchange instance
            conn_config = config.get("connection", {})
            credentials = config.get("credentials", {})
            
            exchange_params = {
                'enableRateLimit': conn_config.get("enableRateLimit", True),
                'timeout': conn_config.get("timeout", 30000),
            }
            
            # Add API key if not sandbox
            if not config.get("sandbox", False):
                api_key = credentials.get("apiKey", "")
                if api_key and not api_key.startswith("${"):
                    exchange_params['apiKey'] = api_key
            
            # Set sandbox mode if needed
            if config.get("sandbox", False):
                exchange_params['sandbox'] = True
            
            exchange = exchange_class(exchange_params)
            
            # Test connection by loading markets
            try:
                await exchange.load_markets()
                logger.debug(f"Loaded {len(exchange.markets)} markets for {connection.name}")
            except Exception as e:
                logger.warning(f"Could not load markets for {connection.name}: {e}")
                # Continue anyway - might be practice account
            
            connection.connection = exchange
            return True
            
        except Exception as e:
            logger.error(f"CCXT connection failed for {connection.name}: {e}")
            connection.metrics.last_error = str(e)
            return False
    
    async def _connect_ib(self, connection: BrokerConnection) -> bool:
        """
        Connect to Interactive Brokers via ib_insync.
        
        Args:
            connection: Connection object
            
        Returns:
            True if successful
        """
        if not IB_AVAILABLE:
            logger.error("ib_insync not available")
            connection.metrics.last_error = "ib_insync not installed"
            return False
        
        try:
            config = connection.config
            conn_config = config.get("connection", {})
            
            ib = IB()
            
            # Connect to IB Gateway/TWS
            await ib.connectAsync(
                host=conn_config.get("host", "127.0.0.1"),
                port=conn_config.get("port", 7497),
                clientId=conn_config.get("clientId", 1),
                timeout=conn_config.get("timeout", 20),
                readonly=conn_config.get("readonly", False)
            )
            
            connection.connection = ib
            logger.info(f"Connected to Interactive Brokers: {connection.name}")
            return True
            
        except Exception as e:
            logger.error(f"IB connection failed for {connection.name}: {e}")
            connection.metrics.last_error = str(e)
            return False
    
    async def disconnect(self, name: str):
        """
        Disconnect from a broker.
        
        Args:
            name: Connection name
        """
        if name not in self.connections:
            logger.warning(f"Connection {name} not found")
            return
        
        connection = self.connections[name]
        
        try:
            if connection.broker_type == "ccxt" and connection.connection:
                await connection.connection.close()
            elif connection.broker_type == "ib_insync" and connection.connection:
                connection.connection.disconnect()
            
            connection.status = ConnectionStatus.DISCONNECTED
            connection.metrics.status = ConnectionStatus.DISCONNECTED
            
            # Calculate uptime
            if connection.metrics.connected_at:
                uptime = (datetime.now() - connection.metrics.connected_at).total_seconds()
                connection.metrics.uptime_seconds += uptime
            
            logger.info(f"Disconnected from {name}")
            
            # Trigger callbacks
            await self._trigger_callbacks(self.on_disconnect_callbacks, name)
            
        except Exception as e:
            logger.error(f"Error disconnecting from {name}: {e}")
    
    async def disconnect_all(self):
        """Disconnect from all brokers."""
        logger.info("Disconnecting from all brokers")
        
        self.is_running = False
        
        # Cancel monitoring tasks
        for task in self.monitoring_tasks:
            task.cancel()
        
        # Disconnect all
        for name in list(self.connections.keys()):
            await self.disconnect(name)
        
        logger.info("All connections closed")
    
    async def reconnect(self, name: str) -> bool:
        """
        Reconnect to a broker with exponential backoff.
        
        Args:
            name: Connection name
            
        Returns:
            True if reconnection successful
        """
        if name not in self.connections:
            logger.error(f"Connection {name} not found")
            return False
        
        connection = self.connections[name]
        connection.status = ConnectionStatus.RECONNECTING
        connection.metrics.status = ConnectionStatus.RECONNECTING
        
        # Disconnect first
        await self.disconnect(name)
        
        # Try reconnecting with exponential backoff
        delay = self.initial_delay
        
        for attempt in range(self.max_reconnect_attempts):
            connection.metrics.reconnect_attempts = attempt + 1
            
            logger.info(f"Reconnection attempt {attempt + 1}/{self.max_reconnect_attempts} for {name}")
            
            success = await self.connect(name)
            
            if success:
                connection.metrics.total_reconnects += 1
                logger.info(f"Successfully reconnected to {name}")
                return True
            
            # Wait before next attempt
            if attempt < self.max_reconnect_attempts - 1:
                logger.info(f"Waiting {delay}s before next reconnection attempt")
                await asyncio.sleep(delay)
                delay = min(delay * self.backoff_multiplier, self.max_delay)
        
        logger.error(f"Failed to reconnect to {name} after {self.max_reconnect_attempts} attempts")
        connection.status = ConnectionStatus.ERROR
        connection.metrics.status = ConnectionStatus.ERROR
        
        return False
    
    async def _health_check_loop(self):
        """Periodic health check loop."""
        logger.info("Starting health check loop")
        
        while self.is_running:
            try:
                await asyncio.sleep(self.health_check_interval)
                
                for name, connection in self.connections.items():
                    if connection.status == ConnectionStatus.CONNECTED:
                        await self._check_connection_health(name)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in health check loop: {e}")
    
    async def _check_connection_health(self, name: str):
        """
        Check health of a connection.
        
        Args:
            name: Connection name
        """
        connection = self.connections[name]
        
        try:
            start_time = time.time()
            
            # Perform health check based on broker type
            if connection.broker_type == "ccxt":
                # Simple ping by fetching server time
                await connection.connection.fetch_time()
            elif connection.broker_type == "ib_insync":
                # Check if connected
                if not connection.connection.isConnected():
                    raise Exception("IB connection lost")
            
            # Calculate latency
            latency_ms = (time.time() - start_time) * 1000
            
            # Update metrics
            connection.metrics.last_heartbeat = datetime.now()
            
            # Update average latency (exponential moving average)
            if connection.metrics.average_latency_ms == 0:
                connection.metrics.average_latency_ms = latency_ms
            else:
                alpha = 0.2  # EMA smoothing factor
                connection.metrics.average_latency_ms = (
                    alpha * latency_ms + 
                    (1 - alpha) * connection.metrics.average_latency_ms
                )
            
            # Check if unhealthy (high latency)
            if latency_ms > 5000:  # 5 seconds
                connection.status = ConnectionStatus.UNHEALTHY
                connection.metrics.status = ConnectionStatus.UNHEALTHY
                logger.warning(f"Connection {name} unhealthy: latency {latency_ms:.0f}ms")
            
        except Exception as e:
            logger.error(f"Health check failed for {name}: {e}")
            connection.metrics.last_error = str(e)
            connection.metrics.requests_failed += 1
            
            # Attempt reconnection
            if not connection.reconnect_task or connection.reconnect_task.done():
                logger.warning(f"Starting reconnection for {name}")
                connection.reconnect_task = asyncio.create_task(self.reconnect(name))
    
    def get_connection(self, name: str) -> Optional[Any]:
        """
        Get a broker connection.
        
        Args:
            name: Connection name
            
        Returns:
            Connection object (ccxt.Exchange or IB) or None
        """
        if name not in self.connections:
            logger.error(f"Connection {name} not found")
            return None
        
        connection = self.connections[name]
        
        if connection.status != ConnectionStatus.CONNECTED:
            logger.warning(f"Connection {name} not connected (status: {connection.status.value})")
            return None
        
        return connection.connection
    
    def is_connected(self, name: str) -> bool:
        """
        Check if a broker is connected.
        
        Args:
            name: Connection name
            
        Returns:
            True if connected
        """
        if name not in self.connections:
            return False
        
        return self.connections[name].status == ConnectionStatus.CONNECTED
    
    def get_all_connections(self) -> Dict[str, Any]:
        """
        Get all connected broker connections.
        
        Returns:
            Dictionary of connection name -> connection object
        """
        return {
            name: conn.connection
            for name, conn in self.connections.items()
            if conn.status == ConnectionStatus.CONNECTED and conn.connection
        }
    
    def get_connection_metrics(self, name: str) -> Optional[ConnectionMetrics]:
        """
        Get metrics for a connection.
        
        Args:
            name: Connection name
            
        Returns:
            ConnectionMetrics object or None
        """
        if name not in self.connections:
            return None
        
        return self.connections[name].metrics
    
    def get_all_metrics(self) -> Dict[str, ConnectionMetrics]:
        """
        Get metrics for all connections.
        
        Returns:
            Dictionary of connection name -> metrics
        """
        return {
            name: conn.metrics
            for name, conn in self.connections.items()
        }
    
    async def measure_latency(self, name: str) -> float:
        """
        Measure latency for a connection.
        
        Args:
            name: Connection name
            
        Returns:
            Latency in milliseconds
        """
        if name not in self.connections:
            return -1
        
        connection = self.connections[name]
        
        if connection.status != ConnectionStatus.CONNECTED:
            return -1
        
        try:
            start_time = time.time()
            
            if connection.broker_type == "ccxt":
                await connection.connection.fetch_time()
            elif connection.broker_type == "ib_insync":
                # Just check connection status
                _ = connection.connection.isConnected()
            
            latency_ms = (time.time() - start_time) * 1000
            return latency_ms
            
        except Exception as e:
            logger.error(f"Failed to measure latency for {name}: {e}")
            return -1
    
    def register_callback(
        self,
        event_type: str,
        callback: Callable
    ):
        """
        Register a callback for connection events.
        
        Args:
            event_type: 'connect', 'disconnect', or 'error'
            callback: Async callback function
        """
        if event_type == "connect":
            self.on_connect_callbacks.append(callback)
        elif event_type == "disconnect":
            self.on_disconnect_callbacks.append(callback)
        elif event_type == "error":
            self.on_error_callbacks.append(callback)
        else:
            logger.warning(f"Unknown event type: {event_type}")
    
    async def _trigger_callbacks(
        self,
        callbacks: List[Callable],
        connection_name: str
    ):
        """Trigger callbacks for an event."""
        for callback in callbacks:
            try:
                await callback(connection_name)
            except Exception as e:
                logger.error(f"Error in callback: {e}")
    
    def get_status_summary(self) -> Dict:
        """
        Get summary of all connection statuses.
        
        Returns:
            Dictionary with status summary
        """
        summary = {
            "total_connections": len(self.connections),
            "connected": 0,
            "disconnected": 0,
            "reconnecting": 0,
            "error": 0,
            "unhealthy": 0,
            "connections": {}
        }
        
        for name, conn in self.connections.items():
            status = conn.status.value
            summary["connections"][name] = {
                "status": status,
                "latency_ms": round(conn.metrics.average_latency_ms, 2),
                "uptime_hours": round(conn.metrics.uptime_seconds / 3600, 2),
                "total_reconnects": conn.metrics.total_reconnects
            }
            
            if conn.status == ConnectionStatus.CONNECTED:
                summary["connected"] += 1
            elif conn.status == ConnectionStatus.DISCONNECTED:
                summary["disconnected"] += 1
            elif conn.status == ConnectionStatus.RECONNECTING:
                summary["reconnecting"] += 1
            elif conn.status == ConnectionStatus.ERROR:
                summary["error"] += 1
            elif conn.status == ConnectionStatus.UNHEALTHY:
                summary["unhealthy"] += 1
        
        return summary
