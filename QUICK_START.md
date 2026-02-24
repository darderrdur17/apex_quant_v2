# APEX-ML v2 Quick Start Guide

## ✅ Step 1: Install Dependencies (COMPLETE)

All Python packages have been installed successfully.

---

## ⚙️ Step 2: Configure API Keys (ACTION REQUIRED)

### Get Binance Testnet Keys (FREE - No Real Money)

1. **Go to Binance Testnet**: https://testnet.binance.vision/
2. **Register** for a free account (no KYC required)
3. **Generate API Keys**:
   - Click on "API Keys" in the menu
   - Create new API key
   - Copy both the API Key and Secret Key

### Configure Your `.env` File

1. **Open the file**: `.env` (in this directory)
2. **Replace these lines**:
   ```
   BINANCE_API_KEY=your_binance_api_key_here
   BINANCE_SECRET=your_binance_secret_here
   ```
   
   With your actual testnet keys:
   ```
   BINANCE_API_KEY=paste_your_testnet_api_key_here
   BINANCE_SECRET=paste_your_testnet_secret_here
   ```

3. **Save the file**

### Optional: Glassnode (For Better On-Chain Data)

1. Sign up at: https://glassnode.com (free tier available)
2. Get your API key
3. Add to `.env`:
   ```
   GLASSNODE_API_KEY=your_glassnode_key_here
   ```

**Note**: The system works without Glassnode, but on-chain data improves signal quality.

---

## 📊 Step 3: Run Walk-Forward Backtest

This validates the strategy before trading.

```bash
python run_backtest.py
```

**What it does**:
- Tests strategy on historical data
- Uses realistic fees and slippage
- Runs walk-forward validation (no lookahead bias)
- Takes 5-15 minutes

**What to look for**:
- ✅ Deploy Recommended: YES
- Win Rate: > 50%
- Sharpe Ratio: > 0.6
- Max Drawdown: < 35%

**If backtest fails**: Don't proceed to paper trading. The strategy needs tuning or market conditions aren't favorable.

---

## 📈 Step 4: Paper Trading

Run the bot with real market data but NO real trades.

```bash
python run_paper_trading.py
```

**What it does**:
- Connects to Binance Testnet
- Generates signals every 4 hours
- Logs all trades (but doesn't execute)
- Tracks performance metrics

**How long**: Minimum 60 days recommended before considering live trading

**Monitoring**:
- Watch the console output
- Check logs in `logs/` directory
- Review `logs/trade_journal.json` for all signals

**To stop**: Press `Ctrl+C`

---

## 🎯 Current Configuration

| Setting | Value | Location |
|---------|-------|----------|
| **Mode** | TESTNET (Paper Trading) | `apex_ml_v2.py` line 72 |
| **Initial Capital** | $1,000 (virtual) | `apex_ml_v2.py` line 82 |
| **Symbols** | BTCUSDT, ETHUSDT | `apex_ml_v2.py` line 75 |
| **Timeframe** | 4 hours | `apex_ml_v2.py` line 78 |
| **Max Position** | 5% per trade | `position_sizer.py` line 64 |
| **Max Portfolio Heat** | 30% total | `position_sizer.py` line 65 |

---

## 📁 File Structure

```
apex_quant_v2/
├── .env                      # Your API keys (NEVER commit to git!)
├── apex_ml_v2.py            # Main bot
├── position_sizer.py        # Position sizing logic
├── regime_detector.py       # Market regime detection
├── rule_engine.py           # Trading rules enforcement
├── data_feeds.py            # Data fetching & backtester
├── run_backtest.py          # Backtest runner (Step 3)
├── run_paper_trading.py     # Paper trading runner (Step 4)
├── setup_guide.py           # Interactive setup wizard
├── logs/                    # All logs stored here
│   ├── apex_ml_v2.log
│   ├── backtest.log
│   ├── paper_trading.log
│   └── trade_journal.json
└── models/                  # Trained ML models
    └── BTCUSDT_v2.pkl
```

---

## 🔍 Monitoring & Logs

### Real-Time Monitoring

Watch the console output while paper trading runs. You'll see:
- Signal generation every 4 hours
- Entry/exit decisions
- Position sizing calculations
- Rule engine checks
- Regime detection

### Log Files

1. **`logs/apex_ml_v2.log`** - Main system log
2. **`logs/paper_trading.log`** - Paper trading session log
3. **`logs/trade_journal.json`** - All trades with full details
4. **`logs/backtest.log`** - Backtest results

### Check Performance

```bash
# View recent trades
tail -n 50 logs/trade_journal.json

# View system logs
tail -f logs/apex_ml_v2.log

# View paper trading log
tail -f logs/paper_trading.log
```

---

## ⚠️ Important Warnings

### Before Going Live

- [ ] Run backtest and verify it passes
- [ ] Paper trade for minimum 60 days
- [ ] Verify win rate > 50% in paper trading
- [ ] Start with minimum capital
- [ ] Never invest money you can't afford to lose

### Safety Features (Built-In)

✅ **Circuit Breaker**: Auto-halts on 20% drawdown  
✅ **Position Limits**: Max 5% per trade, 30% total  
✅ **Stop Loss**: Cannot be widened (hard rule)  
✅ **No Averaging Down**: Blocked by rule engine  
✅ **Crisis Detection**: Zero positions in crisis regime  

---

## 🆘 Troubleshooting

### "Binance connection failed"
- Check API keys in `.env` are correct
- Verify you're using TESTNET keys
- Check internet connection

### "Insufficient data"
- System needs 200+ candles
- Wait a few minutes for data to load
- Check Binance API is accessible

### "ZERO SIZE" positions
- Check current regime (CRISIS = no trading)
- Verify drawdown < 20%
- Check ML confidence >= 0.62

### Backtest shows "DO NOT DEPLOY"
- Strategy may need tuning
- Market conditions may not be favorable
- Try different timeframes
- **DO NOT proceed to live trading**

---

## 📞 Next Steps

After completing Steps 1-4:

1. **Review Results**: Analyze backtest and paper trading performance
2. **Adjust if Needed**: Tune parameters based on results
3. **Extended Paper Trading**: Run for 60+ days minimum
4. **Go Live (Optional)**: Only after thorough validation
   - Set `Config.TESTNET = False`
   - Set `bot.dry_run = False`
   - Use REAL Binance API keys
   - Start with minimal capital

---

## 📚 Additional Resources

- **Binance Testnet**: https://testnet.binance.vision/
- **Glassnode**: https://glassnode.com
- **Binance API Docs**: https://binance-docs.github.io/apidocs/spot/en/

---

## ⚖️ Disclaimer

This is educational code for research purposes only. Not financial advice. 
Cryptocurrency trading is extremely risky. You can lose all your capital.
Past performance does not guarantee future results.
