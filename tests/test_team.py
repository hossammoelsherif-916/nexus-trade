"""اختبارات فريق NEXUS والمحفظة المشتركة (من غير إنترنت)."""

import pytest

from trade_agent import analyzer, portfolio as pfm, smart_alerts, team
from trade_agent.portfolio import parse_trade
from tests.test_tools import make_df


@pytest.mark.parametrize("text,side,sym,qty,price,total", [
    ("اشتريت 50 سولانا بسعر 180", "buy", "SOL", 50, 180, None),
    ("انا اشتريت 50 SOL بـ 180$", "buy", "SOL", 50, 180, None),
    ("اشتريت ٥٠ سولانه ب١٨٠٫٥", "buy", "SOL", 50, 180.5, None),
    ("بعت 20 sol ب 210", "sell", "SOL", 20, 210, None),
    ("معايا 0.5 بيتكوين متوسط 60,000", "hold", "BTC", 0.5, 60000, None),
    ("اشتريت سولانا ب 500 دولار", "buy", "SOL", None, None, 500),
    ("اشتريت 2 ETH", "buy", "ETH", 2, None, None),
    ("خدت 10 اونصة دهب @ 2400", "buy", "GOLD", 10, 2400, None),
])
def test_parse_trade(text, side, sym, qty, price, total):
    c = parse_trade(text)
    assert c is not None
    assert (c.side, c.symbol, c.qty, c.price, c.total) == (side, sym, qty, price, total)


@pytest.mark.parametrize("text", ["أشتري سولانا دلوقتي؟", "السوق عامل إيه", "محفظتي عاملة إيه؟", "حلل BTC"])
def test_not_a_trade(text):
    assert parse_trade(text) is None


def test_record_buy_average_and_sell(tmp_path):
    pf = pfm.empty()
    pfm.record(pf, pfm.TradeCmd("buy", "SOL", 50, 180), 180)
    pfm.record(pf, pfm.TradeCmd("buy", "SOL", 50, 200), 200)
    p = pf["positions"]["SOL"]
    assert p["qty"] == 100 and p["avg"] == pytest.approx(190)
    assert p["stop"] < 190 < p["target"]
    msg = pfm.record(pf, pfm.TradeCmd("sell", "SOL", 40, 210), 210)
    assert pf["realized"] == pytest.approx(40 * 20) and "فاضل" in msg
    pfm.record(pf, pfm.TradeCmd("sell", "SOL", 999, 150), 150)
    assert "SOL" not in pf["positions"]
    with pytest.raises(ValueError):
        pfm.record(pf, pfm.TradeCmd("sell", "ETH", 1, 10), 10)
    path = tmp_path / "pf.json"
    pfm.save(pf, path)
    assert pfm.load(path)["realized"] == pf["realized"]


def test_portfolio_alerts():
    pf = pfm.empty()
    pfm.record(pf, pfm.TradeCmd("buy", "SOL", 50, 180), 180)
    pf["positions"]["SOL"].update(stop=165, target=210)
    kinds = lambda px: {a.kind for a in pfm.portfolio_alerts(pf, {"SOL": px})}  # noqa: E731
    assert kinds(160) == {"pf_stop"}
    assert "pf_near" in kinds(166)
    assert kinds(215) == {"pf_target"}
    assert kinds(190) == {"pf_gain"}
    assert kinds(170) == {"pf_loss"}
    assert kinds(181) == set()
    al = pfm.portfolio_alerts(pf, {"SOL": 160})[0]
    assert al.level == "danger" and "SOL" in smart_alerts.message(al)


def test_route():
    assert team.route("السوق عامل ايه", team.ALL) == ["trader", "risk", "advisor"]
    assert team.route("يا محلل المخاطر فيه خطر؟", team.ALL) == ["risk"]
    assert team.route("اي حاجة", "advisor") == ["advisor"]


@pytest.fixture
def offline(monkeypatch):
    df = make_df(0.003, n=300)
    monkeypatch.setattr(analyzer, "get_candles", lambda asset, tf="1d": df)
    monkeypatch.setattr(team, "get_candles", lambda asset, tf="1d": df)
    return float(df["close"].iloc[-1])


def test_team_records_trade_and_everyone_answers(offline):
    pf, chat = pfm.empty(), []
    res = team.handle("اشتريت 50 سولانا بسعر 180", team.ALL, chat, pf, "1d", 10000, 1, team.Brain())
    who = [m for m, _ in res.replies]
    assert res.changed and who == ["manager", "trader", "risk", "advisor"]
    assert pf["positions"]["SOL"]["qty"] == 50
    assert "سجلت" in res.replies[0][1]
    for _, txt in res.replies[1:]:
        assert txt and "مشكلة" not in txt
    res = team.handle("محفظتي عاملة إيه؟", team.ALL, chat, pf, "1d", 10000, 1, team.Brain())
    assert "manager" in [m for m, _ in res.replies]
    res = team.handle("اشتريت سولانا", team.ALL, chat, pf, "1d", 10000, 1, team.Brain())
    assert not res.changed and "الكمية" in res.replies[0][1]


def test_total_amount_heuristic(offline):
    pf = pfm.empty()
    total = 50 * offline
    team.handle(f"اشتريت 50 سولانا بـ {total:.2f} دولار", "manager", [], pf, "1d", 10000, 1, team.Brain())
    assert pf["positions"]["SOL"]["avg"] == pytest.approx(offline, rel=1e-3)


def test_context_has_real_numbers(offline):
    pf = pfm.empty()
    pfm.record(pf, pfm.TradeCmd("buy", "SOL", 50, 180), 180)
    data = team.gather(pf, "أشتري BTC؟", "1d")
    ctx = team.context_text(pf, data, 1000, 1)
    assert "SOL" in ctx and "BTC" in ctx and "بوصلة السوق" in ctx


def test_claude_brain_gets_role_and_data(offline, monkeypatch):
    from trade_agent import claude_brain
    seen = []

    def fake(prompt, history, system, key, effort="medium"):
        seen.append((system, prompt, key))
        return "رد من Claude"
    monkeypatch.setattr(claude_brain, "ask_claude", fake)
    pf = pfm.empty()
    res = team.handle("اشتريت 50 سولانا بسعر 180", team.ALL, [], pf, "1d", 10000, 1, team.Brain(True, "k"))
    assert [t for _, t in res.replies[1:]] == ["رد من Claude"] * 3
    systems = " ".join(s for s, _, _ in seen)
    assert "محلل الصفقات" in systems and "محلل المخاطر" in systems and "المستشار المالي" in systems
    assert all("SOL" in p and "مدير المحفظة" in p and k == "k" for _, p, k in seen)
