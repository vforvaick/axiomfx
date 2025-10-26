# AxiomFX Data Access Layer (DAL) Design

## Overview

The Data Access Layer provides a clean, type-safe interface between the application logic and the underlying databases (PostgreSQL, InfluxDB, Redis, Parquet). This design follows the Repository pattern with async support for optimal performance.

---

## 1. Architecture Principles

### Design Goals

✅ **Separation of Concerns**: Business logic doesn't know about SQL or database details
✅ **Type Safety**: Pydantic models for validation and type hints
✅ **Async/Await**: Non-blocking I/O for high throughput
✅ **Connection Pooling**: Efficient resource management
✅ **Error Handling**: Graceful degradation and retries
✅ **Testability**: Easy to mock for unit tests
✅ **Performance**: Batch operations, prepared statements, caching

---

## 2. Repository Pattern Structure

### Directory Layout

```
core/
├── data_access/
│   ├── __init__.py
│   ├── models.py              # Pydantic models
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── base.py            # Abstract base repository
│   │   ├── trade_repository.py
│   │   ├── signal_repository.py
│   │   ├── position_repository.py
│   │   ├── order_repository.py
│   │   ├── equity_repository.py
│   │   ├── performance_repository.py
│   │   └── historical_data_repository.py
│   ├── database.py            # Database connection management
│   ├── cache.py               # Redis cache manager
│   └── metrics.py             # InfluxDB metrics writer
└── config/
    └── database_config.py     # Configuration
```

---

## 3. Pydantic Models

### models.py

```python
"""
Data models for AxiomFX entities
Using Pydantic for validation and serialization
"""

from datetime import datetime
from typing import Optional, Dict, Any, Literal
from decimal import Decimal
from pydantic import BaseModel, Field, validator


class TradeCreate(BaseModel):
    """Model for creating a new trade"""
    pair: str = Field(..., max_length=10)
    strategy: str = Field(..., max_length=50)
    entry_time: datetime
    entry_price: Decimal = Field(..., decimal_places=5)
    side: Literal["long", "short"]
    position_size: Decimal = Field(..., gt=0)
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    entry_reason: Optional[str] = None
    regime_state: Optional[str] = None
    indicators: Optional[Dict[str, Any]] = None
    market_context: Optional[Dict[str, Any]] = None
    
    @validator('stop_loss')
    def validate_stop_loss(cls, v, values):
        if v is not None and 'side' in values and 'entry_price' in values:
            if values['side'] == 'long' and v >= values['entry_price']:
                raise ValueError("Stop loss must be below entry price for long positions")
            if values['side'] == 'short' and v <= values['entry_price']:
                raise ValueError("Stop loss must be above entry price for short positions")
        return v


class TradeUpdate(BaseModel):
    """Model for updating an existing trade"""
    exit_time: Optional[datetime] = None
    exit_price: Optional[Decimal] = None
    pnl_usd: Optional[Decimal] = None
    pnl_pips: Optional[Decimal] = None
    pnl_percent: Optional[Decimal] = None
    exit_reason: Optional[str] = None
    status: Optional[Literal["open", "closed", "cancelled"]] = None
    slippage_exit: Optional[Decimal] = None


class Trade(BaseModel):
    """Complete trade model"""
    trade_id: int
    pair: str
    strategy: str
    entry_time: datetime
    exit_time: Optional[datetime]
    entry_price: Decimal
    exit_price: Optional[Decimal]
    side: str
    position_size: Decimal
    stop_loss: Optional[Decimal]
    take_profit: Optional[Decimal]
    pnl_usd: Optional[Decimal]
    pnl_pips: Optional[Decimal]
    status: str
    entry_reason: Optional[str]
    exit_reason: Optional[str]
    indicators: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        orm_mode = True


class SignalCreate(BaseModel):
    """Model for creating a trading signal"""
    timestamp: datetime
    pair: str
    strategy: str
    signal_type: Literal["long", "short", "exit", "neutral"]
    confidence: Decimal = Field(..., ge=0, le=1)
    current_price: Decimal
    suggested_entry: Optional[Decimal] = None
    suggested_stop: Optional[Decimal] = None
    suggested_tp: Optional[Decimal] = None
    indicators: Dict[str, Any]
    regime_state: Optional[str] = None
    entry_conditions: Optional[Dict[str, Any]] = None


class Signal(BaseModel):
    """Complete signal model"""
    signal_id: int
    timestamp: datetime
    pair: str
    strategy: str
    signal_type: str
    confidence: Decimal
    current_price: Decimal
    indicators: Dict[str, Any]
    was_traded: bool
    trade_id: Optional[int]
    created_at: datetime
    
    class Config:
        orm_mode = True


class PositionCreate(BaseModel):
    """Model for creating a position"""
    trade_id: int
    pair: str
    strategy: str
    side: Literal["long", "short"]
    size: Decimal
    entry_price: Decimal
    stop_loss: Decimal
    take_profit: Optional[Decimal] = None
    broker: str
    broker_order_id: Optional[str] = None
    risk_amount_usd: Decimal


class PositionUpdate(BaseModel):
    """Model for updating a position"""
    current_price: Optional[Decimal] = None
    unrealized_pnl_usd: Optional[Decimal] = None
    unrealized_pnl_pips: Optional[Decimal] = None
    stop_loss: Optional[Decimal] = None  # for trailing stops
    mae: Optional[Decimal] = None
    mfe: Optional[Decimal] = None
    status: Optional[Literal["open", "partial", "closed"]] = None


class Position(BaseModel):
    """Complete position model"""
    position_id: int
    trade_id: int
    pair: str
    strategy: str
    side: str
    size: Decimal
    entry_price: Decimal
    current_price: Optional[Decimal]
    stop_loss: Decimal
    unrealized_pnl_usd: Optional[Decimal]
    mae: Optional[Decimal]
    mfe: Optional[Decimal]
    status: str
    broker: str
    opened_at: datetime
    last_updated: datetime
    
    class Config:
        orm_mode = True


class OrderCreate(BaseModel):
    """Model for creating an order"""
    trade_id: int
    broker: str
    pair: str
    order_type: Literal["market", "limit", "stop", "stop_limit"]
    side: Literal["buy", "sell"]
    requested_size: Decimal
    requested_price: Optional[Decimal] = None
    placed_at: datetime


class Order(BaseModel):
    """Complete order model"""
    order_id: int
    trade_id: int
    broker: str
    broker_order_id: Optional[str]
    pair: str
    order_type: str
    side: str
    requested_size: Decimal
    filled_size: Optional[Decimal]
    filled_price: Optional[Decimal]
    slippage_pips: Optional[Decimal]
    status: str
    placed_at: datetime
    filled_at: Optional[datetime]
    
    class Config:
        orm_mode = True


class EquityCurveSnapshot(BaseModel):
    """Equity curve snapshot"""
    timestamp: datetime
    balance: Decimal
    equity: Decimal
    drawdown_percent: Decimal
    open_positions: int
    daily_pnl: Optional[Decimal] = None
    snapshot_type: str = "scheduled"


class PerformanceMetrics(BaseModel):
    """Performance metrics summary"""
    date: datetime
    strategy: Optional[str] = None
    pair: Optional[str] = None
    total_trades: int
    win_rate: Decimal
    sharpe_ratio: Optional[Decimal]
    profit_factor: Optional[Decimal]
    max_drawdown: Decimal
    expectancy: Optional[Decimal]
```

---

## 4. Base Repository

### repositories/base.py

```python
"""
Base repository with common database operations
"""

from typing import TypeVar, Generic, Optional, List, Type
from abc import ABC, abstractmethod
import asyncpg
from pydantic import BaseModel


T = TypeVar('T', bound=BaseModel)


class BaseRepository(Generic[T], ABC):
    """Abstract base repository for CRUD operations"""
    
    def __init__(self, pool: asyncpg.Pool, model: Type[T]):
        self.pool = pool
        self.model = model
    
    async def get_by_id(self, id: int) -> Optional[T]:
        """Get entity by primary key"""
        query = self._build_select_query() + " WHERE id = $1"
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, id)
            return self.model(**row) if row else None
    
    async def get_many(
        self, 
        filters: Optional[dict] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[T]:
        """Get multiple entities with filters"""
        query = self._build_select_query()
        params = []
        
        if filters:
            where_clauses = []
            for i, (key, value) in enumerate(filters.items(), start=1):
                where_clauses.append(f"{key} = ${i}")
                params.append(value)
            query += " WHERE " + " AND ".join(where_clauses)
        
        query += f" LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
        params.extend([limit, offset])
        
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, *params)
            return [self.model(**row) for row in rows]
    
    async def create(self, entity: BaseModel) -> T:
        """Create new entity"""
        fields = entity.dict(exclude_unset=True, exclude_none=True)
        columns = ", ".join(fields.keys())
        placeholders = ", ".join([f"${i}" for i in range(1, len(fields) + 1)])
        
        query = f"""
            INSERT INTO {self._table_name()} ({columns})
            VALUES ({placeholders})
            RETURNING *
        """
        
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, *fields.values())
            return self.model(**row)
    
    async def update(self, id: int, updates: BaseModel) -> Optional[T]:
        """Update existing entity"""
        fields = updates.dict(exclude_unset=True, exclude_none=True)
        set_clause = ", ".join([f"{key} = ${i + 1}" for i, key in enumerate(fields.keys())])
        
        query = f"""
            UPDATE {self._table_name()}
            SET {set_clause}, updated_at = NOW()
            WHERE id = ${len(fields) + 1}
            RETURNING *
        """
        
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, *fields.values(), id)
            return self.model(**row) if row else None
    
    async def delete(self, id: int) -> bool:
        """Delete entity (soft delete recommended in production)"""
        query = f"DELETE FROM {self._table_name()} WHERE id = $1"
        
        async with self.pool.acquire() as conn:
            result = await conn.execute(query, id)
            return result == "DELETE 1"
    
    @abstractmethod
    def _table_name(self) -> str:
        """Return table name"""
        pass
    
    @abstractmethod
    def _build_select_query(self) -> str:
        """Build base SELECT query"""
        pass
```

---

## 5. Trade Repository

### repositories/trade_repository.py

```python
"""
Repository for trade operations
"""

from typing import List, Optional
from datetime import datetime
from decimal import Decimal
import asyncpg
from ..models import Trade, TradeCreate, TradeUpdate
from .base import BaseRepository


class TradeRepository(BaseRepository[Trade]):
    """Repository for trade CRUD operations"""
    
    def __init__(self, pool: asyncpg.Pool):
        super().__init__(pool, Trade)
    
    def _table_name(self) -> str:
        return "trades"
    
    def _build_select_query(self) -> str:
        return "SELECT * FROM trades"
    
    async def create_trade(self, trade: TradeCreate) -> Trade:
        """Create a new trade with validation"""
        return await self.create(trade)
    
    async def get_trade_by_id(self, trade_id: int) -> Optional[Trade]:
        """Get trade by ID"""
        return await self.get_by_id(trade_id)
    
    async def update_trade(self, trade_id: int, updates: TradeUpdate) -> Optional[Trade]:
        """Update trade (typically when closing)"""
        return await self.update(trade_id, updates)
    
    async def get_open_trades(
        self,
        strategy: Optional[str] = None,
        pair: Optional[str] = None
    ) -> List[Trade]:
        """Get all open trades with optional filters"""
        query = """
            SELECT * FROM trades
            WHERE status = 'open'
        """
        params = []
        
        if strategy:
            params.append(strategy)
            query += f" AND strategy = ${len(params)}"
        
        if pair:
            params.append(pair)
            query += f" AND pair = ${len(params)}"
        
        query += " ORDER BY entry_time DESC"
        
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, *params)
            return [Trade(**row) for row in rows]
    
    async def get_closed_trades(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        strategy: Optional[str] = None,
        pair: Optional[str] = None,
        limit: int = 100
    ) -> List[Trade]:
        """Get closed trades with filters"""
        query = """
            SELECT * FROM trades
            WHERE status = 'closed'
        """
        params = []
        
        if start_date:
            params.append(start_date)
            query += f" AND entry_time >= ${len(params)}"
        
        if end_date:
            params.append(end_date)
            query += f" AND entry_time <= ${len(params)}"
        
        if strategy:
            params.append(strategy)
            query += f" AND strategy = ${len(params)}"
        
        if pair:
            params.append(pair)
            query += f" AND pair = ${len(params)}"
        
        params.append(limit)
        query += f" ORDER BY entry_time DESC LIMIT ${len(params)}"
        
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, *params)
            return [Trade(**row) for row in rows]
    
    async def get_trades_by_date_range(
        self,
        start_date: datetime,
        end_date: datetime
    ) -> List[Trade]:
        """Get trades within date range (uses partition pruning)"""
        query = """
            SELECT * FROM trades
            WHERE entry_time >= $1 AND entry_time < $2
            ORDER BY entry_time DESC
        """
        
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
            return [Trade(**row) for row in rows]
    
    async def get_trade_statistics(
        self,
        strategy: Optional[str] = None,
        pair: Optional[str] = None,
        days: int = 30
    ) -> dict:
        """Get aggregated trade statistics"""
        query = """
            SELECT 
                COUNT(*) as total_trades,
                COUNT(*) FILTER (WHERE pnl_usd > 0) as winning_trades,
                COUNT(*) FILTER (WHERE pnl_usd < 0) as losing_trades,
                COALESCE(SUM(pnl_usd), 0) as total_pnl,
                COALESCE(AVG(pnl_usd), 0) as avg_pnl,
                COALESCE(MAX(pnl_usd), 0) as max_win,
                COALESCE(MIN(pnl_usd), 0) as max_loss,
                COALESCE(
                    COUNT(*) FILTER (WHERE pnl_usd > 0)::FLOAT / 
                    NULLIF(COUNT(*), 0), 
                    0
                ) as win_rate
            FROM trades
            WHERE status = 'closed'
                AND entry_time >= NOW() - $1::INTERVAL
        """
        params = [f"{days} days"]
        
        if strategy:
            params.append(strategy)
            query += f" AND strategy = ${len(params)}"
        
        if pair:
            params.append(pair)
            query += f" AND pair = ${len(params)}"
        
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, *params)
            return dict(row)
    
    async def close_trade(
        self,
        trade_id: int,
        exit_price: Decimal,
        exit_time: datetime,
        pnl_usd: Decimal,
        pnl_pips: Decimal,
        exit_reason: str
    ) -> Optional[Trade]:
        """Close a trade with all final values"""
        updates = TradeUpdate(
            exit_time=exit_time,
            exit_price=exit_price,
            pnl_usd=pnl_usd,
            pnl_pips=pnl_pips,
            exit_reason=exit_reason,
            status="closed"
        )
        return await self.update_trade(trade_id, updates)
```

---

## 6. Historical Data Repository (Parquet)

### repositories/historical_data_repository.py

```python
"""
Repository for historical OHLC data stored in Parquet files
Uses DuckDB for fast analytical queries
"""

from typing import List, Optional
from datetime import datetime
import pandas as pd
import duckdb
from pathlib import Path


class HistoricalDataRepository:
    """Repository for historical OHLC data (Parquet files)"""
    
    def __init__(self, data_dir: str = "data/processed"):
        self.data_dir = Path(data_dir)
        self.conn = duckdb.connect(database=':memory:')
    
    def get_ohlc_data(
        self,
        pair: str,
        start_date: datetime,
        end_date: datetime,
        timeframe: str = "1H"
    ) -> pd.DataFrame:
        """
        Load OHLC data for a pair within date range
        
        Args:
            pair: Currency pair (e.g., "EURUSD")
            start_date: Start timestamp
            end_date: End timestamp
            timeframe: Timeframe (e.g., "1H", "4H", "1D")
        
        Returns:
            DataFrame with OHLC data
        """
        # Build file pattern
        year_start = start_date.year
        year_end = end_date.year
        
        file_patterns = []
        for year in range(year_start, year_end + 1):
            pattern = str(self.data_dir / pair / str(year) / "*.parquet")
            file_patterns.append(pattern)
        
        # Query with DuckDB (fast!)
        query = f"""
            SELECT * 
            FROM read_parquet([{', '.join(f"'{p}'" for p in file_patterns)}])
            WHERE timestamp >= '{start_date.isoformat()}'
              AND timestamp <= '{end_date.isoformat()}'
            ORDER BY timestamp
        """
        
        df = self.conn.execute(query).fetchdf()
        
        # Resample if needed
        if timeframe != "1H":
            df = self._resample_ohlc(df, timeframe)
        
        return df
    
    def get_latest_price(self, pair: str) -> Optional[float]:
        """Get the most recent close price for a pair"""
        # Get current year and month
        now = datetime.now()
        pattern = str(self.data_dir / pair / str(now.year) / f"{now.year}-{now.month:02d}.parquet")
        
        query = f"""
            SELECT close
            FROM read_parquet('{pattern}')
            ORDER BY timestamp DESC
            LIMIT 1
        """
        
        result = self.conn.execute(query).fetchone()
        return result[0] if result else None
    
    def get_multiple_pairs(
        self,
        pairs: List[str],
        start_date: datetime,
        end_date: datetime
    ) -> dict:
        """Load data for multiple pairs in parallel"""
        data = {}
        for pair in pairs:
            data[pair] = self.get_ohlc_data(pair, start_date, end_date)
        return data
    
    def _resample_ohlc(self, df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
        """Resample OHLC data to different timeframe"""
        df = df.set_index('timestamp')
        
        resampled = df.resample(timeframe).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum',
            'spread': 'mean',
            'tick_count': 'sum'
        })
        
        return resampled.reset_index()
    
    def validate_data_availability(
        self,
        pair: str,
        start_date: datetime,
        end_date: datetime
    ) -> dict:
        """Check if data files exist for the requested range"""
        year_start = start_date.year
        year_end = end_date.year
        
        missing_months = []
        available_months = []
        
        for year in range(year_start, year_end + 1):
            for month in range(1, 13):
                if (year == year_start and month < start_date.month) or \
                   (year == year_end and month > end_date.month):
                    continue
                
                file_path = self.data_dir / pair / str(year) / f"{year}-{month:02d}.parquet"
                
                if file_path.exists():
                    available_months.append(f"{year}-{month:02d}")
                else:
                    missing_months.append(f"{year}-{month:02d}")
        
        return {
            "available": available_months,
            "missing": missing_months,
            "complete": len(missing_months) == 0
        }
```

---

## 7. Database Connection Management

### database.py

```python
"""
Database connection pool management
"""

import asyncpg
from typing import Optional
import redis.asyncio as aioredis
from contextlib import asynccontextmanager


class DatabaseManager:
    """Manages database connections and pools"""
    
    def __init__(self):
        self.pg_pool: Optional[asyncpg.Pool] = None
        self.redis_client: Optional[aioredis.Redis] = None
    
    async def init_postgres(
        self,
        dsn: str,
        min_size: int = 5,
        max_size: int = 20,
        command_timeout: int = 60
    ):
        """Initialize PostgreSQL connection pool"""
        self.pg_pool = await asyncpg.create_pool(
            dsn,
            min_size=min_size,
            max_size=max_size,
            command_timeout=command_timeout
        )
    
    async def init_redis(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None
    ):
        """Initialize Redis connection"""
        self.redis_client = await aioredis.from_url(
            f"redis://{host}:{port}/{db}",
            password=password,
            encoding="utf-8",
            decode_responses=True
        )
    
    async def close(self):
        """Close all connections"""
        if self.pg_pool:
            await self.pg_pool.close()
        
        if self.redis_client:
            await self.redis_client.close()
    
    @asynccontextmanager
    async def transaction(self):
        """Context manager for PostgreSQL transactions"""
        async with self.pg_pool.acquire() as conn:
            async with conn.transaction():
                yield conn


# Global instance
db_manager = DatabaseManager()


# Initialize all repositories
def get_repositories():
    """Factory function to create repository instances"""
    from .repositories.trade_repository import TradeRepository
    from .repositories.signal_repository import SignalRepository
    from .repositories.position_repository import PositionRepository
    from .repositories.historical_data_repository import HistoricalDataRepository
    
    return {
        "trades": TradeRepository(db_manager.pg_pool),
        "signals": SignalRepository(db_manager.pg_pool),
        "positions": PositionRepository(db_manager.pg_pool),
        "historical": HistoricalDataRepository()
    }
```

---

## 8. Usage Examples

### Example 1: Create and Close a Trade

```python
from core.data_access.models import TradeCreate, TradeUpdate
from core.data_access.database import get_repositories
from datetime import datetime
from decimal import Decimal

async def execute_trade_lifecycle():
    repos = get_repositories()
    trade_repo = repos["trades"]
    
    # Create trade
    trade_data = TradeCreate(
        pair="EURUSD",
        strategy="confluence_flow",
        entry_time=datetime.now(),
        entry_price=Decimal("1.08500"),
        side="long",
        position_size=Decimal("100000"),
        stop_loss=Decimal("1.08200"),
        take_profit=Decimal("1.09100"),
        entry_reason="Confluence: 61.8% Fib + 200 EMA + liquidity sweep",
        indicators={
            "rsi_14": 35.2,
            "atr_14": 0.0045,
            "macd_signal": "bullish"
        }
    )
    
    trade = await trade_repo.create_trade(trade_data)
    print(f"Created trade #{trade.trade_id}")
    
    # ... time passes, trade reaches TP ...
    
    # Close trade
    closed_trade = await trade_repo.close_trade(
        trade_id=trade.trade_id,
        exit_price=Decimal("1.09100"),
        exit_time=datetime.now(),
        pnl_usd=Decimal("600.00"),
        pnl_pips=Decimal("60.0"),
        exit_reason="Take profit hit at resistance"
    )
    
    print(f"Closed trade #{closed_trade.trade_id} with P&L: ${closed_trade.pnl_usd}")
```

### Example 2: Load Historical Data for Backtest

```python
from core.data_access.repositories.historical_data_repository import HistoricalDataRepository
from datetime import datetime

async def load_backtest_data():
    historical_repo = HistoricalDataRepository()
    
    # Load 1 year of EURUSD data
    df = historical_repo.get_ohlc_data(
        pair="EURUSD",
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 12, 31),
        timeframe="4H"
    )
    
    print(f"Loaded {len(df)} candles")
    print(df.head())
    
    # Validate data availability
    availability = historical_repo.validate_data_availability(
        pair="EURUSD",
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 12, 31)
    )
    
    if not availability["complete"]:
        print(f"Warning: Missing data for {availability['missing']}")
```

### Example 3: Get Trade Statistics

```python
async def get_strategy_performance():
    repos = get_repositories()
    trade_repo = repos["trades"]
    
    # Get statistics for confluence_flow strategy
    stats = await trade_repo.get_trade_statistics(
        strategy="confluence_flow",
        days=30
    )
    
    print(f"Total trades: {stats['total_trades']}")
    print(f"Win rate: {stats['win_rate']:.2%}")
    print(f"Total P&L: ${stats['total_pnl']:.2f}")
    print(f"Average P&L: ${stats['avg_pnl']:.2f}")
    print(f"Largest win: ${stats['max_win']:.2f}")
    print(f"Largest loss: ${stats['max_loss']:.2f}")
```

---

## 9. Testing Strategy

### Unit Tests with Mocks

```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from core.data_access.repositories.trade_repository import TradeRepository
from core.data_access.models import TradeCreate

@pytest.fixture
async def mock_pool():
    """Mock asyncpg pool"""
    pool = AsyncMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__.return_value = conn
    return pool

@pytest.mark.asyncio
async def test_create_trade(mock_pool):
    """Test trade creation"""
    repo = TradeRepository(mock_pool)
    
    trade_data = TradeCreate(
        pair="EURUSD",
        strategy="test_strategy",
        entry_time=datetime.now(),
        entry_price=Decimal("1.08500"),
        side="long",
        position_size=Decimal("100000")
    )
    
    # Mock database response
    mock_pool.acquire.return_value.__aenter__.return_value.fetchrow.return_value = {
        "trade_id": 1,
        **trade_data.dict(),
        "status": "open",
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }
    
    trade = await repo.create_trade(trade_data)
    
    assert trade.trade_id == 1
    assert trade.pair == "EURUSD"
    assert trade.side == "long"
```

---

## 10. Performance Considerations

### Connection Pooling

```python
# Optimal pool sizes for different workloads
POOL_SIZES = {
    "backtesting": {"min": 2, "max": 5},      # Low concurrent connections
    "paper_trading": {"min": 5, "max": 10},   # Moderate load
    "live_trading": {"min": 10, "max": 20}    # High availability required
}
```

### Batch Operations

```python
async def batch_insert_signals(signals: List[SignalCreate]):
    """Insert multiple signals efficiently"""
    query = """
        INSERT INTO signals (timestamp, pair, strategy, signal_type, confidence, ...)
        VALUES ($1, $2, $3, $4, $5, ...)
    """
    
    async with db_manager.pg_pool.acquire() as conn:
        await conn.executemany(query, [s.tuple() for s in signals])
```

### Prepared Statements

```python
# Frequently used queries should be prepared
PREPARED_QUERIES = {
    "get_open_positions": "SELECT * FROM positions WHERE status = 'open' AND pair = $1",
    "update_position_price": "UPDATE positions SET current_price = $1, unrealized_pnl_usd = $2 WHERE position_id = $3"
}

# Use with: await conn.execute(PREPARED_QUERIES["update_position_price"], ...)
```

---

## Summary

The Data Access Layer provides:

✅ **Clean separation**: Business logic independent of database details
✅ **Type safety**: Pydantic models ensure data validity
✅ **Performance**: Async/await, connection pooling, batch operations
✅ **Flexibility**: Easy to swap implementations (mock for testing)
✅ **Maintainability**: Single source of truth for data operations

**Next Steps:**
1. Implement remaining repositories (Signal, Position, Order, etc.)
2. Add caching layer (Redis) for hot data
3. Implement InfluxDB metrics writer
4. Add comprehensive unit and integration tests
5. Performance benchmarking and optimization

---

**Document Version:** 1.0  
**Last Updated:** 2024-10-26  
**Author:** database-architect droid
