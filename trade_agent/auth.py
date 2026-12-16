"""شاشة الدخول (يوزر + باسورد) للمنصة على الكمبيوتر وأونلاين.

- أونلاين (Streamlit Cloud / Render): حط NEXUS_USER و NEXUS_PASSWORD في الـ Secrets (أو متغيرات البيئة).
  ممكن أكتر من مستخدم: NEXUS_USERS="hoss:pass1,ahmed:pass2".
  لو مفيش ولا مستخدم متضبط أونلاين، المنصة بتفضل مقفولة (مش مفتوحة لأي حد).
- على الكمبيوتر: أول مرة بتعمل اليوزر والباسورد من الشاشة، وبيتحفظوا مشفّرين (PBKDF2) في nexus_auth.json على جهازك بس.
- "افضل مسجّل دخول" بتحفظ كوكي موقّع 30 يوم، فمتكتبش الباسورد كل مرة على الفون.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

AUTH_FILE = Path(__file__).resolve().parents[1] / "nexus_auth.json"
COOKIE = "nexus_auth"
REMEMBER_DAYS = 30
MAX_FAILS = 5
LOCK_SECONDS = 60
_ITER = 200_000

_fails: dict[str, list[float]] = {}  # محاولات غلط (على مستوى السيرفر كله، مش الجلسة بس)


def _env(name: str) -> str:
    v = os.environ.get(name, "")
    if v:
        return v.strip()
    try:  # Streamlit secrets (لو مضافة هناك)
        import streamlit as st

        return str(st.secrets.get(name, "")).strip()
    except Exception:  # noqa: BLE001
        return ""


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER).hex()


def env_users() -> dict[str, str]:
    """المستخدمين المتضبطين في الـ Secrets: {يوزر: باسورد}."""
    users: dict[str, str] = {}
    for part in _env("NEXUS_USERS").split(","):
        if ":" in part:
            u, p = part.split(":", 1)
            if u.strip() and p:
                users[u.strip().lower()] = p
    u, p = _env("NEXUS_USER"), _env("NEXUS_PASSWORD")
    if p:
        users[(u or "admin").lower()] = p
    return users


def _load_file() -> dict:
    try:
        return json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def has_file_account() -> bool:
    d = _load_file()
    return bool(d.get("user") and d.get("hash") and d.get("salt"))


def create_account(user: str, password: str) -> None:
    salt = secrets.token_bytes(16)
    AUTH_FILE.write_text(json.dumps({
        "user": user.strip().lower(), "salt": salt.hex(), "hash": _hash(password, salt),
        "secret": secrets.token_hex(32),
    }), encoding="utf-8")


def validate_new(user: str, password: str, confirm: str | None = None) -> str | None:
    if len(user.strip()) < 3:
        return "اليوزر لازم يبقى 3 حروف على الأقل."
    if len(password) < 6:
        return "الباسورد لازم يبقى 6 حروف على الأقل."
    if confirm is not None and password != confirm:
        return "الباسوردين مش زي بعض."
    return None


def mode() -> str:
    """"locked": أونلاين ومفيش مستخدم متضبط · "login": فيه حسابات · "setup": الكمبيوتر وأول مرة."""
    if env_users() or has_file_account():
        return "login"
    from . import cloud

    return "locked" if cloud.CLOUD else "setup"


def verify(user: str, password: str) -> bool:
    u = user.strip().lower()
    ok = False
    users = env_users()
    if u in users:
        ok = hmac.compare_digest(password.encode(), users[u].encode())
    d = _load_file()
    if not ok and d.get("user") == u:
        ok = hmac.compare_digest(_hash(password, bytes.fromhex(d["salt"])), d["hash"])
    if not ok and not users and not d:  # وقت ثابت تقريبًا حتى لو اليوزر مش موجود
        _hash(password, b"0" * 16)
    return ok


def locked_for(user: str) -> int:
    """كام ثانية فاضلة على فك القفل (0 = مش مقفول)."""
    now = time.time()
    k = user.strip().lower() or "_"
    recent = [t for t in _fails.get(k, []) if now - t < LOCK_SECONDS]
    _fails[k] = recent
    return int(LOCK_SECONDS - (now - recent[0])) + 1 if len(recent) >= MAX_FAILS else 0


def note_fail(user: str) -> None:
    _fails.setdefault(user.strip().lower() or "_", []).append(time.time())


# ---- كوكي "افضل مسجّل دخول" ----

def _key() -> bytes:
    d = _load_file()
    base = d.get("secret") or "|".join(f"{u}:{p}" for u, p in sorted(env_users().items()))
    return hashlib.sha256(("nexus-cookie|" + base).encode()).digest()


def make_token(user: str, days: int = REMEMBER_DAYS) -> str:
    exp = int(time.time()) + days * 86400
    body = base64.urlsafe_b64encode(f"{user.strip().lower()}|{exp}".encode()).decode().rstrip("=")
    sig = hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_token(token: str) -> str | None:
    """بيرجع اسم اليوزر لو الكوكي سليم وصلاحيته لسه، وإلا None."""
    try:
        body, sig = token.rsplit(".", 1)
        if not hmac.compare_digest(sig, hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()):
            return None
        user, exp = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode().split("|")
        if int(exp) < time.time():
            return None
        if user not in env_users() and _load_file().get("user") != user:
            return None  # اليوزر اتشال أو الباسورد اتغيّر (المفتاح بيتغيّر معاه)
        return user
    except Exception:  # noqa: BLE001
        return None


LOGIN_CSS = """
<style>
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stHeader"]{display:none!important;}
.stApp{background:radial-gradient(1200px 600px at 50% -10%,#1b222c 0,#0B0E11 60%)!important;}
.block-container{max-width:440px!important;padding-top:7vh!important;}
.nx-login-logo{display:flex;flex-direction:column;align-items:center;gap:10px;margin-bottom:14px;direction:ltr;}
.nx-login-logo img{width:64px;height:68px;}
.nx-login-logo b{font-family:Cinzel,Georgia,serif;font-weight:600;font-size:26px;letter-spacing:7px;color:#F3EFE8;}
.nx-login-logo i{font-family:Montserrat,sans-serif;font-style:normal;font-size:10px;letter-spacing:5px;color:#C8A96A;}
.nx-login-card{text-align:center;color:#848E9C;font-size:13px;margin:2px 0 10px;}
[data-testid="stForm"]{background:#181A20;border:1px solid #2B3139!important;border-radius:14px;padding:22px 22px 14px;}
[data-testid="stForm"] input{background:#0B0E11!important;color:#EAECEF!important;border-radius:8px;}
[data-testid="stForm"] label{color:#B7BDC6!important;}
.stFormSubmitButton>button{width:100%;background:#F0B90B!important;color:#181A20!important;border:none!important;font-weight:800;height:44px;}
.stFormSubmitButton>button:hover{background:#FCD535!important;}
.nx-login-foot{text-align:center;color:#5E6673;font-size:11.5px;margin-top:14px;}
</style>
"""

_SET_COOKIE = """<script>
(function(){var d=window.parent.document;
d.cookie="%s=%s;path=/;max-age=%d;SameSite=Lax"+(window.parent.location.protocol==="https:"?";Secure":"");})();
</script>"""

_CLEAR_COOKIE = """<script>
(function(){var d=window.parent.document;d.cookie="%s=;path=/;max-age=0;SameSite=Lax";})();
</script>"""


def gate(st, components, logo_uri: str) -> None:
    """بيوقف الصفحة عند شاشة الدخول لحد ما اليوزر يسجّل دخول. بيتنادى في أول app.py."""
    if st.session_state.get("nexus_user"):
        return
    m = mode()
    if m == "login":  # كوكي "افضل مسجّل" من زيارة قبل كده
        try:
            tok = st.context.cookies.get(COOKIE, "")
        except Exception:  # noqa: BLE001
            tok = ""
        user = read_token(tok) if tok else None
        if user:
            st.session_state["nexus_user"] = user
            return

    st.markdown(LOGIN_CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="nx-login-logo"><img src="{logo_uri}"><b>NEXUS</b><i>TRADE · NEXUS INNOVATIONS</i></div>',
        unsafe_allow_html=True)

    if m == "locked":
        st.error("🔒 المنصة مقفولة: لسه مفيش يوزر وباسورد متضبطين على السيرفر.")
        st.markdown(
            "ضيف الـ Secrets دي من إعدادات الاستضافة (Streamlit Cloud ← Manage app ← Settings ← Secrets):\n"
            "```\nNEXUS_USER = \"اسمك\"\nNEXUS_PASSWORD = \"باسورد-قوي\"\n```\n"
            "وبعدين Reboot للتطبيق.")
        st.stop()

    if m == "setup":
        st.markdown('<div class="nx-login-card">أول مرة؟ اعمل اليوزر والباسورد اللي هتفتح بيهم المنصة.<br>'
                    'بيتحفظوا مشفّرين على جهازك بس.</div>', unsafe_allow_html=True)
        with st.form("nx_setup"):
            u = st.text_input("اليوزر", autocomplete="username")
            p1 = st.text_input("الباسورد", type="password", autocomplete="new-password")
            p2 = st.text_input("أكّد الباسورد", type="password", autocomplete="new-password")
            go = st.form_submit_button("إنشاء الحساب والدخول")
        if go:
            err = validate_new(u, p1, p2)
            if err:
                st.error(err)
            else:
                create_account(u, p1)
                st.session_state["nexus_user"] = u.strip().lower()
                components.html(_SET_COOKIE % (COOKIE, make_token(u), REMEMBER_DAYS * 86400), height=0)
                time.sleep(0.3)
                st.rerun()
        st.stop()

    st.markdown('<div class="nx-login-card">سجّل دخولك عشان تفتح المنصة</div>', unsafe_allow_html=True)
    with st.form("nx_login"):
        u = st.text_input("اليوزر", autocomplete="username")
        p = st.text_input("الباسورد", type="password", autocomplete="current-password")
        remember = st.checkbox("افضل مسجّل دخول على الجهاز ده", value=True)
        go = st.form_submit_button("دخول")
    if go:
        wait = locked_for(u)
        if wait:
            st.error(f"محاولات غلط كتير. استنى {wait} ثانية وجرّب تاني.")
        elif verify(u, p):
            _fails.pop(u.strip().lower() or "_", None)
            st.session_state["nexus_user"] = u.strip().lower()
            if remember:
                components.html(_SET_COOKIE % (COOKIE, make_token(u), REMEMBER_DAYS * 86400), height=0)
                time.sleep(0.3)  # نسيب الكوكي يتكتب قبل الـ rerun
            st.rerun()
        else:
            note_fail(u)
            time.sleep(1)  # يبطّأ التخمين
            st.error("اليوزر أو الباسورد غلط.")
    st.markdown('<div class="nx-login-foot">🔒 NEXUS TRADE · دخول مشفّر</div>', unsafe_allow_html=True)
    st.stop()


def logout(st, components) -> None:
    st.session_state.pop("nexus_user", None)
    components.html(_CLEAR_COOKIE % COOKIE, height=0)
    time.sleep(0.3)
    st.rerun()
