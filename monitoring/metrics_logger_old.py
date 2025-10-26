"""
Metrics logging to InfluxDB for Grafana visualization.

Metrics tracked:
- Equity curve
- P&L (realized and unrealized)
- Win rate
- Sharpe ratio
- Drawdown
- Position counts
- Trade statistics
"""

from typing import Dict, List, Optional
from datetime import datetime

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS


class MetricsLogger:
    """
    Metrics logger for AxiomFX system.
    
    Logs trading metrics to InfluxDB for visualization in Grafana.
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
        self.client = None
        self.write_api = None
        
        if self.enabled:
            self._connect()
    
    def _connect(self):
        """Connect to InfluxDB."""
        try:
            self.client = InfluxDBClient(
                url=self.url,
                token=self.token,
                org=self.org
            )
            
            self.write_api = self.client.write_api(write_options=SYNCHRONOUS)
            
            print(f"Connected to InfluxDB at {self.url}")
            
        except Exception as e:
            print(f"Failed to connect to InfluxDB: {e}")
            self.enabled = False
    
    def log_trade(self, trade_info: Dict):
        """
        Log a trade execution.
        
        Args:
            trade_info: Trade information dictionary
        """
        if not self.enabled:
            return
        
        point = (
            Point("trade")
            .tag("pair", trade_info.get("pair", ""))
            .tag("side", trade_info.get("side", ""))
            .tag("strategy", trade_info.get("strategy", ""))
            .field("entry_price", float(trade_info.get("entry_price", 0)))
            .field("size", float(trade_info.get("size", 0)))
            .field("stop_loss", float(trade_info.get("stop_loss", 0)))
            .field("take_profit", float(trade_info.get("take_profit", 0)))
            .field("risk_reward", float(trade_info.get("risk_reward", 0)))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log trade: {e}")
    
    def log_trade_close(self, trade_info: Dict):
        """
        Log a trade closure.
        
        Args:
            trade_info: Trade closure information
        """
        if not self.enabled:
            return
        
        point = (
            Point("trade_close")
            .tag("pair", trade_info.get("pair", ""))
            .tag("side", trade_info.get("side", ""))
            .tag("strategy", trade_info.get("strategy", ""))
            .tag("exit_reason", trade_info.get("exit_reason", ""))
            .field("exit_price", float(trade_info.get("exit_price", 0)))
            .field("pnl", float(trade_info.get("pnl", 0)))
            .field("return_pct", float(trade_info.get("return_pct", 0)))
            .field("hold_time_hours", float(trade_info.get("hold_time_hours", 0)))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log trade close: {e}")
    
    def log_account_metrics(self, metrics: Dict):
        """
        Log account-level metrics.
        
        Args:
            metrics: Account metrics dictionary
        """
        if not self.enabled:
            return
        
        point = (
            Point("account")
            .field("balance", float(metrics.get("balance", 0)))
            .field("equity", float(metrics.get("equity", 0)))
            .field("unrealized_pnl", float(metrics.get("unrealized_pnl", 0)))
            .field("realized_pnl", float(metrics.get("realized_pnl", 0)))
            .field("margin_used", float(metrics.get("margin_used", 0)))
            .field("open_positions", int(metrics.get("open_positions", 0)))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log account metrics: {e}")
    
    def log_performance_metrics(self, metrics: Dict):
        """
        Log performance metrics.
        
        Args:
            metrics: Performance metrics dictionary
        """
        if not self.enabled:
            return
        
        point = (
            Point("performance")
            .field("sharpe_ratio", float(metrics.get("sharpe_ratio", 0)))
            .field("sortino_ratio", float(metrics.get("sortino_ratio", 0)))
            .field("max_drawdown", float(metrics.get("max_drawdown", 0)))
            .field("win_rate", float(metrics.get("win_rate", 0)))
            .field("profit_factor", float(metrics.get("profit_factor", 0)))
            .field("total_trades", int(metrics.get("total_trades", 0)))
            .field("winning_trades", int(metrics.get("winning_trades", 0)))
            .field("losing_trades", int(metrics.get("losing_trades", 0)))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log performance metrics: {e}")
    
    def log_risk_metrics(self, metrics: Dict):
        """
        Log risk metrics.
        
        Args:
            metrics: Risk metrics dictionary
        """
        if not self.enabled:
            return
        
        point = (
            Point("risk")
            .tag("status", metrics.get("risk_status", "normal"))
            .field("daily_pnl", float(metrics.get("daily_pnl", 0)))
            .field("weekly_pnl", float(metrics.get("weekly_pnl", 0)))
            .field("monthly_pnl", float(metrics.get("monthly_pnl", 0)))
            .field("current_drawdown", float(metrics.get("current_drawdown", 0)))
            .field("consecutive_losses", int(metrics.get("consecutive_losses", 0)))
            .field("total_exposure", float(metrics.get("total_exposure", 0)))
            .field("leverage", float(metrics.get("leverage", 0)))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log risk metrics: {e}")
    
    def log_pair_metrics(self, pair: str, metrics: Dict):
        """
        Log pair-specific metrics.
        
        Args:
            pair: Trading pair
            metrics: Pair metrics dictionary
        """
        if not self.enabled:
            return
        
        point = (
            Point("pair_metrics")
            .tag("pair", pair)
            .field("spread", float(metrics.get("spread", 0)))
            .field("atr", float(metrics.get("atr", 0)))
            .field("volatility", float(metrics.get("volatility", 0)))
            .field("position_size", float(metrics.get("position_size", 0)))
            .field("unrealized_pnl", float(metrics.get("unrealized_pnl", 0)))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log pair metrics: {e}")
    
    def log_regime(self, pair: str, regime: str, confidence: float = 1.0):
        """
        Log market regime detection.
        
        Args:
            pair: Trading pair
            regime: Detected regime
            confidence: Regime confidence (0-1)
        """
        if not self.enabled:
            return
        
        point = (
            Point("regime")
            .tag("pair", pair)
            .tag("regime", regime)
            .field("confidence", float(confidence))
            .time(datetime.utcnow())
        )
        
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception as e:
            print(f"Failed to log regime: {e}")
    
    def close(self):
        """Close InfluxDB connection."""
        if self.client:
            self.client.close()
            print("InfluxDB connection closed")
