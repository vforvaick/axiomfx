# AxiomFX Testing Guide

Comprehensive testing guide for the AxiomFX trading system.

## Table of Contents

1. [Overview](#overview)
2. [Test Structure](#test-structure)
3. [Running Tests](#running-tests)
4. [Test Categories](#test-categories)
5. [Writing Tests](#writing-tests)
6. [Coverage Requirements](#coverage-requirements)
7. [CI/CD Integration](#cicd-integration)
8. [Troubleshooting](#troubleshooting)

## Overview

The AxiomFX test suite provides comprehensive coverage of the trading system with multiple test categories:

- **Unit Tests**: Fast, isolated component tests
- **Integration Tests**: Multi-component interaction tests
- **System Tests**: End-to-end system behavior tests
- **Performance Tests**: Speed and efficiency benchmarks
- **Stress Tests**: System behavior under extreme conditions
- **Validation Tests**: Data integrity and correctness verification
- **Regression Tests**: Prevent performance degradation

### Coverage Targets

| Component | Target Coverage | Critical Target |
|-----------|----------------|-----------------|
| Overall | > 80% | > 70% |
| Core Modules | > 90% | > 80% |
| Critical Paths | > 95% | > 90% |

## Test Structure

```
tests/
├── conftest.py                 # Shared fixtures and configuration
├── test_*.py                   # Unit tests (root level)
├── integration/                # Integration tests
│   ├── test_full_pipeline.py
│   ├── test_strategy_execution.py
│   └── test_monitoring_integration.py
├── paper_trading/              # Paper trading tests
│   ├── test_paper_vs_backtest.py
│   ├── test_paper_trading_flow.py
│   ├── test_slippage_modeling.py
│   └── test_fill_simulation.py
├── system/                     # System tests
│   ├── test_startup.py
│   ├── test_shutdown.py
│   ├── test_circuit_breakers.py
│   └── test_reconnection.py
├── performance/                # Performance tests
│   ├── test_backtest_performance.py
│   ├── test_execution_latency.py
│   └── test_risk_calculation.py
├── stress/                     # Stress tests
│   ├── test_high_volatility.py
│   ├── test_connection_loss.py
│   └── test_memory_pressure.py
├── validation/                 # Validation tests
│   ├── test_no_lookahead.py
│   ├── test_signal_timing.py
│   └── test_data_integrity.py
├── regression/                 # Regression tests
│   └── test_strategy_performance.py
├── fixtures/                   # Test data
│   ├── sample_ohlc.csv
│   └── README.md
└── reports/                    # Test reporting
    └── generate_html_report.py
```

## Running Tests

### Quick Start

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/test_risk_manager.py

# Run specific test
pytest tests/test_risk_manager.py::TestRiskManager::test_position_sizing

# Run tests in parallel
pytest -n auto
```

### Test Categories

```bash
# Unit tests only
pytest tests/test_*.py

# Integration tests
pytest tests/integration/

# System tests
pytest tests/system/

# Performance tests
pytest tests/performance/ --benchmark-only

# Stress tests
pytest tests/stress/

# Validation tests
pytest tests/validation/

# Regression tests
pytest tests/regression/
```

### Filter by Markers

```bash
# Run only fast unit tests
pytest -m unit

# Run integration tests
pytest -m integration

# Skip slow tests
pytest -m "not slow"

# Run smoke tests
pytest -m smoke
```

### Verbose Output

```bash
# Verbose with timing
pytest -v --durations=10

# Very verbose with local variables
pytest -vv -l

# Show print statements
pytest -s

# Stop on first failure
pytest -x

# Show full diff
pytest --tb=long
```

## Test Categories

### 1. Unit Tests

**Location**: `tests/test_*.py`

**Purpose**: Test individual components in isolation

**Examples**:
- `test_risk_manager.py` - Risk management logic
- `test_strategies.py` - Strategy signal generation
- `test_data_processor.py` - Data processing functions

**Run**: `pytest tests/test_*.py -n auto`

**Expected Time**: < 10 seconds

### 2. Integration Tests

**Location**: `tests/integration/`

**Purpose**: Test component interactions

**Examples**:
- Data pipeline: Download → Process → Backtest
- Trading flow: Signal → Risk → Execute
- Monitoring: Trade → Metrics → Alerts

**Run**: `pytest tests/integration/`

**Expected Time**: < 60 seconds

### 3. System Tests

**Location**: `tests/system/`

**Purpose**: Test complete system behavior

**Examples**:
- Startup/shutdown sequences
- Circuit breaker activation
- Broker reconnection
- Kill switch functionality

**Run**: `pytest tests/system/`

**Expected Time**: < 5 minutes

### 4. Performance Tests

**Location**: `tests/performance/`

**Purpose**: Benchmark critical operations

**Targets**:
- Backtest 10 years: < 60 seconds
- Order execution: < 100ms
- Risk check: < 100ms

**Run**: `pytest tests/performance/ --benchmark-only`

**Expected Time**: < 5 minutes

### 5. Stress Tests

**Location**: `tests/stress/`

**Purpose**: Test under extreme conditions

**Scenarios**:
- High volatility (flash crash)
- Connection failures
- Memory pressure
- Concurrent operations

**Run**: `pytest tests/stress/`

**Expected Time**: < 10 minutes

### 6. Validation Tests

**Location**: `tests/validation/`

**Purpose**: Ensure correctness

**Checks**:
- No lookahead bias
- Signal timing correctness
- Data integrity
- Trade accounting accuracy

**Run**: `pytest tests/validation/`

**Expected Time**: < 2 minutes

### 7. Regression Tests

**Location**: `tests/regression/`

**Purpose**: Prevent performance degradation

**Checks**:
- Strategy metrics vs baseline
- Backtest reproducibility
- API compatibility

**Run**: `pytest tests/regression/`

**Expected Time**: < 5 minutes

## Writing Tests

### Basic Test Structure

```python
import pytest
from core.risk_manager import RiskManager

class TestRiskManager:
    """Test risk management functionality."""
    
    def test_position_sizing(self, test_config):
        """Test position size calculation."""
        risk_manager = RiskManager(test_config['risk'], initial_balance=10000.0)
        
        size = risk_manager.calculate_position_size(
            entry_price=1.1000,
            stop_loss=1.0950,
            risk_percentage=0.01
        )
        
        assert size > 0
        assert size <= 1000000  # Reasonable limit
```

### Using Fixtures

```python
def test_with_sample_data(sample_ohlcv_data):
    """Test using sample data fixture."""
    assert len(sample_ohlcv_data) > 0
    assert 'close' in sample_ohlcv_data.columns

def test_with_mock_broker(mock_broker):
    """Test using mock broker fixture."""
    balance = mock_broker.get_account_balance()
    assert balance == 10000.0
```

### Async Tests

```python
import pytest

@pytest.mark.asyncio
async def test_async_execution(mock_broker):
    """Test async order execution."""
    result = await mock_broker.place_order(
        pair="EUR/USD",
        side="buy",
        size=100000
    )
    
    assert result['status'] == 'accepted'
```

### Parametrized Tests

```python
@pytest.mark.parametrize("entry,stop,expected_risk", [
    (1.1000, 1.0950, 0.0050),
    (1.2000, 1.1950, 0.0050),
    (1.0000, 0.9900, 0.0100),
])
def test_risk_calculation(entry, stop, expected_risk):
    """Test risk calculation with multiple inputs."""
    risk = abs(entry - stop)
    assert risk == pytest.approx(expected_risk)
```

### Performance Tests

```python
import time

def test_performance(sample_ohlcv_data):
    """Test performance meets requirements."""
    start = time.time()
    
    # Code to test
    result = process_data(sample_ohlcv_data)
    
    duration = time.time() - start
    
    assert duration < 1.0, f"Processing took {duration:.2f}s, expected < 1s"
```

## Coverage Requirements

### Running Coverage

```bash
# Generate coverage report
pytest --cov=core --cov=strategies --cov=monitoring --cov-report=html

# View HTML report
open htmlcov/index.html

# Terminal report with missing lines
pytest --cov=core --cov-report=term-missing

# Fail if coverage below threshold
pytest --cov=core --cov-fail-under=80
```

### Coverage by Module

```bash
# Coverage for specific module
pytest --cov=core.risk_manager tests/test_risk_manager.py

# Coverage for multiple modules
pytest --cov=core --cov=strategies
```

### Excluding Code from Coverage

```python
def debug_function():  # pragma: no cover
    """This function is excluded from coverage."""
    print("Debug info")

if __name__ == "__main__":  # pragma: no cover
    main()
```

## CI/CD Integration

### GitHub Actions

Tests run automatically on:
- Every push to `main` or `develop`
- Every pull request
- Daily at 2 AM UTC (scheduled)

### Workflow Stages

1. **Unit Tests** (10 min) - Fast, parallelized
2. **Integration Tests** (15 min) - After unit tests pass
3. **System Tests** (20 min) - After integration tests pass
4. **Performance Tests** (15 min) - Parallel with others
5. **Coverage Check** (10 min) - Ensure > 80% coverage
6. **Regression Tests** (15 min) - Only on main branch

### Local Pre-commit Checks

```bash
# Install pre-commit hooks
pip install pre-commit
pre-commit install

# Run manually
pre-commit run --all-files

# Test suite before commit
pytest tests/test_*.py -n auto --maxfail=5
```

## Troubleshooting

### Common Issues

#### 1. Import Errors

```bash
# Ensure current directory in PYTHONPATH
export PYTHONPATH="${PYTHONPATH}:$(pwd)"

# Or use pytest with -p flag
pytest -p no:cacheprovider
```

#### 2. Async Test Failures

```python
# Ensure asyncio mode is set
# In pytest.ini:
asyncio_mode = auto

# Or mark explicitly:
@pytest.mark.asyncio
async def test_async():
    pass
```

#### 3. Fixture Not Found

```python
# Ensure conftest.py is in correct location
# tests/conftest.py for global fixtures
# tests/integration/conftest.py for integration-specific fixtures
```

#### 4. Coverage Missing Files

```bash
# Ensure source paths correct in pytest.ini
[coverage:run]
source = core,strategies,monitoring

# Or specify on command line
pytest --cov=core --cov=strategies
```

#### 5. Slow Tests

```bash
# Run tests in parallel
pytest -n auto

# Show slowest tests
pytest --durations=20

# Profile tests
pytest --profile
```

### Debug Mode

```bash
# Drop into debugger on failure
pytest --pdb

# Drop into debugger on first failure
pytest -x --pdb

# Show print statements
pytest -s

# Verbose output with locals
pytest -vv -l
```

### Memory Issues

```bash
# Monitor memory usage
pytest tests/stress/test_memory_pressure.py --memray

# Limit parallel workers
pytest -n 2  # Instead of auto
```

## Best Practices

### DO:

✅ Write descriptive test names
✅ Use fixtures for common setup
✅ Test edge cases and error conditions
✅ Keep tests independent
✅ Use parametrize for multiple inputs
✅ Document test purpose in docstring
✅ Assert one thing per test
✅ Mock external dependencies

### DON'T:

❌ Test implementation details
❌ Share state between tests
❌ Use real broker connections in tests
❌ Commit large test data files
❌ Skip cleanup in fixtures
❌ Use sleep() for timing
❌ Test multiple things in one test
❌ Leave commented-out tests

## Resources

- [Pytest Documentation](https://docs.pytest.org/)
- [Coverage.py Documentation](https://coverage.readthedocs.io/)
- [Testing Best Practices](https://docs.python-guide.org/writing/tests/)

## Support

For test-related issues:
1. Check this documentation
2. Review existing tests for examples
3. Check GitHub Issues
4. Contact the development team

---

**Last Updated**: 2024-10-26
**Maintained By**: AxiomFX Development Team
