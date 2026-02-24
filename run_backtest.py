#!/usr/bin/env python3
"""
APEX-ML v2 - Walk-Forward Backtest Runner
Run this BEFORE paper trading to validate the strategy
"""

import sys
import logging
from datetime import datetime
from colorama import Fore, Style, init
init(autoreset=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('logs/backtest.log'),
        logging.StreamHandler()
    ]
)

def print_header(text):
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"  {text}")
    print(f"{'='*70}{Style.RESET_ALL}\n")

def print_result(key, value, good_threshold=None, bad_threshold=None):
    """Print a result with color coding based on thresholds"""
    color = Fore.WHITE
    
    if good_threshold is not None and bad_threshold is not None:
        try:
            # Extract numeric value if it's a string with %
            if isinstance(value, str):
                numeric = float(value.replace('%', '').replace('x', ''))
            else:
                numeric = float(value)
            
            if numeric >= good_threshold:
                color = Fore.GREEN
            elif numeric <= bad_threshold:
                color = Fore.RED
            else:
                color = Fore.YELLOW
        except:
            pass
    
    print(f"  {key:<30}: {color}{value}{Style.RESET_ALL}")

def main():
    print_header("APEX-ML v2 Walk-Forward Backtest")
    
    print(f"{Fore.YELLOW}This will test the strategy on historical data with proper fees/slippage.")
    print(f"Expected runtime: 5-15 minutes depending on data size.{Style.RESET_ALL}\n")
    
    try:
        from apex_ml_v2 import ApexMLBotV2, Config
        
        print(f"{Fore.CYAN}Initializing bot...{Style.RESET_ALL}")
        bot = ApexMLBotV2()
        
        print(f"{Fore.CYAN}Training models (this may take a few minutes)...{Style.RESET_ALL}")
        bot.initialize(force_retrain=False)
        
        # Run backtest for each symbol
        all_results = {}
        
        for symbol in Config.SYMBOLS[:1]:  # Start with just BTC
            print_header(f"Backtesting {symbol}")
            
            try:
                results = bot.run_walk_forward_backtest(symbol)
                all_results[symbol] = results
                
                # Print results
                print(f"\n{Fore.CYAN}{'─'*70}")
                print(f"  BACKTEST RESULTS: {symbol}")
                print(f"{'─'*70}{Style.RESET_ALL}\n")
                
                print_result("Windows Tested", results.get('windows_tested', 'N/A'))
                print_result("Total Trades", results.get('total_trades', 'N/A'))
                print_result("Compound Return", results.get('compound_return', 'N/A'), 20, 0)
                print_result("Avg Win Rate", results.get('avg_win_rate', 'N/A'), 50, 45)
                print_result("Avg Sharpe Ratio", results.get('avg_sharpe', 'N/A'), 0.6, 0.3)
                print_result("Avg Profit Factor", results.get('avg_profit_factor', 'N/A'), 1.5, 1.0)
                print_result("Avg Max Drawdown", results.get('avg_max_drawdown', 'N/A'))
                print_result("Worst Window DD", results.get('worst_window_dd', 'N/A'))
                print_result("Winning Windows", results.get('winning_windows', 'N/A'))
                
                print()
                deploy = results.get('deploy_recommended', 'N/A')
                if '✅' in deploy:
                    print(f"{Fore.GREEN}{'='*70}")
                    print(f"  {deploy}")
                    print(f"{'='*70}{Style.RESET_ALL}\n")
                else:
                    print(f"{Fore.RED}{'='*70}")
                    print(f"  {deploy}")
                    print(f"{'='*70}{Style.RESET_ALL}\n")
                
            except Exception as e:
                print(f"{Fore.RED}Error backtesting {symbol}: {e}{Style.RESET_ALL}")
                logging.error(f"Backtest failed for {symbol}", exc_info=True)
                continue
        
        # Final summary
        print_header("Backtest Summary")
        
        passed = sum(1 for r in all_results.values() if '✅' in r.get('deploy_recommended', ''))
        total = len(all_results)
        
        if passed == total and total > 0:
            print(f"{Fore.GREEN}✅ All symbols passed validation!{Style.RESET_ALL}")
            print(f"\n{Fore.CYAN}You can proceed to Step 4: Paper Trading{Style.RESET_ALL}")
            print(f"Run: {Fore.WHITE}python run_paper_trading.py{Style.RESET_ALL}\n")
        elif passed > 0:
            print(f"{Fore.YELLOW}⚠️  {passed}/{total} symbols passed validation{Style.RESET_ALL}")
            print(f"\nConsider trading only the symbols that passed.")
        else:
            print(f"{Fore.RED}❌ No symbols passed validation{Style.RESET_ALL}")
            print(f"\n{Fore.YELLOW}Recommendations:{Style.RESET_ALL}")
            print("  • The strategy may need tuning for current market conditions")
            print("  • Try adjusting parameters in apex_ml_v2.py")
            print("  • Consider using different timeframes")
            print("  • Wait for better market conditions")
            print(f"\n{Fore.RED}DO NOT proceed to live trading{Style.RESET_ALL}\n")
        
        # Save results
        import json
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        results_file = f'logs/backtest_results_{timestamp}.json'
        
        with open(results_file, 'w') as f:
            json.dump(all_results, f, indent=2, default=str)
        
        print(f"Results saved to: {Fore.CYAN}{results_file}{Style.RESET_ALL}\n")
        
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Backtest interrupted by user{Style.RESET_ALL}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{Fore.RED}Fatal error: {e}{Style.RESET_ALL}")
        logging.error("Backtest failed", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
