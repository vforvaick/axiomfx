# Data Pipeline Usage Examples

This document provides practical examples for using the AxiomFX data pipeline.

## Table of Contents

1. [Quick Start](#quick-start)
2. [Downloading Historical Data](#downloading-historical-data)
3. [Processing Data](#processing-data)
4. [Real-Time Data Feeds](#real-time-data-feeds)
5. [Data Management](#data-management)
6. [Complete Workflow](#complete-workflow)

## Quick Start

### Install Dependencies

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Download Your First Dataset

```bash
# Download EUR/USD data for last 30 days
python scripts/download_data.py \
    --pairs EURUSD \
    --start $(date -d '30 days ago' +%Y-%m-%d) \
    --timeframes 1H \
    --output-dir ./data
```

### Load and Analyze

```python
from core import DataManager

# Initialize manager
manager = DataManager("./data")

# Load data
df = manager.get_historical_data(
    pair="EURUSD",
    timeframe="1H",
    start="2024-01-01"
)

print(f"Loaded {len(df)} candles")
print(df[["timestamp", "open", "high", "low", "close"]].head())
```

## Downloading Historical Data

### Example 1: Download Multiple Pairs

```bash
#!/bin/bash

# Download major pairs for backtesting
python scripts/download_data.py \
    --pairs EURUSD,GBPUSD,USDJPY,AUDUSD \
    --start 2020-01-01 \
    --end 2024-12-31 \
    --timeframes 1H,4H,1D \
    --output-dir ./data \
    --log-level INFO
```

### Example 2: Download Without Processing

```bash
# Download raw tick data only (for custom processing)
python scripts/download_data.py \
    --pairs EURUSD \
    --start 2024-01-01 \
    --no-process \
    --output-dir ./data
```

### Example 3: Programmatic Download

```python
from scripts.download_data import download_multiple_pairs
from datetime import datetime, timedelta

# Download last 7 days
end_date = datetime.now()
start_date = end_date - timedelta(days=7)

download_multiple_pairs(
    pairs=["EURUSD", "GBPUSD"],
    start_date=start_date.strftime("%Y-%m-%d"),
    end_date=end_date.strftime("%Y-%m-%d"),
    timeframes=["5min", "1H"],
    output_dir="./data",
    process=True
)
```

## Processing Data

### Example 1: Clean Raw Data

```python
from core import DataCleaner
import pandas as pd

# Load raw data
raw_df = pd.read_parquet("data/raw/EURUSD/tick/data.parquet")

# Clean it
cleaner = DataCleaner(
    max_gap_minutes=60,
    max_price_deviation_pct=5.0
)

clean_df = cleaner.clean(raw_df, "EURUSD")
print(f"Cleaned: {len(raw_df)} -> {len(clean_df)} rows")
```

### Example 2: Add Technical Indicators

```python
from core import FeatureEngineer, DataManager

# Load OHLC data
manager = DataManager("./data")
df = manager.get_historical_data("EURUSD", "1H", start="2024-01-01")

# Add features
engineer = FeatureEngineer()
df_with_features = engineer.add_features(
    df, 
    features=["atr", "ema", "sma", "rsi", "macd", "bollinger"]
)

print(f"Added {len(df_with_features.columns) - len(df.columns)} features")
print(df_with_features.columns.tolist())
```

### Example 3: Full Processing Pipeline

```python
from core import DataProcessor

# Initialize processor
processor = DataProcessor(
    output_dir="./data/processed",
    max_gap_minutes=60
)

# Process data (clean + add features)
processed = processor.process(
    df=raw_ohlc,
    pair="EURUSD",
    features=["atr", "ema", "rsi", "macd"],
    save=True
)

# Validate quality
validation = processor.validate_pipeline(processed, "EURUSD")
print(f"Quality Score: {validation['quality_metrics']['overall_score']:.1f}/100")
print(f"Status: {validation['status']}")
```

### Example 4: Convert Tick to OHLC

```python
from core import DataConverter

# Load tick data
tick_df = pd.read_parquet("data/raw/EURUSD/tick/data.parquet")

# Calculate mid price
tick_df["price"] = (tick_df["bid"] + tick_df["ask"]) / 2

# Convert to different timeframes
ohlc_1m = DataConverter.tick_to_ohlc(tick_df, "1min")
ohlc_5m = DataConverter.tick_to_ohlc(tick_df, "5min")
ohlc_1h = DataConverter.tick_to_ohlc(tick_df, "1H")

print(f"1-minute: {len(ohlc_1m)} candles")
print(f"5-minute: {len(ohlc_5m)} candles")
print(f"1-hour: {len(ohlc_1h)} candles")
```

## Real-Time Data Feeds

### Example 1: TrueFX Feed

```python
import asyncio
from core import TrueFXFeed

async def run_truefx():
    # Create feed
    feed = TrueFXFeed(
        pairs=["EUR/USD", "GBP/USD", "USD/JPY"],
        update_interval=1.0  # 1 second
    )
    
    # Callback for each tick
    def on_tick(tick):
        print(f"{tick.pair}: {tick.bid:.5f}/{tick.ask:.5f} "
              f"(spread: {tick.spread:.5f})")
    
    feed.add_callback(on_tick)
    
    # Start feed
    await feed.start()
    
    # Run for 60 seconds
    await asyncio.sleep(60)
    
    # Get buffered data
    df = feed.get_ticks_as_dataframe("EURUSD", n=100)
    print(f"\nCollected {len(df)} ticks for EUR/USD")
    
    # Stop feed
    await feed.stop()

# Run
asyncio.run(run_truefx())
```

### Example 2: OANDA Streaming Feed

```python
import asyncio
from core import OANDAFeed
import os

async def run_oanda():
    # Create feed (requires OANDA account)
    feed = OANDAFeed(
        pairs=["EUR_USD", "GBP_USD"],
        api_key=os.getenv("OANDA_API_KEY"),
        account_id=os.getenv("OANDA_ACCOUNT_ID"),
        practice=True  # Use practice account
    )
    
    # Track spreads
    spreads = []
    
    def on_tick(tick):
        spreads.append(tick.spread)
        if len(spreads) % 100 == 0:
            avg_spread = sum(spreads[-100:]) / 100
            print(f"{tick.pair} avg spread: {avg_spread:.5f}")
    
    feed.add_callback(on_tick)
    
    # Start and run
    await feed.start()
    await asyncio.sleep(300)  # 5 minutes
    await feed.stop()

asyncio.run(run_oanda())
```

### Example 3: Multiple Feeds

```python
import asyncio
from core import DataFeedManager, TrueFXFeed

async def run_multiple_feeds():
    # Create manager
    manager = DataFeedManager()
    
    # Add multiple feeds
    feed1 = TrueFXFeed(pairs=["EUR/USD", "GBP/USD"])
    feed2 = TrueFXFeed(pairs=["USD/JPY", "AUD/USD"])
    
    manager.add_feed("truefx_1", feed1)
    manager.add_feed("truefx_2", feed2)
    
    # Global callback
    def on_any_tick(tick):
        print(f"[{tick.timestamp}] {tick.pair}: {tick.mid:.5f}")
    
    manager.add_callback_to_all(on_any_tick)
    
    # Start all feeds
    await manager.start_all()
    await asyncio.sleep(60)
    await manager.stop_all()

asyncio.run(run_multiple_feeds())
```

## Data Management

### Example 1: Basic Data Loading

```python
from core import DataManager

# Initialize manager with cache
manager = DataManager(
    data_dir="./data",
    cache_size_mb=500,
    enable_cache=True
)

# Load historical data
df = manager.get_historical_data(
    pair="EURUSD",
    timeframe="1H",
    start="2023-01-01",
    end="2023-12-31",
    columns=["open", "high", "low", "close", "volume"]  # Memory optimization
)

print(f"Loaded {len(df)} rows")
```

### Example 2: Backtest Data Loading

```python
from core import DataManager

manager = DataManager("./data")

# Load data for multiple pairs (optimized for backtesting)
data = manager.get_data_for_backtest(
    pairs=["EURUSD", "GBPUSD", "USDJPY"],
    timeframe="1H",
    start="2023-01-01",
    end="2023-12-31",
    features=["close", "atr_14", "ema_20", "rsi"]  # Only needed columns
)

for pair, df in data.items():
    print(f"{pair}: {len(df)} rows")
```

### Example 3: Data Integrity Verification

```python
from core import DataManager

manager = DataManager("./data")

# Check data integrity
integrity = manager.verify_data_integrity(
    pair="EURUSD",
    timeframe="1H",
    start="2023-01-01",
    end="2023-12-31"
)

print(f"Status: {integrity['status']}")
print(f"Quality Score: {integrity['quality_score']:.1f}/100")
print(f"Records: {integrity['num_records']}")
print(f"Date Range: {integrity['date_range']}")

if integrity['issues']:
    print("\nIssues found:")
    for issue in integrity['issues']:
        print(f"  - {issue}")
```

### Example 4: Memory-Efficient Streaming

```python
from core import DataManager, DataStream

manager = DataManager("./data")

# Stream large dataset in chunks
stream = DataStream(
    data_manager=manager,
    pair="EURUSD",
    timeframe="1min",
    start="2020-01-01",
    end="2024-12-31",
    chunk_size=10000
)

# Process chunks
total_rows = 0
for chunk in stream:
    # Process chunk (e.g., backtest)
    total_rows += len(chunk)
    print(f"Processed {total_rows} rows...")

print(f"Total: {total_rows} rows")
```

### Example 5: Cache Management

```python
from core import DataManager

manager = DataManager("./data", enable_cache=True)

# Load data (cache miss)
df1 = manager.get_historical_data("EURUSD", "1H", start="2024-01-01")

# Load again (cache hit - much faster)
df2 = manager.get_historical_data("EURUSD", "1H", start="2024-01-01")

# Check cache stats
stats = manager.get_cache_stats()
print(f"Cache: {stats['num_items']} items, {stats['total_size_mb']:.1f} MB")
print(f"Utilization: {stats['utilization_pct']:.1f}%")

# Clear cache when needed
manager.clear_cache()
```

### Example 6: Data Summary

```python
from core import DataManager

manager = DataManager("./data")

# Get summary for all pairs
pairs = manager.get_all_pairs()

for pair in pairs:
    summary = manager.get_data_summary(pair)
    
    if summary["available"]:
        print(f"\n{pair}:")
        print(f"  Timeframes: {', '.join(summary['timeframes'])}")
        print(f"  Size: {summary['total_size_mb']} MB")
        
        for tf, date_range in summary['date_ranges'].items():
            print(f"  {tf}: {date_range['start']} to {date_range['end']}")
```

## Complete Workflow

### Example: End-to-End Trading System Setup

```python
import asyncio
from datetime import datetime, timedelta
from core import (
    DataManager,
    DataProcessor,
    TrueFXFeed,
    DataConverter
)

async def setup_trading_system():
    """Complete setup: download, process, and monitor."""
    
    # 1. Download historical data
    print("Step 1: Downloading historical data...")
    from scripts.download_data import download_multiple_pairs
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365)
    
    download_multiple_pairs(
        pairs=["EURUSD", "GBPUSD"],
        start_date=start_date.strftime("%Y-%m-%d"),
        end_date=end_date.strftime("%Y-%m-%d"),
        timeframes=["5min", "1H", "1D"],
        output_dir="./data",
        process=True
    )
    
    # 2. Initialize data manager
    print("\nStep 2: Initializing data manager...")
    manager = DataManager(
        data_dir="./data",
        cache_size_mb=500,
        enable_cache=True
    )
    
    # 3. Verify data quality
    print("\nStep 3: Verifying data quality...")
    for pair in ["EURUSD", "GBPUSD"]:
        integrity = manager.verify_data_integrity(pair, "1H")
        print(f"{pair}: Quality {integrity['quality_score']:.1f}/100")
    
    # 4. Load historical data for backtesting
    print("\nStep 4: Loading historical data...")
    backtest_data = manager.get_data_for_backtest(
        pairs=["EURUSD", "GBPUSD"],
        timeframe="1H",
        start=start_date,
        end=end_date,
        features=["close", "atr_14", "ema_20", "rsi"]
    )
    
    for pair, df in backtest_data.items():
        print(f"{pair}: {len(df)} rows loaded")
    
    # 5. Setup real-time feed
    print("\nStep 5: Starting real-time feed...")
    feed = TrueFXFeed(pairs=["EUR/USD", "GBP/USD"])
    manager.add_feed("truefx", feed)
    
    # Define trading logic
    def on_tick(tick):
        # Get historical context
        hist = manager.get_historical_data(
            pair=tick.pair,
            timeframe="1H",
            start=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        
        # Your strategy logic here
        if len(hist) > 0:
            last_close = hist.iloc[-1]["close"]
            if tick.mid > last_close:
                print(f"{tick.pair}: Bullish signal at {tick.mid:.5f}")
    
    feed.add_callback(on_tick)
    
    # Start real-time monitoring
    await feed.start()
    
    print("\n✓ Trading system ready!")
    print("Monitoring live prices...")
    
    # Run for demo
    await asyncio.sleep(60)
    await feed.stop()
    
    print("\nSystem stopped.")

# Run complete setup
asyncio.run(setup_trading_system())
```

## Best Practices

### 1. Always Verify Data Quality

```python
from core import DataManager, DataQuality

manager = DataManager("./data")
df = manager.get_historical_data("EURUSD", "1H")

# Check quality
quality = DataQuality.calculate_quality_score(df)

if quality['overall_score'] < 80:
    print("⚠️  Low quality data detected!")
    print(f"Missing: {quality['missing_pct']:.2f}%")
    print(f"Gaps: {quality['num_gaps']}")
else:
    print("✓ Data quality is good")
```

### 2. Use Caching for Performance

```python
# Enable cache for frequently accessed data
manager = DataManager("./data", enable_cache=True, cache_size_mb=500)

# First load: ~2 seconds
df = manager.get_historical_data("EURUSD", "1H", start="2024-01-01")

# Second load: <0.1 seconds (cached)
df = manager.get_historical_data("EURUSD", "1H", start="2024-01-01")
```

### 3. Stream Large Datasets

```python
# Instead of loading all at once
from core import DataStream

stream = DataStream(manager, "EURUSD", "1min", "2015-01-01", "2024-12-31")

for chunk in stream:
    # Process in chunks (memory efficient)
    results = backtest_strategy(chunk)
```

### 4. Handle Errors Gracefully

```python
from core import DataManager
from loguru import logger

manager = DataManager("./data")

try:
    df = manager.get_historical_data("EURUSD", "1H")
    
    if len(df) == 0:
        logger.warning("No data found for EURUSD")
    else:
        logger.info(f"Loaded {len(df)} rows")
        
except Exception as e:
    logger.error(f"Error loading data: {e}")
    # Fallback logic here
```

## Troubleshooting

See [Data Pipeline Documentation](data_pipeline.md#troubleshooting) for common issues and solutions.
