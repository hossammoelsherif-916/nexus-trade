"""بوت تليجرام: الزراير والرسائل (من غير إنترنت ومن غير توكن حقيقي)."""
import math

import pandas as pd

from trade_agent import nx, telegram_bot as tb


def rows(trend: float, n: int = 300):
    out, p = [], 100.0
    for i in range(n):
        o = p
        p = p * (1 + trend + math.sin(i / 3) * 0.01)
        out.append([i * 3600_000, o, max(o, p) * 1.004, min(o, p) * 0.996, p, 1000 + (i % 5) * 400])
    return out


def labels(kb):
    return [[b.text for b in row] for row in kb.inline_keyboard]


def datas(kb):
    return [b.callback_data for row in kb.inline_keyboard for b in row]


def test_pairs_pagination():
    n = tb.pages_count()
    first = tb.pairs_kb(0)
    assert len(first.inline_keyboard) == tb.PER_PAGE + 2       # 3 عملات + تنقل + رجوع
    assert labels(first)[tb.PER_PAGE] == ["←", f"1/{n}", "→"]
    assert f"p:{n - 1}" in datas(first) and "p:1" in datas(first)  # بيلف من الأول للآخر
    last = tb.pairs_kb(n - 1)
    assert "p:0" in datas(last)
    seen = [d[2:] for p in range(n) for d in datas(tb.pairs_kb(p)) if d.startswith("s:")]
    assert seen == tb.PAIRS
    assert all(len(d.encode()) <= 64 for p in range(n) for d in datas(tb.pairs_kb(p)))


def test_tf_and_result_keyboards():
    assert "a:SOL:15m" in datas(tb.tf_kb("SOL"))
    kb = tb.result_kb("SOL", "15m", watching=False)
    assert "w:SOL:15m" in datas(kb) and "a:SOL:15m" in datas(kb)
    assert "🔕" in str(labels(tb.result_kb("SOL", "15m", watching=True)))


def test_signal_texts():
    up = nx.score(rows(0.004))
    up.buy, up.trend = 85, "up"
    t = tb.signal_text("SOL", "1h", up, now="12:00:00")
    for part in ("SOL/USDT", "وقت شراء", "NX 85/100", "اشتري حوالي", "بيع واخرج", "دعم / مقاومة"):
        assert part in t
    assert "وقف خسارة" not in t     # Spot: من غير كلام شورت/وقف
    down = nx.score(rows(-0.004))
    down.sell, down.trend = 80, "down"
    t = tb.signal_text("GOLD", "4h", down, now="12:00:00")
    assert "GOLD/USD" in t and "لو معاك بيع" in t and "اشتري حوالي" not in t
    flat = nx.score(rows(0.004))
    flat.buy, flat.sell, flat.trend = 40, 20, "side"
    assert "استنى" in tb.signal_text("BTC", "1d", flat, now="x")
    assert tb.alert_line("SOL", "1h", up).startswith("★ <b>SOL</b> — وقت شراء (NX 85")


def test_df_to_rows_feeds_nx():
    r = rows(0.003)
    df = pd.DataFrame([x[1:6] for x in r], columns=["open", "high", "low", "close", "volume"],
                      index=pd.to_datetime([x[0] for x in r], unit="ms", utc=True))
    back = tb.df_to_rows(df)
    assert back[5][0] == r[5][0] and math.isclose(back[5][4], r[5][4])
    assert nx.score(back).price == nx.score(r).price


def test_parse_query_and_watch(tmp_path):
    assert tb.parse_query(["sol", "15m"]) == ("SOL", "15m")
    assert tb.parse_query(["ذهب"]) == ("GOLD", tb.DEFAULT_TF)
    assert tb.parse_query(["!!"]) == (None, tb.DEFAULT_TF)
    st = tb.load_state(tmp_path / "s.json")
    assert tb.toggle_watch(st, 1, "SOL") is True
    tb.save_state(st, tmp_path / "s.json")
    st2 = tb.load_state(tmp_path / "s.json")
    assert st2["chats"]["1"]["pairs"] == ["SOL"]
    assert tb.toggle_watch(st2, 1, "SOL") is False
    assert "مش بتراقب" in tb.alerts_text(tb.chat_cfg(st2, 1))


def test_build_app_offline():
    app = tb.build_app("123456:TEST-token")   # من غير اتصال: بس بيتأكد إن الهاندلرز اتسجلت
    assert sum(len(h) for h in app.handlers.values()) == 7
    assert app.job_queue is not None
