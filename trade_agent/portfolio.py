"""المحفظة المشتركة: مدير المحفظة بيسجل اللي اشتريته/بعته، والفريق كله بيشتغل عليها.

- بتتحفظ في nexus_portfolio.json جنب البرنامج (مش بيترفع على GitLab).
  أونلاين (NEXUS_CLOUD) بتفضل في الجلسة بس، وتقدر تنزّلها وترفعها كملف.
- بتفهم كلام زي: "اشتريت 50 سولانا بسعر 180" / "بعت 20 SOL بـ 210$" / "معايا 0.5 بيتكوين متوسط 60000".
- لكل مركز: الكمية، متوسط سعر الشراء، وقف خسارة وهدف (بيتحسبوا تلقائي وتقدر تعدلهم).
- portfolio_alerts بيطلع تنبيهات المحفظة: ضرب الوقف، قرب الوقف، وصل الهدف، خسارة/مكسب كل 5%.
"""

from __future__ import annotations

import importlib
import json
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import smart_alerts as _sa
from .assets import ALIASES

# بعد التحديث، Streamlit Cloud ساعات بيفضل شايل النسخة القديمة من smart_alerts في الذاكرة
# (من غير تنبيهات المحفظة)، فبنحمّلها من جديد بدل ما المنصة توقع بـ ImportError.
if not hasattr(_sa, "PF_KINDS"):
    importlib.reload(_sa)

SmartAlert, fmt = _sa.SmartAlert, _sa.fmt

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "nexus_portfolio.json"

# أسماء العملات بالعربي والعامية (زيادة على ALIASES)
NAMES = {
    **{k: v for k, v in ALIASES.items()},
    "سولانا": "SOL", "سولانه": "SOL", "سولانة": "SOL", "سولا": "SOL",
    "بتكوين": "BTC", "بيتكوين": "BTC", "بيتكون": "BTC",
    "ايثيريوم": "ETH", "ايثريوم": "ETH", "إيثريوم": "ETH", "إيثيريوم": "ETH", "ايثير": "ETH", "إيثر": "ETH",
    "ريبل": "XRP", "دوج": "DOGE", "دوجكوين": "DOGE", "دوجي": "DOGE", "كاردانو": "ADA", "بينانس": "BNB",
    "تون": "TON", "افالانش": "AVAX", "لينك": "LINK", "شيبا": "SHIB", "لايتكوين": "LTC", "ترون": "TRX",
    "بيبي": "PEPE", "سوي": "SUI", "فضه": "SILVER", "دهب": "GOLD",
}

BUY_WORDS = r"(?:اشتريت|إشتريت|شريت|اشتري ت|دخلت|خدت|زودت|ضفت|أضفت|اضفت|bought|buy)"
SELL_WORDS = r"(?:بعت|بيعت|قفلت|خرجت من|سيلت|sold|sell)"
HOLD_WORDS = r"(?:معايا|عندي|ماسك)"
PRICE_KEYS = r"(?:بسعر|سعر|متوسط|بمتوسط|على سعر|علي سعر|عند|@|at|بـ|ب)"

STOP_PCT = 0.92    # وقف افتراضي لو مفيش تحليل: -8%
TARGET_PCT = 1.15  # هدف افتراضي: +15%
STEP_PCT = 5.0     # تنبيه مكسب/خسارة كل 5%


def q(x: float) -> str:
    """الكمية: 50 مش 50.00، و 0.0012 زي ما هي."""
    return f"{x:,.8g}"


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def normalize(text: str) -> str:
    t = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    return t.replace("٫", ".").replace("٬", ",").replace("$", " $ ")


def find_coin(text: str) -> str | None:
    """أول أصل مذكور في الكلام (عربي أو إنجليزي)."""
    best: tuple[int, str] | None = None
    low = text.lower()
    for word, key in NAMES.items():
        i = low.find(word.lower())
        if i >= 0 and (best is None or i < best[0]):
            best = (i, key)
    for m in re.finditer(r"\b([A-Za-z]{2,10})(?:/?USDT)?\b", text):
        tok = m.group(1).upper()
        if tok in {"USDT", "USD", "AT", "BUY", "SELL", "SOLD", "BOUGHT"}:
            continue
        key = NAMES.get(tok, tok)
        if best is None or m.start() < best[0]:
            best = (m.start(), key)
    return best[1] if best else None


@dataclass
class TradeCmd:
    side: str            # buy / sell / hold
    symbol: str
    qty: float | None
    price: float | None  # سعر الوحدة
    total: float | None = None  # لو قال "اشتريت سولانا بـ 500 دولار"


def parse_trade(text: str) -> TradeCmd | None:
    """يفهم أوامر تسجيل الصفقات. بيرجع None لو الكلام مش تسجيل صفقة."""
    t = normalize(text)
    if re.search(SELL_WORDS, t, re.I):
        side = "sell"
    elif re.search(BUY_WORDS, t, re.I):
        side = "buy"
    elif re.search(HOLD_WORDS, t) and re.search(r"\d", t):
        side = "hold"
    else:
        return None
    # أسئلة زي "اشتري سولانا؟" أو "أشتري ولا لأ" مش تسجيل
    if side == "buy" and not re.search(r"(?:اشتريت|إشتريت|شريت|دخلت|خدت|زودت|ضفت|أضفت|اضفت|bought)", t, re.I):
        return None
    sym = find_coin(t)
    if not sym:
        return None
    nums = [(m.start(), m.end(), _num(m.group())) for m in re.finditer(r"\d[\d,]*(?:\.\d+)?|\.\d+", t)]
    if not nums:
        return TradeCmd(side, sym, None, None)
    price = total = None
    qty = None
    # الرقم اللي بعد "بسعر/بـ/@" هو السعر
    pi = None
    for i, (s, e, v) in enumerate(nums):
        before = t[max(0, s - 12):s]
        if re.search(PRICE_KEYS + r"\s*\$?\s*$", before, re.I):
            price, pi = v, i
            break
    rest = [v for i, (s, e, v) in enumerate(nums) if i != pi]
    if price is not None and rest:
        qty = rest[0]
    elif price is None and len(nums) >= 2:
        qty, price = nums[0][2], nums[1][2]
    elif price is None and len(nums) == 1:
        v = nums[0][2]
        after = t[nums[0][1]:nums[0][1] + 10]
        if re.search(r"^\s*(?:\$|دولار|usdt|usd)", after, re.I):
            total = v
        else:
            qty = v
    if qty is None and price is not None and re.search(r"\$|دولار", t[nums[-1][1]:nums[-1][1] + 10], re.I) and len(nums) == 1:
        total, price = price, None
    return TradeCmd(side, sym, qty, price, total)


# ---------------- التخزين ----------------

def empty() -> dict:
    return {"positions": {}, "history": [], "realized": 0.0}


def load(path: Path = PATH) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty()
    base = empty()
    base.update(data if isinstance(data, dict) else {})
    return base


def save(pf: dict, path: Path = PATH) -> None:
    path.write_text(json.dumps(pf, ensure_ascii=False, indent=2), encoding="utf-8")


def auto_levels(avg: float, analysis=None) -> tuple[float, float]:
    """وقف وهدف منطقيين: من الدعم/المقاومة لو التحليل موجود، وإلا -8% / +15%."""
    stop, target = avg * STOP_PCT, avg * TARGET_PCT
    if analysis is not None:
        s = analysis.support - 0.5 * analysis.atr
        if avg * 0.80 <= s < avg * 0.99:
            stop = s
        if analysis.resistance > avg * 1.03:
            target = analysis.resistance
    return stop, target


def record(pf: dict, cmd: TradeCmd, price: float, analysis=None, now: float | None = None) -> str:
    """يسجّل الصفقة في المحفظة ويرجع وصف قصير بالعربي للي حصل."""
    sym = cmd.symbol
    qty = cmd.qty
    if qty is None and cmd.total:
        qty = cmd.total / price
    if not qty or qty <= 0 or price <= 0:
        raise ValueError("محتاج الكمية والسعر")
    pos = pf["positions"].get(sym)
    when = datetime.fromtimestamp(now or time.time()).isoformat(timespec="minutes")
    if cmd.side in ("buy", "hold"):
        if pos:
            new_qty = pos["qty"] + qty
            pos["avg"] = (pos["avg"] * pos["qty"] + price * qty) / new_qty
            pos["qty"] = new_qty
            if pos.get("auto_levels", True):
                pos["stop"], pos["target"] = auto_levels(pos["avg"], analysis)
            msg = f"زودت {q(qty)} {sym} بسعر {fmt(price)}. معاك دلوقتي {q(new_qty)} بمتوسط {fmt(pos['avg'])}."
        else:
            stop, target = auto_levels(price, analysis)
            pf["positions"][sym] = {"qty": qty, "avg": price, "stop": stop, "target": target,
                                    "opened": when, "auto_levels": True}
            msg = f"سجلت {q(qty)} {sym} بسعر {fmt(price)} (قيمتها {fmt(qty * price)}$)."
    else:
        if not pos:
            raise ValueError(f"مفيش {sym} في المحفظة عشان تتباع")
        sold = min(qty, pos["qty"])
        pnl = (price - pos["avg"]) * sold
        pf["realized"] = pf.get("realized", 0.0) + pnl
        pos["qty"] -= sold
        tail = f"الربح/الخسارة المحققة: {'+' if pnl >= 0 else ''}{fmt(pnl) if pnl >= 0 else '-' + fmt(-pnl)}$."
        if pos["qty"] <= 1e-12:
            del pf["positions"][sym]
            msg = f"قفلت مركز {sym} كله ({q(sold)} بسعر {fmt(price)}). {tail}"
        else:
            msg = f"بعت {q(sold)} {sym} بسعر {fmt(price)}، فاضل معاك {q(pos['qty'])}. {tail}"
        qty = sold
    pf["history"].append({"t": when, "side": cmd.side, "symbol": sym, "qty": qty, "price": price})
    del pf["history"][:-200]
    return msg


def rows(pf: dict, prices: dict[str, float]) -> list[dict]:
    """صفوف المحفظة بالأسعار الحالية."""
    out = []
    total = sum(p["qty"] * prices.get(s, p["avg"]) for s, p in pf["positions"].items()) or 1.0
    for sym, p in pf["positions"].items():
        now = prices.get(sym)
        px = now if now else p["avg"]
        value = p["qty"] * px
        pnl = (px - p["avg"]) * p["qty"]
        out.append({
            "symbol": sym, "qty": p["qty"], "avg": p["avg"], "price": now, "value": value,
            "pnl": pnl, "pnl_pct": (px / p["avg"] - 1) * 100 if p["avg"] else 0.0,
            "stop": p.get("stop"), "target": p.get("target"), "weight": value / total * 100,
        })
    out.sort(key=lambda r: -r["value"])
    return out


def summary_text(pf: dict, prices: dict[str, float]) -> str:
    """ملخص المحفظة اللي بيتبعت لكل أعضاء الفريق."""
    rs = rows(pf, prices)
    if not rs:
        return "المحفظة فاضية (HOSS لسه مسجلش أي مركز)."
    lines = []
    for r in rs:
        now = fmt(r["price"]) if r["price"] else "غير متاح"
        lines.append(
            f"- {r['symbol']}: كمية {q(r['qty'])}، متوسط شراء {fmt(r['avg'])}، السعر الحالي {now}، "
            f"القيمة {fmt(r['value'])}$ ({r['weight']:.0f}% من المحفظة)، ربح/خسارة {r['pnl_pct']:+.2f}% ({r['pnl']:+,.2f}$)، "
            f"وقف {fmt(r['stop']) if r['stop'] else '-'}، هدف {fmt(r['target']) if r['target'] else '-'}"
        )
    total = sum(r["value"] for r in rs)
    pnl = sum(r["pnl"] for r in rs)
    lines.append(f"الإجمالي: {fmt(total)}$، ربح/خسارة مفتوحة {pnl:+,.2f}$، محققة {pf.get('realized', 0.0):+,.2f}$.")
    return "\n".join(lines)


# ---------------- تنبيهات المحفظة ----------------

def portfolio_alerts(pf: dict, prices: dict[str, float]) -> list[SmartAlert]:
    out: list[SmartAlert] = []
    for sym, p in pf.get("positions", {}).items():
        px = prices.get(sym)
        if not px or not p.get("avg"):
            continue
        avg, stop, target = p["avg"], p.get("stop"), p.get("target")
        pct = (px / avg - 1) * 100
        name = sym
        hold = f"(معاك {q(p['qty'])} بمتوسط {fmt(avg)}، {pct:+.2f}%)"
        if stop and px <= stop:
            out.append(SmartAlert(f"{sym}|pf_stop|{fmt(stop)}", "pf_stop", sym, name, px,
                                  f"{sym} نزل تحت سعر الخروج بتاعك {fmt(stop)} {hold}. "
                                  "👉 القرار: بيع. الالتزام بسعر الخروج بيحمي فلوسك، متستناش يرجع.",
                                  "نزل تحت سعر الخروج — بيع"))
        elif stop and px <= stop * 1.015:
            out.append(SmartAlert(f"{sym}|pf_near|{fmt(stop)}", "pf_near", sym, name, px,
                                  f"{sym} قرب جدًا من سعر الخروج {fmt(stop)} {hold}. 👉 جهّز قرار البيع لو نزل تحته.",
                                  f"قرب من سعر الخروج {fmt(stop)} — جهّز البيع"))
        if target and px >= target:
            out.append(SmartAlert(f"{sym}|pf_target|{fmt(target)}", "pf_target", sym, name, px,
                                  f"{sym} وصل الهدف {fmt(target)} {hold}. 👉 بيع جزء (مثلاً النص) وخلّي الباقي، "
                                  "ولو رجع لسعر شرايك بيع الباقي.",
                                  "وصل الهدف — بيع جزء"))
        tier = int(math.floor(abs(pct) / STEP_PCT))
        if tier >= 1 and pct < 0 and not (stop and px <= stop):
            out.append(SmartAlert(f"{sym}|pf_loss|{tier}", "pf_loss", sym, name, px,
                                  f"{sym} نازل {pct:.2f}% عن سعر شرايك {hold}. 👉 متشتريش تاني عشوائي، ولو نزل تحت سعر الخروج بيع.",
                                  f"خسران {pct:.1f}% — متزودش، استنى"))
        elif tier >= 1 and pct > 0 and not (target and px >= target):
            out.append(SmartAlert(f"{sym}|pf_gain|{tier}", "pf_gain", sym, name, px,
                                  f"{sym} كسبان {pct:+.2f}% {hold}. 👉 ممكن تبيع جزء وتاخد مكسبك.",
                                  f"كسبان {pct:+.1f}% — ممكن تبيع جزء"))
    return out
