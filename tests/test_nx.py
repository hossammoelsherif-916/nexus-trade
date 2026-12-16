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
    for part in ("EDEN/USDT", "85/100", "فرصة شراء", "دعم / مقاومة", "وقت شراء", "الاتجاه"):
        assert part in m
    d = nx.score(rows(-0.004))
    d.sell, d.trend = 80, "down"
    sm = nx.message(nx.NxSignal("XUSDT", "X", "1h", "sell", d))
    assert "إشارة بيع" in sm and "80/100" in sm and d.plan()["stop"] > d.price
    # Spot بس: مفيش لغة عقود (وقف خسارة / احمي مكسبك)
    for txt in (m, sm):
        assert "وقف" not in txt and "تحمي" not in txt
    assert nx.short(s) == "★ EDEN — وقت شراء (NX 85 · يوم) | " + nx.fmt(r.price)
    assert nx.short(nx.NxSignal("XUSDT", "X", "1h", "sell", d)).startswith("▼ X — لو معاك بيع · لو مش معاك استنى (NX 80")


def test_check_threshold():
    sym = {"symbol": "AUSDT", "base": "A", "qv": 5e6, "chg": 1.0}
    sig = nx.check(rows(0.004), sym, "1h", {"min_confidence": 0})
    r = nx.score(rows(0.004))
    assert (sig is None) == (r.side is None)
    assert nx.check(rows(0.004), sym, "1h", {"min_confidence": 101}) is None


def test_top_symbols_filters():
    t = [{"symbol": "BTCUSDT", "quoteVolume": "9e9"}, {"symbol": "USDCUSDT", "quoteVolume": "9e9"},
         {"symbol": "ETHBTC", "quoteVolume": "9e9"}, {"symbol": "TINYUSDT", "quoteVolume": "10"},
         {"symbol": "BTCUPUSDT", "quoteVolume": "9e9"}, {"symbol": "EDENUSDT", "quoteVolume": "6e7", "priceChangePercent": "-59"},
         {"symbol": "RWUSDUSDT", "quoteVolume": "9e9", "lastPrice": "1.0002", "priceChangePercent": "0.01"},
         {"symbol": "币安人生USDT", "quoteVolume": "9e9"}]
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


def test_watch_spot_decisions_and_notify(monkeypatch):
    """التنبيهات الذكية من Binance مباشرة (من غير ccxt) + رسالة قصيرة بلغة Spot + أولوية الإشعار."""
    from trade_agent import alerts, smart_alerts as sa
    drop = rows(0.0, n=60, wiggle=0.0)[:40] + [[(40 + i) * 60_000, p, p, p, p, 1000]
                                               for i, p in enumerate([100 - i * 0.5 for i in range(1, 11)])]
    monkeypatch.setattr(nx, "_get", lambda path: drop if "interval=1m" in path else rows(-0.004))
    seen = {}
    found, errs = nx.watch(["BTC"], seen)
    assert not errs and found
    kinds = {a.kind for a in found}
    assert "drop" in kinds
    for a in found:
        line = sa.short(a)
        assert line.startswith(sa.ICON[a.kind] + " BTC — ") and " | " in line and "\n" not in line
        for bad in ("وقف", "تحمي", "مكسبك أو"):
            assert bad not in line and bad not in a.text
    assert nx.watch(["BTC"], seen)[0] == []          # نفس التنبيه مبيتكررش
    sent = []
    monkeypatch.setattr(alerts, "_post", lambda url, data, headers=None: sent.append((url, data, headers)))
    assert alerts.notify({"ntfy_topic": "t", "telegram_token": "x", "telegram_chat_id": "1"},
                         "▼ BTC — لو معاك بيع | 1", level="danger", short=True) == ["telegram", "ntfy"]
    assert "disable_notification=false" in sent[0][1].decode()
    assert sent[1][1].decode("utf-8") == "▼ BTC — لو معاك بيع | 1" and sent[1][2]["Priority"] == "5"


def test_portfolio_alerts_spot_wording():
    from trade_agent import portfolio as pfm, smart_alerts as sa
    pf = {"positions": {"SOL": {"qty": 2, "avg": 100.0, "stop": 92.0, "target": 115.0}}}
    for price in (90.0, 93.0, 116.0, 94.5, 110.0):
        for a in pfm.portfolio_alerts(pf, {"SOL": price}):
            assert a.decision and "وقف" not in a.text and "وقف" not in sa.short(a)


def test_main_phone_run(monkeypatch, tmp_path):
    """تشغيلة GitHub/GitLab: بيجيب الـ Chat ID لوحده، يبعت قرارات قصيرة بحد أقصى، ومبيكررش."""
    from trade_agent import alerts
    monkeypatch.setenv("NX_TELEGRAM_TOKEN", "tok")
    monkeypatch.delenv("NX_TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setenv("NX_STATE", str(tmp_path / "st.json"))
    monkeypatch.setenv("NX_WATCH", "BTC")
    sigs = [nx.NxSignal(f"C{i}USDT", f"C{i}", "1h", "buy", nx.score(rows(0.004))) for i in range(8)]
    monkeypatch.setattr(nx, "scan", lambda cfg: (sigs, []))
    from trade_agent import smart_alerts as sa
    many = [sa.SmartAlert(f"BTC|{k}", k, "BTC", "BTC", 1.0, "x", "d") for k in ("resistance", "support", "sell")]
    monkeypatch.setattr(nx, "watch", lambda syms, seen, tf="1h": (many, []))
    monkeypatch.setattr(alerts, "telegram_chat_id", lambda tok: "42")
    sent = []
    monkeypatch.setattr(alerts, "notify", lambda cfg, text, level="warn", short=False: sent.append((cfg["telegram_chat_id"], text)))
    assert nx.main() == 0
    assert sent[0][0] == "42" and "متوصل" in sent[0][1]
    assert len(sent) == 1 + 5 + 1 and all(t.startswith("★ C") for _, t in sent[1:6])
    assert sent[-1][1].startswith("▼ BTC")      # عملة واحدة = رسالة واحدة (الأهم)
    sent.clear()
    monkeypatch.setattr(nx, "watch", lambda syms, seen, tf="1h": ([], []))
    nx.main()
    assert sent == []      # الـ Chat ID اتحفظ، ومفيش تكرار
