"""
╔══════════════════════════════════════════════════════════════════════╗
║          APEX-ML · MODULE 4 · DATA FEEDS + BACKTESTER               ║
║                                                                      ║
║  Walk-forward backtester (exchange-agnostic).                        ║
║  Binance funding feed lives in exchanges/binance/funding_feed.py    ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import time
import logging
import requests
import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass

logger = logging.getLogger("APEX_ML.DataFeeds")


# ═════════════════════════════════════════════════════════════════════════════
# WALK-FORWARD BACKTESTER
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class BacktestConfig:
    """Configuration for a single backtest run."""
    # Fees and costs (ALWAYS include these — backtests without fees are lies)
    maker_fee:         float = 0.001   # 0.1% — Binance spot maker fee (0.075% with BNB)
    taker_fee:         float = 0.001   # 0.1% — Binance spot taker fee (use taker for market orders)
    slippage_pct:      float = 0.0005  # 0.05% — realistic slippage for BTC/ETH spot
    # For smaller alts, use 0.001 to 0.003 slippage

    # Position management
    max_position_pct:  float = 0.05    # Max 5% per trade
    initial_capital:   float = 10_000.0
    kelly_fraction:    float = 0.25

    # Walk-forward parameters
    train_window_days: int   = 365     # 12 months training window
    test_window_days:  int   = 90      # 3 months out-of-sample test
    min_trades:        int   = 3       # Min trades per window (lowered — 4h bars over 90 days)

    # Target thresholds
    min_sharpe:        float = 0.3     # Minimum Sharpe to recommend deployment
    min_win_rate:      float = 0.45    # Minimum win rate
    max_drawdown:      float = 0.35    # Don't deploy if backtest shows >35% DD


class WalkForwardBacktester:
    """
    Walk-forward backtester with proper transaction cost modeling.

    WHY walk-forward:
    Normal backtests are broken. You train on 2017-2022 and test on 2017-2022.
    Of course it looks good. The model saw that data during training.

    Walk-forward backtesting:
    - Train on months 1-12, test on months 13-15 (out-of-sample)
    - Train on months 4-15, test on months 16-18 (roll forward)
    - Train on months 7-18, test on months 19-21
    - ... and so on

    Each test window is truly out-of-sample. The aggregate performance
    across all test windows is your realistic expected live performance.
    A 20% gap between backtest and this walk-forward result is normal.
    A 50%+ gap means you have severe overfitting. Don't deploy.
    """

    def __init__(self, config: BacktestConfig = None):
        self.config = config or BacktestConfig()

    def run_walk_forward(
        self,
        df: pd.DataFrame,
        signal_fn: callable,   # Function that takes df → returns pd.Series of probabilities
        label: str = "Strategy",
    ) -> Dict:
        """
        Run full walk-forward backtest.

        Args:
            df:        OHLCV DataFrame with computed features
            signal_fn: Function that takes a DataFrame and returns probability Series (0-1)
            label:     Name for this strategy variant

        Returns:
            Dict with full performance breakdown including per-window metrics
        """
        logger.info(f"\n{'='*60}")
        logger.info(f"WALK-FORWARD BACKTEST: {label}")
        logger.info(f"Total data: {len(df)} bars ({df.index[0]} to {df.index[-1]})")
        logger.info(f"Train window: {self.config.train_window_days}d | Test window: {self.config.test_window_days}d")
        logger.info(f"Fees: maker={self.config.maker_fee:.3%} | slippage={self.config.slippage_pct:.3%}")
        logger.info(f"{'='*60}")

        # Generate walk-forward windows
        windows = self._generate_windows(df)
        logger.info(f"Generated {len(windows)} walk-forward windows")

        window_results = []
        all_equity_curves = []

        for i, (train_start, train_end, test_start, test_end) in enumerate(windows):
            train_df = df[train_start:train_end].copy()
            test_df  = df[test_start:test_end].copy()

            if len(train_df) < 100 or len(test_df) < 20:
                continue

            logger.info(f"\nWindow {i+1}/{len(windows)}: "
                        f"Train {train_start.date()}→{train_end.date()} "
                        f"| Test {test_start.date()}→{test_end.date()}")

            # Generate signals on TEST data (using model trained on TRAIN data)
            # The signal_fn is responsible for training internally on train_df
            try:
                # Pass both train and test to signal function
                # Signal function signature: (train_df, test_df) → pd.Series
                probabilities = signal_fn(train_df, test_df)
            except Exception as e:
                logger.error(f"Signal function failed on window {i+1}: {e}")
                continue

            if probabilities is None or len(probabilities) == 0:
                continue

            # Run simulation on this test window
            equity_curve, trades = self._simulate_window(test_df, probabilities)
            window_result = self._compute_window_metrics(
                equity_curve, trades, i+1, test_start, test_end
            )
            window_results.append(window_result)
            all_equity_curves.extend(equity_curve)

            logger.info(
                f"  → Return: {window_result['total_return']:.2%} | "
                f"Win rate: {window_result['win_rate']:.2%} | "
                f"Sharpe: {window_result['sharpe']:.2f} | "
                f"Trades: {window_result['n_trades']}"
            )

        if not window_results:
            return {"error": "No valid walk-forward windows completed"}

        # ── AGGREGATE RESULTS ──────────────────────────────────────────────────
        return self._aggregate_results(window_results, all_equity_curves, label)

    def _generate_windows(self, df: pd.DataFrame) -> List[Tuple]:
        """Generate list of (train_start, train_end, test_start, test_end) tuples."""
        windows   = []
        step_days = self.config.test_window_days   # Roll forward by test window size
        total_needed = self.config.train_window_days + self.config.test_window_days

        start_date = df.index[0]
        end_date   = df.index[-1]

        current = start_date + timedelta(days=total_needed)
        while current <= end_date:
            train_start = current - timedelta(days=total_needed)
            train_end   = current - timedelta(days=self.config.test_window_days)
            test_start  = train_end
            test_end    = current

            windows.append((train_start, train_end, test_start, test_end))
            current += timedelta(days=step_days)

        return windows

    def _simulate_window(
        self,
        df: pd.DataFrame,
        probabilities: pd.Series,
    ) -> Tuple[List[float], List[Dict]]:
        """
        Simulate trading on a single test window with full transaction costs.
        Returns (equity_curve, trades_list).
        """
        capital   = self.config.initial_capital
        peak      = capital
        in_trade  = False
        position  = None
        trades    = []
        equity    = [capital]

        buy_threshold  = 0.55   # Lowered from 0.62 — generates more signals
        sell_threshold = 0.40   # Raised from 0.35 — tighter exit

        # Align probabilities with df
        probs_aligned = probabilities.reindex(df.index).fillna(0.5)

        for i in range(len(df)):
            row   = df.iloc[i]
            price = float(row['close'])
            prob  = float(probs_aligned.iloc[i])

            if in_trade and position is not None:
                # Check stop loss
                if price <= position['stop_loss']:
                    # Exit with proper fee and slippage modeling
                    exit_price  = price * (1 - self.config.slippage_pct)
                    gross_pnl   = (exit_price - position['entry_price']) / position['entry_price']
                    total_cost  = 2 * self.config.taker_fee + self.config.slippage_pct
                    net_pnl     = gross_pnl - total_cost

                    capital *= (1 + net_pnl * position['size_pct'])
                    trades.append({
                        "entry":  position['entry_price'],
                        "exit":   exit_price,
                        "pnl":    net_pnl,
                        "reason": "STOP_LOSS",
                        "bars":   i - position['entry_bar'],
                    })
                    in_trade = False
                    position = None

                # Check TP1 (exit 50% at TP1, let rest ride)
                elif not position.get('tp1_hit') and price >= position['tp1']:
                    position['tp1_hit'] = True
                    exit_price = price * (1 - self.config.slippage_pct)
                    partial_gross = (exit_price - position['entry_price']) / position['entry_price']
                    total_cost    = 2 * self.config.taker_fee + self.config.slippage_pct
                    partial_net   = partial_gross - total_cost
                    # Exit 50% of position
                    capital *= (1 + partial_net * position['size_pct'] * 0.5)
                    position['remaining_size'] = position['size_pct'] * 0.5
                    # Move stop to breakeven
                    position['stop_loss'] = position['entry_price'] * 1.001

                # Check TP2 (full exit)
                elif price >= position['tp2']:
                    exit_price = price * (1 - self.config.slippage_pct)
                    gross_pnl  = (exit_price - position['entry_price']) / position['entry_price']
                    total_cost = 2 * self.config.taker_fee + self.config.slippage_pct
                    net_pnl    = gross_pnl - total_cost

                    size = position.get('remaining_size', position['size_pct'])
                    capital *= (1 + net_pnl * size)
                    trades.append({
                        "entry":  position['entry_price'],
                        "exit":   exit_price,
                        "pnl":    net_pnl,
                        "reason": "TP2",
                        "bars":   i - position['entry_bar'],
                    })
                    in_trade = False
                    position = None

                # ML signal turned strongly bearish — exit early
                elif prob <= sell_threshold:
                    exit_price = price * (1 - self.config.slippage_pct)
                    gross_pnl  = (exit_price - position['entry_price']) / position['entry_price']
                    total_cost = 2 * self.config.taker_fee + self.config.slippage_pct
                    net_pnl    = gross_pnl - total_cost
                    size = position.get('remaining_size', position['size_pct'])
                    capital *= (1 + net_pnl * size)
                    trades.append({
                        "entry":  position['entry_price'],
                        "exit":   exit_price,
                        "pnl":    net_pnl,
                        "reason": "SIGNAL_REVERSAL",
                        "bars":   i - position['entry_bar'],
                    })
                    in_trade = False
                    position = None

                # Update trailing stop
                if in_trade and position:
                    trailing = price * (1 - 0.15)  # 15% trailing
                    if trailing > position['stop_loss']:
                        position['stop_loss'] = trailing

            else:
                # Look for entry signal
                if prob >= buy_threshold:
                    # Entry with fee and slippage
                    entry_price = price * (1 + self.config.slippage_pct + self.config.taker_fee)
                    atr_pct     = float(row.get('atr_pct', 0.02))

                    # ATR-based stop
                    stop_pct   = max(0.05, atr_pct * 2)
                    stop_price = entry_price * (1 - stop_pct)
                    tp1        = entry_price * 1.15   # +15%
                    tp2        = entry_price * 1.30   # +30%

                    # Kelly-based position size
                    # Using default stats — updated with actual stats after enough trades
                    size_pct = min(
                        self.config.max_position_pct,
                        self.config.kelly_fraction * 0.20   # Conservative default
                    )

                    in_trade = True
                    position = {
                        "entry_price":    entry_price,
                        "stop_loss":      stop_price,
                        "tp1":            tp1,
                        "tp2":            tp2,
                        "size_pct":       size_pct,
                        "remaining_size": size_pct,
                        "entry_bar":      i,
                        "tp1_hit":        False,
                    }

            if capital > peak:
                peak = capital
            equity.append(capital)

        return equity, trades

    def _compute_window_metrics(
        self, equity: List[float], trades: List[Dict],
        window_id: int, start: datetime, end: datetime
    ) -> Dict:
        """Compute performance metrics for a single walk-forward window."""
        if len(equity) < 2:
            return {}

        returns = np.diff(equity) / np.array(equity[:-1])
        total_return = (equity[-1] - equity[0]) / equity[0]
        peak = max(equity)
        max_dd = (peak - min(equity[equity.index(peak):])) / peak if equity else 0

        if not trades:
            return {
                "window":        window_id,
                "start":         str(start.date()),
                "end":           str(end.date()),
                "total_return":  0,
                "win_rate":      0,
                "n_trades":      0,
                "avg_win":       0,
                "avg_loss":      0,
                "profit_factor": 0,
                "sharpe":        0,
                "max_drawdown":  max_dd,
                "end_equity":    equity[-1] if equity else self.config.initial_capital,
            }

        pnls     = [t["pnl"] for t in trades]
        wins     = [p for p in pnls if p > 0]
        losses   = [p for p in pnls if p <= 0]
        win_rate = len(wins) / len(pnls)
        avg_win  = np.mean(wins) if wins else 0
        avg_loss = abs(np.mean(losses)) if losses else 0
        pf       = sum(wins) / abs(sum(losses)) if losses and wins else float('inf')

        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(365) if np.std(returns) > 0 else 0

        return {
            "window":        window_id,
            "start":         str(start.date()),
            "end":           str(end.date()),
            "total_return":  total_return,
            "n_trades":      len(trades),
            "win_rate":      win_rate,
            "avg_win":       avg_win,
            "avg_loss":      avg_loss,
            "profit_factor": pf,
            "sharpe":        sharpe,
            "max_drawdown":  max_dd,
            "end_equity":    equity[-1],
        }

    def _aggregate_results(self, windows: List[Dict], equity: List[float], label: str) -> Dict:
        """Aggregate all walk-forward windows into final performance report."""
        if not windows:
            return {"error": "No windows"}

        total_return   = np.prod([1 + w.get("total_return", 0) for w in windows]) - 1
        tradeable      = [w for w in windows if w.get("n_trades", 0) > 0]
        avg_win_rate   = np.mean([w["win_rate"] for w in tradeable]) if tradeable else 0.0
        avg_sharpe     = np.mean([w.get("sharpe", 0) for w in windows])
        avg_max_dd     = np.mean([w.get("max_drawdown", 0) for w in windows])
        worst_dd       = max([w.get("max_drawdown", 0) for w in windows])
        total_trades   = sum([w.get("n_trades", 0) for w in windows])
        winning_windows = sum(1 for w in windows if w.get("total_return", 0) > 0)
        pf_vals        = [w["profit_factor"] for w in windows
                          if w.get("n_trades", 0) > 0 and 0 < w.get("profit_factor", 0) < 100]
        avg_pf         = np.mean(pf_vals) if pf_vals else 0

        # Deployment recommendation
        deploy_ok = (
            avg_sharpe   >= self.config.min_sharpe    and
            avg_win_rate >= self.config.min_win_rate  and
            worst_dd     <= self.config.max_drawdown
        )

        summary = {
            "label":               label,
            "windows_tested":      len(windows),
            "total_trades":        total_trades,
            "compound_return":     f"{total_return:.2%}",
            "avg_win_rate":        f"{avg_win_rate:.2%}",
            "avg_sharpe":          f"{avg_sharpe:.2f}",
            "avg_profit_factor":   f"{avg_pf:.2f}",
            "avg_max_drawdown":    f"{avg_max_dd:.2%}",
            "worst_window_dd":     f"{worst_dd:.2%}",
            "winning_windows":     f"{winning_windows}/{len(windows)}",
            "deploy_recommended":  "✅ YES" if deploy_ok else "❌ NO — do not go live",
            "per_window":          windows,
        }

        # Print final report
        logger.info(f"\n{'='*60}")
        logger.info(f"WALK-FORWARD BACKTEST COMPLETE: {label}")
        logger.info(f"{'='*60}")
        for k, v in summary.items():
            if k != "per_window":
                logger.info(f"  {k:<30}: {v}")
        logger.info(f"{'='*60}")

        return summary


# ─────────────────────────────────────────────────────────────────────────────
# USAGE EXAMPLE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Walk-Forward Backtester — usage:")
    print("  config = BacktestConfig(maker_fee=0.001, slippage_pct=0.0005)")
    print("  bt = WalkForwardBacktester(config)")
    print("  results = bt.run_walk_forward(df, signal_fn, label='APEX-ML')")
