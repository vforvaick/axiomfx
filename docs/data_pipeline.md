# Data Pipeline Architecture

## Overview

The AxiomFX data pipeline provides a comprehensive system for downloading, processing, and managing historical and real-time FX market data. The pipeline is designed for scalability, reliability, and data quality.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Data Pipeline                            │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────┐        ┌──────────────┐                   │
│  │   Dukascopy  │        │   TrueFX     │                   │
│  │  Historical  │        │  Real-Time   │                   │
│  │     Data     │        │     Feed     │                   │
│  └──────┬───────┘        └──────┬───────┘                   │
│         │                       │                            │
│         v                       v                            │
│  ┌──────────────┐        ┌──────────────┐                   │
│  │   Download   │        │  Data Feed   │                   │
│  │   Script     │        │   Manager    │                   │
│  └──────┬───────┘        └──────┬───────┘                   │
│         │                       │                            │
│         v                       v                            │
│  ┌─────────────────────────────────┐                        │
│  │      Data Processor              │                        │
│  │  ┌────────┐  ┌──────────────┐  │                        │
│  │  │Cleaner │  │   Feature    │  │                        │
│  │  │        │→ │  Engineer    │  │                        │
│  │  └────────┘  └──────────────┘  │                        │
│  └─────────────┬────────────────────┘                       │
│                │                                             │
│                v                                             │
│  ┌─────────────────────────────────┐                        │
│  │       Data Manager               │                        │
│  │  ┌──────────┐  ┌──────────┐    │                        │
│  │  │  Cache   │  │ Storage  │    │                        │
│  │  └──────────┘  └──────────┘    │                        │
│  └─────────────┬────────────────────┘                       │
│                │                                             │
│                v                                             │
│  ┌─────────────────────────────────┐                        │
│  │   Trading Strategies             │                        │
│  │   & Backtesting Engine           │                        │
│  └─────────────────────────────────┘                        │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

## Components

### 1. Historical Data Downloader (`scripts/download_data.py`)

Downloads historical tick and OHLC data from Dukascopy.

**Features:**
- Multi-pair support (EUR/USD, GBP/USD, USD/JPY, etc.)
- Multiple timeframes (1min, 5min, 15min, 1H, 4H, 1D)
- Date range selection
- Progress tracking with resume capability
- Automatic retry on failures
- Parquet storage for efficiency

**Usage:**

```bash
# Download major pairs from 2015 to present
python scripts/download_data.py \
    --pairs EURUSD,GBPUSD,USDJPY \
    --start 2015-01-01 \
    --end 2024-12-31 \
    --timeframes 1min,5min,15min,1H,4H,1D \
    --output-dir ./data

# Download specific pair without processing
python scripts/download_data.py \
    --pairs EURUSD \
    --start 2023-01-01 \
    --no-process
```

### 2. Data Processor (`core/data_processor.py`)

Cleans, validates, and enriches market data.

**Components:**

- **DataCleaner**: Removes duplicates, handles missing values, fixes anomalies
- **FeatureEngineer**: Adds technical indicators (ATR, EMA, RSI, MACD, etc.)
- **DataProcessor**: Orchestrates full pipeline

**Usage:**

```python
from core import DataProcessor

# Initialize processor
processor = DataProcessor(
    output_dir="./data/processed",
    max_gap_minutes=60,
    max_price_deviation_pct=5.0
)

# Process OHLC data
processed_df = processor.process(
    df=raw_ohlc,
    pair="EURUSD",
    features=["atr", "ema", "sma", "rsi", "macd", "bollinger"],
    save=True
)

# Validate data quality
validation = processor.validate_pipeline(processed_df, "EURUSD")
print(f"Quality score: {validation['quality_metrics']['overall_score']}")
```

### 3. Data Feed (`core/data_feed.py`)

Real-time market data from multiple providers.

**Supported Providers:**
- **TrueFX**: Free real-time feed (1-second updates)
- **OANDA**: Streaming API for OANDA accounts
- **IBKR**: Interactive Brokers (extensible)

**Usage:**

```python
import asyncio
from core import TrueFXFeed, DataFeedManager

async def main():
    # Create feed
    feed = TrueFXFeed(
        pairs=["EUR/USD", "GBP/USD"],
        update_interval=1.0
    )
    
    # Define callback
    def on_tick(tick):
        print(f"{tick.pair}: Bid={tick.bid}, Ask={tick.ask}")
    
    feed.add_callback(on_tick)
    
    # Start receiving data
    await feed.start()
    await asyncio.sleep(60)
    await feed.stop()

asyncio.run(main())
```

### 4. Data Manager (`core/data_manager.py`)

Unified interface for historical and real-time data.

**Features:**
- Load historical data with date filtering
- Access real-time ticks
- Intelligent LRU caching
- Data quality verification
- Storage optimization
- Memory-efficient streaming for backtests

**Usage:**

```python
from core import DataManager

# Initialize manager
manager = DataManager(
    data_dir="./data",
    cache_size_mb=500,
    enable_cache=True
)

# Load historical data
df = manager.get_historical_data(
    pair="EUR/USD",
    timeframe="1H",
    start="2023-01-01",
    end="2023-12-31"
)

# Load data for backtesting (multiple pairs)
backtest_data = manager.get_data_for_backtest(
    pairs=["EURUSD", "GBPUSD", "USDJPY"],
    timeframe="1H",
    start="2023-01-01",
    end="2023-12-31"
)

# Verify data quality
integrity = manager.verify_data_integrity("EURUSD", "1H")
print(f"Status: {integrity['status']}")
print(f"Quality: {integrity['quality_score']:.1f}/100")

# Get cache statistics
cache_stats = manager.get_cache_stats()
print(f"Cache: {cache_stats['num_items']} items, "
      f"{cache_stats['total_size_mb']:.1f} MB")
```

### 5. Data Utilities (`core/data_utils.py`)

Helper functions for data manipulation.

**Classes:**

- **DateTimeUtils**: Timezone conversions, session filtering
- **DataConverter**: Format conversions (tick→OHLC, CSV↔Parquet)
- **DataQuality**: Quality checks and metrics
- **StorageUtils**: Partitioned storage, size optimization

**Usage:**

```python
from core import DateTimeUtils, DataConverter, DataQuality

# Session filtering
london_data = DateTimeUtils.filter_by_session(df, ["london"])

# Convert tick to OHLC
ohlc = DataConverter.tick_to_ohlc(tick_data, "5min")

# Check data quality
quality = DataQuality.calculate_quality_score(df)
print(f"Quality: {quality['overall_score']:.1f}/100")
```

## Data Quality Standards

The pipeline enforces strict quality standards:

| Metric | Target | Critical |
|--------|--------|----------|
| Missing values | < 0.1% | < 1% |
| Gaps (max) | < 1 hour | < 4 hours |
| Spread validity | < 3x normal | < 5x normal |
| Price deviation | < 5% | < 10% |
| Overall quality score | > 80 | > 50 |

## Storage Structure

```
data/
├── raw/                          # Raw downloaded data
│   ├── EURUSD/
│   │   └── tick/
│   │       └── EURUSD_tick_20150101_20241231.parquet
│   └── GBPUSD/
│       └── tick/
│           └── GBPUSD_tick_20150101_20241231.parquet
│
└── processed/                    # Processed OHLC with features
    ├── EURUSD/
    │   ├── 1min/
    │   │   ├── year=2023/
    │   │   │   ├── month=01/
    │   │   │   │   └── data.parquet
    │   │   │   └── month=02/
    │   │   │       └── data.parquet
    │   │   └── year=2024/
    │   │       └── month=01/
    │   │           └── data.parquet
    │   ├── 1H/
    │   │   └── ...
    │   └── 1D/
    │       └── ...
    └── GBPUSD/
        └── ...
```

## Performance Optimization

### Caching Strategy

The DataManager uses an LRU (Least Recently Used) cache:

- Default size: 500 MB
- Automatic eviction when limit reached
- Configurable per instance
- Significant speedup for repeated queries

### Memory Efficiency

For large datasets:

```python
from core import DataStream

# Stream data in chunks (memory-efficient)
stream = DataStream(
    data_manager=manager,
    pair="EURUSD",
    timeframe="1min",
    start="2015-01-01",
    end="2024-12-31",
    chunk_size=10000
)

for chunk in stream:
    # Process chunk
    process_data(chunk)
```

### Storage Optimization

- **Parquet format**: 5-10x smaller than CSV
- **Partitioning**: By pair/year/month for fast queries
- **Dtype optimization**: Reduces memory usage by 50%+

## Data Pipeline Workflow

### Initial Setup (One-time)

```bash
# 1. Download historical data for all major pairs
python scripts/download_data.py \
    --pairs EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,NZDUSD,XAUUSD \
    --start 2015-01-01 \
    --timeframes 1min,5min,15min,1H,4H,1D

# Expected time: 2-4 hours per pair
# Expected size: ~10-20 GB per pair (all timeframes)
```

### Daily Updates

```python
from datetime import datetime, timedelta
from scripts.download_data import download_multiple_pairs

# Download yesterday's data
yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
today = datetime.now().strftime("%Y-%m-%d")

download_multiple_pairs(
    pairs=["EURUSD", "GBPUSD", "USDJPY"],
    start_date=yesterday,
    end_date=today,
    timeframes=["1min", "5min", "1H"],
    process=True
)
```

### Real-time Trading

```python
import asyncio
from core import DataManager, TrueFXFeed

async def live_trading():
    # Initialize components
    manager = DataManager("./data")
    feed = TrueFXFeed(pairs=["EUR/USD", "GBP/USD"])
    
    manager.add_feed("truefx", feed)
    
    # Trading callback
    def on_tick(tick):
        # Get historical context
        hist = manager.get_historical_data(
            pair=tick.pair,
            timeframe="1H",
            start="2024-01-01",
            end="2024-12-31"
        )
        
        # Generate signals
        strategy.analyze(hist, tick)
    
    feed.add_callback(on_tick)
    await feed.start()
    
    # Run indefinitely
    while True:
        await asyncio.sleep(1)

asyncio.run(live_trading())
```

## Testing

Run comprehensive tests:

```bash
# Run all data pipeline tests
pytest tests/test_data_*.py -v

# Run specific test module
pytest tests/test_data_manager.py -v

# Run with coverage
pytest tests/test_data_*.py --cov=core --cov-report=html
```

## Troubleshooting

### Common Issues

**1. Download failures**

```python
# Issue: Dukascopy returns 404
# Solution: Some hours have no data (e.g., weekends)
# The downloader automatically skips these
```

**2. Memory issues with large datasets**

```python
# Issue: Loading 10 years of 1-minute data
# Solution: Use DataStream for chunked processing

stream = DataStream(manager, "EURUSD", "1min", "2015-01-01", "2024-12-31")
for chunk in stream:
    process(chunk)
```

**3. Cache not working**

```python
# Issue: Cache stats show 0 items
# Solution: Ensure cache is enabled

manager = DataManager(enable_cache=True, cache_size_mb=500)
```

**4. Poor data quality**

```python
# Check quality metrics
quality = DataQuality.calculate_quality_score(df)

if quality['overall_score'] < 80:
    print(f"Missing: {quality['missing_pct']:.2f}%")
    print(f"Gaps: {quality['num_gaps']}")
    print(f"Invalid prices: {quality['invalid_prices_pct']:.2f}%")
```

## Advanced Features

### Custom Data Sources

Extend the data feed for custom providers:

```python
from core.data_feed import DataFeedBase

class CustomFeed(DataFeedBase):
    async def connect(self):
        # Your connection logic
        pass
    
    async def disconnect(self):
        # Your disconnection logic
        pass
    
    async def _receive_data(self):
        # Your data reception logic
        while self.is_running:
            # Receive and process data
            tick = await self.get_tick()
            self._process_tick(tick)
```

### Custom Features

Add custom technical indicators:

```python
from core.data_processor import FeatureEngineer

class CustomFeatureEngineer(FeatureEngineer):
    def _add_custom_indicator(self, df):
        # Your custom indicator
        df['custom'] = df['close'].rolling(20).mean()
        return df
    
    def add_features(self, df, features=None):
        df = super().add_features(df, features)
        df = self._add_custom_indicator(df)
        return df
```

## Performance Benchmarks

Tested on MacBook Pro M1 (16GB RAM):

| Operation | Time | Notes |
|-----------|------|-------|
| Download 1 year tick data | ~5 min | Per pair |
| Process 1M rows (add features) | ~30 sec | With all indicators |
| Load 1 year 1H data (cached) | <1 sec | From cache |
| Load 1 year 1H data (disk) | ~2 sec | From Parquet |
| Data quality validation | ~1 sec | For 100k rows |

## Best Practices

1. **Always validate data quality** after download/processing
2. **Use caching** for frequently accessed data
3. **Partition data** by pair/year/month for efficient queries
4. **Monitor storage size** and clean up old data periodically
5. **Test with small date ranges** before full downloads
6. **Use async feeds** for real-time data to avoid blocking
7. **Implement error handling** around data operations
8. **Log data operations** for debugging and auditing

## Resources

- [Dukascopy Historical Data](https://www.dukascopy.com/swiss/english/marketwatch/historical/)
- [TrueFX Real-time Feed](https://www.truefx.com/)
- [OANDA API Documentation](https://developer.oanda.com/)
- [Parquet Format](https://parquet.apache.org/)
- [pandas Documentation](https://pandas.pydata.org/docs/)

## Support

For issues or questions:
- Check the troubleshooting section above
- Review test files for usage examples
- Consult the inline documentation in source files
