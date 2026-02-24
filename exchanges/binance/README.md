# Binance exchange (APEX-ML v2)

This folder contains everything specific to **Binance** (crypto spot + funding).

## Contents

| File | Description |
|------|-------------|
| **adapter.py** | Binance Spot adapter: OHLCV data, market orders, symbol info. |
| **funding_feed.py** | Binance perpetual futures funding rate feed (for ML features). |
| **setup_guide.py** | Interactive wizard to configure .env and test Binance connection. |
| **check_testnet_orders.py** | Script to print recent Spot orders/trades from testnet or mainnet. |
| **RUN_TESTNET_DEMO.md** | How to run on Binance **testnet** (demo, no real money). |
| **RUN_MAINNET.md** | How to run on **real Binance** (live trading). |

## Quick run (from project root)

- **Testnet:** Set `BINANCE_TESTNET=1` in `.env`, then  
  `PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py`
- **Check testnet orders:**  
  `BINANCE_TESTNET=1 python check_testnet_orders.py`  
  (or run this folder’s script: `python exchanges/binance/check_testnet_orders.py`)
- **Mainnet:** See `RUN_MAINNET.md` in this folder.

## Shared vs Binance-only

- The **main bot** (`apex_ml_v2.py`), **paper runner** (`run_paper_trading.py`), and **backtester** are at **project root** and work with any exchange (set `EXCHANGE=binance` or `EXCHANGE=moomoo`).
- This folder holds only Binance **adapter**, **funding feed**, **docs**, and **testnet order checker**.
