"""جلب بيانات الشموع (Open/High/Low/Close/Volume)."""

import threading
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


SPOT_HOSTS = ("https://api.binance.com", "https://data-api.binance.vision")


def _get_json(url: str, timeout: float = 10):
    import json
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "nexus-trade"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _rows_to_df(rows: list) -> pd.DataFrame:
    df = pd.DataFrame([row[:6] for row in rows], columns=["time", "open", "high", "low", "close", "volume"])
    df[["open", "high", "low", "close", "volume"]] = df[["open", "high", "low", "close", "volume"]].astype(float)
    df["time"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    return df.set_index("time")


def _from_binance(asset: Asset, timeframe: str, limit: int = 400) -> pd.DataFrame:
    """شموع Binance Spot مباشرة من الـ REST (طلب واحد خفيف).
    قبل كده كنا بنستخدم ccxt، وده كان بينزّل قايمة كل أسواق Binance (ميجات) مع كل طلب: أكبر سبب للبطء."""
    pair = asset.source_symbol.replace("/", "")
    last = None
    for host in SPOT_HOSTS:
        try:
            rows = _get_json(f"{host}/api/v3/klines?symbol={pair}&interval={timeframe}&limit={limit}")
            if rows:
                return _rows_to_df(rows)
            last = RuntimeError(f"مفيش بيانات لـ {asset.key} على Binance")
        except Exception as e:  # noqa: BLE001 - نجرب السيرفر التاني
            last = e
    raise last or RuntimeError(f"مفيش بيانات لـ {asset.key} على Binance")


FAPI = "https://fapi.binance.com/fapi/v1/klines"


def _from_binance_futures(symbol: str, timeframe: str, limit: int = 400) -> pd.DataFrame:
    """الذهب/الفضة/البترول لحظي من عقود Binance الدائمة (مصدر سعر بس)."""
    rows = _get_json(f"{FAPI}?symbol={symbol}&interval={timeframe}&limit={limit}", timeout=15)
    if not rows:
        raise RuntimeError(f"مفيش بيانات لـ {symbol}")
    return _rows_to_df(rows)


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


_locks: dict[tuple[str, str], "threading.Lock"] = {}
_locks_guard = threading.Lock()


def get_candles(asset: Asset, timeframe: str = "1d") -> pd.DataFrame:
    """أسعار حقيقية من السوق. آخر شمعة هي الشمعة الحالية (لسه بتتحرك)."""
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"الفريم لازم يكون واحد من: {', '.join(TIMEFRAMES)}")
    key = (asset.source_symbol, timeframe)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:  # لو كذا جزء طلب نفس الشموع في نفس الوقت: طلب واحد بس للسيرفر
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
        df = _fetch(asset, timeframe)
        _cache[key] = (time.time(), df)
    return df


def map_parallel(fn, items: list, workers: int = 8) -> list:
    """شغّل fn على كل عنصر بالتوازي (طلبات الشبكة بتستنى، فالتوازي بيوفر وقت كبير).
    بيرجع [(item, result, error)] بنفس الترتيب."""
    from concurrent.futures import ThreadPoolExecutor

    def one(x):
        try:
            return x, fn(x), None
        except Exception as e:  # noqa: BLE001
            return x, None, e

    if len(items) <= 1:
        return [one(x) for x in items]
    with ThreadPoolExecutor(max_workers=min(workers, len(items))) as ex:
        return list(ex.map(one, items))
