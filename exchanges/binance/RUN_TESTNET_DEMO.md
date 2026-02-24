# Run APEX-ML v2 on Binance Testnet (Demo)

## 1. Use testnet keys only

Keys must be from **[testnet.binance.vision](https://testnet.binance.vision)** (not binance.com).

- Log in at testnet.binance.vision (e.g. with GitHub)
- Create or use an existing key (e.g. APEX_QUANT) with **TRADE** and **USER_DATA**
- In `.env` use the **testnet** variables (the bot picks testnet vs mainnet via `BINANCE_TESTNET`):
  - **HMAC:** `BINANCE_API_KEY_TESTNET=your_key_here` and `BINANCE_SECRET_TESTNET=your_secret_here`
  - **RSA:** Create the key on testnet by **uploading your RSA public key**. Then set `BINANCE_API_KEY_TESTNET=` that key, leave `BINANCE_SECRET_TESTNET=` empty, and `BINANCE_RSA_PRIVATE_KEY_PATH_TESTNET=test-prv-key.pem` (matching private key).
- Set **`BINANCE_TESTNET=1`** (or omit; default is testnet) so the bot uses testnet keys.

If you get **-2014 API-key format invalid**, the key is from live Binance or invalid. Create a new key on testnet.binance.vision and update `.env`.

**Recommendation:** For testnet, use an **HMAC** key (API Key + Secret). It works reliably. Save RSA for live if you prefer it there.

---

## 2. Run the bot with testnet orders

From the **project root** folder:

```bash
PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py
```

This will:

- Connect to Binance **Spot Test Network**
- Load or train models for BTCUSDT and ETHUSDT
- Run a cycle immediately, then **every 4 hours**
- **Place real test orders** when the algorithm signals BUY/SELL (no real money)

---

## 3. How to know if the algorithm is placing orders (demo side)

**In the terminal**
- If the bot places an order, you'll see a **green line**:  
  `ORDER PLACED ON TESTNET: BUY BTCUSDT qty=0.001234 — testnet.binance.vision → Orders`
- If you only see **HOLD** (e.g. `prob=0.25`), no order is sent. The bot only sends a BUY when **combined probability ≥ 0.55**.

**On the testnet / demo website**
- **Open Orders** will almost always be **empty**: the bot places **market** orders, which fill immediately. Filled orders appear in **Order History** and **Trade History**, not in Open Orders.
- To **see your testnet orders** from the command line, run from **project root**:
  ```bash
  BINANCE_TESTNET=1 python check_testnet_orders.py
  ```
  Or: `BINANCE_TESTNET=1 python exchanges/binance/check_testnet_orders.py`
- **Wallet** (Assets): test USDT/BTC/ETH balances update when orders fill.

**In your project (logs)**
- **`logs/apex_ml_v2.log`** — every cycle: signals, `BUY executed: SYMBOL qty=...`, and any errors.
- **`logs/trade_journal.json`** — one JSON object per open/closed trade.
- **`logs/paper_trading.log`** — paper runner summary.

---

## 4. Optional: one-off test cycle

From **project root**:

```bash
PAPER_PLACE_TESTNET_ORDERS=1 python -c "
from apex_ml_v2 import ApexMLBotV2, Config
bot = ApexMLBotV2()
bot.initialize(force_retrain=False)
bot.dry_run = False
bot.run_one_cycle()
print('Cycle done. Check testnet.binance.vision for orders.')
"
```

---

## 5. Stop the bot

Press **Ctrl+C** in the terminal where `run_paper_trading.py` is running.

---

## 6. Troubleshooting

| Issue | Cause | Fix |
|-------|--------|-----|
| **-1022 Signature not valid** | Key type doesn't match how the bot signs. | **Use HMAC on testnet:** set `BINANCE_API_KEY_TESTNET` and `BINANCE_SECRET_TESTNET` in `.env`; leave RSA path empty. |
| -2014 API-key format invalid | Key is from live Binance or wrong environment. | Create a key at [testnet.binance.vision](https://testnet.binance.vision) and set `BINANCE_API_KEY_TESTNET` (and secret or RSA path) in `.env`. |
| No orders / only HOLD | Probabilities below buy threshold (0.55). | Normal. Wait for a stronger signal or temporarily lower the buy threshold in code to test. |
| Orders not in "Open Orders" on website | Bot uses **market** orders; they fill immediately. | Check **Order History** and **Trade History** (Orders → Spot Order). Or run `python check_testnet_orders.py` from project root. |
