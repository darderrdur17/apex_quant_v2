"""
╔══════════════════════════════════════════════════════════════════════╗
║          APEX-ML · MODULE 2 · REGIME DETECTOR                       ║
║                                                                      ║
║  Regime detection is the most important filter in the system.       ║
║  A correct signal in the wrong regime is still a losing trade.      ║
║                                                                      ║
║  This module detects 4 market regimes across 5 independent         ║
║  signal dimensions and returns a regime WITH confidence score.      ║
║  Low confidence = reduce position size regardless of signal.        ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional, Tuple
from enum import Enum
import logging

logger = logging.getLogger("APEX_ML.RegimeDetector")


# ─────────────────────────────────────────────────────────────────────────────
# REGIME ENUM
# ─────────────────────────────────────────────────────────────────────────────

class Regime(Enum):
    BULL     = "BULL"      # Sustained uptrend, momentum positive, risk-on
    BEAR     = "BEAR"      # Sustained downtrend, momentum negative, risk-off
    SIDEWAYS = "SIDEWAYS"  # Range-bound, no trend, chop
    CRISIS   = "CRISIS"    # Extreme volatility spike, correlation breaks, black swan

    @property
    def is_tradeable(self) -> bool:
        return self != Regime.CRISIS

    @property
    def position_size_multiplier(self) -> float:
        return {
            Regime.BULL:     1.00,
            Regime.SIDEWAYS: 0.60,
            Regime.BEAR:     0.30,
            Regime.CRISIS:   0.00,
        }[self]

    @property
    def allowed_strategies(self) -> list:
        return {
            Regime.BULL:     ["trend_follow", "breakout", "momentum"],
            Regime.SIDEWAYS: ["mean_reversion", "range_trade"],
            Regime.BEAR:     ["dca_only", "short_term_bounce_only"],
            Regime.CRISIS:   [],
        }[self]


@dataclass
class RegimeResult:
    """Full regime assessment with confidence and breakdown by dimension."""
    regime:            Regime
    confidence:        float        # 0.0 to 1.0 — how clear the regime is
    bull_score:        float        # -1.0 to 1.0
    bear_score:        float        # -1.0 to 1.0
    crisis_score:      float        # 0.0 to 1.0 (higher = more crisis-like)
    dimension_scores:  dict         # Breakdown by each signal dimension
    reasoning:         str
    transition_risk:   float        # 0.0 to 1.0 — how likely regime is changing soon


# ─────────────────────────────────────────────────────────────────────────────
# REGIME DETECTOR
# ─────────────────────────────────────────────────────────────────────────────

class RegimeDetector:
    """
    Detects market regime using 5 independent signal dimensions:

    Dimension 1 — TREND STRUCTURE
        Uses EMA stack (20/50/200) alignment, ADX strength, and
        price relative to key moving averages. The most reliable
        long-term regime indicator.

    Dimension 2 — MOMENTUM QUALITY
        RSI levels and trajectory, MACD histogram, rate of change.
        Distinguishes between "trending" and "grinding" markets.

    Dimension 3 — VOLATILITY REGIME
        Bollinger Band width, ATR z-score, historical volatility ratio.
        Rising volatility = regime stress. Spike = crisis alert.

    Dimension 4 — VOLUME CONVICTION
        OBV trend, volume surge vs. average, buy/sell ratio.
        Volume confirms or denies price movement. The hardest to fake.

    Dimension 5 — MARKET STRUCTURE
        Higher highs/higher lows count, support/resistance holds,
        and the critical VIX equivalent (for crypto: funding rate extremes).

    Each dimension produces a score from -1.0 (max bearish) to +1.0 (max bullish).
    The final regime is determined by the weighted average, with crisis checks
    running as hard veto overrides.
    """

    # Dimension weights — how much each dimension contributes to the final regime
    # Tuned from backtesting. Trend structure is most reliable long-term.
    DIMENSION_WEIGHTS = {
        "trend_structure":   0.35,
        "momentum_quality":  0.25,
        "volatility_regime": 0.15,
        "volume_conviction": 0.15,
        "market_structure":  0.10,
    }

    # Regime thresholds — composite score needed to declare each regime
    BULL_THRESHOLD     =  0.35   # Score > 0.35 and not crisis = BULL
    BEAR_THRESHOLD     = -0.35   # Score < -0.35 = BEAR
    CRISIS_THRESHOLD   =  0.70   # Crisis dimension score > 0.7 = CRISIS regardless

    def detect(self, df: pd.DataFrame, funding_rate: float = 0.0) -> RegimeResult:
        """
        Main entry point. Pass in OHLCV dataframe with computed indicators.
        Optionally pass in current funding rate for enhanced crisis detection.

        Returns RegimeResult with regime, confidence, and full breakdown.
        """
        if len(df) < 200:
            return self._insufficient_data_result()

        # ── DIMENSION 1: TREND STRUCTURE ──────────────────────────────────────
        trend_score = self._score_trend_structure(df)

        # ── DIMENSION 2: MOMENTUM QUALITY ─────────────────────────────────────
        momentum_score = self._score_momentum_quality(df)

        # ── DIMENSION 3: VOLATILITY REGIME ────────────────────────────────────
        vol_score, crisis_score = self._score_volatility_regime(df)

        # ── DIMENSION 4: VOLUME CONVICTION ────────────────────────────────────
        volume_score = self._score_volume_conviction(df)

        # ── DIMENSION 5: MARKET STRUCTURE ─────────────────────────────────────
        structure_score = self._score_market_structure(df)

        # ── FUNDING RATE OVERLAY (crypto-specific) ────────────────────────────
        funding_penalty = self._score_funding_rate(funding_rate)

        # ── COMPOSITE SCORE ────────────────────────────────────────────────────
        dimension_scores = {
            "trend_structure":   trend_score,
            "momentum_quality":  momentum_score,
            "volatility_regime": vol_score,
            "volume_conviction": volume_score,
            "market_structure":  structure_score,
        }

        composite = sum(
            dimension_scores[dim] * weight
            for dim, weight in self.DIMENSION_WEIGHTS.items()
        )

        # Apply funding rate penalty (reduces composite in over-leveraged markets)
        composite += funding_penalty

        composite = max(-1.0, min(1.0, composite))

        # ── CRISIS HARD VETO ───────────────────────────────────────────────────
        if crisis_score >= self.CRISIS_THRESHOLD:
            return RegimeResult(
                regime          = Regime.CRISIS,
                confidence      = crisis_score,
                bull_score      = max(composite, 0),
                bear_score      = min(composite, 0),
                crisis_score    = crisis_score,
                dimension_scores= dimension_scores,
                reasoning       = f"CRISIS VETO: volatility spike score={crisis_score:.2f}",
                transition_risk = 1.0,
            )

        # ── REGIME CLASSIFICATION ──────────────────────────────────────────────
        if composite >= self.BULL_THRESHOLD:
            regime = Regime.BULL
        elif composite <= self.BEAR_THRESHOLD:
            regime = Regime.BEAR
        else:
            regime = Regime.SIDEWAYS

        # ── CONFIDENCE SCORE ───────────────────────────────────────────────────
        # Confidence = how far from the thresholds we are
        # High confidence = deep into bull/bear territory
        # Low confidence = near the sideways zone boundaries
        if regime == Regime.BULL:
            confidence = min(1.0, (composite - self.BULL_THRESHOLD) / (1.0 - self.BULL_THRESHOLD))
        elif regime == Regime.BEAR:
            confidence = min(1.0, (self.BEAR_THRESHOLD - composite) / (1.0 + self.BEAR_THRESHOLD))
        else:
            # Sideways: confidence = how "range-bound" the market is
            distance_from_edges = min(
                abs(composite - self.BULL_THRESHOLD),
                abs(composite - self.BEAR_THRESHOLD)
            )
            confidence = max(0.1, distance_from_edges / 0.35)
            confidence = min(1.0, confidence)

        # ── TRANSITION RISK ────────────────────────────────────────────────────
        # Detect if regime might be changing soon
        # Use 5-bar change in composite score as a proxy
        transition_risk = self._compute_transition_risk(df, composite)

        reasoning = (
            f"Regime: {regime.value} (conf={confidence:.2f}) | "
            f"composite={composite:.3f} | "
            f"trend={trend_score:.2f}, "
            f"momentum={momentum_score:.2f}, "
            f"vol={vol_score:.2f}, "
            f"volume={volume_score:.2f}, "
            f"structure={structure_score:.2f}"
        )

        logger.info(reasoning)

        return RegimeResult(
            regime           = regime,
            confidence       = confidence,
            bull_score       = max(composite, 0),
            bear_score       = abs(min(composite, 0)),
            crisis_score     = crisis_score,
            dimension_scores = dimension_scores,
            reasoning        = reasoning,
            transition_risk  = transition_risk,
        )

    # ── DIMENSION SCORING METHODS ─────────────────────────────────────────────

    def _score_trend_structure(self, df: pd.DataFrame) -> float:
        """
        Scores the quality of the current trend based on EMA alignment.
        Score range: -1.0 (bearish stack) to +1.0 (bullish stack)
        """
        latest = df.iloc[-1]
        score  = 0.0

        # EMA stack alignment (most reliable trend filter)
        # A clean bull stack: price > EMA20 > EMA50 > EMA200
        ema20  = latest.get("ema_20",  latest["close"])
        ema50  = latest.get("ema_50",  latest["close"])
        ema200 = latest.get("ema_200", latest["close"])
        price  = latest["close"]

        # Each alignment adds 0.25 points
        if price  > ema20:   score += 0.20
        else:                score -= 0.20
        if price  > ema50:   score += 0.20
        else:                score -= 0.20
        if price  > ema200:  score += 0.25
        else:                score -= 0.25   # EMA200 is the most important
        if ema50  > ema200:  score += 0.20   # Golden cross
        else:                score -= 0.20   # Death cross
        if ema20  > ema50:   score += 0.15
        else:                score -= 0.15

        # ADX confirmation — only add if trend is strong (ADX > 25)
        adx = latest.get("adx", 20)
        if adx > 35:
            score *= 1.20  # Strong trend — amplify score
        elif adx > 25:
            score *= 1.10  # Confirmed trend
        elif adx < 15:
            score *= 0.70  # Weak/no trend — reduce confidence

        return max(-1.0, min(1.0, score))

    def _score_momentum_quality(self, df: pd.DataFrame) -> float:
        """
        Scores momentum health — distinguishes between powerful trends
        and weak, choppy price action.
        Score range: -1.0 to +1.0
        """
        latest = df.iloc[-1]
        score  = 0.0

        # RSI regime
        rsi = latest.get("rsi_14", 50)
        if 50 < rsi < 70:   score += 0.30   # Healthy bull momentum
        elif 30 < rsi <= 40: score += 0.20   # Oversold recovery — opportunity
        elif rsi > 75:       score -= 0.20   # Overbought — caution
        elif rsi < 30:       score -= 0.10   # Extreme oversold (can be opportunity)
        elif rsi < 45:       score -= 0.30   # Bearish momentum zone

        # MACD alignment
        macd      = latest.get("macd", 0)
        macd_sig  = latest.get("macd_signal", 0)
        macd_hist = latest.get("macd_hist", 0)
        if macd > macd_sig and macd > 0:   score += 0.25
        elif macd < macd_sig and macd < 0: score -= 0.25
        elif macd > macd_sig:              score += 0.10

        # MACD histogram trend (2nd derivative — early warning)
        hist_change = df["macd_hist"].diff(3).iloc[-1] if "macd_hist" in df.columns else 0
        if hist_change > 0:  score += 0.15
        else:                score -= 0.10

        # Rate of change (5-period)
        roc5 = latest.get("roc_5", 0)
        if roc5 > 0.02:    score += 0.15
        elif roc5 < -0.02: score -= 0.15
        elif roc5 < -0.05: score -= 0.25

        # RSI divergence bonus (high value signal)
        if latest.get("rsi_bull_div", 0) == 1:
            score += 0.25   # Bullish divergence is one of the best signals
        if latest.get("rsi_bear_div", 0) == 1:
            score -= 0.25

        return max(-1.0, min(1.0, score))

    def _score_volatility_regime(self, df: pd.DataFrame) -> Tuple[float, float]:
        """
        Scores volatility conditions.
        Returns: (regime_score [-1 to 1], crisis_score [0 to 1])

        crisis_score > 0.7 triggers the CRISIS veto regardless of other signals.
        """
        latest = df.iloc[-1]
        regime_score = 0.0
        crisis_score = 0.0

        # Bollinger Band width z-score
        # Narrow bands = low vol = good for trend entries
        # Extremely wide bands = high vol = dangerous
        bb_width_zs = latest.get("bb_width_zs", 0)
        if bb_width_zs < -0.5:      regime_score += 0.20   # Vol compression — breakout potential
        elif bb_width_zs < 0:       regime_score += 0.10
        elif bb_width_zs > 2.0:     regime_score -= 0.30   # Extreme vol expansion
        elif bb_width_zs > 1.0:     regime_score -= 0.15

        # ATR % normalized (volatility relative to price)
        atr_pct = latest.get("atr_pct", 0.02)
        atr_hist_avg = df["atr_pct"].rolling(60).mean().iloc[-1] if "atr_pct" in df.columns else 0.02
        atr_ratio = atr_pct / max(atr_hist_avg, 0.001)

        if atr_ratio < 0.8:    regime_score += 0.15   # Calm market
        elif atr_ratio > 2.0:  regime_score -= 0.25   # Volatility spike — caution
        elif atr_ratio > 3.0:  regime_score -= 0.40   # Extreme spike

        # Historical volatility ratio (7d vs 30d)
        hv_ratio = latest.get("vol_regime", 1.0)
        if hv_ratio > 2.5:
            # 7-day vol is 2.5× the 30-day average — potential crisis
            crisis_score += 0.40
        elif hv_ratio > 1.8:
            crisis_score += 0.20
            regime_score -= 0.20

        # Sudden price drop check (crash detector)
        if len(df) >= 5:
            price_5d_change = df["close"].pct_change(5).iloc[-1]
            if price_5d_change < -0.25:  # -25% in 5 periods = crash
                crisis_score += 0.40
                regime_score -= 0.40
            elif price_5d_change < -0.15:
                crisis_score += 0.20
                regime_score -= 0.25

        # Consecutive down bars (momentum of decline)
        if len(df) >= 5:
            down_bars = sum(1 for i in range(-5, 0) if df["close"].iloc[i] < df["close"].iloc[i-1])
            if down_bars >= 4:
                regime_score -= 0.15
                if down_bars == 5:
                    crisis_score += 0.15

        return max(-1.0, min(1.0, regime_score)), min(1.0, crisis_score)

    def _score_volume_conviction(self, df: pd.DataFrame) -> float:
        """
        Scores whether volume confirms the current price trend.
        Volume is the hardest thing to fake — it reveals institutional intent.
        Score range: -1.0 to +1.0
        """
        latest = df.iloc[-1]
        score  = 0.0

        # OBV trend (accumulation vs. distribution)
        obv_trend = latest.get("obv_trend", 0)
        if obv_trend == 1:  score += 0.30
        else:               score -= 0.30

        # Volume ratio (current vs. 10-period average)
        vol_ratio = latest.get("vol_ratio_10", 1.0)
        bullish   = latest.get("bullish_candle", 0)

        # High volume + bullish candle = institutional buying
        if vol_ratio > 1.5 and bullish == 1:
            score += 0.35
        # High volume + bearish candle = institutional selling
        elif vol_ratio > 1.5 and bullish == 0:
            score -= 0.35
        # Low volume + price move = suspect move (likely to reverse)
        elif vol_ratio < 0.6:
            score -= 0.10   # Low conviction in any direction

        # Buy/sell pressure (from Binance taker data)
        buy_pressure = latest.get("buy_pressure", 0.5)
        if buy_pressure > 0.60:  score += 0.20   # 60%+ buys = bullish pressure
        elif buy_pressure < 0.40: score -= 0.20   # 60%+ sells = bearish pressure

        # OBV divergence with price (advanced signal)
        if len(df) >= 20 and "obv" in df.columns:
            price_20d_change = df["close"].pct_change(20).iloc[-1]
            obv_20d_change   = df["obv"].pct_change(20).iloc[-1]
            # Positive divergence: price down, OBV up = accumulation
            if price_20d_change < -0.05 and obv_20d_change > 0.05:
                score += 0.25
            # Negative divergence: price up, OBV down = distribution
            elif price_20d_change > 0.05 and obv_20d_change < -0.05:
                score -= 0.25

        return max(-1.0, min(1.0, score))

    def _score_market_structure(self, df: pd.DataFrame) -> float:
        """
        Scores price structure: higher highs/lows, support holds,
        Fibonacci proximity, and Ichimoku cloud position.
        Score range: -1.0 to +1.0
        """
        latest = df.iloc[-1]
        score  = 0.0

        # Higher high / higher low score (0-10 scale from feature engineering)
        hh_hl = latest.get("hh_hl_score", 5)
        score += (hh_hl - 5) / 5 * 0.30   # Centered at 5, range -0.30 to +0.30

        # Above VWAP (institutional reference price)
        if latest.get("above_vwap", 0) == 1:  score += 0.25
        else:                                  score -= 0.25

        # Ichimoku cloud (long-term trend filter)
        if latest.get("above_cloud", 0) == 1:  score += 0.20
        else:                                   score -= 0.20

        # Ichimoku cloud color (future cloud)
        if latest.get("cloud_bullish", 0) == 1:  score += 0.10
        else:                                     score -= 0.10

        # Fibonacci support proximity (high-quality entry zone)
        if latest.get("near_fib_support", 0) == 1:
            score += 0.15   # Price at golden ratio support = good risk/reward

        return max(-1.0, min(1.0, score))

    def _score_funding_rate(self, funding_rate: float) -> float:
        """
        Funding rate overlay (crypto perpetuals).
        Extreme positive funding = over-leveraged longs = crash risk
        Extreme negative funding = over-leveraged shorts = squeeze risk
        Returns a score adjustment to add to composite.
        """
        if funding_rate == 0.0:
            return 0.0

        # Typical neutral funding: 0.01% per 8h
        # High funding (longs pay): > 0.05% per 8h = crowded long
        # Very high funding: > 0.10% per 8h = danger zone

        if funding_rate > 0.10:
            return -0.20   # Extreme crowded longs — fade
        elif funding_rate > 0.05:
            return -0.10   # High longs — caution
        elif funding_rate < -0.05:
            return +0.10   # Crowded shorts — squeeze potential
        elif funding_rate < -0.10:
            return +0.15   # Extreme shorts — strong squeeze signal
        else:
            return 0.0

    def _compute_transition_risk(self, df: pd.DataFrame, current_composite: float) -> float:
        """
        Estimates the probability that the current regime will change soon.
        Based on: rate of change of composite indicators over last 5 bars.
        """
        if len(df) < 10:
            return 0.5

        # Use RSI and MACD momentum as proxy for regime momentum
        rsi_change = 0.0
        if "rsi_14" in df.columns:
            rsi_change = abs(df["rsi_14"].iloc[-1] - df["rsi_14"].iloc[-5]) / 100.0

        # High RSI volatility = regime might be transitioning
        transition_risk = min(1.0, rsi_change * 3.0)

        # If near threshold values, transition risk is higher
        if abs(current_composite) < 0.50:   # Near regime boundary
            transition_risk = min(1.0, transition_risk + 0.30)

        return transition_risk

    def _insufficient_data_result(self) -> RegimeResult:
        return RegimeResult(
            regime=Regime.SIDEWAYS, confidence=0.1,
            bull_score=0, bear_score=0, crisis_score=0,
            dimension_scores={}, reasoning="INSUFFICIENT DATA",
            transition_risk=1.0
        )


# ─────────────────────────────────────────────────────────────────────────────
# REGIME TRANSITION MONITOR
# ─────────────────────────────────────────────────────────────────────────────

class RegimeTransitionMonitor:
    """
    Tracks regime history and detects regime change events.
    Regime changes are high-value signals — they require immediate
    position adjustment and often model retraining.
    """

    def __init__(self, confirmation_bars: int = 3):
        self.history:           list = []
        self.confirmation_bars: int  = confirmation_bars
        self._pending_regime:   Optional[Regime] = None
        self._pending_count:    int = 0

    def update(self, new_result: RegimeResult) -> Optional[str]:
        """
        Update with latest regime detection result.
        Returns an event string if a regime change is confirmed, else None.

        Requires confirmation_bars consecutive bars showing the new regime
        before announcing a change. This prevents whipsaws on noisy bars.
        """
        self.history.append(new_result)
        if len(self.history) > 100:
            self.history = self.history[-100:]

        if len(self.history) < 2:
            return None

        current = new_result.regime
        previous = self.history[-2].regime if len(self.history) >= 2 else current

        # Confirmation logic
        if current != previous:
            if self._pending_regime == current:
                self._pending_count += 1
            else:
                self._pending_regime = current
                self._pending_count = 1
        else:
            self._pending_regime = None
            self._pending_count  = 0

        if self._pending_count >= self.confirmation_bars:
            self._pending_count  = 0
            self._pending_regime = None
            event = (
                f"REGIME CHANGE: {previous.value} → {current.value} "
                f"(confidence={new_result.confidence:.2f})"
            )
            logger.warning(f"🔔 {event}")
            return event

        return None

    def get_dominant_regime(self, lookback: int = 10) -> Regime:
        """Returns the most common regime over the last N bars."""
        if not self.history:
            return Regime.SIDEWAYS
        recent  = self.history[-lookback:]
        counts  = {}
        for r in recent:
            counts[r.regime] = counts.get(r.regime, 0) + 1
        return max(counts, key=counts.get)

    def is_stable(self, lookback: int = 5) -> bool:
        """Returns True if regime has been consistent for lookback bars."""
        if len(self.history) < lookback:
            return False
        recent_regimes = [r.regime for r in self.history[-lookback:]]
        return len(set(recent_regimes)) == 1


# ─────────────────────────────────────────────────────────────────────────────
# USAGE EXAMPLE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("RegimeDetector module loaded. Import and use RegimeDetector().detect(df).")
    print("Requires computed features from FeatureEngineer in apex_ml_bot.py")
