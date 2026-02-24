#!/usr/bin/env python3
"""
One-cycle check: is paper trading running and is the algorithm working?
Run: python check_paper_trading.py
"""

import sys
from datetime import datetime, timezone

def main():
    print("\n" + "=" * 70)
    print("  APEX-ML v2 — Paper trading & algorithm check (one cycle)")
    print("=" * 70 + "\n")

    try:
        from apex_ml_v2 import ApexMLBotV2

        bot = ApexMLBotV2()
        bot.initialize(force_retrain=False)
        bot.dry_run = True  # No orders; just verify signals and rules

        print("\n--- Running one cycle ---\n")
        bot.run_one_cycle()

        print("\n" + "=" * 70)
        print("  HOW TO KNOW IT'S WORKING")
        print("=" * 70)
        print("""
  Paper trading runner:  OK if you saw "Cycle complete", Portfolio, Drawdown, CB status.
  Algorithm (signals):   OK if you saw for each symbol:
                          • Regime: BEAR/SIDEWAYS/BULL (conf=...)
                          • Sizing: Kelly → ... → FINAL= X.XX%
                          • Either "ALLOWED: SYMBOL ENTER_LONG" or "BLOCKED: ... | Reasons: ..."
  Circuit breaker:       Shown as "CB: OK" or "TRIPPED" in the header.

  Logs (for details):    logs/apex_ml_v2.log
  Full paper trading:    python run_paper_trading.py
  With testnet orders:   PAPER_PLACE_TESTNET_ORDERS=1 python run_paper_trading.py

  If you saw "Order failed ... Signature for this request is not valid" (-1022):
    → Binance Spot Testnet expects correct API key + RSA key pair for the testnet account.
    → Re-create keys at testnet.binance.vision and ensure .env points to them.
""")
        print("=" * 70 + "\n")
        return 0

    except KeyboardInterrupt:
        print("\nStopped by user.")
        return 130
    except Exception as e:
        print(f"\nCheck failed: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
