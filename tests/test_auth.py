"""شاشة الدخول والتسريع: التوكن، القفل، ومحوّل شموع Binance الخفيف."""

import time

from trade_agent import auth, data


def test_token_roundtrip_and_tamper(monkeypatch):
    monkeypatch.setenv("NEXUS_USER", "hoss")
    monkeypatch.setenv("NEXUS_PASSWORD", "pw123456")
    monkeypatch.setattr(auth, "AUTH_FILE", auth.AUTH_FILE.with_name("nope.json"))
    tok = auth.make_token("hoss")
    assert auth.read_token(tok) == "hoss"
    assert auth.read_token(tok[:-2] + "00") is None
    assert auth.read_token(auth.make_token("hoss", days=-1)) is None
    monkeypatch.setenv("NEXUS_PASSWORD", "changed")  # تغيير الباسورد بيبطّل الكوكيز القديمة
    assert auth.read_token(tok) is None


def test_verify_env_and_file_account(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "AUTH_FILE", tmp_path / "a.json")
    monkeypatch.delenv("NEXUS_USER", raising=False)
    monkeypatch.delenv("NEXUS_PASSWORD", raising=False)
    monkeypatch.setenv("NEXUS_USERS", "ahmed:p1,Sara:p2")
    assert auth.verify("AHMED", "p1") and auth.verify("sara", "p2") and not auth.verify("ahmed", "p2")
    monkeypatch.delenv("NEXUS_USERS")
    assert auth.mode() in ("setup", "locked")
    auth.create_account("hoss", "abcdef")
    assert auth.mode() == "login" and auth.verify("hoss", "abcdef") and not auth.verify("hoss", "abcdeg")
    assert "abcdef" not in (tmp_path / "a.json").read_text()


def test_validate_and_lockout():
    assert auth.validate_new("ab", "123456") and auth.validate_new("abc", "123")
    assert auth.validate_new("abc", "123456", "x") and auth.validate_new("abc", "123456", "123456") is None
    for _ in range(auth.MAX_FAILS):
        auth.note_fail("zz")
    assert auth.locked_for("zz") > 0 and auth.locked_for("other") == 0


def test_binance_rest_parser_and_parallel(monkeypatch):
    now = int(time.time() * 1000)
    rows = [[now + i * 60000, "1", "2", "0.5", "1.5", "10", 0, 0, 0, 0, 0, 0] for i in range(3)]
    monkeypatch.setattr(data, "_get_json", lambda url, timeout=10: rows)
    data.clear_cache()
    from trade_agent.assets import resolve
    df = data.get_candles(resolve("SOL"), "1m")
    assert list(df.columns) == ["open", "high", "low", "close", "volume"] and len(df) == 3 and df["close"].iloc[-1] == 1.5
    out = data.map_parallel(lambda x: 10 // x, [1, 0, 5])
    assert [o[1] for o in out] == [10, None, 2] and out[1][2] is not None
