# APEX-ML v2 Setup & Execution Checklist

Use this checklist to track your progress through the setup and validation process.

---

## ✅ Phase 1: Initial Setup (COMPLETE)

- [x] Install Python dependencies (`pip install -r requirements.txt`)
- [x] Create `.env` configuration file
- [x] Create `.gitignore` to protect sensitive files
- [x] Create `logs/` directory
- [x] Create `models/` directory
- [x] Create runner scripts
- [x] Create helper scripts

**Status**: ✅ **COMPLETE**

---

## 🔧 Phase 2: Configuration (ACTION REQUIRED)

- [ ] Go to https://testnet.binance.vision/
- [ ] Register for free Binance Testnet account
- [ ] Generate API key on testnet
- [ ] Copy API Key
- [ ] Copy Secret Key
- [ ] Open `.env` file
- [ ] Paste API Key into `BINANCE_API_KEY=`
- [ ] Paste Secret Key into `BINANCE_SECRET=`
- [ ] Save `.env` file
- [ ] Run `python verify_setup.py` to confirm
- [ ] See all green checkmarks ✓

**Status**: ⏳ **PENDING**

---

## 📊 Phase 3: Backtest Validation (READY TO RUN)

- [ ] Run `python run_backtest.py`
- [ ] Wait 5-15 minutes for completion
- [ ] Check results:
  - [ ] Windows Tested: ≥ 5
  - [ ] Total Trades: ≥ 50
  - [ ] Avg Win Rate: ≥ 50%
  - [ ] Avg Sharpe: ≥ 0.6
  - [ ] Deploy Recommended: ✅ YES
- [ ] Review detailed results in `logs/backtest.log`
- [ ] Save backtest results for reference

**Status**: ⏳ **PENDING**

**Decision Point**: 
- ✅ If backtest passes → Proceed to Phase 4
- ❌ If backtest fails → DO NOT proceed, review parameters

---

## 📈 Phase 4: Paper Trading (READY TO RUN)

### Initial Launch
- [ ] Run `python run_paper_trading.py`
- [ ] Confirm testnet connection successful
- [ ] Verify first cycle completes
- [ ] Check logs are being written

### Daily Monitoring (First Week)
- [ ] Day 1: Check logs, verify signals generating
- [ ] Day 2: Review any trades taken
- [ ] Day 3: Check position sizing calculations
- [ ] Day 4: Verify regime detection working
- [ ] Day 5: Review rule engine blocks/warnings
- [ ] Day 6: Check circuit breaker status
- [ ] Day 7: Weekly performance review

### Weekly Reviews (Weeks 2-8)
- [ ] Week 2: Review trade journal
- [ ] Week 3: Analyze win rate
- [ ] Week 4: Check drawdown levels
- [ ] Week 5: Review regime transitions
- [ ] Week 6: Analyze position sizing
- [ ] Week 7: Check rule compliance
- [ ] Week 8: Final validation review

### Validation Criteria (After 60+ Days)
- [ ] Total trades: ≥ 30
- [ ] Win rate: ≥ 50%
- [ ] Profit factor: ≥ 1.3
- [ ] Max drawdown: ≤ 30%
- [ ] Sharpe ratio: ≥ 0.6
- [ ] No major rule violations
- [ ] Circuit breaker never tripped
- [ ] Understand all system behavior

**Status**: ⏳ **PENDING**

**Decision Point**:
- ✅ If validation passes → Consider live trading (optional)
- ❌ If validation fails → Continue paper trading or adjust parameters

---

## 🚀 Phase 5: Live Trading (OPTIONAL - FUTURE)

### Pre-Live Checklist
- [ ] Paper trading successful for 60+ days
- [ ] Win rate > 50% in paper trading
- [ ] Understand all system parameters
- [ ] Understand all risks
- [ ] Prepared to lose entire investment
- [ ] Have emergency stop plan
- [ ] Set up monitoring alerts

### Get Real API Keys
- [ ] Go to https://www.binance.com
- [ ] Complete KYC verification
- [ ] Generate REAL API keys
- [ ] Set API restrictions (IP whitelist, etc.)
- [ ] Enable only Spot Trading permission
- [ ] Copy API Key and Secret

### Configuration Changes
- [ ] Create backup of current `.env`
- [ ] Update `.env` with REAL API keys
- [ ] Edit `apex_ml_v2.py` line 72: Set `TESTNET = False`
- [ ] Edit `apex_ml_v2.py` line 82: Set realistic capital amount
- [ ] Test connection with minimal trade

### Live Launch
- [ ] Start with MINIMUM capital (e.g., $100)
- [ ] Run first live cycle manually
- [ ] Verify real orders execute correctly
- [ ] Monitor closely for 24 hours
- [ ] Check fees are as expected
- [ ] Verify stop losses work
- [ ] Gradually increase capital if successful

### Ongoing Monitoring
- [ ] Check system daily
- [ ] Review trades weekly
- [ ] Retrain models every 7 days
- [ ] Monitor drawdown levels
- [ ] Adjust parameters as needed
- [ ] Keep detailed records

**Status**: ⏳ **FUTURE** (Do not rush to this phase)

---

## 📝 Notes & Observations

### Backtest Results
```
Date: __________
Compound Return: __________
Win Rate: __________
Sharpe Ratio: __________
Max Drawdown: __________
Deploy Recommended: __________
```

### Paper Trading Results (Week 4)
```
Date: __________
Total Trades: __________
Win Rate: __________
Profit Factor: __________
Max Drawdown: __________
Portfolio Value: __________
```

### Paper Trading Results (Week 8)
```
Date: __________
Total Trades: __________
Win Rate: __________
Profit Factor: __________
Max Drawdown: __________
Portfolio Value: __________
```

### Issues Encountered
```
1. _______________________________________________
2. _______________________________________________
3. _______________________________________________
```

### Lessons Learned
```
1. _______________________________________________
2. _______________________________________________
3. _______________________________________________
```

---

## 🆘 Quick Reference Commands

```bash
# Verify setup
python verify_setup.py

# Run backtest
python run_backtest.py

# Start paper trading
python run_paper_trading.py

# Check logs
tail -f logs/apex_ml_v2.log
tail -f logs/paper_trading.log

# View trade journal
cat logs/trade_journal.json | python -m json.tool

# Test Binance connection
python -c "from binance.client import Client; from dotenv import load_dotenv; import os; load_dotenv(); c = Client(os.getenv('BINANCE_API_KEY'), os.getenv('BINANCE_SECRET'), testnet=True); c.ping(); print('✅ Connected')"
```

---

## ⚠️ Critical Reminders

- [ ] I understand this is educational code, not financial advice
- [ ] I understand cryptocurrency trading is extremely risky
- [ ] I understand I can lose all my capital
- [ ] I will start with testnet (fake money)
- [ ] I will paper trade for minimum 60 days
- [ ] I will start with minimal capital when going live
- [ ] I will never invest money I can't afford to lose
- [ ] I will monitor the system regularly
- [ ] I will not override system rules
- [ ] I understand past performance ≠ future results

---

**Current Phase**: Phase 2 (Configuration)

**Next Action**: Add Binance Testnet API keys to `.env` file

**Last Updated**: 2026-02-23
