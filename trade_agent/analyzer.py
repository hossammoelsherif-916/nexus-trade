"""الأداة 1: المحلل. بيقولك حالة السوق بكلام بسيط."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import indicators as ind
from .assets import Asset, resolve
from .data import get_candles


@dataclass
class Analysis:
    symbol: str
    name_ar: str
    timeframe: str
    price: float
    trend: str            # "صاعد" / "هابط" / "عرضي"
    rsi: float
    rsi_state: str
    volatility_pct: float  # متوسط حركة الشمعة كنسبة من السعر
    atr: float
    support: float
    resistance: float
    ema20: float
    ema50: float
    ema200: float
    change_pct: float      # التغير في آخر 10 شموع
    score: int             # من -100 (ضعيف جدًا) لـ +100 (قوي جدًا)
    higher_tf_up: bool = False   # الاتجاه على الفريم الأكبر صاعد؟
    volume_ok: bool | None = None  # الحجم كويس؟ (None = مفيش بيانات حجم)
    macd_up: bool = False  # MACD فوق خط الإشارة؟
    notes: list[str] = field(default_factory=list)
    candles: pd.DataFrame | None = field(default=None, repr=False)  # الشموع مع المؤشرات (للشارت)

    @property
    def score_label(self) -> str:
        if self.score >= 50:
            return "قوي"
        if self.score >= 15:
            return "إيجابي"
        if self.score > -15:
            return "محايد"
        if self.score > -50:
            return "سلبي"
        return "ضعيف جدًا"


def _fmt(x: float) -> str:
    if x >= 1000:
        return f"{x:,.0f}"
    if x >= 1:
        return f"{x:,.2f}"
    return f"{x:.6g}"


def analyze_df(df: pd.DataFrame, asset: Asset, timeframe: str = "1d") -> Analysis:
    if len(df) < 60:
        raise ValueError("البيانات قليلة جدًا عشان نحلل (محتاجين 60 شمعة على الأقل)")
    d = ind.add_all(df)
    last = d.iloc[-1]
    price = float(last["close"])
    e20, e50, e200 = float(last["ema20"]), float(last["ema50"]), float(last["ema200"])
    r = float(last["rsi"])
    a = float(last["atr"])
    support, resistance = ind.support_resistance(d)
    change = (price / float(d["close"].iloc[-11]) - 1) * 100

    score = 0
    score += 20 if price > e50 else -20
    score += 20 if e20 > e50 else -20
    score += 25 if e50 > e200 else -25
    score += 10 if price > e20 else -10
    if r > 70:
        score -= 15
    elif r < 30:
        score -= 10
    elif 50 <= r <= 65:
        score += 10
    score += max(-15, min(15, int(change)))
    score = max(-100, min(100, score))

    if price > e50 and e20 > e50:
        trend = "صاعد"
    elif price < e50 and e20 < e50:
        trend = "هابط"
    else:
        trend = "عرضي"

    if r >= 70:
        rsi_state = "تشبع شراء (السعر طلع كتير وممكن يهدى أو يصحح)"
    elif r <= 30:
        rsi_state = "تشبع بيع (السعر نزل كتير، بس ده مش معناه إنه هيطلع فورًا)"
    elif r >= 55:
        rsi_state = "زخم إيجابي"
    elif r <= 45:
        rsi_state = "زخم ضعيف"
    else:
        rsi_state = "متوازن"

    vol = a / price * 100

    # الفريم الأكبر: نجمع كل 5 شموع في شمعة واحدة ونشوف الاتجاه
    big = d["close"].groupby(np.arange(len(d)) // 5).last()
    higher_tf_up = bool(big.iloc[-1] > ind.ema(big, 20).iloc[-1])

    volume = d["volume"].fillna(0)
    if volume.tail(20).sum() > 0:
        volume_ok = bool(volume.tail(5).mean() >= 0.8 * volume.tail(20).mean())
    else:
        volume_ok = None
    notes = [
        f"الاتجاه العام {trend}.",
        f"مؤشر RSI = {r:.0f}: {rsi_state}.",
        f"أقرب دعم عند {_fmt(support)} وأقرب مقاومة عند {_fmt(resistance)}.",
        f"السعر اتحرك {change:+.1f}% في آخر 10 شموع.",
        f"متوسط حركة الشمعة حوالي {vol:.1f}% من السعر"
        + (" (تقلب عالي، خلي حجم صفقتك صغير)." if vol > 4 else "."),
    ]
    if e50 > e200:
        notes.append("المتوسط 50 فوق المتوسط 200: الصورة الكبيرة إيجابية.")
    else:
        notes.append("المتوسط 50 تحت المتوسط 200: الصورة الكبيرة لسه سلبية.")
    notes.append("الفريم الأكبر " + ("صاعد ويدعم الشراء." if higher_tf_up else "مش صاعد، خلي بالك."))

    return Analysis(
        symbol=asset.key, name_ar=asset.name_ar, timeframe=timeframe, price=price,
        trend=trend, rsi=r, rsi_state=rsi_state, volatility_pct=vol, atr=a,
        support=support, resistance=resistance, ema20=e20, ema50=e50, ema200=e200,
        change_pct=change, score=score, higher_tf_up=higher_tf_up, volume_ok=volume_ok, notes=notes,
        candles=d, macd_up=bool(last["macd"] > last["macd_signal"]),
    )


def analyze(symbol: str, timeframe: str = "1d") -> Analysis:
    asset = resolve(symbol)
    return analyze_df(get_candles(asset, timeframe), asset, timeframe)
