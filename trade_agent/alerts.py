"""التنبيهات: بيراقب السوق كل دقيقة ويبعتلك لو حصلت حاجة شاذة.

بيدوّر على:
- حركة مفاجئة: شمعة 5 دقايق حجمها أكبر من 3 أضعاف متوسط الحركة.
- حجم تداول غير طبيعي: أكبر من 3 أضعاف المتوسط.
- RSI دخل منطقة تشبع شراء (فوق 70) أو تشبع بيع (تحت 30).
- السعر كسر الدعم أو اخترق المقاومة.
- صفقة جديدة ظهرت على الفريم اليومي بثقة عالية.

التنبيه بيوصلك على تليجرام أو تطبيق ntfy، والإعدادات في ملف alerts_config.json.
"""

import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import indicators as ind
from .analyzer import analyze_df
from .assets import default_watchlist, resolve
from .data import clear_cache, get_candles
from .setups import build_setup
from . import nx, smart_alerts

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "alerts_config.json"
STATE_PATH = ROOT / ".alerts_state.json"

DEFAULT_CONFIG = {
    "enabled": True,
    "symbols": default_watchlist(),
    "timeframe": "5m",
    "spike_atr": 3.0,
    "volume_mult": 3.0,
    "rsi_alerts": True,
    "level_alerts": True,
    "setup_alerts": True,
    "min_confidence": 70,
    "interval_seconds": 60,
    "telegram_token": "",
    "telegram_chat_id": "",
    "ntfy_topic": "",
    # قرارات بس (★ شراء / ▼ بيع / استنى) في سطر واحد، من غير "حجم غير طبيعي" وكلام كتير
    "decisions_only": True,
    # التنبيهات الذكية (نزول/طلوع حاد، كسر دعم، بيع قوي، RSI، قرب مقاومة، فرصة صفقة)
    "smart": dict(smart_alerts.DEFAULTS),
    # ماسح NX: بيلف على أكبر 100 عملة في Binance ويبعتلك على الفون أي فرصة شراء/بيع بثقة 70+
    "nx": dict(nx.DEFAULTS),
}


@dataclass
class Alert:
    key: str      # عشان منبعتش نفس التنبيه مرتين
    symbol: str
    text: str
    level: str = "warn"   # danger / warn / good (بيحدد أولوية الإشعار على الفون)


# ---------------- الإعدادات ----------------

def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    cfg["smart"] = {**smart_alerts.DEFAULTS, **(cfg.get("smart") or {})}
    cfg["nx"] = {**nx.DEFAULTS, **(cfg.get("nx") or {})}
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def _save_state(state: dict) -> None:
    # نحتفظ بآخر 500 تنبيه بس
    items = sorted(state.items(), key=lambda kv: kv[1])[-500:]
    STATE_PATH.write_text(json.dumps(dict(items)), encoding="utf-8")


# ---------------- الكشف ----------------

def _fmt(x: float) -> str:
    return f"{x:,.2f}" if x >= 1 else f"{x:.6g}"


def detect(df, symbol: str, name: str, cfg: dict) -> list[Alert]:
    """يدوّر على الحاجات الشاذة في آخر شمعة مقفولة."""
    if len(df) < 40:
        return []
    d = ind.add_all(df)
    closed, prev = d.iloc[-2], d.iloc[-3]  # آخر شمعة مقفولة (اللي بعدها لسه بتتحرك)
    t = str(d.index[-2])
    out: list[Alert] = []

    body = float(closed["close"] - closed["open"])
    atr_prev = float(prev["atr"])
    if atr_prev > 0 and abs(body) >= cfg["spike_atr"] * atr_prev:
        arrow = "🚀 طلوع" if body > 0 else "💥 نزول"
        pct = body / float(closed["open"]) * 100
        out.append(Alert(f"{symbol}|spike|{t}", symbol,
                         f"{arrow} مفاجئ في {name}: {pct:+.2f}% في شمعة واحدة ({cfg['timeframe']}). السعر {_fmt(closed['close'])}"))

    vol = d["volume"].fillna(0)
    avg = float(vol.iloc[-22:-2].mean())
    if avg > 0 and float(closed["volume"]) >= cfg["volume_mult"] * avg:
        ratio = float(closed["volume"]) / avg
        out.append(Alert(f"{symbol}|volume|{t}", symbol,
                         f"📊 حجم تداول غير طبيعي في {name}: {ratio:.1f}x المتوسط. السعر {_fmt(closed['close'])}"))

    if cfg.get("rsi_alerts"):
        r_now, r_prev = float(closed["rsi"]), float(prev["rsi"])
        if r_prev < 70 <= r_now:
            out.append(Alert(f"{symbol}|rsi70|{t}", symbol, f"🔥 {name} دخل تشبع شراء (RSI {r_now:.0f}). خلي بالك من تصحيح."))
        if r_prev > 30 >= r_now:
            out.append(Alert(f"{symbol}|rsi30|{t}", symbol, f"🧊 {name} دخل تشبع بيع (RSI {r_now:.0f}). متستعجلش تشتري."))

    if cfg.get("level_alerts"):
        support, resistance = ind.support_resistance(d.iloc[:-2])
        c, pc = float(closed["close"]), float(prev["close"])
        if pc <= resistance < c:
            out.append(Alert(f"{symbol}|break_up|{t}", symbol, f"⬆️ {name} اخترق المقاومة {_fmt(resistance)}. السعر {_fmt(c)}"))
        if pc >= support > c:
            out.append(Alert(f"{symbol}|break_down|{t}", symbol, f"⬇️ {name} كسر الدعم {_fmt(support)}. السعر {_fmt(c)}"))
    return out


def check_once(cfg: dict | None = None, send: bool = True) -> tuple[list[Alert], list[str]]:
    """يلف على كل الأصول مرة واحدة. بيرجع التنبيهات الجديدة + الأخطاء."""
    cfg = cfg or load_config()
    state = _load_state()
    clear_cache()
    new, errors = [], []
    # التنبيهات القديمة (حجم/RSI/شمعة كبيرة) مش قرارات: لو decisions_only بنكتفي بالذكية وNX تحت
    for sym in [] if cfg.get("decisions_only", True) else cfg["symbols"]:
        try:
            asset = resolve(sym)
            found = detect(get_candles(asset, cfg["timeframe"]), asset.key, asset.name_ar, cfg)
            if cfg.get("setup_alerts"):
                a = analyze_df(get_candles(asset, "1d"), asset, "1d")
                s = build_setup(a)
                if s and s.confidence >= cfg["min_confidence"]:
                    day = str(a.candles.index[-1])[:10]
                    found.append(Alert(
                        f"{asset.key}|setup|{day}", asset.key,
                        f"★ {asset.key} — وقت شراء (ثقة {s.confidence}) | {_fmt(s.entry)} · "
                        f"بيع عند {_fmt(s.target1)} · اخرج تحت {_fmt(s.stop)}",
                    ))
            for al in found:
                if al.key not in state:
                    state[al.key] = time.time()
                    new.append(al)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{sym}: {e}")
    smart = cfg.get("smart")
    if smart and smart.get("symbols"):
        seen = {k[6:]: v for k, v in state.items() if k.startswith("smart:")}
        found, errs = smart_alerts.scan(smart, seen)
        for al in found:
            state[f"smart:{al.key}"] = seen[al.key]
            new.append(Alert(f"smart:{al.key}", al.symbol, smart_alerts.short(al), al.level))
        errors += errs
    # مراكز المحفظة اللي مدير المحفظة سجلها (nexus_portfolio.json)
    from . import portfolio as pfm
    from .team import prices_for
    pf = pfm.load()
    if pf["positions"]:
        seen = {k[6:]: v for k, v in state.items() if k.startswith("smart:")}
        for al in smart_alerts.fresh(pfm.portfolio_alerts(pf, prices_for(list(pf["positions"]))), seen):
            state[f"smart:{al.key}"] = seen[al.key]
            new.append(Alert(f"smart:{al.key}", al.symbol, smart_alerts.short(al), al.level))
    # ماسح NX للسوق كله: إشارات شراء/بيع قوية (ثقة 70+) على أي عملة، مش بس اللي في قايمتك
    nxc = cfg.get("nx") or {}
    if nxc.get("enabled", True):
        last = state.get("nx:last_scan", 0)
        if time.time() - last >= 15 * 60:   # كل ربع ساعة كفاية (100 عملة)
            state["nx:last_scan"] = time.time()
            try:
                signals, errs = nx.scan(nxc)
                seen = {k[3:]: v for k, v in state.items() if k.startswith("nx:nx|")}
                for s in nx.fresh(signals, seen, int(nxc.get("cooldown_min", 360))):
                    state[f"nx:{s.key}"] = seen[s.key]
                    new.append(Alert(f"nx:{s.key}", s.base, nx.short(s), "good" if s.side == "buy" else "danger"))
                errors += errs[:3]
            except Exception as e:  # noqa: BLE001
                errors.append(f"NX: {e}")
    if send:
        for al in new:
            try:
                notify(cfg, al.text, level=al.level, short=True)
            except Exception as e:  # noqa: BLE001
                errors.append(f"الإرسال: {e}")
    _save_state(state)
    return new, errors


# ---------------- الإرسال ----------------

def _post(url: str, data: bytes, headers: dict | None = None) -> None:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=15) as r:
        r.read()


def notify(cfg: dict, text: str, level: str = "warn", short: bool = False) -> list[str]:
    """يبعت التنبيه على كل القنوات المتظبطة (بإشعار وصوت على الفون). بيرجع أسماء القنوات اللي اتبعت عليها.

    short=True: الرسالة زي ما هي (قرار في سطر واحد)، من غير مقدمة ولا ذيل.
    """
    msg = text if short else f"NEXUS_TRADE\n{text}\n\n(تنبيه آلي، مش نصيحة مالية)"
    sent = []
    if cfg.get("telegram_token") and cfg.get("telegram_chat_id"):
        url = f"https://api.telegram.org/bot{cfg['telegram_token']}/sendMessage"
        # disable_notification=false: الرسالة بترن وتطلع إشعار على الفون زي أي شات
        _post(url, urllib.parse.urlencode({"chat_id": cfg["telegram_chat_id"], "text": msg,
                                           "disable_notification": "false"}).encode())
        sent.append("telegram")
    if cfg.get("ntfy_topic"):
        prio = {"danger": "5", "good": "4"}.get(level, "4")
        _post(f"https://ntfy.sh/{urllib.parse.quote(cfg['ntfy_topic'])}", msg.encode("utf-8"),
              {"Title": "NEXUS_TRADE", "Priority": prio,
               "Tags": {"danger": "red_circle", "good": "star"}.get(level, "bell")})
        sent.append("ntfy")
    return sent


def telegram_chat_id(token: str) -> str | None:
    """بعد ما تبعت أي رسالة للبوت، دي بتجيب رقم المحادثة بتاعتك."""
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15) as r:
        data = json.load(r)
    for upd in reversed(data.get("result", [])):
        chat = (upd.get("message") or {}).get("chat")
        if chat:
            return str(chat["id"])
    return None


def run_forever() -> None:
    print("🤖 Li بيراقب السوق... (اقفل الشباك ده عشان توقف التنبيهات)")
    while True:
        cfg = load_config()
        if cfg.get("enabled", True):
            try:
                new, errors = check_once(cfg)
                stamp = time.strftime("%H:%M:%S")
                print(f"[{stamp}] تنبيهات جديدة: {len(new)}" + (f" · أخطاء: {len(errors)}" if errors else ""))
                for al in new:
                    print("   ", al.text)
            except Exception as e:  # noqa: BLE001
                print("خطأ:", e)
        time.sleep(max(30, int(cfg.get("interval_seconds", 60))))
