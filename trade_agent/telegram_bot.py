"""بوت تليجرام NEXUS TRADE: اختار العملة بالزراير ← اختار الفريم ← إشارة NX في ثانية.

التشغيل:
    py -m trade_agent bot            (أو run_bot.bat على الكمبيوتر)

التوكن (من @BotFather) بيتقري من أول مكان موجود فيه:
    1) متغير البيئة NEXUS_TELEGRAM_TOKEN (أو TELEGRAM_BOT_TOKEN)
    2) nexus_secrets.json  → "telegram_token"
    3) alerts_config.json  → "telegram_token"

اختياري: NEXUS_TELEGRAM_ALLOWED = "123,456" (أرقام الحسابات المسموح لها تستخدم البوت). لو فاضي: البوت مفتوح لأي حد.

الأوامر:
    /start    القائمة الرئيسية
    /analyze  اختار عملة (أو مباشرة: /analyze SOL 15m)
    /top      أقوى إشارات NX في السوق دلوقتي
    /alerts   العملات اللي بتراقبها (البوت يبعتلك أول ما تطلع إشارة قوية)
    /help     شرح سريع

نفس درجة NX (0-100) اللي على الموقع وفي التطبيق، بنفس الفلاتر. Spot بس: البوت بيقترح، عمره ما بينفذ صفقات.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

from . import nx
from .assets import COMMODITIES, POPULAR_CRYPTO, resolve
from .data import get_candles

log = logging.getLogger("nexus.bot")

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "telegram_bot_state.json"

PER_PAGE = 3
TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"]
DEFAULT_TF = "1h"
ALERT_MIN_CONF = 70
ALERT_COOLDOWN_SEC = 6 * 3600
ALERT_EVERY_SEC = int(os.environ.get("NEXUS_BOT_INTERVAL", "300"))
DISCLAIMER = "للتعليم فقط · مش نصيحة مالية · Spot بس"
LINE = "━━━━━━━━━━━━━━"

ICONS = {"GOLD": "🥇", "SILVER": "🥈", "OIL": "🛢️", "BRENT": "🛢️", "BTC": "₿", "ETH": "💠", "BNB": "🔶", "SOL": "🟣",
         "XRP": "✖️", "ADA": "🔷", "DOGE": "🐕", "TON": "💎", "AVAX": "🔺", "LINK": "🔗", "DOT": "⚪", "LTC": "🪙",
         "TRX": "🔻", "MATIC": "🟪", "SHIB": "🐶"}

# الأزواج اللي بتظهر في الزراير: السلع الأول وبعدين أشهر الكريبتو
PAIRS: list[str] = list(COMMODITIES) + POPULAR_CRYPTO


def pair_label(key: str) -> str:
    quote = "USD" if key in COMMODITIES else "USDT"
    return f"{ICONS.get(key, '🪙')} {key}/{quote}"


# ---------------- الحالة (المراقبة) ----------------

def load_state(path: Path | None = None) -> dict:
    path = path or STATE_PATH
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st.setdefault("chats", {})   # chat_id → {"pairs": [...], "tf": "1h"}
    st.setdefault("sent", {})    # chat|pair|tf|side → وقت آخر إشعار
    return st


def save_state(st: dict, path: Path | None = None) -> None:
    path = path or STATE_PATH
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def chat_cfg(st: dict, chat_id: int | str) -> dict:
    c = st["chats"].setdefault(str(chat_id), {})
    c.setdefault("pairs", [])
    c.setdefault("tf", DEFAULT_TF)
    return c


def toggle_watch(st: dict, chat_id: int | str, key: str) -> bool:
    """بتضيف/تشيل العملة من المراقبة. بترجع True لو بقت متراقبة."""
    pairs = chat_cfg(st, chat_id)["pairs"]
    if key in pairs:
        pairs.remove(key)
        return False
    pairs.append(key)
    return True


# ---------------- التحليل ----------------

def df_to_rows(df) -> list:
    """DataFrame الشموع (من data.get_candles) → صفوف بشكل Binance عشان nx.score."""
    ts = [int(t.timestamp() * 1000) for t in df.index]
    return [[t, o, h, lo, c, v] for t, o, h, lo, c, v in
            zip(ts, df["open"], df["high"], df["low"], df["close"], df["volume"])]


def analyze_pair(key: str, tf: str) -> nx.NxResult:
    """بتجيب الشموع (Binance لحظي، والسلع من عقود Binance أو Yahoo) وبتحسب NX. بلوكينج → شغّلها في thread."""
    return nx.score(df_to_rows(get_candles(resolve(key), tf)))


def _bar(conf: int) -> str:
    n = max(0, min(10, conf // 10))
    return "🟩" * n + "⬜" * (10 - n)


def signal_text(key: str, tf: str, r: nx.NxResult, now: str | None = None) -> str:
    """رسالة الإشارة (HTML): القرار في سطر واضح، وبعدين الأرقام، وخطة الصفقة لو فيه إشارة."""
    tf_ar = nx.TF_AR.get(tf, tf)
    side = r.side
    trend = {"up": "طالع 📈", "down": "نازل 📉", "side": "عرضي ↔️"}[r.trend]
    if side == "buy":
        head, decision, conf = "⭐", "🟢 <b>القرار: وقت شراء</b>", r.buy
    elif side == "sell":
        head, decision, conf = "🔻", "🔴 <b>القرار: لو معاك بيع · لو مش معاك استنى</b>", r.sell
    else:
        head, decision, conf = "⏸️", "⚪ <b>القرار: استنى</b> — مفيش إشارة قوية دلوقتي", max(r.buy, r.sell)
    lines = [
        f"{head} <b>{html.escape(pair_label(key))}</b> · {tf_ar}",
        LINE,
        decision,
        f"<b>NX {conf}/100</b>  {_bar(conf)}",
        "",
        f"💵 السعر: <code>{nx.fmt(r.price)}</code>  ({r.change:+.2f}% آخر 24 شمعة)",
        f"🧭 الاتجاه: {trend} · NX Trend {'🟢' if r.nx_trend > 0 else '🔴'}",
        f"🧱 دعم / مقاومة: <code>{nx.fmt(r.support)}</code> / <code>{nx.fmt(r.resistance)}</code>",
        f"🌡️ RSI {r.rsi:.0f} · شراء {r.buy} · بيع {r.sell}",
    ]
    if side:
        pl = r.plan()
        lines.append(LINE)
        if side == "buy":
            lines += [
                f"🎯 اشتري حوالي: <code>{nx.fmt(pl['entry'])}</code>",
                f"✅ بيع نص الكمية عند <code>{nx.fmt(pl['t1'])}</code> والباقي عند <code>{nx.fmt(pl['t2'])}</code>",
                f"🚪 لو نزل تحت <code>{nx.fmt(pl['stop'])}</code> ({(pl['stop'] / pl['entry'] - 1) * 100:+.1f}%): بيع واخرج",
            ]
        else:
            lines.append(f"📉 أقرب دعم ممكن ينزل له: <code>{nx.fmt(r.support)}</code>")
    checks = r.sell_checks if (side == "sell" or (not side and r.sell > r.buy)) else r.buy_checks
    lines.append("<blockquote expandable>" + "\n".join(f"{'✅' if ok else '❌'} {html.escape(t)}" for t, ok in checks)
                 + "</blockquote>")
    lines.append(f"<i>🕒 {now or datetime.now().strftime('%H:%M:%S')} · {DISCLAIMER}</i>")
    return "\n".join(lines)


def alert_line(key: str, tf: str, r: nx.NxResult) -> str:
    """إشعار المراقبة: قرار واحد في سطر (زي nx.short)."""
    act = "وقت شراء" if r.side == "buy" else "لو معاك بيع · لو مش معاك استنى"
    icon = "★" if r.side == "buy" else "▼"
    return f"{icon} <b>{html.escape(key)}</b> — {act} (NX {r.confidence} · {nx.TF_AR.get(tf, tf)}) | <code>{nx.fmt(r.price)}</code>"


def top_text(signals: list, tf: str, limit: int = 6) -> str:
    if not signals:
        return (f"🔍 <b>أقوى إشارات NX</b> · {nx.TF_AR.get(tf, tf)}\n{LINE}\n"
                "مفيش إشارات قوية دلوقتي. عدم الدخول قرار برضه 👌")
    out = [f"🔍 <b>أقوى إشارات NX</b> · {nx.TF_AR.get(tf, tf)}", LINE]
    for s in sorted(signals, key=lambda x: -x.confidence)[:limit]:
        out.append(f"{'⭐' if s.side == 'buy' else '🔻'} <b>{html.escape(s.base)}</b>  NX {s.confidence}  "
                   f"<code>{nx.fmt(s.r.price)}</code>  "
                   f"{'وقت شراء' if s.side == 'buy' else 'لو معاك بيع'}")
    out.append(f"<i>{DISCLAIMER}</i>")
    return "\n".join(out)


# ---------------- الزراير ----------------
# callback_data (أقل من 64 بايت):
#   m              القائمة الرئيسية
#   p:<page>       صفحة العملات
#   s:<pair>       اخترت عملة → اختار الفريم
#   a:<pair>:<tf>  حلّل
#   w:<pair>:<tf>  راقب/متراقبش
#   t:<tf>         أقوى الإشارات
#   x              ولا حاجة (زرار رقم الصفحة)

def _kb():
    from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
    return B, M


def pages_count() -> int:
    return (len(PAIRS) + PER_PAGE - 1) // PER_PAGE


def main_menu_kb():
    B, M = _kb()
    return M([
        [B("📊 حلّل عملة", callback_data="p:0")],
        [B("🔍 أقوى الإشارات", callback_data=f"t:{DEFAULT_TF}"), B("🔔 المراقبة", callback_data="al")],
        [B("ℹ️ إزاي أستخدمه", callback_data="h")],
    ])


def pairs_kb(page: int):
    """3 عملات في الصفحة + ← رقم الصفحة → + رجوع (زي بوتات التداول المشهورة)."""
    B, M = _kb()
    n = pages_count()
    page %= n
    rows = [[B(pair_label(k), callback_data=f"s:{k}")] for k in PAIRS[page * PER_PAGE:(page + 1) * PER_PAGE]]
    rows.append([B("←", callback_data=f"p:{(page - 1) % n}"), B(f"{page + 1}/{n}", callback_data="x"),
                 B("→", callback_data=f"p:{(page + 1) % n}")])
    rows.append([B("⬅️ رجوع", callback_data="m")])
    return M(rows)


def page_of(key: str) -> int:
    return PAIRS.index(key) // PER_PAGE if key in PAIRS else 0


def tf_kb(key: str):
    B, M = _kb()
    btn = [B(nx.TF_AR.get(t, t), callback_data=f"a:{key}:{t}") for t in TIMEFRAMES]
    return M([btn[:3], btn[3:], [B("⬅️ رجوع", callback_data=f"p:{page_of(key)}")]])


def result_kb(key: str, tf: str, watching: bool):
    B, M = _kb()
    return M([
        [B("🔄 تحديث", callback_data=f"a:{key}:{tf}"), B("⏱ فريم تاني", callback_data=f"s:{key}")],
        [B("🔕 بطّل مراقبة" if watching else "🔔 نبّهني على الإشارة", callback_data=f"w:{key}:{tf}")],
        [B("📊 عملة تانية", callback_data=f"p:{page_of(key)}"), B("🏠 الرئيسية", callback_data="m")],
    ])


def top_kb(tf: str):
    B, M = _kb()
    return M([
        [B(nx.TF_AR.get(t, t), callback_data=f"t:{t}") for t in ("15m", "1h", "4h", "1d")],
        [B("🏠 الرئيسية", callback_data="m")],
    ])


def alerts_text(cfg: dict) -> str:
    pairs = cfg["pairs"]
    if not pairs:
        return ("🔔 <b>المراقبة</b>\n" + LINE + "\nمش بتراقب أي عملة لسه.\n"
                "افتح أي عملة واضغط «🔔 نبّهني على الإشارة»، وأنا هبعتلك أول ما تطلع إشارة NX قوية (70+).")
    return ("🔔 <b>المراقبة</b> · " + nx.TF_AR.get(cfg["tf"], cfg["tf"]) + "\n" + LINE + "\n"
            + "\n".join(f"• {html.escape(pair_label(k))}" for k in pairs)
            + f"\n\nبفحص كل {max(1, ALERT_EVERY_SEC // 60)} دقايق وببعتلك سطر واحد بالقرار أول ما تطلع إشارة 70+."
            + "\nاضغط على أي عملة عشان تشيلها.")


def alerts_kb(cfg: dict):
    B, M = _kb()
    rows = [[B(f"🔕 {pair_label(k)}", callback_data=f"w:{k}:{cfg['tf']}")] for k in cfg["pairs"]]
    rows.append([B(("• " if cfg["tf"] == t else "") + nx.TF_AR.get(t, t), callback_data=f"af:{t}")
                 for t in ("15m", "1h", "4h", "1d")])
    rows.append([B("➕ ضيف عملة", callback_data="p:0"), B("🏠 الرئيسية", callback_data="m")])
    return M(rows)


WELCOME = ("⚡ <b>NEXUS TRADE</b> · بوت الإشارات\n" + LINE + "\n"
           "اختار العملة ← اختار الفريم ← تاخد إشارة NX فورًا:\n"
           "⭐ وقت شراء  ·  🔻 لو معاك بيع  ·  ⏸️ استنى\n\n"
           "<i>" + DISCLAIMER + "</i>")

HELP = ("ℹ️ <b>إزاي تستخدم البوت</b>\n" + LINE + "\n"
        "1) «📊 حلّل عملة» ← اختار من الزراير (← → للصفحات)\n"
        "2) اختار الفريم (دقيقة لحد يوم)\n"
        "3) هتاخد القرار + درجة NX من 100 + السعر والدعم والمقاومة\n\n"
        "⚡ أسرع: اكتب <code>/analyze SOL 15m</code> أو بس اسم العملة: <code>BTC</code>\n"
        "🔔 «نبّهني» = أبعتلك سطر واحد أول ما تطلع إشارة 70+\n"
        "🔍 /top = أقوى إشارات في أكبر عملات Binance\n\n"
        "<b>NX</b> = قوة الإشارة من 100 (نفس الرقم اللي على الموقع). 70+ = قوية.\n"
        "<i>" + DISCLAIMER + "</i>")


# ---------------- الإعدادات ----------------

def load_token() -> str:
    for env in ("NEXUS_TELEGRAM_TOKEN", "TELEGRAM_BOT_TOKEN"):
        if os.environ.get(env, "").strip():
            return os.environ[env].strip()
    for name in ("nexus_secrets.json", "alerts_config.json"):
        try:
            tok = json.loads((ROOT / name).read_text(encoding="utf-8")).get("telegram_token", "")
        except (OSError, ValueError):
            continue
        if tok.strip():
            return tok.strip()
    return ""


def allowed_ids() -> set[int]:
    raw = os.environ.get("NEXUS_TELEGRAM_ALLOWED", "")
    return {int(x) for x in raw.replace(" ", "").split(",") if x.lstrip("-").isdigit()}


def parse_query(args: list[str]) -> tuple[str | None, str]:
    """'/analyze sol 15m' أو 'ذهب' → (المفتاح، الفريم)."""
    key, tf = None, DEFAULT_TF
    for a in args:
        if a.lower() in TIMEFRAMES:
            tf = a.lower()
        elif key is None:
            try:
                key = resolve(a).key
            except ValueError:
                pass
    return key, tf


# ---------------- الهاندلرز ----------------

def build_app(token: str):
    from telegram import BotCommand, Update
    from telegram.constants import ParseMode
    from telegram.error import BadRequest
    from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler,
                              filters)

    allowed = allowed_ids()
    state = load_state()
    lock = asyncio.Lock()

    def ok(update: Update) -> bool:
        u = update.effective_user
        return not allowed or (u is not None and u.id in allowed)

    async def show(update: Update, text: str, kb=None) -> None:
        """لو جاي من زرار: عدّل نفس الرسالة (أسرع وأنضف). لو أمر: رسالة جديدة."""
        q = update.callback_query
        if q is not None:
            try:
                await q.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb,
                                          disable_web_page_preview=True)
            except BadRequest as e:  # "message is not modified" لما التحديث يطلع نفس الأرقام
                if "not modified" not in str(e).lower():
                    raise
        else:
            await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb,
                                                      disable_web_page_preview=True)

    async def do_analyze(update: Update, key: str, tf: str) -> None:
        q = update.callback_query
        if q is not None:
            await show(update, f"⏳ بحلّل <b>{html.escape(pair_label(key))}</b> · {nx.TF_AR.get(tf, tf)}…")
            msg = None
        else:
            msg = await update.effective_message.reply_text(
                f"⏳ بحلّل <b>{html.escape(pair_label(key))}</b> · {nx.TF_AR.get(tf, tf)}…", parse_mode=ParseMode.HTML)
        try:
            r = await asyncio.to_thread(analyze_pair, key, tf)
            text = signal_text(key, tf, r)
        except Exception as e:  # noqa: BLE001
            log.warning("analyze %s %s: %s", key, tf, e)
            text = f"⚠️ مقدرتش أجيب بيانات {html.escape(key)} دلوقتي. جرّب تاني بعد شوية."
        kb = result_kb(key, tf, key in chat_cfg(state, update.effective_chat.id)["pairs"])
        if msg is None:
            await show(update, text, kb)
        else:
            await msg.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)

    async def do_top(update: Update, tf: str) -> None:
        await show(update, f"🔍 بلف على أكبر عملات Binance · {nx.TF_AR.get(tf, tf)}…")
        try:
            sigs, _ = await asyncio.to_thread(nx.scan, {"timeframes": [tf], "top": 40, "min_confidence": 70})
            text = top_text(sigs, tf)
        except Exception as e:  # noqa: BLE001
            log.warning("top: %s", e)
            text = "⚠️ مقدرتش أوصل لـ Binance دلوقتي. جرّب تاني بعد شوية."
        await show(update, text, top_kb(tf))

    async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not ok(update):
            return
        await show(update, WELCOME, main_menu_kb())

    async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if ok(update):
            await show(update, HELP, main_menu_kb())

    async def cmd_analyze(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not ok(update):
            return
        key, tf = parse_query(context.args or [])
        if key:
            await do_analyze(update, key, tf)
        else:
            await show(update, "📊 <b>اختار العملة</b>", pairs_kb(0))

    async def cmd_top(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if ok(update):
            _, tf = parse_query(context.args or [])
            await do_top(update, tf)

    async def cmd_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if ok(update):
            cfg = chat_cfg(state, update.effective_chat.id)
            await show(update, alerts_text(cfg), alerts_kb(cfg))

    async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """لو كتب اسم عملة على طول (BTC أو ذهب أو SOL 15m) → حلّلها."""
        if not ok(update):
            return
        words = (update.effective_message.text or "").split()
        key, tf = parse_query(words[:3])
        if key:
            await do_analyze(update, key, tf)
        else:
            await show(update, WELCOME, main_menu_kb())

    async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        q = update.callback_query
        if not ok(update):
            await q.answer("مش مسموح", show_alert=True)
            return
        data = q.data or ""
        chat = update.effective_chat.id
        if data.startswith("w:"):
            _, key, tf = data.split(":")
            async with lock:
                on = toggle_watch(state, chat, key)
                save_state(state)
            await q.answer("🔔 هبعتلك أول ما تطلع إشارة قوية" if on else "🔕 بطّلت أراقبها")
            msg_text = q.message.text if q.message else ""
            if msg_text.startswith("🔔"):   # جاي من شاشة المراقبة
                cfg = chat_cfg(state, chat)
                await show(update, alerts_text(cfg), alerts_kb(cfg))
            else:
                await q.edit_message_reply_markup(result_kb(key, tf, on))
            return
        await q.answer()   # يشيل علامة التحميل من الزرار فورًا
        if data == "x":
            return
        if data == "m":
            await show(update, WELCOME, main_menu_kb())
        elif data == "h":
            await show(update, HELP, main_menu_kb())
        elif data.startswith("p:"):
            await show(update, "📊 <b>اختار العملة</b>", pairs_kb(int(data[2:])))
        elif data.startswith("s:"):
            key = data[2:]
            await show(update, f"{html.escape(pair_label(key))}\n⏱ <b>اختار الفريم</b>", tf_kb(key))
        elif data.startswith("a:"):
            _, key, tf = data.split(":")
            await do_analyze(update, key, tf)
        elif data.startswith("t:"):
            await do_top(update, data[2:])
        elif data == "al":
            cfg = chat_cfg(state, chat)
            await show(update, alerts_text(cfg), alerts_kb(cfg))
        elif data.startswith("af:"):
            async with lock:
                cfg = chat_cfg(state, chat)
                cfg["tf"] = data[3:]
                save_state(state)
            await show(update, alerts_text(cfg), alerts_kb(cfg))

    async def watch_job(context: ContextTypes.DEFAULT_TYPE) -> None:
        """كل كام دقيقة: افحص العملات المتراقبة وابعت سطر واحد لكل إشارة قوية جديدة."""
        wanted = {(k, c["tf"]) for c in state["chats"].values() for k in c.get("pairs", [])}
        if not wanted:
            return
        results: dict = {}

        def run():
            for k, tf in wanted:
                try:
                    results[(k, tf)] = analyze_pair(k, tf)
                except Exception as e:  # noqa: BLE001
                    log.info("watch %s %s: %s", k, tf, e)

        await asyncio.to_thread(run)
        now = time.time()
        changed = False
        for chat, c in list(state["chats"].items()):
            for k in c.get("pairs", []):
                r = results.get((k, c["tf"]))
                if r is None or not r.side or r.confidence < ALERT_MIN_CONF:
                    continue
                sk = f"{chat}|{k}|{c['tf']}|{r.side}"
                if now - state["sent"].get(sk, 0) < ALERT_COOLDOWN_SEC:
                    continue
                B, M = _kb()
                try:
                    await context.bot.send_message(int(chat), alert_line(k, c["tf"], r), parse_mode=ParseMode.HTML,
                                                   reply_markup=M([[B("📊 التفاصيل", callback_data=f"a:{k}:{c['tf']}")]]))
                    state["sent"][sk] = now
                    changed = True
                except Exception as e:  # noqa: BLE001
                    log.warning("send %s: %s", chat, e)
        if changed:
            state["sent"] = {k: v for k, v in state["sent"].items() if now - v < 2 * ALERT_COOLDOWN_SEC}
            async with lock:
                save_state(state)

    async def post_init(app: Application) -> None:
        await app.bot.set_my_commands([
            BotCommand("start", "القائمة الرئيسية"),
            BotCommand("analyze", "حلّل عملة (مثال: /analyze SOL 15m)"),
            BotCommand("top", "أقوى إشارات NX دلوقتي"),
            BotCommand("alerts", "العملات اللي بتراقبها"),
            BotCommand("help", "إزاي أستخدمه"),
        ])
        try:
            await app.bot.set_my_description(
                "⚡ NEXUS TRADE — إشارات NX لحظية للذهب والفضة والبترول والكريبتو.\n"
                "/start — افتح القائمة واختار العملة بالزراير.\n" + DISCLAIMER)
            await app.bot.set_my_short_description("إشارات NX لحظية · NEXUS TRADE")
        except Exception:  # noqa: BLE001
            pass

    app = Application.builder().token(token).post_init(post_init).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("analyze", cmd_analyze))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CommandHandler("alerts", cmd_alerts))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    if app.job_queue is not None:
        app.job_queue.run_repeating(watch_job, interval=ALERT_EVERY_SEC, first=20)
    else:
        log.warning("job-queue مش متسطب: المراقبة مش هتشتغل (pip install \"python-telegram-bot[job-queue]\")")
    return app


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    token = load_token()
    if not token:
        print("❌ مفيش توكن للبوت.\n"
              "1) افتح @BotFather في تليجرام ← /newbot ← خد التوكن\n"
              "2) حطه في nexus_secrets.json كده: {\"telegram_token\": \"123:ABC...\"}\n"
              "   أو في متغير البيئة NEXUS_TELEGRAM_TOKEN")
        return 1
    print("🤖 بوت NEXUS TRADE شغال… افتح البوت في تليجرام واكتب /start (اقفل الشباك ده عشان توقفه)")
    build_app(token).run_polling(drop_pending_updates=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
