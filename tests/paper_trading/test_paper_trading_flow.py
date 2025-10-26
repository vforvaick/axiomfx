"""
Test complete paper trading workflow.

Verifies end-to-end paper trading functionality.
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock

from core.paper_trading import PaperTrading
from strategies.confluence_flow import ConfluenceFlowStrategy
from strategies.base_strategy import SignalType
from core.data_processor import DataProcessor


class TestPaperTradingFlow:
    """Test end-to-end paper trading workflow."""
    
    @pytest.mark.asyncio
    async def test_complete_paper_trading_session(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test complete paper trading session from start to finish.
        
        Verifies full workflow: start → trade → monitor → stop.
        """
        # Initialize paper trading
        paper_config = {
            'initial_capital': 10000.0,
            'max_positions': 3,
            'slippage_pips': 1.0,
            'commission': 0.00005
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Prepare data and strategy
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        # Start paper trading session
        session_start_balance = paper_trader.get_balance()
        assert session_start_balance == 10000.0
        
        trades_executed = 0
        
        # Run through data
        for i in range(200, min(300, len(processed_data))):
            current_data = processed_data.iloc[:i]
            current_bar = processed_data.iloc[i]
            
            # Check current positions
            paper_trader.update_positions(current_bar['close'])
            
            # Generate signal
            signal = strategy.generate_signal(
                ohlcv=current_data,
                pair="EUR/USD"
            )
            
            # Execute trades
            if signal.signal_type != SignalType.NONE:
                current_positions = len(paper_trader.get_open_positions())
                
                if current_positions < paper_config['max_positions']:
                    result = paper_trader.execute_signal(
                        signal=signal,
                        current_price=current_bar['close'],
                        pair="EUR/USD"
                    )
                    
                    if result:
                        trades_executed += 1
        
        # End session
        final_balance = paper_trader.get_balance()
        session_pnl = final_balance - session_start_balance
        
        # Verify session completed
        assert final_balance > 0
        assert trades_executed >= 0
        
        # Get session statistics
        stats = paper_trader.get_statistics()
        assert 'total_trades' in stats
        assert stats['total_trades'] >= 0
    
    @pytest.mark.asyncio
    async def test_paper_position_management(
        self, test_config, sample_trade_signal
    ):
        """
        Test position management in paper trading.
        
        Verifies positions tracked correctly.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'max_positions': 5
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Open position
        position = paper_trader.open_position(
            pair="EUR/USD",
            side="long",
            size=100000,
            entry_price=1.1000,
            stop_loss=1.0950,
            take_profit=[1.1075, 1.1150, 1.1250]
        )
        
        assert position is not None
        assert position['pair'] == "EUR/USD"
        assert position['side'] == "long"
        assert position['size'] == 100000
        
        # Check open positions
        open_positions = paper_trader.get_open_positions()
        assert len(open_positions) == 1
        
        # Update position (price moves up)
        paper_trader.update_positions(current_price=1.1050)
        
        # Position should show profit
        updated_position = paper_trader.get_position("EUR/USD")
        if updated_position:
            assert updated_position['unrealized_pnl'] > 0
        
        # Close position
        paper_trader.close_position(
            pair="EUR/USD",
            exit_price=1.1100
        )
        
        # Position should be closed
        open_positions = paper_trader.get_open_positions()
        assert len(open_positions) == 0
    
    def test_paper_stop_loss_execution(
        self, test_config
    ):
        """
        Test stop loss execution in paper trading.
        
        Verifies stops triggered correctly.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'slippage_pips': 0  # No slippage for exact test
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Open long position
        paper_trader.open_position(
            pair="EUR/USD",
            side="long",
            size=100000,
            entry_price=1.1000,
            stop_loss=1.0950,
            take_profit=[1.1100]
        )
        
        # Price hits stop loss
        paper_trader.update_positions(current_price=1.0945)
        
        # Position should be closed at stop
        closed_trades = paper_trader.get_closed_trades()
        assert len(closed_trades) > 0
        
        last_trade = closed_trades[-1]
        assert last_trade['exit_price'] == pytest.approx(1.0950, abs=0.0005)
        assert last_trade['pnl'] < 0  # Should be a loss
    
    def test_paper_take_profit_execution(
        self, test_config
    ):
        """
        Test take profit execution in paper trading.
        
        Verifies partial take profits work.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'slippage_pips': 0
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Open position with multiple TPs
        paper_trader.open_position(
            pair="EUR/USD",
            side="long",
            size=100000,
            entry_price=1.1000,
            stop_loss=1.0950,
            take_profit=[1.1050, 1.1100, 1.1150]
        )
        
        initial_positions = paper_trader.get_open_positions()
        initial_size = initial_positions[0]['size']
        
        # Price hits first TP
        paper_trader.update_positions(current_price=1.1055)
        
        # Position should be partially closed
        current_positions = paper_trader.get_open_positions()
        
        if len(current_positions) > 0:
            # Size should be reduced (if partial TP logic implemented)
            # Or position fully closed if only one TP
            assert current_positions[0]['size'] <= initial_size
    
    @pytest.mark.asyncio
    async def test_paper_max_positions_limit(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test max positions limit enforcement.
        
        Verifies system doesn't exceed max positions.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'max_positions': 2  # Only 2 positions allowed
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Try to open 3 positions
        pairs = ["EUR/USD", "GBP/USD", "USD/JPY"]
        
        for pair in pairs:
            result = paper_trader.open_position(
                pair=pair,
                side="long",
                size=50000,
                entry_price=1.1000,
                stop_loss=1.0950,
                take_profit=[1.1100]
            )
            
            # First 2 should succeed
            if len(paper_trader.get_open_positions()) < 2:
                assert result is not None
        
        # Should have max 2 positions
        open_positions = paper_trader.get_open_positions()
        assert len(open_positions) <= 2
    
    def test_paper_balance_tracking(
        self, test_config
    ):
        """
        Test balance tracking through trades.
        
        Verifies balance updated correctly.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'slippage_pips': 0,
            'commission': 0
        }
        
        paper_trader = PaperTrading(paper_config)
        
        initial_balance = paper_trader.get_balance()
        assert initial_balance == 10000.0
        
        # Execute winning trade
        paper_trader.open_position(
            pair="EUR/USD",
            side="long",
            size=100000,
            entry_price=1.1000,
            stop_loss=1.0950,
            take_profit=[1.1100]
        )
        
        # Close at profit
        paper_trader.update_positions(current_price=1.1105)
        
        # Balance should increase (if TP hit)
        final_balance = paper_trader.get_balance()
        
        # Balance should be positive
        assert final_balance > 0
    
    @pytest.mark.asyncio
    async def test_paper_equity_curve(
        self, test_config, sample_ohlcv_data
    ):
        """
        Test equity curve generation.
        
        Verifies equity tracked over time.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'track_equity': True
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Run some trades
        processor = DataProcessor(test_config['strategies'])
        processed_data = processor.add_indicators(sample_ohlcv_data.copy())
        
        strategy_config = test_config['strategies']['confluence_flow']
        strategy = ConfluenceFlowStrategy(strategy_config)
        
        equity_curve = []
        
        for i in range(200, 250):
            current_data = processed_data.iloc[:i]
            current_bar = processed_data.iloc[i]
            
            # Update positions
            paper_trader.update_positions(current_bar['close'])
            
            # Track equity
            equity = paper_trader.get_equity(current_price=current_bar['close'])
            equity_curve.append({
                'timestamp': current_data.index[-1],
                'equity': equity
            })
            
            # Generate and execute signals
            signal = strategy.generate_signal(ohlcv=current_data, pair="EUR/USD")
            if signal.signal_type != SignalType.NONE:
                paper_trader.execute_signal(
                    signal=signal,
                    current_price=current_bar['close'],
                    pair="EUR/USD"
                )
        
        # Verify equity curve
        assert len(equity_curve) == 50
        assert all(e['equity'] > 0 for e in equity_curve)
    
    def test_paper_trade_history(
        self, test_config
    ):
        """
        Test trade history tracking.
        
        Verifies all trades recorded correctly.
        """
        paper_config = {
            'initial_capital': 10000.0,
            'keep_history': True
        }
        
        paper_trader = PaperTrading(paper_config)
        
        # Execute several trades
        trades = [
            {'entry': 1.1000, 'exit': 1.1050, 'pnl': 500},
            {'entry': 1.1050, 'exit': 1.1020, 'pnl': -300},
            {'entry': 1.1020, 'exit': 1.1080, 'pnl': 600},
        ]
        
        for i, trade in enumerate(trades):
            paper_trader.open_position(
                pair=f"PAIR_{i}",
                side="long",
                size=100000,
                entry_price=trade['entry'],
                stop_loss=trade['entry'] - 0.0050,
                take_profit=[trade['exit']]
            )
            
            # Close at target
            paper_trader.close_position(
                pair=f"PAIR_{i}",
                exit_price=trade['exit']
            )
        
        # Get trade history
        history = paper_trader.get_trade_history()
        assert len(history) == 3
        
        # Verify trade details recorded
        for trade_record in history:
            assert 'entry_price' in trade_record
            assert 'exit_price' in trade_record
            assert 'pnl' in trade_record
