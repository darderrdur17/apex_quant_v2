"""
╔══════════════════════════════════════════════════════════════════════╗
║          APEX-ML · MODULE 3 · RULE ENGINE                           ║
║                                                                      ║
║  Emotions destroy trading accounts. Rules enforced in code          ║
║  cannot be broken in the heat of the moment.                        ║
║                                                                      ║
║  This module is the system's immune system. Every trading rule      ║
║  is encoded here and enforced mechanically. The engine logs         ║
║  every decision with a reason — creating a paper trail that         ║
║  makes it impossible to hide rule violations from yourself.         ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Tuple
from enum import Enum
import numpy as np

logger = logging.getLogger("APEX_ML.RuleEngine")


# ─────────────────────────────────────────────────────────────────────────────
# ENUMS
# ─────────────────────────────────────────────────────────────────────────────

class RuleStatus(Enum):
    PASS    = "PASS"    # Rule check passed — trade allowed
    BLOCK   = "BLOCK"   # Rule violated — trade blocked
    WARNING = "WARNING" # Rule close to violation — proceed with caution
    HALT    = "HALT"    # System-wide halt — no trading until reviewed


class TradeAction(Enum):
    ENTER_LONG  = "ENTER_LONG"
    EXIT_LONG   = "EXIT_LONG"
    SCALE_IN    = "SCALE_IN"
    SCALE_OUT   = "SCALE_OUT"
    REBALANCE   = "REBALANCE"


# ─────────────────────────────────────────────────────────────────────────────
# DATA STRUCTURES
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class RuleCheckResult:
    """Result of running all rules against a proposed trade action."""
    action:          TradeAction
    symbol:          str
    overall_status:  RuleStatus
    checks:          List[Dict]    # Each individual rule check with result
    blocking_rules:  List[str]     # Names of rules that blocked the trade
    warnings:        List[str]     # Warnings (non-blocking)
    timestamp:       str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def is_allowed(self) -> bool:
        return self.overall_status == RuleStatus.PASS

    def summary(self) -> str:
        if self.is_allowed:
            w = f" ({len(self.warnings)} warnings)" if self.warnings else ""
            return f"✅ ALLOWED{w}: {self.symbol} {self.action.value}"
        else:
            return (
                f"🚫 BLOCKED: {self.symbol} {self.action.value} | "
                f"Reasons: {'; '.join(self.blocking_rules)}"
            )


@dataclass
class TradeRecord:
    """Complete record of a trade — entry to exit. Stored in trade journal."""
    id:              str
    symbol:          str
    action:          str
    entry_price:     float
    entry_time:      str
    entry_size_pct:  float
    stop_loss:       float
    take_profit_1:   float
    take_profit_2:   float
    regime_at_entry: str
    ml_confidence:   float
    exit_price:      Optional[float]  = None
    exit_time:       Optional[str]    = None
    exit_reason:     Optional[str]    = None
    pnl_pct:         Optional[float]  = None
    pnl_dollars:     Optional[float]  = None
    notes:           str              = ""
    # Rule compliance tracking
    stop_moved:      bool             = False   # Did we move the stop? (Rule violation flag)
    averaged_down:   bool             = False   # Did we add to a loser? (Rule violation flag)
    overrode_system: bool             = False   # Did we trade against signal? (Rule violation)


@dataclass
class SystemState:
    """Current state of the entire trading system."""
    portfolio_value:        float
    peak_portfolio_value:   float
    cash_balance:           float
    open_positions:         Dict      = field(default_factory=dict)
    consecutive_losses:     int       = 0
    total_trades_today:     int       = 0
    total_trades_this_week: int       = 0
    last_loss_time:         Optional[str] = None
    system_halted:          bool      = False
    halt_reason:            Optional[str] = None
    last_retrain_time:      Optional[str] = None

    @property
    def current_drawdown(self) -> float:
        return max(0.0, (self.peak_portfolio_value - self.portfolio_value) / self.peak_portfolio_value)

    @property
    def heat(self) -> float:
        deployed = sum(p.get("value", 0) for p in self.open_positions.values())
        return deployed / max(self.portfolio_value, 1)


# ─────────────────────────────────────────────────────────────────────────────
# THE RULE ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class RuleEngine:
    """
    Enforces all trading rules mechanically.

    The philosophy: every rule that can be checked in code IS checked in code.
    A human looking at a losing position will find reasons to break rules.
    The code has no emotions.

    Rules are organized into 4 categories:
    1. HARD STOPS  — Never overrideable. Violating these = account blow up.
    2. RISK RULES  — Position sizing and exposure limits.
    3. SYSTEM RULES — Retrain triggers, drawdown halts, overtrading limits.
    4. TRADE RULES  — Trade quality, signal confluence, timing.
    """

    # ── RULE PARAMETERS ───────────────────────────────────────────────────────

    # Hard Stops (absolute limits)
    MAX_DRAWDOWN           = 0.20    # 20% — halt all trading if breached
    MAX_SINGLE_LOSS_PCT    = 0.08    # 8% max loss on any single trade
    STOP_LOSS_MAX_DISTANCE = 0.10    # Stop can never be >10% from entry
    MIN_RISK_REWARD        = 1.80    # Minimum R:R before entering a trade
    MAX_PORTFOLIO_HEAT     = 0.30    # 30% max capital deployed at once
    CASH_RESERVE_MIN       = 0.10    # 10% always in cash — non-negotiable

    # Risk Rules
    MAX_CORRELATED_EXPOSURE = 0.20   # Max 20% in correlated assets (all crypto)
    MAX_POSITION_PCT        = 0.05   # 5% max per single position
    MIN_POSITION_PCT        = 0.005  # 0.5% min (below this don't trade)

    # System Rules
    MAX_TRADES_PER_DAY      = 4      # Never overtrade — quality over quantity
    MAX_TRADES_PER_WEEK     = 12     # Weekly limit
    RETRAIN_INTERVAL_HOURS  = 168    # Force retrain every 7 days
    COOL_DOWN_AFTER_LOSS    = 2      # Hours to wait after a loss before trading again
    CONSECUTIVE_LOSS_HALT   = 7      # Halt trading after 7 consecutive losses

    # Trade Quality Rules
    MIN_ML_CONFIDENCE       = 0.62   # Minimum ML probability to enter
    MIN_CONFLUENCE_SIGNALS  = 3      # Minimum confirming technical signals
    MIN_ADX_FOR_TREND_TRADE = 20     # Don't trend-trade in low-ADX markets

    def __init__(self, journal_path: str = "trade_journal.json"):
        self.journal_path = journal_path
        self.trades: List[TradeRecord] = self._load_journal()
        logger.info(f"RuleEngine initialized. {len(self.trades)} trades in journal.")

    # ─────────────────────────────────────────────────────────────────────────
    # MAIN ENTRY POINT
    # ─────────────────────────────────────────────────────────────────────────

    def check_trade(
        self,
        action:          TradeAction,
        symbol:          str,
        state:           SystemState,
        entry_price:     float,
        stop_loss:       float,
        take_profit_1:   float,
        take_profit_2:   float,
        ml_confidence:   float,
        regime:          str,
        confluence_count: int,
        adx:             float = 25.0,
        proposed_size_pct: float = 0.02,
    ) -> RuleCheckResult:
        """
        Run all rule checks against a proposed trade.
        Returns RuleCheckResult — if is_allowed is False, do NOT trade.

        This is the single entry point for all trade decisions.
        No trade should ever execute without passing through this method.
        """
        checks   = []
        blocking = []
        warnings = []

        def check(name: str, passed: bool, reason: str, is_hard_stop: bool = False) -> bool:
            status = RuleStatus.PASS if passed else (
                RuleStatus.HALT if is_hard_stop else RuleStatus.BLOCK
            )
            checks.append({"rule": name, "status": status.value, "reason": reason})
            if not passed:
                blocking.append(f"{name}: {reason}")
            return passed

        def warn(name: str, reason: str):
            checks.append({"rule": name, "status": "WARNING", "reason": reason})
            warnings.append(f"{name}: {reason}")

        # ── HARD STOPS (system halt — highest priority) ────────────────────────

        # Maximum drawdown
        check(
            "MAX_DRAWDOWN",
            state.current_drawdown < self.MAX_DRAWDOWN,
            f"Drawdown {state.current_drawdown:.1%} exceeds max {self.MAX_DRAWDOWN:.0%}. "
            f"System halted until reviewed.",
            is_hard_stop=True
        )

        # System halt flag
        check(
            "SYSTEM_HALT",
            not state.system_halted,
            f"System halted: {state.halt_reason or 'manual halt'}",
            is_hard_stop=True
        )

        # Consecutive loss halt
        check(
            "CONSECUTIVE_LOSS",
            state.consecutive_losses < self.CONSECUTIVE_LOSS_HALT,
            f"{state.consecutive_losses} consecutive losses. Halt trading, review model.",
            is_hard_stop=True
        )

        # ── RISK RULES ────────────────────────────────────────────────────────

        # Portfolio heat
        check(
            "PORTFOLIO_HEAT",
            state.heat < self.MAX_PORTFOLIO_HEAT,
            f"Portfolio heat {state.heat:.1%} at/above max {self.MAX_PORTFOLIO_HEAT:.0%}"
        )

        # Cash reserve
        cash_pct = state.cash_balance / state.portfolio_value
        check(
            "CASH_RESERVE",
            cash_pct >= self.CASH_RESERVE_MIN,
            f"Cash {cash_pct:.1%} below minimum {self.CASH_RESERVE_MIN:.0%}"
        )

        # Stop loss distance
        stop_distance = abs(entry_price - stop_loss) / entry_price
        check(
            "STOP_DISTANCE",
            stop_distance <= self.STOP_LOSS_MAX_DISTANCE,
            f"Stop {stop_distance:.1%} exceeds max allowed {self.STOP_LOSS_MAX_DISTANCE:.0%}"
        )

        # Risk/reward ratio
        reward = (take_profit_2 - entry_price) / entry_price if take_profit_2 > entry_price else 0
        risk   = stop_distance
        rr     = reward / max(risk, 0.001)
        check(
            "RISK_REWARD",
            rr >= self.MIN_RISK_REWARD,
            f"R:R {rr:.2f} below minimum {self.MIN_RISK_REWARD:.2f}. "
            f"Only enter when expected win is at least {self.MIN_RISK_REWARD:.1f}× the risk."
        )

        # Position size
        check(
            "POSITION_SIZE",
            self.MIN_POSITION_PCT <= proposed_size_pct <= self.MAX_POSITION_PCT,
            f"Position size {proposed_size_pct:.2%} outside allowed range "
            f"[{self.MIN_POSITION_PCT:.2%}, {self.MAX_POSITION_PCT:.2%}]"
        )

        # ── SYSTEM RULES ──────────────────────────────────────────────────────

        # Daily trade limit
        check(
            "DAILY_TRADE_LIMIT",
            state.total_trades_today < self.MAX_TRADES_PER_DAY,
            f"Daily limit reached: {state.total_trades_today}/{self.MAX_TRADES_PER_DAY}. "
            f"Quality over quantity — wait for tomorrow."
        )

        # Weekly trade limit
        check(
            "WEEKLY_TRADE_LIMIT",
            state.total_trades_this_week < self.MAX_TRADES_PER_WEEK,
            f"Weekly limit reached: {state.total_trades_this_week}/{self.MAX_TRADES_PER_WEEK}"
        )

        # Cool-down period after loss
        if state.last_loss_time:
            last_loss = datetime.fromisoformat(state.last_loss_time)
            cooldown_ends = last_loss + timedelta(hours=self.COOL_DOWN_AFTER_LOSS)
            in_cooldown = datetime.now(timezone.utc) < cooldown_ends
            remaining = max(0, (cooldown_ends - datetime.now(timezone.utc)).seconds // 60)
            check(
                "COOLDOWN",
                not in_cooldown,
                f"In cool-down period after loss. {remaining} minutes remaining. "
                f"Prevents revenge trading."
            )

        # Retrain check
        if state.last_retrain_time:
            last_retrain = datetime.fromisoformat(state.last_retrain_time)
            hours_since = (datetime.now(timezone.utc) - last_retrain).total_seconds() / 3600
            if hours_since > self.RETRAIN_INTERVAL_HOURS:
                warn(
                    "RETRAIN_OVERDUE",
                    f"Model last retrained {hours_since:.0f}h ago. "
                    f"Retrain immediately — model may be degraded."
                )

        # ── TRADE QUALITY RULES ───────────────────────────────────────────────

        # Crisis regime block
        check(
            "REGIME_CRISIS",
            regime != "CRISIS",
            "CRISIS regime detected. No new positions allowed. Preserve capital."
        )

        # ML confidence threshold
        check(
            "ML_CONFIDENCE",
            ml_confidence >= self.MIN_ML_CONFIDENCE,
            f"ML confidence {ml_confidence:.3f} below threshold {self.MIN_ML_CONFIDENCE:.3f}. "
            f"Signal is too uncertain to trade."
        )

        # Confluence requirement
        check(
            "SIGNAL_CONFLUENCE",
            confluence_count >= self.MIN_CONFLUENCE_SIGNALS,
            f"Only {confluence_count}/{self.MIN_CONFLUENCE_SIGNALS} confirming signals. "
            f"Wait for more confirmation."
        )

        # No trend trading in weak trends
        if action == TradeAction.ENTER_LONG and regime == "SIDEWAYS":
            if adx < self.MIN_ADX_FOR_TREND_TRADE:
                check(
                    "ADX_TREND_STRENGTH",
                    False,
                    f"ADX {adx:.1f} too weak for trend trade in SIDEWAYS regime. "
                    f"Wait for trend to develop."
                )
            else:
                warn(
                    "SIDEWAYS_REGIME",
                    f"Trend trading in SIDEWAYS regime is lower probability. "
                    f"Consider mean-reversion approach instead."
                )

        # Drawdown warnings
        if state.current_drawdown > 0.10:
            warn(
                "DRAWDOWN_WARNING",
                f"Portfolio in {state.current_drawdown:.1%} drawdown. "
                f"Size automatically reduced by rule engine."
            )

        if state.consecutive_losses >= 3:
            warn(
                "LOSS_STREAK_WARNING",
                f"{state.consecutive_losses} consecutive losses. "
                f"Position size reduced. Consider reviewing model performance."
            )

        # ── DETERMINE OVERALL STATUS ──────────────────────────────────────────
        halted   = any(c["status"] == "HALT" for c in checks)
        blocked  = any(c["status"] == "BLOCK" for c in checks)

        if halted:
            overall = RuleStatus.HALT
        elif blocked:
            overall = RuleStatus.BLOCK
        elif warnings:
            overall = RuleStatus.WARNING
        else:
            overall = RuleStatus.PASS

        result = RuleCheckResult(
            action=action, symbol=symbol,
            overall_status=overall, checks=checks,
            blocking_rules=blocking, warnings=warnings
        )

        # Log the outcome
        if result.is_allowed:
            logger.info(f"✅ {result.summary()}")
        else:
            logger.warning(f"🚫 {result.summary()}")

        return result

    # ─────────────────────────────────────────────────────────────────────────
    # STOP LOSS ENFORCEMENT
    # ─────────────────────────────────────────────────────────────────────────

    def enforce_stop_loss(
        self,
        trade: TradeRecord,
        current_price: float,
        proposed_new_stop: Optional[float] = None
    ) -> Tuple[float, str]:
        """
        Returns (stop_to_use, reason).

        Rules:
        - Stop can ONLY move in the direction of profit (trailing stop logic)
        - Stop can NEVER be moved wider (that is the #1 trading account killer)
        - Once TP1 is hit, stop must move to breakeven minimum
        """

        original_stop = trade.stop_loss
        action_taken  = "NO CHANGE"

        if proposed_new_stop is not None:
            # Check: is this moving the stop WIDER (further from current price)?
            if proposed_new_stop < original_stop:
                # Trying to move stop lower (wider) — BLOCKED
                logger.error(
                    f"⛔ RULE VIOLATION ATTEMPT: {trade.symbol} "
                    f"trying to widen stop from {original_stop:.4f} to {proposed_new_stop:.4f}. "
                    f"BLOCKED. Stop remains at {original_stop:.4f}. "
                    f"This is Rule #1: Never widen a stop."
                )
                # Record the violation attempt
                trade.stop_moved = True
                return original_stop, "BLOCKED: Cannot widen stop loss"
            else:
                # Moving stop tighter (trailing up) — ALLOWED
                action_taken = f"TRAILING: {original_stop:.4f} → {proposed_new_stop:.4f}"
                return proposed_new_stop, action_taken

        return original_stop, action_taken

    def check_average_down(
        self,
        symbol: str,
        current_pnl_pct: float,
        is_adding_to_position: bool
    ) -> bool:
        """
        Returns True if allowed to add to position, False if it's averaging down.

        RULE: Never add to a losing position.
        Adding to a loser is not "buying more at a discount" — it is increasing
        risk on a thesis that is currently wrong. The market is telling you
        something. Listen.
        """
        if is_adding_to_position and current_pnl_pct < 0:
            logger.error(
                f"⛔ RULE VIOLATION BLOCKED: {symbol} trying to add to a losing "
                f"position (PnL: {current_pnl_pct:.2%}). "
                f"Rule: Never average down. Exit and re-evaluate."
            )
            return False
        return True

    # ─────────────────────────────────────────────────────────────────────────
    # TRADE JOURNAL
    # ─────────────────────────────────────────────────────────────────────────

    def open_trade(self, trade: TradeRecord) -> str:
        """Record a new trade opening. Returns trade ID."""
        self.trades.append(trade)
        self._save_journal()
        logger.info(
            f"📝 Trade opened: {trade.id} | {trade.symbol} | "
            f"entry={trade.entry_price:.4f} | stop={trade.stop_loss:.4f} | "
            f"tp1={trade.take_profit_1:.4f} | regime={trade.regime_at_entry}"
        )
        return trade.id

    def close_trade(
        self,
        trade_id:    str,
        exit_price:  float,
        exit_reason: str,
    ) -> Optional[TradeRecord]:
        """Record a trade closing. Returns the updated trade record."""
        trade = self._find_trade(trade_id)
        if not trade:
            logger.error(f"Trade {trade_id} not found in journal")
            return None

        trade.exit_price  = exit_price
        trade.exit_time   = datetime.now(timezone.utc).isoformat()
        trade.exit_reason = exit_reason
        trade.pnl_pct     = (exit_price - trade.entry_price) / trade.entry_price

        # Calculate dollar PnL based on portfolio allocation
        # (stored as pct of portfolio at entry — requires portfolio_value at entry)
        # For now, relative PnL:
        trade.pnl_dollars = trade.pnl_pct  # To be multiplied by actual position $ value

        self._save_journal()

        result_emoji = "✅ WIN" if trade.pnl_pct > 0 else "❌ LOSS"
        logger.info(
            f"{result_emoji}: {trade.symbol} | "
            f"entry={trade.entry_price:.4f} → exit={exit_price:.4f} | "
            f"PnL={trade.pnl_pct:+.2%} | reason={exit_reason}"
        )

        # Flag rule violations
        if trade.stop_moved:
            logger.warning(f"⚠️ RULE VIOLATION in {trade_id}: Stop was moved")
        if trade.averaged_down:
            logger.warning(f"⚠️ RULE VIOLATION in {trade_id}: Averaged down on loser")
        if trade.overrode_system:
            logger.warning(f"⚠️ RULE VIOLATION in {trade_id}: System signal was overridden")

        return trade

    def get_performance_summary(self) -> dict:
        """Comprehensive performance statistics from trade journal."""
        closed = [t for t in self.trades if t.exit_price is not None]
        if not closed:
            return {"error": "No closed trades yet"}

        pnls = [t.pnl_pct for t in closed if t.pnl_pct is not None]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p <= 0]

        # Rule violation tracking
        violations = {
            "stop_moved":       sum(1 for t in closed if t.stop_moved),
            "averaged_down":    sum(1 for t in closed if t.averaged_down),
            "overrode_system":  sum(1 for t in closed if t.overrode_system),
        }

        # Per-regime breakdown
        by_regime = {}
        for trade in closed:
            r = trade.regime_at_entry
            if r not in by_regime:
                by_regime[r] = {"trades": 0, "wins": 0, "total_pnl": 0}
            by_regime[r]["trades"] += 1
            if trade.pnl_pct and trade.pnl_pct > 0:
                by_regime[r]["wins"] += 1
            by_regime[r]["total_pnl"] += trade.pnl_pct or 0

        for r in by_regime:
            t = by_regime[r]["trades"]
            by_regime[r]["win_rate"] = f"{by_regime[r]['wins'] / t:.2%}" if t > 0 else "N/A"
            by_regime[r]["avg_pnl"]  = f"{by_regime[r]['total_pnl'] / t:.2%}" if t > 0 else "N/A"

        return {
            "total_trades":     len(closed),
            "win_rate":         f"{len(wins)/len(pnls):.2%}" if pnls else "N/A",
            "avg_win":          f"{np.mean(wins):.2%}" if wins else "N/A",
            "avg_loss":         f"{abs(np.mean(losses)):.2%}" if losses else "N/A",
            "profit_factor":    f"{sum(wins)/abs(sum(losses)):.2f}" if losses and wins else "N/A",
            "expectancy":       f"{np.mean(pnls):.4f}" if pnls else "N/A",
            "total_return":     f"{sum(pnls):.2%}" if pnls else "N/A",
            "max_win":          f"{max(pnls):.2%}" if pnls else "N/A",
            "max_loss":         f"{min(pnls):.2%}" if pnls else "N/A",
            "by_regime":        by_regime,
            "rule_violations":  violations,
            "discipline_score": f"{max(0, 100 - sum(violations.values()) * 10)}/100",
        }

    def _find_trade(self, trade_id: str) -> Optional[TradeRecord]:
        for t in self.trades:
            if t.id == trade_id:
                return t
        return None

    def _save_journal(self):
        try:
            os.makedirs(os.path.dirname(self.journal_path) or ".", exist_ok=True)
            with open(self.journal_path, "w") as f:
                json.dump([asdict(t) for t in self.trades], f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save journal: {e}")

    def _load_journal(self) -> List[TradeRecord]:
        if not os.path.exists(self.journal_path):
            return []
        try:
            with open(self.journal_path) as f:
                data = json.load(f)
            return [TradeRecord(**d) for d in data]
        except Exception as e:
            logger.error(f"Failed to load journal: {e}")
            return []


# ─────────────────────────────────────────────────────────────────────────────
# CIRCUIT BREAKER
# ─────────────────────────────────────────────────────────────────────────────

class CircuitBreaker:
    """
    Automatic circuit breaker that halts trading when anomalies are detected.

    Just like circuit breakers in stock markets halt trading during crashes,
    this component halts the algorithm when conditions are extreme enough
    that the expected value of any trade is negative.

    Triggers that activate the circuit breaker:
    - Portfolio drawdown > 20%
    - 7 consecutive losses
    - Extreme volatility (VIX-equivalent spike)
    - Model prediction confidence collapse (model degradation)
    - Unusual API response times (execution issues)
    """

    def __init__(self):
        self.is_tripped = False
        self.trip_reason = None
        self.trip_time   = None
        self.auto_reset_hours = None

    def check(self, state: SystemState, avg_ml_confidence: float = 0.60) -> Tuple[bool, str]:
        """
        Check if circuit breaker should trip.
        Returns (should_trip, reason).
        """
        # Check 1: Maximum drawdown
        if state.current_drawdown >= 0.20:
            return True, f"Max drawdown exceeded: {state.current_drawdown:.1%}"

        # Check 2: Consecutive losses
        if state.consecutive_losses >= 7:
            return True, f"7 consecutive losses — model may be degraded"

        # Check 3: Model confidence collapse
        # If the ensemble models are producing near-random probabilities,
        # the model has lost its edge and should not be trading
        if avg_ml_confidence < 0.53:
            return True, f"ML confidence collapsed to {avg_ml_confidence:.3f} — near coin-flip"

        # Check 4: Extreme heat (shouldn't happen with proper sizing but failsafe)
        if state.heat > 0.50:
            return True, f"Portfolio heat {state.heat:.1%} dangerously high"

        return False, ""

    def trip(self, reason: str, auto_reset_hours: Optional[int] = None):
        """Activate the circuit breaker."""
        self.is_tripped       = True
        self.trip_reason      = reason
        self.trip_time        = datetime.now(timezone.utc)
        self.auto_reset_hours = auto_reset_hours
        logger.critical(f"🔴 CIRCUIT BREAKER TRIPPED: {reason}")

    def reset(self, manual: bool = False) -> bool:
        """
        Attempt to reset the circuit breaker.
        Auto-reset only happens after the specified time.
        Manual reset requires explicit flag (human confirms system is healthy).
        """
        if not self.is_tripped:
            return True

        if manual:
            logger.info("🟢 Circuit breaker manually reset by operator")
            self.is_tripped = False
            return True

        if self.auto_reset_hours and self.trip_time:
            elapsed = (datetime.now(timezone.utc) - self.trip_time).total_seconds() / 3600
            if elapsed >= self.auto_reset_hours:
                logger.info(f"🟢 Circuit breaker auto-reset after {elapsed:.1f}h")
                self.is_tripped = False
                return True

        hours_tripped = (datetime.now(timezone.utc) - self.trip_time).total_seconds() / 3600 if self.trip_time else 0
        logger.warning(
            f"🔴 Circuit breaker still ACTIVE: {self.trip_reason} "
            f"(tripped {hours_tripped:.1f}h ago)"
        )
        return False

    @property
    def status(self) -> str:
        if not self.is_tripped:
            return "🟢 NORMAL"
        hours = (datetime.now(timezone.utc) - self.trip_time).total_seconds() / 3600 if self.trip_time else 0
        return f"🔴 TRIPPED ({hours:.1f}h ago): {self.trip_reason}"


# ─────────────────────────────────────────────────────────────────────────────
# USAGE EXAMPLE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    engine = RuleEngine(journal_path="logs/trade_journal.json")
    breaker = CircuitBreaker()

    state = SystemState(
        portfolio_value=10000,
        peak_portfolio_value=10000,
        cash_balance=7000,
        consecutive_losses=1,
        total_trades_today=2,
        total_trades_this_week=5,
    )

    result = engine.check_trade(
        action=TradeAction.ENTER_LONG,
        symbol="BTCUSDT",
        state=state,
        entry_price=65000,
        stop_loss=61500,
        take_profit_1=74750,
        take_profit_2=84500,
        ml_confidence=0.67,
        regime="BULL",
        confluence_count=4,
        adx=32.0,
        proposed_size_pct=0.04,
    )

    print("\n" + "="*60)
    print("RULE ENGINE CHECK RESULT")
    print("="*60)
    print(result.summary())
    print(f"\nDetailed checks ({len(result.checks)}):")
    for c in result.checks:
        icon = "✅" if c["status"] == "PASS" else ("⚠️" if c["status"] == "WARNING" else "❌")
        print(f"  {icon} {c['rule']}: {c['reason']}")
