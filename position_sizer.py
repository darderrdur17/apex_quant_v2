"""
╔══════════════════════════════════════════════════════════════════════╗
║          APEX-ML · MODULE 1 · POSITION SIZER                        ║
║                                                                      ║
║  The #1 reason most traders blow up is position sizing — not bad    ║
║  signals. This module makes it mathematically impossible to lose     ║
║  a catastrophic amount on any single trade or losing streak.        ║
║                                                                      ║
║  Core principle: You cannot go broke if your maximum loss per       ║
║  trade is bounded to 1-2% of portfolio, period.                     ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional
import logging

logger = logging.getLogger("APEX_ML.PositionSizer")


# ─────────────────────────────────────────────────────────────────────────────
# DATA STRUCTURES
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class SizingResult:
    """Full breakdown of how a position size was calculated."""
    symbol:               str
    raw_kelly_pct:        float   # What Kelly formula says (uncapped)
    half_kelly_pct:       float   # Half-Kelly (our starting point)
    regime_adjusted_pct:  float   # After regime multiplier applied
    volatility_adjusted:  float   # After ATR-based vol adjustment
    drawdown_adjusted:    float   # After current drawdown penalty
    confidence_adjusted:  float   # After ML confidence scaling
    final_pct:            float   # Final capped position size
    max_loss_dollars:     float   # Worst case dollar loss at this size
    risk_reward_ratio:    float   # Expected R:R for this trade
    reasoning:            str     # Human-readable explanation


@dataclass
class TradeStats:
    """Rolling trade statistics used for Kelly calculation."""
    win_rate:      float = 0.54   # Conservative default
    avg_win_pct:   float = 0.18   # Average winning trade return
    avg_loss_pct:  float = 0.07   # Average losing trade return (absolute)
    total_trades:  int   = 0
    consecutive_losses: int = 0
    current_drawdown:   float = 0.0  # Current drawdown from peak (0.0 to 1.0)


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS — Tune these after backtesting your actual results
# ─────────────────────────────────────────────────────────────────────────────

# These are conservative defaults. Update from your live trade stats.
DEFAULT_WIN_RATE  = 0.54
DEFAULT_AVG_WIN   = 0.18
DEFAULT_AVG_LOSS  = 0.07

# Hard position limits — these CANNOT be overridden by any signal strength
MAX_SINGLE_POSITION_PCT  = 0.05   # 5% of portfolio max per single position
MAX_PORTFOLIO_HEAT_PCT   = 0.30   # 30% of portfolio in open positions total
MIN_POSITION_PCT         = 0.005  # 0.5% minimum (below this = don't bother)
CASH_RESERVE_PCT         = 0.10   # Always keep 10% as dry powder — non-negotiable

# Kelly fraction — use 0.25 (Quarter-Kelly) for safety
# Full Kelly with estimation error leads to catastrophic drawdowns
# Half-Kelly is the industry standard. Quarter-Kelly is recommended here.
KELLY_FRACTION = 0.25

# Consecutive loss penalty — reduces size after losing streaks
# Because after a losing streak, either the market regime changed
# or the model is degrading. Either way, size DOWN, not up.
CONSEC_LOSS_PENALTY = {
    0: 1.00,   # Normal sizing
    1: 1.00,   # 1 loss in a row — no change
    2: 0.85,   # 2 losses — slight reduction
    3: 0.70,   # 3 losses — notable reduction
    4: 0.55,   # 4 losses — meaningful reduction
    5: 0.40,   # 5 losses — significant reduction
    6: 0.25,   # 6 losses — investigate the model, minimal size
    7: 0.10,   # 7+ losses — something is wrong, near-halt
}

# Drawdown penalty — reduces size as portfolio drawdown deepens
# When you're in a drawdown, risk of ruin is higher. Protect the remaining capital.
DRAWDOWN_PENALTY = {
    (0.00, 0.05):  1.00,  # <5% drawdown — full size
    (0.05, 0.10):  0.80,  # 5-10% drawdown — 20% reduction
    (0.10, 0.15):  0.60,  # 10-15% drawdown — 40% reduction
    (0.15, 0.20):  0.40,  # 15-20% drawdown — 60% reduction
    (0.20, 1.00):  0.00,  # >20% drawdown — STOP TRADING. Mandatory review.
}

# Regime multipliers — size down in unfavorable regimes
# Even a good signal in a bad regime has lower expected value
REGIME_SIZE_MULTIPLIER = {
    "BULL":     1.00,  # Full size — tailwind behind all trades
    "SIDEWAYS": 0.60,  # Reduce — trends fail more often in ranges
    "BEAR":     0.30,  # Minimal — only highest-conviction setups
    "CRISIS":   0.00,  # ZERO — no new positions during crisis
}

# Volatility adjustment — normalize position size to target a fixed dollar risk
# High-volatility assets need SMALLER position sizes to maintain the same dollar risk
# This is the "volatility targeting" approach used by all institutional desks
VOLATILITY_TARGET_PCT = 0.015   # Target 1.5% daily portfolio volatility per position
VOLATILITY_LOOKBACK   = 20      # 20-period ATR for volatility estimate


# ─────────────────────────────────────────────────────────────────────────────
# CORE POSITION SIZER CLASS
# ─────────────────────────────────────────────────────────────────────────────

class PositionSizer:
    """
    Multi-layer position sizing system.

    Sizing pipeline (applied in this exact order):
    ─────────────────────────────────────────────
    1. Raw Kelly Criterion          → theoretical optimal fraction
    2. Kelly Fraction (0.25×)       → safety reduction for estimation error
    3. Regime Multiplier            → reduce in unfavorable market conditions
    4. Volatility Normalization     → normalize to target dollar risk
    5. Drawdown Adaptive Penalty    → reduce when currently in drawdown
    6. Consecutive Loss Penalty     → reduce after losing streaks
    7. ML Confidence Scaling        → scale by model prediction confidence
    8. Hard Caps                    → absolute max/min enforcement
    ─────────────────────────────────────────────
    """

    def __init__(self, portfolio_value: float, stats: Optional[TradeStats] = None):
        self.portfolio_value = portfolio_value
        self.stats = stats or TradeStats()
        self._peak_value = portfolio_value

    def update_portfolio_value(self, new_value: float):
        """Call this after every trade to keep drawdown calculations current."""
        self.portfolio_value = new_value
        if new_value > self._peak_value:
            self._peak_value = new_value
        self.stats.current_drawdown = max(
            0.0,
            (self._peak_value - new_value) / self._peak_value
        )

    def update_trade_result(self, won: bool, pnl_pct: float):
        """Call after every trade closes to update rolling statistics."""
        self.stats.total_trades += 1

        if won:
            self.stats.consecutive_losses = 0
            # Update rolling win rate and avg win using exponential moving average
            alpha = min(0.1, 2 / (self.stats.total_trades + 1))
            self.stats.win_rate   = (1 - alpha) * self.stats.win_rate + alpha * 1.0
            self.stats.avg_win_pct = (1 - alpha) * self.stats.avg_win_pct + alpha * abs(pnl_pct)
        else:
            self.stats.consecutive_losses += 1
            alpha = min(0.1, 2 / (self.stats.total_trades + 1))
            self.stats.win_rate    = (1 - alpha) * self.stats.win_rate + alpha * 0.0
            self.stats.avg_loss_pct = (1 - alpha) * self.stats.avg_loss_pct + alpha * abs(pnl_pct)

        logger.debug(
            f"Stats updated: win_rate={self.stats.win_rate:.3f}, "
            f"consec_losses={self.stats.consecutive_losses}, "
            f"drawdown={self.stats.current_drawdown:.2%}"
        )

    def calculate(
        self,
        symbol:           str,
        regime:           str,           # "BULL", "BEAR", "SIDEWAYS", "CRISIS"
        ml_confidence:    float,         # 0.0 to 1.0 from the ML ensemble
        atr:              float,         # Current ATR value from price data
        current_price:    float,         # Current asset price
        stop_loss_price:  float,         # Where stop loss is set
        open_positions_value: float = 0.0,  # Total value of existing open positions
    ) -> SizingResult:
        """
        Calculate the final position size fraction of portfolio.

        Returns SizingResult with full breakdown of every sizing decision.
        This transparency is intentional — you should understand exactly
        why each trade is the size it is.
        """

        # ── HARD GATE: Crisis / Drawdown Stop ─────────────────────────────────
        if regime == "CRISIS":
            return self._zero_size(symbol, "CRISIS regime — zero new positions")

        if self.stats.current_drawdown >= 0.20:
            return self._zero_size(
                symbol,
                f"Portfolio drawdown {self.stats.current_drawdown:.1%} >= 20% max — "
                f"halt trading, review system"
            )

        # ── HARD GATE: Portfolio Heat ──────────────────────────────────────────
        available_capital = self.portfolio_value - open_positions_value
        cash_reserve      = self.portfolio_value * CASH_RESERVE_PCT
        deployable        = available_capital - cash_reserve

        if deployable <= 0:
            return self._zero_size(symbol, "Insufficient deployable capital (cash reserve protecting)")

        heat = open_positions_value / self.portfolio_value
        if heat >= MAX_PORTFOLIO_HEAT_PCT:
            return self._zero_size(
                symbol,
                f"Portfolio heat {heat:.1%} at max {MAX_PORTFOLIO_HEAT_PCT:.0%} — wait for existing positions to close"
            )

        # ── STEP 1: Raw Kelly Criterion ────────────────────────────────────────
        # Kelly formula: f* = (b*p - q) / b
        # b = avg_win / avg_loss  (reward/risk ratio)
        # p = win probability
        # q = loss probability (1 - p)
        p = self.stats.win_rate
        q = 1.0 - p
        b = self.stats.avg_win_pct / max(self.stats.avg_loss_pct, 0.001)

        raw_kelly = (b * p - q) / b
        raw_kelly = max(0.0, raw_kelly)   # Kelly cannot be negative (means no edge)

        if raw_kelly == 0.0:
            return self._zero_size(symbol, "Kelly formula indicates no edge — stats may need more data")

        # ── STEP 2: Apply Kelly Fraction ───────────────────────────────────────
        half_kelly = raw_kelly * KELLY_FRACTION

        # ── STEP 3: Regime Multiplier ──────────────────────────────────────────
        regime_mult    = REGIME_SIZE_MULTIPLIER.get(regime, 0.5)
        regime_adjusted = half_kelly * regime_mult

        # ── STEP 4: Volatility Normalization ──────────────────────────────────
        # We want each position to contribute the same dollar volatility risk
        # to the portfolio, regardless of which asset we're trading.
        # Formula: size = target_vol_pct / (atr_pct)
        # where atr_pct = atr / current_price (normalized volatility measure)
        atr_pct = atr / current_price if current_price > 0 else 0.02
        vol_size = VOLATILITY_TARGET_PCT / max(atr_pct, 0.001)
        vol_size = min(vol_size, 0.10)   # Cap at 10% raw before further penalties

        # Blend Kelly and volatility targeting (50/50 blend)
        # Pure Kelly ignores current volatility; pure vol-target ignores edge
        # The blend captures both
        vol_adjusted = (regime_adjusted * 0.5) + (vol_size * 0.5)

        # ── STEP 5: Drawdown Adaptive Penalty ─────────────────────────────────
        drawdown_mult = self._get_drawdown_multiplier(self.stats.current_drawdown)
        drawdown_adjusted = vol_adjusted * drawdown_mult

        # ── STEP 6: Consecutive Loss Penalty ──────────────────────────────────
        consec = min(self.stats.consecutive_losses, 7)
        loss_penalty  = CONSEC_LOSS_PENALTY.get(consec, 0.10)
        after_loss_adj = drawdown_adjusted * loss_penalty

        # ── STEP 7: ML Confidence Scaling ─────────────────────────────────────
        # ML probability of 0.5 = coin flip = no edge = minimum size
        # ML probability of 0.9 = high confidence = scale toward full size
        # Linear scaling from 0.5 (min) to 1.0 (max confidence)
        confidence_baseline = 0.50   # Below this, no trade
        confidence_range    = 1.0 - confidence_baseline
        confidence_scale = (ml_confidence - confidence_baseline) / confidence_range
        confidence_scale = max(0.0, min(1.0, confidence_scale))

        # Scale between 40% of size (at threshold confidence) and 100% (max confidence)
        min_confidence_multiplier = 0.40
        confidence_multiplier = min_confidence_multiplier + (
            (1.0 - min_confidence_multiplier) * confidence_scale
        )
        confidence_adjusted = after_loss_adj * confidence_multiplier

        # ── STEP 8: Stop-Loss Based Risk Check ────────────────────────────────
        # Verify the stop distance doesn't imply losing more than 2% of portfolio
        stop_distance_pct = abs(current_price - stop_loss_price) / current_price
        if stop_distance_pct > 0:
            # Max 2% portfolio risk = position_size × stop_distance
            max_risk_pct   = 0.02
            size_from_stop = max_risk_pct / stop_distance_pct
            confidence_adjusted = min(confidence_adjusted, size_from_stop)

        # ── STEP 9: Hard Caps ─────────────────────────────────────────────────
        final_pct = min(confidence_adjusted, MAX_SINGLE_POSITION_PCT)
        final_pct = max(final_pct, 0.0)

        # Final check: don't take a position if it's too small to be meaningful
        if final_pct < MIN_POSITION_PCT:
            return self._zero_size(
                symbol,
                f"Final size {final_pct:.3%} below minimum threshold {MIN_POSITION_PCT:.3%}"
            )

        # ── COMPUTE EXPECTED METRICS ───────────────────────────────────────────
        position_dollars = self.portfolio_value * final_pct
        max_loss_dollars = position_dollars * stop_distance_pct
        rr_ratio = self.stats.avg_win_pct / max(self.stats.avg_loss_pct, 0.001)

        reasoning = (
            f"Kelly({raw_kelly:.3f}) "
            f"→ ×{KELLY_FRACTION}({half_kelly:.3f}) "
            f"→ regime_{regime}×{regime_mult}({regime_adjusted:.3f}) "
            f"→ vol_blend({vol_adjusted:.3f}) "
            f"→ dd×{drawdown_mult:.2f}({drawdown_adjusted:.3f}) "
            f"→ loss_streak×{loss_penalty:.2f}({after_loss_adj:.3f}) "
            f"→ confidence×{confidence_multiplier:.2f}({confidence_adjusted:.3f}) "
            f"→ FINAL={final_pct:.3%} "
            f"(${position_dollars:.2f}, max_loss=${max_loss_dollars:.2f})"
        )

        logger.info(f"[{symbol}] {reasoning}")

        return SizingResult(
            symbol               = symbol,
            raw_kelly_pct        = raw_kelly,
            half_kelly_pct       = half_kelly,
            regime_adjusted_pct  = regime_adjusted,
            volatility_adjusted  = vol_adjusted,
            drawdown_adjusted    = drawdown_adjusted,
            confidence_adjusted  = confidence_adjusted,
            final_pct            = final_pct,
            max_loss_dollars     = max_loss_dollars,
            risk_reward_ratio    = rr_ratio,
            reasoning            = reasoning,
        )

    def _get_drawdown_multiplier(self, current_drawdown: float) -> float:
        """Look up the drawdown penalty multiplier for the current drawdown level."""
        for (low, high), mult in DRAWDOWN_PENALTY.items():
            if low <= current_drawdown < high:
                return mult
        return 0.0

    def _zero_size(self, symbol: str, reason: str) -> SizingResult:
        """Return a zero-size result with explanation."""
        logger.warning(f"[{symbol}] ZERO SIZE: {reason}")
        return SizingResult(
            symbol=symbol, raw_kelly_pct=0, half_kelly_pct=0,
            regime_adjusted_pct=0, volatility_adjusted=0,
            drawdown_adjusted=0, confidence_adjusted=0,
            final_pct=0, max_loss_dollars=0, risk_reward_ratio=0,
            reasoning=f"ZERO: {reason}"
        )

    def max_additional_capital(self, open_positions_value: float) -> float:
        """
        Returns the maximum additional capital that can be deployed
        right now given current portfolio heat and cash reserve rules.
        """
        available = self.portfolio_value - open_positions_value
        cash_reserve = self.portfolio_value * CASH_RESERVE_PCT
        max_deployable = self.portfolio_value * MAX_PORTFOLIO_HEAT_PCT
        already_deployed = open_positions_value

        return max(0.0, min(available - cash_reserve, max_deployable - already_deployed))

    def get_stats_summary(self) -> dict:
        """Human-readable summary of current trade statistics."""
        return {
            "win_rate":            f"{self.stats.win_rate:.2%}",
            "avg_win":             f"{self.stats.avg_win_pct:.2%}",
            "avg_loss":            f"{self.stats.avg_loss_pct:.2%}",
            "reward_risk_ratio":   f"{self.stats.avg_win_pct / max(self.stats.avg_loss_pct, 0.001):.2f}",
            "expected_value":      f"{self.stats.win_rate * self.stats.avg_win_pct - (1 - self.stats.win_rate) * self.stats.avg_loss_pct:.4f}",
            "total_trades":        self.stats.total_trades,
            "consecutive_losses":  self.stats.consecutive_losses,
            "current_drawdown":    f"{self.stats.current_drawdown:.2%}",
            "portfolio_value":     f"${self.portfolio_value:,.2f}",
        }


# ─────────────────────────────────────────────────────────────────────────────
# RISK OF RUIN CALCULATOR
# ─────────────────────────────────────────────────────────────────────────────

class RiskOfRuinCalculator:
    """
    Calculates the probability of hitting a ruin threshold given
    current trading statistics and position sizing.

    Used to audit whether the system is in safe operating territory.
    A professional system should have risk of ruin < 1%.
    """

    @staticmethod
    def calculate(
        win_rate:       float,
        avg_win_pct:    float,
        avg_loss_pct:   float,
        position_size:  float,    # as fraction of portfolio
        ruin_threshold: float = 0.50,  # define "ruin" as losing 50% of portfolio
        n_simulations:  int   = 10000,
        n_trades:       int   = 500,
    ) -> dict:
        """
        Monte Carlo simulation of risk of ruin.
        Runs n_simulations of n_trades to estimate probability of hitting ruin_threshold.

        Returns dict with risk metrics.
        """
        ruin_count = 0
        final_values = []

        for _ in range(n_simulations):
            equity = 1.0   # Start at 1.0 (100%)
            peak   = 1.0
            ruined = False

            for _ in range(n_trades):
                if equity <= (1 - ruin_threshold):
                    ruined = True
                    break

                # Simulate trade outcome
                if np.random.random() < win_rate:
                    equity *= (1 + avg_win_pct * position_size / avg_win_pct)
                    # Simplified: apply win as dollar fraction of position size
                    equity += equity * position_size * avg_win_pct
                else:
                    equity -= equity * position_size * avg_loss_pct

                equity = max(equity, 0.0)
                peak   = max(peak, equity)

            if ruined:
                ruin_count += 1
            final_values.append(equity)

        final_values = np.array(final_values)
        risk_of_ruin_pct = ruin_count / n_simulations

        return {
            "risk_of_ruin":          f"{risk_of_ruin_pct:.2%}",
            "median_final_equity":   f"{np.median(final_values):.2f}x",
            "5th_percentile_equity": f"{np.percentile(final_values, 5):.2f}x",
            "95th_percentile_equity":f"{np.percentile(final_values, 95):.2f}x",
            "probability_profitable":f"{(final_values > 1.0).mean():.2%}",
            "safe_to_trade":         "YES" if risk_of_ruin_pct < 0.01 else "NO — REDUCE SIZE",
        }


# ─────────────────────────────────────────────────────────────────────────────
# USAGE EXAMPLE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    # Initialize with $10,000 portfolio
    sizer = PositionSizer(portfolio_value=10_000)

    # Example trade signal
    result = sizer.calculate(
        symbol          = "BTCUSDT",
        regime          = "BULL",
        ml_confidence   = 0.68,         # 68% model probability
        atr             = 1800,          # ATR in dollars (e.g. $1800 for BTC)
        current_price   = 65000,         # BTC at $65k
        stop_loss_price = 61500,         # Stop at $61,500
        open_positions_value = 1500,     # Already have $1,500 deployed
    )

    print("\n" + "="*60)
    print("POSITION SIZING RESULT")
    print("="*60)
    print(f"  Symbol:         {result.symbol}")
    print(f"  Final Size:     {result.final_pct:.2%} of portfolio")
    print(f"  Dollar Amount:  ${10000 * result.final_pct:.2f}")
    print(f"  Max Loss:       ${result.max_loss_dollars:.2f}")
    print(f"  R:R Ratio:      {result.risk_reward_ratio:.2f}")
    print(f"  Reasoning:      {result.reasoning}")
    print()

    # Check stats
    print(sizer.get_stats_summary())

    # Risk of ruin check
    ror = RiskOfRuinCalculator.calculate(
        win_rate=0.54, avg_win_pct=0.18, avg_loss_pct=0.07,
        position_size=result.final_pct
    )
    print("\nRisk of Ruin Analysis (500 trades simulation):")
    for k, v in ror.items():
        print(f"  {k}: {v}")
