"""الواجهة: افتحها بالأمر  streamlit run app.py"""

from datetime import datetime

import streamlit as st

from trade_agent.analyzer import analyze
from trade_agent.backtest import backtest
from trade_agent.confidence import label as conf_label
from trade_agent.assets import COMMODITIES, POPULAR_CRYPTO, default_watchlist
from trade_agent.charts import price_chart
from trade_agent.data import TIMEFRAMES, clear_cache
from trade_agent.ideas import AVOID, BUY, WAIT, suggest
from trade_agent.jarvis import HELP_TEXT, ollama_models, respond
from trade_agent.setups import build_setup, find_setups

st.set_page_config(page_title="جارفيس - مساعد التداول", page_icon="🤖", layout="wide", initial_sidebar_state="collapsed")
st.markdown(
    "<style>body, .stApp, .stMarkdown, p, li, label, h1, h2, h3 {direction: rtl; text-align: right;}</style>",
    unsafe_allow_html=True,
)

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


def fmt(x: float) -> str:
    return f"{x:,.2f}" if x >= 1 else f"{x:.6g}"


st.title("🤖 جارفيس · مساعد التداول (Spot)")
with st.expander("⚠️ تنبيه مهم قبل ما تبدأ"):
    st.warning(DISCLAIMER)

with st.sidebar:
    st.header("⚙️ الإعدادات")
    tf = st.selectbox("الفريم الزمني", list(TIMEFRAMES), index=2, format_func=lambda k: TIMEFRAMES[k])
    st.caption("نصيحة: ابدأ بالفريم اليومي، أهدى وأوضح.")
    capital = st.number_input("رأس المال ($)", min_value=10.0, value=1000.0, step=100.0)
    risk = st.slider("أقصى خسارة في الصفقة (% من رأس المال)", 0.5, 3.0, 1.0, 0.5)
    st.caption("المبتدئ يفضل يخليها 1% أو أقل.")
    min_conf = st.slider("أقل درجة ثقة للصفقات", 50, 95, 65, 5)
    st.caption("كل ما ترفعها، الصفقات تقل بس تبقى أقوى.")
    st.divider()
    if st.button("🔄 حدّث الأسعار دلوقتي"):
        clear_cache()
    auto = st.checkbox("تحديث تلقائي كل دقيقة (لتبويب التحليل)")
    st.divider()
    models = ollama_models()
    if models:
        default = next((i for i, m in enumerate(models) if "qwen" in m.lower()), 0)
        llm = st.selectbox("🧠 عقل جارفيس للأسئلة العامة (Ollama)", models, index=default)
    else:
        llm = None
        st.caption("🧠 Ollama مش شغال، فجارفيس هيرد على أوامر التداول بس.")
    extra = st.text_input("عملات إضافية (مفصولة بفاصلة)", placeholder="PEPE, ARB, SUI")

watch = default_watchlist() + [s.strip().upper() for s in extra.split(",") if s.strip()]

tab0, tab1, tab2, tab3, tab5, tab4 = st.tabs(
    ["🤖 جارفيس", "🔍 1. حلل أصل", "💡 2. اقتراحات", "🎯 3. الصفقات", "📊 4. اختبار تاريخي", "📚 ازاي أستخدمها"]
)

with tab0:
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
            for j, (ca, cs) in enumerate(m.get("charts", [])):
                st.plotly_chart(price_chart(ca, cs), use_container_width=True, key=f"jc_{i}_{j}")
    prompt = st.chat_input("اكتب لجارفيس... (مثلًا: حلل الفضة)") or preset
    if prompt:
        st.session_state.chat.append({"role": "user", "content": prompt})
        with st.spinner("جارفيس بيفكر..."):
            history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat[:-1]]
            r = respond(prompt, tf, capital, risk, min_conf, history, llm)
        charts = [(r.analysis, r.setup)] if r.analysis is not None else []
        charts += r.extra_charts
        st.session_state.chat.append({"role": "assistant", "content": r.text, "charts": charts})
        st.rerun()
    if len(st.session_state.chat) > 1 and st.button("🧹 امسح المحادثة"):
        del st.session_state["chat"]
        st.rerun()

with tab1:
    st.subheader("حلل أصل واحد")
    sym = st.selectbox("اختار الأصل", ALL_SYMBOLS, format_func=label)
    custom = st.text_input("أو اكتب رمز أي عملة رقمية", placeholder="مثلاً: SUI")
    if st.button("حلل", type="primary"):
        st.session_state["target"] = custom.strip() or sym

    @st.fragment(run_every=60 if auto else None)
    def show_analysis():
        target = st.session_state.get("target")
        if not target:
            return
        if auto:
            clear_cache()
        with st.spinner("بجيب الأسعار من السوق وبحلل..."):
            try:
                a = analyze(target, tf)
            except Exception as e:  # noqa: BLE001
                st.error(f"حصلت مشكلة في جلب الأسعار: {e}")
                return
        setup = build_setup(a, capital, risk)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("السعر الحالي", fmt(a.price), f"{a.change_pct:+.1f}%")
        c2.metric("الاتجاه", a.trend)
        c3.metric("RSI", f"{a.rsi:.0f}")
        c4.metric("التقييم", f"{a.score_label} ({a.score})")
        st.caption(f"آخر تحديث: {datetime.now():%H:%M:%S}")
        st.plotly_chart(price_chart(a, setup), use_container_width=True)
        st.markdown("\n".join(f"- {n}" for n in a.notes))
        if setup:
            st.success(
                f"فيه صفقة {setup.kind} (ثقة {setup.confidence}/100): دخول {fmt(setup.entry)} · "
                f"وقف {fmt(setup.stop)} · هدف {fmt(setup.target1)}. تفاصيلها في تبويب الصفقات."
            )

    show_analysis()

with tab2:
    st.subheader("أنهي أصول تستاهل المراقبة؟")
    st.caption("بيلف على قائمة المراقبة ويرتبها من الأحسن للأسوأ.")
    if st.button("هات الاقتراحات", type="primary"):
        with st.spinner("بحلل القائمة كلها..."):
            ideas, errors = suggest(watch, tf)
        icons = {BUY: "🟢", WAIT: "🟡", AVOID: "🔴"}
        for i in ideas:
            a = i.analysis
            st.markdown(
                f"{icons.get(i.verdict, '⚪')} **{label(a.symbol)}** · {i.verdict} · "
                f"السعر {fmt(a.price)} · الاتجاه {a.trend}\n\n> {i.reason}"
            )
        for e in errors:
            st.caption(f"تعذّر تحميل {e}")

with tab3:
    st.subheader("صفقات شراء جاهزة بالأرقام")
    st.caption(f"محسوبة على رأس مال {capital:,.0f}$ وخسارة قصوى {risk}% في الصفقة.")
    if st.button("دوّر على صفقات", type="primary"):
        with st.spinner("بدوّر..."):
            setups, errors = find_setups(watch, tf, capital, risk, min_conf)
        if not setups:
            st.info("مفيش صفقات مناسبة دلوقتي. ودي حاجة كويسة: عدم الدخول قرار برضه 👌")
        for s in setups:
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
                with st.expander("📈 الشارت"):
                    st.plotly_chart(price_chart(a, s), use_container_width=True, key=f"chart_{a.symbol}")
                for w in s.warnings:
                    st.warning(w)
        for e in errors:
            st.caption(f"تعذّر تحميل {e}")

with tab5:
    st.subheader("لو كنا مشينا على الأداة زمان، كانت هتعمل إيه؟")
    st.caption(
        "بنعيد تشغيل الأداة على البيانات القديمة ونحسب نسبة النجاح الحقيقية. "
        "الأداء في الماضي مش ضمان للمستقبل، بس بيديك فكرة صادقة."
    )
    bt_syms = st.multiselect("الأصول", ALL_SYMBOLS, default=["GOLD", "BTC", "ETH"], format_func=label)
    if st.button("ابدأ الاختبار", type="primary"):
        rows = []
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
            })
        if rows:
            st.dataframe(rows, hide_index=True)
            st.info(
                "R = اللي كنت مستعد تخسره في الصفقة. لو خاطرت بـ 10$ في كل صفقة، "
                "فـ +5R معناها مكسب 50$ تقريبًا. المهم إن متوسط الصفقة يبقى موجب، "
                "حتى لو نسبة النجاح أقل من 60%."
            )

with tab4:
    st.markdown(
        """
**أسهل طريقة:** كلم جارفيس في أول تبويب، واكتب زي ما بتتكلم: "حلل الذهب"، "فيه صفقات؟"، "نسبة نجاح البترول".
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
