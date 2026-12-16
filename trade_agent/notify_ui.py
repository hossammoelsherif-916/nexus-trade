"""إشعارات المتصفح + صوت التنبيه (جوه المنصة).

الصفحة الأساسية (window.parent) من نفس الدومين، فبنشغّل الصوت والإشعار منها:
- الصوت: Web Audio (نغمة نازلة للخطر، طالعة للفرص). المتصفح محتاج ضغطة واحدة الأول عشان يسمح بالصوت.
- الإشعار: Notification API (ولو على الموبايل: عن طريق service worker لو موجود).
"""

import html
import json

_COMMON = """
<script>
(function () {
  var P = window.parent;
  P.__nexusAlerts = P.__nexusAlerts || {seen: {}};
  var S = P.__nexusAlerts;
  function ctx() {
    try {
      if (!S.audio) S.audio = new (P.AudioContext || P.webkitAudioContext)();
      if (S.audio.state === "suspended") S.audio.resume();
      return S.audio;
    } catch (e) { return null; }
  }
  function beep(level) {
    var a = ctx(); if (!a) return;
    var notes = level === "danger" ? [880, 660, 440] : (level === "good" ? [523, 659, 784] : [660, 660]);
    notes.forEach(function (f, i) {
      var o = a.createOscillator(), g = a.createGain(), t = a.currentTime + i * 0.18;
      o.type = level === "danger" ? "square" : "sine";
      o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
      o.connect(g); g.connect(a.destination); o.start(t); o.stop(t + 0.17);
    });
  }
  function icon() {
    var p = P.location.pathname.replace(/[^/]*$/, "");
    return P.location.origin + p + "app/static/icon-192.png";
  }
  function show(title, body, tag) {
    var N = P.Notification;
    if (!N || N.permission !== "granted") return;
    var opts = {body: body, tag: tag, icon: icon(), badge: icon(), renotify: true, dir: "rtl", lang: "ar"};
    try {
      var n = new N(title, opts);
      n.onclick = function () { try { P.focus(); n.close(); } catch (e) {} };
    } catch (e) {
      // الموبايل (أندرويد) مش بيسمح بـ new Notification، لازم service worker
      try {
        P.navigator.serviceWorker.getRegistration().then(function (r) { if (r) r.showNotification(title, opts); });
      } catch (e2) {}
    }
  }
  S.beep = beep; S.show = show;
  window.__nx = S;
})();
</script>
"""


def notifier_html(alerts: list[dict], sound: bool = True) -> str:
    """بيشغّل الصوت ويطلّع إشعار المتصفح للتنبيهات الجديدة (مرة واحدة لكل تنبيه)."""
    payload = json.dumps(alerts, ensure_ascii=False)
    return _COMMON + f"""
<script>
(function () {{
  var S = window.__nx, items = {payload}, play = {str(bool(sound)).lower()}, level = null;
  items.forEach(function (al) {{
    var id = al.key + "@" + al.at;
    if (S.seen[id]) return;
    S.seen[id] = 1;
    S.show(al.title + " · " + al.symbol, al.name + " · السعر الحالي " + al.price_str + "\\n" + al.text, al.key);
    if (al.level === "danger" || level === null || (level === "warn" && al.level === "good")) level = al.level;
  }});
  if (play && level) S.beep(level);
}})();
</script>
"""


def enable_html() -> str:
    """زرار تفعيل إشعارات المتصفح والصوت (المتصفح لازم ياخد إذن بضغطة منك)."""
    return _COMMON + """
<div dir="rtl" style="font-family:system-ui,'Segoe UI',Tahoma,sans-serif;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
  <button id="nx-en" style="background:#F0B90B;color:#0B0E11;border:0;border-radius:8px;padding:9px 16px;font-weight:700;cursor:pointer">
    🔔 فعّل إشعارات المتصفح والصوت</button>
  <button id="nx-test" style="background:#2B3139;color:#EAECEF;border:1px solid #474D57;border-radius:8px;padding:9px 14px;cursor:pointer">
    🔊 جرّب</button>
  <span id="nx-st" style="color:#B7BDC6;font-size:13px"></span>
</div>
<script>
(function () {
  var S = window.__nx, P = window.parent, st = document.getElementById("nx-st");
  function status() {
    var N = P.Notification;
    if (!N) { st.textContent = "المتصفح ده مش بيدعم الإشعارات، هتشتغل التنبيهات جوه المنصة والصوت بس."; return; }
    st.textContent = N.permission === "granted" ? "✅ الإشعارات شغالة" :
      (N.permission === "denied" ? "⛔ الإشعارات مقفولة من إعدادات المتصفح (افتحها من علامة القفل جنب العنوان)." : "الإشعارات لسه مش متفعلة.");
  }
  document.getElementById("nx-en").onclick = function () {
    S.beep("good");
    var N = P.Notification;
    if (N && N.permission === "default") N.requestPermission().then(status); else status();
  };
  document.getElementById("nx-test").onclick = function () {
    S.beep("danger");
    S.show("💥 نزول حاد · TEST", "ده تنبيه تجربة من NEXUS TRADE · لو شفته يبقى كله تمام 👌", "nx-test");
  };
  status();
})();
</script>
"""


ICONS = {"drop": "📉", "pump": "🚀", "support": "⬇️", "sell": "🔻", "rsi": "🌡️", "resistance": "🧱", "setup": "🎯"}
LEVEL_COLORS = {"danger": "#F6465D", "warn": "#F0B90B", "good": "#0ECB81"}


def _icon(al: dict) -> str:
    return ICONS.get(al.get("kind", ""), "🔔")


def banner_html(items: list[dict]) -> str:
    """سجل التنبيهات (في تاب التنبيهات): كل تنبيه أيقونة مستقلة جنبه + سطر واحد واضح."""
    rows = []
    for al in items:
        c = LEVEL_COLORS.get(al["level"], LEVEL_COLORS["warn"])
        rows.append(
            f'<div class="nxl-row"><div class="nxl-ic" style="--c:{c}">{_icon(al)}</div>'
            f'<div class="nxl-body"><div class="nxl-top"><b>{html.escape(al["symbol"])}</b>'
            f'<span class="nxl-tag" style="color:{c}">{html.escape(al["title"])}</span>'
            f'<span class="nxl-px">السعر الحالي: {html.escape(al["price_str"])}</span>'
            f'<span class="nxl-t">{html.escape(al.get("time", ""))}</span></div>'
            f'<div class="nxl-txt">{html.escape(al["text"])}</div></div></div>'
        )
    css = (
        "<style>.nxl{display:flex;flex-direction:column;gap:8px}"
        ".nxl-row{display:flex;gap:12px;align-items:flex-start;padding:10px 12px;border-radius:12px;"
        "background:linear-gradient(135deg,#1E2329,#181A20);border:1px solid #2B3139}"
        ".nxl-ic{flex:0 0 40px;height:40px;border-radius:50%;display:grid;place-items:center;font-size:19px;"
        "background:radial-gradient(circle at 30% 30%,color-mix(in srgb,var(--c) 35%,transparent),#0B0E11);"
        "box-shadow:0 0 0 1.5px var(--c),0 4px 14px color-mix(in srgb,var(--c) 30%,transparent)}"
        ".nxl-body{flex:1;min-width:0}.nxl-top{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;color:#EAECEF}"
        ".nxl-tag{font-size:13px;font-weight:600}.nxl-px{color:#B7BDC6;font-size:13px;direction:rtl}"
        ".nxl-t{color:#848E9C;font-size:12px;margin-inline-start:auto}"
        ".nxl-txt{color:#B7BDC6;font-size:13px;margin-top:3px;line-height:1.6}</style>"
    )
    return css + '<div dir="rtl" class="nxl">' + "".join(rows) + "</div>"


# ---------------- جرس التنبيهات (أيقونة مستقلة في ركن الشاشة) ----------------
# الكود بيتحط في الصفحة الأساسية نفسها (مش جوه الـ iframe) عشان يفضل شغال حتى لو Streamlit أعاد الرسم.
_BELL_JS = r"""
(function () {
  var P = window, D = document;
  if (P.NXBell && P.NXBell.v === 3) return;
  var css = `
#nxb{position:fixed;top:10px;left:58px;z-index:999990;font-family:system-ui,'Segoe UI',Tahoma,sans-serif;direction:rtl}
#nxb-btn{width:42px;height:42px;border-radius:50%;border:1px solid #3a3f47;cursor:pointer;display:grid;place-items:center;
  background:radial-gradient(circle at 30% 25%,#2B3139,#12151a);box-shadow:0 6px 18px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.06);
  transition:transform .15s, box-shadow .2s;position:relative;padding:0}
#nxb-btn:hover{transform:translateY(-1px);box-shadow:0 8px 22px rgba(240,185,11,.18),inset 0 1px 0 rgba(255,255,255,.08)}
#nxb-btn svg{width:21px;height:21px;fill:#F0B90B}
#nxb-btn.ring svg{animation:nxring 1.2s ease 2}
@keyframes nxring{0%,100%{transform:rotate(0)}15%{transform:rotate(18deg)}30%{transform:rotate(-16deg)}45%{transform:rotate(10deg)}60%{transform:rotate(-6deg)}}
#nxb-cnt{position:absolute;top:-4px;right:-4px;min-width:19px;height:19px;padding:0 5px;border-radius:10px;background:#F6465D;
  color:#fff;font-size:11px;font-weight:800;display:none;align-items:center;justify-content:center;box-shadow:0 0 0 2px #0B0E11}
#nxb-cnt.on{display:flex;animation:nxpulse 2s infinite}
@keyframes nxpulse{0%{box-shadow:0 0 0 2px #0B0E11,0 0 0 2px rgba(246,70,93,.6)}70%{box-shadow:0 0 0 2px #0B0E11,0 0 0 10px rgba(246,70,93,0)}100%{box-shadow:0 0 0 2px #0B0E11,0 0 0 2px rgba(246,70,93,0)}}
#nxb-pops{position:absolute;top:50px;left:0;display:flex;flex-direction:column;gap:8px}
.nxb-pop{display:flex;align-items:center;gap:8px;padding:4px 12px 4px 4px;border-radius:999px;cursor:pointer;direction:ltr;
  background:rgba(24,26,32,.92);backdrop-filter:blur(8px);border:1px solid #2B3139;box-shadow:0 8px 20px rgba(0,0,0,.4);
  animation:nxin .35s cubic-bezier(.2,.9,.3,1.2);transition:opacity .4s, transform .4s}
.nxb-pop.out{opacity:0;transform:translateX(-14px)}
.nxb-pop b{color:#EAECEF;font-size:12px;letter-spacing:.3px}
@keyframes nxin{from{opacity:0;transform:translateX(-20px) scale(.9)}to{opacity:1;transform:none}}
.nxb-ic{width:34px;height:34px;flex:0 0 34px;border-radius:50%;display:grid;place-items:center;font-size:16px;
  background:radial-gradient(circle at 30% 30%,color-mix(in srgb,var(--c) 38%,transparent),#0B0E11);
  box-shadow:0 0 0 1.5px var(--c),0 3px 12px color-mix(in srgb,var(--c) 35%,transparent)}
#nxb-panel{position:absolute;top:52px;left:0;width:min(380px,calc(100vw - 24px));max-height:72vh;display:none;flex-direction:column;
  border-radius:16px;overflow:hidden;border:1px solid #2B3139;
  background:linear-gradient(180deg,rgba(30,35,41,.97),rgba(18,21,26,.98));backdrop-filter:blur(12px);
  box-shadow:0 24px 60px rgba(0,0,0,.6),0 0 0 1px rgba(240,185,11,.06)}
#nxb-panel.open{display:flex;animation:nxdrop .22s ease}
@keyframes nxdrop{from{opacity:0;transform:translateY(-6px)}to{opacity:1;transform:none}}
.nxb-head{display:flex;align-items:center;justify-content:space-between;padding:14px 16px 10px;border-bottom:1px solid #2B3139}
.nxb-head h4{margin:0;color:#EAECEF;font-size:15px;font-weight:800}
.nxb-head small{color:#848E9C;font-size:11px;display:block;margin-top:2px}
.nxb-read{background:none;border:1px solid #3a3f47;color:#F0B90B;border-radius:8px;padding:5px 10px;font-size:12px;cursor:pointer}
.nxb-read:hover{background:rgba(240,185,11,.08)}
.nxb-tabs{display:flex;gap:6px;padding:10px 16px}
.nxb-tab{border:1px solid #2B3139;background:#181A20;color:#848E9C;border-radius:999px;padding:4px 12px;font-size:12px;cursor:pointer}
.nxb-tab.on{color:#0B0E11;background:#F0B90B;border-color:#F0B90B;font-weight:700}
.nxb-list{overflow-y:auto;padding:4px 10px 12px;display:flex;flex-direction:column;gap:6px}
.nxb-item{display:flex;gap:11px;align-items:flex-start;padding:10px;border-radius:12px;cursor:pointer;border:1px solid transparent;transition:background .15s}
.nxb-item:hover{background:rgba(255,255,255,.03);border-color:#2B3139}
.nxb-item.new{background:rgba(240,185,11,.05)}
.nxb-item .tx{flex:1;min-width:0}
.nxb-item .l1{display:flex;gap:8px;align-items:baseline}
.nxb-item .l1 b{color:#EAECEF;font-size:14px}
.nxb-item .l1 span{font-size:12px;font-weight:600}
.nxb-item .l1 i{font-style:normal;color:#848E9C;font-size:11px;margin-inline-start:auto}
.nxb-item .l2{color:#B7BDC6;font-size:12.5px;margin-top:3px;line-height:1.55;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.nxb-item.full .l2{-webkit-line-clamp:unset}
.nxb-item .px{color:#EAECEF;font-size:12px;direction:ltr;unicode-bidi:isolate}
.nxb-empty{color:#848E9C;text-align:center;padding:34px 16px;font-size:13px}
.nxb-empty div{font-size:30px;margin-bottom:8px;opacity:.6}
@media(max-width:700px){#nxb{top:8px;left:52px}}
`;
  var st = D.createElement("style"); st.id = "nxb-css"; st.textContent = css;
  var old = D.getElementById("nxb-css"); if (old) old.remove(); D.head.appendChild(st);
  var oldRoot = D.getElementById("nxb"); if (oldRoot) oldRoot.remove();
  var root = D.createElement("div"); root.id = "nxb";
  root.innerHTML = '<button id="nxb-btn" title="التنبيهات" aria-label="التنبيهات"><svg viewBox="0 0 24 24"><path d="M12 22a2.5 2.5 0 0 0 2.45-2h-4.9A2.5 2.5 0 0 0 12 22zm7-6V11a7 7 0 0 0-5.5-6.84V3.5a1.5 1.5 0 0 0-3 0v.66A7 7 0 0 0 5 11v5l-2 2v1h18v-1l-2-2z"/></svg><span id="nxb-cnt"></span></button>' +
    '<div id="nxb-pops"></div>' +
    '<div id="nxb-panel"><div class="nxb-head"><div><h4>التنبيهات</h4><small>السوق كله · بيتفحص كل دقيقة</small></div><button class="nxb-read">✓ تعليم الكل كمقروء</button></div>' +
    '<div class="nxb-tabs"><button class="nxb-tab on" data-f="all">الكل</button><button class="nxb-tab" data-f="danger">خطر</button><button class="nxb-tab" data-f="good">فرص</button><button class="nxb-tab" data-f="warn">تحذير</button></div>' +
    '<div class="nxb-list"></div></div>';
  D.body.appendChild(root);
  var C = {danger: "#F6465D", warn: "#F0B90B", good: "#0ECB81"};
  var S = {items: [], filter: "all", shown: {}};
  var btn = root.querySelector("#nxb-btn"), cnt = root.querySelector("#nxb-cnt"), panel = root.querySelector("#nxb-panel"),
      list = root.querySelector(".nxb-list"), pops = root.querySelector("#nxb-pops");
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function readAt() { try { return +P.localStorage.getItem("nxb_read") || 0; } catch (e) { return 0; } }
  function setRead(t) { try { P.localStorage.setItem("nxb_read", String(t)); } catch (e) {} }
  function ago(t) {
    var s = Math.max(0, Date.now() / 1000 - t);
    if (s < 60) return "دلوقتي"; if (s < 3600) return "من " + Math.floor(s / 60) + " د";
    return "من " + Math.floor(s / 3600) + " س";
  }
  function icon(it) { return '<div class="nxb-ic" style="--c:' + (C[it.level] || C.warn) + '">' + esc(it.icon || "🔔") + "</div>"; }
  function render() {
    var r = readAt(), unread = S.items.filter(function (x) { return x.at > r; }).length;
    cnt.textContent = unread > 99 ? "99+" : unread; cnt.classList.toggle("on", unread > 0);
    var rows = S.items.filter(function (x) { return S.filter === "all" || x.level === S.filter; });
    list.innerHTML = rows.length ? rows.map(function (it, i) {
      return '<div class="nxb-item' + (it.at > r ? " new" : "") + '" data-i="' + i + '">' + icon(it) +
        '<div class="tx"><div class="l1"><b>' + esc(it.symbol) + '</b><span style="color:' + (C[it.level] || C.warn) + '">' + esc(it.title) +
        '</span><i>' + ago(it.at) + '</i></div><div class="l2"><span class="px">' + esc(it.price_str) + "</span> · " + esc(it.text) + "</div></div></div>";
    }).join("") : '<div class="nxb-empty"><div>🔕</div>مفيش تنبيهات لسه.<br>أول ما يحصل حاجة مهمة في السوق هتظهر هنا.</div>';
  }
  function toggle(open) {
    var o = open == null ? !panel.classList.contains("open") : open;
    panel.classList.toggle("open", o); pops.style.display = o ? "none" : "flex";
    if (o) { pops.innerHTML = ""; render(); }
  }
  btn.onclick = function (e) { e.stopPropagation(); toggle(); };
  panel.onclick = function (e) {
    e.stopPropagation();
    var t = e.target.closest(".nxb-tab");
    if (t) { S.filter = t.dataset.f; root.querySelectorAll(".nxb-tab").forEach(function (b) { b.classList.toggle("on", b === t); }); render(); return; }
    if (e.target.closest(".nxb-read")) { setRead(Date.now() / 1000); render(); return; }
    var it = e.target.closest(".nxb-item"); if (it) it.classList.toggle("full");
  };
  D.addEventListener("click", function (e) { if (!root.contains(e.target)) toggle(false); });
  function pop(it) {
    if (panel.classList.contains("open")) return;
    var el = D.createElement("div"); el.className = "nxb-pop";
    el.innerHTML = icon(it) + "<b>" + esc(it.symbol) + "</b>";
    el.title = it.title + " · " + it.price_str;
    el.onclick = function (e) { e.stopPropagation(); toggle(true); };
    pops.prepend(el);
    while (pops.children.length > 3) pops.lastChild.remove();
    setTimeout(function () { el.classList.add("out"); setTimeout(function () { el.remove(); }, 450); }, 9000);
  }
  P.NXBell = {v: 3, update: function (items) {
    var fresh = [];
    items.forEach(function (it) { var id = it.key + "@" + it.at; if (!S.shown[id]) { S.shown[id] = 1; if (S.items.length) fresh.push(it); } });
    var first = !S.items.length;
    S.items = items.slice().sort(function (a, b) { return b.at - a.at; });
    if (first) { var r = readAt(); fresh = S.items.filter(function (x) { return x.at > r && Date.now() / 1000 - x.at < 120; }); }
    fresh.slice(0, 3).reverse().forEach(pop);
    if (fresh.length) { btn.classList.remove("ring"); void btn.offsetWidth; btn.classList.add("ring"); }
    render();
  }};
  setInterval(function () { if (panel.classList.contains("open")) render(); }, 30000);
})();
"""


def bell_html(items: list[dict]) -> str:
    """أيقونة جرس ثابتة في ركن الشاشة + عداد للتنبيهات الجديدة. الضغط عليها يفتح القايمة.

    كل تنبيه جديد بيطلع كأيقونة صغيرة مستقلة (دايرة ملونة + اسم العملة) تحت الجرس وتختفي لوحدها،
    بدل البانرات الكبيرة اللي كانت بتغطي الشاشة.
    """
    data = [{"key": a["key"], "at": a["at"], "symbol": a["symbol"], "title": a["title"], "text": a["text"],
             "price_str": a["price_str"], "level": a["level"], "icon": _icon(a)} for a in items]
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    js = json.dumps(_BELL_JS).replace("</", "<\\/")
    return f"""<script>
(function () {{
  var P = window.parent, D = P.document;
  if (!P.NXBell || P.NXBell.v !== 3) {{
    var s = D.createElement("script"); s.textContent = {js}; D.head.appendChild(s); s.remove();
  }}
  P.NXBell.update({payload});
}})();
</script>"""
