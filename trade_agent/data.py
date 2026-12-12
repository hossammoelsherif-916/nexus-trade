"""جلب بيانات الشموع (Open/High/Low/Close/Volume)."""

import time

import pandas as pd

from .assets import COMMODITY_FEEDS, Asset

# الفريمات المتاحة. للمبتدئ: اليومي (1d) هو الأنسب والأهدى.
TIMEFRAMES = {
    "1m": "دقيقة", "5m": "5 دقايق", "15m": "ربع ساعة", "30m": "نص ساعة",
    "1h": "ساعة", "4h": "4 ساعات", "1d": "يومي", "1w": "أسبوعي",
}

_YF_INTERVAL = {
    "1m": ("1m", "5d"), "5m": ("5m", "30d"), "15m": ("15m", "60d"), "30m": ("30m", "60d"),
    "1h": ("60m", "60d"), "4h": ("60m", "180d"), "1d": ("1d", "2y"), "1w": ("1wk", "10y"),
}


def _from_yahoo(asset: Asset, timeframe: str) -> pd.DataFrame:
    import yfinance as yf

    interval, period = _YF_INTERVAL[timeframe]
    df = yf.Ticker(asset.source_symbol).history(period=period, interval=interval, auto_adjust=False)
    if df.empty:
        raise RuntimeError(f"مفيش بيانات لـ {asset.name_ar} دلوقتي")
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    if timeframe == "4h":
        df = df.resample("4h").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
        ).dropna()
    return df


def _from_binance(asset: Asset, timeframe: str, limit: int = 400) -> pd.DataFrame:
    import ccxt

    ex = ccxt.binance({"enableRateLimit": True})
    rows = ex.fetch_ohlcv(asset.source_symbol, timeframe=timeframe, limit=limit)
    if not rows:
        raise RuntimeError(f"مفيش بيانات لـ {asset.key} على Binance")
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])
    df["time"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    return df.set_index("time")


FAPI = "https://fapi.binance.com/fapi/v1/klines"


def _from_binance_futures(symbol: str, timeframe: str, limit: int = 400) -> pd.DataFrame:
    """الذهب/الفضة/البترول لحظي من عقود Binance الدائمة (مصدر سعر بس)."""
    import json
    import urllib.request

    url = f"{FAPI}?symbol={symbol}&interval={timeframe}&limit={limit}"
    with urllib.request.urlopen(url, timeout=15) as r:
        rows = json.load(r)
    if not rows:
        raise RuntimeError(f"مفيش بيانات لـ {symbol}")
    df = pd.DataFrame([row[:6] for row in rows], columns=["time", "open", "high", "low", "close", "volume"])
    df[["open", "high", "low", "close", "volume"]] = df[["open", "high", "low", "close", "volume"]].astype(float)
    df["time"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    return df.set_index("time")


def _crypto_fallback(asset: Asset, timeframe: str) -> pd.DataFrame:
    """لو Binance مش متاحة في بلدك، نجرب Yahoo (مثلاً BTC-USD)."""
    alt = Asset(asset.key, asset.name_ar, "crypto", f"{asset.key}-USD")
    return _from_yahoo(alt, timeframe)


CACHE_SECONDS = 15  # الأرقام بتتحدث لوحدها، والشارتات نفسها لحظية بالـ WebSocket
_cache: dict[tuple[str, str], tuple[float, pd.DataFrame]] = {}


def clear_cache() -> None:
    _cache.clear()


def _fetch(asset: Asset, timeframe: str) -> pd.DataFrame:
    if asset.kind == "commodity":
        feed = COMMODITY_FEEDS.get(asset.key)
        if feed:
            try:
                return _from_binance_futures(feed[1], timeframe)
            except Exception:
                pass
        return _from_yahoo(asset, timeframe)
    try:
        return _from_binance(asset, timeframe)
    except Exception:
        return _crypto_fallback(asset, timeframe)


def get_candles(asset: Asset, timeframe: str = "1d") -> pd.DataFrame:
    """أسعار حقيقية من السوق. آخر شمعة هي الشمعة الحالية (لسه بتتحرك)."""
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"الفريم لازم يكون واحد من: {', '.join(TIMEFRAMES)}")
    key = (asset.source_symbol, timeframe)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    df = _fetch(asset, timeframe)
    _cache[key] = (time.time(), df)
    return df
