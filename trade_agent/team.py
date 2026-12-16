"""🤝 فريق NEXUS: أربعة متخصصين بيشتغلوا معاك في جروب شات واحد.

- 🎯 محلل الصفقات: يحلل الفرص ويقولك بوضوح: اشتري / بيع / استنى، بالأرقام.
- 🛡️ محلل المخاطر: اتجاه السوق العام (BTC كبوصلة) والمخاطر على كل مركز معاك.
- 💰 المستشار المالي: توزيع المحفظة، حجم الصفقة، الكاش، والانضباط.
- 📋 مدير المحفظة: بيسجل اللي اشتريته/بعته ويبلّغ الفريق كله، ويتابع الوقف والهدف.

العقل: Claude (لو فيه مفتاح) أو Ollama على الجهاز، وإلا ردود ذكية مبنية على أدوات التحليل نفسها.
كل عضو بياخد نفس البيانات الحقيقية (المحفظة + التحليل اللحظي) عشان ميألفش أرقام.
"""

from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from . import portfolio as pfm
from .analyzer import Analysis, analyze
from .assets import resolve
from .data import get_candles, map_parallel
from .ideas import AVOID, BUY, WAIT, WATCH, idea_from
from .jarvis import OLLAMA_URL, find_symbols
from .setups import build_setup
from .smart_alerts import fmt


@dataclass(frozen=True)
class Member:
    id: str
    name: str
    emoji: str
    role: str
    prompt: str


COMMON = (
    "إنت عضو في فريق تداول داخل منصة NEXUS_TRADE، والفريق بيشتغل لصالح HOSS في جروب شات واحد. "
    "اتكلم عامية مصرية، جمل قصيرة ومباشرة، ومن تخصصك إنت بس (متعيدش كلام زمايلك). "
    "HOSS بيتداول Spot بس (من غير رافعة ولا بيع على المكشوف): يعني \"بيع\" معناها يبيع اللي معاه. "
    "استخدم الأرقام اللي في \"البيانات الحقيقية\" بس، ومتألفش أسعار. لو معلومة مش موجودة قول إنها مش متاحة. "
    "متوعدش أبدًا بمكسب مضمون. خلي ردك تحت 120 كلمة إلا لو اتطلب تفصيل. "
    "ابدأ بالخلاصة في سطر واحد، وبعدين النقط. ده مش نصيحة مالية والقرار قرار HOSS."
)

MEMBERS: dict[str, Member] = {
    "trader": Member(
        "trader", "محلل الصفقات", "🎯", "الفرص والإشارات: اشتري / بيع / استنى",
        "إنت 🎯 محلل الصفقات. شغلتك الفرص والإشارات بس. لكل أصل اتسأل عنه أو في المحفظة "
        "قول حكم واضح: **اشتري** أو **بيع** (للي معاه) أو **استنى**، ومعاه: الدخول، وقف الخسارة، الهدف، "
        "ودرجة الثقة لو موجودة. لو مفيش فرصة واضحة قول استنى ووضّح هيستنى إيه بالظبط (سعر أو إشارة).",
    ),
    "risk": Member(
        "risk", "محلل المخاطر", "🛡️", "اتجاه السوق العام والمخاطر",
        "إنت 🛡️ محلل المخاطر. شغلتك: اتجاه السوق العام (البيتكوين بوصلة الكريبتو) ومستوى الخطر دلوقتي "
        "(منخفض/متوسط/عالي) وليه، والمخاطر على كل مركز في محفظة HOSS: المسافة للوقف، كسر دعم، تشبع، تقلب. "
        "حذّر بوضوح لو فيه خطر، وقول إيه السعر اللي لو كسره يبقى لازم يتصرف.",
    ),
    "advisor": Member(
        "advisor", "المستشار المالي", "💰", "توزيع المحفظة وحجم الصفقة",
        "إنت 💰 المستشار المالي. شغلتك إدارة الفلوس: توزيع المحفظة ونسبة كل أصل، التركيز الزيادة، "
        "حجم الصفقة المناسب (مخاطرة 1% من رأس المال في الصفقة)، قد إيه يفضل كاش، وتأمين المكسب. "
        "اديله خطوة عملية واحدة أو اتنين يعملهم دلوقتي.",
    ),
    "manager": Member(
        "manager", "مدير المحفظة", "📋", "يسجل صفقاتك ويبلّغ الفريق",
        "إنت 📋 مدير المحفظة. بتسجل اللي HOSS اشتراه أو باعه وبتبلّغ باقي الفريق. "
        "اعرض حالة المحفظة بالأرقام (الكمية، المتوسط، الربح/الخسارة، الوقف والهدف) واللي محتاج متابعة. "
        "لو HOSS قالك اشترى أو باع ومش واضح الكمية أو السعر، اسأله عنهم.",
    ),
}

ORDER = ["trader", "risk", "advisor", "manager"]
ALL = "all"

MENTIONS = {
    "trader": ["محلل الصفقات", "الصفقات", "@trader"],
    "risk": ["المخاطر", "المخاطره", "@risk"],
    "advisor": ["المستشار", "الخبير", "المالي", "@advisor"],
    "manager": ["مدير المحفظة", "مدير المحفظه", "المدير", "@manager", "المحفظة", "المحفظه"],
}


def route(text: str, chosen: str) -> list[str]:
    """مين يرد: اللي اختاره HOSS، أو اللي اتنادى باسمه في الرسالة."""
    if chosen != ALL:
        return [chosen]
    called = [mid for mid in ORDER if any(w in text for w in MENTIONS[mid])]
    if called and ("الكل" not in text and "الفريق" not in text):
        return called
    return ["trader", "risk", "advisor"] + (["manager"] if "manager" in called else [])


# ---------------- البيانات الحقيقية ----------------

def price_now(symbol: str) -> float | None:
    try:
        return float(get_candles(resolve(symbol), "1m")["close"].iloc[-1])
    except Exception:  # noqa: BLE001
        try:
            return float(get_candles(resolve(symbol), "1h")["close"].iloc[-1])
        except Exception:  # noqa: BLE001
            return None


def prices_for(symbols: list[str]) -> dict[str, float]:
    out = {}
    for s, p, _e in map_parallel(price_now, list(symbols)):
        if p:
            out[s] = p
    return out


def _safe_analyze(sym: str, tf: str) -> Analysis | None:
    try:
        return analyze(sym, tf)
    except Exception:  # noqa: BLE001
        return None


def gather(pf: dict, text: str, tf: str) -> dict:
    """كل اللي الفريق محتاجه: الأسعار، تحليل الأصول المذكورة واللي في المحفظة، واتجاه السوق."""
    mentioned = find_symbols(text)
    coin = pfm.find_coin(pfm.normalize(text))
    if coin and coin not in mentioned:
        mentioned.append(coin)
    held = list(pf.get("positions", {}))
    syms = list(dict.fromkeys(mentioned + held))[:8]
    with ThreadPoolExecutor(max_workers=6) as ex:
        an = dict(zip(syms, ex.map(lambda s: _safe_analyze(s, tf), syms)))
        btc_d, btc_4h = ex.map(lambda t: _safe_analyze("BTC", t), ["1d", "4h"])
    prices = {s: a.price for s, a in an.items() if a}
    for s in held:
        if s not in prices:
            p = price_now(s)
            if p:
                prices[s] = p
    return {"mentioned": mentioned, "held": held, "analysis": an, "prices": prices,
            "btc_1d": btc_d, "btc_4h": btc_4h, "tf": tf}


def _a_line(a: Analysis) -> str:
    return (f"- {a.name_ar} ({a.symbol}) فريم {a.timeframe}: السعر {fmt(a.price)}، الاتجاه {a.trend}، "
            f"RSI {a.rsi:.0f} ({a.rsi_state})، دعم {fmt(a.support)}، مقاومة {fmt(a.resistance)}، ATR {fmt(a.atr)}، "
            f"التقييم {a.score}/100، MACD {'صاعد' if a.macd_up else 'نازل'}، تغير آخر 10 شموع {a.change_pct:+.2f}%.")


def context_text(pf: dict, data: dict, capital: float, risk_pct: float) -> str:
    lines = ["البيانات الحقيقية (من أدوات NEXUS دلوقتي):", "", "محفظة HOSS:",
             pfm.summary_text(pf, data["prices"]),
             f"رأس المال المعلن: {fmt(capital)}$، أقصى مخاطرة في الصفقة {risk_pct}%.", "", "التحليل:"]
    for a in data["analysis"].values():
        if a:
            lines.append(_a_line(a))
            s = build_setup(a, capital, risk_pct)
            idea = idea_from(a)
            lines.append(f"  حكم أداة الأفكار: {idea.verdict} ({idea.reason})")
            if s:
                lines.append(f"  صفقة شراء ({s.kind}) بثقة {s.confidence}/100: دخول {fmt(s.entry)}، وقف {fmt(s.stop)}، "
                             f"هدف1 {fmt(s.target1)}، هدف2 {fmt(s.target2)}، R:R 1:{s.rr:.1f}، كمية مقترحة {s.quantity:.6g}.")
    for key, label in (("btc_1d", "يومي"), ("btc_4h", "4 ساعات")):
        a = data.get(key)
        if a:
            lines.append(f"بوصلة السوق BTC ({label}): الاتجاه {a.trend}، التقييم {a.score}/100، RSI {a.rsi:.0f}.")
    return "\n".join(lines)


# ---------------- ردود من غير AI (مبنية على الأدوات) ----------------

VERDICT = {BUY: "🟢 **اشتري** (بخطة)", WAIT: "🟡 **استنى** نزول", WATCH: "🟡 **استنى**", AVOID: "🔴 **ابعد/متشتريش**"}


def _trader_rule(pf: dict, data: dict, capital: float, risk_pct: float) -> str:
    targets = data["mentioned"] or data["held"] or ["BTC"]
    out = []
    for sym in targets[:5]:
        a = data["analysis"].get(sym) or _safe_analyze(sym, data["tf"])
        if not a:
            out.append(f"- **{sym}**: مش قادر أجيب أسعاره دلوقتي.")
            continue
        pos = pf["positions"].get(sym)
        idea = idea_from(a)
        s = build_setup(a, capital, risk_pct)
        if pos:
            pct = (a.price / pos["avg"] - 1) * 100
            if a.trend == "هابط" or (pos.get("stop") and a.price <= pos["stop"]):
                v = "🔴 **بيع/احمي نفسك**: الاتجاه ضدك"
            elif pos.get("target") and a.price >= pos["target"]:
                v = "🟢 **بيع جزء**: وصل الهدف"
            elif a.rsi >= 70 and pct > 3:
                v = "🟡 **خد جزء ربح**: تشبع شراء"
            else:
                v = "🟡 **استنى (هولد)** بالوقف"
            out.append(f"- **{sym}** (معاك، {pct:+.2f}%): {v}. السعر {fmt(a.price)}، وقفك {fmt(pos.get('stop') or 0)}، "
                       f"هدفك {fmt(pos.get('target') or 0)}.")
        else:
            line = f"- **{sym}**: {VERDICT[idea.verdict]}. {idea.reason}"
            if s:
                line += (f"\n  دخول {fmt(s.entry)} · وقف {fmt(s.stop)} · هدف {fmt(s.target1)} / {fmt(s.target2)} · "
                         f"ثقة {s.confidence}/100")
            out.append(line)
    return "\n".join(out)


def _risk_rule(pf: dict, data: dict, capital: float, risk_pct: float) -> str:
    out = []
    d, h = data.get("btc_1d"), data.get("btc_4h")
    if d or h:
        down = sum(1 for a in (d, h) if a and a.trend == "هابط")
        level = "🔴 عالي" if down == 2 else ("🟡 متوسط" if down == 1 or any(a and a.rsi >= 70 for a in (d, h)) else "🟢 منخفض")
        trend = " / ".join(f"{lbl} {a.trend}" for lbl, a in (("يومي", d), ("4س", h)) if a)
        out.append(f"**مستوى الخطر في السوق: {level}** · BTC: {trend}.")
    else:
        out.append("مش قادر أقرأ اتجاه السوق دلوقتي (BTC مش متاح).")
    for sym in data["held"] + [m for m in data["mentioned"] if m not in data["held"]]:
        a = data["analysis"].get(sym)
        if not a:
            continue
        warn = []
        pos = pf["positions"].get(sym)
        if pos and pos.get("stop"):
            warn.append(f"المسافة للوقف {(a.price / pos['stop'] - 1) * 100:.1f}%")
        if a.price < a.support:
            warn.append("كسر الدعم")
        if a.rsi >= 70:
            warn.append("تشبع شراء (خطر تصحيح)")
        elif a.rsi <= 30:
            warn.append("تشبع بيع (بيع قوي)")
        if a.volatility_pct > 4:
            warn.append(f"تقلب عالي {a.volatility_pct:.1f}% للشمعة")
        if a.trend == "هابط":
            warn.append("اتجاه هابط")
        out.append(f"- **{sym}**: " + ("، ".join(warn) if warn else "مفيش خطر واضح دلوقتي")
                   + f". لو كسر {fmt(a.support)} يبقى لازم تتصرف.")
    return "\n".join(out)


def _advisor_rule(pf: dict, data: dict, capital: float, risk_pct: float) -> str:
    rs = pfm.rows(pf, data["prices"])
    invested = sum(r["value"] for r in rs)
    out = []
    if rs and invested > capital:
        out.append(f"**محفظتك {fmt(invested)}$** وده أكبر من رأس المال المكتوب في ⚙️ الإعدادات ({fmt(capital)}$). "
                   "عدّل رأس المال هناك عشان أحسبلك حجم الصفقات والكاش صح.")
        capital = invested
    elif rs:
        out.append(f"**المستثمر {fmt(invested)}$ من رأس مال {fmt(capital)}$** "
                   f"({invested / capital * 100:.0f}%)، والكاش تقريبًا {max(capital - invested, 0):,.0f}$.")
    if rs:
        for r in rs:
            out.append(f"- {r['symbol']}: {r['weight']:.0f}% من المحفظة" + (" ⚠️ تركيز عالي، متزودش فيها" if r["weight"] > 40 and len(rs) > 1 else ""))
        if len(rs) == 1:
            out.append("- كل فلوسك في أصل واحد. التنويع على 3-5 أصول بيقلل الصدمة.")
        if invested > capital * 0.8 and invested < capital:
            out.append("- خلي 20% على الأقل كاش عشان تلحق الفرص والنزول.")
    else:
        out.append("المحفظة فاضية. قبل أي شراء: حدد رأس المال في الإعدادات، ومتخاطرش بأكتر من 1-2% في الصفقة.")
    risk_amt = capital * risk_pct / 100
    out.append(f"- أقصى خسارة مقبولة في الصفقة الواحدة: **{risk_amt:,.0f}$** ({risk_pct}%).")
    for sym in data["mentioned"]:
        if sym in pf["positions"]:
            continue
        a = data["analysis"].get(sym)
        s = build_setup(a, capital, risk_pct) if a else None
        if s:
            out.append(f"- لو هتدخل {sym}: الكمية المناسبة حوالي **{s.quantity:.6g}** (≈{s.position_value:,.0f}$) بوقف {fmt(s.stop)}.")
    return "\n".join(out)


def _manager_rule(pf: dict, data: dict, capital: float, risk_pct: float) -> str:
    rs = pfm.rows(pf, data["prices"])
    if not rs:
        return ("المحفظة فاضية لسه. قولّي مثلًا: **اشتريت 50 سولانا بسعر 180** وأنا أسجلها وأبلّغ الفريق، "
                "وكلنا هنراقبها ونبهك لو حصل خطر أو فرصة.")
    lines = ["**محفظتك دلوقتي:**"]
    for r in rs:
        now = fmt(r["price"]) if r["price"] else "؟"
        lines.append(f"- **{r['symbol']}**: {pfm.q(r['qty'])} · متوسط {fmt(r['avg'])} · الآن {now} · "
                     f"{'🟢' if r['pnl'] >= 0 else '🔴'} {r['pnl_pct']:+.2f}% ({r['pnl']:+,.2f}$) · "
                     f"وقف {fmt(r['stop']) if r['stop'] else '-'} · هدف {fmt(r['target']) if r['target'] else '-'}")
    total, pnl = sum(r["value"] for r in rs), sum(r["pnl"] for r in rs)
    lines.append(f"الإجمالي **{fmt(total)}$** · مفتوح {pnl:+,.2f}$ · محقق {pf.get('realized', 0.0):+,.2f}$.")
    lines.append("الفريق كله بيراقب المراكز دي، وهتجيلك تنبيهات لو قربت من الوقف أو الهدف.")
    return "\n".join(lines)


RULES = {"trader": _trader_rule, "risk": _risk_rule, "advisor": _advisor_rule, "manager": _manager_rule}


# ---------------- العقل (Claude / Ollama) ----------------

def _ollama(system: str, prompt: str, model: str, timeout: float = 180) -> str:
    body = json.dumps({"model": model, "stream": False, "messages": [
        {"role": "system", "content": system}, {"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"].strip()


def transcript(chat: list[dict], limit: int = 12) -> str:
    lines = []
    for m in chat[-limit:]:
        who = "HOSS" if m["role"] == "user" else MEMBERS.get(m.get("member", ""), MEMBERS["manager"]).name
        lines.append(f"[{who}]: {m['content'][:700]}")
    return "\n".join(lines) or "(لسه مفيش كلام)"


@dataclass
class Brain:
    claude: bool = False
    key: str | None = None
    ollama_model: str | None = None

    @property
    def smart(self) -> bool:
        return self.claude or bool(self.ollama_model)


def member_reply(mid: str, text: str, chat: list[dict], pf: dict, data: dict, capital: float,
                 risk_pct: float, brain: Brain, note: str = "") -> str:
    m = MEMBERS[mid]
    if brain.smart:
        system = COMMON + "\n\n" + m.prompt
        prompt = (f"{context_text(pf, data, capital, risk_pct)}\n\n"
                  f"آخر الكلام في جروب الفريق:\n{transcript(chat)}\n\n"
                  + (f"ملحوظة من مدير المحفظة: {note}\n\n" if note else "")
                  + f"رسالة HOSS الجديدة:\n{text}\n\nرد إنت كـ{m.emoji} {m.name} من تخصصك بس.")
        try:
            if brain.claude:
                from .claude_brain import ask_claude
                return ask_claude(prompt, [], system, brain.key, effort="low")
            return _ollama(system, prompt, brain.ollama_model)
        except Exception:  # noqa: BLE001 - لو العقل وقع، نرجع للأدوات
            pass
    try:
        return RULES[mid](pf, data, capital, risk_pct)
    except Exception as e:  # noqa: BLE001
        return f"حصلت مشكلة وأنا بجيب البيانات: {e}"


@dataclass
class TeamResult:
    replies: list[tuple[str, str]]   # (member id, النص)
    changed: bool = False            # المحفظة اتغيرت؟


def handle(text: str, chosen: str, chat: list[dict], pf: dict, tf: str, capital: float, risk_pct: float,
           brain: Brain) -> TeamResult:
    """رسالة HOSS → مدير المحفظة يسجّل لو فيه صفقة، وبعدين كل عضو يرد من تخصصه (بالتوازي)."""
    replies: list[tuple[str, str]] = []
    changed = False
    note = ""
    cmd = pfm.parse_trade(text)
    if cmd:
        price = cmd.price or price_now(cmd.symbol)
        market = price_now(cmd.symbol) if cmd.price else price
        # "اشتريت 50 سولانا بـ 9000$" = إجمالي مش سعر الوحدة
        if cmd.qty and cmd.price and market and abs(cmd.price / market - 1) > 0.5 \
                and abs(cmd.price / cmd.qty / market - 1) < 0.5:
            price = cmd.price / cmd.qty
        if (cmd.qty or cmd.total) and price:
            try:
                msg = pfm.record(pf, cmd, price, _safe_analyze(cmd.symbol, "4h"))
                changed = True
                pos = pf["positions"].get(cmd.symbol)
                extra = (f"\n\nحطيت وقف خسارة **{fmt(pos['stop'])}** وهدف **{fmt(pos['target'])}** "
                         "(تقدر تعدلهم من جدول المحفظة)." if pos else "")
                src = "" if cmd.price else f" (استخدمت سعر السوق دلوقتي {fmt(price)} لأنك مقولتش السعر)"
                replies.append(("manager", f"✅ {msg}{src}{extra}\n\n📣 بلّغت محلل الصفقات ومحلل المخاطر والمستشار، "
                                           f"وكلنا هنراقب {cmd.symbol} وننبهك لو فيه خطر أو فرصة."))
                note = f"HOSS لسه سجل: {msg} ادي رأيك في المركز ده تحديدًا وإزاي تراقبه."
            except ValueError as e:
                replies.append(("manager", f"⚠️ مقدرتش أسجل: {e}."))
        else:
            what = "الكمية" if not (cmd.qty or cmd.total) else "السعر"
            replies.append(("manager", f"تمام، {cmd.symbol}. بس قولّي {what} عشان أسجلها صح "
                                       f"(مثلًا: اشتريت 50 {cmd.symbol} بسعر 180)."))
        if not changed:
            return TeamResult(replies)

    who = route(text, chosen)
    if changed:
        who = [w for w in ORDER[:3] if chosen in (ALL, w)]
        if not who:  # الرسالة كانت لمدير المحفظة بس
            return TeamResult(replies, changed)
    elif cmd is None and chosen == ALL and any(w in text for w in ("محفظ", "مراكز", "معايا ايه", "معايا إيه")):
        who = list(dict.fromkeys(who + ["manager"]))
    data = gather(pf, text, tf)
    with ThreadPoolExecutor(max_workers=4) as ex:
        outs = list(ex.map(lambda mid: member_reply(mid, text, chat, pf, data, capital, risk_pct, brain, note), who))
    replies += list(zip(who, outs))
    return TeamResult(replies, changed)
