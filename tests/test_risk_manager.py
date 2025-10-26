"""
Tests for RiskManager.
"""

import pytest
from datetime import datetime, timedelta
import yaml

from core.risk_manager import RiskManager, RiskCheck, RiskStatus, Position, Trade


@pytest.fixture
def risk_config():
    """Load risk configuration."""
    with open('config/risk.yaml', 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def risk_manager(risk_config):
    """Create risk manager instance."""
    return RiskManager(risk_config, initial_balance=10000.0)


class TestRiskManager:
    """Test RiskManager functionality."""
    
    def test_initialization(self, risk_manager):
        """Test risk manager initializes correctly."""
        assert risk_manager.initial_balance == 10000.0
        assert risk_manager.current_balance == 10000.0
        assert risk_manager.peak_balance == 10000.0
        assert risk_manager.risk_status == RiskStatus.NORMAL
        assert len(risk_manager.positions) == 0
        assert len(risk_manager.trades) == 0
    
    def test_fixed_risk_sizing(self, risk_manager):
        """Test fixed risk position sizing."""
        entry_price = 1.1000
        stop_loss = 1.0950
        account_balance = 10000.0
        
        size = risk_manager._fixed_risk_sizing(
            entry_price, stop_loss, account_balance, 0.01
        )
        
        # Risk = 1% of 10000 = $100
        # Risk per unit = 0.0050
        # Size would be 100 / 0.0050 = 20000 units
        # But max_position_size is 10% = $1000 / 1.10 = 909.09 units
        assert size > 0
        # Size is capped by max_position_size
        max_size = account_balance * risk_manager.max_position_size / entry_price
        assert size == pytest.approx(max_size, rel=0.01)
    
    def test_position_size_with_max_limit(self, risk_manager):
        """Test position size respects maximum limit."""
        entry_price = 1.0000
        stop_loss = 0.9999  # Very tight stop
        account_balance = 10000.0
        
        size = risk_manager._fixed_risk_sizing(
            entry_price, stop_loss, account_balance, 0.01
        )
        
        # Should be capped by max_position_size (10% = $1000 / 1.0 = 1000 units)
        max_size = account_balance * risk_manager.max_position_size / entry_price
        assert size <= max_size
    
    def test_check_trade_approved(self, risk_manager):
        """Test trade approval with good conditions."""
        result = risk_manager.check_trade(
            pair="EUR/USD",
            entry_price=1.1000,
            stop_loss=1.0950,
            signal_type="long",
            account_balance=10000.0,
            current_positions={},
            min_stop_distance_pips=10,
            spread=0.5
        )
        
        assert result.approved
        assert result.position_size > 0
        assert "All risk checks passed" in result.reason
    
    def test_check_trade_stop_too_tight(self, risk_manager):
        """Test trade rejection with tight stop."""
        result = risk_manager.check_trade(
            pair="EUR/USD",
            entry_price=1.1000,
            stop_loss=1.0999,  # Only 1 pip
            signal_type="long",
            account_balance=10000.0,
            current_positions={},
            min_stop_distance_pips=10
        )
        
        assert not result.approved
        assert "too tight" in result.reason.lower()
    
    def test_check_trade_max_positions(self, risk_manager):
        """Test trade rejection when max positions reached."""
        # Fill with existing positions
        existing_positions = {
            f"pos_{i}": Position(
                pair=f"PAIR{i}",
                side="long",
                entry_price=1.0,
                size=100,
                stop_loss=0.99
            )
            for i in range(5)
        }
        
        result = risk_manager.check_trade(
            pair="EUR/USD",
            entry_price=1.1000,
            stop_loss=1.0950,
            signal_type="long",
            account_balance=10000.0,
            current_positions=existing_positions
        )
        
        assert not result.approved
        assert "position count" in result.reason.lower()
    
    def test_open_and_close_position(self, risk_manager):
        """Test opening and closing a position."""
        # Open position
        risk_manager.open_position(
            pair="EUR/USD",
            side="long",
            entry_price=1.1000,
            size=1000,
            stop_loss=1.0950
        )
        
        assert len(risk_manager.positions) == 1
        assert "EUR/USD" in risk_manager.positions
        
        # Close position with profit
        risk_manager.close_position(
            pair="EUR/USD",
            exit_price=1.1050,
            exit_reason="take_profit"
        )
        
        assert len(risk_manager.positions) == 0
        assert len(risk_manager.trades) == 1
        assert risk_manager.current_balance > risk_manager.initial_balance
    
    def test_update_position_mae_mfe(self, risk_manager):
        """Test MAE/MFE tracking."""
        # Open long position
        risk_manager.open_position(
            pair="EUR/USD",
            side="long",
            entry_price=1.1000,
            size=1000,
            stop_loss=1.0950
        )
        
        # Update with price move down (MAE)
        risk_manager.update_position("EUR/USD", 1.0980)
        position = risk_manager.positions["EUR/USD"]
        assert position.mae > 0  # Should have adverse excursion
        
        # Update with price move up (MFE)
        risk_manager.update_position("EUR/USD", 1.1050)
        assert position.mfe > 0  # Should have favorable excursion
    
    def test_drawdown_tracking(self, risk_manager):
        """Test drawdown calculation."""
        # Make a losing trade
        risk_manager.open_position("EUR/USD", "long", 1.1000, 1000, 1.0950)
        risk_manager.close_position("EUR/USD", 1.0950, "stop_loss")  # -$50
        
        metrics = risk_manager.get_risk_metrics()
        assert metrics['current_drawdown'] > 0
    
    def test_circuit_breaker_on_consecutive_losses(self, risk_manager):
        """Test circuit breaker triggers on consecutive losses."""
        # Make 3 consecutive losing trades
        for i in range(3):
            pair = f"PAIR{i}"
            risk_manager.open_position(pair, "long", 1.1000, 1000, 1.0950)
            risk_manager.close_position(pair, 1.0950, "stop_loss")
        
        assert risk_manager.consecutive_losses == 3
        assert risk_manager.risk_status == RiskStatus.PAUSED
        assert risk_manager.pause_until is not None
    
    def test_recovery_mode(self, risk_manager):
        """Test recovery mode activation."""
        # Ensure recovery mode is enabled
        risk_manager.recovery_mode_config["enabled"] = True
        
        # Simulate drawdown to trigger recovery mode
        risk_manager.current_balance = 9000.0  # 10% drawdown
        risk_manager.peak_balance = 10000.0
        
        # Check drawdown limits
        passed, dd = risk_manager._check_drawdown_limits()
        
        # Should enter recovery mode at 10% drawdown
        assert risk_manager.in_recovery_mode
    
    def test_r_multiple_calculation(self, risk_manager):
        """Test R-multiple calculation."""
        # Open position
        entry_price = 1.1000
        stop_loss = 1.0950
        size = 1000
        
        risk_manager.open_position("EUR/USD", "long", entry_price, size, stop_loss)
        
        # Close with 2R profit
        exit_price = 1.1100  # +100 pips vs 50 pip risk = 2R
        risk_manager.close_position("EUR/USD", exit_price, "take_profit")
        
        trade = risk_manager.trades[0]
        assert trade.r_multiple == pytest.approx(2.0, rel=0.1)
    
    def test_portfolio_heat_calculation(self, risk_manager):
        """Test portfolio heat calculation."""
        # Open multiple positions
        positions = {
            "EUR/USD": Position("EUR/USD", "long", 1.1000, 1000, 1.0950),
            "GBP/USD": Position("GBP/USD", "long", 1.3000, 800, 1.2950)
        }
        
        heat = risk_manager._calculate_portfolio_heat(
            position_size=500,
            entry_price=1.0500,
            stop_loss=1.0450,
            account_balance=10000.0,
            current_positions=positions
        )
        
        # Heat should include all position risks
        assert heat > 0
        assert heat < 1.0  # Should be less than 100%
    
    def test_get_risk_metrics(self, risk_manager):
        """Test comprehensive risk metrics."""
        # Make some trades
        risk_manager.open_position("EUR/USD", "long", 1.1000, 1000, 1.0950)
        risk_manager.close_position("EUR/USD", 1.1050, "take_profit")
        
        metrics = risk_manager.get_risk_metrics()
        
        assert 'initial_balance' in metrics
        assert 'current_balance' in metrics
        assert 'total_trades' in metrics
        assert 'win_rate' in metrics
        assert 'total_return' in metrics
        assert metrics['total_trades'] == 1
        assert metrics['winning_trades'] == 1


class TestRiskCheck:
    """Test RiskCheck dataclass."""
    
    def test_risk_check_creation(self):
        """Test creating RiskCheck object."""
        check = RiskCheck(
            approved=True,
            position_size=1000.0,
            reason="Test passed",
            warnings=["Warning 1"],
            risk_metrics={"leverage": 2.5}
        )
        
        assert check.approved
        assert check.position_size == 1000.0
        assert len(check.warnings) == 1
        assert "leverage" in check.risk_metrics


class TestPositionAndTrade:
    """Test Position and Trade dataclasses."""
    
    def test_position_creation(self):
        """Test creating Position object."""
        pos = Position(
            pair="EUR/USD",
            side="long",
            entry_price=1.1000,
            size=1000,
            stop_loss=1.0950,
            take_profit=1.1100
        )
        
        assert pos.pair == "EUR/USD"
        assert pos.side == "long"
        assert pos.entry_price == 1.1000
        assert pos.unrealized_pnl == 0.0
    
    def test_trade_creation(self):
        """Test creating Trade object."""
        trade = Trade(
            pair="EUR/USD",
            side="long",
            entry_price=1.1000,
            exit_price=1.1050,
            size=1000,
            entry_time=datetime.now(),
            exit_time=datetime.now(),
            pnl=50.0,
            pnl_pct=0.045,
            r_multiple=1.0
        )
        
        assert trade.pnl == 50.0
        assert trade.r_multiple == 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
