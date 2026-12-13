"""تثبيت المنصة كتطبيق (موبايل وويندوز) باسم NEXUS TRADE ولوجو Nexus Innovations بدل لوجو Streamlit.

الأيقونات والـ manifest في مجلد static/ جنب app.py، و Streamlit بيقدمهم على /app/static/
(لازم enableStaticServing = true في .streamlit/config.toml).
الصفحة الخارجية على streamlit.app من نفس الدومين، فالسكريبت بيبدّل فيها رابط الـ manifest والأيقونات.
"""

import streamlit.components.v1 as components

from trade_agent import icons

icons.ensure()
_PNG = icons.STATIC / "icon-192.png"
PAGE_ICON = str(_PNG if _PNG.exists() else icons.STATIC.parent / "trade_agent" / "static" / "logo.svg")

_JS = """
<script>
(function () {
  function base(win) {
    // عنوان الأيقونات حسب مكان التطبيق: localhost:8501/ أو xxx.streamlit.app/~/+/
    var p = win.location.pathname.replace(/[^/]*$/, "");
    return win.location.origin + p + "app/static/";
  }
  function setLink(doc, rel, href, extra) {
    doc.querySelectorAll('link[rel="' + rel + '"]').forEach(function (l) { if (!l.dataset.nexus) l.remove(); });
    var l = doc.querySelector('link[rel="' + rel + '"][data-nexus]');
    if (!l) { l = doc.createElement("link"); l.rel = rel; l.dataset.nexus = "1"; doc.head.appendChild(l); }
    if (l.href !== href) l.href = href;
    Object.keys(extra || {}).forEach(function (k) { l.setAttribute(k, extra[k]); });
  }
  function setMeta(doc, name, content) {
    var m = doc.querySelector('meta[name="' + name + '"]');
    if (!m) { m = doc.createElement("meta"); m.name = name; doc.head.appendChild(m); }
    m.content = content;
  }
  function apply(doc, b) {
    setLink(doc, "manifest", b + "manifest.json");
    setLink(doc, "icon", b + "icon-192.png", {type: "image/png"});
    setLink(doc, "shortcut icon", b + "icon-192.png", {type: "image/png"});
    setLink(doc, "apple-touch-icon", b + "apple-touch-icon.png");
    setMeta(doc, "theme-color", "#0B0E11");
    setMeta(doc, "application-name", "NEXUS TRADE");
    setMeta(doc, "apple-mobile-web-app-title", "NEXUS TRADE");
    setMeta(doc, "apple-mobile-web-app-capable", "yes");
    setMeta(doc, "mobile-web-app-capable", "yes");
    setMeta(doc, "apple-mobile-web-app-status-bar-style", "black-translucent");
  }
  function run() {
    var app = window.parent, b = base(app), docs = [app.document];
    try { if (window.top !== app && window.top.location.origin === app.location.origin) docs.push(window.top.document); } catch (e) {}
    docs.forEach(function (d) { try { apply(d, b); } catch (e) {} });
  }
  run();
  // Streamlit Cloud ممكن يرجّع أيقونته بعد التحميل، فنثبّت بتاعتنا كذا مرة
  var n = 0, t = setInterval(function () { run(); if (++n > 20) clearInterval(t); }, 1500);
})();
</script>
"""


def install() -> None:
    components.html(_JS, height=0)
