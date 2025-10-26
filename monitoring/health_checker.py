"""
Health Checker for AxiomFX.

Performs periodic health checks and auto-recovery actions.
"""

from typing import Dict, List, Optional, Callable, Awaitable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import asyncio
import logging

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health status levels."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class HealthCheck:
    """Health check definition."""
    name: str
    check_func: Callable[[], Awaitable[bool]]
    interval: int = 60  # seconds
    timeout: int = 10  # seconds
    required: bool = True
    recovery_func: Optional[Callable[[], Awaitable[bool]]] = None
    last_check: Optional[datetime] = None
    last_status: HealthStatus = HealthStatus.UNKNOWN
    failure_count: int = 0
    max_failures: int = 3


@dataclass
class ComponentHealth:
    """Component health status."""
    name: str
    status: HealthStatus
    last_check: datetime
    last_success: Optional[datetime] = None
    failure_count: int = 0
    error_message: Optional[str] = None
    metrics: Dict = field(default_factory=dict)


class HealthChecker:
    """
    Comprehensive health checking system.
    
    Features:
    - Periodic health checks
    - Component dependency tracking
    - Auto-recovery actions
    - Health score calculation
    - Freshness checks
    """
    
    def __init__(self, config: Dict):
        """
        Initialize health checker.
        
        Args:
            config: Health checker configuration
        """
        self.config = config
        
        self.check_interval = config.get("check_interval", 60)  # seconds
        self.auto_recovery = config.get("auto_recovery", True)
        
        # Health checks
        self.checks: Dict[str, HealthCheck] = {}
        
        # Component health
        self.component_health: Dict[str, ComponentHealth] = {}
        
        # Dependencies
        self.dependencies: Dict[str, List[str]] = {}
        
        # Background tasks
        self._checker_task: Optional[asyncio.Task] = None
        self._running = False
        
        # Statistics
        self.stats = {
            "total_checks": 0,
            "failed_checks": 0,
            "recovery_attempts": 0,
            "successful_recoveries": 0
        }
        
        # Register default checks
        self._register_default_checks()
    
    def _register_default_checks(self):
        """Register default health checks."""
        # System check
        self.register_check(HealthCheck(
            name="system_resources",
            check_func=self._check_system_resources,
            interval=60,
            required=True
        ))
        
        # Database check (placeholder)
        self.register_check(HealthCheck(
            name="database",
            check_func=self._check_database,
            interval=60,
            required=True
        ))
        
        # Broker connection check (placeholder)
        self.register_check(HealthCheck(
            name="broker_connection",
            check_func=self._check_broker_connection,
            interval=30,
            required=True
        ))
        
        # Data freshness check
        self.register_check(HealthCheck(
            name="data_freshness",
            check_func=self._check_data_freshness,
            interval=60,
            required=True
        ))
    
    async def start(self):
        """Start health checker."""
        self._running = True
        self._checker_task = asyncio.create_task(self._check_loop())
        logger.info("Health checker started")
    
    async def stop(self):
        """Stop health checker."""
        self._running = False
        
        if self._checker_task:
            self._checker_task.cancel()
            try:
                await self._checker_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Health checker stopped")
    
    def register_check(self, check: HealthCheck):
        """Register health check."""
        self.checks[check.name] = check
        logger.info(f"Health check registered: {check.name}")
    
    def register_dependency(self, component: str, dependencies: List[str]):
        """Register component dependencies."""
        self.dependencies[component] = dependencies
        logger.info(f"Dependencies registered for {component}: {dependencies}")
    
    async def _check_loop(self):
        """Main health check loop."""
        while self._running:
            try:
                # Run all checks
                await self._run_all_checks()
                
                # Wait for next check
                await asyncio.sleep(self.check_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in health check loop: {e}")
                await asyncio.sleep(self.check_interval)
    
    async def _run_all_checks(self):
        """Run all health checks."""
        for check in self.checks.values():
            # Check if it's time to run this check
            if check.last_check:
                elapsed = (datetime.now() - check.last_check).total_seconds()
                if elapsed < check.interval:
                    continue
            
            # Run check
            await self._run_check(check)
    
    async def _run_check(self, check: HealthCheck):
        """Run individual health check."""
        self.stats["total_checks"] += 1
        check.last_check = datetime.now()
        
        try:
            # Run check with timeout
            result = await asyncio.wait_for(
                check.check_func(),
                timeout=check.timeout
            )
            
            if result:
                # Check passed
                check.last_status = HealthStatus.HEALTHY
                check.failure_count = 0
                
                # Update component health
                self.component_health[check.name] = ComponentHealth(
                    name=check.name,
                    status=HealthStatus.HEALTHY,
                    last_check=datetime.now(),
                    last_success=datetime.now()
                )
                
            else:
                # Check failed
                check.failure_count += 1
                self.stats["failed_checks"] += 1
                
                # Determine status
                if check.failure_count >= check.max_failures:
                    check.last_status = HealthStatus.UNHEALTHY
                else:
                    check.last_status = HealthStatus.DEGRADED
                
                # Update component health
                self.component_health[check.name] = ComponentHealth(
                    name=check.name,
                    status=check.last_status,
                    last_check=datetime.now(),
                    failure_count=check.failure_count,
                    error_message=f"Check failed {check.failure_count} times"
                )
                
                logger.warning(
                    f"Health check failed: {check.name} "
                    f"({check.failure_count}/{check.max_failures})"
                )
                
                # Attempt recovery if enabled
                if self.auto_recovery and check.recovery_func:
                    await self._attempt_recovery(check)
            
        except asyncio.TimeoutError:
            logger.error(f"Health check timed out: {check.name}")
            check.failure_count += 1
            check.last_status = HealthStatus.DEGRADED
            
            self.component_health[check.name] = ComponentHealth(
                name=check.name,
                status=HealthStatus.DEGRADED,
                last_check=datetime.now(),
                failure_count=check.failure_count,
                error_message="Check timed out"
            )
            
        except Exception as e:
            logger.error(f"Error running health check {check.name}: {e}")
            check.failure_count += 1
            check.last_status = HealthStatus.UNHEALTHY
            
            self.component_health[check.name] = ComponentHealth(
                name=check.name,
                status=HealthStatus.UNHEALTHY,
                last_check=datetime.now(),
                failure_count=check.failure_count,
                error_message=str(e)
            )
    
    async def _attempt_recovery(self, check: HealthCheck):
        """Attempt to recover from check failure."""
        if not check.recovery_func:
            return
        
        self.stats["recovery_attempts"] += 1
        
        try:
            logger.info(f"Attempting recovery for {check.name}")
            
            success = await asyncio.wait_for(
                check.recovery_func(),
                timeout=30
            )
            
            if success:
                logger.info(f"Recovery successful for {check.name}")
                check.failure_count = 0
                check.last_status = HealthStatus.HEALTHY
                self.stats["successful_recoveries"] += 1
            else:
                logger.warning(f"Recovery failed for {check.name}")
            
        except Exception as e:
            logger.error(f"Error during recovery for {check.name}: {e}")
    
    async def check_component(self, name: str) -> ComponentHealth:
        """
        Check specific component health.
        
        Args:
            name: Component name
            
        Returns:
            ComponentHealth status
        """
        if name in self.checks:
            await self._run_check(self.checks[name])
        
        return self.component_health.get(
            name,
            ComponentHealth(
                name=name,
                status=HealthStatus.UNKNOWN,
                last_check=datetime.now()
            )
        )
    
    def get_overall_health(self) -> HealthStatus:
        """Get overall system health status."""
        if not self.component_health:
            return HealthStatus.UNKNOWN
        
        # Check required components
        required_checks = [c for c in self.checks.values() if c.required]
        required_health = [
            self.component_health.get(c.name)
            for c in required_checks
            if c.name in self.component_health
        ]
        
        if not required_health:
            return HealthStatus.UNKNOWN
        
        # If any required component is unhealthy, system is unhealthy
        if any(h.status == HealthStatus.UNHEALTHY for h in required_health):
            return HealthStatus.UNHEALTHY
        
        # If any required component is degraded, system is degraded
        if any(h.status == HealthStatus.DEGRADED for h in required_health):
            return HealthStatus.DEGRADED
        
        # All required components healthy
        return HealthStatus.HEALTHY
    
    def calculate_health_score(self) -> float:
        """
        Calculate overall health score (0-100).
        
        Returns:
            Health score between 0 and 100
        """
        if not self.component_health:
            return 0.0
        
        scores = []
        weights = []
        
        for check_name, health in self.component_health.items():
            check = self.checks.get(check_name)
            weight = 1.0 if (check and check.required) else 0.5
            
            # Calculate component score
            if health.status == HealthStatus.HEALTHY:
                score = 100.0
            elif health.status == HealthStatus.DEGRADED:
                score = 50.0
            elif health.status == HealthStatus.UNHEALTHY:
                score = 0.0
            else:  # UNKNOWN
                score = 25.0
            
            scores.append(score)
            weights.append(weight)
        
        # Weighted average
        if sum(weights) > 0:
            return sum(s * w for s, w in zip(scores, weights)) / sum(weights)
        
        return 0.0
    
    def get_health_summary(self) -> Dict:
        """Get comprehensive health summary."""
        overall_status = self.get_overall_health()
        health_score = self.calculate_health_score()
        
        component_statuses = {
            name: {
                "status": health.status.value,
                "last_check": health.last_check.isoformat(),
                "failure_count": health.failure_count,
                "error": health.error_message,
                "metrics": health.metrics
            }
            for name, health in self.component_health.items()
        }
        
        return {
            "overall_status": overall_status.value,
            "health_score": health_score,
            "components": component_statuses,
            "statistics": self.stats.copy()
        }
    
    def check_dependencies(self, component: str) -> bool:
        """Check if component dependencies are healthy."""
        if component not in self.dependencies:
            return True
        
        for dep in self.dependencies[component]:
            if dep not in self.component_health:
                return False
            
            if self.component_health[dep].status != HealthStatus.HEALTHY:
                return False
        
        return True
    
    # ============= DEFAULT CHECK IMPLEMENTATIONS =============
    
    async def _check_system_resources(self) -> bool:
        """Check system resources."""
        try:
            import psutil
            
            # Check CPU
            cpu_percent = psutil.cpu_percent(interval=1)
            if cpu_percent > 90:
                logger.warning(f"High CPU usage: {cpu_percent}%")
                return False
            
            # Check memory
            memory = psutil.virtual_memory()
            if memory.percent > 90:
                logger.warning(f"High memory usage: {memory.percent}%")
                return False
            
            # Check disk
            disk = psutil.disk_usage('/')
            if disk.percent > 95:
                logger.warning(f"Low disk space: {disk.free / 1024**3:.1f}GB free")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error checking system resources: {e}")
            return False
    
    async def _check_database(self) -> bool:
        """Check database connection."""
        # Placeholder - implement with actual database
        try:
            # Check database connectivity
            # db.ping()
            return True
        except:
            return False
    
    async def _check_broker_connection(self) -> bool:
        """Check broker connection."""
        # Placeholder - implement with actual broker client
        try:
            # Check broker connectivity
            # broker.is_connected()
            return True
        except:
            return False
    
    async def _check_data_freshness(self) -> bool:
        """Check if data is fresh."""
        # Placeholder - implement with actual data manager
        try:
            # Check last data update time
            # If data is older than threshold, return False
            return True
        except:
            return False
    
    def get_stats(self) -> Dict:
        """Get health checker statistics."""
        return {
            **self.stats,
            "health_score": self.calculate_health_score(),
            "overall_status": self.get_overall_health().value,
            "total_components": len(self.component_health),
            "healthy_components": sum(
                1 for h in self.component_health.values()
                if h.status == HealthStatus.HEALTHY
            )
        }
