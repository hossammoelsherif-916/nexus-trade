"""الاختبار التاريخي: بنرجع بالزمن ونشوف لو كنا مشينا على صفقات الأداة، كانت هتعمل إيه.

القواعد (متحفظة عشان الأرقام متبقاش متجمّلة):
- بنحلل بالبيانات اللي كانت متاحة وقتها بس (من غير ما نبص على المستقبل).
- الأمر لازم يتنفذ خلال 5 شموع، وإلا بيتلغي.
- لو الوقف والهدف اتلمسوا في نفس الشمعة، بنحسبها خسارة.
- لو محصلش لا ده ولا ده خلال 30 شمعة، بنقفل على سعر الإغلاق.
- النتيجة بالـ R: يعني +1.5R معناها كسبت 1.5 ضعف اللي كنت مستعد تخسره.
"""

from dataclasses import dataclass, field

import pandas as pd

from .analyzer import analyze_df
from .assets import Asset, resolve
from .data import get_candles
from .setups import build_setup

FILL_BARS = 5
MAX_HOLD = 30
WARMUP = 210


@dataclass
class Trade:
    time: object
    confidence: int
    entry: float
    stop: float
    target: float
    result_r: float

    @property
    def win(self) -> bool:
        return self.result_r > 0


@dataclass
class Report:
    symbol: str
    min_confidence: int
    trades: list[Trade] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.trades)

    @property
    def win_rate(self) -> float:
        return 100 * sum(t.win for t in self.trades) / self.count if self.count else 0.0

    @property
    def total_r(self) -> float:
        return sum(t.result_r for t in self.trades)

    @property
    def avg_r(self) -> float:
        return self.total_r / self.count if self.count else 0.0

    # مقاييس احترافية زي اللي في منصات الباك تست الكبيرة (freqtrade و jesse)
    @property
    def equity(self) -> list[float]:
        """رصيدك بالـ R بعد كل صفقة."""
        out, total = [], 0.0
        for t in self.trades:
            total += t.result_r
            out.append(round(total, 2))
        return out

    @property
    def max_drawdown_r(self) -> float:
        """أكبر نزول من قمة الرصيد (بالـ R). كل ما يقل كل ما الاستراتيجية أريح نفسيًا."""
        peak, dd = 0.0, 0.0
        for e in self.equity:
            peak = max(peak, e)
            dd = max(dd, peak - e)
        return dd

    @property
    def profit_factor(self) -> float:
        """مجموع المكاسب ÷ مجموع الخسائر. أكبر من 1 يعني مربحة، وأكبر من 1.5 كويسة."""
        gains = sum(t.result_r for t in self.trades if t.result_r > 0)
        losses = -sum(t.result_r for t in self.trades if t.result_r < 0)
        if not losses:
            return float("inf") if gains else 0.0
        return gains / losses

    @property
    def best_r(self) -> float:
        return max((t.result_r for t in self.trades), default=0.0)

    @property
    def worst_r(self) -> float:
        return min((t.result_r for t in self.trades), default=0.0)

    @property
    def max_losing_streak(self) -> int:
        """أطول سلسلة خسارات ورا بعض (عشان تبقى مستعد نفسيًا)."""
        best = cur = 0
        for t in self.trades:
            cur = cur + 1 if not t.win else 0
            best = max(best, cur)
        return best

    def summary_ar(self) -> str:
        if not self.count:
            return f"{self.symbol}: مفيش صفقات عدّت الفلاتر في الفترة دي."
        verdict = "مربحة تاريخيًا" if self.avg_r > 0 else "مش مربحة تاريخيًا، خلي بالك"
        return (
            f"{self.symbol}: {self.count} صفقة · نسبة النجاح {self.win_rate:.0f}% · "
            f"متوسط الصفقة {self.avg_r:+.2f}R · المجموع {self.total_r:+.1f}R · "
            f"أكبر نزول {self.max_drawdown_r:.1f}R ({verdict})"
        )


def _simulate(df: pd.DataFrame, i: int, entry: float, stop: float, target: float, breakout: bool):
    """يرجع نتيجة الصفقة بالـ R، والشمعة اللي خرجنا عندها. None لو الأمر متنفذش."""
    risk = entry - stop
    n = len(df)
    filled_at = None
    for j in range(i + 1, min(i + 1 + FILL_BARS, n)):
        bar = df.iloc[j]
        if (breakout and bar["high"] >= entry) or (not breakout and bar["low"] <= entry):
            filled_at = j
            break
    if filled_at is None:
        return None
    for k in range(filled_at, min(filled_at + MAX_HOLD, n)):
        bar = df.iloc[k]
        if bar["low"] <= stop:
            return -1.0, k
        if bar["high"] >= target:
            return (target - entry) / risk, k
    k = min(filled_at + MAX_HOLD, n) - 1
    if k == n - 1 and filled_at + MAX_HOLD > n:
        return None  # الصفقة لسه مفتوحة في آخر البيانات، منحسبهاش
    return (float(df["close"].iloc[k]) - entry) / risk, k


def backtest_df(df: pd.DataFrame, asset: Asset, timeframe: str = "1d", min_confidence: int = 65) -> Report:
    report = Report(asset.key, min_confidence)
    i = WARMUP
    while i < len(df) - 1:
        try:
            a = analyze_df(df.iloc[: i + 1], asset, timeframe)
        except ValueError:
            i += 1
            continue
        s = build_setup(a)
        if s is None or s.confidence < min_confidence:
            i += 1
            continue
        res = _simulate(df, i, s.entry, s.stop, s.target1, s.kind.startswith("اختراق"))
        if res is None:
            i += 1
            continue
        r, exit_i = res
        report.trades.append(Trade(df.index[i], s.confidence, s.entry, s.stop, s.target1, r))
        i = exit_i + 1  # صفقة واحدة في نفس الوقت
    return report


def backtest(symbol: str, timeframe: str = "1d", min_confidence: int = 65) -> Report:
    asset = resolve(symbol)
    return backtest_df(get_candles(asset, timeframe), asset, timeframe, min_confidence)
