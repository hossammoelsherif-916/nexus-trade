"""تقييم الثقة: كل صفقة بتعدي على 9 فلاتر تأكيد، ولكل فلتر وزن. المجموع من 100.

مهم: درجة الثقة مش "نسبة نجاح". 80/100 معناها إن الصفقة عدّت فلاتر كتير،
مش إنها هتكسب 80% من المرات. نسبة النجاح الحقيقية بتشوفها من الاختبار التاريخي (backtest).
"""

from dataclasses import dataclass

from .analyzer import Analysis


@dataclass
class Check:
    name: str
    passed: bool | None  # None = مش متاح
    weight: int


def checks_for(a: Analysis, rr: float) -> list[Check]:
    near_value = a.price <= a.ema20 + 1.0 * a.atr or a.price - a.support <= 1.0 * a.atr
    return [
        Check("الاتجاه صاعد (السعر والمتوسط 20 فوق المتوسط 50)", a.price > a.ema50 and a.ema20 > a.ema50, 20),
        Check("الصورة الكبيرة إيجابية (المتوسط 50 فوق 200)", a.ema50 > a.ema200, 15),
        Check("الفريم الأكبر صاعد", a.higher_tf_up, 10),
        Check("السعر قريب من منطقة دعم (مش طاير)", near_value, 15),
        Check("الزخم صحي (RSI بين 45 و 68)", 45 <= a.rsi <= 68, 10),
        Check("مؤشر MACD بيأكد الصعود", a.macd_up, 10),
        Check("الحجم بيدعم الحركة", a.volume_ok, 10),
        Check("العائد ضعف المخاطرة على الأقل", rr >= 2.0, 5),
        Check("التقلب مش مبالغ فيه", a.volatility_pct <= 5, 5),
    ]


def confidence(a: Analysis, rr: float) -> tuple[int, list[Check]]:
    checks = checks_for(a, rr)
    total = 0.0
    for c in checks:
        if c.passed is None:      # لو مفيش بيانات حجم، ناخد نص الوزن
            total += c.weight / 2
        elif c.passed:
            total += c.weight
    return int(round(total)), checks


def label(score: int) -> str:
    if score >= 80:
        return "ثقة عالية"
    if score >= 65:
        return "ثقة متوسطة"
    return "ثقة ضعيفة"
