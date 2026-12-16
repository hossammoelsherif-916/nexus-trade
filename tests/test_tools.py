"""اختبارات على بيانات وهمية (من غير إنترنت)."""

import numpy as np
import pandas as pd
import pytest

from trade_agent import analyzer, ideas, setups
from trade_agent.analyzer import analyze_df
from trade_agent.assets import resolve
from trade_agent.ideas import AVOID, idea_from
from trade_agent.setups import build_setup


def make_df(drift: float, n: int = 300, seed: int = 1, start: float = 100.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = start * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n)))
    high = close * (1 + rng.uniform(0.002, 0.01, n))
    low = close * (1 - rng.uniform(0.002, 0.01, n))
    open_ = np.r_[close[0], close[:-1]]
    idx = pd.date_range("2025-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": 1.0}, index=idx)


def test_resolve():
    assert resolve("ذهب").key == "GOLD"
    assert resolve("gold").source_symbol == "GC=F"
    assert resolve("sol").source_symbol == "SOL/USDT"
    assert resolve("BTC/USDT").key == "BTC"
    with pytest.raises(ValueError):
        resolve("??")


def test_uptrend_analysis():
    a = analyze_df(make_df(0.004), resolve("BTC"))
    assert a.trend == "صاعد"
    assert a.score > 0
    assert a.support < a.price


def test_downtrend_is_avoid_and_no_setup():
    a = analyze_df(make_df(-0.004), resolve("ETH"))
    assert a.trend == "هابط"
    assert idea_from(a).verdict == AVOID
    assert build_setup(a) is None


def test_setup_numbers_are_consistent():
    for seed in range(30):
        a = analyze_df(make_df(0.003, seed=seed), resolve("SOL"))
        s = build_setup(a, capital=1000, risk_pct=1)
        if s is None:
            continue
        assert s.stop < s.entry < s.target1 < s.target2
        assert s.rr >= setups.MIN_RR
        assert s.position_value <= 1000 + 1e-6          # سبوت: مفيش رافعة
        assert s.risk_amount <= 10 + 1e-6                # 1% من 1000
        assert 1 <= (s.entry - s.stop) / a.atr <= 3 + 1e-9
        return
    pytest.fail("مفيش ولا صفقة اتولدت في سوق صاعد")


def test_suggest_and_find_setups_with_mocked_data(monkeypatch):
    frames = {"BTC": make_df(0.004), "ETH": make_df(-0.004), "BAD": None}

    def fake(symbol, timeframe="1d"):
        df = frames[symbol]
        if df is None:
            raise RuntimeError("no data")
        return analyze_df(df, resolve(symbol), timeframe)

    monkeypatch.setattr(ideas, "analyze", fake)
    monkeypatch.setattr(setups, "analyze", fake)
    got, errors = ideas.suggest(["ETH", "BTC", "BAD"])
    assert [i.analysis.symbol for i in got][-1] == "ETH"   # الهابط في الآخر
    assert len(errors) == 1
    found, _ = setups.find_setups(["ETH", "BTC"])
    assert all(s.analysis.symbol != "ETH" for s in found)


def test_too_little_data():
    with pytest.raises(ValueError):
        analyzer.analyze_df(make_df(0.001, n=30), resolve("BTC"))


def test_confidence_in_range_and_filter():
    a = analyze_df(make_df(0.003, seed=3), resolve("BTC"))
    from trade_agent.confidence import confidence
    c, checks = confidence(a, 2.0)
    assert 0 <= c <= 100
    assert sum(x.weight for x in checks) == 100


def test_backtest_runs_and_is_consistent():
    from trade_agent.backtest import backtest_df
    df = make_df(0.002, n=500, seed=7)
    rep = backtest_df(df, resolve("BTC"), min_confidence=0)
    assert rep.count > 0
    for t in rep.trades:
        assert t.result_r >= -1.0 - 1e-9
    assert 0 <= rep.win_rate <= 100
    strict = backtest_df(df, resolve("BTC"), min_confidence=90)
    assert strict.count <= rep.count


def test_chart_builds():
    from trade_agent.charts import price_chart
    a = analyze_df(make_df(0.003, seed=4), resolve("BTC"))
    fig = price_chart(a, build_setup(a))
    assert len(fig.data) >= 5


def test_cache(monkeypatch):
    from trade_agent import data
    calls = []
    monkeypatch.setattr(data, "_fetch", lambda a, tf: calls.append(1) or make_df(0.001))
    data.clear_cache()
    data.get_candles(resolve("BTC"))
    data.get_candles(resolve("BTC"))
    assert len(calls) == 1


def test_jarvis_parsing():
    from trade_agent.jarvis import detect_intent, find_symbols
    assert detect_intent("حلل الذهب") == "analyze"
    assert detect_intent("فيه صفقات؟") == "setups"
    assert detect_intent("نسبة نجاح البترول") == "backtest"
    assert detect_intent("هات اقتراحات") == "ideas"
    assert find_symbols("حلل الذهب") == ["GOLD"]
    assert "BTC" in find_symbols("ايه اخبار btc")
    assert "SILVER" in find_symbols("صفقات الفضة")


def test_jarvis_respond_offline(monkeypatch):
    from trade_agent import jarvis
    monkeypatch.setattr(jarvis, "analyze", lambda s, tf="1d": analyze_df(make_df(0.003), resolve(s), tf))
    r = jarvis.respond("حلل الذهب")
    assert r.analysis is not None and "الذهب" in r.text
    r = jarvis.respond("ازيك يا جارفيس عامل ايه في الدنيا")
    assert r.text


def test_alerts_detect_spike_and_volume(tmp_path, monkeypatch):
    from trade_agent import alerts
    df = make_df(0.0, n=120, seed=9)
    df.iloc[-2, df.columns.get_loc("close")] = df["open"].iloc[-2] * 1.08
    df.iloc[-2, df.columns.get_loc("high")] = df["close"].iloc[-2] * 1.001
    df.iloc[-2, df.columns.get_loc("volume")] = 50.0
    found = alerts.detect(df, "BTC", "BTC", dict(alerts.DEFAULT_CONFIG))
    kinds = {a.key.split("|")[1] for a in found}
    assert "spike" in kinds and "volume" in kinds


def test_alerts_dedup(tmp_path, monkeypatch):
    from trade_agent import alerts
    monkeypatch.setattr(alerts, "STATE_PATH", tmp_path / "s.json")
    df = make_df(0.0, n=120, seed=9)
    df.iloc[-2, df.columns.get_loc("volume")] = 50.0
    monkeypatch.setattr(alerts, "get_candles", lambda a, tf: df)
    cfg = dict(alerts.DEFAULT_CONFIG, symbols=["BTC"], setup_alerts=False, smart=None, decisions_only=False)
    first, _ = alerts.check_once(cfg, send=False)
    second, _ = alerts.check_once(cfg, send=False)
    assert first and not second


def test_live_chart_symbols():
    from trade_agent.live_chart import tv_symbol, widget_html
    assert tv_symbol("GOLD") == "OANDA:XAUUSD"
    assert tv_symbol("sol") == "BINANCE:SOLUSDT"
    assert "BINANCE:BTCUSDT" in widget_html("BTC", "1m")


def test_claude_brain(monkeypatch, tmp_path):
    from trade_agent import claude_brain, jarvis
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(claude_brain, "SECRETS", tmp_path / "s.json")
    assert claude_brain.load_key() == ""
    claude_brain.save_key("  sk-test  ")
    assert claude_brain.load_key() == "sk-test"
    msgs = claude_brain._clean_history(
        [{"role": "assistant", "content": "أهلًا"}, {"role": "user", "content": "س"}, {"role": "assistant", "content": "ج"}], "سؤال")
    assert msgs[0]["role"] == "user" and msgs[-1] == {"role": "user", "content": "سؤال"}
    seen = {}

    def fake(q, h, system, key=None, effort="medium"):
        seen["system"] = system
        return "رد Claude"
    monkeypatch.setattr(claude_brain, "ask_claude", fake)
    monkeypatch.setattr(jarvis, "analyze", lambda s, tf="1d": analyze_df(make_df(0.003), resolve(s), tf))
    r = jarvis.respond("ايه رأيك في الذهب على المدى الطويل وازاي افكر فيه", use_claude=True, claude_key="k")
    assert "رد Claude" in r.text and "NEXUS_TRADE" in seen["system"] and "بيانات السوق" in seen["system"]


def test_updater(monkeypatch, tmp_path):
    import io, zipfile
    from trade_agent import updater
    assert updater.is_newer("2.1.0", "2.0.9") and not updater.is_newer("2.0.0", "2.0.0")
    root = tmp_path / "app"
    (root / ".venv").mkdir(parents=True)
    (root / ".venv" / "keep.txt").write_text("venv")
    (root / "nexus_secrets.json").write_text('{"anthropic_api_key": "x"}')
    (root / "VERSION").write_text("1.0.0")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("trade-agent-main-abc/VERSION", "2.0.0\n")
        z.writestr("trade-agent-main-abc/app.py", "print('new')")
        z.writestr("trade-agent-main-abc/.venv/keep.txt", "HACK")
        z.writestr("trade-agent-main-abc/nexus_secrets.json", "{}")
        z.writestr("trade-agent-main-abc/requirements.txt", "")
    monkeypatch.setattr(updater, "ROOT", root)
    monkeypatch.setattr(updater, "VERSION_FILE", root / "VERSION")
    monkeypatch.setattr(updater, "SECRETS", root / "nexus_secrets.json")
    monkeypatch.setattr(updater, "_get", lambda url, timeout: b"2.0.0" if "VERSION" in url else buf.getvalue())
    monkeypatch.setattr(updater.subprocess, "run", lambda *a, **k: None)
    assert updater.check() == {"local": "1.0.0", "remote": "2.0.0", "available": True}
    assert updater.apply_update() == "2.0.0"
    assert (root / "app.py").read_text() == "print('new')"
    assert (root / ".venv" / "keep.txt").read_text() == "venv"
    assert "x" in (root / "nexus_secrets.json").read_text()


def test_pro_chart_and_theme():
    from trade_agent.pro_chart import chart_data, pro_chart_html
    from trade_agent.setups import build_setup
    from trade_agent.theme import CSS, header_html, ticker_tape_html

    a = analyze_df(make_df(0.003, seed=4), resolve("BTC"))
    d = chart_data(a, build_setup(a, 1000, 1))
    assert d["candles"] and len(d["levels"]) >= 2
    assert all("time" in c for c in d["candles"])
    html = pro_chart_html(a)
    assert "lightweight-charts" in html and "createChart" in html
    assert "#F0B90B" in CSS and "NEXUS" in header_html("2.1.0") and "ticker-tape" in ticker_tape_html()


def test_backtest_metrics():
    from trade_agent.backtest import Report, Trade

    r = Report("X", 60, [Trade(None, 70, 1, 0.9, 1.2, v) for v in [2, -1, -1, 3, -1]])
    assert r.equity == [2, 1, 0, 3, 2]
    assert r.max_drawdown_r == 2
    assert round(r.profit_factor, 2) == round(5 / 3, 2)
    assert r.max_losing_streak == 2 and r.best_r == 3 and r.worst_r == -1


def test_assistant_named_li():
    from trade_agent.jarvis import CLAUDE_SYSTEM, HELP_TEXT

    assert "Li" in HELP_TEXT and "Li" in CLAUDE_SYSTEM


def test_realtime_feeds_and_html():
    from trade_agent.realtime import feed_for, levels_from, realtime_html

    assert feed_for("GOLD") == ("futures", "XAUUSDT", "الذهب")
    assert feed_for("ذهب")[1] == "XAUUSDT" and feed_for("OIL")[1] == "CLUSDT" and feed_for("BRENT")[1] == "BZUSDT"
    assert feed_for("sol")[:2] == ("spot", "SOLUSDT")
    a = analyze_df(make_df(0.003, seed=4), resolve("SOL"))
    h = realtime_html("SOL", "15m", levels_from(a))
    assert "SOLUSDT" in h and "@kline_" in h and "wss://stream.binance.com" in h and "__" not in h.replace("__widget", "")
    assert "fstream.binance.com" in realtime_html("SILVER", "1h")
    # زي تطبيق Binance: كل صفقة بتحرك السعر، عدّاد قفلة الشمعة، EMA 7/25/99 و MACD
    assert "@aggTrade" in h and "id=\"cd\"" in h and "EMA(" in h and "MACD" in h
    from trade_agent.realtime import frame_height
    assert frame_height(680) > 680 + 110


def test_commodity_uses_live_feed_then_yahoo(monkeypatch):
    from trade_agent import data
    from trade_agent.assets import resolve as res

    seen = []
    monkeypatch.setattr(data, "_from_binance_futures", lambda sym, tf: seen.append(sym) or make_df(0.001))
    data.clear_cache()
    data.get_candles(res("GOLD"), "1h")
    assert seen == ["XAUUSDT"]

    def boom(sym, tf):
        raise OSError("blocked")
    monkeypatch.setattr(data, "_from_binance_futures", boom)
    monkeypatch.setattr(data, "_from_yahoo", lambda asset, tf: make_df(0.002))
    data.clear_cache()
    assert len(data.get_candles(res("SILVER"), "1h")) > 0


def test_ticker_strip_live():
    from trade_agent.realtime import ticker_strip_html

    h = ticker_strip_html()
    assert "XAUUSDT" in h and "BTCUSDT" in h and "@miniTicker" in h and "/market/stream" in h


def test_view_modes_board_and_cloud(monkeypatch):
    from trade_agent import cloud
    from trade_agent.realtime import board_height, frame_height, market_board_html, realtime_html

    pro = realtime_html("BTC", "15m", mode="pro")
    beg = realtime_html("BTC", "1w", mode="beginner")
    assert "@depth20@100ms" in pro and '"mode": "pro"' in pro
    assert '"mode": "beginner"' in beg and '"tf": "1h"' in beg  # المبتدئ مفيهوش فريم الأسبوع
    assert "fstream.binance.com/public/stream" in realtime_html("GOLD", "1h")
    assert frame_height(600, "beginner") < frame_height(600, "pro")
    b = market_board_html(["BTC", "GOLD", "BTC"])
    assert b.count('"sym": "BTCUSDT"') == 1 and "XAUUSDT" in b and "@miniTicker" in b
    assert board_height(["BTC", "GOLD"]) > 52
    monkeypatch.setenv("NEXUS_PASSWORD", "s3cret")
    assert cloud.check_password("s3cret") and not cloud.check_password("nope")
    monkeypatch.delenv("NEXUS_PASSWORD")
    assert cloud.check_password("")


def _minute_df(prices):
    idx = pd.date_range("2026-01-01", periods=len(prices), freq="min", tz="UTC")
    p = np.array(prices, dtype=float)
    return pd.DataFrame({"open": p, "high": p * 1.0005, "low": p * 0.9995, "close": p, "volume": 1.0}, index=idx)


def test_smart_sharp_drop_and_pump():
    from trade_agent import smart_alerts as sa
    cfg = dict(sa.DEFAULTS)
    drop = sa.detect_moves(_minute_df([100] * 30 + list(np.linspace(100, 97, 10))), "BTC", "BTC", cfg)
    assert [a.kind for a in drop] == ["drop"] and drop[0].level == "danger"
    assert "97" in drop[0].text and abs(drop[0].price - 97) < 1e-9
    pump = sa.detect_moves(_minute_df([100] * 30 + list(np.linspace(100, 103, 10))), "SOL", "SOL", cfg)
    assert [a.kind for a in pump] == ["pump"] and pump[0].level == "good"
    calm = sa.detect_moves(_minute_df([100] * 30 + list(np.linspace(100, 100.5, 10))), "SOL", "SOL", cfg)
    assert calm == []
    # نزول حصل من ساعة (برا نافذة الـ 15 دقيقة) مش بيتحسب
    old = sa.detect_moves(_minute_df([100] * 10 + [95] * 40), "BTC", "BTC", cfg)
    assert old == []


def test_smart_support_break_and_rsi():
    from trade_agent import smart_alerts as sa
    df = make_df(0.0, n=150, seed=4)
    d = df.copy()
    support, _ = __import__("trade_agent.indicators", fromlist=["x"]).support_resistance(
        __import__("trade_agent.indicators", fromlist=["x"]).add_all(d).iloc[:-3])
    price = support * 0.97
    for i in (-1,):
        d.iloc[i, d.columns.get_loc("close")] = price
        d.iloc[i, d.columns.get_loc("low")] = price * 0.999
    found = sa.detect_structure(d, "BTC", "BTC", price, dict(sa.DEFAULTS, kinds=["support"]))
    assert [a.kind for a in found] == ["support"]
    down = make_df(-0.01, n=200, seed=2)
    found = sa.detect_structure(down, "ETH", "ETH", float(down["close"].iloc[-1]), dict(sa.DEFAULTS, kinds=["rsi", "sell"]))
    kinds = {a.kind for a in found}
    assert "sell" in kinds


def test_smart_dedup_cooldown():
    from trade_agent import smart_alerts as sa
    al = sa.SmartAlert("BTC|drop|1", "drop", "BTC", "BTC", 1.0, "x")
    seen = {}
    assert sa.fresh([al], seen, now=1000) == [al]
    assert sa.fresh([al], seen, now=1000 + 60) == []
    assert sa.fresh([al], seen, now=1000 + 31 * 60) == [al]


def test_smart_scan_and_message(monkeypatch):
    from trade_agent import smart_alerts as sa
    fast = _minute_df([100] * 30 + list(np.linspace(100, 96, 10)))
    monkeypatch.setattr(sa, "get_candles", lambda a, tf: fast if tf == "1m" else make_df(0.0, n=150))
    new, errs = sa.scan(dict(sa.DEFAULTS, symbols=["BTC", "GOLD"]), {})
    assert not errs
    assert {(a.symbol, a.kind) for a in new} >= {("BTC", "drop"), ("GOLD", "drop")}
    msg = sa.message(new[0])
    assert "السعر الحالي" in msg and new[0].symbol in msg
    from trade_agent import notify_ui
    d = new[0].as_dict() | {"time": "12:00", "at": 1.0}
    assert "السعر الحالي" in notify_ui.banner_html([d]) and "BTC" in notify_ui.notifier_html([d])
    bell = notify_ui.bell_html([d])
    assert "NXBell" in bell and '"symbol": "BTC"' in bell and bell.count("</script>") == 1
