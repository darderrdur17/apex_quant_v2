# How to Know Paper Trading and the Algorithm Are Working

## Quick check (one cycle)

```bash
python check_paper_trading.py
```

This runs a single cycle in dry-run mode (no orders). At the end it prints a short “how to interpret” summary.

---

## 1. Is the paper trading runner working?

**Run:** `python run_paper_trading.py`

**You should see:**

- Header: `APEX-ML v2 Paper Trading`
- Either `DRY RUN: signals logged only` or `Orders WILL be placed on Binance Spot Testnet`
- `Initializing bot...` → `Loading/training models...` → `Bot initialized successfully`
- `Running initial cycle...` then a cycle block with portfolio, drawdown, circuit breaker
- `Cycle complete` and `Portfolio: $1,000.00` (or your initial capital)
- `Bot is now running in paper trading mode` and `Press Ctrl+C to stop`
- Log paths: `logs/paper_trading.log`, `logs/apex_ml_v2.log`, `logs/trade_journal.json`

If all of that appears and no Python traceback, the **runner is working**.

---

## 2. Is the algorithm working?

The algorithm does: **data → regime → ML prediction → sizing → rules → (optional) order**.

**Where to look:** terminal output and `logs/apex_ml_v2.log`.

**Per cycle you should see:**

| Step | What to look for |
|------|-------------------|
| **Init** | `[BTCUSDT] Using saved model` or `Training new model...` then `Training complete: {...}` with AUCs |
| **Regime** | `Regime: BEAR` / `SIDEWAYS` / `BULL` with `(conf=0.XX)` and composite/trend/momentum |
| **Sizing** | `[SYMBOL] Kelly(0.XX) → ... → FINAL=X.XX% ($XX.XX, max_loss=$X.XX)` |
| **Rules** | Either `ALLOWED: SYMBOL ENTER_LONG` or `BLOCKED: ... \| Reasons: ...` (e.g. ML_CONFIDENCE, circuit breaker) |
| **Circuit breaker** | In the cycle header: `CB: OK` or `TRIPPED` |

If you see regime, sizing, and ALLOWED/BLOCKED for each symbol (e.g. BTCUSDT, ETHUSDT), the **algorithm is working**. Blocked signals are normal (rules and circuit breaker doing their job).

---

## 3. Are testnet orders working? (optional)

**Run:** `PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py`

When a signal is **ALLOWED** and the bot is not in dry-run, it will try to place a market buy on Binance Spot Testnet.

**If it works:** you see something like `ORDER PLACED (TESTNET): BUY BTCUSDT ...` and the order appears on [testnet.binance.vision](https://testnet.binance.vision).

**If you see:** `Order failed for BTCUSDT: APIError(code=-1022): Signature for this request is not valid`

- The **algorithm** is still working (it generated an allowed signal and tried to send the order).
- The **testnet API** is rejecting the request: usually wrong API key/secret or RSA key for the testnet account.
- Fix: create API keys (and RSA if used) at testnet.binance.vision and set `.env` to those testnet keys.

---

## 4. Summary table

| Check | Command / Where | “Working” means |
|-------|------------------|------------------|
| Paper trading runner | `python run_paper_trading.py` | Init completes, cycle runs, “Cycle complete” and portfolio printed |
| Algorithm (signals + rules) | Terminal + `logs/apex_ml_v2.log` | Regime, sizing, and ALLOWED/BLOCKED per symbol each cycle |
| Testnet orders | `PAPER_PLACE_TESTNET_ORDERS=1` + logs | When signal ALLOWED, order appears on testnet or log shows success |

Running `python check_paper_trading.py` gives you one cycle and a short reminder of this; use the full runner and logs for ongoing verification.
