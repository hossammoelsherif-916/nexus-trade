"""مؤشرات NX وماسح السوق (من غير إنترنت)."""
import math

from trade_agent import nx


def rows(trend: float, n: int = 300, wiggle: float = 0.01):
    out, p = [], 100.0
    for i in range(n):
        o = p
        p = p * (1 + trend + math.sin(i / 3) * wiggle)
        out.append([i * 3600_000, o, max(o, p) * 1.004, min(o, p) * 0.996, p, 1000 + (i % 5) * 400])
    return out


def test_trend_and_scores():
    up, down = nx.score(rows(0.004)), nx.score(rows(-0.004))
    assert up.trend == "up" and up.nx_trend == 1 and up.buy >= 25 and up.sell <= 50
    assert down.trend == "down" and down.nx_trend == -1 and down.sell >= 25 and down.buy <= 50
    assert 0 <= up.rsi <= 100 and up.atr > 0 and up.support < up.resistance


def test_nx_trend_cross():
    closes = [100 - i for i in range(40)] + [60 + 3 * i for i in range(40)]
    t = nx.nx_trend(closes)
    assert t[30] == -1 and t[-1] == 1


def test_signal_message_and_plan():
    r = nx.score(rows(0.004))
    r.buy, r.trend = 85, "up"   # نجبر إشارة شراء قوية
    assert r.side == "buy" and r.confidence == 85
    pl = r.plan()
    assert pl["stop"] < pl["entry"] < pl["t1"] < pl["t2"]
    s = nx.NxSignal("EDENUSDT", "EDEN", "1d", "buy", r, 67_630_000, -59.27)
    m = nx.message(s)
    for part in ("EDEN/USDT", "85/100", "فرصة شراء", "دعم / مقاومة", "وقف الخسارة", "الاتجاه"):
        assert part in m
    d = nx.score(rows(-0.004))
    d.sell, d.trend = 80, "down"
    sm = nx.message(nx.NxSignal("XUSDT", "X", "1h", "sell", d))
    assert "إشارة بيع" in sm and "80/100" in sm and d.plan()["stop"] > d.price


def test_check_threshold():
    sym = {"symbol": "AUSDT", "base": "A", "qv": 5e6, "chg": 1.0}
    sig = nx.check(rows(0.004), sym, "1h", {"min_confidence": 0})
    r = nx.score(rows(0.004))
    assert (sig is None) == (r.side is None)
    assert nx.check(rows(0.004), sym, "1h", {"min_confidence": 101}) is None


def test_top_symbols_filters():
    t = [{"symbol": "BTCUSDT", "quoteVolume": "9e9"}, {"symbol": "USDCUSDT", "quoteVolume": "9e9"},
         {"symbol": "ETHBTC", "quoteVolume": "9e9"}, {"symbol": "TINYUSDT", "quoteVolume": "10"},
         {"symbol": "BTCUPUSDT", "quoteVolume": "9e9"}, {"symbol": "EDENUSDT", "quoteVolume": "6e7", "priceChangePercent": "-59"}]
    out = nx.top_symbols(t, 10, 1e6)
    assert [x["base"] for x in out] == ["BTC", "EDEN"] and out[1]["chg"] == -59


def test_fresh_cooldown():
    r = nx.score(rows(0.004))
    s = nx.NxSignal("AUSDT", "A", "1h", "buy", r)
    seen = {}
    assert nx.fresh([s], seen, 60, now=1000) == [s]
    assert nx.fresh([s], seen, 60, now=1000 + 59 * 60) == []
    assert nx.fresh([s], seen, 60, now=1000 + 61 * 60) == [s]


def test_alerts_config_has_nx():
    from trade_agent.alerts import DEFAULT_CONFIG
    assert DEFAULT_CONFIG["nx"]["min_confidence"] == 70


def test_chart_has_nx_and_fast_frames():
    from trade_agent.realtime import BEGINNER_INTERVALS, INTERVALS, realtime_html
    assert {"1m", "5m"} <= set(INTERVALS) and {"1m", "5m"} <= set(BEGINNER_INTERVALS)
    h = realtime_html("SOL", "1m", mode="beginner")
    assert '"tf": "1m"' in h and "NX Trend" in h and "nxSignals" in h and "nxf" in h and "kline_${tf}" in h


def test_web_build_frames_multichart_scanner():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("wb", Path(__file__).resolve().parents[1] / "web" / "build.py")
    wb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wb)
    idx, ch = wb.index_html(), wb.chart_html()
    assert "'1m','5m','15m'" in idx and 'id="lays"' in idx and "nxScan" in idx
    assert "--H" in ch and "NX Signal" in ch
