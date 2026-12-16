"""الأداة 2: المقترح. بيبص على قائمة أصول ويقولك تراقب إيه وتبعد عن إيه.

بما إننا Spot فقط: يعني بنشتري بفلوسنا ونبيع بعدين. مفيش بيع على المكشوف
ولا رافعة. عشان كده لو الاتجاه هابط النصيحة ببساطة "ابعد واستنى".
"""

from dataclasses import dataclass

from .analyzer import Analysis, analyze
from .assets import default_watchlist
from .data import map_parallel

BUY = "فرصة شراء محتملة"
WAIT = "إيجابي بس استنى نزول"
WATCH = "راقب بس"
AVOID = "ابعد عنه حاليًا"

ORDER = {BUY: 0, WAIT: 1, WATCH: 2, AVOID: 3}


@dataclass
class Idea:
    analysis: Analysis
    verdict: str
    reason: str


def idea_from(a: Analysis) -> Idea:
    near_value = a.price <= a.ema20 + 0.5 * a.atr or a.price - a.support <= 1.0 * a.atr
    if a.trend == "هابط" or a.score <= -30:
        return Idea(a, AVOID, "الاتجاه هابط. في السبوت مبنكسبش من النزول، فالأحسن نستنى لحد ما الاتجاه يتعدل.")
    if a.trend == "صاعد" and a.rsi >= 70:
        return Idea(a, WAIT, "الاتجاه صاعد بس السعر طالع بزيادة (RSI عالي). الشراء دلوقتي مخاطرة، استنى تصحيح.")
    if a.trend == "صاعد" and a.score >= 30 and near_value and 40 <= a.rsi < 70:
        return Idea(a, BUY, "الاتجاه صاعد والسعر قريب من منطقة دعم/متوسط، ودي عادةً أهدى منطقة للدخول.")
    if a.trend == "صاعد":
        return Idea(a, WAIT, "الاتجاه صاعد بس السعر بعيد عن الدعم. الأفضل تستنى يرجع قريب من المتوسط 20.")
    return Idea(a, WATCH, "السوق عرضي ومش واضح. حطه في المراقبة ومتدخلش غير لما الاتجاه يبان.")


def suggest(symbols: list[str] | None = None, timeframe: str = "1d") -> tuple[list[Idea], list[str]]:
    """بيرجع الأفكار مرتبة (الأحسن الأول) + قائمة بالأصول اللي فشل تحميلها."""
    symbols = symbols or default_watchlist()
    ideas, errors = [], []
    for s, a, e in map_parallel(lambda x: analyze(x, timeframe), symbols):  # بالتوازي: أسرع بكتير
        if e is not None:
            errors.append(f"{s}: {e}")  # عايزين نكمل باقي القائمة
        else:
            ideas.append(idea_from(a))
    ideas.sort(key=lambda i: (ORDER[i.verdict], -i.analysis.score))
    return ideas, errors
