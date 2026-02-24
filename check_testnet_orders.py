#!/usr/bin/env python3
"""
Run the Binance testnet/mainnet order checker.
Implementation lives in exchanges/binance/check_testnet_orders.py.

Usage (from project root):
  BINANCE_TESTNET=1 python check_testnet_orders.py
  BINANCE_TESTNET=0 python check_testnet_orders.py
"""
if __name__ == "__main__":
    from exchanges.binance.check_testnet_orders import main
    main()
