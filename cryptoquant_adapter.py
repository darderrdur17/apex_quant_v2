"""
CryptoQuant Open API Adapter for APEX-ML v2

CryptoQuant Free Tier includes:
- Exchange inflow/outflow
- Exchange reserves
- Miner flows
- Whale ratio
- Stablecoin supply

API docs: https://cryptoquant.com/docs
Sign up:  https://cryptoquant.com
"""

import time
import logging
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger("APEX_ML.CryptoQuant")

def _now_ts() -> int:
    """Current UTC timestamp in seconds (timezone-aware, no deprecation)."""
    return int(datetime.now(timezone.utc).timestamp())

def _since_ts(days: int) -> int:
    """UTC timestamp N days ago in seconds."""
    return int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())


class CryptoQuantFreeTier:
    """
    CryptoQuant API adapter - free tier
    
    Free tier limits:
    - 10 API calls per minute
    - Daily resolution data
    - Basic metrics
    
    To upgrade: https://cryptoquant.com/pricing
    """
    
    BASE_URL = "https://open-api.cryptoquant.com/v1"
    RATE_LIMIT_SECONDS = 6.5  # Free tier: ~10 calls/min — add buffer
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self._last_request = 0.0
        self._auth_failed = False  # Set True on first 401 — stop retrying all calls
        
        if not api_key:
            logger.warning("No CryptoQuant API key provided. On-chain data will be unavailable.")
    
    def _get(self, endpoint: str, params: dict = None) -> Optional[pd.DataFrame]:
        """Generic GET request with rate limiting"""
        if not self.api_key:
            return None
        # Stop retrying all endpoints after a single auth failure
        if self._auth_failed:
            return None
        
        # Rate limiting
        elapsed = time.time() - self._last_request
        if elapsed < self.RATE_LIMIT_SECONDS:
            time.sleep(self.RATE_LIMIT_SECONDS - elapsed)
        
        if params is None:
            params = {}

        url = f"{self.BASE_URL}/{endpoint}"
        # CryptoQuant Open API uses Bearer token authentication
        headers = {"Authorization": f"Bearer {self.api_key}"}

        try:
            resp = requests.get(url, params=params, headers=headers, timeout=15)
            self._last_request = time.time()
            
            if resp.status_code == 200:
                data = resp.json()
                # CryptoQuant response structure varies, try different formats
                if 'result' in data and 'data' in data['result']:
                    df = pd.DataFrame(data['result']['data'])
                elif 'data' in data:
                    df = pd.DataFrame(data['data'])
                elif isinstance(data, list):
                    df = pd.DataFrame(data)
                else:
                    logger.warning(f"Unexpected CryptoQuant response format: {list(data.keys())}")
                    return None
                
                if not df.empty:
                    # Try different timestamp column names
                    timestamp_col = None
                    for col in ['date', 'datetime', 'timestamp', 'time']:
                        if col in df.columns:
                            timestamp_col = col
                            break
                    
                    if timestamp_col:
                        df['timestamp'] = pd.to_datetime(df[timestamp_col])
                        df = df.set_index('timestamp').sort_index()
                        return df
                    else:
                        logger.warning(f"No timestamp column found in CryptoQuant data. Columns: {df.columns.tolist()}")
                        return None
            elif resp.status_code == 401:
                logger.warning("CryptoQuant: invalid API key (401). Disabling for this session.")
                self._auth_failed = True
                return None
            elif resp.status_code == 403:
                logger.info("CryptoQuant: endpoint not available on current plan (403). "
                            "On-chain data requires a paid plan. Continuing without it.")
                self._auth_failed = True  # No point hitting more endpoints — all will 403
                return None
            elif resp.status_code == 429:
                logger.warning("CryptoQuant rate limit hit. Waiting 60s...")
                time.sleep(60)
                return None
            else:
                logger.error(f"CryptoQuant {endpoint} returned {resp.status_code}: {resp.text[:200]}")
                return None
                
        except Exception as e:
            logger.error(f"CryptoQuant request failed: {e}")
            return None
    
    def get_exchange_flows(self, asset: str = "BTC", days: int = 365) -> Optional[pd.Series]:
        """
        Exchange net flow (inflow - outflow)
        Positive = more coins going to exchanges (bearish)
        Negative = coins leaving exchanges (bullish)
        """
        endpoint = "btc/exchange-flows/netflow"
        params = {"window": "DAY", "from": _since_ts(days), "to": _now_ts(), "limit": days}
        df = self._get(endpoint, params)
        if df is not None:
            col = next((c for c in ['netflow_total', 'value', 'netflow'] if c in df.columns), None)
            if col:
                logger.info(f"✓ Exchange flows loaded: latest={df[col].iloc[-1]:.0f} BTC")
                return df[col].rename('value')
        return None

    def get_exchange_reserves(self, asset: str = "BTC", days: int = 365) -> Optional[pd.Series]:
        """
        Total BTC held on exchanges.
        Rising = potential sell pressure. Falling = accumulation (bullish).
        """
        endpoint = "btc/exchange-flows/reserve"
        params = {"window": "DAY", "from": _since_ts(days), "to": _now_ts(), "limit": days}
        df = self._get(endpoint, params)
        if df is not None:
            col = next((c for c in ['reserve', 'value', 'reserve_usd'] if c in df.columns), None)
            if col:
                logger.info(f"✓ Exchange reserves loaded: latest={df[col].iloc[-1]:.0f} BTC")
                return df[col].rename('value')
        return None

    def get_miner_flows(self, asset: str = "BTC", days: int = 365) -> Optional[pd.Series]:
        """
        Miner outflow to exchanges.
        High outflow = miners selling (bearish). Low = miners holding (bullish).
        """
        endpoint = "btc/miner-flows/miner-to-exchange"
        params = {"window": "DAY", "from": _since_ts(days), "to": _now_ts(), "limit": days}
        df = self._get(endpoint, params)
        if df is not None:
            col = next((c for c in ['outflow_total', 'value', 'amount'] if c in df.columns), None)
            if col:
                logger.info(f"✓ Miner flows loaded: latest={df[col].iloc[-1]:.2f} BTC")
                return df[col].rename('value')
        return None

    def get_whale_ratio(self, asset: str = "BTC", days: int = 365) -> Optional[pd.Series]:
        """
        Whale transaction ratio (top-10 inflows / total inflows).
        High = whales active — can signal tops/bottoms.
        """
        endpoint = "btc/network-indicator/whale-ratio"
        params = {"window": "DAY", "from": _since_ts(days), "to": _now_ts(), "limit": days}
        df = self._get(endpoint, params)
        if df is not None:
            col = next((c for c in ['whale_ratio', 'value'] if c in df.columns), None)
            if col:
                logger.info(f"✓ Whale ratio loaded: latest={df[col].iloc[-1]:.4f}")
                return df[col].rename('value')
        return None

    def get_stablecoin_supply(self, days: int = 365) -> Optional[pd.Series]:
        """
        Total stablecoin supply.
        Rising = more dry powder (bullish). Falling = capital leaving (bearish).
        """
        endpoint = "stablecoin/supply/circulating"
        params = {"window": "DAY", "from": _since_ts(days), "to": _now_ts(), "limit": days}
        df = self._get(endpoint, params)
        if df is not None:
            col = next((c for c in ['supply_total', 'value', 'supply'] if c in df.columns), None)
            if col:
                logger.info(f"✓ Stablecoin supply loaded: latest=${df[col].iloc[-1]/1e9:.2f}B")
                return df[col].rename('value')
        return None
    
    def build_onchain_feature_df(self, days: int = 365) -> pd.DataFrame:
        """
        Fetch all available CryptoQuant metrics and combine into DataFrame
        Compatible with APEX-ML v2 feature engineering
        """
        logger.info("Fetching on-chain data from CryptoQuant...")
        
        features = {}
        
        # Exchange flows (most important)
        exchange_flow = self.get_exchange_flows(days=days)
        if exchange_flow is not None:
            # Normalize by 30-day rolling std
            flow_std = exchange_flow.rolling(30).std()
            features['exchange_flow_zscore'] = exchange_flow / flow_std.replace(0, 1)
        
        # Exchange reserves
        reserves = self.get_exchange_reserves(days=days)
        if reserves is not None:
            # 30-day change in reserves
            features['exchange_reserve_30d_change'] = reserves.pct_change(30)
        
        # Miner flows
        miner_flow = self.get_miner_flows(days=days)
        if miner_flow is not None:
            # Normalize miner selling
            miner_avg = miner_flow.rolling(30).mean()
            features['miner_flow_ratio'] = miner_flow / miner_avg.replace(0, 1)
        
        # Whale activity
        whale_ratio = self.get_whale_ratio(days=days)
        if whale_ratio is not None:
            features['whale_ratio'] = whale_ratio
        
        # Stablecoin supply
        stablecoin = self.get_stablecoin_supply(days=days)
        if stablecoin is not None:
            # 30-day change in stablecoin supply
            features['stablecoin_30d_change'] = stablecoin.pct_change(30)
        
        if not features:
            logger.warning("No CryptoQuant data available. Check API key.")
            return pd.DataFrame()
        
        # Build DataFrame
        df = pd.DataFrame(features)
        df = df.resample('1D').last().ffill()
        
        # Add derived signals
        if 'exchange_flow_zscore' in df.columns:
            # Extreme inflow = bearish
            df['exchange_inflow_extreme'] = (df['exchange_flow_zscore'] > 2.0).astype(int)
            # Extreme outflow = bullish
            df['exchange_outflow_extreme'] = (df['exchange_flow_zscore'] < -2.0).astype(int)
        
        if 'exchange_reserve_30d_change' in df.columns:
            # Reserves falling = accumulation
            df['accumulation_signal'] = (df['exchange_reserve_30d_change'] < -0.05).astype(int)
        
        if 'miner_flow_ratio' in df.columns:
            # Miners selling heavily = caution
            df['miner_capitulation'] = (df['miner_flow_ratio'] > 2.0).astype(int)
        
        logger.info(f"CryptoQuant feature DataFrame built: {df.shape} ({df.index[0]} to {df.index[-1]})")
        return df
    
    def get_latest_onchain_scores(self) -> dict:
        """
        Composite on-chain score from CryptoQuant data
        Score: +1 = bullish, -1 = bearish, 0 = neutral
        """
        df = self.build_onchain_feature_df(days=60)
        if df.empty:
            return {"composite_score": 0.0, "available": False}
        
        latest = df.iloc[-1]
        score = 0.0
        count = 0
        
        # Exchange flow (most important)
        if 'exchange_flow_zscore' in latest.index:
            flow = latest['exchange_flow_zscore']
            # Negative flow (leaving exchanges) = bullish
            score += -1.0 if flow > 2.0 else (1.0 if flow < -2.0 else -flow / 2.0)
            count += 1
        
        # Exchange reserves
        if 'exchange_reserve_30d_change' in latest.index:
            reserve_change = latest['exchange_reserve_30d_change']
            # Falling reserves = bullish
            score += 1.0 if reserve_change < -0.05 else (-0.5 if reserve_change > 0.05 else 0)
            count += 1
        
        # Miner flows
        if 'miner_flow_ratio' in latest.index:
            miner = latest['miner_flow_ratio']
            # Low miner selling = bullish
            score += -0.5 if miner > 2.0 else (0.5 if miner < 0.5 else 0)
            count += 1
        
        # Stablecoin supply
        if 'stablecoin_30d_change' in latest.index:
            stable = latest['stablecoin_30d_change']
            # Rising stablecoin supply = more dry powder = bullish
            score += 0.5 if stable > 0.05 else (-0.3 if stable < -0.05 else 0)
            count += 1
        
        composite = score / max(count, 1)
        return {
            "composite_score": round(composite, 3),
            "available": True,
            "latest_data": latest.to_dict(),
            "source": "CryptoQuant"
        }


# ─────────────────────────────────────────────────────────────────────────────
# USAGE EXAMPLE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    
    logging.basicConfig(level=logging.INFO)
    load_dotenv()
    
    api_key = os.getenv('CRYPTOQUANT_API_KEY')
    
    if not api_key:
        print("\n⚠️  No CryptoQuant API key found in .env")
        print("Add: CRYPTOQUANT_API_KEY=your_key_here")
        print("Get free key at: https://cryptoquant.com\n")
    else:
        print("\n" + "="*60)
        print("Testing CryptoQuant API")
        print("="*60 + "\n")
        
        cq = CryptoQuantFreeTier(api_key)
        
        # Test composite score
        scores = cq.get_latest_onchain_scores()
        print(f"\nComposite Score: {scores.get('composite_score', 'N/A')}")
        print(f"Available: {scores.get('available', False)}")
        print(f"Source: {scores.get('source', 'N/A')}")
        
        if scores.get('latest_data'):
            print("\nLatest Metrics:")
            for key, value in scores['latest_data'].items():
                print(f"  {key}: {value:.4f}" if isinstance(value, float) else f"  {key}: {value}")
        
        print("\n" + "="*60)
        print("✅ CryptoQuant adapter ready to use")
        print("="*60 + "\n")
