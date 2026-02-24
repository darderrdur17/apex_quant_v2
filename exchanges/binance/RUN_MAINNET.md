# Run APEX-ML v2 on Real Binance (Live / Mainnet)

**⚠ Real Binance = real money.** Only switch after you are comfortable with testnet and understand the risks.

---

## 1. Get API keys from real Binance

- Go to **[binance.com](https://www.binance.com)** → **Profile** → **API Management** (or [direct link](https://www.binance.com/en/my/settings/api-management)).
- Create a **new** API key (do not reuse testnet keys).
- Enable **Spot & Margin Trading** and **Enable Reading** (or the equivalents: TRADE + USER_DATA).
- For security: enable **IP restriction** and/or **restrict to Spot only**.
- Choose auth:
  - **HMAC:** you get an API Key + Secret. Put both in `.env`.
  - **RSA:** create key by uploading your **RSA public key**; put the API key in `.env` and set `BINANCE_RSA_PRIVATE_KEY_PATH` to your **matching private key** file. Leave `BINANCE_SECRET` empty.

---

## 2. Configure `.env` for mainnet

Use **mainnet** keys and set **`BINANCE_TESTNET=0`** so the bot uses them:

```env
# Mainnet keys from binance.com (real money)
BINANCE_API_KEY_MAINNET=your_mainnet_api_key_here
BINANCE_SECRET_MAINNET=your_mainnet_secret_here
# If using RSA on mainnet instead, leave SECRET empty and set:
# BINANCE_RSA_PRIVATE_KEY_PATH_MAINNET=path/to/your-private-key.pem

# Use real Binance (mainnet)
BINANCE_TESTNET=0
```

- **`BINANCE_TESTNET=0`** (or `false` / `no`) → bot uses **mainnet** keys (real Binance).
- **`BINANCE_TESTNET=1`** or omit → bot uses **testnet** keys (demo).
- You can set both testnet and mainnet keys in `.env`; only the set matching `BINANCE_TESTNET` is used.

---

## 3. Run the algorithm

From **project root**; same runner as testnet; the bot chooses testnet vs mainnet from `BINANCE_TESTNET`:

```bash
# Place real orders on Binance (uses mainnet when BINANCE_TESTNET=0)
PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py
```

- On startup you should see **🔴 LIVE TRADING MODE** (not "TESTNET MODE").
- Orders will be **real** and use your Binance Spot balance.

---

## 4. Safety checklist

- [ ] API key is from **binance.com**, not testnet.binance.vision.
- [ ] Key has only **Spot** (no Futures) if you want to limit risk.
- [ ] **IP restriction** enabled if possible.
- [ ] Start with a **small balance** (e.g. a few hundred USDT) until you trust the system.
- [ ] You have run and checked the bot on **testnet** first.

---

## 5. Quick reference

| Goal              | BINANCE_TESTNET | Env vars used        | Keys from           |
|-------------------|-----------------|----------------------|---------------------|
| Demo (no real $)  | `1` or omit     | `*_TESTNET`          | testnet.binance.vision |
| Real Binance      | `0` or `false`  | `*_MAINNET`          | binance.com         |

Same command for both; only `.env` (which keys and `BINANCE_TESTNET`) changes.
