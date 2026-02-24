#!/usr/bin/env python3
"""
Print recent Spot orders and trades from Binance Testnet (testnet.binance.vision).
Use this when the testnet website only shows API Keys and has no Order History UI.

Usage (from project root):
  BINANCE_TESTNET=1 python check_testnet_orders.py
  BINANCE_TESTNET=1 python exchanges/binance/check_testnet_orders.py

Usage (mainnet):
  BINANCE_TESTNET=0 python check_testnet_orders.py
"""

import os
import sys
from pathlib import Path

# Ensure project root is on path when run as exchanges/binance/check_testnet_orders.py
_proj = Path(__file__).resolve().parents[2]
if str(_proj) not in sys.path:
    sys.path.insert(0, str(_proj))

from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

# Use same config as the bot
from apex_ml_v2 import Config
from binance.client import Client

def main():
    testnet = Config.TESTNET
    env_name = "testnet" if testnet else "mainnet"
    print(f"\n  Fetching Spot orders from Binance {env_name.upper()} ({'testnet.binance.vision' if testnet else 'binance.com'})...\n")

    if Config.RSA_PRIVATE_KEY_PATH:
        client = Client(Config.API_KEY, None, testnet=testnet, private_key=Path(Config.RSA_PRIVATE_KEY_PATH))
    else:
        client = Client(Config.API_KEY, Config.SECRET, testnet=testnet)

    symbols = ["BTCUSDT", "ETHUSDT"]
    for symbol in symbols:
        print(f"  --- {symbol} ---")
        try:
            orders = client.get_all_orders(symbol=symbol, limit=10)
            if not orders:
                print("    Order History: (none)")
            else:
                print("    Order History (newest first):")
                for o in orders[:5]:
                    print(f"      {o.get('time')}  {o.get('side')}  {o.get('type')}  qty={o.get('executedQty', o.get('origQty'))}  status={o.get('status')}")
            trades = client.get_my_trades(symbol=symbol, limit=10)
            if not trades:
                print("    Trade History: (none)")
            else:
                print("    Trade History (newest first):")
                for t in trades[:5]:
                    print(f"      {t.get('time')}  {t.get('side')}  qty={t.get('qty')}  price={t.get('price')}  quote={t.get('quoteQty')}")
        except Exception as e:
            print(f"    Error: {e}")
        print()

    print("  Done. (Orders are from the account that owns your API key.)\n")

if __name__ == "__main__":
    main()
