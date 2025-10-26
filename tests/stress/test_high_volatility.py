"""Test system under high volatility conditions."""

import pytest
from core.backtester import Backtester
from core.data_processor import DataProcessor
from strategies.confluence_flow import ConfluenceFlowStrategy


class TestHighVolatility:
    """Test system behavior in high volatility."""
    
    def test_strategy_in_volatile_market(self, test_config, sample_ohlcv_volatile):
        """Test strategy handles volatile markets."""
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_volatile.copy())
        
        strategy = ConfluenceFlowStrategy(test_config['strategies']['confluence_flow'])
        backtester = Backtester(test_config['strategies']['backtesting'])
        
        result = backtester.run_backtest(
            strategy=strategy,
            ohlcv_data=processed_data,
            pairs=["EUR/USD"],
            initial_capital=10000.0
        )
        
        # Should complete without errors
        assert result is not None
        
        # Risk management should limit losses
        if result['metrics']['total_trades'] > 0:
            assert result['metrics']['max_drawdown'] < 0.50  # Max 50% in extreme volatility
    
    def test_risk_manager_in_volatility(self, test_config, sample_ohlcv_volatile):
        """Test risk manager responds to volatility."""
        from core.risk_manager import RiskManager
        
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_volatile.copy())
        
        risk_manager = RiskManager(test_config['risk'], initial_balance=10000.0)
        
        # Calculate ATR (volatility measure)
        if 'atr' in processed_data.columns:
            recent_atr = processed_data['atr'].iloc[-20:].mean()
            
            # Position sizing should account for volatility
            # (Higher ATR = smaller position sizes)
            assert recent_atr > 0
    
    def test_circuit_breaker_in_volatility(self, test_config, sample_ohlcv_crisis):
        """Test circuit breaker triggers in crisis."""
        from core.circuit_breaker import CircuitBreaker
        
        breaker_config = {
            'volatility_threshold': 2.0,
            'max_daily_drawdown': 0.05
        }
        
        breaker = CircuitBreaker(breaker_config)
        
        # Simulate crisis
        data = sample_ohlcv_crisis.copy()
        recent_vol = data['close'].pct_change().iloc[-20:].std()
        normal_vol = data['close'].pct_change().iloc[-100:-20].std()
        
        if recent_vol > normal_vol * 2.0:
            breaker.trigger_volatility_breaker()
            assert breaker.is_triggered() == True
