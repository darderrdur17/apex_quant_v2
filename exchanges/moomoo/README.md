# Moomoo exchange (APEX-ML v2)

This folder contains everything specific to **Moomoo** (Futu OpenAPI, stocks).

## Contents

| File | Description |
|------|-------------|
| **adapter.py** | Moomoo (Futu) adapter: OHLCV data, market orders, symbol info. No funding (stocks). |
| **RUN_MOOMOO.md** | How to run the same algorithm on Moomoo (setup, .env, OpenD, paper/live). |

## Quick run (from project root)

- Set in `.env`: `EXCHANGE=moomoo`, `MOOMOO_PAPER=1`, and optionally `MOOMOO_SYMBOLS=US.AAPL,US.SPY`.
- Start **OpenD** (Futu/Moomoo gateway) and log in.
- Run:  
  `EXCHANGE=moomoo python run_paper_trading.py`  
  or with paper orders:  
  `EXCHANGE=moomoo PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py`

See **RUN_MOOMOO.md** in this folder for full setup (OpenD, env vars, troubleshooting).

## Shared vs Moomoo-only

- The **main bot** (`apex_ml_v2.py`), **paper runner** (`run_paper_trading.py`), and **backtester** are at **project root** and work with any exchange (set `EXCHANGE=moomoo` for Moomoo).
- This folder holds only the Moomoo **adapter** and **docs**.
