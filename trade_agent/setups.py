"""الأداة 3: الصفقات. بيطلعلك صفقة شراء (Spot) جاهزة بالأرقام:
سعر الدخول، وقف الخسارة، الأهداف، ونسبة العائد للمخاطرة، وحجم الصفقة المناسب لرأس مالك.

قاعدة ذهبية للمبتدئ: متخاطرش بأكتر من 1% من رأس مالك في الصفقة الواحدة.
"""

from dataclasses import dataclass

from .analyzer import Analysis, analyze
from .assets import default_watchlist
from .data import map_parallel
from .confidence import Check, confidence
from .ideas import AVOID, idea_from

MIN_RR = 1.5  # أقل عائد مقبول مقابل المخاطرة
MIN_CONFIDENCE = 65  # الافتراضي: منعرضش صفقة ثقتها أقل من كده


@dataclass
class Setup:
    analysis: Analysis
    kind: str           # نوع الصفقة
    entry: float
    stop: float
    target1: float
    target2: float
    rr: float           # العائد/المخاطرة للهدف الأول
    quantity: float     # الكمية المقترحة
    position_value: float
    risk_amount: float
    how_to: str
    warnings: list[str]
    confidence: int = 0
    checks: list[Check] | None = None

    @property
    def stop_pct(self) -> float:
        return (self.entry - self.stop) / self.entry * 100


def build_setup(a: Analysis, capital: float = 1000.0, risk_pct: float = 1.0) -> Setup | None:
    """يرجع صفقة شراء لو فيه واحدة منطقية، أو None لو الأحسن منعملش حاجة."""
    if idea_from(a).verdict == AVOID or a.trend != "صاعد":
        return None

    breakout = (a.resistance - a.price) <= 0.75 * a.atr and a.rsi < 70
    if breakout:
        kind = "اختراق (Breakout)"
        entry = a.resistance + 0.1 * a.atr
        how_to = (
            f"حط أمر شراء معلّق (Stop-Limit) فوق المقاومة عند {entry:.6g}. "
            "لو السعر مخترقش، الأمر مش هيتنفذ ومش هتخسر حاجة."
        )
    else:
        kind = "شراء عند الارتداد (Pullback)"
        entry = min(a.price, a.ema20 + 0.25 * a.atr)
        how_to = (
            f"حط أمر شراء محدد (Limit) عند {entry:.6g} أو أقل. "
            "متجريش ورا السعر لو طلع من غيرك، الفرص كتير."
        )

    # وقف الخسارة تحت الدعم/المتوسط بمسافة أمان، وبين 1 و 3 ATR من الدخول
    raw_stop = min(a.support, a.ema50) - 0.5 * a.atr
    stop = max(min(raw_stop, entry - 1.0 * a.atr), entry - 3.0 * a.atr)
    risk_per_unit = entry - stop
    if risk_per_unit <= 0:
        return None

    target1 = max(entry + 1.5 * risk_per_unit, a.resistance if not breakout else 0)
    target2 = entry + 3.0 * risk_per_unit
    if target2 <= target1:
        target2 = target1 + 1.5 * risk_per_unit
    rr = (target1 - entry) / risk_per_unit

    risk_amount = capital * risk_pct / 100
    quantity = risk_amount / risk_per_unit
    position_value = quantity * entry
    warnings = []
    if position_value > capital:  # سبوت: مينفعش تشتري بأكتر من فلوسك
        quantity = capital / entry
        position_value = capital
        risk_amount = quantity * risk_per_unit
        warnings.append("حجم الصفقة اتحدد برأس مالك كله، لأن الوقف قريب. فكّر تقسم الدخول على مرتين.")
    if a.volatility_pct > 4:
        warnings.append("الأصل ده متقلب جدًا. ممكن يضرب الوقف بسهولة.")
    if not breakout and a.resistance < target1 * 0.999:
        warnings.append("فيه مقاومة قريبة قبل الهدف الأول، ممكن السعر يقف عندها.")
    if rr < MIN_RR:
        return None

    conf, checks = confidence(a, rr)
    return Setup(
        analysis=a, kind=kind, entry=entry, stop=stop, target1=target1, target2=target2,
        rr=rr, quantity=quantity, position_value=position_value, risk_amount=risk_amount,
        how_to=how_to, warnings=warnings, confidence=conf, checks=checks,
    )


def find_setups(
    symbols: list[str] | None = None, timeframe: str = "1d",
    capital: float = 1000.0, risk_pct: float = 1.0, min_confidence: int = MIN_CONFIDENCE,
) -> tuple[list[Setup], list[str]]:
    symbols = symbols or default_watchlist()
    found, errors = [], []
    for s, a, e in map_parallel(lambda x: analyze(x, timeframe), symbols):
        try:
            if e is not None:
                raise e
            st = build_setup(a, capital, risk_pct)
            if st and st.confidence >= min_confidence:
                found.append(st)
        except Exception as e2:  # noqa: BLE001
            errors.append(f"{s}: {e2}")
    found.sort(key=lambda x: (-x.confidence, -x.rr))
    return found, errors
