"""
Tests for ExposureManager.
"""

import pytest
import yaml

from core.exposure_manager import ExposureManager, CurrencyExposure


@pytest.fixture
def risk_config():
    """Load risk configuration."""
    with open('config/risk.yaml', 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def exposure_manager(risk_config):
    """Create exposure manager instance."""
    manager = ExposureManager(risk_config)
    manager.set_account_balance(10000.0)
    return manager


class TestExposureManager:
    """Test ExposureManager functionality."""
    
    def test_initialization(self, exposure_manager):
        """Test exposure manager initializes correctly."""
        assert exposure_manager.account_balance == 10000.0
        assert len(exposure_manager.positions) == 0
        assert len(exposure_manager.currency_exposures) == 0
    
    def test_add_single_position(self, exposure_manager):
        """Test adding a single position."""
        exposure_manager.add_position(
            pair="EUR/USD",
            side="long",
            size=1000,
            entry_price=1.1000
        )
        
        assert len(exposure_manager.positions) == 1
        assert len(exposure_manager.currency_exposures) == 2  # EUR and USD
    
    def test_currency_exposure_long_position(self, exposure_manager):
        """Test currency exposure for long position."""
        # Long EUR/USD = long EUR, short USD
        exposure_manager.add_position(
            pair="EUR/USD",
            side="long",
            size=1000,
            entry_price=1.1000
        )
        
        # EUR should have long exposure
        eur = exposure_manager.get_currency_exposure("EUR")
        assert eur is not None
        assert eur.long_exposure > 0
        assert eur.short_exposure == 0
        
        # USD should have short exposure
        usd = exposure_manager.get_currency_exposure("USD")
        assert usd is not None
        assert usd.long_exposure == 0
        assert usd.short_exposure > 0
    
    def test_currency_exposure_short_position(self, exposure_manager):
        """Test currency exposure for short position."""
        # Short EUR/USD = short EUR, long USD
        exposure_manager.add_position(
            pair="EUR/USD",
            side="short",
            size=1000,
            entry_price=1.1000
        )
        
        # EUR should have short exposure
        eur = exposure_manager.get_currency_exposure("EUR")
        assert eur is not None
        assert eur.long_exposure == 0
        assert eur.short_exposure > 0
        
        # USD should have long exposure
        usd = exposure_manager.get_currency_exposure("USD")
        assert usd is not None
        assert usd.long_exposure > 0
        assert usd.short_exposure == 0
    
    def test_net_exposure_calculation(self, exposure_manager):
        """Test net exposure calculation."""
        # Long EUR/USD
        exposure_manager.add_position("EUR/USD", "long", 1000, 1.1000)
        
        # Short EUR/GBP (short EUR, long GBP)
        exposure_manager.add_position("EUR/GBP", "short", 800, 0.8500)
        
        # EUR should have both long and short, resulting in net
        eur = exposure_manager.get_currency_exposure("EUR")
        assert eur.long_exposure > 0
        assert eur.short_exposure > 0
        assert abs(eur.net_exposure) > 0
    
    def test_remove_position(self, exposure_manager):
        """Test removing a position."""
        pos_id = "test_pos_1"
        exposure_manager.add_position(
            pair="EUR/USD",
            side="long",
            size=1000,
            entry_price=1.1000,
            position_id=pos_id
        )
        
        assert len(exposure_manager.positions) == 1
        
        exposure_manager.remove_position(pos_id)
        
        assert len(exposure_manager.positions) == 0
        # Exposures should be recalculated and empty
        assert len(exposure_manager.currency_exposures) == 0
    
    def test_total_exposure(self, exposure_manager):
        """Test total exposure calculation."""
        exposure_manager.add_position("EUR/USD", "long", 1000, 1.1000)  # $1100
        exposure_manager.add_position("GBP/USD", "long", 800, 1.3000)   # $1040
        
        total = exposure_manager.get_total_exposure()
        assert total == pytest.approx(2140.0, rel=0.01)
    
    def test_leverage_calculation(self, exposure_manager):
        """Test leverage calculation."""
        # Add position worth $5000 with $10000 account
        exposure_manager.add_position("EUR/USD", "long", 5000, 1.0000)
        
        leverage = exposure_manager.get_leverage()
        assert leverage == pytest.approx(0.5, rel=0.01)  # 0.5:1 leverage
    
    def test_check_new_position_allowed(self, exposure_manager):
        """Test checking if new position is allowed."""
        # Add some existing positions
        exposure_manager.add_position("EUR/USD", "long", 1000, 1.1000)
        
        # Try to add reasonable position
        allowed, warnings = exposure_manager.check_new_position(
            pair="GBP/USD",
            side="long",
            size=1000,
            entry_price=1.3000
        )
        
        assert allowed
        assert len(warnings) == 0
    
    def test_check_new_position_exceeds_total_exposure(self, exposure_manager):
        """Test new position rejected when total exposure exceeded."""
        # Add positions close to total limit (30% = $3000)
        exposure_manager.add_position("EUR/USD", "long", 2500, 1.0000)
        
        # Try to add position that would exceed limit
        allowed, warnings = exposure_manager.check_new_position(
            pair="GBP/USD",
            side="long",
            size=1000,
            entry_price=1.0000
        )
        
        assert not allowed
        assert any("total exposure" in w.lower() for w in warnings)
    
    def test_check_new_position_exceeds_leverage(self, exposure_manager):
        """Test new position rejected when leverage exceeded."""
        # Try to add position with 11:1 leverage (exceeds 10:1 limit)
        allowed, warnings = exposure_manager.check_new_position(
            pair="EUR/USD",
            side="long",
            size=110000,
            entry_price=1.0000
        )
        
        assert not allowed
        assert any("leverage" in w.lower() for w in warnings)
    
    def test_directional_bias(self, exposure_manager):
        """Test directional bias calculation."""
        # Add long EUR positions
        exposure_manager.add_position("EUR/USD", "long", 1000, 1.1000)
        exposure_manager.add_position("EUR/GBP", "long", 1000, 0.8500)
        
        bias = exposure_manager.get_directional_bias()
        
        # EUR should be long
        assert bias["EUR"] == "long"
        
        # USD and GBP should be short (from the quotes)
        assert bias["USD"] == "short"
        assert bias["GBP"] == "short"
    
    def test_concentration_risk(self, exposure_manager):
        """Test concentration risk calculation."""
        # Add heavily concentrated positions in EUR
        exposure_manager.add_position("EUR/USD", "long", 2000, 1.1000)
        exposure_manager.add_position("EUR/GBP", "long", 1000, 0.8500)
        
        concentration = exposure_manager.get_concentration_risk()
        
        # EUR should have high concentration
        assert "EUR" in concentration
        assert concentration["EUR"] > 0.5  # More than 50% of exposure
    
    def test_hedge_suggestions(self, exposure_manager):
        """Test hedging suggestions."""
        # Create overexposure to EUR (> 80% of 20% limit = > 16%)
        exposure_manager.add_position("EUR/USD", "long", 2000, 1.0000)
        
        suggestions = exposure_manager.get_hedge_suggestions()
        
        # Should suggest hedging EUR
        assert len(suggestions) > 0
        assert suggestions[0]['currency'] == "EUR"
        assert suggestions[0]['hedge_side'] == "short"
    
    def test_rebalancing_suggestions(self, exposure_manager):
        """Test rebalancing suggestions."""
        # Create concentrated portfolio
        exposure_manager.add_position("EUR/USD", "long", 3000, 1.0000)
        exposure_manager.add_position("EUR/GBP", "long", 2000, 0.8500)
        
        suggestions = exposure_manager.get_rebalancing_suggestions()
        
        # Should suggest reducing concentration
        assert len(suggestions) > 0
    
    def test_exposure_breakdown_dataframe(self, exposure_manager):
        """Test exposure breakdown as DataFrame."""
        exposure_manager.add_position("EUR/USD", "long", 1000, 1.1000)
        exposure_manager.add_position("GBP/USD", "short", 800, 1.3000)
        
        df = exposure_manager.get_exposure_breakdown()
        
        assert not df.empty
        assert 'currency' in df.columns
        assert 'net_exposure' in df.columns
        assert len(df) > 0
    
    def test_get_metrics(self, exposure_manager):
        """Test comprehensive metrics."""
        exposure_manager.add_position("EUR/USD", "long", 1000, 1.1000)
        
        metrics = exposure_manager.get_metrics()
        
        assert 'account_balance' in metrics
        assert 'total_positions' in metrics
        assert 'total_exposure' in metrics
        assert 'leverage' in metrics
        assert 'currencies_exposed' in metrics
        assert metrics['total_positions'] == 1
        assert metrics['currencies_exposed'] == 2


class TestCurrencyExposure:
    """Test CurrencyExposure dataclass."""
    
    def test_currency_exposure_creation(self):
        """Test creating CurrencyExposure."""
        exp = CurrencyExposure(
            currency="EUR",
            long_exposure=1000.0,
            short_exposure=500.0,
            net_exposure=500.0,
            gross_exposure=1500.0,
            position_count=2,
            pairs=["EUR/USD", "EUR/GBP"]
        )
        
        assert exp.currency == "EUR"
        assert exp.net_exposure == 500.0
        assert exp.gross_exposure == 1500.0
        assert len(exp.pairs) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
