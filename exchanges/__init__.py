"""
Exchange-specific code: Binance and Moomoo live in separate subpackages.
Import from exchanges.binance or exchanges.moomoo as needed.
"""

__all__ = ["BinanceAdapter", "BinanceFundingRateFeed", "MoomooAdapter"]


def __getattr__(name):
    if name == "BinanceAdapter":
        from exchanges.binance import BinanceAdapter
        return BinanceAdapter
    if name == "BinanceFundingRateFeed":
        from exchanges.binance import BinanceFundingRateFeed
        return BinanceFundingRateFeed
    if name == "MoomooAdapter":
        from exchanges.moomoo import MoomooAdapter
        return MoomooAdapter
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
