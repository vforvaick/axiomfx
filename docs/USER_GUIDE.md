# AxiomFX User Guide

**Version 1.0.0** | **Last Updated: October 26, 2025**

Complete guide for using the AxiomFX autonomous forex trading system.

---

## Table of Contents

1. [Getting Started](#getting-started)
2. [Understanding the System](#understanding-the-system)
3. [Configuration Walkthrough](#configuration-walkthrough)
4. [Running Your First Backtest](#running-your-first-backtest)
5. [Interpreting Backtest Results](#interpreting-backtest-results)
6. [Setting Up Paper Trading](#setting-up-paper-trading)
7. [Monitoring Performance](#monitoring-performance)
8. [Using the Telegram Bot](#using-the-telegram-bot)
9. [Reading Grafana Dashboards](#reading-grafana-dashboards)
10. [Best Practices](#best-practices)
11. [Common Workflows](#common-workflows)

---

## Getting Started

### What You Need

Before starting, ensure you have:

- ✅ **Computer**: Mac, Linux, or Windows with 8GB RAM
- ✅ **Python 3.10+**: Check with `python3 --version`
- ✅ **Internet**: Stable connection for data and trading
- ✅ **Broker Account**: OANDA practice account (free)
- ✅ **Time**: 30 minutes for initial setup

### Installation Steps

#### 1. Download AxiomFX

```bash
git clone <repository-url>
cd axiomfx-droid-orc
```

#### 2. Create Virtual Environment

**On Mac/Linux**:
```bash
python3 -m venv venv
source venv/bin/activate
```

**On Windows**:
```bash
python -m venv venv
venv\Scripts\activate
```

You should see `(venv)` in your terminal.

#### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

This takes 2-5 minutes. You'll see many packages installing.

#### 4. Create Environment File

```bash
cp .env.example .env
```

Edit `.env` with your favorite text editor:

```bash
# Required for paper/live trading
OANDA_PRACTICE_API_KEY=your_key_here
OANDA_PRACTICE_ACCOUNT_ID=your_account_id

# Optional for Telegram notifications
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_USER_ID=your_user_id

# Optional for metrics
INFLUXDB_TOKEN=your_influxdb_token
```

**How to get OANDA credentials**:
1. Go to https://www.oanda.com
2. Sign up for a practice account (free)
3. Go to "Manage API Access"
4. Generate an API key
5. Copy key and account ID to `.env`

#### 5. Verify Installation

```bash
pytest tests/ -v
```

If you see all tests passing (green), you're ready! 🎉

---

## Understanding the System

### System Overview

AxiomFX has 4 main components:

```
┌─────────────────────────────────────────────────┐
│                  STRATEGIES                     │
│  (Generate trading signals)                     │
│  - ConfluenceFlow (trend)                       │
│  - Mean Reversion (range)                       │
└────────────┬────────────────────────────────────┘
             │ Signals
┌────────────▼────────────────────────────────────┐
│                 RISK MANAGER                    │
│  (Check if trade is safe)                       │
│  - Position sizing                              │
│  - Drawdown limits                              │
│  - Circuit breakers                             │
└────────────┬────────────────────────────────────┘
             │ Approved
┌────────────▼────────────────────────────────────┐
│                  EXECUTOR                       │
│  (Execute trades)                               │
│  - Send orders to broker                        │
│  - Track positions                              │
│  - Manage exits                                 │
└────────────┬────────────────────────────────────┘
             │ Events
┌────────────▼────────────────────────────────────┐
│                 MONITORING                      │
│  (Track and alert)                              │
│  - Telegram bot                                 │
│  - Grafana dashboards                           │
│  - Email alerts                                 │
└─────────────────────────────────────────────────┘
```

### How It Works

**Normal Trading Flow**:

1. **Market Data** → System fetches OHLC data from broker
2. **Strategy Analysis** → Strategy analyzes data for setup
3. **Signal Generation** → If setup found, generate trade signal
4. **Risk Check** → Risk manager validates signal
5. **Order Execution** → Execute approved order
6. **Position Monitoring** → Track position, manage exits
7. **Alerts** → Notify you via Telegram

**Safety Flow**:

- **Before Trade**: Check drawdown, position limits, correlation
- **During Trade**: Monitor unrealized P&L, trailing stops
- **After Trade**: Update statistics, check circuit breakers
- **Emergency**: Kill switch stops all trading immediately

### Key Concepts

**Strategies**:
- **ConfluenceFlow**: Trades strong trends with multiple confirmations
- **Mean Reversion**: Trades bounces from support/resistance

**Risk Management**:
- **Position Sizing**: Risk 1% per trade
- **Stop Loss**: 1.2 × ATR (Average True Range)
- **Take Profit**: Multiple targets (1.5R, 2.5R, 4.0R)
- **R-Multiple**: How much you risked (1R = your stop loss)

**Monitoring**:
- **Equity**: Total account value (balance + unrealized P&L)
- **Drawdown**: Peak-to-trough decline
- **Sharpe Ratio**: Risk-adjusted return (> 1.2 is good)
- **Win Rate**: Percentage of winning trades

---

## Configuration Walkthrough

### Step 1: Select Trading Pairs

Edit `config/pairs.yaml`:

```yaml
tier1_pairs:
  - symbol: "EUR/USD"
    enabled: true       # ← Set to false to disable
    max_spread: 0.0008  # Maximum 0.8 pips
    
  - symbol: "GBP/USD"
    enabled: true
    max_spread: 0.0012
    
  - symbol: "USD/JPY"
    enabled: false      # ← Disabled
    max_spread: 0.008

global_settings:
  max_concurrent_pairs: 5  # Trade max 5 pairs at once
```

**Recommendations**:
- **Beginners**: Start with 1-2 pairs (EUR/USD, GBP/USD)
- **Intermediate**: 3-5 pairs
- **Advanced**: Up to 8 pairs

### Step 2: Configure Risk

Edit `config/risk.yaml`:

```yaml
position_sizing:
  risk_per_trade: 0.01  # Risk 1% per trade

account_protection:
  max_drawdown:
    daily: 0.03    # Stop if lose 3% in one day
    total: 0.15    # Stop if total drawdown reaches 15%
    
  circuit_breakers:
    max_consecutive_losses: 3  # Pause after 3 losses
    pause_duration_hours: 24   # Stay paused for 24h
```

**Recommendations**:
- **Conservative**: risk_per_trade: 0.005 (0.5%), daily: 0.02 (2%)
- **Moderate**: risk_per_trade: 0.01 (1%), daily: 0.03 (3%)
- **Aggressive**: risk_per_trade: 0.02 (2%), daily: 0.05 (5%)

⚠️ **Never** risk more than 2% per trade!

### Step 3: Set Up Broker

Edit `config/brokers.yaml`:

```yaml
paper_broker:
  name: "oanda_practice"
  type: "ccxt"
  enabled: true
  credentials:
    apiKey: "${OANDA_PRACTICE_API_KEY}"
    account: "${OANDA_PRACTICE_ACCOUNT_ID}"

execution:
  default_order_type: "market"
  max_slippage_pips: 2.0
  retry_attempts: 3
```

Make sure credentials are in `.env`, not here!

### Step 4: Configure Strategy

Edit `config/strategies.yaml`:

```yaml
active_strategies:
  - name: "confluence_flow"
    enabled: true
    weight: 0.7  # Use 70% of capital
    
  - name: "mean_reversion"
    enabled: false  # Disabled for now
    weight: 0.3

confluence_flow:
  entry:
    min_confluence_score: 3  # Need 3+ confirmations
  exit:
    trailing_stop:
      enabled: true
      atr_multiplier: 1.8
```

**Tip**: Start with just ConfluenceFlow strategy enabled.

### Configuration Checklist

Before proceeding:

- [ ] Pairs configured (`config/pairs.yaml`)
- [ ] Risk limits set (`config/risk.yaml`)
- [ ] Broker connected (`config/brokers.yaml`)
- [ ] Strategy configured (`config/strategies.yaml`)
- [ ] Credentials in `.env` file
- [ ] All sensitive data excluded from git

---

## Running Your First Backtest

### Quick Backtest

Let's test EUR/USD over 5 years:

```bash
python examples/backtest_example.py \
    --strategy confluence_flow \
    --pairs EURUSD \
    --start-date 2020-01-01 \
    --end-date 2024-12-31
```

Expected output:
```
Loading data...
Running backtest...
Progress: 100%|██████████| 10000/10000 [00:15<00:00]

Results:
========================================
Sharpe Ratio:      1.45
Max Drawdown:      -12.3%
Win Rate:          48.2%
Profit Factor:     1.72
Total Return:      +87.5%
Total Trades:      127
========================================

Equity curve saved to: results/equity_curve.png
Full report saved to: results/backtest_report.html
```

### Backtest with Python

Create a script `my_backtest.py`:

```python
from core import Backtester
from strategies import ConfluenceFlowStrategy
import pandas as pd
import yaml

# Load configuration
with open('config/strategies.yaml') as f:
    config = yaml.safe_load(f)

# Load historical data
# (You need to download this first - see data download section)
ohlcv = pd.read_parquet('data/processed/EURUSD_4H.parquet')

# Create backtester
backtester = Backtester(config['backtesting'])
strategy = ConfluenceFlowStrategy(config['confluence_flow'])

# Run backtest
result = backtester.run_backtest(
    strategy=strategy,
    ohlcv_data=ohlcv,
    pairs=['EUR/USD']
)

# Print key metrics
print(f"Sharpe Ratio: {result.metrics['sharpe_ratio']:.2f}")
print(f"Max Drawdown: {result.metrics['max_drawdown']:.2%}")
print(f"Win Rate: {result.metrics['win_rate']:.2%}")
print(f"Total Return: {result.metrics['total_return']:.2%}")

# Generate report
result.plot_equity_curve('my_equity.png')
result.export_trades_csv('my_trades.csv')
```

Run it:
```bash
python my_backtest.py
```

### Downloading Historical Data

Before your first backtest, download data:

```bash
# Download 10 years of EUR/USD 4H data
python scripts/download_data.py \
    --pair EURUSD \
    --timeframe 4h \
    --start 2015-01-01 \
    --end 2024-12-31
```

Data is saved to `data/processed/EURUSD_4H.parquet`.

---

## Interpreting Backtest Results

### Key Metrics Explained

#### Sharpe Ratio
**What**: Risk-adjusted return
**Good**: > 1.2
**Excellent**: > 2.0
**Meaning**: Higher is better. Measures return per unit of risk.

**Example**: Sharpe 1.5 means you earned 1.5% return for every 1% of volatility.

#### Maximum Drawdown
**What**: Largest peak-to-trough decline
**Target**: < 15%
**Critical**: < 20%
**Meaning**: Worst losing streak you experienced.

**Example**: Max DD of -12% means at one point you were down 12% from your peak.

#### Win Rate
**What**: Percentage of winning trades
**Target**: > 45% (for ConfluenceFlow)
**Meaning**: Higher is not always better! A 40% win rate with 3:1 R:R is profitable.

#### Profit Factor
**What**: Gross profit ÷ Gross loss
**Good**: > 1.5
**Excellent**: > 2.0
**Meaning**: How much you make vs lose.

**Example**: PF of 1.7 means you make $1.70 for every $1.00 you lose.

#### Total Return
**What**: Overall profit/loss percentage
**Target**: Depends on timeframe
**Meaning**: Your overall profit.

**Example**: +87% return over 5 years = ~13% annual return.

### Reading the Equity Curve

The equity curve shows your account balance over time:

```
Equity Curve
  120k ┤                           ╭╮
       │                       ╭───╯╰╮
  110k ┤                   ╭───╯     ╰╮
       │               ╭───╯          ╰╮
  100k ┼───────────────╯               ╰╮
       │                                ╰─╮
   90k ┤                                  │
       └────────────────────────────────────
        Jan   Mar   May   Jul   Sep   Nov
```

**What to look for**:
- ✅ **Smooth uptrend**: Consistent profits
- ✅ **Small drawdowns**: Good risk control
- ⚠️ **Large spikes**: Could be luck, not skill
- ❌ **Deep drawdowns**: Strategy struggles in certain periods

### Analyzing Trade Distribution

Look at the trade analysis:

```
Trade Analysis
─────────────────────────────────────────
Winners:      61 (48.0%)
Losers:       66 (52.0%)
Avg Winner:   +$850
Avg Loser:    -$380
Largest Win:  +$2,400
Largest Loss: -$950
─────────────────────────────────────────
```

**What to check**:
- ✅ Avg Winner > 2× Avg Loser (asymmetric returns)
- ✅ Largest Loss < 2× Avg Loss (controlled risk)
- ⚠️ If Largest Win >>> Avg Winner (strategy may depend on outliers)

### Red Flags

⚠️ **Warning signs in backtest results**:

1. **Too Good to Be True**
   - Sharpe > 3.0
   - Win rate > 80%
   - No losing months
   - → Likely lookahead bias or overfitting

2. **Unstable Returns**
   - All profits from 1-2 lucky trades
   - Long flat periods
   - → Strategy may not be robust

3. **High Drawdowns**
   - Max DD > 25%
   - Many drawdowns > 15%
   - → Unacceptable risk

4. **Low Trade Count**
   - < 100 trades in 5 years
   - → Not enough statistical significance

### What Good Looks Like

**Example of solid backtest**:
```
Period: 2020-2024 (5 years)
─────────────────────────────────────────
Sharpe Ratio:      1.42
Max Drawdown:      -13.8%
Win Rate:          47.5%
Profit Factor:     1.68
Total Return:      +93.2%
Total Trades:      143
Avg Hold Time:     28 hours
─────────────────────────────────────────
Best Month:        +12.3%
Worst Month:       -8.4%
Positive Months:   35 / 60 (58%)
─────────────────────────────────────────
```

This shows:
- ✅ Excellent Sharpe (1.42)
- ✅ Controlled drawdown (-13.8%)
- ✅ Realistic win rate (47.5%)
- ✅ Good profit factor (1.68)
- ✅ Sufficient trades (143)
- ✅ More up months than down

---

## Setting Up Paper Trading

Paper trading lets you test with real market data but fake money.

### Step 1: Verify Configuration

```bash
# Check your config files
cat config/pairs.yaml    # Verify pairs enabled
cat config/risk.yaml     # Verify risk limits
cat .env | grep OANDA    # Verify credentials set
```

### Step 2: Test Broker Connection

```bash
python examples/test_broker_connection.py
```

Expected output:
```
Connecting to OANDA practice...
✓ Connected successfully
Account Balance: $100,000.00
Account ID: 001-004-1234567-001
Status: Active
```

If this fails, check:
- API key in `.env` is correct
- Internet connection
- OANDA practice account is active

### Step 3: Start Paper Trading

```bash
python examples/paper_trading_example.py
```

Expected output:
```
AxiomFX Paper Trading
═══════════════════════════════════════
Broker:          OANDA Practice
Initial Balance: $100,000.00
Strategies:      ConfluenceFlow
Pairs:           EUR/USD, GBP/USD
Risk per Trade:  1.0%
═══════════════════════════════════════

[2025-10-26 10:15:30] INFO  | System started
[2025-10-26 10:15:31] INFO  | Connected to OANDA Practice
[2025-10-26 10:15:32] INFO  | Monitoring 2 pairs...
[2025-10-26 10:15:33] INFO  | Telegram bot started

Press Ctrl+C to stop
```

System is now running! 🎉

### Step 4: Monitor First Trade

Send `/status` to your Telegram bot:

```
📊 AxiomFX Status

💰 Balance: $100,000.00
📈 Equity: $100,000.00
📉 P&L Today: $0.00 (0.00%)

📍 Open Positions: 0
⏸️ Paused Pairs: 0

Last Update: 2025-10-26 10:16:00
```

When the first trade triggers, you'll get:

```
🚀 NEW TRADE

Pair: EUR/USD
Direction: LONG
Entry: 1.0850
Stop Loss: 1.0820 (-30 pips)
Take Profit:
  50% @ 1.0895 (+45 pips, 1.5R)
  30% @ 1.0925 (+75 pips, 2.5R)
  20% @ 1.0970 (+120 pips, 4.0R)

Risk: $1,000 (1.0%)
Position Size: 33,333 units

Reason: Liquidity sweep + confluence
```

### Step 5: Let It Run

**Recommended timeline**:
- **Week 1**: Watch closely, verify everything works
- **Month 1**: Check daily via Telegram
- **Month 2-3**: Check weekly, let it run
- **After 3 months**: Evaluate results

### Paper Trading Checklist

After 3 months, evaluate:

- [ ] Sharpe ratio > 1.2
- [ ] Max drawdown < 15%
- [ ] Win rate matches backtest (±10%)
- [ ] Total return matches backtest (±20%)
- [ ] No unexpected errors in logs
- [ ] Risk limits triggered correctly
- [ ] Telegram alerts working
- [ ] Emergency stop tested and works

If all ✅, consider live trading with small size!

---

## Monitoring Performance

### Daily Monitoring Routine

**Morning (5 minutes)**:

1. Check Telegram:
   ```
   /status    # Overall status
   /today     # Today's performance
   ```

2. Quick review:
   - Any new positions overnight?
   - P&L within expectations?
   - Any alerts triggered?

**Evening (10 minutes)**:

1. Detailed check:
   ```
   /positions  # Open positions
   /risk       # Risk metrics
   /today      # Full day summary
   ```

2. Grafana review:
   - Open Grafana: http://localhost:3000
   - Check equity curve
   - Review drawdown meter
   - Verify all systems healthy

### Weekly Review (30 minutes)

Every Sunday:

1. **Performance Review**:
   ```
   /week      # This week's summary
   ```
   
2. **Check Grafana**:
   - Equity curve trend
   - Win rate by pair
   - Execution quality metrics

3. **Review Logs**:
   ```bash
   # Check for errors
   grep ERROR logs/axiomfx.log | tail -20
   
   # Check rejected trades
   grep REJECTED logs/axiomfx.log
   ```

4. **Risk Assessment**:
   - Current drawdown level
   - Consecutive losses count
   - Exposure across pairs
   - Correlation between positions

5. **Action Items**:
   - Adjust pair selection if needed
   - Review any triggered circuit breakers
   - Update risk limits if necessary

### Monthly Review (2 hours)

Every month end:

1. **Generate Report**:
   ```bash
   python scripts/generate_monthly_report.py --month 2025-10
   ```

2. **Compare to Backtest**:
   - Monthly return vs expected
   - Sharpe ratio vs backtest
   - Max drawdown vs backtest
   - Trade count vs expected

3. **Strategy Analysis**:
   - Which pairs performed best?
   - Which setups worked well?
   - Any patterns in losers?
   - Market regime impact?

4. **Optimization Check**:
   - Is strategy still performing?
   - Should parameters be adjusted?
   - Any new pairs to add?

### Key Metrics to Track

**Daily**:
- P&L today
- Drawdown level
- Open positions count

**Weekly**:
- Win rate
- Profit factor
- Sharpe ratio

**Monthly**:
- Total return
- Max drawdown
- R-multiples distribution
- Trade count by pair

---

## Using the Telegram Bot

### Setup

1. **Create Bot**:
   - Open Telegram, search for @BotFather
   - Send `/newbot`
   - Follow instructions
   - Save token to `.env`

2. **Get Your User ID**:
   - Search for @userinfobot
   - Send `/start`
   - Copy your ID to `.env`

3. **Start Bot**:
   ```bash
   python monitoring/telegram_bot.py
   ```

4. **Test**:
   - Open Telegram
   - Find your bot
   - Send `/start`

### Command Reference

#### Status Commands

**`/status`** - Quick overview
```
📊 AxiomFX Status
💰 Balance: $102,450.00
📈 Equity: $103,120.00 (+$670)
📉 P&L Today: +$320 (+0.31%)
📍 Open Positions: 2
```

**`/positions`** - Detailed positions
```
📍 Open Positions (2)

1️⃣ EUR/USD LONG
Entry: 1.0850 (4h ago)
Current: 1.0872 (+22 pips)
Size: 50,000 units
Unrealized: +$110 (+1.1R)
Stop: 1.0820 | TP: 1.0895/1.0925

2️⃣ GBP/USD SHORT
Entry: 1.2650 (1h ago)
Current: 1.2648 (+2 pips)
Size: 40,000 units
Unrealized: +$8 (+0.1R)
Stop: 1.2680 | TP: 1.2605/1.2580
```

**`/equity`** - Equity chart (30 days)
```
[Sends PNG chart of equity curve]
```

#### Performance Commands

**`/today`** - Today's performance
```
📅 Today (2025-10-26)

Trades: 3 (2 closed, 1 open)
✅ Winners: 2
❌ Losers: 0
💰 Realized P&L: +$420
📊 Unrealized: +$110
📈 Total: +$530 (+0.52%)

Best Trade: EUR/USD +$280 (2.8R)
```

**`/week`** - This week
```
📅 This Week (Oct 21-26)

Trades: 12 (11 closed, 1 open)
✅ Winners: 6 (54.5%)
❌ Losers: 5 (45.5%)
💰 P&L: +$1,840 (+1.82%)
📊 Sharpe: 1.38

Best: +$580 | Worst: -$240
Avg Winner: +$420 | Avg Loser: -$180
```

**`/month`** - This month
```
📅 October 2025 (26 days)

Trades: 47 (45 closed, 2 open)
✅ Winners: 23 (51.1%)
❌ Losers: 22 (48.9%)
💰 P&L: +$6,720 (+6.72%)
📊 Sharpe: 1.45
📉 Max DD: -2.8%

Return: +6.72% (YTD: +18.4%)
```

#### Control Commands

**`/pause EURUSD`** - Pause pair
```
⏸️ Paused EUR/USD

No new trades will be opened.
Existing positions remain open.
Use /resume EURUSD to resume.
```

**`/resume EURUSD`** - Resume pair
```
▶️ Resumed EUR/USD

Trading enabled for EUR/USD.
```

**`/emergency_stop`** - KILL SWITCH
```
🚨 EMERGENCY STOP ACTIVATED

All trading STOPPED.
All pairs paused.
Existing positions remain open.

Use /resume_all to reactivate.
Reason: Manual emergency stop
```

#### Analysis Commands

**`/risk`** - Risk metrics
```
🛡️ Risk Metrics

Exposure: 18.5% / 30% max
Leverage: 3.2x / 10x max
Portfolio Heat: 2.1%

Drawdown:
  Current: -1.2%
  Max Today: -1.8%
  Max Total: -4.5%

Limits:
  Daily Loss: 0.6% / 3.0%
  Consecutive Losses: 0 / 3

Status: ✅ HEALTHY
```

**`/backtest confluence_flow EURUSD`** - Run backtest
```
🧪 Running backtest...
Strategy: confluence_flow
Pair: EUR/USD
Period: Last 3 months

⏳ Please wait 30-60 seconds...
```

(Then sends results)

#### System Commands

**`/logs`** - Recent logs
```
📋 Last 10 Log Entries

[10:15:30] INFO: System started
[10:15:31] INFO: Connected to broker
[10:23:45] INFO: New signal: EUR/USD
[10:23:46] INFO: Risk check passed
[10:23:47] INFO: Order executed
...
```

**`/config`** - Current config
```
⚙️ Configuration

Pairs: 2 enabled (EUR/USD, GBP/USD)
Strategies: ConfluenceFlow (70%)
Risk/Trade: 1.0%
Daily Limit: 3.0%
Max Positions: 5
```

### Alert Messages

You'll automatically receive alerts:

**Trade Entry**:
```
🚀 NEW TRADE
EUR/USD LONG @ 1.0850
Risk: $1,000 (1.0%)
Target: 1.5R, 2.5R, 4.0R
```

**Trade Exit**:
```
✅ CLOSED WINNER
EUR/USD LONG
Entry: 1.0850 | Exit: 1.0895
Profit: +$750 (+1.5R)
Duration: 8h 23m
```

**Risk Alert**:
```
⚠️ RISK ALERT
Daily loss limit: 2.1% / 3.0%
Approaching daily limit.
Consider reducing risk.
```

**Circuit Breaker**:
```
🔴 CIRCUIT BREAKER
3 consecutive losses detected
Trading PAUSED for 24 hours
Manual override: /resume_all
```

### Best Practices

**DO**:
- ✅ Check `/status` daily
- ✅ Review `/week` every Sunday
- ✅ Test `/emergency_stop` regularly
- ✅ Keep bot token secret

**DON'T**:
- ❌ Share bot with others
- ❌ Ignore risk alerts
- ❌ Override stops frequently
- ❌ Trade manually during bot operation

---

## Reading Grafana Dashboards

### Accessing Grafana

1. Open browser: http://localhost:3000
2. Login (default): admin / admin
3. Select "AxiomFX Trading Dashboard"

### Dashboard Overview

The dashboard has 8 rows:

1. **Key Metrics** - Quick overview
2. **Equity Curve** - Balance over time
3. **Drawdown** - Current and historical DD
4. **Performance** - Sharpe, profit factor, win rate
5. **Risk Gauges** - Exposure and portfolio heat
6. **Trade Statistics** - Recent trades table
7. **Pair Performance** - P&L by pair
8. **System Health** - CPU, memory, latency

### Key Panels Explained

#### 1. Current Equity

```
┌─────────────────────┐
│ Current Equity      │
│                     │
│    $103,450         │
│    +3.45% ↗         │
└─────────────────────┘
```

**Green**: Profitable
**Red**: In drawdown
**Number**: Current account value

#### 2. Today's P&L

```
┌─────────────────────┐
│ Today's P&L         │
│                     │
│    +$420            │
│    +0.41% ↗         │
└─────────────────────┘
```

**Thresholds**:
- Green: > 0%
- Yellow: 0% to -1%
- Red: < -1%

#### 3. Equity Curve

```
Equity Over Time (30 days)
  105k ┤                    ╭╮
       │                ╭───╯╰╮
  103k ┤            ╭───╯     ╰─
       │        ╭───╯
  101k ┤    ╭───╯
       │╭───╯
   99k ┼
       └─────────────────────────
        Oct 1      Oct 15    Oct 26
```

**What to look for**:
- ✅ Steady uptrend
- ✅ Small pullbacks
- ⚠️ Flat periods (no trades)
- ❌ Sharp drops (losses)

#### 4. Drawdown Monitor

```
Current Drawdown
  0% ┤───────────────────────────
     │
 -5% ┤     ╭╮        ╭╮
     │  ╭──╯╰────────╯╰─╮
-10% ┤╭─╯              ╰─╮
     │╯                  ╰─╮
-15% ┤──────────────────────╮
     └────────────────────────
      Oct 1          Oct 26

Current: -2.3%
Max: -8.7%
```

**Thresholds**:
- Green: 0% to -5%
- Yellow: -5% to -10%
- Orange: -10% to -15%
- Red: > -15%

#### 5. Win Rate Gauge

```
   Win Rate
┌─────────────┐
│    ╱────╲   │
│   ╱ 47.5%╲  │
│  │        │ │
│   ╲      ╱  │
│    ╲────╱   │
└─────────────┘
```

**Thresholds**:
- Green: > 45%
- Yellow: 40-45%
- Red: < 40%

#### 6. Portfolio Exposure

```
   Exposure
┌─────────────┐
│    ╱────╲   │
│   ╱ 18.5%╲  │
│  │        │ │
│   ╲      ╱  │
│    ╲────╱   │
└─────────────┘
Max: 30%
```

Shows percentage of capital at risk.

#### 7. Recent Trades Table

```
Time      Pair     Side  Entry   Exit    P&L    R-Mult
─────────────────────────────────────────────────────
10:23:45  EURUSD   LONG  1.0850  1.0895  +$750  +1.5R
09:15:20  GBPUSD   SHORT 1.2680  1.2650  +$420  +1.2R
08:45:10  EURUSD   LONG  1.0820  1.0810  -$330  -1.0R
```

Shows last 20 trades with details.

#### 8. P&L by Pair

```
P&L by Pair (This Month)
  $3k ┤                ■ EURUSD
      │        ■
  $2k ┤ ■           ■
      │                      ■ GBPUSD
  $1k ┤
      │
   $0 ┼────────────────────────────
      Oct 1    Oct 8    Oct 15  Oct 22
```

Shows which pairs are profitable.

### Setting Up Alerts

In Grafana, you can set custom alerts:

1. Click panel edit icon
2. Go to "Alert" tab
3. Set condition (e.g., Drawdown > 10%)
4. Configure notification (Telegram, Email)

**Recommended alerts**:
- Drawdown > 10%
- Daily loss > 2.5%
- Win rate < 40% (over 20 trades)
- System latency > 500ms

---

## Best Practices

### Configuration Best Practices

1. **Start Conservative**:
   - Risk 0.5-1% per trade initially
   - Trade 1-2 pairs first
   - Daily limit 2-3%

2. **Scale Gradually**:
   - After 1 month: Add pairs
   - After 3 months: Increase risk slightly
   - After 6 months: Full configuration

3. **Regular Reviews**:
   - Review config monthly
   - Adjust based on performance
   - Document all changes

### Trading Best Practices

1. **Paper First, Always**:
   - Minimum 3 months paper trading
   - Match backtest results (±20%)
   - Test all features

2. **Start Small**:
   - Begin with 25% of intended capital
   - Scale up over 3-6 months
   - Prove system works first

3. **Monitor Daily**:
   - Check Telegram every morning
   - Review Grafana weekly
   - Deep dive monthly

4. **Respect Risk Limits**:
   - Never override risk limits casually
   - If breached, investigate why
   - Adjust config, don't bypass

5. **Keep Good Records**:
   - Save monthly reports
   - Document config changes
   - Track unusual events

### Risk Management Best Practices

1. **Never Risk More Than**:
   - 1% per trade (2% absolute max)
   - 30% total exposure
   - 5% daily loss

2. **Circuit Breakers**:
   - Don't disable them
   - If triggered, let them work
   - Investigate root cause

3. **Correlation**:
   - Monitor pair correlation
   - Avoid > 3 correlated positions
   - Diversify across pairs

4. **Drawdowns**:
   - Expect 10-15% drawdowns
   - Reduce risk in drawdown
   - Don't panic sell

### System Maintenance

1. **Daily**:
   - Check logs for errors
   - Verify system running
   - Review alerts

2. **Weekly**:
   - Review performance
   - Check disk space
   - Update data feeds

3. **Monthly**:
   - Generate reports
   - Review strategy
   - Update configurations

4. **Quarterly**:
   - Reoptimize parameters
   - Stress test strategies
   - Review correlations

---

## Common Workflows

### Workflow 1: Adding a New Pair

1. **Research**:
   - Check spread on your broker
   - Review historical data availability
   - Check correlation with existing pairs

2. **Backtest**:
   ```bash
   python examples/backtest_example.py \
       --strategy confluence_flow \
       --pairs NZDUSD \
       --start-date 2020-01-01
   ```

3. **Add to Config**:
   Edit `config/pairs.yaml`:
   ```yaml
   tier2_pairs:
     - symbol: "NZD/USD"
       enabled: true
       max_spread: 0.0015
   ```

4. **Paper Test**:
   - Run paper trading for 1-2 weeks
   - Monitor performance
   - Compare to backtest

5. **Enable Live**:
   - If paper successful, keep enabled
   - Monitor first few trades closely

### Workflow 2: Optimizing Strategy Parameters

1. **Current Performance**:
   ```bash
   python scripts/analyze_performance.py --months 3
   ```

2. **Run Optimization**:
   ```bash
   python examples/optimization_example.py \
       --strategy confluence_flow \
       --method walk_forward
   ```

3. **Review Results**:
   - Check in-sample / out-of-sample ratio
   - Ensure IS/OOS < 1.5
   - Review parameter stability

4. **Update Config**:
   Edit `config/strategies.yaml` with new parameters

5. **Paper Test**:
   - Test new parameters for 2-4 weeks
   - Compare to old parameters
   - Roll back if worse

### Workflow 3: Recovering from Drawdown

1. **Assess Situation**:
   ```
   /risk           # Check current drawdown
   /month          # Review monthly performance
   ```

2. **Identify Cause**:
   - Market regime change?
   - Strategy not working?
   - Bad luck streak?

3. **Take Action**:
   
   **If market regime change**:
   - Pause affected pairs
   - Wait for regime to shift
   - Monitor regime filter

   **If strategy issue**:
   - Review recent losses
   - Check if setup changed
   - Consider parameter adjustment

   **If bad luck**:
   - Let circuit breakers work
   - Don't change anything
   - Wait for recovery

4. **Reduce Risk**:
   Edit `config/risk.yaml`:
   ```yaml
   position_sizing:
     risk_per_trade: 0.005  # Reduce to 0.5%
   ```

5. **Monitor Recovery**:
   - Check progress daily
   - Return to normal risk after 2R profit
   - Document lessons learned

### Workflow 4: Monthly Performance Review

1. **Generate Report**:
   ```bash
   python scripts/generate_monthly_report.py
   ```

2. **Review Key Metrics**:
   - [ ] Monthly return
   - [ ] Sharpe ratio
   - [ ] Max drawdown
   - [ ] Win rate
   - [ ] Best/worst trades

3. **Compare to Target**:
   - Target monthly: ~1-2%
   - Target Sharpe: > 1.2
   - Max DD: < 15%

4. **Identify Issues**:
   - Which pairs underperformed?
   - Any losing patterns?
   - Execution quality OK?

5. **Take Action**:
   - Pause underperforming pairs
   - Adjust parameters if needed
   - Add new pairs if needed

6. **Document**:
   - Save report to `reports/monthly/`
   - Add notes to trading journal
   - Share with team if applicable

### Workflow 5: Preparing for Live Trading

1. **Prerequisites** (3+ months):
   - [ ] Backtest Sharpe > 1.2
   - [ ] Walk-forward IS/OOS < 1.5
   - [ ] Monte Carlo risk < 5%
   - [ ] Paper matches backtest (±20%)
   - [ ] All safety features tested

2. **Reduce Scale**:
   - Start with 25% of intended capital
   - Or reduce risk to 0.5% per trade

3. **First Week**:
   - Monitor every trade closely
   - Check executions are correct
   - Verify slippage acceptable
   - Test emergency stop

4. **First Month**:
   - Daily status checks
   - Weekly deep review
   - Compare to paper results
   - Document any issues

5. **Scale Up**:
   - Week 1-4: 25% capital
   - Week 5-8: 50% capital
   - Week 9-12: 75% capital
   - Week 13+: 100% capital

6. **Continuous Monitoring**:
   - Keep paper running in parallel
   - Compare live vs paper
   - Investigate any divergence

---

## Next Steps

### For Beginners

1. **Week 1**: Setup and configuration
   - Install system
   - Configure pairs and risk
   - Run first backtest

2. **Week 2-4**: Learn and backtest
   - Backtest different pairs
   - Try different parameters
   - Understand metrics

3. **Month 2-4**: Paper trading
   - Start paper trading
   - Monitor daily
   - Compare to backtest

4. **Month 5+**: Evaluate
   - Review paper results
   - Decide on live trading
   - Start with small size

### For Experienced Traders

1. **Day 1-3**: Setup and backtest
2. **Week 1-4**: Paper validation
3. **Month 2**: Live with 25% capital
4. **Month 3+**: Scale to full size

### Resources

- **[Configuration Reference](CONFIGURATION.md)** - All config options
- **[Strategy Guide](STRATEGY_DEVELOPMENT.md)** - Build strategies
- **[API Reference](API_REFERENCE.md)** - Python API
- **[Operations](OPERATIONS.md)** - Daily operations
- **[Troubleshooting](TROUBLESHOOTING.md)** - Fix issues
- **[FAQ](FAQ.md)** - Common questions

---

## Getting Help

**Found a bug?**
- Check [Troubleshooting Guide](TROUBLESHOOTING.md)
- Search existing issues
- Create new issue with logs

**Have a question?**
- Check [FAQ](FAQ.md)
- Read relevant documentation
- Ask in discussions

**Need support?**
- Email: support@axiomfx.com
- Response time: 24-48 hours

---

<div align="center">

**Happy Trading! 📈**

Remember: Start small, scale gradually, and always manage risk!

</div>
