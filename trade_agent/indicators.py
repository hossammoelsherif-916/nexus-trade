"""المؤشرات الفنية الأساسية بس، عشان منتوهش.

- EMA (المتوسط المتحرك): بيوضح الاتجاه.
- RSI: بيوضح هل السعر طالع بزيادة (تشبع شراء) ولا نازل بزيادة (تشبع بيع).
- ATR: متوسط حركة السعر في الشمعة، بنستخدمه نحدد وقف الخسارة.
- الدعم والمقاومة: أقرب قاع وقمة مهمين.
"""

import pandas as pd


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    return (100 - 100 / (1 + rs)).fillna(100)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def support_resistance(df: pd.DataFrame, lookback: int = 60) -> tuple[float, float]:
    """أقرب دعم تحت السعر وأقرب مقاومة فوقه، من القمم والقيعان المحلية."""
    recent = df.tail(lookback)
    price = float(recent["close"].iloc[-1])
    highs, lows = recent["high"], recent["low"]
    swing_highs = highs[(highs == highs.rolling(5, center=True).max())]
    swing_lows = lows[(lows == lows.rolling(5, center=True).min())]
    above = swing_highs[swing_highs > price]
    below = swing_lows[swing_lows < price]
    resistance = float(above.min()) if not above.empty else float(highs.max())
    support = float(below.max()) if not below.empty else float(lows.min())
    return support, resistance


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[pd.Series, pd.Series]:
    """MACD: الفرق بين متوسطين سريع وبطيء. لو الخط فوق خط الإشارة = زخم صاعد."""
    line = ema(close, fast) - ema(close, slow)
    return line, ema(line, signal)


def add_all(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["ema20"] = ema(out["close"], 20)
    out["ema50"] = ema(out["close"], 50)
    out["ema200"] = ema(out["close"], 200)
    out["rsi"] = rsi(out["close"])
    out["atr"] = atr(out)
    out["macd"], out["macd_signal"] = macd(out["close"])
    return out
