"""شكل المنصة: ثيم داكن احترافي بألوان المنصات العالمية + شريط أسعار لحظي."""

import base64
import json
from pathlib import Path

LOGO_SVG = (Path(__file__).parent / "static" / "logo.svg").read_text(encoding="utf-8").strip()
WEB_URL = "https://hossammoelsherif-916-nexus-trade.static.hf.space/index.html"  # النسخة الخفيفة (نفس الشكل)
LOGO_URI = "data:image/svg+xml;base64," + base64.b64encode(LOGO_SVG.encode()).decode()

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@600&family=Montserrat:wght@500&display=swap');
:root{--bg:#0B0E11;--panel:#181A20;--panel2:#1E2329;--line:#2B3139;--txt:#EAECEF;--muted:#848E9C;
      --gold:#F0B90B;--up:#0ECB81;--down:#F6465D;}
/* RTL للمحتوى بس، مش للصفحة كلها: كده القائمة الجانبية لما تتقفل بتختفي صح ومبتغطيش على حاجة */
[data-testid="stMain"], [data-testid="stSidebarContent"], .stMarkdown, p, li, label, h1, h2, h3, h4, h5 {direction: rtl; text-align: right;}
.stApp{background:var(--bg);}
header[data-testid="stHeader"]{background:transparent;}
.block-container{padding-top:.6rem;max-width:1800px;padding-left:.8rem;padding-right:.8rem;}
iframe[title="st.iframe"], .stIFrame iframe{border:1px solid var(--line);border-radius:12px;}
.nx-tools{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 16px;margin:10px 0 4px;color:var(--gold);font-weight:700;}
h1,h2,h3,h4,h5{color:var(--txt);font-weight:700;}
/* الشريط العلوي */
.nx-top{display:flex;align-items:center;justify-content:space-between;gap:12px;
  background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 18px;margin-bottom:8px;}
.nx-brand{display:flex;align-items:center;gap:10px;direction:ltr;}
.nx-brand img{width:40px;height:42px;}
.nx-brand .w{display:flex;flex-direction:column;line-height:1;}
.nx-brand .w b{font-family:Cinzel,Georgia,serif;font-weight:600;font-size:22px;letter-spacing:5px;color:#F3EFE8;}
.nx-brand .w i{font-family:Montserrat,sans-serif;font-style:normal;font-size:8.5px;letter-spacing:4.2px;color:#C8A96A;margin-top:4px;}
.nx-brand .t{border-left:1px solid var(--line);padding-left:10px;font-family:Montserrat,sans-serif;font-size:12px;letter-spacing:3px;color:var(--muted);}
.nx-pill{font-size:12px;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:3px 10px;margin-inline-start:6px;}
.nx-pill.live{color:var(--up);border-color:#0ECB8155;}
/* شريط الأقسام (راديو أفقي بشكل تابات) */
.st-key-nx_section [role="radiogroup"]{gap:2px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:4px 6px;flex-wrap:wrap;direction:rtl;}
.st-key-nx_section label{padding:7px 14px;border-radius:8px;color:var(--muted);font-weight:600;cursor:pointer;margin:0!important;}
.st-key-nx_section label>div:first-child{display:none!important;}
.st-key-nx_section [data-testid="stRadioOption"]>div>div:not([data-testid="stMarkdownContainer"]){display:none!important;}
.st-key-nx_section label:has(input:checked){background:var(--panel2);color:var(--txt);box-shadow:inset 0 -2px 0 var(--gold);}
@media(max-width:700px){.st-key-nx_section [role="radiogroup"]{flex-wrap:nowrap;overflow-x:auto;}.st-key-nx_section label{white-space:nowrap;}}
/* التبويبات زي قوائم المنصات */
.stTabs [data-baseweb="tab-list"]{gap:2px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:4px 6px;}
.stTabs [data-baseweb="tab"]{height:40px;padding:0 14px;border-radius:8px;color:var(--muted);font-weight:600;}
.stTabs [aria-selected="true"]{color:var(--txt)!important;background:var(--panel2);}
.stTabs [data-baseweb="tab-highlight"]{background:var(--gold);}
.stTabs [data-baseweb="tab-border"]{display:none;}
/* الكروت والأرقام */
[data-testid="stMetric"]{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px;}
[data-testid="stMetricLabel"]{color:var(--muted)!important;}
[data-testid="stMetricValue"]{font-weight:700;direction:ltr;text-align:right;font-size:1.35rem;white-space:nowrap;}
[data-testid="stDataFrame"],[data-testid="stDataFrame"] *{direction:ltr;}
[data-testid="stSlider"]{direction:ltr;}
[data-testid="stVerticalBlockBorderWrapper"]{border-color:var(--line)!important;border-radius:10px!important;background:var(--panel);}
[data-testid="stExpander"]{border-color:var(--line)!important;border-radius:10px;background:var(--panel);}
/* الأزرار: الأساسي أصفر بخط غامق زي Binance */
.stButton>button,.stFormSubmitButton>button{border-radius:8px;font-weight:600;border:1px solid var(--line);}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:var(--gold);color:#181A20;border:none;}
.stButton>button[kind="primary"]:hover,.stFormSubmitButton>button[kind="primary"]:hover{background:#FCD535;color:#181A20;}
[data-testid="stSidebar"]{background:var(--panel);}
[data-testid="stSidebarResizeHandle"]{display:none !important;}
/* القائمة الجانبية النضيفة */
[data-testid="stSidebar"]{background:linear-gradient(180deg,#181A20 0%,#121519 100%);border-left:1px solid var(--line);}
.nx-sb-brand{display:flex;align-items:center;gap:10px;direction:ltr;justify-content:flex-end;padding:4px 2px 14px;border-bottom:1px solid var(--line);margin-bottom:10px;}
.nx-sb-brand img{width:38px;height:40px;filter:drop-shadow(0 4px 10px rgba(240,185,11,.25));}
.nx-sb-brand b{display:block;font-family:Cinzel,Georgia,serif;font-weight:600;font-size:20px;letter-spacing:5px;color:#F3EFE8;line-height:1;}
.nx-sb-brand i{display:block;font-family:Montserrat,sans-serif;font-style:normal;font-size:9px;letter-spacing:5px;color:#C8A96A;margin-top:5px;}
.nx-sb-user{display:flex;justify-content:space-between;align-items:center;color:var(--muted);font-size:13px;margin-bottom:6px;}
.nx-sb-ver{direction:ltr;font-size:11px;border:1px solid var(--line);border-radius:999px;padding:2px 8px;color:#C8A96A;}
.nx-sb-h{color:var(--txt);font-weight:700;font-size:13px;letter-spacing:.3px;margin:14px 0 4px;opacity:.9;}
.nx-sb-foot{color:var(--muted);font-size:11px;text-align:center;margin:22px 0 8px;padding-top:12px;border-top:1px solid var(--line);}
[data-testid="stChatMessage"]{background:var(--panel);border:1px solid var(--line);border-radius:12px;}
iframe{border-radius:10px;}
.nx-up{color:var(--up);font-weight:700;} .nx-down{color:var(--down);font-weight:700;}
/* الفون: مساحة أكتر للشارت وأزرار أكبر للصباع */
@media (max-width:700px){
  .block-container{padding:.3rem .2rem 3rem !important;}
  .nx-top{padding:8px 10px;border-radius:0;}
  .nx-brand .t{display:none;}
  .stTabs [data-baseweb="tab-list"]{overflow-x:auto;flex-wrap:nowrap;scrollbar-width:none;}
  .stTabs [data-baseweb="tab"]{height:44px;padding:0 12px;font-size:15px;flex:0 0 auto;}
  .stButton>button,.stFormSubmitButton>button,[data-baseweb="select"]>div{min-height:44px;font-size:15px;}
  input,textarea{font-size:16px !important;}
  iframe[title="st.iframe"],.stIFrame iframe,iframe{border-radius:0;border-left:none;border-right:none;}
  [data-testid="stHorizontalBlock"]{gap:.4rem;}
}
</style>
"""

TAPE_SYMBOLS = [
    ("BINANCE:BTCUSDT", "BTC"), ("BINANCE:ETHUSDT", "ETH"), ("BINANCE:BNBUSDT", "BNB"),
    ("BINANCE:SOLUSDT", "SOL"), ("BINANCE:XRPUSDT", "XRP"), ("OANDA:XAUUSD", "الذهب"),
    ("OANDA:XAGUSD", "الفضة"), ("TVC:USOIL", "البترول"), ("TVC:UKOIL", "برنت"),
    ("BINANCE:DOGEUSDT", "DOGE"), ("BINANCE:ADAUSDT", "ADA"),
]


def header_html(version: str) -> str:
    return (
        '<div class="nx-top"><div class="nx-brand"><img src="' + LOGO_URI + '" alt="Nexus Innovations">'
        '<span class="w"><b>NEXUS</b><i>INNOVATIONS</i></span><span class="t">TRADE</span></div>'
        f'<div><span class="nx-pill live">● السوق لايف</span><span class="nx-pill">Spot فقط</span>'
        f'<span class="nx-pill">v{version}</span></div></div>'
    )


def ticker_tape_html() -> str:
    """شريط أسعار لحظي (ويدجت TradingView المجانية)."""
    cfg = {
        "symbols": [{"proName": s, "title": t} for s, t in TAPE_SYMBOLS],
        "showSymbolLogo": True, "isTransparent": True, "displayMode": "adaptive",
        "colorTheme": "dark", "locale": "ar_AE",
    }
    return f"""<style>html,body{{margin:0;padding:0;background:#0B0E11}}</style>
<div class="tradingview-widget-container"><div class="tradingview-widget-container__widget"></div>
<script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js" async>
{json.dumps(cfg, ensure_ascii=False)}
</script></div>"""
