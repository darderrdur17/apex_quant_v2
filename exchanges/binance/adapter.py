"""
Binance Spot exchange adapter: OHLCV data, orders, symbol info, funding feed.
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
from datetime import datetime, timedelta, timezone

try:
    from binance.client import Client
    from binance.exceptions import BinanceAPIException
    _BINANCE_AVAILABLE = True
except ImportError:
    Client = None
    BinanceAPIException = Exception
    _BINANCE_AVAILABLE = False

from exchange_adapters import BaseExchangeAdapter


class BinanceAdapter(BaseExchangeAdapter):
    """Binance Spot (testnet or mainnet). Same algorithm as before."""

    def __init__(self, config: Any):
        if not _BINANCE_AVAILABLE:
            raise RuntimeError("python-binance is not installed. pip install python-binance")
        self.config = config
        self._client = self._connect()
        self._market_client = Client("", "")

    def _connect(self) -> Client:
        use_rsa = bool(self.config.RSA_PRIVATE_KEY_PATH)
        if use_rsa and not os.path.exists(self.config.RSA_PRIVATE_KEY_PATH):
            raise FileNotFoundError(f"RSA private key not found: {self.config.RSA_PRIVATE_KEY_PATH}")
        client_kwargs = {}
        if use_rsa:
            client_kwargs["private_key"] = Path(self.config.RSA_PRIVATE_KEY_PATH)
            if getattr(self.config, "RSA_PRIVATE_KEY_PASS", None):
                client_kwargs["private_key_pass"] = self.config.RSA_PRIVATE_KEY_PASS
        if self.config.TESTNET:
            client = Client(
                self.config.API_KEY,
                None if use_rsa else self.config.SECRET,
                testnet=True,
                **client_kwargs,
            )
        else:
            client = Client(
                self.config.API_KEY,
                None if use_rsa else self.config.SECRET,
                **client_kwargs,
            )
        client.ping()
        return client

    @property
    def client(self) -> Client:
        """Expose Binance client for funding feed and other use."""
        return self._client

    def get_data(self, symbol: str, interval: str, days: int) -> pd.DataFrame:
        start_ms = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
        klines = self._market_client.get_historical_klines(symbol, interval, start_ms)
        df = pd.DataFrame(klines, columns=[
            "timestamp", "open", "high", "low", "close", "volume",
            "close_time", "quote_volume", "num_trades",
            "taker_buy_base", "taker_buy_quote", "ignore",
        ])
        numeric_cols = ["open", "high", "low", "close", "volume",
                        "quote_volume", "taker_buy_base", "taker_buy_quote"]
        df[numeric_cols] = df[numeric_cols].astype(float)
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        df = df.set_index("timestamp").sort_index()
        df["buy_sell_ratio"] = df["taker_buy_base"] / df["volume"].replace(0, float("nan"))
        df["open"] = df["open"].astype(float)
        return df

    def place_buy_order(self, symbol: str, quantity: float, reference_price: float,
                        dry_run: bool) -> Optional[Dict]:
        if dry_run:
            return {"symbol": symbol, "qty": quantity, "dry_run": True}
        try:
            order = self._client.create_order(
                symbol=symbol,
                side="BUY",
                type=Client.ORDER_TYPE_MARKET,
                quantity=quantity,
            )
            return {"symbol": symbol, "qty": quantity, "order": order}
        except BinanceAPIException:
            return None

    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        out = {"step_size": 1e-8, "min_qty": 0.0, "min_notional": 0.0}
        try:
            info = self._client.get_symbol_info(symbol)
            filters = {f["filterType"]: f for f in info.get("filters", [])}
            lot = filters.get("LOT_SIZE")
            min_notional = filters.get("MIN_NOTIONAL") or filters.get("NOTIONAL")
            if lot:
                out["step_size"] = float(lot["stepSize"])
                out["min_qty"] = float(lot["minQty"])
            if min_notional:
                out["min_notional"] = float(
                    min_notional.get("minNotional", min_notional.get("notional", "0"))
                )
        except Exception:
            pass
        return out

    def get_funding_feed(self) -> Optional[Any]:
        from exchanges.binance.funding_feed import BinanceFundingRateFeed
        return BinanceFundingRateFeed(self._client)
