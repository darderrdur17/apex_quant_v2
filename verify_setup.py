#!/usr/bin/env python3
"""
Quick verification script - checks if everything is ready
"""

import os
import sys
from colorama import Fore, Style, init
init(autoreset=True)

def check(description, condition, fix_hint=""):
    """Print check result"""
    if condition:
        print(f"  {Fore.GREEN}✓{Style.RESET_ALL} {description}")
        return True
    else:
        print(f"  {Fore.RED}✗{Style.RESET_ALL} {description}")
        if fix_hint:
            print(f"    {Fore.YELLOW}→ {fix_hint}{Style.RESET_ALL}")
        return False

print(f"\n{Fore.CYAN}{'='*60}")
print(f"  APEX-ML v2 Setup Verification")
print(f"{'='*60}{Style.RESET_ALL}\n")

all_good = True

# Check 1: Dependencies
print(f"{Fore.CYAN}[1] Dependencies:{Style.RESET_ALL}")
try:
    import pandas
    import numpy
    import ta
    import sklearn
    import xgboost
    from binance.client import Client
    import schedule
    from dotenv import load_dotenv
    check("All packages installed", True)
except ImportError as e:
    check("All packages installed", False, f"Run: pip install -r requirements.txt")
    all_good = False

# Check 2: .env file
print(f"\n{Fore.CYAN}[2] Configuration:{Style.RESET_ALL}")
env_exists = os.path.exists('.env')
check(".env file exists", env_exists, "File created but needs API keys")

if env_exists:
    load_dotenv()
    # Support both legacy (BINANCE_API_KEY) and testnet/mainnet (BINANCE_API_KEY_TESTNET / _MAINNET)
    api_key_testnet = os.getenv('BINANCE_API_KEY_TESTNET', '') or os.getenv('BINANCE_API_KEY', '')
    api_key_mainnet = os.getenv('BINANCE_API_KEY_MAINNET', '')
    secret_testnet = os.getenv('BINANCE_SECRET_TESTNET', '') or os.getenv('BINANCE_SECRET', '')
    secret_mainnet = os.getenv('BINANCE_SECRET_MAINNET', '')
    rsa_testnet = os.getenv('BINANCE_RSA_PRIVATE_KEY_PATH_TESTNET', '') or os.getenv('BINANCE_RSA_PRIVATE_KEY_PATH', '')
    rsa_mainnet = os.getenv('BINANCE_RSA_PRIVATE_KEY_PATH_MAINNET', '')
    has_testnet = api_key_testnet and (secret_testnet or rsa_testnet)
    has_mainnet = api_key_mainnet and (secret_mainnet or rsa_mainnet)
    has_keys = has_testnet or has_mainnet
    check("API keys configured (testnet and/or mainnet)", has_keys, "Edit .env: set BINANCE_API_KEY_TESTNET/SECRET_TESTNET or BINANCE_API_KEY_MAINNET/SECRET_MAINNET")
    
    if not has_keys:
        all_good = False
        print(f"\n  {Fore.YELLOW}Testnet: https://testnet.binance.vision/  |  Mainnet: binance.com → API Management{Style.RESET_ALL}")
else:
    all_good = False

# Check 3: Directories
print(f"\n{Fore.CYAN}[3] Directories:{Style.RESET_ALL}")
os.makedirs('logs', exist_ok=True)
os.makedirs('models', exist_ok=True)
check("logs/ directory", os.path.exists('logs'))
check("models/ directory", os.path.exists('models'))

# Check 4: Core files
print(f"\n{Fore.CYAN}[4] Core Files:{Style.RESET_ALL}")
core_files = [
    'apex_ml_v2.py',
    'position_sizer.py',
    'regime_detector.py',
    'rule_engine.py',
    'data_feeds.py',
    'exchange_adapters.py',
    'requirements.txt'
]
for f in core_files:
    check(f, os.path.exists(f))
check("exchanges/ (binance + moomoo)", os.path.isdir("exchanges") and os.path.isdir("exchanges/binance") and os.path.isdir("exchanges/moomoo"))

# Check 5: Runner scripts
print(f"\n{Fore.CYAN}[5] Runner Scripts:{Style.RESET_ALL}")
check("run_backtest.py", os.path.exists('run_backtest.py'))
check("run_paper_trading.py", os.path.exists('run_paper_trading.py'))

# Summary
print(f"\n{Fore.CYAN}{'='*60}{Style.RESET_ALL}")

if all_good:
    print(f"{Fore.GREEN}✅ Setup is complete!{Style.RESET_ALL}\n")
    print(f"{Fore.CYAN}Next steps:{Style.RESET_ALL}")
    print(f"  1. Make sure your API keys are in .env")
    print(f"  2. Run backtest: {Fore.WHITE}python run_backtest.py{Style.RESET_ALL}")
    print(f"  3. Paper trade: {Fore.WHITE}python run_paper_trading.py{Style.RESET_ALL}")
    print()
else:
    print(f"{Fore.YELLOW}⚠️  Setup incomplete{Style.RESET_ALL}\n")
    print(f"Please fix the issues above and run this script again.")
    print()

print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
