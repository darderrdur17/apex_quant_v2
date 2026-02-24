#!/usr/bin/env python3
"""
APEX-ML v2 Setup Guide — runs the Binance setup wizard.
Implementation lives in exchanges/binance/setup_guide.py.

For Binance: run this script from project root.
For Moomoo: see exchanges/moomoo/RUN_MOOMOO.md.
"""
if __name__ == "__main__":
    from exchanges.binance.setup_guide import main
    main()
