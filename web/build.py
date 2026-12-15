"""يبني نسخة الويب الخفيفة من NEXUS_TRADE (ملفات ثابتة، من غير سيرفر).

  python web/build.py   ->  web/dist/index.html + web/dist/chart.html

كل الأسعار والتحليل بيتعملوا في المتصفح نفسه من Binance مباشرة، فتقدر ترفعها على أي استضافة مجانية
للمواقع الثابتة (Hugging Face Static Space، GitLab Pages، Netlify...) وتفتحها من أي مكان.
"""

import json
import sys
from urllib.parse import quote
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trade_agent.assets import COMMODITIES  # noqa: E402
from trade_agent.realtime import (  # noqa: E402
    BEGINNER_INTERVALS, HOSTS, INTERVALS, TF_AR, _TEMPLATE, feed_for,
)
from trade_agent.pro_chart import DOWN, LIB, UP  # noqa: E402

CRYPTO = ["BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "TON", "AVAX", "LINK", "DOT", "LTC", "TRX", "SHIB"]
SHORT_AR = {"GOLD": "الذهب", "SILVER": "الفضة", "OIL": "بترول WTI", "BRENT": "برنت"}


def assets() -> list[dict]:
    out = []
    for k in list(COMMODITIES) + CRYPTO:
        market, sym, title = feed_for(k)
        out.append({"key": k, "name": SHORT_AR.get(k, k), "title": title, "market": market, "sym": sym})
    return out


def chart_html(height: int = 560) -> str:
    """نفس شارت المنصة اللحظي، بس بياخد الأصل والفريم والمستوى من اللينك (?s=BTC&tf=1h&mode=pro&lv=...)."""
    base = {"hosts": HOSTS, "intervals": INTERVALS, "beginnerIntervals": BEGINNER_INTERVALS, "tfAr": TF_AR,
            "assets": {a["key"]: a for a in assets()}}
    cfg_js = """(function(B){
  const q=new URLSearchParams(location.search), k=(q.get('s')||'BTC').toUpperCase(), ps=(q.get('p')||'').toUpperCase();
  const a=B.assets[k]||(/^[A-Z0-9]{3,20}$/.test(ps)?{sym:ps,title:k.includes('/')?k:k+'/USDT',market:'spot'}:B.assets.BTC);
  const mode=q.get('mode')==='beginner'?'beginner':'pro', iv=mode==='pro'?B.intervals:B.beginnerIntervals;
  let tf=q.get('tf')||'1h'; if(!iv.includes(tf)) tf=iv.includes('1h')?'1h':iv[0];
  let lv=[]; try{ lv=JSON.parse(q.get('lv')||'[]'); }catch(e){}
  const hh=+q.get('h'); if(hh>=200){ const r=document.documentElement.style; r.setProperty('--H',hh+'px'); r.setProperty('--MH',Math.max(60,Math.round(hh/5))+'px'); }
  return {symbol:a.sym,title:a.title,market:a.market,tf,mode,hosts:B.hosts[a.market],levels:lv,intervals:iv,tfAr:B.tfAr,
    note:a.market==='futures'?'عقود Binance الدائمة كمصدر سعر لحظي':'Binance Spot'};
})(%s)""" % json.dumps(base, ensure_ascii=False)
    return (_TEMPLATE.replace("__CFG__", cfg_js).replace("__LIB__", LIB).replace("__UP__", UP)
            .replace("__DOWN__", DOWN).replace("__MH__", str(max(110, height // 5))).replace("__H__", str(height)))


def index_html() -> str:
    cfg = {"assets": assets(), "hosts": HOSTS, "tfAr": TF_AR}
    logo = (ROOT / "trade_agent" / "static" / "logo.svg").read_text(encoding="utf-8").strip()
    return (Path(__file__).with_name("app.html").read_text(encoding="utf-8")
            .replace("__ICON__", quote(logo)).replace("__LOGO__", logo)
            .replace("__CFG__", json.dumps(cfg, ensure_ascii=False)).replace("__UP__", UP).replace("__DOWN__", DOWN))


def main() -> Path:
    dist = Path(__file__).with_name("dist")
    dist.mkdir(exist_ok=True)
    (dist / "chart.html").write_text(chart_html(), encoding="utf-8")
    (dist / "index.html").write_text(index_html(), encoding="utf-8")
    (dist / "README.md").write_text(
        "---\ntitle: NEXUS_TRADE\nemoji: 📈\ncolorFrom: yellow\ncolorTo: gray\nsdk: static\npinned: false\n---\n\n"
        "NEXUS_TRADE Web: شارتات لحظية من Binance وتحليل سريع. Spot وتحليل بس، مش نصيحة مالية.\n", encoding="utf-8")
    return dist


if __name__ == "__main__":
    print(main())
