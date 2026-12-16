"""التنبيهات الذكية: Li بيراقب العملات اللي انت اخترتها وينبهك قبل/أول ما السعر يضرب.

أنواع التنبيه:
1. 💥 نزول حاد: السعر نزل 2% أو أكتر من أعلى نقطة في آخر 15 دقيقة.
   🚀 طلوع حاد: السعر طلع 2% أو أكتر من أقل نقطة في آخر 15 دقيقة.
2. ⬇️ كسر الدعم: السعر نزل تحت أقرب دعم مهم.
3. 🔻 إشارة بيع قوية: الاتجاه هابط بقوة (تقييم التحليل ضعيف جدًا + MACD نازل).
4. 🔥/🧊 RSI في منطقة خطر: فوق 70 (تشبع شراء) أو تحت 30 (تشبع بيع).
5. 🧱 السعر قرب المقاومة: المسافة للمقاومة أقل من 2× متوسط الحركة (ATR).
6. 🎯 فرصة صفقة: محلل الصفقات لقى صفقة شراء بثقة عالية (سعر الشراء/سعر الخروج/الهدف).

كل تنبيه فيه: العملة، نوع التنبيه، السعر الحالي، و"القرار" بلغة Spot:
وقت شراء، أو لو معاك منها بيع، أو استنى. (مفيش وقف خسارة/رافعة/بيع على المكشوف: إحنا Spot بس.)
نفس التنبيه مبيتكررش لحد ما تعدّي فترة الهدوء بتاعته (عشان متتزعجش).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import pandas as pd

from . import indicators as ind
from .analyzer import analyze_df
from .assets import resolve
from .data import get_candles, map_parallel
from .setups import build_setup

KINDS = {
    "drop": "💥 نزول حاد",
    "pump": "🚀 طلوع حاد",
    "support": "⬇️ كسر الدعم",
    "sell": "🔻 إشارة بيع قوية",
    "rsi": "🌡️ RSI في منطقة خطر",
    "resistance": "🧱 السعر قرب المقاومة",
    "setup": "🎯 فرصة صفقة شراء",
}

DEFAULTS = {
    "symbols": ["BTC", "ETH", "SOL", "GOLD"],
    "kinds": list(KINDS),
    "drop_pct": 2.0,          # النزول اللي يستاهل تنبيه (%)
    "drop_minutes": 15,       # خلال كام دقيقة
    "structure_tf": "1h",     # الفريم اللي بنحسب عليه الدعم/المقاومة/RSI/الاتجاه
    "resistance_atr": 2.0,    # قرب المقاومة = أقل من كام ATR
    "sell_score": -50,        # تقييم التحليل اللي تحته = بيع قوي
    "min_confidence": 70,     # أقل ثقة لتنبيه فرصة الصفقة
    "interval_seconds": 60,   # كل قد إيه نفحص
    "sound": True,
}

# تنبيهات المحفظة (من portfolio.py): شغالة دايمًا على المراكز اللي مدير المحفظة سجلها
PF_KINDS = {
    "pf_stop": "🛑 محفظتك: نزل تحت سعر الخروج",
    "pf_near": "⚠️ محفظتك: قرب من سعر الخروج",
    "pf_target": "🏁 محفظتك: وصل الهدف",
    "pf_loss": "📉 محفظتك: خسارة",
    "pf_gain": "💰 محفظتك: مكسب",
}

# فترة الهدوء (بالدقايق) قبل ما نفس التنبيه يتكرر
COOLDOWN_MIN = {"drop": 30, "pump": 30, "support": 240, "sell": 360, "rsi": 240, "resistance": 240, "setup": 360,
                "pf_stop": 120, "pf_near": 120, "pf_target": 240, "pf_loss": 720, "pf_gain": 720}
DANGER = {"drop", "support", "sell", "pf_stop", "pf_loss"}
GOOD = {"pump", "setup", "pf_target", "pf_gain"}
# أيقونة الرسالة القصيرة (تليجرام): ★ شراء، ▼ بيع، والباقي حسب النوع
ICON = {"setup": "★", "sell": "▼", "drop": "📉", "pump": "🚀", "support": "⬇️", "rsi": "🌡️", "resistance": "🧱",
        "pf_stop": "🛑", "pf_near": "⚠️", "pf_target": "🏁", "pf_loss": "📉", "pf_gain": "💰"}


@dataclass
class SmartAlert:
    key: str        # بيمنع تكرار نفس التنبيه
    kind: str       # drop / support / sell / rsi / resistance
    symbol: str
    name: str
    price: float
    text: str
    decision: str = ""   # القرار في سطر واحد (وقت شراء / لو معاك بيع / استنى)

    @property
    def title(self) -> str:
        return KINDS.get(self.kind) or PF_KINDS[self.kind]

    @property
    def level(self) -> str:
        if self.kind in DANGER:
            return "danger"
        return "good" if self.kind in GOOD else "warn"

    def as_dict(self) -> dict:
        return {"key": self.key, "kind": self.kind, "symbol": self.symbol, "name": self.name,
                "price": self.price, "price_str": fmt(self.price), "title": self.title,
                "text": self.text, "level": self.level, "decision": self.decision}


def fmt(x: float) -> str:
    if x >= 1000:
        return f"{x:,.2f}"
    if x >= 1:
        return f"{x:,.4g}" if x < 10 else f"{x:,.2f}"
    return f"{x:.6g}"


# ---------------- الكشف (من غير إنترنت، على شموع جاهزة) ----------------

def detect_moves(fast: pd.DataFrame, symbol: str, name: str, cfg: dict) -> list[SmartAlert]:
    """حركة حادة في الاتجاهين خلال آخر X دقيقة (شموع الدقيقة).

    نزول: من أعلى سعر في الفترة للسعر الحالي. طلوع: من أقل سعر في الفترة للسعر الحالي.
    """
    kinds = set(cfg.get("kinds", KINDS))
    minutes = int(cfg.get("drop_minutes", 15))
    thr = float(cfg.get("drop_pct", 2.0))
    out: list[SmartAlert] = []
    if len(fast) < 3 or thr <= 0:
        return out
    win = fast.tail(minutes + 1)
    peak, low = float(win["high"].max()), float(win["low"].min())
    price = float(fast["close"].iloc[-1])
    if "drop" in kinds and peak > 0:
        pct = (price / peak - 1) * 100
        if pct <= -thr:
            tier = int(math.floor(-pct / thr))  # لو النزول زاد للضعف، ننبه تاني
            out.append(SmartAlert(
                f"{symbol}|drop|{tier}", "drop", symbol, name, price,
                f"{name} نزل {pct:.2f}% في آخر {minutes} دقيقة (من {fmt(peak)} لـ {fmt(price)}). "
                "👉 لو معاك منها: فكّر تبيع لو كمّل نزول. لو مش معاك: متشتريش وهو بيقع، استنى يهدى.",
                f"نزول حاد {pct:.1f}% — متشتريش دلوقتي، استنى",
            ))
    if "pump" in kinds and low > 0:
        pct = (price / low - 1) * 100
        if pct >= thr:
            tier = int(math.floor(pct / thr))
            out.append(SmartAlert(
                f"{symbol}|pump|{tier}", "pump", symbol, name, price,
                f"{name} طلع {pct:+.2f}% في آخر {minutes} دقيقة (من {fmt(low)} لـ {fmt(price)}). "
                "👉 لو معاك منها: ممكن تبيع جزء وتاخد مكسبك. لو مش معاك: متشتريش وهو طاير، استنى يهدى.",
                f"طلوع حاد {pct:+.1f}% — لو معاك بيع جزء · لو مش معاك استنى",
            ))
    return out


def detect_drop(fast: pd.DataFrame, symbol: str, name: str, cfg: dict) -> SmartAlert | None:
    """للتوافق: النزول الحاد بس."""
    found = [a for a in detect_moves(fast, symbol, name, dict(cfg, kinds=["drop"])) if a.kind == "drop"]
    return found[0] if found else None


def detect_structure(slow: pd.DataFrame, symbol: str, name: str, price: float, cfg: dict) -> list[SmartAlert]:
    """كسر الدعم، إشارة البيع القوية، RSI، وقرب المقاومة (على فريم الهيكل، افتراضي ساعة)."""
    kinds = set(cfg.get("kinds", KINDS))
    out: list[SmartAlert] = []
    if len(slow) < 60:
        return out
    d = ind.add_all(slow)
    atr = float(d["atr"].iloc[-1])

    if "support" in kinds:
        # الدعم محسوب من غير آخر 3 شموع، عشان الكسر يبقى كسر بجد مش السعر بيرسم قاع جديد
        support, _ = ind.support_resistance(d.iloc[:-3])
        prev_close = float(d["close"].iloc[-4])
        if prev_close >= support > price:
            out.append(SmartAlert(
                f"{symbol}|support|{fmt(support)}", "support", symbol, name, price,
                f"{name} كسر الدعم {fmt(support)} ونزل تحته ({(price / support - 1) * 100:+.2f}%). ممكن يكمل نزول. "
                "👉 لو معاك منها: فكّر تبيع. لو مش معاك: متشتريش، استنى.",
                "كسر الدعم — لو معاك بيع · لو مش معاك استنى",
            ))

    a = None
    if kinds & {"sell", "setup"}:
        a = analyze_df(slow, resolve(symbol), cfg.get("structure_tf", "1h"))

    if "setup" in kinds:
        s = build_setup(a)
        if s and s.confidence >= int(cfg.get("min_confidence", 70)):
            out.append(SmartAlert(
                f"{symbol}|setup|{fmt(s.entry)}", "setup", symbol, name, price,
                f"👉 وقت شراء على {name} ({s.kind}) بثقة {s.confidence}/100. لو عايز تشتري ادخل: "
                f"اشتري حوالي {fmt(s.entry)} · بيع نص الكمية عند {fmt(s.target1)} والباقي عند {fmt(s.target2)} · "
                f"ولو نزل تحت {fmt(s.stop)} بيع واخرج.",
                f"وقت شراء (ثقة {s.confidence})",
            ))

    if "sell" in kinds:
        if a.score <= int(cfg.get("sell_score", -50)) and a.trend == "هابط" and (not a.macd_up or a.score <= -75):
            out.append(SmartAlert(
                f"{symbol}|sell", "sell", symbol, name, price,
                f"إشارة بيع قوية على {name}: الاتجاه هابط بقوة (تقييم {a.score}/100)"
                + (" والزخم (MACD) نازل. " if not a.macd_up else ". ")
                + "👉 لو معاك منها: ده وقت بيع (أو بيع جزء). لو مش معاك: متشتريش دلوقتي، استنى.",
                f"لو معاك بيع · لو مش معاك استنى (قوة {min(100, -a.score)})",
            ))

    if "rsi" in kinds:
        r = float(d["rsi"].iloc[-1])
        if r >= 70:
            out.append(SmartAlert(f"{symbol}|rsi|70", "rsi", symbol, name, price,
                                  f"{name} دخل تشبع شراء (RSI {r:.0f} فوق 70). خطر تصحيح ونزول. "
                                  "👉 لو معاك منها: ممكن تبيع جزء. لو مش معاك: متشتريش هنا.",
                                  "تشبع شراء — لو معاك بيع جزء · متشتريش هنا"))
        elif r <= 30:
            out.append(SmartAlert(f"{symbol}|rsi|30", "rsi", symbol, name, price,
                                  f"{name} دخل تشبع بيع (RSI {r:.0f} تحت 30). "
                                  "👉 متبيعش في القاع، ومتشتريش غير لما يبان ارتداد. استنى.",
                                  "تشبع بيع — استنى، متبيعش في القاع"))

    if "resistance" in kinds and atr > 0:
        _, resistance = ind.support_resistance(d)
        dist = resistance - price
        mult = float(cfg.get("resistance_atr", 2.0))
        if 0 < dist <= mult * atr:
            out.append(SmartAlert(
                f"{symbol}|resistance|{fmt(resistance)}", "resistance", symbol, name, price,
                f"{name} قرب المقاومة {fmt(resistance)} (فاضل {dist / price * 100:.2f}%). "
                "ممكن يرتد لتحت من هنا. 👉 لو معاك منها: وقت مناسب تبيع جزء. لو مش معاك: متشتريش هنا، استنى يخترقها.",
                "قرب المقاومة — لو معاك بيع جزء · متشتريش هنا",
            ))
    return out


def evaluate(fast: pd.DataFrame | None, slow: pd.DataFrame | None, symbol: str, name: str, cfg: dict) -> list[SmartAlert]:
    kinds = set(cfg.get("kinds", KINDS))
    out: list[SmartAlert] = []
    price = None
    if fast is not None and len(fast):
        price = float(fast["close"].iloc[-1])
        if kinds & {"drop", "pump"}:
            out += detect_moves(fast, symbol, name, cfg)
    if slow is not None and len(slow):
        if price is None:
            price = float(slow["close"].iloc[-1])
        out += detect_structure(slow, symbol, name, price, cfg)
    return out


# ---------------- منع التكرار ----------------

def fresh(alerts: list[SmartAlert], seen: dict[str, float], now: float | None = None) -> list[SmartAlert]:
    """بيرجع التنبيهات الجديدة بس، وبيسجلها في seen (key → وقت آخر تنبيه)."""
    now = now or time.time()
    new = []
    for al in alerts:
        last = seen.get(al.key)
        if last is None or now - last >= COOLDOWN_MIN[al.kind] * 60:
            seen[al.key] = now
            new.append(al)
    return new


# ---------------- الفحص الحقيقي (بيجيب أسعار من السوق) ----------------

def scan(cfg: dict, seen: dict[str, float]) -> tuple[list[SmartAlert], list[str]]:
    """يفحص العملات المختارة مرة واحدة. بيرجع التنبيهات الجديدة + الأخطاء."""
    kinds = set(cfg.get("kinds", KINDS))
    new, errors = [], []

    def load(sym):
        asset = resolve(sym)
        fast = get_candles(asset, "1m") if kinds & {"drop", "pump"} else None
        slow = get_candles(asset, cfg.get("structure_tf", "1h")) if kinds - {"drop", "pump"} else None
        return asset, fast, slow

    for sym, res, e in map_parallel(load, list(cfg.get("symbols", []))):  # الجلب بالتوازي
        if e is not None:
            errors.append(f"{sym}: {e}")
            continue
        asset, fast, slow = res
        new += fresh(evaluate(fast, slow, asset.key, asset.name_ar, cfg), seen)
    return new, errors


def short(al: SmartAlert) -> str:
    """رسالة الفون القصيرة: قرار واحد في سطر.  مثال: ▼ BTC — لو معاك بيع · لو مش معاك استنى | 43,972.18"""
    return f"{ICON.get(al.kind, '•')} {al.symbol} — {al.decision or al.title} | {fmt(al.price)}"


def message(al: SmartAlert) -> str:
    """نص التنبيه الكامل (للتليجرام/ntfy): العملة + النوع + السعر الحالي."""
    return f"{al.title} · {al.name} ({al.symbol})\nالسعر الحالي: {fmt(al.price)}\n{al.text}"
