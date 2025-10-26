"""
AxiomFX InfluxDB Configuration
Python client configuration for writing and reading time-series metrics
"""

import os
from dataclasses import dataclass
from typing import Dict, List, Optional
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS, ASYNCHRONOUS


@dataclass
class InfluxDBConfig:
    """InfluxDB connection configuration"""
    url: str = os.getenv("INFLUXDB_URL", "http://localhost:8086")
    token: str = os.getenv("INFLUXDB_TOKEN", "")
    org: str = os.getenv("INFLUXDB_ORG", "axiomfx")
    bucket_short: str = "axiomfx_metrics"  # 30-day retention
    bucket_long: str = "axiomfx_metrics_long"  # 2-year retention
    bucket_system: str = "axiomfx_system"  # 7-day retention
    timeout: int = 10000  # milliseconds
    verify_ssl: bool = True


# Measurement names (consistent naming convention)
class Measurements:
    TRADING_METRICS = "trading_metrics"
    EXECUTION_METRICS = "execution_metrics"
    RISK_METRICS = "risk_metrics"
    SYSTEM_METRICS = "system_metrics"
    MARKET_METRICS = "market_metrics"
    PERFORMANCE_INDICATORS = "performance_indicators"


# Field names for each measurement
class TradingFields:
    """Fields for trading_metrics measurement"""
    PNL_USD = "pnl_usd"
    PNL_PIPS = "pnl_pips"
    WIN_RATE = "win_rate"
    PROFIT_FACTOR = "profit_factor"
    SHARPE_RATIO = "sharpe_ratio"
    DRAWDOWN_PERCENT = "drawdown_percent"
    DRAWDOWN_USD = "drawdown_usd"
    TRADE_COUNT = "trade_count"
    OPEN_POSITIONS = "open_positions"
    TOTAL_EXPOSURE_USD = "total_exposure_usd"
    EQUITY = "equity"
    BALANCE = "balance"
    DAILY_RETURN_PERCENT = "daily_return_percent"


class ExecutionFields:
    """Fields for execution_metrics measurement"""
    FILL_TIME_MS = "fill_time_ms"
    SLIPPAGE_PIPS = "slippage_pips"
    SPREAD_PIPS = "spread_pips"
    REJECTED_ORDERS = "rejected_orders"
    FILL_RATE = "fill_rate"
    LATENCY_MS = "latency_ms"


class RiskFields:
    """Fields for risk_metrics measurement"""
    VAR_95 = "var_95"
    CVAR_95 = "cvar_95"
    MAX_POSITION_SIZE = "max_position_size"
    TOTAL_RISK_EXPOSURE = "total_risk_exposure"
    LEVERAGE = "leverage"
    CORRELATION_RISK = "correlation_risk"
    UNDERWATER_DAYS = "underwater_days"


class SystemFields:
    """Fields for system_metrics measurement"""
    CPU_PERCENT = "cpu_percent"
    MEMORY_MB = "memory_mb"
    DISK_IO_MB = "disk_io_mb"
    NETWORK_IO_MB = "network_io_mb"
    ERROR_COUNT = "error_count"
    UPTIME_SECONDS = "uptime_seconds"


# Common tags (for filtering and grouping)
class Tags:
    """Standard tags for all measurements"""
    STRATEGY = "strategy"
    PAIR = "pair"
    TIMEFRAME = "timeframe"
    ENVIRONMENT = "environment"  # paper, live
    BROKER = "broker"
    ORDER_TYPE = "order_type"
    SIDE = "side"
    COMPONENT = "component"
    HOST = "host"
    RISK_TYPE = "risk_type"


class InfluxDBWriter:
    """
    InfluxDB writer for AxiomFX metrics
    Handles writing time-series data with proper tags and fields
    """
    
    def __init__(self, config: Optional[InfluxDBConfig] = None):
        self.config = config or InfluxDBConfig()
        self.client = InfluxDBClient(
            url=self.config.url,
            token=self.config.token,
            org=self.config.org,
            timeout=self.config.timeout,
            verify_ssl=self.config.verify_ssl
        )
        self.write_api = self.client.write_api(write_options=ASYNCHRONOUS)
    
    def write_trading_metric(
        self,
        strategy: str,
        pair: str,
        fields: Dict[str, float],
        environment: str = "paper",
        tags: Optional[Dict[str, str]] = None,
        bucket: Optional[str] = None
    ):
        """
        Write trading metrics (P&L, drawdown, win rate, etc.)
        
        Args:
            strategy: Strategy name (e.g., "confluence_flow")
            pair: Trading pair (e.g., "EURUSD")
            fields: Metric fields (e.g., {"pnl_usd": 125.50, "win_rate": 0.65})
            environment: "paper" or "live"
            tags: Additional tags
            bucket: Override default bucket
        """
        point = Point(Measurements.TRADING_METRICS)
        point.tag(Tags.STRATEGY, strategy)
        point.tag(Tags.PAIR, pair)
        point.tag(Tags.ENVIRONMENT, environment)
        
        if tags:
            for key, value in tags.items():
                point.tag(key, value)
        
        for field_name, value in fields.items():
            point.field(field_name, value)
        
        bucket = bucket or self.config.bucket_short
        self.write_api.write(bucket=bucket, org=self.config.org, record=point)
    
    def write_execution_metric(
        self,
        broker: str,
        pair: str,
        order_type: str,
        side: str,
        fields: Dict[str, float],
        tags: Optional[Dict[str, str]] = None
    ):
        """
        Write execution quality metrics (slippage, fill time, latency)
        
        Args:
            broker: Broker name (e.g., "OANDA", "IBKR")
            pair: Trading pair
            order_type: "market", "limit", "stop"
            side: "buy" or "sell"
            fields: Metric fields (e.g., {"slippage_pips": 0.2, "fill_time_ms": 150})
            tags: Additional tags
        """
        point = Point(Measurements.EXECUTION_METRICS)
        point.tag(Tags.BROKER, broker)
        point.tag(Tags.PAIR, pair)
        point.tag(Tags.ORDER_TYPE, order_type)
        point.tag(Tags.SIDE, side)
        
        if tags:
            for key, value in tags.items():
                point.tag(key, value)
        
        for field_name, value in fields.items():
            point.field(field_name, value)
        
        self.write_api.write(
            bucket=self.config.bucket_short,
            org=self.config.org,
            record=point
        )
    
    def write_risk_metric(
        self,
        strategy: str,
        pair: str,
        risk_type: str,
        fields: Dict[str, float],
        tags: Optional[Dict[str, str]] = None
    ):
        """
        Write risk metrics (VaR, CVaR, exposure, leverage)
        
        Args:
            strategy: Strategy name
            pair: Trading pair (or "portfolio" for aggregate)
            risk_type: "position", "portfolio", "market"
            fields: Metric fields (e.g., {"var_95": 250.0, "leverage": 2.5})
            tags: Additional tags
        """
        point = Point(Measurements.RISK_METRICS)
        point.tag(Tags.STRATEGY, strategy)
        point.tag(Tags.PAIR, pair)
        point.tag(Tags.RISK_TYPE, risk_type)
        
        if tags:
            for key, value in tags.items():
                point.tag(key, value)
        
        for field_name, value in fields.items():
            point.field(field_name, value)
        
        self.write_api.write(
            bucket=self.config.bucket_short,
            org=self.config.org,
            record=point
        )
    
    def write_system_metric(
        self,
        component: str,
        fields: Dict[str, float],
        host: str = "localhost",
        tags: Optional[Dict[str, str]] = None
    ):
        """
        Write system health metrics (CPU, memory, errors)
        
        Args:
            component: Component name (e.g., "executor", "backtester")
            fields: Metric fields (e.g., {"cpu_percent": 45.2, "memory_mb": 512})
            host: Hostname
            tags: Additional tags
        """
        point = Point(Measurements.SYSTEM_METRICS)
        point.tag(Tags.COMPONENT, component)
        point.tag(Tags.HOST, host)
        
        if tags:
            for key, value in tags.items():
                point.tag(key, value)
        
        for field_name, value in fields.items():
            point.field(field_name, value)
        
        self.write_api.write(
            bucket=self.config.bucket_system,
            org=self.config.org,
            record=point
        )
    
    def flush(self):
        """Flush pending writes"""
        self.write_api.flush()
    
    def close(self):
        """Close client connection"""
        self.write_api.close()
        self.client.close()


class InfluxDBReader:
    """
    InfluxDB reader for querying time-series metrics
    """
    
    def __init__(self, config: Optional[InfluxDBConfig] = None):
        self.config = config or InfluxDBConfig()
        self.client = InfluxDBClient(
            url=self.config.url,
            token=self.config.token,
            org=self.config.org,
            timeout=self.config.timeout,
            verify_ssl=self.config.verify_ssl
        )
        self.query_api = self.client.query_api()
    
    def query_trading_metrics(
        self,
        strategy: Optional[str] = None,
        pair: Optional[str] = None,
        start: str = "-1h",
        stop: Optional[str] = None,
        fields: Optional[List[str]] = None
    ):
        """
        Query trading metrics
        
        Args:
            strategy: Filter by strategy (optional)
            pair: Filter by pair (optional)
            start: Start time (e.g., "-1h", "-24h", "2024-10-01T00:00:00Z")
            stop: Stop time (optional, default: now)
            fields: List of fields to query (optional, default: all)
        
        Returns:
            List of FluxRecord objects
        """
        query = f'''
        from(bucket: "{self.config.bucket_short}")
          |> range(start: {start}{f", stop: {stop}" if stop else ""})
          |> filter(fn: (r) => r["_measurement"] == "{Measurements.TRADING_METRICS}")
        '''
        
        if strategy:
            query += f'\n  |> filter(fn: (r) => r["{Tags.STRATEGY}"] == "{strategy}")'
        
        if pair:
            query += f'\n  |> filter(fn: (r) => r["{Tags.PAIR}"] == "{pair}")'
        
        if fields:
            field_filter = ' or '.join([f'r["_field"] == "{f}"' for f in fields])
            query += f'\n  |> filter(fn: (r) => {field_filter})'
        
        return self.query_api.query(query, org=self.config.org)
    
    def query_latest_equity(self) -> float:
        """Get latest equity value"""
        query = f'''
        from(bucket: "{self.config.bucket_short}")
          |> range(start: -5m)
          |> filter(fn: (r) => r["_measurement"] == "{Measurements.TRADING_METRICS}")
          |> filter(fn: (r) => r["_field"] == "{TradingFields.EQUITY}")
          |> last()
        '''
        result = self.query_api.query(query, org=self.config.org)
        if result and len(result) > 0 and len(result[0].records) > 0:
            return result[0].records[0].get_value()
        return 0.0
    
    def query_current_drawdown(self) -> float:
        """Get current drawdown percentage"""
        query = f'''
        from(bucket: "{self.config.bucket_short}")
          |> range(start: -5m)
          |> filter(fn: (r) => r["_measurement"] == "{Measurements.TRADING_METRICS}")
          |> filter(fn: (r) => r["_field"] == "{TradingFields.DRAWDOWN_PERCENT}")
          |> last()
        '''
        result = self.query_api.query(query, org=self.config.org)
        if result and len(result) > 0 and len(result[0].records) > 0:
            return result[0].records[0].get_value()
        return 0.0
    
    def query_hourly_pnl(self, hours: int = 24) -> List[Dict]:
        """
        Get hourly P&L for last N hours
        
        Returns:
            List of dicts with timestamp and P&L values
        """
        query = f'''
        from(bucket: "{self.config.bucket_short}")
          |> range(start: -{hours}h)
          |> filter(fn: (r) => r["_measurement"] == "{Measurements.TRADING_METRICS}")
          |> filter(fn: (r) => r["_field"] == "{TradingFields.PNL_USD}")
          |> aggregateWindow(every: 1h, fn: sum)
          |> yield(name: "hourly_pnl")
        '''
        result = self.query_api.query(query, org=self.config.org)
        
        pnl_data = []
        for table in result:
            for record in table.records:
                pnl_data.append({
                    "timestamp": record.get_time(),
                    "pnl": record.get_value(),
                    "pair": record.values.get(Tags.PAIR),
                    "strategy": record.values.get(Tags.STRATEGY)
                })
        
        return pnl_data
    
    def query_average_slippage(
        self,
        broker: Optional[str] = None,
        hours: int = 24
    ) -> float:
        """Get average slippage for broker over time period"""
        query = f'''
        from(bucket: "{self.config.bucket_short}")
          |> range(start: -{hours}h)
          |> filter(fn: (r) => r["_measurement"] == "{Measurements.EXECUTION_METRICS}")
          |> filter(fn: (r) => r["_field"] == "{ExecutionFields.SLIPPAGE_PIPS}")
        '''
        
        if broker:
            query += f'\n  |> filter(fn: (r) => r["{Tags.BROKER}"] == "{broker}")'
        
        query += '\n  |> mean()'
        
        result = self.query_api.query(query, org=self.config.org)
        if result and len(result) > 0 and len(result[0].records) > 0:
            return result[0].records[0].get_value()
        return 0.0
    
    def close(self):
        """Close client connection"""
        self.client.close()


# Usage Examples
if __name__ == "__main__":
    # Initialize writer
    config = InfluxDBConfig(
        url="http://localhost:8086",
        token="your_token_here",
        org="axiomfx"
    )
    
    writer = InfluxDBWriter(config)
    
    # Example 1: Write trading metrics
    writer.write_trading_metric(
        strategy="confluence_flow",
        pair="EURUSD",
        fields={
            TradingFields.PNL_USD: 125.50,
            TradingFields.WIN_RATE: 0.65,
            TradingFields.SHARPE_RATIO: 1.85,
            TradingFields.DRAWDOWN_PERCENT: 5.2,
            TradingFields.OPEN_POSITIONS: 3
        },
        environment="paper"
    )
    
    # Example 2: Write execution metrics
    writer.write_execution_metric(
        broker="OANDA",
        pair="EURUSD",
        order_type="market",
        side="buy",
        fields={
            ExecutionFields.SLIPPAGE_PIPS: 0.3,
            ExecutionFields.FILL_TIME_MS: 120,
            ExecutionFields.SPREAD_PIPS: 0.8
        }
    )
    
    # Example 3: Write risk metrics
    writer.write_risk_metric(
        strategy="confluence_flow",
        pair="portfolio",
        risk_type="portfolio",
        fields={
            RiskFields.VAR_95: 250.0,
            RiskFields.TOTAL_RISK_EXPOSURE: 1500.0,
            RiskFields.LEVERAGE: 2.0
        }
    )
    
    # Example 4: Write system metrics
    writer.write_system_metric(
        component="executor",
        fields={
            SystemFields.CPU_PERCENT: 35.2,
            SystemFields.MEMORY_MB: 512,
            SystemFields.ERROR_COUNT: 0
        },
        host="trading-server-01"
    )
    
    writer.flush()
    writer.close()
    
    # Initialize reader
    reader = InfluxDBReader(config)
    
    # Example 5: Query latest equity
    equity = reader.query_latest_equity()
    print(f"Current equity: ${equity:.2f}")
    
    # Example 6: Query current drawdown
    drawdown = reader.query_current_drawdown()
    print(f"Current drawdown: {drawdown:.2f}%")
    
    # Example 7: Query hourly P&L
    hourly_pnl = reader.query_hourly_pnl(hours=24)
    for entry in hourly_pnl:
        print(f"{entry['timestamp']}: {entry['pnl']:.2f} USD ({entry['pair']})")
    
    # Example 8: Query average slippage
    avg_slippage = reader.query_average_slippage(broker="OANDA", hours=24)
    print(f"Average slippage (OANDA, 24h): {avg_slippage:.3f} pips")
    
    reader.close()
