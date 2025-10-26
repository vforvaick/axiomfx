"""
Grafana Dashboard Builder.

Generates Grafana dashboard JSON configuration for AxiomFX monitoring.
"""

from typing import Dict, List, Any, Optional
import json
from datetime import datetime


class DashboardBuilder:
    """
    Builds Grafana dashboard JSON configurations.
    
    Creates comprehensive dashboards for:
    - Equity curve and P&L
    - Trade statistics
    - Risk metrics
    - System health
    - Performance analytics
    """
    
    def __init__(self, datasource: str = "InfluxDB", bucket: str = "trading_metrics"):
        """
        Initialize dashboard builder.
        
        Args:
            datasource: Grafana datasource name
            bucket: InfluxDB bucket name
        """
        self.datasource = datasource
        self.bucket = bucket
    
    def build_main_dashboard(self) -> Dict:
        """Build main AxiomFX dashboard."""
        dashboard = {
            "annotations": {
                "list": [
                    {
                        "builtIn": 1,
                        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                        "enable": True,
                        "hide": True,
                        "iconColor": "rgba(0, 211, 255, 1)",
                        "name": "Annotations & Alerts",
                        "type": "dashboard"
                    }
                ]
            },
            "editable": True,
            "fiscalYearStartMonth": 0,
            "graphTooltip": 1,
            "id": None,
            "links": [],
            "liveNow": False,
            "panels": [],
            "refresh": "5s",
            "schemaVersion": 38,
            "style": "dark",
            "tags": ["axiomfx", "trading"],
            "templating": {"list": []},
            "time": {"from": "now-24h", "to": "now"},
            "timepicker": {},
            "timezone": "browser",
            "title": "AxiomFX Trading Dashboard",
            "uid": "axiomfx-main",
            "version": 1,
            "weekStart": ""
        }
        
        # Add panels
        panels = []
        panel_id = 1
        y_pos = 0
        
        # Row 1: Key Metrics (height 8)
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Current Equity",
            query=self._equity_query(),
            x=0, y=y_pos, w=6, h=8,
            unit="currencyUSD"
        ))
        panel_id += 1
        
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Today's P&L",
            query=self._daily_pnl_query(),
            x=6, y=y_pos, w=6, h=8,
            unit="currencyUSD",
            thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 0}]
        ))
        panel_id += 1
        
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Win Rate",
            query=self._win_rate_query(),
            x=12, y=y_pos, w=6, h=8,
            unit="percentunit",
            thresholds=[
                {"color": "red", "value": None},
                {"color": "yellow", "value": 0.5},
                {"color": "green", "value": 0.6}
            ]
        ))
        panel_id += 1
        
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Open Positions",
            query=self._open_positions_query(),
            x=18, y=y_pos, w=6, h=8,
            unit="short"
        ))
        panel_id += 1
        
        y_pos += 8
        
        # Row 2: Equity Curve (height 10)
        panels.append(self._create_timeseries_panel(
            id=panel_id,
            title="Equity Curve",
            queries=[self._equity_timeseries_query()],
            x=0, y=y_pos, w=24, h=10,
            unit="currencyUSD"
        ))
        panel_id += 1
        y_pos += 10
        
        # Row 3: Drawdown (height 8)
        panels.append(self._create_timeseries_panel(
            id=panel_id,
            title="Drawdown",
            queries=[self._drawdown_query()],
            x=0, y=y_pos, w=24, h=8,
            unit="percentunit"
        ))
        panel_id += 1
        y_pos += 8
        
        # Row 4: Performance Metrics (height 8)
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Sharpe Ratio",
            query=self._sharpe_ratio_query(),
            x=0, y=y_pos, w=6, h=8,
            unit="short"
        ))
        panel_id += 1
        
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Profit Factor",
            query=self._profit_factor_query(),
            x=6, y=y_pos, w=6, h=8,
            unit="short"
        ))
        panel_id += 1
        
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Max Drawdown",
            query=self._max_drawdown_query(),
            x=12, y=y_pos, w=6, h=8,
            unit="percentunit",
            thresholds=[
                {"color": "green", "value": None},
                {"color": "yellow", "value": 0.1},
                {"color": "red", "value": 0.15}
            ]
        ))
        panel_id += 1
        
        panels.append(self._create_stat_panel(
            id=panel_id,
            title="Total Trades",
            query=self._total_trades_query(),
            x=18, y=y_pos, w=6, h=8,
            unit="short"
        ))
        panel_id += 1
        y_pos += 8
        
        # Row 5: Risk Metrics (height 8)
        panels.append(self._create_gauge_panel(
            id=panel_id,
            title="Portfolio Exposure",
            query=self._exposure_query(),
            x=0, y=y_pos, w=6, h=8,
            min=0, max=1,
            unit="percentunit",
            thresholds=[
                {"color": "green", "value": 0},
                {"color": "yellow", "value": 0.5},
                {"color": "red", "value": 0.7}
            ]
        ))
        panel_id += 1
        
        panels.append(self._create_gauge_panel(
            id=panel_id,
            title="Portfolio Heat",
            query=self._portfolio_heat_query(),
            x=6, y=y_pos, w=6, h=8,
            min=0, max=0.2,
            unit="percentunit",
            thresholds=[
                {"color": "green", "value": 0},
                {"color": "yellow", "value": 0.1},
                {"color": "red", "value": 0.15}
            ]
        ))
        panel_id += 1
        
        panels.append(self._create_timeseries_panel(
            id=panel_id,
            title="Daily P&L",
            queries=[self._daily_pnl_timeseries_query()],
            x=12, y=y_pos, w=12, h=8,
            unit="currencyUSD"
        ))
        panel_id += 1
        y_pos += 8
        
        # Row 6: Trade Statistics (height 10)
        panels.append(self._create_table_panel(
            id=panel_id,
            title="Recent Trades",
            query=self._recent_trades_query(),
            x=0, y=y_pos, w=24, h=10
        ))
        panel_id += 1
        y_pos += 10
        
        # Row 7: Pair Performance (height 8)
        panels.append(self._create_bar_chart_panel(
            id=panel_id,
            title="P&L by Pair",
            query=self._pnl_by_pair_query(),
            x=0, y=y_pos, w=12, h=8,
            unit="currencyUSD"
        ))
        panel_id += 1
        
        panels.append(self._create_bar_chart_panel(
            id=panel_id,
            title="Win Rate by Pair",
            query=self._win_rate_by_pair_query(),
            x=12, y=y_pos, w=12, h=8,
            unit="percentunit"
        ))
        panel_id += 1
        y_pos += 8
        
        # Row 8: System Health (height 8)
        panels.append(self._create_timeseries_panel(
            id=panel_id,
            title="CPU Usage",
            queries=[self._cpu_usage_query()],
            x=0, y=y_pos, w=8, h=8,
            unit="percent"
        ))
        panel_id += 1
        
        panels.append(self._create_timeseries_panel(
            id=panel_id,
            title="Memory Usage",
            queries=[self._memory_usage_query()],
            x=8, y=y_pos, w=8, h=8,
            unit="percent"
        ))
        panel_id += 1
        
        panels.append(self._create_timeseries_panel(
            id=panel_id,
            title="Latency",
            queries=[self._latency_query()],
            x=16, y=y_pos, w=8, h=8,
            unit="ms"
        ))
        panel_id += 1
        
        dashboard["panels"] = panels
        
        return dashboard
    
    def _create_stat_panel(
        self,
        id: int,
        title: str,
        query: str,
        x: int,
        y: int,
        w: int,
        h: int,
        unit: str = "short",
        thresholds: List[Dict] = None
    ) -> Dict:
        """Create a stat panel."""
        if thresholds is None:
            thresholds = [{"color": "green", "value": None}]
        
        return {
            "datasource": {"type": "influxdb", "uid": self.datasource},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "thresholds"},
                    "mappings": [],
                    "thresholds": {"mode": "absolute", "steps": thresholds},
                    "unit": unit
                },
                "overrides": []
            },
            "gridPos": {"h": h, "w": w, "x": x, "y": y},
            "id": id,
            "options": {
                "colorMode": "value",
                "graphMode": "area",
                "justifyMode": "auto",
                "orientation": "auto",
                "reduceOptions": {
                    "values": False,
                    "calcs": ["lastNotNull"],
                    "fields": ""
                },
                "textMode": "auto"
            },
            "pluginVersion": "9.5.0",
            "targets": [
                {
                    "datasource": {"type": "influxdb", "uid": self.datasource},
                    "query": query,
                    "refId": "A"
                }
            ],
            "title": title,
            "type": "stat"
        }
    
    def _create_timeseries_panel(
        self,
        id: int,
        title: str,
        queries: List[str],
        x: int,
        y: int,
        w: int,
        h: int,
        unit: str = "short"
    ) -> Dict:
        """Create a time series panel."""
        targets = []
        for idx, query in enumerate(queries):
            targets.append({
                "datasource": {"type": "influxdb", "uid": self.datasource},
                "query": query,
                "refId": chr(65 + idx)  # A, B, C, etc.
            })
        
        return {
            "datasource": {"type": "influxdb", "uid": self.datasource},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "custom": {
                        "axisCenteredZero": False,
                        "axisColorMode": "text",
                        "axisLabel": "",
                        "axisPlacement": "auto",
                        "barAlignment": 0,
                        "drawStyle": "line",
                        "fillOpacity": 10,
                        "gradientMode": "none",
                        "hideFrom": {"tooltip": False, "viz": False, "legend": False},
                        "lineInterpolation": "linear",
                        "lineWidth": 2,
                        "pointSize": 5,
                        "scaleDistribution": {"type": "linear"},
                        "showPoints": "never",
                        "spanNulls": False,
                        "stacking": {"group": "A", "mode": "none"},
                        "thresholdsStyle": {"mode": "off"}
                    },
                    "mappings": [],
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [{"color": "green", "value": None}]
                    },
                    "unit": unit
                },
                "overrides": []
            },
            "gridPos": {"h": h, "w": w, "x": x, "y": y},
            "id": id,
            "options": {
                "legend": {
                    "calcs": [],
                    "displayMode": "list",
                    "placement": "bottom",
                    "showLegend": True
                },
                "tooltip": {"mode": "multi", "sort": "none"}
            },
            "targets": targets,
            "title": title,
            "type": "timeseries"
        }
    
    def _create_gauge_panel(
        self,
        id: int,
        title: str,
        query: str,
        x: int,
        y: int,
        w: int,
        h: int,
        min: float,
        max: float,
        unit: str = "short",
        thresholds: List[Dict] = None
    ) -> Dict:
        """Create a gauge panel."""
        if thresholds is None:
            thresholds = [{"color": "green", "value": 0}]
        
        return {
            "datasource": {"type": "influxdb", "uid": self.datasource},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "thresholds"},
                    "mappings": [],
                    "max": max,
                    "min": min,
                    "thresholds": {"mode": "absolute", "steps": thresholds},
                    "unit": unit
                },
                "overrides": []
            },
            "gridPos": {"h": h, "w": w, "x": x, "y": y},
            "id": id,
            "options": {
                "orientation": "auto",
                "reduceOptions": {
                    "values": False,
                    "calcs": ["lastNotNull"],
                    "fields": ""
                },
                "showThresholdLabels": False,
                "showThresholdMarkers": True
            },
            "pluginVersion": "9.5.0",
            "targets": [
                {
                    "datasource": {"type": "influxdb", "uid": self.datasource},
                    "query": query,
                    "refId": "A"
                }
            ],
            "title": title,
            "type": "gauge"
        }
    
    def _create_table_panel(
        self,
        id: int,
        title: str,
        query: str,
        x: int,
        y: int,
        w: int,
        h: int
    ) -> Dict:
        """Create a table panel."""
        return {
            "datasource": {"type": "influxdb", "uid": self.datasource},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "thresholds"},
                    "custom": {"align": "auto", "cellOptions": {"type": "auto"}, "inspect": False},
                    "mappings": [],
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [{"color": "green", "value": None}]
                    }
                },
                "overrides": []
            },
            "gridPos": {"h": h, "w": w, "x": x, "y": y},
            "id": id,
            "options": {
                "showHeader": True,
                "sortBy": []
            },
            "pluginVersion": "9.5.0",
            "targets": [
                {
                    "datasource": {"type": "influxdb", "uid": self.datasource},
                    "query": query,
                    "refId": "A"
                }
            ],
            "title": title,
            "type": "table"
        }
    
    def _create_bar_chart_panel(
        self,
        id: int,
        title: str,
        query: str,
        x: int,
        y: int,
        w: int,
        h: int,
        unit: str = "short"
    ) -> Dict:
        """Create a bar chart panel."""
        return {
            "datasource": {"type": "influxdb", "uid": self.datasource},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "custom": {
                        "axisCenteredZero": False,
                        "axisColorMode": "text",
                        "axisLabel": "",
                        "axisPlacement": "auto",
                        "fillOpacity": 80,
                        "gradientMode": "none",
                        "hideFrom": {"tooltip": False, "viz": False, "legend": False},
                        "lineWidth": 1,
                        "scaleDistribution": {"type": "linear"}
                    },
                    "mappings": [],
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [{"color": "green", "value": None}]
                    },
                    "unit": unit
                },
                "overrides": []
            },
            "gridPos": {"h": h, "w": w, "x": x, "y": y},
            "id": id,
            "options": {
                "barRadius": 0,
                "barWidth": 0.97,
                "groupWidth": 0.7,
                "legend": {"calcs": [], "displayMode": "list", "placement": "bottom", "showLegend": True},
                "orientation": "horizontal",
                "showValue": "auto",
                "stacking": "none",
                "tooltip": {"mode": "single", "sort": "none"},
                "xTickLabelRotation": 0,
                "xTickLabelSpacing": 0
            },
            "targets": [
                {
                    "datasource": {"type": "influxdb", "uid": self.datasource},
                    "query": query,
                    "refId": "A"
                }
            ],
            "title": title,
            "type": "barchart"
        }
    
    # ============= QUERY BUILDERS =============
    
    def _equity_query(self) -> str:
        """Query for current equity."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "account")
          |> filter(fn: (r) => r["_field"] == "equity")
          |> last()
        '''
    
    def _daily_pnl_query(self) -> str:
        """Query for today's P&L."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: today())
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> filter(fn: (r) => r["_field"] == "pnl")
          |> sum()
        '''
    
    def _win_rate_query(self) -> str:
        """Query for win rate."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "performance")
          |> filter(fn: (r) => r["_field"] == "win_rate")
          |> last()
        '''
    
    def _open_positions_query(self) -> str:
        """Query for open positions count."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "account")
          |> filter(fn: (r) => r["_field"] == "open_positions")
          |> last()
        '''
    
    def _equity_timeseries_query(self) -> str:
        """Query for equity curve time series."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "account")
          |> filter(fn: (r) => r["_field"] == "equity")
          |> aggregateWindow(every: 1h, fn: last, createEmpty: false)
        '''
    
    def _drawdown_query(self) -> str:
        """Query for drawdown."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "risk")
          |> filter(fn: (r) => r["_field"] == "current_drawdown")
          |> aggregateWindow(every: 1h, fn: last, createEmpty: false)
        '''
    
    def _sharpe_ratio_query(self) -> str:
        """Query for Sharpe ratio."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "performance")
          |> filter(fn: (r) => r["_field"] == "sharpe_ratio")
          |> last()
        '''
    
    def _profit_factor_query(self) -> str:
        """Query for profit factor."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "performance")
          |> filter(fn: (r) => r["_field"] == "profit_factor")
          |> last()
        '''
    
    def _max_drawdown_query(self) -> str:
        """Query for max drawdown."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "performance")
          |> filter(fn: (r) => r["_field"] == "max_drawdown")
          |> last()
        '''
    
    def _total_trades_query(self) -> str:
        """Query for total trades."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> count()
        '''
    
    def _exposure_query(self) -> str:
        """Query for portfolio exposure."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "risk")
          |> filter(fn: (r) => r["_field"] == "total_exposure")
          |> last()
        '''
    
    def _portfolio_heat_query(self) -> str:
        """Query for portfolio heat."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "risk")
          |> filter(fn: (r) => r["_field"] == "portfolio_heat")
          |> last()
        '''
    
    def _daily_pnl_timeseries_query(self) -> str:
        """Query for daily P&L time series."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> filter(fn: (r) => r["_field"] == "pnl")
          |> aggregateWindow(every: 1d, fn: sum, createEmpty: true)
        '''
    
    def _recent_trades_query(self) -> str:
        """Query for recent trades table."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -7d)
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
          |> sort(columns: ["_time"], desc: true)
          |> limit(n: 20)
        '''
    
    def _pnl_by_pair_query(self) -> str:
        """Query for P&L by pair."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> filter(fn: (r) => r["_field"] == "pnl")
          |> group(columns: ["pair"])
          |> sum()
        '''
    
    def _win_rate_by_pair_query(self) -> str:
        """Query for win rate by pair."""
        return f'''
        winning = from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> filter(fn: (r) => r["_field"] == "pnl")
          |> filter(fn: (r) => r["_value"] > 0)
          |> group(columns: ["pair"])
          |> count()
          |> rename(columns: {{_value: "wins"}})
        
        total = from(bucket: "{self.bucket}")
          |> range(start: -30d)
          |> filter(fn: (r) => r["_measurement"] == "trade_close")
          |> filter(fn: (r) => r["_field"] == "pnl")
          |> group(columns: ["pair"])
          |> count()
          |> rename(columns: {{_value: "total"}})
        
        join(tables: {{winning: winning, total: total}}, on: ["pair"])
          |> map(fn: (r) => ({{pair: r.pair, win_rate: float(v: r.wins) / float(v: r.total)}}))
        '''
    
    def _cpu_usage_query(self) -> str:
        """Query for CPU usage."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "system")
          |> filter(fn: (r) => r["_field"] == "cpu_percent")
          |> aggregateWindow(every: 1m, fn: mean, createEmpty: false)
        '''
    
    def _memory_usage_query(self) -> str:
        """Query for memory usage."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "system")
          |> filter(fn: (r) => r["_field"] == "memory_percent")
          |> aggregateWindow(every: 1m, fn: mean, createEmpty: false)
        '''
    
    def _latency_query(self) -> str:
        """Query for latency."""
        return f'''
        from(bucket: "{self.bucket}")
          |> range(start: -1h)
          |> filter(fn: (r) => r["_measurement"] == "latency")
          |> filter(fn: (r) => r["_field"] == "latency_ms")
          |> aggregateWindow(every: 1m, fn: mean, createEmpty: false)
        '''
    
    def export_dashboard(self, filepath: str):
        """
        Export dashboard to JSON file.
        
        Args:
            filepath: Path to save dashboard JSON
        """
        dashboard = self.build_main_dashboard()
        
        with open(filepath, 'w') as f:
            json.dump(dashboard, f, indent=2)
        
        print(f"Dashboard exported to {filepath}")


if __name__ == "__main__":
    # Example usage
    builder = DashboardBuilder(datasource="InfluxDB", bucket="trading_metrics")
    builder.export_dashboard("grafana/dashboards/axiomfx.json")
