"""مؤشرات NX (براند NEXUS) + ماسح السوق اللي بيبعتلك إشعار على الفون.

- NX Trend: اتجاه مبني على تقاطع EMA 7 / EMA 25 (أخضر = طالع، أحمر = نازل).
- NX Score: نفس درجة الثقة (0-100) اللي بتظهر في لوحة "تحليل Li" على الموقع، بالظبط بنفس الفلاتر،
  عشان الرقم اللي يوصلك على التليجرام هو نفس الرقم اللي هتشوفه لما تفتح العملة.
  وفيه نسخة عكسية للبيع (لو الاتجاه نازل والفلاتر كلها بتقول بيع).
- NX Signal: لما الثقة توصل 70 أو أكتر → ⭐ إشارة شراء أو 🔻 إشارة بيع.

الماسح بيلف على أكبر عملات Binance (USDT) من حيث حجم التداول ويبعت إشارات NX القوية
على تليجرام/ntfy (من run_alerts.bat على الكمبيوتر، أو من GitLab كل ربع ساعة والكمبيوتر مقفول).
الكود هنا مبيستخدمش غير مكتبة بايثون العادية (من غير pandas) عشان يشتغل في أي مكان.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.request
from dataclasses import dataclass

REST = ["https://data-api.binance.vision/api/v3", "https://api.binance.com/api/v3"]
QUOTE = "USDT"
# عملات مستقرة وتوكنات رافعة: ملهاش لازمة في الإشارات
SKIP = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "EUR", "AEUR", "USD1", "XUSD", "EURI", "PAXG", "USDE", "RLUSD"}
TF_AR = {"1m": "1 دقيقة", "5m": "5 دقايق", "15m": "15 دقيقة", "30m": "30 دقيقة", "1h": "ساعة", "4h": "4 ساعات",
         "1d": "يوم", "1w": "أسبوع"}

DEFAULTS = {
    "enabled": True,
    "timeframes": ["1h"],     # الفريمات اللي بنمسح عليها (ممكن تضيف "15m" أو "4h" أو "1d")
    "top": 100,               # كام عملة (الأكبر في حجم التداول)
    "min_confidence": 70,     # أقل ثقة للإشعار
    "min_volume_usd": 2_000_000,
    "sell": True,             # ابعت إشارات البيع كمان
    "cooldown_min": 360,      # نفس الإشارة متتكررش قبل 6 ساعات
}

BUY_CHECKS = [
    ("الاتجاه العام طالع (فوق متوسط 50 و200)", 25),
    ("السعر فوق المتوسط السريع 20", 15),
    ("RSI في منطقة صحية (40–65)", 15),
    ("مش متشبّع شرا (RSI تحت 70)", 10),
    ("حجم التداول أعلى من المتوسط", 10),
    ("قريب من الدعم (أقل من 2 ATR)", 15),
    ("فيه مساحة لحد المقاومة (أكتر من 2 ATR)", 10),
]
SELL_CHECKS = [
    ("الاتجاه العام نازل (تحت متوسط 50 و200)", 25),
    ("السعر تحت المتوسط السريع 20", 15),
    ("RSI ضعيف (35–60)", 15),
    ("مش متشبّع بيع (RSI فوق 30)", 10),
    ("حجم التداول أعلى من المتوسط", 10),
    ("قريب من المقاومة (أقل من 2 ATR)", 15),
    ("فيه مساحة لحد الدعم (أكتر من 2 ATR)", 10),
]


# ---------------- الحسابات ----------------

def ema(values: list[float], n: int) -> list[float]:
    k, out, e = 2 / (n + 1), [], None
    for x in values:
        e = x if e is None else x * k + e * (1 - k)
        out.append(e)
    return out


def rsi(c: list[float], n: int = 14) -> float:
    if len(c) <= n:
        return 50.0
    g = sum(max(c[i] - c[i - 1], 0) for i in range(1, n + 1)) / n
    lo = sum(max(c[i - 1] - c[i], 0) for i in range(1, n + 1)) / n
    for i in range(n + 1, len(c)):
        d = c[i] - c[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        lo = (lo * (n - 1) + max(-d, 0)) / n
    return 100.0 if lo == 0 else 100 - 100 / (1 + g / lo)


def atr(h: list[float], low: list[float], c: list[float], n: int = 14) -> float:
    tr = [h[0] - low[0]] + [max(h[i] - low[i], abs(h[i] - c[i - 1]), abs(low[i] - c[i - 1])) for i in range(1, len(c))]
    if len(tr) <= n:
        return sum(tr) / len(tr)
    a = sum(tr[1:n + 1]) / n
    for i in range(n + 1, len(tr)):
        a = (a * (n - 1) + tr[i]) / n
    return a


def nx_trend(closes: list[float]) -> list[int]:
    """NX Trend لكل شمعة: 1 = طالع (EMA7 فوق EMA25)، -1 = نازل."""
    f, s = ema(closes, 7), ema(closes, 25)
    return [1 if a >= b else -1 for a, b in zip(f, s)]


@dataclass
class NxResult:
    price: float
    e20: float
    e50: float
    e200: float
    rsi: float
    atr: float
    support: float
    resistance: float
    trend: str           # up / down / side
    nx_trend: int        # 1 / -1
    buy: int             # ثقة الشراء 0-100
    sell: int            # ثقة البيع 0-100
    buy_checks: list
    sell_checks: list
    change: float        # التغير في آخر 24 شمعة %

    @property
    def side(self) -> str | None:
        """buy / sell / None حسب أقوى إشارة."""
        if self.trend == "up" and self.buy >= 65:
            return "buy"
        if self.trend == "down" and self.sell >= 65:
            return "sell"
        return None

    @property
    def confidence(self) -> int:
        return self.sell if self.side == "sell" else self.buy

    def plan(self) -> dict:
        """دخول/وقف/أهداف (نفس حساب الموقع). للبيع: الوقف فوق والأهداف تحت."""
        p, t = self.price, self.atr
        if self.side == "sell":
            stop = min(p + 1.5 * t, self.resistance + 0.3 * t)
            r = stop - p
            return {"entry": p, "stop": stop, "t1": p - 2 * r, "t2": p - 3 * r}
        stop = max(p - 1.5 * t, self.support - 0.3 * t)
        r = p - stop
        return {"entry": p, "stop": stop, "t1": p + 2 * r, "t2": p + 3 * r}


def score(rows: list) -> NxResult:
    """rows = شموع Binance [time, open, high, low, close, volume, ...] (آخر واحدة ممكن تكون لسه مفتوحة)."""
    if len(rows) < 35:
        raise ValueError("شموع قليلة")
    o = [float(r[1]) for r in rows]
    h = [float(r[2]) for r in rows]
    lo = [float(r[3]) for r in rows]
    c = [float(r[4]) for r in rows]
    v = [float(r[5]) for r in rows]
    n = len(c) - 1
    p = c[n]
    e20, e50, e200 = ema(c, 20)[n], ema(c, 50)[n], ema(c, 200)[n]
    R, T = rsi(c), atr(h, lo, c)
    sup, res = min(lo[n - 30:n]), max(h[n - 30:n])
    v_avg = sum(v[n - 20:n]) / 20
    trend = "up" if p > e50 > e200 else "down" if p < e50 < e200 else "side"
    vol_ok = v[n - 1] > v_avg
    buy_ok = [trend == "up", p > e20, 40 <= R <= 65, R < 70, vol_ok, p - sup < 2 * T, res - p > 2 * T]
    sell_ok = [trend == "down", p < e20, 35 <= R <= 60, R > 30, vol_ok, res - p < 2 * T, p - sup > 2 * T]
    buy = sum(w for (_, w), ok in zip(BUY_CHECKS, buy_ok) if ok)
    sell = sum(w for (_, w), ok in zip(SELL_CHECKS, sell_ok) if ok)
    i0 = max(n - 24, 0)
    return NxResult(p, e20, e50, e200, R, T, sup, res, trend, nx_trend(c)[n], buy, sell,
                    list(zip([x for x, _ in BUY_CHECKS], buy_ok)), list(zip([x for x, _ in SELL_CHECKS], sell_ok)),
                    (p - o[i0]) / o[i0] * 100 if o[i0] else 0.0)


# ---------------- الإشارة والرسالة ----------------

@dataclass
class NxSignal:
    symbol: str      # EDENUSDT
    base: str        # EDEN
    tf: str
    side: str        # buy / sell
    r: NxResult
    volume_usd: float = 0.0
    change_24h: float = 0.0

    @property
    def key(self) -> str:
        return f"nx|{self.symbol}|{self.tf}|{self.side}"

    @property
    def confidence(self) -> int:
        return self.r.confidence


def fmt(x: float) -> str:
    if x >= 1000:
        return f"{x:,.2f}"
    if x >= 1:
        return f"{x:,.4f}".rstrip("0").rstrip(".") if x < 100 else f"{x:,.2f}"
    return f"{x:.6g}"


def _vol(x: float) -> str:
    return f"{x / 1e9:.2f}B" if x >= 1e9 else f"{x / 1e6:.1f}M" if x >= 1e6 else f"{x / 1e3:.0f}K"


def message(s: NxSignal) -> str:
    """نص إشعار الفون: العملة، الثقة، السعر، الاتجاه، الدعم والمقاومة، وخطة الصفقة."""
    r, pl = s.r, s.r.plan()
    bar = "🟩" * (s.confidence // 10) + "⬜" * (10 - s.confidence // 10)
    trend = {"up": "طالع 📈", "down": "نازل 📉", "side": "عرضي ↔️"}[r.trend]
    if s.side == "buy":
        head = f"⭐ NX Signal · فرصة شراء محتملة\n{s.base}/{QUOTE}"
        tail = ("👉 القرار: وقت شراء — لو عايز تشتري ادخل.\n"
                f"🎯 اشتري حوالي: {fmt(pl['entry'])}\n"
                f"✅ بيع نص الكمية عند {fmt(pl['t1'])} والباقي عند {fmt(pl['t2'])}\n"
                f"🚪 لو نزل تحت {fmt(pl['stop'])} ({(pl['stop'] / pl['entry'] - 1) * 100:+.1f}%): بيع واخرج.")
    else:
        head = f"🔻 NX Signal · إشارة بيع قوية\n{s.base}/{QUOTE}"
        tail = ("👉 القرار: لو معاك منها → بيع (أو بيع جزء). لو مش معاك → متشتريش، استنى.\n"
                f"أقرب دعم ممكن ينزل له: {fmt(r.support)} · المقاومة فوق: {fmt(r.resistance)}")
    lines = [
        head,
        f"الثقة: {s.confidence}/100 {bar}",
        f"السعر: {fmt(r.price)}" + (f" · 24س {s.change_24h:+.2f}%" if s.change_24h else ""),
        f"الاتجاه: {trend} · NX Trend {'🟢 طالع' if r.nx_trend > 0 else '🔴 نازل'}",
        f"دعم / مقاومة: {fmt(r.support)} / {fmt(r.resistance)}",
        f"RSI {r.rsi:.0f} · الفريم: {TF_AR.get(s.tf, s.tf)}" + (f" · حجم 24س {_vol(s.volume_usd)}$" if s.volume_usd else ""),
        "",
        tail,
    ]
    return "\n".join(lines)


def short(s: NxSignal) -> str:
    """رسالة الفون القصيرة: قرار واحد في سطر.  مثال: ★ SOL — وقت شراء (NX 85 · ساعة) | 55.23"""
    act = "وقت شراء" if s.side == "buy" else "لو معاك بيع · لو مش معاك استنى"
    return f"{'★' if s.side == 'buy' else '▼'} {s.base} — {act} (NX {s.confidence} · {TF_AR.get(s.tf, s.tf)}) | {fmt(s.r.price)}"


def rows_to_df(rows: list):
    """شموع Binance الخام → DataFrame (للتنبيهات الذكية من غير ccxt)."""
    import pandas as pd
    df = pd.DataFrame([[float(x) for x in r[1:6]] for r in rows], columns=["open", "high", "low", "close", "volume"],
                      index=pd.to_datetime([int(r[0]) for r in rows], unit="ms", utc=True))
    return df


def watch(symbols: list[str], seen: dict[str, float], structure_tf: str = "1h") -> tuple[list, list[str]]:
    """التنبيهات الذكية (نزول/طلوع حاد، كسر دعم، بيع قوي، فرصة شراء...) لعملاتك، من Binance مباشرة.
    بتشتغل من GitHub/GitLab والكمبيوتر مقفول. بيرجع (SmartAlert جديدة، أخطاء)."""
    from . import smart_alerts as sa
    cfg = dict(sa.DEFAULTS, structure_tf=structure_tf)
    new, errors = [], []
    for sym in symbols:
        base = sym.strip().upper()
        if not base:
            continue
        pair = base if base.endswith(QUOTE) else base + QUOTE
        name = base[:-len(QUOTE)] if base.endswith(QUOTE) else base
        try:
            fast = rows_to_df(_get(f"/klines?symbol={pair}&interval=1m&limit=60"))
            slow = rows_to_df(_get(f"/klines?symbol={pair}&interval={structure_tf}&limit=300"))
            new += sa.fresh(sa.evaluate(fast, slow, name, name, cfg), seen)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    return new, errors


# ---------------- السوق ----------------

def _get(path: str):
    err = None
    for h in REST:
        try:
            req = urllib.request.Request(h + path, headers={"User-Agent": "nexus-trade"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            err = e
    raise RuntimeError(f"Binance مش متاح: {err}")


def top_symbols(tickers: list[dict], top: int = 100, min_volume: float = 2_000_000) -> list[dict]:
    """أكبر أزواج USDT في حجم التداول (من غير العملات المستقرة والتوكنات الرافعة والأزواج المتوقفة)."""
    now = time.time() * 1000
    out = []
    for t in tickers:
        s = t.get("symbol", "")
        if not s.endswith(QUOTE) or len(s) <= len(QUOTE):
            continue
        base = s[:-len(QUOTE)]
        if base in SKIP or base.endswith(("UP", "DOWN", "BULL", "BEAR")) or not base.isascii():
            continue
        last = float(t.get("lastPrice") or 0)
        if 0.97 < last < 1.03 and abs(float(t.get("priceChangePercent") or 0)) < 1:
            continue   # عملة مستقرة (سعرها ثابت حوالين 1$): ملهاش إشارات حقيقية
        qv = float(t.get("quoteVolume") or 0)
        if qv < min_volume or (t.get("closeTime") and now - float(t["closeTime"]) > 3 * 3600_000):
            continue
        out.append({"symbol": s, "base": base, "qv": qv, "chg": float(t.get("priceChangePercent") or 0)})
    out.sort(key=lambda x: -x["qv"])
    return out[:top]


def check(rows: list, sym: dict, tf: str, cfg: dict) -> NxSignal | None:
    r = score(rows)
    side = r.side
    if not side or (side == "sell" and not cfg.get("sell", True)):
        return None
    if r.confidence < int(cfg.get("min_confidence", 70)):
        return None
    return NxSignal(sym["symbol"], sym["base"], tf, side, r, sym.get("qv", 0.0), sym.get("chg", 0.0))


def scan(cfg: dict | None = None) -> tuple[list[NxSignal], list[str]]:
    """يمسح السوق مرة واحدة ويرجع كل الإشارات القوية (من غير منع تكرار)."""
    cfg = {**DEFAULTS, **(cfg or {})}
    syms = top_symbols(_get("/ticker/24hr"), int(cfg["top"]), float(cfg["min_volume_usd"]))
    out, errors = [], []
    for tf in cfg["timeframes"]:
        for s in syms:
            try:
                sig = check(_get(f"/klines?symbol={s['symbol']}&interval={tf}&limit=300"), s, tf, cfg)
                if sig:
                    out.append(sig)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{s['symbol']} {tf}: {e}")
    out.sort(key=lambda x: -x.confidence)
    return out, errors


def fresh(signals: list[NxSignal], seen: dict[str, float], cooldown_min: int = 360,
          now: float | None = None) -> list[NxSignal]:
    """الإشارات الجديدة بس (نفس العملة/الفريم/الاتجاه مبتتكررش قبل فترة الهدوء)."""
    now = now or time.time()
    new = []
    for s in signals:
        last = seen.get(s.key)
        if last is None or now - last >= cooldown_min * 60:
            seen[s.key] = now
            new.append(s)
    return new


# ---------------- تشغيل من GitLab (الكمبيوتر مقفول) ----------------

def main() -> int:
    """python -m trade_agent.nx  ← بيمسح ويبعت على تليجرام/ntfy من متغيرات البيئة
    (NX_TELEGRAM_TOKEN, NX_TELEGRAM_CHAT_ID, NX_NTFY_TOPIC, NX_TIMEFRAMES, NX_TOP, NX_MIN_CONF,
    NX_WATCH = عملاتك للتنبيهات الذكية، افتراضي BTC,ETH,SOL).
    كل رسالة = قرار واحد في سطر (★ شراء / ▼ بيع / استنى)، عشان الفون يرن زي أي إشعار.

    منع التكرار بملف .nx_state.json (GitLab بيحفظه بين المرات بالـ cache)."""
    import contextlib
    import os
    import sys
    from pathlib import Path

    from .alerts import notify, telegram_chat_id

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    env = os.environ.get
    cfg = dict(DEFAULTS)
    if env("NX_TIMEFRAMES"):
        cfg["timeframes"] = [x.strip() for x in env("NX_TIMEFRAMES").split(",") if x.strip()]
    if env("NX_TOP"):
        cfg["top"] = int(env("NX_TOP"))
    if env("NX_MIN_CONF"):
        cfg["min_confidence"] = int(env("NX_MIN_CONF"))
    dest = {"telegram_token": env("NX_TELEGRAM_TOKEN", ""), "telegram_chat_id": env("NX_TELEGRAM_CHAT_ID", ""),
            "ntfy_topic": env("NX_NTFY_TOPIC", "")}
    state_path = Path(env("NX_STATE", ".nx_state.json"))
    seen = {}
    if state_path.exists():
        try:
            seen = json.loads(state_path.read_text(encoding="utf-8"))
        except ValueError:
            seen = {}
    chat = seen.pop("_chat", "")
    if dest["telegram_token"] and not dest["telegram_chat_id"]:
        # مفيش Chat ID: بنجيبه لوحدنا من أول رسالة (/start) اتبعتت للبوت، ونفتكره
        if not chat:
            try:
                chat = telegram_chat_id(dest["telegram_token"]) or ""
            except Exception as e:  # noqa: BLE001
                print("تليجرام:", e)
            if chat:
                dest["telegram_chat_id"] = chat
                with contextlib.suppress(Exception):
                    notify(dest, "✅ NEXUS_TRADE متوصل. هيجيلك هنا قرار واحد في سطر: ★ وقت شراء · ▼ لو معاك بيع · استنى.",
                           short=True)
            else:
                print("تليجرام: افتح البوت وابعتله /start عشان نعرف نبعتلك.")
        dest["telegram_chat_id"] = chat
    hello = seen.pop("_ntfy", "")
    # بنحفظ بصمة القناة بس (مش اسمها) عشان اسمها يفضل سري
    topic_id = hashlib.sha256(dest["ntfy_topic"].encode()).hexdigest()[:16] if dest["ntfy_topic"] else ""
    if topic_id and hello != topic_id:
        # أول مرة على قناة ntfy دي: رسالة ترحيب عشان تعرف إن الإشعارات شغالة
        with contextlib.suppress(Exception):
            notify(dict(dest, telegram_token=""), "✅ NEXUS_TRADE متوصل. هيجيلك هنا قرار واحد في سطر: "
                   "★ وقت شراء · ▼ لو معاك بيع · استنى.", level="good", short=True)
            hello = topic_id
    signals, errors = scan(cfg)
    new = fresh(signals, seen, int(cfg["cooldown_min"]))
    print(f"NX scan: {len(signals)} إشارة قوية · جديدة {len(new)} · أخطاء {len(errors)}")
    # الفون: أقوى 5 قرارات بس في المرة، عشان ميرغيش (الباقي بيتسجل ومبيتبعتش)
    lines = [(short(s), "good" if s.side == "buy" else "danger") for s in new[:int(env("NX_MAX") or 5)]]
    watch_syms = [x for x in (env("NX_WATCH") or "BTC,ETH,SOL").split(",") if x.strip()]
    wseen = {k[6:]: v for k, v in seen.items() if k.startswith("smart:")}
    alerts, werr = watch(watch_syms, wseen)
    seen.update({f"smart:{k}": v for k, v in wseen.items()})
    errors += werr
    from .smart_alerts import short as sa_short
    # عملة واحدة = رسالة واحدة في المرة (الأهم بس)، عشان ميرغيش
    rank = {"setup": 0, "sell": 0, "support": 1, "drop": 2, "pump": 2, "resistance": 3, "rsi": 4}
    best = {}
    for a in alerts:
        if a.symbol not in best or rank.get(a.kind, 9) < rank.get(best[a.symbol].kind, 9):
            best[a.symbol] = a
    lines += [(sa_short(a), a.level) for a in best.values()]
    if errors:
        print("أخطاء:", "; ".join(errors[:5]))
    for text, level in lines:
        print("-", text)
        if dest["telegram_token"] or dest["ntfy_topic"]:
            try:
                notify(dest, text, level=level, short=True)
            except Exception as e:  # noqa: BLE001
                print("الإرسال فشل:", e)
    cutoff = time.time() - 3 * 86400
    keep = {k: v for k, v in seen.items() if isinstance(v, (int, float)) and v > cutoff}
    if chat:
        keep["_chat"] = chat
    if hello:
        keep["_ntfy"] = hello
    state_path.write_text(json.dumps(keep), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
