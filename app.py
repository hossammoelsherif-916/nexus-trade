"""الواجهة: افتحها بالأمر  streamlit run app.py"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

import streamlit as st
import streamlit.components.v1 as components

from trade_agent import alerts as alerts_mod
from trade_agent import auth
from trade_agent import claude_brain
from trade_agent import cloud
from trade_agent import notify_ui
from trade_agent import smart_alerts
from trade_agent import portfolio as pfm
from trade_agent import team
from trade_agent import pwa
from trade_agent import updater
from trade_agent.analyzer import analyze
from trade_agent.backtest import backtest
from trade_agent.confidence import label as conf_label
from trade_agent.assets import COMMODITIES, POPULAR_CRYPTO, default_watchlist
from trade_agent.theme import CSS, LOGO_URI, WEB_URL
from trade_agent.live_chart import widget_html
from trade_agent.realtime import board_height, frame_height, levels_from, market_board_html, realtime_html
from trade_agent.data import TIMEFRAMES
from trade_agent.ideas import AVOID, BUY, WAIT, suggest
from trade_agent.jarvis import HELP_TEXT, ollama_models, respond
from trade_agent.setups import build_setup, find_setups

st.set_page_config(page_title="NEXUS TRADE · Nexus Innovations", page_icon=pwa.PAGE_ICON, layout="wide", initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)
pwa.install()  # تثبيت كتطبيق باسم NEXUS TRADE ولوجو Nexus (مش لوجو Streamlit)

auth.gate(st, components, LOGO_URI)  # شاشة اليوزر والباسورد: مفيش حاجة تحتها بتشتغل قبل الدخول

DISCLAIMER = (
    "⚠️ **تنبيه مهم:** الأداة دي للتعليم والمساعدة في التحليل بس، ومش نصيحة مالية. "
    "التداول فيه مخاطرة حقيقية وممكن تخسر جزء من فلوسك أو كلها. "
    "الأداة **مش بتنفذ أي صفقات**، إنت اللي بتقرر وبتنفذ بنفسك. "
    "متدخلش بفلوس محتاجها، وابدأ بمبالغ صغيرة أو حساب تجريبي."
)

ALL_SYMBOLS = list(COMMODITIES) + POPULAR_CRYPTO
NAMES = {k: f"{v.name_ar} ({k})" for k, v in COMMODITIES.items()}


def label(s: str) -> str:
    return NAMES.get(s, s)


REFRESH_ANALYSIS = 20  # ثواني: أرقام التحليل
REFRESH_LISTS = 60     # ثواني: جدول السوق والصفقات


def fmt(x: float) -> str:
    return f"{x:,.2f}" if x >= 1 else f"{x:.6g}"




def view_mode() -> str:
    """مستوى العرض: "beginner" مبسّط ومشروح، "pro" زي Binance بالظبط."""
    return st.session_state.get("view_mode", "pro")


def live_chart(symbol: str, timeframe: str, a=None, setup=None, height: int = 640) -> None:
    """شارت لحظي من Binance (الشمعة بتتحرك مع كل صفقة في السوق)، ومعاه خطوط الصفقة لو موجودة."""
    levels = levels_from(a, setup) if a is not None else []
    mode = view_mode()
    components.html(realtime_html(symbol, timeframe, levels, height, mode), height=frame_height(height, mode))


@st.cache_data(ttl=60, show_spinner=False)
def _ollama_cached() -> list:
    return [] if cloud.CLOUD else ollama_models()


@st.cache_data(ttl=600, show_spinner=False)
def _update_info() -> dict:
    return updater.check()


@st.fragment(run_every=600)
def update_banner():
    """بيشيّك على GitLab كل 10 دقايق، ولو فيه نسخة جديدة يظهر إشعار حتى والبرنامج مفتوح."""
    if cloud.CLOUD:  # السيرفر بيتحدّث لوحده من GitLab
        return
    info = _update_info()
    if not info["available"]:
        return
    if st.session_state.get("update_toast") != info["remote"]:
        st.toast(f"🆕 فيه تحديث جديد لـ NEXUS_TRADE (نسخة {info['remote']})", icon="🔔")
        st.session_state["update_toast"] = info["remote"]
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        c1.markdown(f"🆕 **فيه تحديث جديد لـ NEXUS_TRADE**: نسخة {info['remote']} (اللي عندك {info['local']}).")
        if c2.button("⬇️ حدّث دلوقتي", type="primary", use_container_width=True):
            with st.spinner("بنزّل التحديث... (ممكن ياخد شوية حسب سرعة النت)"):
                try:
                    updater.apply_update()
                except Exception as e:  # noqa: BLE001
                    st.error(f"التحديث فشل: {e}")
                    return
            _update_info.clear()
            if updater.restart_app():
                st.success("✅ اتحدّث! البرنامج هيقفل ويفتح تاني لوحده خلال ثواني.")
            else:
                st.success("✅ اتحدّث! اقفل البرنامج وافتحه تاني.")


update_banner()


# ---------------- التنبيهات الذكية (شغالة في الخلفية طول ما المنصة مفتوحة) ----------------

def smart_cfg() -> dict:
    """إعدادات التنبيهات الذكية. على الكمبيوتر بتتحفظ في alerts_config.json، أونلاين في رابط الصفحة."""
    if "smart_cfg" not in st.session_state:
        if cloud.CLOUD:
            cfg = dict(smart_alerts.DEFAULTS)
            qp = st.query_params.get("alerts")
            if qp is not None:
                cfg["symbols"] = [x for x in qp.split(",") if x]
        else:
            cfg = alerts_mod.load_config()["smart"]
        st.session_state["smart_cfg"] = cfg
    return st.session_state["smart_cfg"]


def save_smart_cfg(cfg: dict) -> None:
    st.session_state["smart_cfg"] = cfg
    st.session_state.pop("smart_seen", None)
    if cloud.CLOUD:
        st.query_params["alerts"] = ",".join(cfg["symbols"])
    else:
        full = alerts_mod.load_config()
        full["smart"] = cfg
        alerts_mod.save_config(full)


# ---------------- المحفظة المشتركة (مدير المحفظة بيسجلها والفريق كله بيراقبها) ----------------

def get_pf() -> dict:
    """على الكمبيوتر: nexus_portfolio.json. أونلاين: في الجلسة بس (وتقدر تنزّلها وترفعها كملف)."""
    if "pf" not in st.session_state:
        st.session_state["pf"] = pfm.empty() if cloud.CLOUD else pfm.load()
    return st.session_state["pf"]


def save_pf(pf: dict) -> None:
    st.session_state["pf"] = pf
    if not cloud.CLOUD:
        pfm.save(pf)


@st.fragment(run_every=60)
def smart_watch():
    """كل دقيقة: يفحص العملات اللي اخترتها، ولو فيه حاجة مهمة يطلّع بانر + toast + صوت + إشعار متصفح."""
    cfg = smart_cfg()
    feed = st.session_state.setdefault("smart_feed", [])
    seen = st.session_state.setdefault("smart_seen", {})
    held = list(get_pf()["positions"])
    if cfg.get("symbols") or held:
        # العملات اللي اخترتها + كل اللي في محفظتك (الفريق بيراقبها لوحده)
        scan_cfg = dict(cfg, symbols=list(dict.fromkeys(cfg.get("symbols", []) + held)))
        new, _errors = smart_alerts.scan(scan_cfg, seen) if scan_cfg.get("kinds") else ([], [])
        if held:
            new += smart_alerts.fresh(pfm.portfolio_alerts(get_pf(), team.prices_for(held)), seen)
        now = datetime.now()
        fresh = []
        for al in new:
            d = al.as_dict() | {"time": f"{now:%H:%M}", "at": now.timestamp()}
            fresh.append(d)
            st.toast(f"**{al.title} · {al.symbol}**\n\nالسعر الحالي {d['price_str']}\n\n{al.text}",
                     icon="🚨" if al.level == "danger" else ("🎯" if al.level == "good" else "⚠️"))
        feed[:0] = fresh
        del feed[40:]
        if fresh:
            components.html(notify_ui.notifier_html(fresh, cfg.get("sound", True)), height=0)
        st.session_state["smart_last"] = f"{now:%H:%M:%S}"
    # البانر: تنبيهات آخر 30 دقيقة اللي لسه مقفلتهاش
    cutoff = datetime.now().timestamp() - 30 * 60
    hidden = st.session_state.setdefault("smart_hidden", 0.0)
    recent = [x for x in feed if x["at"] >= max(cutoff, hidden)]
    if recent:
        st.markdown(notify_ui.banner_html(recent[:5]), unsafe_allow_html=True)
        c1, c2 = st.columns([4, 1])
        c1.caption(f"🔔 {len(recent)} تنبيه في آخر 30 دقيقة · كل التنبيهات في تاب 🔔 التنبيهات")
        if c2.button("✔️ تمام شفتها", key="smart_dismiss", use_container_width=True):
            st.session_state["smart_hidden"] = datetime.now().timestamp()
            st.rerun(scope="fragment")


smart_watch()

# الشاشة الرئيسية: نفس شكل النسخة الخفيفة بالظبط (لوجو، شريط أسعار، كل الأسواق، شارت لايف، تحليل Li)
components.iframe(WEB_URL, height=1010, scrolling=True)
st.markdown(f'<div style="text-align:center;margin:4px 0 8px"><a href="{WEB_URL}" target="_blank" style="color:#F0B90B;font-weight:700">📱 على الفون: افتح المنصة في صفحة كاملة</a> <span style="color:#848E9C;font-size:12px">(ومن قائمة المتصفح اختار "أضف للشاشة الرئيسية")</span></div>',
            unsafe_allow_html=True)
st.markdown('<div class="nx-tools">🧰 أدوات Li المتقدمة: الشات، التحليل الكامل، الصفقات، الاختبار التاريخي والتنبيهات</div>',
            unsafe_allow_html=True)

with st.expander("⚠️ تنبيه مهم قبل ما تبدأ"):
    st.warning(DISCLAIMER)

with st.sidebar:
    st.caption(f"👤 {st.session_state.get('nexus_user', '')}")
    if st.button("🚪 تسجيل خروج", use_container_width=True):
        auth.logout(st, components)
    st.radio("👁️ مستوى العرض", ["pro", "beginner"], key="view_mode", horizontal=True,
             format_func=lambda m: "⚡ محترف" if m == "pro" else "🌱 مبتدئ",
             help="المحترف: شاشة زي Binance (دفتر أوامر، آخر صفقات، MACD). المبتدئ: نفس الأسعار اللحظية بس مبسّطة ومشروحة بالعربي.")
    st.header("⚙️ الإعدادات")
    tf = st.selectbox("الفريم الزمني", list(TIMEFRAMES), index=list(TIMEFRAMES).index("1d"), format_func=lambda k: TIMEFRAMES[k])
    st.caption("نصيحة: ابدأ بالفريم اليومي، أهدى وأوضح.")
    capital = st.number_input("رأس المال ($)", min_value=10.0, value=1000.0, step=100.0)
    risk = st.slider("أقصى خسارة في الصفقة (% من رأس المال)", 0.5, 3.0, 1.0, 0.5)
    st.caption("المبتدئ يفضل يخليها 1% أو أقل.")
    min_conf = st.slider("أقل درجة ثقة للصفقات", 50, 95, 65, 5)
    st.caption("كل ما ترفعها، الصفقات تقل بس تبقى أقوى.")
    st.divider()
    st.caption("⚡ كل حاجة بتتحدث لوحدها: الشارتات لحظة بلحظة، والأرقام والجداول كل شوية.")
    st.divider()
    models = _ollama_cached()
    claude_key = st.session_state.get("claude_key_session", "") if cloud.CLOUD else claude_brain.load_key()
    brain_opts = ["Claude Opus (الأذكى)"] + (["Ollama (مجاني على جهازك)"] if models else []) + ["من غير عقل إضافي"]
    brain_default = 0 if claude_key or not models else 1
    brain = st.radio("🧠 عقل Li للأسئلة العامة", brain_opts, index=brain_default)
    llm = None
    use_claude = False
    if brain.startswith("Claude"):
        if not claude_brain.available():
            st.warning("مكتبة Claude مش متسطبة. شغّل install.bat تاني.")
        with st.expander("🔑 مفتاح Claude API", expanded=not claude_key):
            st.caption(
                "Claude Opus مدفوع حسب الاستخدام (سنتات قليلة لكل سؤال تقريبًا). "
                "اعمل حساب على console.anthropic.com، اشحن رصيد صغير، وبعدين من API Keys اعمل مفتاح والصقه هنا. "
                + ("المفتاح بيفضل في التاب ده بس ومبيتحفظش على السيرفر." if cloud.CLOUD else "المفتاح بيتحفظ على جهازك بس.")
            )
            new_key = st.text_input("الصق المفتاح هنا", type="password", key="claude_key_in")
            if st.button("💾 احفظ المفتاح") and new_key.strip():
                if cloud.CLOUD:  # على السيرفر: للجلسة دي بس، مبيتحفظش في أي ملف
                    st.session_state["claude_key_session"] = new_key.strip()
                else:
                    claude_brain.save_key(new_key)
                st.success("اتحفظ ✅")
                st.rerun()
        if claude_key:
            st.caption("✅ مفتاح Claude محفوظ. اسأل Li أي سؤال في الشات.")
            use_claude = claude_brain.available()
    elif brain.startswith("Ollama"):
        default = next((i for i, m in enumerate(models) if "qwen" in m.lower()), 0)
        llm = st.selectbox("موديل Ollama", models, index=default)
    else:
        st.caption("Li هيرد على أوامر التداول بس.")
    st.divider()
    with st.expander(f"🔄 التحديثات (نسختك {updater.local_version()})", expanded=False) if not cloud.CLOUD else st.container():
      if cloud.CLOUD:
        st.caption(f"☁️ نسخة أونلاين {updater.local_version()}: بتتحدّث لوحدها من GitLab.")
      else:
        info = _update_info()
        if info["remote"] is None:
            st.caption("مش قادر أشوف التحديثات على GitLab. لو المشروع private، حط توكن قراءة (read_api) من "
                       "GitLab ← Preferences ← Access tokens. بيتحفظ على جهازك بس.")
            tok = st.text_input("توكن GitLab", type="password", key="gl_tok")
            if st.button("💾 احفظ التوكن") and tok.strip():
                updater.save_token(tok)
                _update_info.clear()
                st.rerun()
        elif info["available"]:
            st.info(f"فيه نسخة جديدة {info['remote']}، دوس \"حدّث دلوقتي\" فوق.")
        else:
            st.caption("✅ عندك آخر نسخة.")
        if st.button("🔍 شيّك دلوقتي"):
            _update_info.clear()
            st.rerun()
    extra = st.text_input("عملات إضافية (مفصولة بفاصلة)", placeholder="PEPE, ARB, SUI")

watch = default_watchlist() + [s.strip().upper() for s in extra.split(",") if s.strip()]

# التنقل: بنرسم القسم المختار بس (Streamlit كان بيحسب كل التابات مع كل ضغطة: ده كان أكبر سبب للبطء)
SECTIONS = ["🤖 Li", "🤝 الفريق", "📺 شارت لايف", "🔍 حلل أصل", "📈 السوق", "🎯 الصفقات", "📊 اختبار تاريخي", "🔔 التنبيهات", "📚 ازاي أستخدمها"]
section = st.radio("القسم", SECTIONS, horizontal=True, key="nx_section", label_visibility="collapsed")
(tab0, tab_team, tab_live, tab1, tab2, tab3, tab5, tab_alerts, tab4) = [section == n for n in SECTIONS]

if tab0:
    if "chat" not in st.session_state:
        st.session_state.chat = [{"role": "assistant", "content": "أهلًا! " + HELP_TEXT}]
    quick = st.columns(4)
    preset = None
    for col, q in zip(quick, ["حلل الذهب", "حلل BTC", "هات اقتراحات", "فيه صفقات؟"]):
        if col.button(q, use_container_width=True):
            preset = q
    for i, m in enumerate(st.session_state.chat):
        with st.chat_message(m["role"], avatar="🤖" if m["role"] == "assistant" else "🧑"):
            st.markdown(m["content"])
            last = i == len(st.session_state.chat) - 1
            for ca, cs in m.get("charts", []):
                live_chart(ca.symbol, ca.timeframe, ca, cs, height=440)
    prompt = st.chat_input("اكتب لـ Li... (مثلًا: حلل الفضة)") or preset
    if prompt:
        st.session_state.chat.append({"role": "user", "content": prompt})
        with st.spinner("Li بيفكر..."):
            history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat[:-1]]
            r = respond(prompt, tf, capital, risk, min_conf, history, llm, use_claude, claude_key or None)
        charts = [(r.analysis, r.setup)] if r.analysis is not None else []
        charts += r.extra_charts
        st.session_state.chat.append({"role": "assistant", "content": r.text, "charts": charts})
        st.rerun()
    if len(st.session_state.chat) > 1 and st.button("🧹 امسح المحادثة"):
        del st.session_state["chat"]
        st.rerun()

if tab_team:
    pf = get_pf()
    chat = pf.setdefault("chat", [])
    brain = team.Brain(claude=use_claude, key=claude_key or None, ollama_model=llm)
    cards = "".join(
        f'<div class="nx-member"><div class="nx-m-emoji">{m.emoji}</div><div><b>{m.name}</b>'
        f'<div class="nx-m-role">{m.role}</div></div></div>'
        for m in (team.MEMBERS[i] for i in team.ORDER)
    )
    st.markdown(
        """<style>
        .nx-team{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:4px 0 10px}
        .nx-member{display:flex;gap:10px;align-items:center;padding:10px 12px;border-radius:12px;
          border:1px solid rgba(240,185,11,.25);background:rgba(240,185,11,.06)}
        .nx-m-emoji{font-size:28px}.nx-m-role{font-size:12px;opacity:.75}
        @media(max-width:800px){.nx-team{grid-template-columns:repeat(2,1fr)}}
        </style>"""
        + f'<div class="nx-team">{cards}</div>',
        unsafe_allow_html=True,
    )
    if brain.smart:
        st.caption(f"🧠 الفريق شغال بعقل {'Claude Opus' if brain.claude else 'Ollama'} + أرقام السوق الحقيقية من أدوات NEXUS.")
    else:
        st.caption("🧰 الفريق شغال بأدوات التحليل بس. حط مفتاح Claude من ⚙️ الإعدادات عشان يتكلموا ويتناقشوا زي البشر.")

    col_chat, col_pf = st.columns([3, 2], gap="medium")

    with col_pf:
        @st.fragment(run_every=60)
        def portfolio_panel():
            pf = get_pf()
            st.markdown("#### 📋 المحفظة المشتركة")
            held = list(pf["positions"])
            prices = team.prices_for(held) if held else {}
            rows = pfm.rows(pf, prices)
            if rows:
                total = sum(r["value"] for r in rows)
                pnl = sum(r["pnl"] for r in rows)
                m1, m2, m3 = st.columns(3)
                m1.metric("القيمة", f"{total:,.2f}$")
                m2.metric("مفتوح", f"{pnl:+,.2f}$", f"{pnl / max(total - pnl, 1e-9) * 100:+.2f}%")
                m3.metric("محقق", f"{pf.get('realized', 0.0):+,.2f}$")
                df = pd.DataFrame([{
                    "الأصل": r["symbol"], "الكمية": r["qty"], "المتوسط": r["avg"],
                    "السعر": r["price"], "ربح %": round(r["pnl_pct"], 2), "الوزن %": round(r["weight"], 1),
                    "وقف": r["stop"], "هدف": r["target"],
                } for r in rows])
                edited = st.data_editor(
                    df, hide_index=True, use_container_width=True, key=f"pf_edit_{len(pf.get('history', []))}",
                    disabled=["الأصل", "السعر", "ربح %", "الوزن %"],
                    column_config={"ربح %": st.column_config.NumberColumn(format="%+.2f%%")},
                )
                changed = False
                for _, row in edited.iterrows():
                    p = pf["positions"].get(row["الأصل"])
                    if not p:
                        continue
                    for col, key in (("الكمية", "qty"), ("المتوسط", "avg"), ("وقف", "stop"), ("هدف", "target")):
                        v = row[col]
                        if pd.notna(v) and float(v) > 0 and abs(float(v) - float(p.get(key) or 0)) > 1e-12:
                            p[key] = float(v)
                            if key in ("stop", "target"):
                                p["auto_levels"] = False
                            changed = True
                if changed:
                    save_pf(pf)
                    st.toast("✅ مدير المحفظة حدّث الأرقام وبلّغ الفريق", icon="📋")
                st.caption("الوقف والهدف بيتحسبوا لوحدهم من الدعم/المقاومة، وتقدر تعدلهم من الجدول. "
                           "التنبيهات (🛑 وقف · ⚠️ قرب الوقف · 🏁 هدف · كل 5% مكسب/خسارة) شغالة طول ما المنصة مفتوحة.")
            else:
                st.info("المحفظة فاضية. اكتب في الشات مثلًا: **اشتريت 50 سولانا بسعر 180** "
                        "أو سجّل من تحت.")
            with st.expander("➕ سجّل شراء/بيع يدوي"):
                with st.form("pf_manual", clear_on_submit=True):
                    f1, f2 = st.columns(2)
                    side = f1.radio("العملية", ["buy", "sell"], horizontal=True,
                                    format_func=lambda x: "🟢 شراء" if x == "buy" else "🔴 بيع")
                    sym = f2.text_input("الأصل", placeholder="SOL أو سولانا أو GOLD")
                    f3, f4 = st.columns(2)
                    qty = f3.number_input("الكمية", min_value=0.0, value=0.0, format="%.8g")
                    price = f4.number_input("السعر (فاضي = سعر السوق)", min_value=0.0, value=0.0, format="%.8g")
                    if st.form_submit_button("💾 سجّل", use_container_width=True) and sym.strip() and qty > 0:
                        try:
                            key = pfm.find_coin(pfm.normalize(sym)) or sym.strip().upper()
                            px = price or team.price_now(key)
                            if not px:
                                raise ValueError("مش قادر أجيب سعر السوق، اكتب السعر")
                            msg = pfm.record(pf, pfm.TradeCmd(side, key, qty, px), px)
                            pf.setdefault("chat", []).append({"role": "assistant", "member": "manager",
                                                              "content": f"✅ {msg}\n\n📣 بلّغت الفريق."})
                            save_pf(pf)
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
            if held:
                with st.expander("🗑️ امسح مركز"):
                    d1, d2 = st.columns([2, 1])
                    gone = d1.selectbox("المركز", held, key="pf_del_sym", label_visibility="collapsed")
                    if d2.button("امسح", use_container_width=True, key="pf_del"):
                        pf["positions"].pop(gone, None)
                        save_pf(pf)
                        st.rerun()
            if cloud.CLOUD:
                with st.expander("💾 احفظ/استرجع المحفظة (أونلاين)"):
                    st.caption("أونلاين المحفظة بتتمسح لو قفلت الصفحة. نزّلها ملف وارفعها تاني.")
                    st.download_button("⬇️ نزّل المحفظة", json.dumps({k: v for k, v in pf.items() if k != "chat"},
                                                                     ensure_ascii=False, indent=2),
                                       "nexus_portfolio.json", "application/json", use_container_width=True)
                    up = st.file_uploader("ارفع ملف محفظة", type="json", key="pf_up")
                    if up is not None and st.button("استرجع", key="pf_restore"):
                        data = json.loads(up.getvalue().decode("utf-8"))
                        new = pfm.empty()
                        new.update({k: data[k] for k in ("positions", "history", "realized") if k in data})
                        new["chat"] = pf.get("chat", [])
                        save_pf(new)
                        st.rerun()

        portfolio_panel()

    with col_chat:
        names = {team.ALL: "👥 الفريق كله", **{mid: f"{m.emoji} {m.name}" for mid, m in team.MEMBERS.items()}}
        chosen = st.radio("بتكلم مين؟", [team.ALL] + team.ORDER, horizontal=True, key="team_to",
                          format_func=names.get, label_visibility="collapsed")
        q = st.columns(3)
        preset = None
        for col, txt in zip(q, ["السوق عامل إيه النهارده؟", "محفظتي عاملة إيه؟", "أشتري سولانا دلوقتي؟"]):
            if col.button(txt, use_container_width=True, key=f"team_q_{txt}"):
                preset = txt
        box = st.container(height=640)
        with box:
            if not chat:
                with st.chat_message("assistant", avatar="📋"):
                    st.markdown(
                        "**📋 مدير المحفظة**\n\nأهلًا يا HOSS 👋 إحنا فريقك: 🎯 محلل الصفقات، 🛡️ محلل المخاطر، "
                        "💰 المستشار المالي، وأنا 📋 مدير المحفظة.\n\n"
                        "- قولّي **اشتريت 50 سولانا بسعر 180** وأنا أسجلها وأبلّغ الكل، وهنراقبها وننبهك.\n"
                        "- **بعت 20 SOL بـ 210** وأنا أحسبلك الربح.\n"
                        "- اسأل الفريق كله أو اختار حد معين من فوق، أو ناديه باسمه: **يا محلل المخاطر السوق فيه خطر؟**"
                    )
            for m in chat:
                if m["role"] == "user":
                    with st.chat_message("user", avatar="🧑"):
                        to = m.get("to", team.ALL)
                        st.markdown(f"<span style='opacity:.6;font-size:12px'>← {names.get(to, '')}</span>\n\n{m['content']}",
                                    unsafe_allow_html=True)
                else:
                    mem = team.MEMBERS.get(m.get("member"), team.MEMBERS["manager"])
                    with st.chat_message("assistant", avatar=mem.emoji):
                        st.markdown(f"**{mem.emoji} {mem.name}**\n\n{m['content']}")
        prompt = st.chat_input("اكتب للفريق... (مثلًا: اشتريت 50 سولانا بسعر 180)", key="team_in") or preset
        c1, c2 = st.columns([3, 1])
        c1.caption("⚠️ الفريق بيحلل وبيقترح بس، ومش بينفذ صفقات. ده مش نصيحة مالية، والقرار قرارك.")
        if chat and c2.button("🧹 امسح الشات", use_container_width=True, key="team_clear"):
            pf["chat"] = []
            save_pf(pf)
            st.rerun()
        if prompt:
            history = list(chat)
            chat.append({"role": "user", "content": prompt, "to": chosen})
            with box:
                with st.chat_message("user", avatar="🧑"):
                    st.markdown(prompt)
                with st.spinner("الفريق بيفكر ويراجع الأسعار..."):
                    res = team.handle(prompt, chosen, history, pf, tf, capital, risk, brain)
            for mid, txt in res.replies:
                chat.append({"role": "assistant", "member": mid, "content": txt})
            del chat[:-80]
            save_pf(pf)
            st.rerun()

if tab_live:
    c1, c2 = st.columns([2, 1])
    live_sym = c1.selectbox("الأصل", ALL_SYMBOLS, format_func=label, key="live_sym")
    live_tf = c2.selectbox("الفريم", list(TIMEFRAMES), index=list(TIMEFRAMES).index("1h"),
                           format_func=lambda k: TIMEFRAMES[k], key="live_tf")
    src = st.radio("مصدر الشارت", ["⚡ لحظي من Binance", "🛠️ TradingView (أدوات رسم ومؤشرات)"], horizontal=True,
                   help="اللحظي بيتحرك مع كل صفقة في السوق. TradingView فيه أدوات رسم بس أسعاره في النسخة المجانية ممكن تبقى متأخرة.")
    if src.startswith("⚡"):
        live_chart(live_sym, live_tf, height=700)
    else:
        st.caption("نسخة TradingView المجانية أحيانًا بتعرض \"بيانات استرشادية\" (متأخرة شوية). للسعر اللحظي اختار \"لحظي من Binance\".")
        components.html(widget_html(live_sym, live_tf, height=780), height=790)

PHONE_GUIDE = """
إشعار المتصفح بيشتغل **بس والمنصة مفتوحة**. عشان التليفون **يرن ويطلعلك إشعار وهو في جيبك** حتى لو المنصة والكمبيوتر مقفولين،
بنستخدم **بوت تليجرام باسم NEXUS_TRADE**. البوت مبيرغيش: كل رسالة = **قرار واحد في سطر**:

`★ SOL — وقت شراء (NX 85 · ساعة) | 55.23`
`▼ BTC — لو معاك بيع · لو مش معاك استنى (NX 76 · ساعة) | 43,972.18`

**الأسهل (خطوتين، من غير ما تعمل أي بوت):**
1. نزّل تطبيق **ntfy** من Google Play.
2. افتحه ← **+** ← اكتب **اسم القناة السري** بتاعك ← **Subscribe**.
   (الاسم مش مكتوب هنا عشان المنصة عامة؛ هو محفوظ في GitHub ← Settings ← Secrets ← `NX_NTFY_TOPIC`.)

خلاص: كل 10 دقايق لو فيه قرار هيرن تليفونك بإشعار عنوانه NEXUS_TRADE.

**أو بوت تليجرام باسمك (اختياري، 3 دقايق):**
1. في تليجرام افتح **@BotFather** ← ابعت `/newbot` ← الاسم: `NEXUS_TRADE` ← اليوزر: أي اسم ينتهي بـ `bot` (مثلاً `NexusTradeHoss_bot`).
2. هيديك **توكن** (سطر طويل). افتح البوت الجديد ودوس **Start**.
3. على GitHub: ريبو **nexus-trade** ← **Settings** ← **Secrets and variables** ← **Actions** ← **New repository secret**:
   الاسم `NX_TELEGRAM_TOKEN` والقيمة التوكن.
4. خلاص. أول ما يشتغل (كل 10 دقايق) هيبعتلك «✅ NEXUS_TRADE متوصل»، وبعدها القرارات بس.

اختياري في نفس الصفحة ← **Variables**: `NX_WATCH` = عملاتك (مثلاً `BTC,ETH,SOL,PEPE`) و`NX_MIN_CONF` = أقل قوة إشارة (افتراضي 70).
"""

if tab_alerts:
    st.subheader("🚨 التنبيهات الذكية")
    st.markdown(
        "اختار العملات اللي بتتابعها، وLi هيفحصها **كل دقيقة** طول ما المنصة مفتوحة. "
        "أول ما يحصل حاجة مهمة هيظهرلك **بانر أحمر** فوق + **إشعار على المتصفح** + **صوت**، "
        "وفيه: العملة، نوع التنبيه، والسعر الحالي."
    )
    with st.expander("📱 عايز الإشعارات تيجي على الفون زي فيسبوك وانستجرام (والمنصة مقفولة)؟", expanded=True):
        st.markdown(PHONE_GUIDE)
    components.html(notify_ui.enable_html(), height=60)
    scfg = smart_cfg()
    with st.form("smart_form"):
        options = list(dict.fromkeys(ALL_SYMBOLS + [x for x in scfg["symbols"] if x not in ALL_SYMBOLS]))
        s_syms = st.multiselect("العملات اللي بتتابعها", options, default=scfg["symbols"], format_func=label)
        s_extra = st.text_input("عملات تانية مش في القايمة (مفصولة بفاصلة)", placeholder="PEPE, SUI, ARB")
        s_kinds = st.multiselect("نبهني على", list(smart_alerts.KINDS), default=scfg["kinds"],
                                 format_func=lambda k: smart_alerts.KINDS[k])
        k1, k2, k3 = st.columns(3)
        s_pct = k1.number_input("الحركة الحادة (%)", 0.5, 20.0, float(scfg["drop_pct"]), 0.5,
                                help="نزول أو طلوع بالنسبة دي أو أكتر يعتبر حركة حادة.")
        s_min = k2.selectbox("خلال", [5, 10, 15, 30, 60], index=[5, 10, 15, 30, 60].index(int(scfg["drop_minutes"]))
                             if int(scfg["drop_minutes"]) in [5, 10, 15, 30, 60] else 2, format_func=lambda m: f"{m} دقيقة")
        s_tf = k3.selectbox("فريم الدعم/المقاومة/RSI/الصفقات", ["15m", "30m", "1h", "4h", "1d"],
                            index=["15m", "30m", "1h", "4h", "1d"].index(scfg["structure_tf"])
                            if scfg["structure_tf"] in ["15m", "30m", "1h", "4h", "1d"] else 2,
                            format_func=lambda k: TIMEFRAMES[k])
        k4, k5, k6 = st.columns(3)
        s_atr = k4.number_input("قرب المقاومة: أقل من كام ATR", 0.5, 5.0, float(scfg["resistance_atr"]), 0.5)
        s_conf = k5.slider("أقل ثقة لفرصة الصفقة", 50, 95, int(scfg["min_confidence"]), 5)
        s_sound = k6.toggle("🔊 صوت مع التنبيه", value=bool(scfg.get("sound", True)))
        s_saved = st.form_submit_button("💾 احفظ وابدأ المراقبة", type="primary")
    if s_saved:
        extra_syms = [x.strip().upper() for x in s_extra.split(",") if x.strip()]
        bad = []
        for x in extra_syms:
            try:
                smart_alerts.resolve(x)
            except ValueError:
                bad.append(x)
        syms_all = list(dict.fromkeys(s_syms + [x for x in extra_syms if x not in bad]))
        save_smart_cfg(scfg | {"symbols": syms_all, "kinds": s_kinds, "drop_pct": s_pct, "drop_minutes": s_min,
                               "structure_tf": s_tf, "resistance_atr": s_atr, "min_confidence": s_conf,
                               "sound": s_sound})
        if bad:
            st.warning("مفهمتش الرموز دي: " + "، ".join(bad))
        st.success(f"✅ اتحفظ. Li بيراقب {len(syms_all)} عملة دلوقتي.")
        st.rerun()
    if cloud.CLOUD:
        st.caption("💡 اختيارك بيتحفظ في رابط الصفحة. اعمل للصفحة Bookmark أو ثبّتها كتطبيق عشان يفضل محفوظ.")
    st.caption(f"⏱️ آخر فحص: {st.session_state.get('smart_last', 'لسه')} · التنبيهات بتشتغل والمنصة مفتوحة (حتى لو التاب في الخلفية).")
    feed = st.session_state.get("smart_feed", [])
    if feed:
        with st.expander(f"📜 سجل التنبيهات ({len(feed)})", expanded=True):
            st.markdown(notify_ui.banner_html(feed), unsafe_allow_html=True)
    st.divider()
    if cloud.CLOUD:
        st.subheader("🔔 تنبيهات الحركات الشاذة")
        st.info("إشعارات الفون بتشتغل من GitHub كل 10 دقايق (شوف الخطوات فوق في 📱)، "
                "عشان توكن البوت بتاعك ميتحفظش على سيرفر المنصة العام.")
    else:
        st.subheader("🔔 تنبيهات الحركات الشاذة")
        cfg = alerts_mod.load_config()
        st.markdown(
            "Li بيراقب السوق ويبعتلك لو حصل: **طلوع أو نزول مفاجئ**، **حجم تداول غير طبيعي**، "
            "**RSI دخل تشبع**، **كسر دعم أو اختراق مقاومة**، أو **صفقة جديدة بثقة عالية**."
        )
        with st.form("alerts_form"):
            syms = st.multiselect("الأصول اللي يراقبها", ALL_SYMBOLS, default=[x for x in cfg["symbols"] if x in ALL_SYMBOLS],
                                  format_func=label)
            a1, a2 = st.columns(2)
            atf = a1.selectbox("فريم المراقبة", ["1m", "5m", "15m", "30m", "1h"], index=["1m", "5m", "15m", "30m", "1h"].index(cfg["timeframe"]) if cfg["timeframe"] in ["1m", "5m", "15m", "30m", "1h"] else 1,
                               format_func=lambda k: TIMEFRAMES[k])
            sens = a2.select_slider("الحساسية", ["عالية", "متوسطة", "قليلة"], value="متوسطة",
                                    help="عالية = تنبيهات أكتر. قليلة = الحاجات الكبيرة بس.")
            st.markdown("**تليجرام** (اختياري)")
            t1, t2 = st.columns(2)
            token = t1.text_input("Bot Token", value=cfg.get("telegram_token", ""), type="password")
            chat = t2.text_input("Chat ID", value=cfg.get("telegram_chat_id", ""),
                                 help="سيبه فاضي ودوس 'هات الـ Chat ID' بعد ما تبعت أي رسالة للبوت.")
            ntfy = st.text_input("أو اسم قناة ntfy (اختياري)", value=cfg.get("ntfy_topic", ""))
            saved = st.form_submit_button("💾 احفظ الإعدادات", type="primary")
        if saved:
            mult = {"عالية": 2.0, "متوسطة": 3.0, "قليلة": 4.0}[sens]
            cfg.update({"symbols": syms, "timeframe": atf, "spike_atr": mult, "volume_mult": mult,
                        "telegram_token": token.strip(), "telegram_chat_id": chat.strip(), "ntfy_topic": ntfy.strip()})
            alerts_mod.save_config(cfg)
            st.success("اتحفظ ✅")
        b1, b2, b3 = st.columns(3)
        if b1.button("🆔 هات الـ Chat ID", disabled=not cfg.get("telegram_token")):
            try:
                cid = alerts_mod.telegram_chat_id(cfg["telegram_token"])
            except Exception as e:  # noqa: BLE001
                st.error(f"مقدرتش أوصل للبوت: {e}")
            else:
                if cid:
                    cfg["telegram_chat_id"] = cid
                    alerts_mod.save_config(cfg)
                    st.success(f"لقيته واتحفظ: {cid}")
                else:
                    st.warning("ابعت أي رسالة للبوت بتاعك على تليجرام الأول، وبعدين دوس تاني.")
        if b2.button("📨 ابعت تنبيه تجربة"):
            try:
                sent = alerts_mod.notify(cfg, "ده تنبيه تجربة. لو وصلك يبقى كله تمام 👌")
            except Exception as e:  # noqa: BLE001
                st.error(f"الإرسال فشل: {e}")
            else:
                st.success("اتبعت على: " + "، ".join(sent)) if sent else st.warning("مفيش قناة متظبطة لسه.")
        if b3.button("🔍 افحص السوق دلوقتي"):
            with st.spinner("بفحص..."):
                new, errs = alerts_mod.check_once(cfg)
            if new:
                for al in new:
                    st.toast(al.text)
                    st.info(al.text)
            else:
                st.success("مفيش حاجة شاذة جديدة دلوقتي.")
            for e in errs:
                st.caption(f"تعذّر {e}")
        st.info("عشان التنبيهات توصلك على الموبايل وإنت مش فاتح التطبيق: شغّل **run_alerts.bat** وسيبه شغال. "
                "هيبعت التنبيهات الذكية اللي فوق كمان (نفس العملات) على تليجرام/ntfy.")

if tab1:
    st.subheader("حلل أصل واحد")
    sym = st.selectbox("اختار الأصل", ALL_SYMBOLS, format_func=label)
    custom = st.text_input("أو اكتب رمز أي عملة رقمية", placeholder="مثلاً: SUI")
    target = custom.strip() or sym  # بيحلل أول ما تختار، من غير زرار

    try:
        a0 = analyze(target, tf)
    except Exception as e:  # noqa: BLE001
        a0 = None
        st.error(f"حصلت مشكلة في جلب الأسعار: {e}")
    if a0 is not None:
        left, right = st.columns([5, 2])
        with left:  # الشارت لحظي لوحده (WebSocket)، فمش محتاج يتعاد
            live_chart(target, tf, a0, build_setup(a0, capital, risk), height=700)
        with right:

            @st.fragment(run_every=REFRESH_ANALYSIS)
            def analysis_panel():
                """الأرقام بتتحدث لوحدها كل شوية."""
                try:
                    a = analyze(target, tf)
                except Exception as e:  # noqa: BLE001
                    st.warning(f"مستني الأسعار... ({e})")
                    return
                setup = build_setup(a, capital, risk)
                m1, m2 = st.columns(2)
                m1.metric(a.symbol, fmt(a.price), f"{a.change_pct:+.1f}%", help="التغيّر في آخر 10 شموع على الفريم اللي مختاره")
                m2.metric("الاتجاه", a.trend)
                m3, m4 = st.columns(2)
                m3.metric("RSI", f"{a.rsi:.0f}")
                m4.metric("التقييم", a.score_label, f"{a.score:+d} من 100", delta_color="off")
                with st.container(border=True):
                    st.markdown("##### 🎯 الصفقة")
                    if setup:
                        st.progress(setup.confidence / 100, text=f"ثقة {setup.confidence}/100 ({conf_label(setup.confidence)})")
                        st.markdown(
                            f"**{setup.kind}**\n\n"
                            f"- دخول: **{fmt(setup.entry)}**\n"
                            f"- وقف: <span class='nx-down'>{fmt(setup.stop)}</span> (-{setup.stop_pct:.1f}%)\n"
                            f"- هدف 1: <span class='nx-up'>{fmt(setup.target1)}</span>\n"
                            f"- هدف 2: <span class='nx-up'>{fmt(setup.target2)}</span>\n"
                            f"- العائد/المخاطرة: **1 : {setup.rr:.1f}**\n"
                            f"- الكمية: **{setup.quantity:.6g}** (≈ {setup.position_value:,.0f}$)",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.caption("مفيش صفقة مناسبة دلوقتي. عدم الدخول قرار برضه 👌")
                with st.container(border=True):
                    st.markdown("##### 📝 ملاحظات Li")
                    st.markdown(f"الدعم **{fmt(a.support)}** · المقاومة **{fmt(a.resistance)}**")
                    st.markdown("\n".join(f"- {n}" for n in a.notes))
                    st.caption(f"⚡ بيتحدث لوحده · آخر تحديث {datetime.now():%H:%M:%S}")

            analysis_panel()

if tab2:
    st.subheader("📈 السوق: أنهي أصول تستاهل المراقبة؟")
    st.caption("الأسعار دي لحظية من Binance وبتتحرك لوحدها. وتحتها تحليل Li لكل أصل.")
    components.html(market_board_html(watch, view_mode()), height=board_height(watch))

    @st.fragment(run_every=REFRESH_LISTS)
    def market_table():
        with st.spinner("بحلل السوق..."):
            ideas, errors = suggest(watch, tf)
        icons = {BUY: "🟢", WAIT: "🟡", AVOID: "🔴"}
        rows = [{
            "الأصل": label(i.analysis.symbol), "السعر": i.analysis.price,
            "التغير %": round(i.analysis.change_pct, 2), "الاتجاه": i.analysis.trend,
            "RSI": round(i.analysis.rsi), "القوة": i.analysis.score,
            "الإشارة": f"{icons.get(i.verdict, '⚪')} {i.verdict}",
        } for i in ideas]
        st.dataframe(
            rows, hide_index=True, use_container_width=True,
            column_config={
                "السعر": st.column_config.NumberColumn(format="%.6g"),
                "التغير %": st.column_config.NumberColumn(format="%+.2f%%"),
                "RSI": st.column_config.NumberColumn(format="%d"),
                "القوة": st.column_config.ProgressColumn(min_value=-100, max_value=100, format="%+d"),
            },
        )
        with st.expander("ليه؟ (السبب لكل أصل)"):
            for i in ideas:
                st.markdown(f"{icons.get(i.verdict, '⚪')} **{label(i.analysis.symbol)}**: {i.reason}")
        for e in errors:
            st.caption(f"تعذّر تحميل {e}")
        st.caption(f"⚡ بيتحدث لوحده كل دقيقة · آخر تحديث {datetime.now():%H:%M:%S}")

    market_table()

if tab3:
    st.subheader("صفقات شراء جاهزة بالأرقام")
    st.caption(f"محسوبة على رأس مال {capital:,.0f}$ وخسارة قصوى {risk}% في الصفقة.")

    @st.fragment(run_every=REFRESH_LISTS)
    def setups_list():
        with st.spinner("بدوّر على صفقات..."):
            setups, errors = find_setups(watch, tf, capital, risk, min_conf)
        st.caption(f"⚡ بيدوّر لوحده كل دقيقة · آخر تحديث {datetime.now():%H:%M:%S}")
        if not setups:
            st.info("مفيش صفقات مناسبة دلوقتي. ودي حاجة كويسة: عدم الدخول قرار برضه 👌")
        for n, s in enumerate(setups):
            a = s.analysis
            with st.container(border=True):
                st.markdown(f"### {label(a.symbol)} · {s.kind}")
                st.progress(s.confidence / 100, text=f"درجة الثقة: {s.confidence}/100 ({conf_label(s.confidence)})")
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("الدخول", fmt(s.entry))
                c2.metric("وقف الخسارة", fmt(s.stop), f"-{s.stop_pct:.1f}%", delta_color="inverse")
                c3.metric("الهدف 1", fmt(s.target1))
                c4.metric("الهدف 2", fmt(s.target2))
                st.markdown(
                    f"- العائد/المخاطرة: **1 : {s.rr:.1f}**\n"
                    f"- اشتري حوالي **{s.quantity:.6g}** وحدة (قيمتها {s.position_value:,.0f}$)\n"
                    f"- لو الوقف ضرب هتخسر حوالي **{s.risk_amount:,.2f}$**\n"
                    f"- طريقة التنفيذ: {s.how_to}\n"
                    "- لما يوصل الهدف 1: بيع نص الكمية وحرّك الوقف لسعر الدخول."
                )
                with st.expander("الفلاتر اللي الصفقة عدّت عليها"):
                    for c in s.checks:
                        mark = "✅" if c.passed else ("➖" if c.passed is None else "❌")
                        st.markdown(f"{mark} {c.name} ({c.weight} نقطة)")
                with st.expander("📈 الشارت (لحظي)", expanded=n == 0):
                    live_chart(a.symbol, a.timeframe, a, s, height=480)
                for w in s.warnings:
                    st.warning(w)
        for e in errors:
            st.caption(f"تعذّر تحميل {e}")

    setups_list()

if tab5:
    st.subheader("لو كنا مشينا على الأداة زمان، كانت هتعمل إيه؟")
    st.caption(
        "بنعيد تشغيل الأداة على البيانات القديمة ونحسب نسبة النجاح الحقيقية. "
        "الأداء في الماضي مش ضمان للمستقبل، بس بيديك فكرة صادقة."
    )
    bt_syms = st.multiselect("الأصول", ALL_SYMBOLS, default=["GOLD", "BTC", "ETH"], format_func=label)
    if st.button("ابدأ الاختبار", type="primary"):
        rows, curves = [], {}
        for sym_ in bt_syms:
            with st.spinner(f"بختبر {label(sym_)}..."):
                try:
                    rep = backtest(sym_, tf, min_conf)
                except Exception as e:  # noqa: BLE001
                    st.caption(f"تعذّر {sym_}: {e}")
                    continue
            rows.append({
                "الأصل": label(sym_), "عدد الصفقات": rep.count,
                "نسبة النجاح %": round(rep.win_rate), "متوسط الصفقة (R)": round(rep.avg_r, 2),
                "المجموع (R)": round(rep.total_r, 1),
                "Profit Factor": round(min(rep.profit_factor, 99), 2),
                "أكبر نزول (R)": round(rep.max_drawdown_r, 1),
                "أطول خسارات ورا بعض": rep.max_losing_streak,
            })
            if rep.count:
                curves[label(sym_)] = rep.equity
        if rows:
            st.dataframe(rows, hide_index=True, use_container_width=True)
            if curves:
                st.markdown("##### 📈 منحنى الرصيد (بالـ R بعد كل صفقة)")
                st.line_chart(pd.DataFrame({k: pd.Series(v) for k, v in curves.items()}))
            st.caption(
                "Profit Factor = المكاسب ÷ الخسائر (فوق 1.5 كويس). أكبر نزول = أسوأ فترة خسارة من القمة، "
                "اعرفها عشان متتخضش لما تحصل."
            )
            st.info(
                "R = اللي كنت مستعد تخسره في الصفقة. لو خاطرت بـ 10$ في كل صفقة، "
                "فـ +5R معناها مكسب 50$ تقريبًا. المهم إن متوسط الصفقة يبقى موجب، "
                "حتى لو نسبة النجاح أقل من 60%."
            )

if tab4:
    st.markdown(
        """
**أسهل طريقة:** كلم Li في أول تبويب، واكتب زي ما بتتكلم: "حلل الذهب"، "فيه صفقات؟"، "نسبة نجاح البترول".
وعلى الموبايل تقدر تدوس على المايك في الكيبورد وتتكلم بصوتك بدل الكتابة.

**الخطوات ببساطة:**
1. **حلل:** اختار أصل واعرف هو طالع ولا نازل.
2. **اقتراحات:** شوف القائمة كلها مرتبة. 🟢 تستاهل تبص عليها، 🟡 استنى، 🔴 ابعد.
3. **الصفقات:** كل صفقة ليها درجة ثقة من 100. خد الأرقام الجاهزة (دخول، وقف، أهداف، كمية) ونفذها **بنفسك** على منصتك.

**قواعد لازم تمشي عليها:**
- كل صفقة لازم يبقى ليها وقف خسارة. من غير استثناء.
- متخاطرش بأكتر من 1% من فلوسك في الصفقة.
- مفيش صفقة؟ متدخلش. الصبر جزء من الشغل.
- سجّل كل صفقة (ليه دخلت، وإيه اللي حصل) عشان تتعلم.

**عن نسبة النجاح:** مفيش أداة بتكسب 100%، وأي حد يوعدك بكده متصدقوش.
"درجة الثقة" معناها الصفقة عدّت كام فلتر، مش إنها مضمونة. نسبة النجاح الحقيقية تشوفها في تبويب "اختبار تاريخي".
المكسب بييجي من إن صفقاتك الكسبانة أكبر من الخسرانة، مش من إنك متخسرش أبدًا.

**مصطلحات:**
- **Spot:** بتشتري الأصل نفسه بفلوسك، من غير رافعة ولا بيع على المكشوف.
- **وقف الخسارة (Stop Loss):** السعر اللي لو وصله بتخرج وتقبل الخسارة الصغيرة.
- **RSI:** فوق 70 يعني طالع بزيادة، تحت 30 يعني نازل بزيادة.
- **الدعم / المقاومة:** أماكن السعر بيقف عندها كتير من تحت / من فوق.

**ملاحظة:** أسعار الذهب والفضة والبترول جاية من عقود الـ Futures على Yahoo كمؤشر قريب جدًا من السعر الفوري،
فممكن تلاقي فرق بسيط عن السعر في منصتك. استخدم المستويات كمناطق تقريبية.
"""
    )
