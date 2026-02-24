#!/usr/bin/env python3
"""
System Integration Test
Tests all components to ensure everything works together
"""

import os
from pathlib import Path
import sys
import logging
from colorama import Fore, Style, init
from dotenv import load_dotenv

init(autoreset=True)
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)

def print_section(title):
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}{Style.RESET_ALL}\n")

def test_check(description, passed, details=""):
    if passed:
        print(f"  {Fore.GREEN}✓{Style.RESET_ALL} {description}")
        if details:
            print(f"    {Fore.WHITE}{details}{Style.RESET_ALL}")
    else:
        print(f"  {Fore.RED}✗{Style.RESET_ALL} {description}")
        if details:
            print(f"    {Fore.YELLOW}{details}{Style.RESET_ALL}")
    return passed

def main():
    print_section("APEX-ML v2 System Integration Test")
    
    all_passed = True
    
    # Test 1: Environment Variables (uses same logic as apex_ml_v2 Config: testnet vs mainnet)
    print_section("1. Environment Variables")
    from apex_ml_v2 import Config
    binance_key = Config.API_KEY
    binance_secret = Config.SECRET
    rsa_key_path = Config.RSA_PRIVATE_KEY_PATH
    rsa_key_pass = Config.RSA_PRIVATE_KEY_PASS or None
    testnet = Config.TESTNET
    env_label = "testnet" if testnet else "mainnet"
    
    all_passed &= test_check(
        f"Binance API Key ({env_label})",
        binance_key and binance_key != 'your_binance_api_key_here',
        f"Length: {len(binance_key)}" if binance_key else "Not configured"
    )
    
    if rsa_key_path:
        all_passed &= test_check(
            "RSA Private Key Path",
            os.path.exists(rsa_key_path),
            f"Path: {rsa_key_path}" if rsa_key_path else "Not configured"
        )
    else:
        all_passed &= test_check(
            "Binance Secret",
            binance_secret and binance_secret != 'your_binance_secret_here',
            f"Length: {len(binance_secret)}" if binance_secret else "Not configured"
        )
    
    # Test 2: Core Modules
    print_section("2. Core Modules Import")
    
    try:
        from position_sizer import PositionSizer, TradeStats
        test_check("Position Sizer", True, "Module loaded successfully")
    except Exception as e:
        all_passed &= test_check("Position Sizer", False, str(e))
    
    try:
        from regime_detector import RegimeDetector, Regime
        test_check("Regime Detector", True, "Module loaded successfully")
    except Exception as e:
        all_passed &= test_check("Regime Detector", False, str(e))
    
    try:
        from rule_engine import RuleEngine, CircuitBreaker
        test_check("Rule Engine", True, "Module loaded successfully")
    except Exception as e:
        all_passed &= test_check("Rule Engine", False, str(e))
    
    try:
        from data_feeds import WalkForwardBacktester, BacktestConfig
        from exchanges.binance import BinanceFundingRateFeed
        test_check("Data Feeds", True, "Module loaded successfully")
    except Exception as e:
        all_passed &= test_check("Data Feeds", False, str(e))
    
    # Test 3: Binance Connection (testnet or mainnet per BINANCE_TESTNET)
    print_section("3. Binance Connection")
    
    try:
        from binance.client import Client
        if rsa_key_path:
            client = Client(binance_key, None, testnet=testnet, private_key=Path(rsa_key_path),
                            private_key_pass=rsa_key_pass)
        else:
            client = Client(binance_key, binance_secret, testnet=testnet)
        client.ping()
        test_check(f"Binance {env_label.capitalize()} Connection", True, "Connection successful")
    except Exception as e:
        all_passed &= test_check(f"Binance {env_label.capitalize()} Connection", False, str(e))
    
    # Test 4: Main Bot
    print_section("4. Main Bot Initialization")
    
    try:
        from apex_ml_v2 import ApexMLBotV2
        bot = ApexMLBotV2()
        test_check("Bot Initialization", True, "Bot created successfully")
        
        # Check components
        test_check("Position Sizer", bot.sizer is not None)
        test_check("Regime Detector", bot.regime_det is not None)
        test_check("Rule Engine", bot.rules is not None)
        test_check("Circuit Breaker", bot.breaker is not None)
        test_check("ML Ensemble", bot.ml is not None)
        
    except Exception as e:
        all_passed &= test_check("Bot Initialization", False, str(e))
    
    # Final Summary
    print_section("Test Summary")
    
    if all_passed:
        print(f"{Fore.GREEN}✅ All critical tests passed!{Style.RESET_ALL}\n")
        print(f"{Fore.CYAN}System is ready to run.{Style.RESET_ALL}")
        print(f"\nNext steps:")
        print(f"  1. Run backtest: {Fore.WHITE}python run_backtest.py{Style.RESET_ALL}")
        print(f"  2. Paper trade: {Fore.WHITE}python run_paper_trading.py{Style.RESET_ALL}")
    else:
        print(f"{Fore.YELLOW}⚠️  Some tests failed{Style.RESET_ALL}\n")
        print(f"Critical issues need to be fixed before running the system.")
        print(f"Optional features (on-chain data) can be skipped.\n")
    
    print()
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
