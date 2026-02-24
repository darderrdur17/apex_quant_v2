# How to See and Test the Algorithm on the Binance Testnet Dashboard

## 1. Where to see trades on testnet.binance.vision

The **API Keys** page you’re on is only for managing keys. To see balances and orders:

1. **Stay on** [https://testnet.binance.vision](https://testnet.binance.vision) (same login).
2. **Open the main testnet trading site:**  
   [https://testnet.binance.vision/en/trade/BTC_USDT](https://testnet.binance.vision/en/trade/BTC_USDT)  
   (or use the site menu: **Trade** → **Spot** / **Classic** if available).
3. **Check these sections:**
   - **Wallet / Assets** – USDT, BTC, ETH balances (testnet only).
   - **Open Orders** – orders the bot has placed that are not filled yet.
   - **Order History** – filled and cancelled orders.

If the testnet layout is minimal, look for links like **“Wallet”**, **“Orders”**, or **“Trade”** in the header or menu.

---

## 2. Two ways to “test” the algorithm

| Mode | What happens | Where you see it |
|------|----------------|------------------|
| **Dry run (default)** | Bot computes signals but **does not** send orders. | Only in your **logs** (`logs/paper_trading.log`, `logs/apex_ml_v2.log`). Nothing appears on the testnet dashboard. |
| **Testnet orders** | Bot sends **real test orders** to Binance Spot Test Network. | Orders and balances show on **testnet.binance.vision** (Wallet, Open Orders, Order History). |

---

## 3. How to see the bot on the dashboard (place test orders)

To have the algorithm’s orders show on the testnet dashboard:

1. **Use testnet API keys**  
   Your `.env` must have keys created on [testnet.binance.vision](https://testnet.binance.vision) (you already have the **APEX_QUANT** key).  
   In `apex_ml_v2.py`, `Config.TESTNET = True` must stay `True`.

2. **Turn off dry run so the bot can place orders**  
   Either set the env var (easiest):
   ```bash
   export PAPER_PLACE_TESTNET_ORDERS=1
   python run_paper_trading.py
   ```
   Or in `run_paper_trading.py` set `bot.dry_run = False` (after the bot is created).

3. **Run the paper trading script**  
   ```bash
   python run_paper_trading.py
   ```
   When the bot gets a BUY/SELL signal, it will call the testnet API and place an order.

4. **Refresh the testnet dashboard**  
   Open **Wallet** to see balance changes and **Open Orders** / **Order History** to see the algorithm’s orders.

---

## 4. Important notes

- **Testnet only** – No real money. Balances and orders are fake and can be reset by Binance (~monthly).
- **Same URLs as in the FAQ** – The bot uses `python-binance` with `testnet=True`, which points to `https://testnet.binance.vision/api`. No need to change URLs in code if you’re in testnet mode.
- **Funding rates** – Spot testnet has no futures funding; the bot skips funding in testnet mode. That’s expected.
- **Run for a while** – Signals are every 4 hours. You may need to leave the bot running for hours or days to see orders, depending on market conditions.

---

## 5. Quick reference

| Goal | Action |
|------|--------|
| Only watch signals (no orders) | Run `python run_paper_trading.py` (default). Read `logs/paper_trading.log`. |
| See orders on testnet dashboard | Run `PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py`, then open testnet **Wallet** and **Orders**. |
| Confirm API/key setup | Same as “Spot Test Network” FAQ: use API key from testnet.binance.vision; the library uses testnet URLs when `Config.TESTNET = True`. |
