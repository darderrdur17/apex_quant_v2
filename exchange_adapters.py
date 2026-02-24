"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          APEX-ML v2 · EXCHANGE ADAPTERS (base + factory)                     ║
║                                                                              ║
║  Base interface; Binance and Moomoo implementations live in exchanges/      ║
║  - exchanges/binance/  → adapter + funding feed                              ║
║  - exchanges/moomoo/   → adapter                                             ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import pandas as pd


class BaseExchangeAdapter(ABC):
    """Interface for exchange-specific data and order execution."""

    @abstractmethod
    def get_data(self, symbol: str, interval: str, days: int) -> pd.DataFrame:
        """
        Return OHLCV DataFrame with index=timestamp and columns:
        open, high, low, close, volume, buy_sell_ratio (optional; use 0.5 if N/A).
        """
        pass

    @abstractmethod
    def place_buy_order(self, symbol: str, quantity: float, reference_price: float,
                        dry_run: bool) -> Optional[Dict]:
        """
        Place a market buy. Returns order info dict or None on failure.
        When dry_run=True, log only and return a fake success dict.
        """
        pass

    @abstractmethod
    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        """
        Return dict with at least: step_size (float), min_qty (float), min_notional (float).
        """
        pass

    def get_funding_feed(self) -> Optional[Any]:
        """Return a funding-rate feed object or None (e.g. for stocks)."""
        return None


def get_exchange_adapter(config: Any) -> BaseExchangeAdapter:
    """Build adapter from config. EXCHANGE env: binance (default) or moomoo."""
    exchange = (os.getenv("EXCHANGE", "binance") or "binance").strip().lower()
    if exchange == "moomoo":
        from exchanges.moomoo import MoomooAdapter
        return MoomooAdapter(config)
    from exchanges.binance import BinanceAdapter
    return BinanceAdapter(config)
