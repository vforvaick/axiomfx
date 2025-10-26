# Test Fixtures

This directory contains sample data and fixtures for testing.

## Files

- **sample_ohlc.csv** - Sample OHLCV data for basic tests
- **crisis_2015_snb.csv** - Historical data from 2015 SNB event (if available)
- **crisis_2020_covid.csv** - Historical data from COVID crash (if available)

## Usage

```python
import pandas as pd

# Load sample data
data = pd.read_csv('tests/fixtures/sample_ohlc.csv', parse_dates=['timestamp'])
data.set_index('timestamp', inplace=True)
```

## Adding New Fixtures

1. Place CSV files in this directory
2. Use standard column names: timestamp, open, high, low, close, volume
3. Document in this README
