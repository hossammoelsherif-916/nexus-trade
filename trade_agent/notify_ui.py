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


def banner_html(items: list[dict]) -> str:
    """بانر التنبيهات جوه المنصة: أحمر للخطر، برتقالي للتحذير، أخضر للفرص."""
    colors = {"danger": ("#3B1219", "#F6465D"), "warn": ("#3A2E10", "#F0B90B"), "good": ("#0F2E22", "#0ECB81")}
    rows = []
    for al in items:
        bg, fg = colors.get(al["level"], colors["warn"])
        rows.append(
            f'<div style="background:{bg};border-inline-start:5px solid {fg};border-radius:8px;padding:10px 14px;margin:6px 0">'
            f'<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap">'
            f'<b style="color:{fg}">{html.escape(al["title"])} · {html.escape(al["name"])} ({html.escape(al["symbol"])})</b>'
            f'<span style="color:#EAECEF">السعر الحالي: <b>{html.escape(al["price_str"])}</b> · {html.escape(al["time"])}</span></div>'
            f'<div style="color:#EAECEF;margin-top:4px;font-size:14px">{html.escape(al["text"])}</div></div>'
        )
    return '<div dir="rtl">' + "".join(rows) + "</div>"
