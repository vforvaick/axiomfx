"""
System Monitor for AxiomFX.

Monitors system health, resource usage, and connectivity.
"""

from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import asyncio
import logging
import psutil
import socket

logger = logging.getLogger(__name__)


@dataclass
class SystemMetrics:
    """System metrics snapshot."""
    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    memory_used_mb: float
    memory_available_mb: float
    disk_percent: float
    disk_used_gb: float
    disk_free_gb: float
    network_sent_mb: float
    network_recv_mb: float
    uptime_seconds: float


@dataclass
class ComponentHealth:
    """Component health status."""
    name: str
    healthy: bool
    last_check: datetime
    error_message: Optional[str] = None
    latency_ms: Optional[float] = None


class SystemMonitor:
    """
    Comprehensive system monitoring.
    
    Features:
    - CPU and memory monitoring
    - Disk space tracking
    - Network connectivity checks
    - Component health checks
    - Performance degradation detection
    """
    
    def __init__(self, config: Dict):
        """
        Initialize system monitor.
        
        Args:
            config: Monitor configuration
        """
        self.config = config
        
        self.check_interval = config.get("check_interval", 60)  # seconds
        self.alert_thresholds = config.get("thresholds", {
            "cpu_percent": 80.0,
            "memory_percent": 85.0,
            "disk_percent": 90.0,
            "latency_ms": 1000.0
        })
        
        # Metrics history
        self.metrics_history: List[SystemMetrics] = []
        self.max_history = 1440  # 24 hours at 1-minute intervals
        
        # Component health
        self.component_health: Dict[str, ComponentHealth] = {}
        
        # Start time
        self.start_time = datetime.now()
        
        # Background tasks
        self._monitor_task: Optional[asyncio.Task] = None
        self._running = False
        
        # Statistics
        self.stats = {
            "total_checks": 0,
            "failed_checks": 0,
            "alerts_generated": 0
        }
    
    async def start(self):
        """Start system monitoring."""
        self._running = True
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        logger.info("System monitor started")
    
    async def stop(self):
        """Stop system monitoring."""
        self._running = False
        
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        
        logger.info("System monitor stopped")
    
    async def _monitor_loop(self):
        """Main monitoring loop."""
        while self._running:
            try:
                # Collect metrics
                metrics = await self._collect_metrics()
                
                # Store metrics
                self.metrics_history.append(metrics)
                if len(self.metrics_history) > self.max_history:
                    self.metrics_history.pop(0)
                
                # Check thresholds
                await self._check_thresholds(metrics)
                
                self.stats["total_checks"] += 1
                
                # Wait for next check
                await asyncio.sleep(self.check_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitor loop: {e}")
                self.stats["failed_checks"] += 1
                await asyncio.sleep(self.check_interval)
    
    async def _collect_metrics(self) -> SystemMetrics:
        """Collect system metrics."""
        # CPU
        cpu_percent = psutil.cpu_percent(interval=1)
        
        # Memory
        memory = psutil.virtual_memory()
        memory_percent = memory.percent
        memory_used_mb = memory.used / 1024 / 1024
        memory_available_mb = memory.available / 1024 / 1024
        
        # Disk
        disk = psutil.disk_usage('/')
        disk_percent = disk.percent
        disk_used_gb = disk.used / 1024 / 1024 / 1024
        disk_free_gb = disk.free / 1024 / 1024 / 1024
        
        # Network
        net_io = psutil.net_io_counters()
        network_sent_mb = net_io.bytes_sent / 1024 / 1024
        network_recv_mb = net_io.bytes_recv / 1024 / 1024
        
        # Uptime
        uptime_seconds = (datetime.now() - self.start_time).total_seconds()
        
        return SystemMetrics(
            timestamp=datetime.now(),
            cpu_percent=cpu_percent,
            memory_percent=memory_percent,
            memory_used_mb=memory_used_mb,
            memory_available_mb=memory_available_mb,
            disk_percent=disk_percent,
            disk_used_gb=disk_used_gb,
            disk_free_gb=disk_free_gb,
            network_sent_mb=network_sent_mb,
            network_recv_mb=network_recv_mb,
            uptime_seconds=uptime_seconds
        )
    
    async def _check_thresholds(self, metrics: SystemMetrics):
        """Check if metrics exceed thresholds."""
        alerts = []
        
        # CPU check
        if metrics.cpu_percent > self.alert_thresholds["cpu_percent"]:
            alerts.append(f"High CPU usage: {metrics.cpu_percent:.1f}%")
        
        # Memory check
        if metrics.memory_percent > self.alert_thresholds["memory_percent"]:
            alerts.append(f"High memory usage: {metrics.memory_percent:.1f}%")
        
        # Disk check
        if metrics.disk_percent > self.alert_thresholds["disk_percent"]:
            alerts.append(f"Low disk space: {metrics.disk_free_gb:.1f}GB free")
        
        # Log alerts
        for alert in alerts:
            logger.warning(alert)
            self.stats["alerts_generated"] += 1
    
    async def check_component_health(
        self, 
        name: str, 
        check_func: callable
    ) -> ComponentHealth:
        """
        Check component health.
        
        Args:
            name: Component name
            check_func: Async function that returns True if healthy
            
        Returns:
            ComponentHealth status
        """
        start_time = datetime.now()
        
        try:
            # Run health check
            healthy = await check_func()
            
            # Calculate latency
            latency_ms = (datetime.now() - start_time).total_seconds() * 1000
            
            health = ComponentHealth(
                name=name,
                healthy=healthy,
                last_check=datetime.now(),
                latency_ms=latency_ms
            )
            
        except Exception as e:
            logger.error(f"Health check failed for {name}: {e}")
            
            health = ComponentHealth(
                name=name,
                healthy=False,
                last_check=datetime.now(),
                error_message=str(e)
            )
        
        # Store health status
        self.component_health[name] = health
        
        return health
    
    async def check_network_connectivity(self, host: str = "8.8.8.8", port: int = 53) -> bool:
        """Check network connectivity."""
        try:
            # Try to connect to DNS server
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except:
            return False
    
    async def check_database_connection(self, connection) -> bool:
        """Check database connection."""
        try:
            # Ping database
            if hasattr(connection, 'ping'):
                await connection.ping()
                return True
            return True
        except:
            return False
    
    async def check_broker_connection(self, broker_client) -> bool:
        """Check broker connection."""
        try:
            # Check broker connectivity
            if hasattr(broker_client, 'is_connected'):
                return await broker_client.is_connected()
            return True
        except:
            return False
    
    def get_current_metrics(self) -> Optional[SystemMetrics]:
        """Get most recent metrics."""
        if self.metrics_history:
            return self.metrics_history[-1]
        return None
    
    def get_metrics_history(self, hours: int = 1) -> List[SystemMetrics]:
        """Get metrics history for specified hours."""
        if not self.metrics_history:
            return []
        
        cutoff = datetime.now() - timedelta(hours=hours)
        return [m for m in self.metrics_history if m.timestamp > cutoff]
    
    def get_average_metrics(self, hours: int = 1) -> Dict:
        """Get average metrics over period."""
        history = self.get_metrics_history(hours)
        
        if not history:
            return {}
        
        return {
            "cpu_percent": sum(m.cpu_percent for m in history) / len(history),
            "memory_percent": sum(m.memory_percent for m in history) / len(history),
            "disk_percent": sum(m.disk_percent for m in history) / len(history),
            "count": len(history)
        }
    
    def get_component_health_summary(self) -> Dict:
        """Get summary of component health."""
        total = len(self.component_health)
        healthy = sum(1 for h in self.component_health.values() if h.healthy)
        
        return {
            "total_components": total,
            "healthy_components": healthy,
            "unhealthy_components": total - healthy,
            "components": {
                name: {
                    "healthy": health.healthy,
                    "last_check": health.last_check.isoformat(),
                    "latency_ms": health.latency_ms,
                    "error": health.error_message
                }
                for name, health in self.component_health.items()
            }
        }
    
    def detect_performance_degradation(self) -> bool:
        """Detect performance degradation."""
        # Check recent metrics vs historical average
        recent = self.get_average_metrics(hours=1)
        historical = self.get_average_metrics(hours=24)
        
        if not recent or not historical:
            return False
        
        # Check if recent metrics are significantly worse
        cpu_increase = recent["cpu_percent"] - historical["cpu_percent"]
        memory_increase = recent["memory_percent"] - historical["memory_percent"]
        
        # Degradation if >20% increase in CPU or memory
        if cpu_increase > 20 or memory_increase > 20:
            logger.warning(
                f"Performance degradation detected: "
                f"CPU +{cpu_increase:.1f}%, Memory +{memory_increase:.1f}%"
            )
            return True
        
        return False
    
    def get_uptime(self) -> timedelta:
        """Get system uptime."""
        return datetime.now() - self.start_time
    
    def get_stats(self) -> Dict:
        """Get monitor statistics."""
        current = self.get_current_metrics()
        
        return {
            **self.stats,
            "uptime_seconds": self.get_uptime().total_seconds(),
            "current_metrics": {
                "cpu_percent": current.cpu_percent if current else None,
                "memory_percent": current.memory_percent if current else None,
                "disk_percent": current.disk_percent if current else None,
            } if current else None,
            "component_health": self.get_component_health_summary()
        }
