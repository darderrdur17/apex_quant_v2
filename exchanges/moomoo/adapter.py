"""
Moomoo (Futu OpenAPI) exchange adapter: OHLCV data, orders, symbol info.
No funding rate (stocks).
"""

import os
from typing import Any, Dict, Optional

import pandas as pd
from datetime import datetime, timedelta, timezone

try:
    from futu import (
        OpenQuoteContext,
        OpenSecTradeContext,
        RET_OK,
        KLType,
        AuType,
        TrdSide,
        OrderType,
        TrdEnv,
    )
    _MOOMOO_AVAILABLE = True
except ImportError:
    OpenQuoteContext = None
    OpenSecTradeContext = None
    RET_OK = None
    KLType = None
    AuType = None
    TrdSide = None
    OrderType = None
    TrdEnv = None
    _MOOMOO_AVAILABLE = False

from exchange_adapters import BaseExchangeAdapter


def _interval_to_moomoo_ktype(interval: str):
    """Map Binance-style interval to Futu KLType."""
    if not _MOOMOO_AVAILABLE or KLType is None:
        raise RuntimeError("futu-api is not installed. pip install futu-api")
    m = {
        "1m": KLType.K_1M,
        "5m": KLType.K_5M,
        "15m": KLType.K_15M,
        "30m": KLType.K_30M,
        "1h": KLType.K_60M,
        "4h": KLType.K_60M,   # request 1h and resample to 4h
        "1d": KLType.K_DAY,
        "1w": KLType.K_WEEK,
    }
    return m.get(interval, KLType.K_DAY)


class MoomooAdapter(BaseExchangeAdapter):
    """
    Moomoo (Futu OpenAPI). Requires OpenD running (e.g. host=127.0.0.1, port=11111).
    Symbols use Futu format: US.AAPL, HK.00700, etc.
    No funding rate (stocks); algorithm runs with funding features as 0.
    """

    def __init__(self, config: Any):
        if not _MOOMOO_AVAILABLE:
            raise RuntimeError("futu-api is not installed. pip install futu-api")
        self.config = config
        host = getattr(config, "MOOMOO_OPEND_HOST", None) or os.getenv("MOOMOO_OPEND_HOST", "127.0.0.1")
        port = int(getattr(config, "MOOMOO_OPEND_PORT", None) or os.getenv("MOOMOO_OPEND_PORT", "11111"))
        self._quote_ctx = OpenQuoteContext(host=host, port=port)
        self._trade_ctx = OpenSecTradeContext(host=host, port=port)
        self._trd_env = TrdEnv.SIMULATE if getattr(config, "MOOMOO_PAPER", True) else TrdEnv.REAL

    def get_data(self, symbol: str, interval: str, days: int) -> pd.DataFrame:
        code = symbol if "." in symbol else f"US.{symbol}"
        end_d = datetime.now(timezone.utc)
        start_d = end_d - timedelta(days=days)
        start_str = start_d.strftime("%Y-%m-%d")
        end_str = end_d.strftime("%Y-%m-%d")

        ktype = _interval_to_moomoo_ktype(interval)
        all_dfs = []
        page_req_key = None

        while True:
            ret, data, page_req_key = self._quote_ctx.request_history_kline(
                code,
                start=start_str,
                end=end_str,
                ktype=ktype,
                autype=AuType.QFQ,
                max_count=1000,
                page_req_key=page_req_key,
            )
            if ret != RET_OK:
                raise RuntimeError(f"Moomoo history kline failed: {data}")
            if data is None or len(data) == 0:
                break
            frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
            all_dfs.append(frame)
            if page_req_key is None:
                break

        if not all_dfs:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume", "buy_sell_ratio"])

        df = pd.concat(all_dfs, ignore_index=True)
        df = df.rename(columns={"time_key": "timestamp"})
        if "timestamp" not in df.columns and "time_key" in df.columns:
            df["timestamp"] = df["time_key"]
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.set_index("timestamp").sort_index()
        for col in ["open", "high", "low", "close", "volume"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df[["open", "high", "low", "close", "volume"]].dropna()
        df["buy_sell_ratio"] = 0.5

        if interval == "4h" and ktype == KLType.K_60M:
            agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
            df = df.resample("4h").agg(agg).dropna()
            df["buy_sell_ratio"] = 0.5

        return df

    def place_buy_order(self, symbol: str, quantity: float, reference_price: float,
                        dry_run: bool) -> Optional[Dict]:
        code = symbol if "." in symbol else f"US.{symbol}"
        qty = int(round(quantity, 0))
        if qty <= 0:
            return None
        if dry_run:
            return {"symbol": code, "qty": qty, "dry_run": True}
        try:
            ret, data = self._trade_ctx.place_order(
                price=reference_price,
                qty=qty,
                code=code,
                trd_side=TrdSide.BUY,
                order_type=OrderType.MARKET,
                trd_env=self._trd_env,
            )
            if ret != RET_OK:
                return None
            return {"symbol": code, "qty": qty, "order": data}
        except Exception:
            return None

    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        return {"step_size": 1.0, "min_qty": 1.0, "min_notional": 0.0}

    def get_funding_feed(self) -> Optional[Any]:
        return None

    def close(self):
        try:
            self._quote_ctx.close()
        except Exception:
            pass
        try:
            self._trade_ctx.close()
        except Exception:
            pass
