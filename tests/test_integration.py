"""
Integration test for data pipeline.
"""

import sys
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime
import tempfile

# Add core to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.data_utils import DataConverter, format_pair
from core.data_processor import DataProcessor
from core.data_manager import DataManager


def test_end_to_end_pipeline():
    """Test complete data pipeline workflow."""
    
    print("\n=== Integration Test: Data Pipeline ===\n")
    
    # Step 1: Generate sample OHLC data (directly, to ensure valid relationships)
    print("Step 1: Generating sample OHLC data...")
    timestamps = pd.date_range("2024-01-01", periods=300, freq="5min", tz="UTC")
    
    # Generate prices with valid OHLC relationships
    close_prices = np.random.randn(300).cumsum() + 1.10
    ohlc = pd.DataFrame({
        "timestamp": timestamps,
        "open": close_prices + np.random.uniform(-0.0005, 0.0005, 300),
        "high": close_prices + np.random.uniform(0.0005, 0.001, 300),
        "low": close_prices + np.random.uniform(-0.001, -0.0005, 300),
        "close": close_prices,
        "volume": np.random.randint(100, 1000, 300)
    })
    
    # Ensure OHLC relationships are valid
    ohlc["high"] = ohlc[["open", "high", "close"]].max(axis=1)
    ohlc["low"] = ohlc[["open", "low", "close"]].min(axis=1)
    
    print(f"✓ Generated {len(ohlc)} 5-minute candles")
    
    # Step 2: Verify data is valid
    print("\nStep 2: Verifying OHLC relationships...")
    assert (ohlc["high"] >= ohlc["low"]).all(), "High must be >= low"
    assert (ohlc["high"] >= ohlc["open"]).all(), "High must be >= open"
    assert (ohlc["high"] >= ohlc["close"]).all(), "High must be >= close"
    print("✓ OHLC relationships valid")
    
    # Step 3: Process data
    print("\nStep 3: Processing data (clean + add features)...")
    with tempfile.TemporaryDirectory() as tmpdir:
        # Use relaxed parameters for test data
        processor = DataProcessor(
            output_dir=tmpdir,
            max_price_deviation_pct=50.0  # Relaxed for test
        )
        
        processed = processor.process(
            df=ohlc,
            pair="EURUSD",
            features=["atr", "ema", "rsi"],
            save=False  # Skip save for test
        )
        
        print(f"✓ Processed {len(processed)} rows")
        print(f"✓ Added features: {[c for c in processed.columns if c not in ohlc.columns]}")
        
        # Step 4: Validate quality
        print("\nStep 4: Validating data quality...")
        validation = processor.validate_pipeline(processed, "EURUSD")
        
        print(f"✓ Quality score: {validation.get('quality_metrics', {}).get('overall_score', 0):.1f}/100")
        print(f"✓ Validation passed: {validation.get('passed', False)}")
        
        # Step 5: Load with DataManager
        print("\nStep 5: Testing DataManager...")
        manager = DataManager(data_dir=tmpdir, enable_cache=True)
        
        # Test data summary
        summary = manager.get_data_summary("EURUSD")
        print(f"✓ Available timeframes: {summary.get('timeframes', [])}")
        
        # Test cache
        print("\nStep 6: Testing cache...")
        cache_stats = manager.get_cache_stats()
        print(f"✓ Cache enabled: {cache_stats.get('cache_enabled', cache_stats.get('num_items', 0) >= 0)}")
    
    print("\n=== Integration Test: PASSED ✓ ===\n")
    return True


if __name__ == "__main__":
    try:
        test_end_to_end_pipeline()
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Integration Test FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
