# Run APEX-ML v2 on Moomoo (Futu OpenAPI)

Use the **same algorithm** (ML ensemble, regime detection, position sizer, rule engine) on **Moomoo** for stocks (US/HK, etc.) while you run Binance for crypto.

**Folder layout:** Exchange-specific code lives in two separate folders:
- **`exchanges/binance/`** — Binance adapter + funding rate feed + Binance docs/scripts
- **`exchanges/moomoo/`** — Moomoo (Futu) adapter + this guide

---

## 1. Prerequisites

- **OpenD** (Futu/Moomoo gateway) must be running on your machine or a server.
- **Moomoo account** (or Futu) with paper trading or live trading enabled.
- **Python**: `futu-api` package (see below).

### Install OpenD

1. Download OpenD from [Moomoo OpenAPI](https://openapi.moomoo.com/moomoo-api-doc/en) or [Futu OpenAPI](https://openapi.futunn.com/).
2. Install and start OpenD:
   - **GUI mode**: Run the OpenD app and leave it open (listening on `127.0.0.1:11111` by default).
   - **CLI mode**: Run OpenD in command-line mode with your desired host/port.
3. Log in with your Moomoo/Futu account in OpenD so it can relay market data and orders.

### Install Python dependency

```bash
pip install futu-api
# or
pip install -r requirements.txt
```

---

## 2. Configure `.env` for Moomoo

Add or set:

```env
# Use Moomoo instead of Binance
EXCHANGE=moomoo

# OpenD connection (default: local)
MOOMOO_OPEND_HOST=127.0.0.1
MOOMOO_OPEND_PORT=11111

# Paper trading on Moomoo (1 = paper, 0 = real money)
MOOMOO_PAPER=1

# Symbols: Futu format — US.AAPL, US.SPY, HK.00700, etc.
# Comma-separated; if empty, defaults to US.AAPL and US.SPY
MOOMOO_SYMBOLS=US.AAPL,US.SPY
```

- **MOOMOO_PAPER=1** → orders go to Moomoo **simulated** environment (no real money).
- **MOOMOO_PAPER=0** → **real** orders on your Moomoo account.

---

## 3. Run the same algorithm on Moomoo

From **project root**; same runner as Binance; the bot uses Moomoo because `EXCHANGE=moomoo`:

```bash
# Dry run: signals only, no orders
EXCHANGE=moomoo python run_paper_trading.py

# Place paper orders on Moomoo (when MOOMOO_PAPER=1)
EXCHANGE=moomoo PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py
```

On startup you should see:

- **MOOMOO MODE (Futu OpenD)**
- Symbols like `US.AAPL`, `US.SPY` (or your `MOOMOO_SYMBOLS`).

The pipeline is identical to Binance:

1. **Data** → OHLCV from Moomoo (1h resampled to 4h, or 1d).
2. **Features** → Same technical indicators (EMA, RSI, MACD, Bollinger, etc.).
3. **ML** → Same ensemble (XGBoost + RF + GB) and target.
4. **Regime** → Same regime detector (BULL/BEAR/SIDEWAYS/CRISIS).
5. **Position sizing** → Same PositionSizer (Kelly, drawdown, regime).
6. **Rules** → Same RuleEngine and circuit breaker.
7. **Execution** → Buy orders sent via Futu API (market order).

**Note:** Funding rate is a **crypto** concept. On Moomoo (stocks) the bot skips funding; those features are set to 0. The model still runs with the rest of the inputs.

---

## 4. Timeframes and symbols

- **Binance** default: `4h` bars, symbols `BTCUSDT`, `ETHUSDT`.
- **Moomoo** default: same `4h` (from 1h bars resampled) or you can use `1d` by setting `BASE_TF=1d` in code/config if you prefer daily bars for stocks.
- Moomoo symbols must use Futu format: `US.AAPL`, `US.TSLA`, `HK.00700`, etc.

---

## 5. Quick comparison

| Item              | Binance (crypto)     | Moomoo (stocks)        |
|-------------------|----------------------|-------------------------|
| Data              | Binance Spot klines  | Futu history klines     |
| Funding rate      | Yes (Futures)        | No (set to 0)           |
| Symbols           | BTCUSDT, ETHUSDT     | US.AAPL, US.SPY, etc.   |
| Orders            | Spot market          | Stock market (shares)   |
| Paper / test      | BINANCE_TESTNET=1    | MOOMOO_PAPER=1          |

---

## 6. Troubleshooting

| Issue | What to check |
|-------|----------------|
| **Connection failed** | OpenD is running and listening on `MOOMOO_OPEND_HOST:MOOMOO_OPEND_PORT`. You can test with a small Futu script that uses `OpenQuoteContext(host, port)`. |
| **No data / quota** | Moomoo/Futu may limit history kline requests. Reduce `LOOKBACK_DAYS` in code or use fewer symbols. |
| **Order rejected** | For real trading, ensure the account is unlocked in OpenD and you have sufficient balance. For paper, keep `MOOMOO_PAPER=1`. |
| **Wrong symbols** | Use full code with market: `US.AAPL` not `AAPL`. |

---

## 7. Backtest on Moomoo symbols

You can run the walk-forward backtest on a Moomoo symbol the same way as on Binance (from project root, with `EXCHANGE=moomoo` in `.env`):

```python
from apex_ml_v2 import ApexMLBotV2, Config

# Ensure EXCHANGE=moomoo and MOOMOO_SYMBOLS are set (e.g. in .env)
bot = ApexMLBotV2()
bot.initialize(force_retrain=False)
results = bot.run_walk_forward_backtest("US.AAPL")
print(results)
```

This uses Moomoo historical data and the same strategy logic to validate before live/paper trading.
