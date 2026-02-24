#!/usr/bin/env python3
"""
APEX-ML v2 Setup Guide (Binance).
Interactive setup wizard for Binance API keys and connection.
Run from project root: python setup_guide.py  or  python exchanges/binance/setup_guide.py
"""

import os
import sys
from pathlib import Path

# Ensure project root is on path when run as exchanges/binance/setup_guide.py
_proj = Path(__file__).resolve().parents[2]
if str(_proj) not in sys.path:
    sys.path.insert(0, str(_proj))

from colorama import Fore, Style, init
init(autoreset=True)

def print_header(text):
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"  {text}")
    print(f"{'='*70}{Style.RESET_ALL}\n")

def print_step(num, text):
    print(f"{Fore.GREEN}[Step {num}]{Style.RESET_ALL} {text}")

def print_warning(text):
    print(f"{Fore.YELLOW}⚠️  {text}{Style.RESET_ALL}")

def print_success(text):
    print(f"{Fore.GREEN}✅ {text}{Style.RESET_ALL}")

def print_error(text):
    print(f"{Fore.RED}❌ {text}{Style.RESET_ALL}")

def check_env_file():
    """Check if .env file exists and has keys configured (project root)."""
    env_path = _proj / '.env'
    if not env_path.exists():
        return False, "File not found"
    with open(env_path, 'r') as f:
        content = f.read()
    if 'your_binance_api_key_here' in content:
        return False, "API keys not configured"
    has_legacy = 'BINANCE_API_KEY=' in content and ('BINANCE_SECRET=' in content or 'BINANCE_RSA_PRIVATE_KEY_PATH=' in content)
    has_testnet = 'BINANCE_API_KEY_TESTNET=' in content
    has_mainnet = 'BINANCE_API_KEY_MAINNET=' in content
    if not (has_legacy or has_testnet or has_mainnet):
        return False, "Missing required keys (use BINANCE_API_KEY_TESTNET/MAINNET or legacy BINANCE_API_KEY)"
    return True, "Configured"

def main():
    print_header("APEX-ML v2 Setup Guide (Binance)")
    print(f"{Fore.CYAN}This wizard will help you set up Binance API keys and connection.{Style.RESET_ALL}\n")

    print_step(1, "Checking dependencies...")
    try:
        import pandas
        import numpy
        import ta
        import sklearn
        import xgboost
        from binance.client import Client
        print_success("All dependencies installed")
    except ImportError as e:
        print_error(f"Missing dependency: {e}")
        print("Run: pip install -r requirements.txt")
        return

    print_step(2, "Checking configuration file...")
    env_exists, env_status = check_env_file()
    if not env_exists:
        print_warning(f".env file status: {env_status}")
        print("\nYou need to configure your API keys in the .env file (at project root):")
        print(f"  1. Open: {Fore.YELLOW}.env{Style.RESET_ALL}")
        print(f"  2. Replace placeholder values with your actual API keys")
        print(f"  3. {Fore.RED}IMPORTANT:{Style.RESET_ALL} Start with Binance TESTNET keys!")
        print(f"     Get testnet keys at: {Fore.CYAN}https://testnet.binance.vision/{Style.RESET_ALL}")
        print()
        response = input("Have you configured your API keys? (yes/no): ").lower()
        if response != 'yes':
            print("\n📝 Please configure your API keys in .env and run this script again.")
            return
    else:
        print_success(".env file configured")

    print_step(3, "Testing Binance connection...")
    try:
        from dotenv import load_dotenv
        load_dotenv(_proj / '.env')
        from apex_ml_v2 import Config
        api_key = Config.API_KEY
        secret = Config.SECRET
        rsa_path = Config.RSA_PRIVATE_KEY_PATH
        testnet = Config.TESTNET
        env_name = "testnet" if testnet else "mainnet"
        if not api_key or api_key == 'your_binance_api_key_here':
            print_error("API keys not properly configured in .env (set BINANCE_API_KEY_TESTNET/MAINNET)")
            return
        if not rsa_path and not secret:
            print_error("Set BINANCE_SECRET_TESTNET/MAINNET or BINANCE_RSA_PRIVATE_KEY_PATH_TESTNET/MAINNET")
            return
        print(f"  Attempting {env_name} connection...")
        if rsa_path:
            client = Client(api_key, None, testnet=testnet, private_key=Path(rsa_path))
        else:
            client = Client(api_key, secret, testnet=testnet)
        client.ping()
        print_success(f"{env_name.capitalize()} connection successful!")
    except Exception as e:
        print_error(f"Connection failed: {e}")
        print("\nTroubleshooting:")
        print("  1. Verify your API keys are correct")
        print("  2. Check that you're using TESTNET keys")
        print("  3. Ensure API permissions include 'Spot Trading'")
        return

    print_step(4, "Creating directories...")
    os.makedirs(_proj / 'models', exist_ok=True)
    os.makedirs(_proj / 'logs', exist_ok=True)
    print_success("Directories created")

    print_header("Setup Complete!")
    print(f"{Fore.GREEN}✅ Your Binance setup is ready!{Style.RESET_ALL}\n")
    print(f"{Fore.CYAN}Next Steps:{Style.RESET_ALL}\n")
    print(f"{Fore.YELLOW}STEP 3: Run Walk-Forward Backtest{Style.RESET_ALL}")
    print("  python run_backtest.py\n")
    print(f"{Fore.YELLOW}STEP 4: Paper Trade (60+ days recommended){Style.RESET_ALL}")
    print("  python run_paper_trading.py\n")
    print(f"{Fore.RED}⚠️  Keep TESTNET=1 until you've validated the system.{Style.RESET_ALL}\n")
    print(f"  Binance docs: {Fore.CYAN}exchanges/binance/RUN_TESTNET_DEMO.md{Style.RESET_ALL}, {Fore.CYAN}exchanges/binance/RUN_MAINNET.md{Style.RESET_ALL}\n")

if __name__ == "__main__":
    main()
