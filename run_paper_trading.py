#!/usr/bin/env python3
"""
APEX-ML v2 - Paper Trading Runner
Runs the bot in dry-run mode (no real trades)
"""

import os
import sys
import time
import signal
import logging
import schedule
from datetime import datetime, timezone
from colorama import Fore, Style, init
init(autoreset=True)

# Set to "1" or "true" to place REAL orders on Binance Spot Testnet (visible on testnet.binance.vision)
PLACE_TESTNET_ORDERS = os.getenv("PAPER_PLACE_TESTNET_ORDERS", "").strip().lower() in ("1", "true", "yes")

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('logs/paper_trading.log'),
        logging.StreamHandler()
    ]
)

# Global bot instance
bot = None
running = True

def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully"""
    global running
    print(f"\n{Fore.YELLOW}Shutting down gracefully...{Style.RESET_ALL}")
    running = False
    sys.exit(0)

def print_header(text):
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"  {text}")
    print(f"{'='*70}{Style.RESET_ALL}\n")

def run_cycle():
    """Run one trading cycle"""
    global bot
    
    try:
        print(f"\n{Fore.CYAN}{'─'*70}")
        print(f"  Running cycle at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC")
        print(f"{'─'*70}{Style.RESET_ALL}")
        
        bot.run_one_cycle()
        
        # Print summary
        print(f"\n{Fore.GREEN}Cycle complete{Style.RESET_ALL}")
        print(f"Portfolio: ${bot.current_capital:,.2f}")
        print(f"Drawdown: {bot.sizer.stats.current_drawdown:.1%}")
        print(f"Circuit Breaker: {bot.breaker.status}")
        
        # Show next run time
        next_run = schedule.next_run()
        if next_run:
            print(f"Next cycle: {next_run.strftime('%Y-%m-%d %H:%M:%S')}")
        
    except KeyboardInterrupt:
        raise
    except Exception as e:
        logging.error(f"Error in trading cycle: {e}", exc_info=True)
        print(f"{Fore.RED}Error in cycle: {e}{Style.RESET_ALL}")

def main():
    global bot, running
    
    # Register signal handler
    signal.signal(signal.SIGINT, signal_handler)
    
    print_header("APEX-ML v2 Paper Trading")
    
    from apex_ml_v2 import Config
    if PLACE_TESTNET_ORDERS:
        dest = "Moomoo (paper)" if Config.EXCHANGE == "moomoo" else ("Binance Spot Testnet" if Config.TESTNET else "LIVE Binance")
        print(f"{Fore.YELLOW}Orders WILL be placed on {dest}.{Style.RESET_ALL}\n")
    else:
        print(f"{Fore.YELLOW}DRY RUN: signals logged only, no orders placed.{Style.RESET_ALL}\n")
    
    # Configuration
    print(f"{Fore.CYAN}Configuration:{Style.RESET_ALL}")
    print(f"  Mode: {Fore.GREEN}PAPER TRADING ({'Testnet orders (dashboard)' if PLACE_TESTNET_ORDERS else 'Dry Run — signals only'}){Style.RESET_ALL}")
    print(f"  Exchange: {Config.EXCHANGE.upper()}")
    print(f"  Run Interval: Every 4 hours")
    print(f"  Symbols: {', '.join(Config.SYMBOLS)}")
    print(f"  Initial Capital: $1,000 (virtual)")
    print()
    
    print(f"{Fore.GREEN}Auto-starting paper trading...{Style.RESET_ALL}\n")
    
    try:
        from apex_ml_v2 import ApexMLBotV2
        
        print(f"\n{Fore.CYAN}Initializing bot...{Style.RESET_ALL}")
        bot = ApexMLBotV2()
        
        print(f"{Fore.CYAN}Loading/training models...{Style.RESET_ALL}")
        bot.initialize(force_retrain=False)
        
        # Dry run: True = log signals only. False = place real orders (testnet or live per BINANCE_TESTNET).
        bot.dry_run = not PLACE_TESTNET_ORDERS
        if Config.EXCHANGE == "binance" and not Config.TESTNET:
            print(f"{Fore.RED}⚠ LIVE BINANCE: orders use real funds on binance.com.{Style.RESET_ALL}")
        if Config.EXCHANGE == "moomoo" and not Config.MOOMOO_PAPER:
            print(f"{Fore.RED}⚠ LIVE MOOMOO: orders use real funds.{Style.RESET_ALL}")
        if PLACE_TESTNET_ORDERS:
            print(f"{Fore.YELLOW}Orders will be sent to {'Moomoo (paper)' if Config.EXCHANGE == 'moomoo' else ('Binance Spot Testnet' if Config.TESTNET else 'LIVE Binance')}.{Style.RESET_ALL}")
        else:
            print(f"{Fore.GREEN}Dry run: no orders sent. Set PAPER_PLACE_TESTNET_ORDERS=1 to place orders.{Style.RESET_ALL}")
        
        print(f"{Fore.GREEN}✅ Bot initialized successfully{Style.RESET_ALL}")
        
        # Run first cycle immediately
        print(f"\n{Fore.CYAN}Running initial cycle...{Style.RESET_ALL}")
        run_cycle()
        
        # Schedule subsequent runs every 4 hours
        schedule.every(4).hours.do(run_cycle)
        
        print_header("Paper Trading Active")
        print(f"{Fore.GREEN}Bot is now running in paper trading mode.{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Press Ctrl+C to stop{Style.RESET_ALL}\n")
        print(f"Monitoring:")
        print(f"  • Logs: {Fore.CYAN}logs/paper_trading.log{Style.RESET_ALL}")
        print(f"  • Trade Journal: {Fore.CYAN}logs/trade_journal.json{Style.RESET_ALL}")
        print(f"  • System Log: {Fore.CYAN}logs/apex_ml_v2.log{Style.RESET_ALL}")
        print()
        
        # Main loop
        while running:
            schedule.run_pending()
            time.sleep(60)  # Check every minute
            
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Paper trading stopped by user{Style.RESET_ALL}")
    except Exception as e:
        print(f"\n{Fore.RED}Fatal error: {e}{Style.RESET_ALL}")
        logging.error("Paper trading failed", exc_info=True)
        sys.exit(1)
    
    # Final summary
    if bot:
        print_header("Paper Trading Session Summary")
        
        try:
            perf = bot.rules.get_performance_summary()
            
            if 'error' not in perf:
                print(f"Total Trades: {perf.get('total_trades', 0)}")
                print(f"Win Rate: {perf.get('win_rate', 'N/A')}")
                print(f"Profit Factor: {perf.get('profit_factor', 'N/A')}")
                print(f"Total Return: {perf.get('total_return', 'N/A')}")
                print(f"Discipline Score: {perf.get('discipline_score', 'N/A')}")
            else:
                print("No trades executed yet")
            
            print(f"\nFinal Portfolio Value: ${bot.current_capital:,.2f}")
            print(f"Drawdown: {bot.sizer.stats.current_drawdown:.1%}")
            
        except Exception as e:
            logging.error(f"Error generating summary: {e}")
        
        print(f"\n{Fore.CYAN}Review your logs to analyze performance.{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Recommended: Run paper trading for 60+ days before going live.{Style.RESET_ALL}\n")

if __name__ == "__main__":
    main()
