"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          APEX-ML v2 — UPGRADED MAIN BOT                                      ║
║          Now integrates all 3 core edge modules:                             ║
║            Module 1: PositionSizer  → Cannot blow up on any streak          ║
║            Module 2: RegimeDetector → Reduces exposure before crashes       ║
║            Module 3: RuleEngine     → Emotion cannot interfere              ║
║            Module 4: DataFeeds      → Real on-chain data + honest backtest  ║
║                                                                              ║
║  ⚠️  PAPER TRADE MINIMUM 60 DAYS BEFORE ANY REAL CAPITAL ⚠️                ║
╚══════════════════════════════════════════════════════════════════════════════╝

SETUP:
    pip install -r requirements.txt
    Create .env with BINANCE_API_KEY_TESTNET/SECRET_TESTNET (and/or _MAINNET for live).
    BINANCE_TESTNET=1 for testnet (default), BINANCE_TESTNET=0 for mainnet.
"""

import os
from decimal import Decimal
from pathlib import Path
import time
import uuid
import logging
import warnings
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from dotenv import load_dotenv
import joblib

import ta
from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator
from ta.trend import EMAIndicator, MACD, ADXIndicator, IchimokuIndicator
from ta.volatility import BollingerBands, AverageTrueRange
from ta.volume import OnBalanceVolumeIndicator

from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing import RobustScaler
from sklearn.model_selection import TimeSeriesSplit
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import roc_auc_score
import xgboost as xgb

from colorama import init, Fore, Style
init(autoreset=True)
warnings.filterwarnings('ignore')

# ── Import our 3 core modules ────────────────────────────────────────────────
from position_sizer import PositionSizer, TradeStats, RiskOfRuinCalculator
from regime_detector import RegimeDetector, RegimeTransitionMonitor, Regime
from rule_engine import (
    RuleEngine, CircuitBreaker, RuleStatus, TradeAction,
    TradeRecord, SystemState
)
from data_feeds import WalkForwardBacktester, BacktestConfig
from exchange_adapters import get_exchange_adapter, BaseExchangeAdapter

load_dotenv()


# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────

class Config:
    # Exchange: binance (default) or moomoo
    EXCHANGE = (os.getenv("EXCHANGE", "binance") or "binance").strip().lower()

    # Binance: use separate keys for testnet vs mainnet (BINANCE_TESTNET picks which set).
    _testnet = os.getenv("BINANCE_TESTNET", "true").strip().lower() in ("1", "true", "yes")
    TESTNET  = _testnet
    if _testnet:
        API_KEY  = os.getenv("BINANCE_API_KEY_TESTNET", "") or os.getenv("BINANCE_API_KEY", "")
        SECRET   = os.getenv("BINANCE_SECRET_TESTNET", "") or os.getenv("BINANCE_SECRET", "")
        RSA_PRIVATE_KEY_PATH = os.getenv("BINANCE_RSA_PRIVATE_KEY_PATH_TESTNET", "") or os.getenv("BINANCE_RSA_PRIVATE_KEY_PATH", "")
    else:
        API_KEY  = os.getenv("BINANCE_API_KEY_MAINNET", "") or os.getenv("BINANCE_API_KEY", "")
        SECRET   = os.getenv("BINANCE_SECRET_MAINNET", "") or os.getenv("BINANCE_SECRET", "")
        RSA_PRIVATE_KEY_PATH = os.getenv("BINANCE_RSA_PRIVATE_KEY_PATH_MAINNET", "") or os.getenv("BINANCE_RSA_PRIVATE_KEY_PATH", "")
    RSA_PRIVATE_KEY_PASS = os.getenv("BINANCE_RSA_PRIVATE_KEY_PASS", "")

    # Moomoo (Futu OpenD)
    MOOMOO_OPEND_HOST = os.getenv("MOOMOO_OPEND_HOST", "127.0.0.1")
    MOOMOO_OPEND_PORT = int(os.getenv("MOOMOO_OPEND_PORT", "11111"))
    MOOMOO_PAPER = os.getenv("MOOMOO_PAPER", "1").strip().lower() in ("1", "true", "yes")

    # Assets — Binance: BTC/ETH; Moomoo: use MOOMOO_SYMBOLS or default US stocks
    _moomoo_symbols = os.getenv("MOOMOO_SYMBOLS", "")
    SYMBOLS  = [s.strip() for s in _moomoo_symbols.split(",") if s.strip()] if EXCHANGE == "moomoo" and _moomoo_symbols else (
        ["US.AAPL", "US.SPY"] if EXCHANGE == "moomoo" else ["BTCUSDT", "ETHUSDT"]
    )

    # Timeframes
    BASE_TF  = "4h"    # Primary signal timeframe
    MACRO_TF = "1d"    # Regime detection timeframe

    # Capital
    TOTAL_CAPITAL     = 1000.0   # Starting USDT

    # ML
    LOOKBACK_DAYS     = 730      # 2 years training data
    RETRAIN_INTERVAL  = 168      # Hours (7 days)
    PREDICTION_HORIZON = 5       # Predict 5 candles ahead (5×4h = 20 hours)
    TARGET_RETURN     = 0.015    # 1.5% target for binary label (was 3% — too rare)

    # Paths
    MODEL_DIR   = "models/"
    LOG_DIR     = "logs/"
    JOURNAL_PATH = "logs/trade_journal.json"

    # Feature sets
    ML_FEATURES = [
        # Trend
        'ema_ratio_20_50', 'ema_ratio_50_200', 'price_ema50_ratio',
        'price_ema200_ratio', 'adx', 'adx_diff', 'above_cloud', 'cloud_bullish',
        # Momentum
        'rsi_7', 'rsi_14', 'rsi_21', 'rsi_bull_div', 'rsi_bear_div',
        'macd_hist', 'macd_hist_change', 'macd_bullish', 'stoch_k',
        'stoch_bull', 'roc_5', 'roc_10', 'roc_20', 'williams_r',
        # Volatility
        'bb_width', 'bb_pct', 'bb_width_zs', 'bb_squeeze',
        'atr_pct', 'hv_7d', 'hv_30d', 'vol_regime',
        # Volume
        'vol_ratio_10', 'vol_ratio_30', 'obv_trend', 'above_vwap',
        'vwap_dist', 'buy_pressure',
        # Structure
        'body_size', 'upper_shadow', 'lower_shadow', 'bullish_candle',
        'bull_engulf', 'higher_high', 'higher_low', 'hh_hl_score',
        'near_fib_support',
        # On-chain (filled with 0 if unavailable — model learns to ignore when all 0)
        'mvrv_zscore', 'sopr', 'nupl', 'exchange_flow_zscore',
        'lth_supply_30d_change',
        # Funding rate (crypto-specific edge)
        'funding_rate', 'funding_zscore', 'funding_extreme_long',
        'funding_extreme_short',
    ]


# ─────────────────────────────────────────────────────────────────────────────
# FEATURE ENGINEERING
# ─────────────────────────────────────────────────────────────────────────────

class FeatureEngineer:
    """Computes all technical features. Same as v1 but now also merges on-chain data."""

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        c, h, l, v = df['close'], df['high'], df['low'], df['volume']

        # ── EMAs ──────────────────────────────────────────────────────────────
        for p in [9, 20, 50, 100, 200]:
            df[f'ema_{p}'] = EMAIndicator(c, window=p).ema_indicator()

        df['ema_ratio_20_50']   = df['ema_20']  / df['ema_50'].replace(0, np.nan)
        df['ema_ratio_50_200']  = df['ema_50']  / df['ema_200'].replace(0, np.nan)
        df['price_ema50_ratio'] = c / df['ema_50'].replace(0, np.nan)
        df['price_ema200_ratio']= c / df['ema_200'].replace(0, np.nan)

        # ── ADX ───────────────────────────────────────────────────────────────
        adx = ADXIndicator(h, l, c, window=14)
        df['adx']      = adx.adx()
        df['adx_pos']  = adx.adx_pos()
        df['adx_neg']  = adx.adx_neg()
        df['adx_diff'] = df['adx_pos'] - df['adx_neg']

        # ── Ichimoku ──────────────────────────────────────────────────────────
        ich = IchimokuIndicator(h, l, 9, 26, 52)
        df['ich_a'] = ich.ichimoku_a()
        df['ich_b'] = ich.ichimoku_b()
        df['above_cloud']   = ((c > df['ich_a'].shift(26)) & (c > df['ich_b'].shift(26))).astype(int)
        df['cloud_bullish'] = (df['ich_a'] > df['ich_b']).astype(int)

        # ── RSI ───────────────────────────────────────────────────────────────
        for p in [7, 14, 21]:
            df[f'rsi_{p}'] = RSIIndicator(c, window=p).rsi()

        df['rsi_14_3d_change'] = df['rsi_14'].diff(3)
        df['price_3d_change']  = c.pct_change(3)
        df['rsi_bull_div'] = ((df['price_3d_change'] < -0.02) & (df['rsi_14_3d_change'] > 0)).astype(int)
        df['rsi_bear_div'] = ((df['price_3d_change'] >  0.02) & (df['rsi_14_3d_change'] < 0)).astype(int)

        # ── MACD ──────────────────────────────────────────────────────────────
        m = MACD(c, 12, 26, 9)
        df['macd']          = m.macd()
        df['macd_signal']   = m.macd_signal()
        df['macd_hist']     = m.macd_diff()
        df['macd_hist_change'] = df['macd_hist'].diff()
        df['macd_bullish']  = (df['macd'] > df['macd_signal']).astype(int)

        # ── Stochastic ────────────────────────────────────────────────────────
        st = StochasticOscillator(h, l, c)
        df['stoch_k']    = st.stoch()
        df['stoch_d']    = st.stoch_signal()
        df['stoch_bull'] = ((df['stoch_k'] > df['stoch_d']) & (df['stoch_k'] < 80)).astype(int)

        # ── ROC / Williams R ──────────────────────────────────────────────────
        for p in [5, 10, 20, 60]:
            df[f'roc_{p}'] = c.pct_change(p)
        df['williams_r'] = WilliamsRIndicator(h, l, c, 14).williams_r()

        # ── Bollinger Bands ───────────────────────────────────────────────────
        bb = BollingerBands(c, 20, 2)
        df['bb_upper']   = bb.bollinger_hband()
        df['bb_lower']   = bb.bollinger_lband()
        df['bb_mid']     = bb.bollinger_mavg()
        df['bb_width']   = (df['bb_upper'] - df['bb_lower']) / df['bb_mid'].replace(0, np.nan)
        df['bb_pct']     = bb.bollinger_pband()
        df['bb_width_zs']= (df['bb_width'] - df['bb_width'].rolling(100).mean()) / \
                            df['bb_width'].rolling(100).std()
        df['bb_squeeze'] = (df['bb_width_zs'] < -1.0).astype(int)

        # ── ATR / Volatility ──────────────────────────────────────────────────
        df['atr']      = AverageTrueRange(h, l, c, 14).average_true_range()
        df['atr_pct']  = df['atr'] / c.replace(0, np.nan)
        df['hv_7d']    = c.pct_change().rolling(7).std()  * np.sqrt(365)
        df['hv_30d']   = c.pct_change().rolling(30).std() * np.sqrt(365)
        df['vol_regime']= df['hv_7d'] / df['hv_30d'].replace(0, np.nan)

        # ── Volume ────────────────────────────────────────────────────────────
        df['vol_sma_10']   = v.rolling(10).mean()
        df['vol_sma_30']   = v.rolling(30).mean()
        df['vol_ratio_10'] = v / df['vol_sma_10'].replace(0, np.nan)
        df['vol_ratio_30'] = v / df['vol_sma_30'].replace(0, np.nan)
        df['obv']          = OnBalanceVolumeIndicator(c, v).on_balance_volume()
        df['obv_ema20']    = df['obv'].ewm(span=20).mean()
        df['obv_trend']    = (df['obv'] > df['obv_ema20']).astype(int)
        df['vwap_20']      = (c * v).rolling(20).sum() / v.rolling(20).sum().replace(0, np.nan)
        df['above_vwap']   = (c > df['vwap_20']).astype(int)
        df['vwap_dist']    = (c - df['vwap_20']) / df['vwap_20'].replace(0, np.nan)

        if 'buy_sell_ratio' in df.columns:
            df['buy_pressure'] = df['buy_sell_ratio'].rolling(10).mean()
        else:
            df['buy_pressure'] = 0.5

        # ── Candlestick Structure ─────────────────────────────────────────────
        df['body_size']    = abs(c - df['open']) / df['open'].replace(0, np.nan)
        df['upper_shadow'] = (h - df[['close','open']].max(axis=1)) / df['open'].replace(0, np.nan)
        df['lower_shadow'] = (df[['close','open']].min(axis=1) - l) / df['open'].replace(0, np.nan)
        df['bullish_candle']= (c > df['open']).astype(int)
        df['bull_engulf']  = (
            (df['bullish_candle'] == 1) & (df['bullish_candle'].shift(1) == 0) &
            (c > df['open'].shift(1)) & (df['open'] < c.shift(1))
        ).astype(int)
        df['higher_high']  = (h > h.shift(1)).astype(int)
        df['higher_low']   = (l > l.shift(1)).astype(int)
        df['hh_hl_score']  = df['higher_high'].rolling(5).sum() + df['higher_low'].rolling(5).sum()

        rolling_max = c.rolling(50).max()
        rolling_min = c.rolling(50).min()
        fib_range   = rolling_max - rolling_min
        df['fib_0618']       = rolling_max - fib_range * 0.618
        df['near_fib_support'] = ((c >= df['fib_0618'] * 0.99) & (c <= df['fib_0618'] * 1.01)).astype(int)

        # ── On-chain placeholders (filled when data is available) ─────────────
        for col in ['mvrv_zscore', 'sopr', 'nupl', 'exchange_flow_zscore',
                    'lth_supply_30d_change']:
            if col not in df.columns:
                df[col] = 0.0   # Neutral — model learns to ignore when all zeros

        # ── Funding rate placeholders (filled from Binance Futures API) ───────
        for col in ['funding_rate', 'funding_zscore', 'funding_extreme_long',
                    'funding_extreme_short']:
            if col not in df.columns:
                df[col] = 0.0

        df = df.replace([np.inf, -np.inf], np.nan)
        return df

    def merge_onchain(self, df: pd.DataFrame, onchain_df: pd.DataFrame) -> pd.DataFrame:
        """Merge on-chain daily data into the OHLCV dataframe."""
        if onchain_df.empty:
            return df

        # Resample on-chain to match base timeframe
        df_daily = df.resample('1D').last()

        for col in onchain_df.columns:
            if col in ['mvrv_zscore', 'sopr', 'nupl', 'exchange_flow_zscore',
                       'lth_supply_30d_change', 'mvrv_buy_zone', 'mvrv_sell_zone',
                       'sopr_capitulation', 'nupl_buy_zone', 'nupl_sell_zone']:
                df[col] = onchain_df[col].reindex(df.index, method='ffill')

        return df

    def merge_funding_rates(self, df: pd.DataFrame, funding_df: pd.DataFrame) -> pd.DataFrame:
        """Merge funding rate data into OHLCV dataframe."""
        if funding_df.empty:
            return df

        for col in ['fundingRate', 'funding_zscore', 'funding_extreme_long', 'funding_extreme_short']:
            target_col = 'funding_rate' if col == 'fundingRate' else col
            if col in funding_df.columns:
                df[target_col] = funding_df[col].reindex(df.index, method='ffill').fillna(0)

        return df

    def add_target(self, df: pd.DataFrame, horizon: int = 5, threshold: float = 0.03) -> pd.DataFrame:
        df['future_return'] = df['close'].shift(-horizon) / df['close'] - 1
        df['target'] = (df['future_return'] > threshold).astype(int)
        return df


# ─────────────────────────────────────────────────────────────────────────────
# ML ENSEMBLE (Same as v1, now fed better data)
# ─────────────────────────────────────────────────────────────────────────────

class ApexMLEnsemble:
    """XGBoost + Random Forest + Gradient Boosting stacked ensemble."""

    def __init__(self):
        self.models: Dict = {}
        self.scalers: Dict = {}
        self.is_trained = False
        self.last_trained: Optional[datetime] = None
        os.makedirs(Config.MODEL_DIR, exist_ok=True)

    def _build(self) -> Dict:
        return {
            'xgb': xgb.XGBClassifier(
                n_estimators=400, max_depth=4, learning_rate=0.02,
                subsample=0.8, colsample_bytree=0.7, min_child_weight=5,
                reg_alpha=0.1, reg_lambda=1.5, eval_metric='auc',
                early_stopping_rounds=40, random_state=42, verbosity=0, n_jobs=-1
            ),
            'rf': CalibratedClassifierCV(
                RandomForestClassifier(
                    n_estimators=250, max_depth=7, min_samples_split=25,
                    min_samples_leaf=12, class_weight='balanced', random_state=42, n_jobs=-1
                ), method='isotonic', cv=3
            ),
            'gb': GradientBoostingClassifier(
                n_estimators=150, max_depth=3, learning_rate=0.05,
                subsample=0.8, min_samples_split=25, random_state=42
            ),
        }

    def train(self, df: pd.DataFrame, symbol: str) -> Dict:
        features = [f for f in Config.ML_FEATURES if f in df.columns]
        df_clean = df[features + ['target']].dropna()
        X = df_clean[features].values
        y = df_clean['target'].values

        if len(X) < 400:
            logging.getLogger("APEX_ML").warning(f"Insufficient data for {symbol}: {len(X)} rows")
            return {}

        self.scalers[symbol] = RobustScaler()
        Xs = self.scalers[symbol].fit_transform(X)

        tscv = TimeSeriesSplit(n_splits=5)
        fold_aucs = {name: [] for name in ['xgb', 'rf', 'gb']}

        for fold, (tr_idx, val_idx) in enumerate(tscv.split(Xs)):
            fold_models = self._build()
            for name, model in fold_models.items():
                if name == 'xgb':
                    model.fit(Xs[tr_idx], y[tr_idx],
                              eval_set=[(Xs[val_idx], y[val_idx])], verbose=False)
                else:
                    model.fit(Xs[tr_idx], y[tr_idx])
                auc = roc_auc_score(y[val_idx], model.predict_proba(Xs[val_idx])[:, 1])
                fold_aucs[name].append(auc)

        # Final training on full dataset
        self.models[symbol] = {}
        for name, model in self._build().items():
            split = int(len(Xs) * 0.9)
            if name == 'xgb':
                model.fit(Xs[:split], y[:split],
                          eval_set=[(Xs[split:], y[split:])], verbose=False)
            else:
                model.fit(Xs, y)
            self.models[symbol][name] = model

        self.is_trained    = True
        self.last_trained  = datetime.now(timezone.utc)
        self._save(symbol, features)

        mean_aucs = {n: np.mean(v) for n, v in fold_aucs.items()}
        logging.getLogger("APEX_ML").info(f"[{symbol}] Trained. AUCs: {mean_aucs}")
        return mean_aucs

    def predict(self, df: pd.DataFrame, symbol: str, regime: Regime) -> Tuple[float, Dict]:
        if symbol not in self.models:
            return 0.5, {}

        features = [f for f in Config.ML_FEATURES if f in df.columns]
        row = df[features].dropna()
        if row.empty:
            return 0.5, {}

        Xs = self.scalers[symbol].transform(row.iloc[-1:].values)

        probs = {}
        for name, model in self.models[symbol].items():
            probs[name] = model.predict_proba(Xs)[0][1]

        weights = {
            Regime.BULL:     {'xgb': 0.45, 'rf': 0.30, 'gb': 0.25},
            Regime.BEAR:     {'xgb': 0.35, 'rf': 0.40, 'gb': 0.25},
            Regime.SIDEWAYS: {'xgb': 0.33, 'rf': 0.34, 'gb': 0.33},
            Regime.CRISIS:   {'xgb': 0.33, 'rf': 0.34, 'gb': 0.33},
        }.get(regime, {'xgb': 0.4, 'rf': 0.3, 'gb': 0.3})

        ensemble = sum(probs.get(n, 0.5) * w for n, w in weights.items())

        if regime == Regime.CRISIS:
            ensemble = 0.5 + (ensemble - 0.5) * 0.2   # Collapse confidence in crisis

        return ensemble, probs

    def _save(self, symbol: str, features: List[str]):
        path = f"{Config.MODEL_DIR}{symbol}_v2.pkl"
        joblib.dump({
            'models': self.models[symbol], 'scaler': self.scalers[symbol],
            'features': features, 'trained': self.last_trained
        }, path)

    def load(self, symbol: str) -> bool:
        path = f"{Config.MODEL_DIR}{symbol}_v2.pkl"
        if not os.path.exists(path):
            return False
        d = joblib.load(path)
        self.models[symbol] = d['models']
        self.scalers[symbol] = d['scaler']
        self.last_trained = d.get('trained')
        self.is_trained = True
        return True


# ─────────────────────────────────────────────────────────────────────────────
# TECHNICAL SCORER (same as v1)
# ─────────────────────────────────────────────────────────────────────────────

def score_technical(df: pd.DataFrame) -> Tuple[float, int]:
    """Returns (normalized_score -1 to 1, bullish_signal_count)."""
    if len(df) < 50:
        return 0.0, 0
    latest = df.iloc[-1]
    score  = 0
    bullish_count = 0

    checks = [
        (latest['close'] > latest.get('ema_200', latest['close']), 1),
        (latest['close'] > latest.get('ema_50', latest['close']),  1),
        (latest.get('ema_50', 0) > latest.get('ema_200', 0),      1),
        (latest.get('above_vwap', 0) == 1,                         1),
        (40 < latest.get('rsi_14', 50) < 70,                       1),
        (latest.get('macd_bullish', 0) == 1,                       1),
        (latest.get('macd_hist_change', 0) > 0,                    0.5),
        (latest.get('rsi_bull_div', 0) == 1,                       1.5),
        (latest.get('stoch_bull', 0) == 1,                         0.5),
        (latest.get('obv_trend', 0) == 1,                          0.5),
        (latest.get('above_cloud', 0) == 1,                        1),
        (latest.get('vol_ratio_10', 1) > 1.3 and
         latest.get('bullish_candle', 0) == 1,                     1),
    ]

    for condition, weight in checks:
        if condition:
            score += weight
            bullish_count += 1
        else:
            score -= weight * 0.5

    max_score = sum(w for _, w in checks)
    normalized = score / max_score

    return max(-1.0, min(1.0, normalized)), bullish_count


# ─────────────────────────────────────────────────────────────────────────────
# MAIN BOT V2
# ─────────────────────────────────────────────────────────────────────────────

class ApexMLBotV2:
    """
    The upgraded bot tying all 3 core edge modules together.

    The 3 edges that actually make money, now properly implemented:

    EDGE 1 — Position sizing so conservative you can't blow up
             Handled by: PositionSizer with Kelly + drawdown + regime multipliers

    EDGE 2 — Regime detection that reduces exposure before crashes
             Handled by: RegimeDetector with 5 signal dimensions + transition monitoring

    EDGE 3 — Mechanical rule enforcement that removes emotion
             Handled by: RuleEngine + CircuitBreaker + TradeJournal
    """

    def __init__(self):
        self._print_banner()

        # ── Infrastructure ────────────────────────────────────────────────────
        os.makedirs(Config.MODEL_DIR, exist_ok=True)
        os.makedirs(Config.LOG_DIR, exist_ok=True)
        self._setup_logging()

        # Exchange adapter (Binance or Moomoo)
        self.exchange: BaseExchangeAdapter = get_exchange_adapter(Config)
        if Config.EXCHANGE == "binance":
            if Config.TESTNET:
                print(f"{Fore.YELLOW}  ⚠ TESTNET MODE{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}  🔴 LIVE TRADING MODE{Style.RESET_ALL}")
        else:
            print(f"{Fore.CYAN}  📱 MOOMOO MODE (Futu OpenD){Style.RESET_ALL}")

        # ── Core Modules (The 3 Edges) ────────────────────────────────────────
        self.sizer      = PositionSizer(
            portfolio_value=Config.TOTAL_CAPITAL,
            stats=TradeStats()
        )
        self.regime_det = RegimeDetector()
        self.regime_mon = RegimeTransitionMonitor(confirmation_bars=3)
        self.rules      = RuleEngine(journal_path=Config.JOURNAL_PATH)
        self.breaker    = CircuitBreaker()

        # ── Data and ML ───────────────────────────────────────────────────────
        self.fe      = FeatureEngineer()
        self.ml      = ApexMLEnsemble()
        self.funding = self.exchange.get_funding_feed()  # None for Moomoo (stocks)

        # ── State ─────────────────────────────────────────────────────────────
        self.open_positions: Dict = {}
        self.current_capital      = Config.TOTAL_CAPITAL
        self.dry_run              = True    # Start as dry run — change after validation
        self._trained_symbols: set = set()

        logging.getLogger("APEX_ML").info("ApexMLBotV2 initialized")

    def get_data(self, symbol: str, interval: str = Config.BASE_TF,
                 days: int = 730) -> pd.DataFrame:
        """Fetch OHLCV data from the configured exchange (Binance or Moomoo)."""
        return self.exchange.get_data(symbol, interval, days)

    def _get_onchain_data(self, days: int = 365) -> pd.DataFrame:
        """On-chain data disabled — algorithm uses Binance API only (OHLCV + optional funding)."""
        return pd.DataFrame()

    def _get_onchain_scores(self) -> dict:
        """On-chain scoring disabled — neutral so signal uses only technical + ML."""
        return {'composite_score': 0.0, 'available': False}

    def initialize(self, force_retrain: bool = False):
        """
        Initialize and train models for all configured symbols.
        Enriches training data with on-chain and funding rate data.
        """
        log = logging.getLogger("APEX_ML")
        log.info("=== INITIALIZATION START ===")

        for symbol in Config.SYMBOLS:
            # Try to load existing model
            if not force_retrain and self.ml.load(symbol):
                hours = (datetime.now(timezone.utc) - self.ml.last_trained).total_seconds() / 3600
                if hours < Config.RETRAIN_INTERVAL:
                    log.info(f"[{symbol}] Using saved model ({hours:.0f}h old)")
                    self._trained_symbols.add(symbol)
                    continue

            log.info(f"[{symbol}] Training new model...")

            # Fetch OHLCV
            df = self.get_data(symbol, Config.BASE_TF, Config.LOOKBACK_DAYS)

            # Merge on-chain data from available providers
            onchain_df = self._get_onchain_data(days=Config.LOOKBACK_DAYS)
            df = self.fe.merge_onchain(df, onchain_df)

            # Merge funding rates — only on Binance (Futures); skip for Moomoo/stocks
            if self.funding and not Config.TESTNET:
                try:
                    funding_df = self.funding.get_funding_rate_history(symbol, days=Config.LOOKBACK_DAYS)
                    df = self.fe.merge_funding_rates(df, funding_df)
                except Exception as e:
                    log.warning(f"Funding rate unavailable for {symbol}: {e}")
            elif not self.funding:
                log.info(f"[{symbol}] Skipping funding rates (not available for this exchange)")
            else:
                log.info(f"[{symbol}] Skipping funding rates (not available on testnet Spot API)")

            # Compute all technical features
            df = self.fe.compute(df)
            df = self.fe.add_target(df, Config.PREDICTION_HORIZON, Config.TARGET_RETURN)

            # Train
            metrics = self.ml.train(df, symbol)
            self._trained_symbols.add(symbol)

            log.info(f"[{symbol}] Training complete: {metrics}")

        log.info("=== INITIALIZATION COMPLETE ===")

    def generate_signal(self, symbol: str) -> Optional[Dict]:
        """
        Core signal generation loop for one symbol.

        Pipeline:
        1. Get fresh data + on-chain + funding
        2. Detect regime (Edge 2)
        3. Get ML prediction
        4. Score technical indicators
        5. Combine into final signal
        6. Run Rule Engine checks (Edge 3)
        7. Calculate position size (Edge 1)
        8. Return full signal dict or None
        """
        log = logging.getLogger("APEX_ML")

        # ── Circuit breaker check ──────────────────────────────────────────────
        if self.breaker.is_tripped:
            if not self.breaker.reset():
                log.warning(f"Circuit breaker active: {self.breaker.status}")
                return None

        # ── Fetch data ─────────────────────────────────────────────────────────
        df = self.get_data(symbol, Config.BASE_TF, days=365)
        df = self.fe.compute(df)

        # Merge fresh on-chain data from available providers
        onchain_df = self._get_onchain_data(days=60)
        df = self.fe.merge_onchain(df, onchain_df)

        # Merge fresh funding rates — only on Binance (Futures); Moomoo/stocks use 0
        funding_rate = 0.0
        if self.funding and not Config.TESTNET:
            try:
                funding_df = self.funding.get_funding_rate_history(symbol, days=30)
                df = self.fe.merge_funding_rates(df, funding_df)
                funding_rate = self.funding.get_current_funding_rate(symbol)
            except Exception:
                pass

        current_price = float(df['close'].iloc[-1])
        atr           = float(df['atr'].iloc[-1]) if 'atr' in df.columns else current_price * 0.02

        # ── EDGE 2: Regime Detection ────────────────────────────────────────────
        regime_result = self.regime_det.detect(df, funding_rate=funding_rate)
        regime        = regime_result.regime

        # Monitor for regime transitions
        transition_event = self.regime_mon.update(regime_result)
        if transition_event:
            log.warning(f"🔔 {transition_event} — review positions for {symbol}")

        # ── ML Prediction ──────────────────────────────────────────────────────
        if symbol in self._trained_symbols:
            ml_prob, model_probs = self.ml.predict(df, symbol, regime)
        else:
            ml_prob, model_probs = 0.5, {}

        # ── Technical Score ────────────────────────────────────────────────────
        tech_score, confluence_count = score_technical(df)
        tech_prob = (tech_score + 1) / 2   # Convert [-1,1] → [0,1]

        # ── Combined Signal ────────────────────────────────────────────────────
        ml_weight = {
            Regime.BULL:     0.65,
            Regime.BEAR:     0.65,
            Regime.SIDEWAYS: 0.45,
            Regime.CRISIS:   0.30,
        }.get(regime, 0.55)

        combined = ml_prob * ml_weight + tech_prob * (1 - ml_weight)

        # ── On-chain overlay ────────────────────────────────────────────────────
        onchain_scores = self._get_onchain_scores()
        onchain_adj = onchain_scores.get('composite_score', 0.0) * 0.1
        combined = max(0.0, min(1.0, combined + onchain_adj))

        # ── Determine signal direction ─────────────────────────────────────────
        buy_signal  = combined >= 0.55   # Lowered from 0.62 — matches backtest threshold
        sell_signal = combined <= 0.40   # Raised from 0.35 — tighter exit
        action = None

        if buy_signal:
            action = TradeAction.ENTER_LONG
        elif sell_signal and symbol in self.open_positions:
            action = TradeAction.EXIT_LONG

        if action is None:
            return {
                "symbol": symbol, "action": "HOLD", "combined_prob": combined,
                "regime": regime.value, "reasoning": f"Probability {combined:.3f} in neutral zone"
            }

        # ── Calculate stops ────────────────────────────────────────────────────
        stop_loss  = current_price * (1 - max(0.05, atr / current_price * 2))
        tp1        = current_price * 1.15
        tp2        = current_price * 1.30

        # ── EDGE 1: Position Sizing ─────────────────────────────────────────────
        open_value = sum(p.get('value', 0) for p in self.open_positions.values())
        sizing = self.sizer.calculate(
            symbol               = symbol,
            regime               = regime.value,
            ml_confidence        = combined,
            atr                  = atr,
            current_price        = current_price,
            stop_loss_price      = stop_loss,
            open_positions_value = open_value,
        )

        # ── EDGE 3: Rule Engine ─────────────────────────────────────────────────
        state = SystemState(
            portfolio_value        = self.current_capital,
            peak_portfolio_value   = self.sizer._peak_value,
            cash_balance           = self.current_capital - open_value,
            open_positions         = self.open_positions,
            consecutive_losses     = self.sizer.stats.consecutive_losses,
            total_trades_today     = 0,     # Wire up from journal in production
            total_trades_this_week = 0,
        )

        rule_result = self.rules.check_trade(
            action              = action,
            symbol              = symbol,
            state               = state,
            entry_price         = current_price,
            stop_loss           = stop_loss,
            take_profit_1       = tp1,
            take_profit_2       = tp2,
            ml_confidence       = combined,
            regime              = regime.value,
            confluence_count    = confluence_count,
            adx                 = float(df['adx'].iloc[-1]) if 'adx' in df.columns else 25,
            proposed_size_pct   = sizing.final_pct,
        )

        # ── Circuit breaker check ──────────────────────────────────────────────
        should_trip, trip_reason = self.breaker.check(state, ml_prob)
        if should_trip:
            self.breaker.trip(trip_reason, auto_reset_hours=48)
            return {"symbol": symbol, "action": "CIRCUIT_BREAKER", "reason": trip_reason}

        # ── Final decision ─────────────────────────────────────────────────────
        return {
            "symbol":          symbol,
            "action":          action.value if rule_result.is_allowed else "BLOCKED",
            "combined_prob":   round(combined, 4),
            "ml_prob":         round(ml_prob, 4),
            "tech_score":      round(tech_score, 4),
            "onchain_adj":     round(onchain_adj, 4),
            "regime":          regime.value,
            "regime_confidence": round(regime_result.confidence, 3),
            "transition_risk": round(regime_result.transition_risk, 3),
            "confluence":      confluence_count,
            "entry_price":     current_price if rule_result.is_allowed else None,
            "stop_loss":       round(stop_loss, 4) if rule_result.is_allowed else None,
            "take_profit_1":   round(tp1, 4) if rule_result.is_allowed else None,
            "take_profit_2":   round(tp2, 4) if rule_result.is_allowed else None,
            "position_size":   f"{sizing.final_pct:.2%}",
            "position_dollars":f"${self.current_capital * sizing.final_pct:.2f}",
            "max_loss":        f"${sizing.max_loss_dollars:.2f}",
            "rule_status":     rule_result.overall_status.value,
            "blocking_rules":  rule_result.blocking_rules,
            "warnings":        rule_result.warnings,
            "sizing_breakdown":sizing.reasoning,
            "model_probs":     {k: round(v, 4) for k, v in model_probs.items()},
        }

    def run_one_cycle(self):
        """Run signal generation for all symbols."""
        print(f"\n{Fore.CYAN}{'─'*70}")
        print(f"  APEX-ML v2 · {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC")
        print(f"  Portfolio: ${self.current_capital:,.2f} | "
              f"Drawdown: {self.sizer.stats.current_drawdown:.1%} | "
              f"CB: {self.breaker.status}")
        print(f"{'─'*70}{Style.RESET_ALL}")

        for symbol in Config.SYMBOLS:
            try:
                signal = self.generate_signal(symbol)
                if signal:
                    self._print_signal(signal)
                    if signal.get('action') == TradeAction.ENTER_LONG.value and not self.dry_run:
                        self._execute_buy(signal)
            except Exception as e:
                logging.getLogger("APEX_ML").error(f"Error on {symbol}: {e}", exc_info=True)

    def run_walk_forward_backtest(self, symbol: str = "BTCUSDT") -> Dict:
        """
        Run the walk-forward backtest to validate strategy before going live.
        This MUST pass before enabling live trading.
        """
        log = logging.getLogger("APEX_ML")
        log.info(f"\nStarting walk-forward backtest for {symbol}...")

        df = self.get_data(symbol, Config.BASE_TF, Config.LOOKBACK_DAYS)
        df = self.fe.compute(df)
        df = self.fe.add_target(df, Config.PREDICTION_HORIZON, Config.TARGET_RETURN)

        def signal_fn(train_df: pd.DataFrame, test_df: pd.DataFrame) -> pd.Series:
            """Signal function for walk-forward validation."""
            features = [f for f in Config.ML_FEATURES if f in train_df.columns]
            train_clean = train_df[features + ['target']].dropna()
            if len(train_clean) < 200:
                return pd.Series(0.5, index=test_df.index)

            X_train = train_clean[features].values
            y_train = train_clean['target'].values

            scaler = RobustScaler()
            X_scaled = scaler.fit_transform(X_train)

            model = xgb.XGBClassifier(
                n_estimators=200, max_depth=4, learning_rate=0.03,
                subsample=0.8, colsample_bytree=0.7,
                eval_metric='auc', random_state=42, verbosity=0
            )
            split = int(len(X_scaled) * 0.9)
            model.fit(X_scaled[:split], y_train[:split],
                      eval_set=[(X_scaled[split:], y_train[split:])], verbose=False)

            # Generate test predictions
            test_clean = test_df[features].dropna()
            X_test = scaler.transform(test_clean.values)
            probs  = model.predict_proba(X_test)[:, 1]
            return pd.Series(probs, index=test_clean.index)

        config = BacktestConfig(
            maker_fee=0.001, taker_fee=0.001, slippage_pct=0.0005,
            initial_capital=Config.TOTAL_CAPITAL,
            train_window_days=365, test_window_days=90,
        )
        bt = WalkForwardBacktester(config)
        return bt.run_walk_forward(df, signal_fn, label=f"APEX-ML-v2 {symbol}")

    def _execute_buy(self, signal: Dict):
        """Execute a buy order via the configured exchange adapter."""
        symbol       = signal['symbol']
        entry_price  = signal['entry_price']
        size_pct_str = signal['position_size']
        size_pct     = float(size_pct_str.strip('%')) / 100

        position_usdt = self.current_capital * size_pct
        quantity      = position_usdt / entry_price if entry_price else 0

        log = logging.getLogger("APEX_ML")

        # Round to exchange rules (lot size / min notional or shares)
        info = self.exchange.get_symbol_info(symbol)
        step = info.get("step_size", 1e-8)
        min_qty = info.get("min_qty", 0.0)
        min_notional = info.get("min_notional", 0.0)
        if step > 0:
            q = float((Decimal(str(quantity)) // Decimal(str(step))) * Decimal(str(step)))
            quantity = max(q, min_qty)
        if min_notional and entry_price and quantity * entry_price < min_notional:
            quantity = max(quantity, min_notional / entry_price)
            if step > 0:
                quantity = float((Decimal(str(quantity)) // Decimal(str(step))) * Decimal(str(step)))
            quantity = max(quantity, min_qty)
        quantity = round(quantity, 8)

        result = self.exchange.place_buy_order(
            symbol=symbol,
            quantity=quantity,
            reference_price=entry_price,
            dry_run=self.dry_run,
        )
        if not result:
            log.error(f"Order failed for {symbol}")
            return
        if result.get("dry_run"):
            log.info(f"DRY RUN: would BUY {symbol} qty={quantity:.6f} @ ~${entry_price:.2f}")
            return
        log.info(f"✅ BUY executed: {symbol} qty={quantity:.6f} @ ~${entry_price:.2f}")
        if Config.EXCHANGE == "binance":
            if Config.TESTNET:
                print(f"{Fore.GREEN}  📤 ORDER PLACED (TESTNET): BUY {symbol} qty={quantity:.6f} — testnet.binance.vision{Style.RESET_ALL}")
            else:
                print(f"{Fore.GREEN}  📤 ORDER PLACED (LIVE): BUY {symbol} qty={quantity:.6f}{Style.RESET_ALL}")
        else:
            print(f"{Fore.GREEN}  📤 ORDER PLACED (MOOMOO): BUY {symbol} qty={quantity:.0f}{Style.RESET_ALL}")

        # Record in journal
        trade = TradeRecord(
            id             = str(uuid.uuid4())[:8],
            symbol         = symbol,
            action         = "ENTER_LONG",
            entry_price    = entry_price,
            entry_time     = datetime.now(timezone.utc).isoformat(),
            entry_size_pct = size_pct,
            stop_loss      = signal['stop_loss'],
            take_profit_1  = signal['take_profit_1'],
            take_profit_2  = signal['take_profit_2'],
            regime_at_entry= signal['regime'],
            ml_confidence  = signal['combined_prob'],
        )
        self.rules.open_trade(trade)
        self.open_positions[symbol] = {
            "trade_id":    trade.id,
            "entry_price": entry_price,
            "quantity":    quantity,
            "stop_loss":   signal['stop_loss'],
            "tp1":         signal['take_profit_1'],
            "tp2":         signal['take_profit_2'],
            "value":       position_usdt,
        }

    def _print_signal(self, sig: Dict):
        action = sig.get('action', 'HOLD')
        color  = {
            'ENTER_LONG': Fore.GREEN, 'EXIT_LONG':  Fore.RED,
            'HOLD':       Fore.WHITE, 'BLOCKED':    Fore.YELLOW,
            'CIRCUIT_BREAKER': Fore.MAGENTA,
        }.get(action, Fore.WHITE)

        print(f"\n{color}  {sig['symbol']:<12} {action:<15} "
              f"prob={sig.get('combined_prob', 0):.3f}  "
              f"regime={sig.get('regime','?')}({sig.get('regime_confidence', 0):.2f})  "
              f"size={sig.get('position_size','N/A')}")

        if sig.get('blocking_rules'):
            for r in sig['blocking_rules']:
                print(f"{Fore.RED}    ⛔ {r}{Style.RESET_ALL}")

        if sig.get('warnings'):
            for w in sig['warnings']:
                print(f"{Fore.YELLOW}    ⚠️  {w}{Style.RESET_ALL}")

    def _print_banner(self):
        print(f"\n{Fore.CYAN}{'═'*70}")
        print(f"  APEX-ML v2 — THE 3-EDGE SYSTEM")
        print(f"  Edge 1: Size so small you CAN'T blow up")
        print(f"  Edge 2: Detect regime BEFORE crashes hit")
        print(f"  Edge 3: Rules enforced in code — emotion blocked")
        print(f"{'═'*70}{Style.RESET_ALL}\n")

    def _setup_logging(self):
        os.makedirs(Config.LOG_DIR, exist_ok=True)
        log = logging.getLogger("APEX_ML")
        log.setLevel(logging.INFO)
        # Prevent propagation to root logger — stops duplicate messages
        log.propagate = False
        if not log.handlers:
            fh = logging.FileHandler(f"{Config.LOG_DIR}apex_ml_v2.log")
            fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            ch = logging.StreamHandler()
            ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            log.addHandler(fh)
            log.addHandler(ch)


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main():
    """
    USAGE GUIDE:
    ─────────────────────────────────────────────────────
    Step 1 — Run walk-forward backtest (ALWAYS FIRST):
        bot = ApexMLBotV2()
        bot.initialize()
        results = bot.run_walk_forward_backtest("BTCUSDT")
        # Check: deploy_recommended == ✅ YES before proceeding

    Step 2 — Paper trade for 60+ days:
        bot = ApexMLBotV2()
        bot.initialize()
        bot.dry_run = True    # Default
        bot.run_one_cycle()   # Or: schedule every 4 hours

    Step 3 — Live trading (only after Step 2 validates):
        bot.dry_run = False
        bot.run_one_cycle()
    ─────────────────────────────────────────────────────
    """
    bot = ApexMLBotV2()

    # STEP 1: Initialize models
    bot.initialize(force_retrain=False)

    # STEP 2: Validate with walk-forward backtest before going live
    print(f"\n{Fore.YELLOW}Running walk-forward backtest...{Style.RESET_ALL}")
    for symbol in Config.SYMBOLS[:1]:  # Start with BTC only
        results = bot.run_walk_forward_backtest(symbol)
        print(f"\n{'─'*50}")
        print(f"BACKTEST RESULT: {results.get('deploy_recommended', 'N/A')}")
        print(f"Avg Win Rate:    {results.get('avg_win_rate', 'N/A')}")
        print(f"Avg Sharpe:      {results.get('avg_sharpe', 'N/A')}")
        print(f"Compound Return: {results.get('compound_return', 'N/A')}")
        print(f"Worst DD:        {results.get('worst_window_dd', 'N/A')}")
        print(f"{'─'*50}")

    # STEP 3: Run signal cycle
    print(f"\n{Fore.CYAN}Running signal cycle...{Style.RESET_ALL}")
    bot.run_one_cycle()

    # Performance summary
    print(f"\n{Fore.YELLOW}System Summary:{Style.RESET_ALL}")
    print(f"  Position Sizer: {bot.sizer.get_stats_summary()}")
    print(f"  Circuit Breaker: {bot.breaker.status}")
    print(f"  Trade Performance:")
    for k, v in bot.rules.get_performance_summary().items():
        if k not in ['per_window', 'by_regime', 'error']:
            print(f"    {k}: {v}")

    print(f"\n{Fore.GREEN}✅ System running in DRY RUN mode. No real trades placed.")
    print(f"   Set bot.dry_run = False only after extensive paper trading.{Style.RESET_ALL}\n")


if __name__ == "__main__":
    main()
