"""Li: مساعد بالشات جوه NEXUS_TRADE. بتكلمه عادي ("حلل الذهب"، "هات صفقات"، "نسبة نجاح البيتكوين")
وهو يشغّل الأداة المناسبة ويرد عليك.

الأوامر بيفهمها لوحده من غير إنترنت. ولو سألته سؤال عام ("يعني إيه وقف خسارة؟")
بيستخدم Ollama لو متسطب على جهازك (اختياري).
"""

import json
import re
import urllib.request
from dataclasses import dataclass, field

from .analyzer import Analysis, analyze
from .assets import ALIASES, COMMODITIES, POPULAR_CRYPTO, resolve
from .backtest import backtest
from .confidence import label as conf_label
from .ideas import AVOID, BUY, WAIT, suggest
from .setups import Setup, build_setup, find_setups

OLLAMA_URL = "http://localhost:11434"

INTENTS = {
    "backtest": ["نسبة النجاح", "نسبه النجاح", "نسبة نجاح", "نسبه نجاح", "اختبار", "باك تست", "backtest", "تاريخي"],
    "setups": ["صفقات", "صفقة", "صفقه", "ادخل", "أدخل", "اشتري", "أشتري", "فرص", "فرصة", "setup", "trade"],
    "ideas": ["اقتراح", "اقترح", "افكار", "أفكار", "اراقب", "أراقب", "السوق عامل", "ideas", "suggest"],
    "analyze": ["حلل", "تحليل", "حللي", "اخبار", "أخبار", "عامل ايه", "عامل إيه", "شارت", "سعر", "analyze", "chart"],
    "help": ["مساعدة", "مساعده", "بتعمل ايه", "بتعمل إيه", "help", "اوامر", "أوامر"],
}

GREETINGS = ["السلام", "سلام", "اهلا", "أهلا", "هاي", "hello", "hi", "مرحبا", "صباح", "مساء"]

HELP_TEXT = """أنا Li، مساعدك في التداول (Spot بس). جرب تقولّي:
- **حلل الذهب** أو **حلل BTC**: تحليل كامل مع شارت.
- **هات اقتراحات**: أرتبلك الأصول من الأحسن للأسوأ.
- **فيه صفقات؟** أو **صفقات الفضة**: صفقات جاهزة بالأرقام.
- **نسبة نجاح البترول**: اختبار تاريخي بالأرقام الحقيقية.
- وأي سؤال تاني زي **يعني إيه RSI؟**

⚠️ أنا بحلل وبقترح بس، ومش بنفذ أي صفقة. القرار قرارك."""

SYSTEM_PROMPT = (
    "إنت Li، مساعد تداول للمبتدئين جوه منصة NEXUS_TRADE، بتتكلم عامية مصرية بسيطة وبجمل قصيرة. "
    "المستخدم بيتداول Spot بس (من غير رافعة ولا بيع على المكشوف) على الذهب والفضة والبترول والكريبتو. "
    "اشرح ببساطة، ومتوعدش أبدًا بمكسب مضمون أو نسبة نجاح عالية، وفكّره بوقف الخسارة وإنه ميخاطرش بأكتر من 1% في الصفقة. "
    "متديش توصية شراء أو بيع لأصل معين من دماغك: لو سأل عن أصل قوله يكتب 'حلل' واسم الأصل. "
    "ده مش نصيحة مالية."
)


@dataclass
class Reply:
    text: str
    analysis: Analysis | None = None
    setup: Setup | None = None
    extra_charts: list[tuple[Analysis, Setup]] = field(default_factory=list)


def _fmt(x: float) -> str:
    return f"{x:,.2f}" if x >= 1 else f"{x:.6g}"


def find_symbols(text: str) -> list[str]:
    found: list[str] = []
    lowered = text.lower()
    for alias, key in ALIASES.items():
        if alias.lower() in lowered and key not in found:
            found.append(key)
    for tok in re.findall(r"[A-Za-z]{2,10}(?:/USDT)?", text):
        t = tok.upper().replace("/USDT", "")
        if t in COMMODITIES or t in POPULAR_CRYPTO or t in ALIASES:
            key = ALIASES.get(t, t)
            if key not in found:
                found.append(key)
    for word in ["ذهب", "فضة", "فضه", "بترول", "نفط", "برنت", "بيتكوين", "بتكوين", "ايثريوم", "إيثريوم", "سولانا"]:
        if word in text:
            key = {"فضه": "SILVER", "بتكوين": "BTC", "سولانا": "SOL"}.get(word) or ALIASES.get(word)
            if key and key not in found:
                found.append(key)
    return found


def detect_intent(text: str) -> str | None:
    lowered = text.lower()
    for intent, words in INTENTS.items():
        if any(w.lower() in lowered for w in words):
            return intent
    return None


# ---------------- الردود ----------------

def _analysis_reply(sym: str, tf: str, capital: float, risk: float) -> Reply:
    a = analyze(sym, tf)
    s = build_setup(a, capital, risk)
    lines = [f"**{a.name_ar} ({a.symbol})** · السعر دلوقتي **{_fmt(a.price)}** · التقييم: **{a.score_label}**", ""]
    lines += [f"- {n}" for n in a.notes]
    if s:
        lines += ["", f"🎯 فيه صفقة **{s.kind}** بثقة **{s.confidence}/100** ({conf_label(s.confidence)}):",
                  f"دخول {_fmt(s.entry)} · وقف {_fmt(s.stop)} · هدف {_fmt(s.target1)}. قولّي **صفقات {a.symbol}** للتفاصيل."]
    elif a.trend == "هابط":
        lines += ["", "🔴 الاتجاه هابط، فنصيحتي تستنى ومتشتريش دلوقتي."]
    else:
        lines += ["", "🟡 مفيش صفقة واضحة دلوقتي. حطه في المراقبة."]
    return Reply("\n".join(lines), analysis=a, setup=s)


def _ideas_reply(symbols: list[str] | None, tf: str) -> Reply:
    ideas, errors = suggest(symbols or None, tf)
    icons = {BUY: "🟢", WAIT: "🟡", AVOID: "🔴"}
    lines = ["ده ترتيب السوق من الأحسن للأسوأ:", ""]
    for i in ideas:
        lines.append(f"{icons.get(i.verdict, '⚪')} **{i.analysis.symbol}** ({_fmt(i.analysis.price)}): {i.verdict}")
    if ideas and all(i.verdict == AVOID for i in ideas):
        lines += ["", "السوق كله نازل دلوقتي. أحسن قرار إنك تستنى وتحافظ على فلوسك 💪"]
    if errors:
        lines += ["", "مقدرتش أجيب: " + "، ".join(e.split(":")[0] for e in errors)]
    return Reply("\n".join(lines))


def _setups_reply(symbols: list[str] | None, tf: str, capital: float, risk: float, min_conf: int) -> Reply:
    setups, errors = find_setups(symbols or None, tf, capital, risk, min_conf)
    if not setups:
        msg = "مفيش صفقات مناسبة دلوقتي بالشروط بتاعتك. وده كويس: عدم الدخول قرار برضه 👌"
        if errors:
            msg += "\n\nمقدرتش أجيب: " + "، ".join(e.split(":")[0] for e in errors)
        return Reply(msg)
    lines = [f"لقيت **{len(setups)}** صفقة (محسوبة على {capital:,.0f}$ وخسارة قصوى {risk}%):", ""]
    for s in setups[:5]:
        lines += [
            f"**{s.analysis.symbol}** · {s.kind} · ثقة **{s.confidence}/100**",
            f"دخول {_fmt(s.entry)} · وقف {_fmt(s.stop)} (-{s.stop_pct:.1f}%) · هدف1 {_fmt(s.target1)} · هدف2 {_fmt(s.target2)}",
            f"الكمية: {s.quantity:.6g} (≈{s.position_value:,.0f}$) · لو الوقف ضرب هتخسر ≈{s.risk_amount:,.2f}$",
            "",
        ]
    lines.append("⚠️ نفذ بنفسك على منصتك، وحط وقف الخسارة دايمًا.")
    return Reply("\n".join(lines), extra_charts=[(s.analysis, s) for s in setups[:3]])


def _backtest_reply(symbols: list[str], tf: str, min_conf: int) -> Reply:
    symbols = symbols or ["GOLD", "SILVER", "OIL", "BTC"]
    lines = ["نتيجة الاختبار على البيانات القديمة:", ""]
    for sym in symbols[:6]:
        try:
            lines.append("- " + backtest(sym, tf, min_conf).summary_ar())
        except Exception as e:  # noqa: BLE001
            lines.append(f"- {sym}: مقدرتش أجيب البيانات ({e})")
    lines += ["", "فاكر: الماضي مش ضمان للمستقبل، ومفيش حاجة اسمها 100%."]
    return Reply("\n".join(lines))


CLAUDE_SYSTEM = (
    "اسمك Li، مساعد تداول ذكي للمبتدئين جوه منصة NEXUS_TRADE، بتتكلم عامية مصرية بسيطة وواضحة. "
    "المستخدم بيتداول Spot بس (من غير رافعة ولا بيع على المكشوف) على الذهب والفضة والبترول والكريبتو، "
    "والأداة بتحلل وتقترح بس ومش بتنفذ صفقات. "
    "اشرح المفاهيم ببساطة وبأمثلة، ولما يكون عندك بيانات سوق حقيقية تحت استخدمها وقول إنها من آخر تحليل. "
    "متوعدش أبدًا بمكسب مضمون أو نسبة نجاح عالية، وفكّره دايمًا بوقف الخسارة وإنه ميخاطرش بأكتر من 1% في الصفقة. "
    "متخترعش أسعار أو أخبار مش عندك. لو محتاج تحليل أصل معين قوله يكتب 'حلل' واسم الأصل. "
    "ردودك قصيرة ومنظمة (نقط لو محتاج). ده مش نصيحة مالية."
)


def _market_context(symbols: list[str], tf: str) -> str:
    """بيانات حقيقية من التحليل عشان Claude يرد بناءً عليها."""
    lines = []
    for sym in symbols[:3]:
        try:
            a = analyze(sym, tf)
        except Exception:  # noqa: BLE001
            continue
        lines.append(
            f"- {a.name_ar} ({a.symbol}) فريم {a.timeframe}: السعر {_fmt(a.price)}، الاتجاه {a.trend}، "
            f"RSI {a.rsi:.0f} ({a.rsi_state})، دعم {_fmt(a.support)}، مقاومة {_fmt(a.resistance)}، "
            f"التقييم {a.score}/100. ملاحظات: {'؛ '.join(a.notes)}"
        )
    return ("\n\nبيانات السوق الحالية من أدوات التحليل:\n" + "\n".join(lines)) if lines else ""


# ---------------- Ollama (اختياري) ----------------

def ollama_models(timeout: float = 1.5) -> list[str]:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=timeout) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except Exception:  # noqa: BLE001
        return []


def ask_ollama(question: str, history: list[dict], model: str, timeout: float = 120) -> str:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history[-6:]]
    msgs.append({"role": "user", "content": question})
    body = json.dumps({"model": model, "messages": msgs, "stream": False}).encode()
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"].strip()


# ---------------- نقطة الدخول ----------------

def respond(
    text: str, tf: str = "1d", capital: float = 1000, risk: float = 1.0, min_conf: int = 65,
    history: list[dict] | None = None, model: str | None = None, use_claude: bool = False,
    claude_key: str | None = None,
) -> Reply:
    text = text.strip()
    if not text:
        return Reply(HELP_TEXT)
    intent = detect_intent(text)
    symbols = find_symbols(text)

    try:
        if intent == "help":
            return Reply(HELP_TEXT)
        if intent == "backtest":
            return _backtest_reply(symbols, tf, min_conf)
        if intent == "setups":
            return _setups_reply(symbols, tf, capital, risk, min_conf)
        if intent == "ideas":
            return _ideas_reply(symbols, tf)
        if symbols and (intent == "analyze" or len(text.split()) <= 3):
            return _analysis_reply(symbols[0], tf, capital, risk)
    except Exception as e:  # noqa: BLE001
        return Reply(f"حصلت مشكلة وأنا بجيب الأسعار: {e}\n\nاتأكد إن النت شغال وجرب تاني.")

    if intent is None and any(g in text.lower() for g in GREETINGS) and len(text.split()) <= 4:
        return Reply("أهلًا بيك 👋 " + HELP_TEXT)

    if use_claude:
        from .claude_brain import ask_claude
        ctx = _market_context(symbols, tf)
        return Reply(ask_claude(text, history or [], CLAUDE_SYSTEM + ctx, claude_key)
                     + "\n\n_(ده كلام عام، مش نصيحة مالية)_")
    if model:
        try:
            return Reply(ask_ollama(text, history or [], model) + "\n\n_(ده كلام عام، مش نصيحة مالية)_")
        except Exception:  # noqa: BLE001
            pass
    return Reply("مفهمتش قصدك 🙏 " + HELP_TEXT)


def known_symbol(text: str) -> bool:
    try:
        resolve(text)
        return True
    except ValueError:
        return False
