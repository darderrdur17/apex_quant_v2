"""
Binance funding rate feed (perpetual futures).
Used by the Binance adapter to enrich OHLCV with funding features.
"""

import logging
import pandas as pd
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("APEX_ML.DataFeeds")


class BinanceFundingRateFeed:
    """
    Fetches Binance perpetual futures funding rates.
    Free — requires only the Binance client (no third-party API key).

    Funding rate interpretation:
    +0.10%/8h = Extremely crowded longs (shorts will be paid to hold)
    +0.01%/8h = Normal/neutral
    -0.05%/8h = Crowded shorts (possible short squeeze)

    Annualized: 0.01%/8h × 3 × 365 = 10.95% annual funding cost for longs.
    When funding is very high, trend-following longs get "bleeding" drag.
    """

    def __init__(self, client):
        self.client = client

    def get_funding_rate_history(self, symbol: str = "BTCUSDT",
                                  days: int = 90) -> pd.DataFrame:
        """Fetch funding rate history for a perpetual futures pair."""
        try:
            start_ms = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
            data = self.client.futures_funding_rate(symbol=symbol, limit=1000)

            df = pd.DataFrame(data)
            df['timestamp']   = pd.to_datetime(df['fundingTime'], unit='ms')
            df['fundingRate'] = df['fundingRate'].astype(float)
            df = df.set_index('timestamp').sort_index()
            df = df[['fundingRate']]

            # Derived features
            df['funding_7d_avg']    = df['fundingRate'].rolling(21).mean()   # 21 × 8h = 7 days
            df['funding_30d_avg']   = df['fundingRate'].rolling(90).mean()   # 90 × 8h = 30 days
            df['funding_zscore']    = (
                (df['fundingRate'] - df['funding_30d_avg']) /
                df['fundingRate'].rolling(90).std().replace(0, 0.0001)
            )
            df['funding_extreme_long']  = (df['funding_zscore'] > 2.0).astype(int)
            df['funding_extreme_short'] = (df['funding_zscore'] < -2.0).astype(int)

            logger.info(f"Funding rate loaded: {symbol}. Latest: {df['fundingRate'].iloc[-1]:.4%}")
            return df

        except Exception as e:
            logger.error(f"Funding rate fetch failed for {symbol}: {e}")
            return pd.DataFrame()

    def get_current_funding_rate(self, symbol: str = "BTCUSDT") -> float:
        """Get the single current funding rate value."""
        try:
            data = self.client.futures_funding_rate(symbol=symbol, limit=1)
            if data:
                return float(data[-1]['fundingRate'])
        except Exception as e:
            logger.warning(f"Could not fetch current funding rate: {e}")
        return 0.0
