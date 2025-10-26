Below is the **starter code package** for your autonomous, asymmetric, multi-pair forex system — **`AxiomFX`** — built on best-in-class open-source tools, with industrial-grade structure and your exact requirements.

Instruction: "as a droid orchestrator, you and your agents/team will build the system using project-scaffold.md as the main reference and constitution, then this file as the secondary/auxiliary reference."

---

### 📄 `requirements.txt`
```txt
vectorbt==0.26.10
dukascopy-python==1.5.0
truefx==0.1.2
ccxt==4.4.85
ib_insync==0.10.0
mlfinlab==0.6.0
python-telegram-bot==20.7
influxdb-client==1.40.0
pandas>=2.0.0
numpy>=1.24.0
scikit-learn>=1.3.0
ta==0.10.0
yfinance>=0.2.38  # for VIX proxy
```

Install with:
```bash
pip install -r requirements.txt
```

---

### 📄 `config/pairs.yaml`
```yaml
# config/pairs.yaml
pairs:
  tier1:
    - "EUR/USD"
    - "USD/JPY"
    - "GBP/USD"
    - "AUD/USD"
  tier2:
    - "USD/CAD"
    - "NZD/USD"
    - "EUR/JPY"
  tier3:
    - "XAU/USD"

risk_per_trade: 0.01  # 1%
min_rr_ratio: 2.5
max_spread_pips:
  default: 0.8
  XAU/USD: 1.5

regime:
  use_hmm: false  # set true if you train HMM later
  vix_threshold: 20.0
```

---

### 📄 `strategies/base_strategy.py`
```python
# strategies/base_strategy.py
from abc import ABC, abstractmethod
import pandas as pd

class BaseStrategy(ABC):
    @abstractmethod
    def generate_signal(self, df: pd.DataFrame, confluence_zones: list, regime_state: str) -> dict:
        """
        Returns dict with keys: 'entry', 'side', 'stop', 'tp', 'confluence_hit'
        """
        pass

    def should_trade(self, pair: str, current_spread: float, config: dict) -> bool:
        max_spread = config['max_spread_pips'].get(pair, config['max_spread_pips']['default'])
        return current_spread <= max_spread
```

---

### 📄 `strategies/confluence_flow.py`
```python
# strategies/confluence_flow.py
import pandas as pd
import numpy as np
from .base_strategy import BaseStrategy

class ConfluenceFlowStrategy(BaseStrategy):
    def __init__(self):
        pass

    def _detect_liquidity_sweep(self, df: pd.DataFrame) -> pd.Series:
        # Simple: price takes out recent swing low/high
        window = 24  # 24 candles
        swing_low = df['low'].rolling(window).min().shift(1)
        swing_high = df['high'].rolling(window).max().shift(1)
        swept_low = (df['low'] < swing_low) & (df['close'] > swing_low)
        swept_high = (df['high'] > swing_high) & (df['close'] < swing_high)
        return swept_low | swept_high

    def _find_confluence_zones(self, df: pd.DataFrame) -> list:
        # Simplified: use daily S/R + 61.8% Fib from last major swing
        # In production: integrate external S/R detection or ML
        recent_high = df['high'].max()
        recent_low = df['low'].min()
        range_ = recent_high - recent_low
        fib618 = recent_low + 0.618 * range_
        ema200 = df['close'].ewm(span=200).mean().iloc[-1]
        # Return zones near price
        current_price = df['close'].iloc[-1]
        zones = []
        for level in [fib618, ema200, recent_high, recent_low]:
            if abs(level - current_price) / current_price < 0.005:  # within 0.5%
                zones.append(level)
        return zones

    def generate_signal(self, df: pd.DataFrame, confluence_zones: list, regime_state: str) -> dict:
        if regime_state == "risk_off":
            return {'entry': False}

        liquidity_sweep = self._detect_liquidity_sweep(df).iloc[-1]
        if not liquidity_sweep or not confluence_zones:
            return {'entry': False}

        price = df['close'].iloc[-1]
        atr = df['atr'].iloc[-1]
        stop_dist = 1.2 * atr

        # Assume reversal after sweep → long if swept low, short if swept high
        swept_low = df['low'].iloc[-1] < df['low'].rolling(24).min().shift(1).iloc[-1]
        side = 'long' if swept_low else 'short'

        if side == 'long':
            stop = price - stop_dist
            tp = price + 2.5 * stop_dist  # RR ≥ 1:2.5
        else:
            stop = price + stop_dist
            tp = price - 2.5 * stop_dist

        return {
            'entry': True,
            'side': side,
            'stop': stop,
            'tp': tp,
            'confluence_hit': confluence_zones[0] if confluence_zones else None
        }
```

---

### 📄 `scripts/download_data.py`
```python
# scripts/download_data.py
from dukascopy import Dukascopy
import os
import pandas as pd

def download_dukascopy_pair(pair: str, start: str, end: str, output_dir: str = "data/raw"):
    os.makedirs(output_dir, exist_ok=True)
    symbol_map = {
        "EUR/USD": "EURUSD",
        "USD/JPY": "USDJPY",
        "GBP/USD": "GBPUSD",
        "AUD/USD": "AUDUSD",
        "USD/CAD": "USDCAD",
        "NZD/USD": "NZDUSD",
        "EUR/JPY": "EURJPY",
        "XAU/USD": "XAUUSD"
    }
    symbol = symbol_map.get(pair)
    if not symbol:
        raise ValueError(f"Pair {pair} not supported")

    dc = Dukascopy()
    df = dc.get_ticks(symbol, start, end)
    df.to_parquet(f"{output_dir}/{pair.replace('/', '_')}_ticks.parquet")
    print(f"Saved {pair} ticks to {output_dir}")

if __name__ == "__main__":
    # Example: download last 2 years
    download_dukascopy_pair("EUR/USD", "2023-01-01", "2025-10-26")
```

---

### 📄 `core/backtester.py`
```python
# core/backtester.py
import vectorbt as vbt
import pandas as pd
import numpy as np
from strategies.confluence_flow import ConfluenceFlowStrategy

def apply_three_exits(entries, price, atr, confluence_tp, timestamps):
    # Rule 1: Partial TP at confluence (50% position)
    tp1 = confluence_tp

    # Rule 2: Trailing stop (1.8x ATR)
    trailing_stop = price - 1.8 * atr  # for longs; handle shorts separately in full version

    # Rule 3: Time decay exit
    df = pd.DataFrame({'price': price, 'timestamp': timestamps})
    df['new_high'] = df['price'].expanding().max()
    df['hours_since_new_high'] = (
        (df['timestamp'] - df[df['price'] == df['new_high']].groupby(df['new_high']).timestamp.transform('max'))
        .dt.total_seconds() / 3600
    )
    vol_collapse = atr < (pd.Series(atr).rolling(48).mean() * 0.5)
    time_exit = (df['hours_since_new_high'] > 24) & vol_collapse.values

    # Combine: exit fully if time_exit, else trail
    exits = time_exit | (price <= trailing_stop)
    return exits

def run_backtest(df: pd.DataFrame, pair: str):
    # Add ATR
    df['atr'] = vbt.ATR.run(df['high'], df['low'], df['close'], window=14).atr

    # Detect signals
    strategy = ConfluenceFlowStrategy()
    confluence_zones = strategy._find_confluence_zones(df)
    signal = strategy.generate_signal(df, confluence_zones, regime_state="trending")

    if not signal['entry']:
        return None

    # Simplified: assume entry on last bar
    entries = pd.Series(False, index=df.index)
    entries.iloc[-1] = True

    # Use VectorBT for portfolio
    pf = vbt.Portfolio.from_signals(
        close=df['close'],
        entries=entries,
        exits=False,  # we'll manage exits manually in full version
        init_cash=10000,
        fees=0.00008,  # 0.8 pips spread approx
        sl_stop=abs(df['close'] - signal['stop']) / df['close'],
        tp_stop=abs(signal['tp'] - df['close']) / df['close']
    )
    return pf.stats()
```

---

### 📄 `monitoring/telegram_bot.py` (Skeleton)
```python
# monitoring/telegram_bot.py
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
import asyncio

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🟢 System running. Equity: $10,250 (+2.5%)")

async def emergency_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Set global flag to halt trading
    with open("system_halt.flag", "w") as f:
        f.write("STOP")
    await update.message.reply_text("🛑 All trading paused.")

def main():
    app = Application.builder().token("YOUR_TELEGRAM_BOT_TOKEN").build()
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("emergency_stop", emergency_stop))
    app.run_polling()

if __name__ == "__main__":
    main()
```

> 🔑 Get token from [@BotFather](https://t.me/BotFather) on Telegram.

---

### 📄 `docker-compose.yml` (for Grafana + InfluxDB)
```yaml
# docker-compose.yml
version: '3'
services:
  influxdb:
    image: influxdb:2.7
    ports:
      - "8086:8086"
    volumes:
      - influxdb_data:/var/lib/influxdb2
    environment:
      - DOCKER_INFLUXDB_INIT_MODE=setup
      - DOCKER_INFLUXDB_INIT_USERNAME=admin
      - DOCKER_INFLUXDB_INIT_PASSWORD=password
      - DOCKER_INFLUXDB_INIT_ORG=axiomfx
      - DOCKER_INFLUXDB_INIT_BUCKET=metrics

  grafana:
    image: grafana/grafana:latest
    ports:
      - "3000:3000"
    depends_on:
      - influxdb
    volumes:
      - grafana_data:/var/lib/grafana

volumes:
  influxdb_data:
  grafana_data:
```

Run with:
```bash
docker-compose up -d
```
Then go to `http://localhost:3000`, log in (`admin/admin`), and connect to InfluxDB.

---

## ✅ Next Steps for You

1. **Create the folder structure** shown earlier.
2. **Paste these files** into their respective paths.
3. **Get a Telegram bot token** and fill it in.
4. Run `scripts/download_data.py` to get EUR/USD ticks.
5. Expand `core/backtester.py` to support **shorts**, **multi-pair**, and **full exit logic**.
