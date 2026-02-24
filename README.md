# APEX-ML v2 — The 3-Edge System
## Complete Upgraded Package

---

## The Core Philosophy (Why v2 is different)

The real edge isn't better ML. It's three boring things done obsessively well:

1. **Position sizing so conservative you cannot blow up** — even on a 7-trade losing streak
2. **Regime detection that reduces exposure before crashes accelerate** — not after
3. **Mechanical rules enforced in code** — emotion physically cannot interfere

Every file in this package serves one of those three edges.

---

## File Structure

```
apex_quant_v2/
│
├── apex_ml_v2.py         ← Main bot — run this
├── position_sizer.py     ← EDGE 1: Kelly + vol-adjust + drawdown penalty
├── regime_detector.py    ← EDGE 2: 5-dimension regime classification
├── rule_engine.py        ← EDGE 3: Mechanical rules + journal + circuit breaker
├── data_feeds.py         ← Walk-forward backtester (exchange-agnostic)
├── exchange_adapters.py  ← Base adapter; picks Binance or Moomoo via EXCHANGE
├── run_paper_trading.py  ← Paper/live runner (works for both exchanges)
├── check_testnet_orders.py  ← Stub: runs Binance order checker (exchanges/binance/)
├── setup_guide.py        ← Stub: runs Binance setup wizard (exchanges/binance/)
│
├── exchanges/
│   ├── binance/          ← Binance-only: adapter, funding feed, docs, scripts
│   │   ├── adapter.py, funding_feed.py
│   │   ├── setup_guide.py, check_testnet_orders.py
│   │   ├── RUN_TESTNET_DEMO.md, RUN_MAINNET.md, README.md
│   │   └── ...
│   └── moomoo/           ← Moomoo-only: adapter, docs
│       ├── adapter.py
│       ├── RUN_MOOMOO.md, README.md
│       └── ...
└── requirements.txt
```

- **Binance:** docs and scripts → `exchanges/binance/` (see `exchanges/binance/README.md`).
- **Moomoo:** docs and adapter → `exchanges/moomoo/` (see `exchanges/moomoo/README.md`).

---

## What Was Fixed vs. v1

| Problem (v1) | Fix (v2) |
|---|---|
| Backtester ignored fees/slippage | `WalkForwardBacktester` deducts 0.1% fee + 0.05% slippage per trade |
| On-chain data described but not fetched | `GlassnodeFreeTier` class actually fetches MVRV, SOPR, NUPL |
| No funding rate data | `BinanceFundingRateFeed` pulls free data from Binance Futures API |
| No walk-forward validation | Full walk-forward framework: 12m train → 3m OOS test → roll |
| Position sizing was one simple function | 8-step sizing pipeline with drawdown/streak/regime multipliers |
| Regime was a simple EMA check | 5-dimension scorer with confidence + transition risk |
| Rules were in comments, not enforced | `RuleEngine` blocks trades in code — stops cannot be widened |
| No circuit breaker | `CircuitBreaker` auto-halts on drawdown/consecutive losses/confidence collapse |
| No trade journal | Full `TradeRecord` system with rule violation tracking |

---

## Quick Start

### 1. Install
```bash
pip install -r requirements.txt
```

### 2. Setup
```bash
# Create .env file:
echo "BINANCE_API_KEY=your_key" > .env
echo "BINANCE_SECRET=your_secret" >> .env
# Optional (free signup at glassnode.com):
echo "GLASSNODE_API_KEY=your_key" >> .env
```

### 3. Get Testnet Keys (Free, No Real Money)
- Register at: https://testnet.binance.vision/
- Create API keys on testnet
- Use these in your .env while validating

### 4. Run Walk-Forward Backtest First
```python
from apex_ml_v2 import ApexMLBotV2

bot = ApexMLBotV2()      # TESTNET=True by default
bot.initialize()
results = bot.run_walk_forward_backtest("BTCUSDT")

# ONLY proceed if:
# results['deploy_recommended'] == "✅ YES"
# results['avg_sharpe'] >= 0.6
# results['avg_win_rate'] >= 0.50
```

### 5. Paper Trade (Minimum 60 Days)

**Quick check (one cycle, no orders):** `python check_paper_trading.py`  
**Full runner (every 4 hours):** `python run_paper_trading.py`  
See [docs/HOW_TO_KNOW_ITS_WORKING.md](docs/HOW_TO_KNOW_ITS_WORKING.md) for how to tell if the runner and algorithm are working.

```python
bot = ApexMLBotV2()
bot.initialize()
bot.dry_run = True   # Default — logs signals without placing orders

import schedule, time
schedule.every(4).hours.do(bot.run_one_cycle)
while True:
    schedule.run_pending()
    time.sleep(60)
```

### 6. Go Live (Only After Step 5 Validates)
```python
bot = ApexMLBotV2()
bot.initialize()
bot.dry_run = False   # Now places real orders
Config.TESTNET = False
```

---

## The Position Sizing Rules (Cannot Be Overridden)

| Condition | Size Multiplier |
|---|---|
| CRISIS regime | 0% — zero new positions |
| >20% portfolio drawdown | 0% — trading halted |
| BEAR regime | 30% of Kelly |
| SIDEWAYS regime | 60% of Kelly |
| BULL regime | 100% of Kelly |
| 5 consecutive losses | 40% additional reduction |
| 7+ consecutive losses | 90% reduction (near halt) |
| Max single position | 5% of portfolio hard cap |
| Max portfolio heat | 30% total deployed hard cap |
| Cash reserve | 10% always held minimum |

---

## The Rules That Cannot Be Broken

1. Stop loss is **sacred** — cannot be widened. Code blocks this.
2. No averaging down — adding to losers is blocked by `RuleEngine`
3. Cool-down period after every loss — prevents revenge trading
4. Daily trade limit (4) and weekly limit (12) — prevents overtrading
5. Minimum R:R ratio of 1.8 — bad risk/reward trades are blocked
6. Minimum ML confidence of 62% — uncertain signals are blocked
7. Circuit breaker at 20% drawdown — system halts, forces review
8. Model retrain overdue warning at 7 days — prevents stale model trading

---

## Realistic Expectations (Honest)

After walk-forward backtest with proper fees/slippage:

| Metric | Realistic Range |
|---|---|
| Win Rate | 52–57% |
| Annual Return (bull market) | 25–60% |
| Annual Return (bear market) | -10% to +10% |
| Max Drawdown | 15–30% |
| Sharpe Ratio | 0.7–1.4 |
| Profit Factor | 1.3–1.8 |

---

## ⚠️ Disclaimers

- This is educational code for research purposes only
- Not financial advice
- Crypto markets are extremely volatile — losses are possible including total loss
- Past performance does not guarantee future results
- Always start with the smallest possible real capital
- Never invest money you cannot afford to lose entirely
