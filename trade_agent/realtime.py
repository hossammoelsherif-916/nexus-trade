"""شارت لحظي حقيقي (Real-time) متوصل مباشرة بـ Binance.

- العملات الرقمية: سوق Binance Spot نفسه (نفس الأسعار اللي بتشتري بيها).
- الذهب والفضة والبترول: من عقود Binance الدائمة على السلع (XAUUSDT, XAGUSDT, CLUSDT, BZUSDT).
  دي بتتحرك مع السعر العالمي لحظة بلحظة، وممكن تفرق سنتات قليلة عن سعر منصتك.
  إحنا بنستخدمها **كمصدر سعر بس**، والأداة لسه Spot وتحليل بس ومش بتنفذ أي حاجة.

السعر بيوصل بالـ WebSocket: كل صفقة بتتعمل في السوق الشمعة بتتحرك قدامك فورًا.
الرسم بمكتبة TradingView Lightweight Charts (Apache-2.0).
"""

import json

from .assets import COMMODITY_FEEDS, resolve
from .pro_chart import LIB, DOWN, UP

HOSTS = {
    "spot": {
        "rest": ["https://api.binance.com/api/v3", "https://data-api.binance.vision/api/v3"],
        "ws": ["wss://stream.binance.com:9443/stream", "wss://data-stream.binance.vision/stream"],
        "book": ["wss://stream.binance.com:9443/stream", "wss://data-stream.binance.vision/stream"],
    },
    "futures": {
        "rest": ["https://fapi.binance.com/fapi/v1"],
        "ws": ["wss://fstream.binance.com/market/stream", "wss://fstream.binance.com/stream"],
        # دفتر الأوامر في العقود اتنقل لمسار /public
        "book": ["wss://fstream.binance.com/public/stream", "wss://fstream.binance.com/stream"],
    },
}

INTERVALS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"]
BEGINNER_INTERVALS = ["1m", "5m", "15m", "1h", "4h", "1d"]
MODES = ("beginner", "pro")
TF_AR = {"1m": "1د", "5m": "5د", "15m": "15د", "30m": "30د", "1h": "1س", "4h": "4س", "1d": "يوم", "1w": "أسبوع"}


def feed_for(symbol: str) -> tuple[str, str, str]:
    """يرجع (نوع السوق، رمز Binance، اسم للعرض)."""
    a = resolve(symbol)
    if a.key in COMMODITY_FEEDS:
        market, sym = COMMODITY_FEEDS[a.key]
        return market, sym, a.name_ar
    return "spot", f"{a.key}USDT", f"{a.key}/USDT"


def realtime_html(symbol: str, timeframe: str = "1h", levels: list[dict] | None = None, height: int = 680,
                  mode: str = "pro") -> str:
    """mode: "pro" = زي Binance (EMA 7/25/99 + MACD + دفتر الأوامر + آخر الصفقات)،
    "beginner" = مبسّط: متوسط واحد وشرح بالعربي للاتجاه تحت الشارت."""
    market, sym, title = feed_for(symbol)
    mode = mode if mode in MODES else "pro"
    intervals = INTERVALS if mode == "pro" else BEGINNER_INTERVALS
    tf = timeframe if timeframe in intervals else ("1h" if "1h" in intervals else intervals[0])
    cfg = {
        "symbol": sym, "title": title, "market": market, "tf": tf, "mode": mode,
        "hosts": HOSTS[market], "levels": levels or [], "intervals": intervals, "tfAr": TF_AR,
        "note": "عقود Binance الدائمة كمصدر سعر لحظي (ممكن تفرق سنتات عن منصتك)" if market == "futures" else "Binance Spot",
    }
    return (_TEMPLATE
            .replace("__CFG__", json.dumps(cfg, ensure_ascii=False))
            .replace("__LIB__", LIB).replace("__UP__", UP).replace("__DOWN__", DOWN)
            .replace("__MH__", str(max(110, height // 5))).replace("__H__", str(height)))


def frame_height(height: int = 680, mode: str = "pro") -> int:
    """الارتفاع الكلي للـ iframe: الشارت + لوحة MACD (محترف) أو سطر الشرح (مبتدئ) + الشريط اللي فوق."""
    return height + (max(110, height // 5) if mode != "beginner" else 92) + 115


def levels_from(a, setup=None) -> list[dict]:
    lv = [
        {"price": a.support, "color": UP, "title": "دعم", "style": 2},
        {"price": a.resistance, "color": DOWN, "title": "مقاومة", "style": 2},
    ]
    if setup is not None:
        lv += [
            {"price": setup.entry, "color": "#F0B90B", "title": "شراء", "style": 0},
            {"price": setup.stop, "color": DOWN, "title": "خروج", "style": 0},
            {"price": setup.target1, "color": UP, "title": "هدف 1", "style": 0},
            {"price": setup.target2, "color": UP, "title": "هدف 2", "style": 1},
        ]
    return lv


_TEMPLATE = r"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>
html,body{margin:0;padding:0;background:#0B0E11;color:#EAECEF;font-family:'Segoe UI',Tahoma,sans-serif}
#wrap{display:flex;gap:8px;direction:ltr} #main{flex:1;min-width:0}
#side{width:258px;flex:0 0 258px;background:#0B0E11;border:1px solid #2B3139;border-radius:10px;font-size:12px;display:flex;flex-direction:column;overflow:hidden;font-variant-numeric:tabular-nums}
#side h4{margin:0;padding:7px 10px;font-size:12px;color:#EAECEF;background:#181A20;border-bottom:1px solid #2B3139;display:flex;justify-content:space-between}
#side h4 small{color:#848E9C;font-weight:400}
.row{position:relative;display:flex;justify-content:space-between;padding:1px 10px;line-height:17px}
.row i{position:absolute;top:0;bottom:0;right:0;opacity:.16} .row span{position:relative}
.row .q{color:#B7BDC6}
#mid{padding:6px 10px;font-size:16px;font-weight:800;border-top:1px solid #1E2329;border-bottom:1px solid #1E2329}
#trades{flex:1;overflow:hidden}
.beginner #side,.beginner #m{display:none}
@media (max-width:820px){#side{display:none}}
#hint{display:none;padding:10px 14px;background:#181A20;border:1px solid #2B3139;border-top:none;border-radius:0 0 10px 10px;direction:rtl;font-size:14px;line-height:1.7;height:70px;overflow:hidden}
.beginner #hint{display:block} .beginner #c{border-radius:0}
#hint b{font-size:15px}
#bar{display:flex;flex-wrap:wrap;align-items:center;gap:18px;padding:8px 12px;background:#181A20;border:1px solid #2B3139;border-radius:10px 10px 0 0;direction:ltr}
#name{font-weight:800;font-size:16px}
#price{font-size:22px;font-weight:800;min-width:110px;transition:color .2s}
.st{font-size:11px;color:#848E9C} .st b{display:block;font-size:13px;color:#EAECEF;font-weight:600}
#live{margin-left:auto;font-size:12px;color:#848E9C}
#live i{display:inline-block;width:8px;height:8px;border-radius:50%;background:#848E9C;margin-right:5px;vertical-align:middle}
#live.on i{background:__UP__;box-shadow:0 0 6px __UP__;animation:p 1.2s infinite} #live.on{color:__UP__}
#live.off i{background:__DOWN__} #live.off{color:__DOWN__}
@keyframes p{50%{opacity:.35}}
#tfs{display:flex;gap:2px;padding:6px 10px;background:#181A20;border:1px solid #2B3139;border-top:none;direction:ltr}
#tfs button{background:none;border:none;color:#848E9C;font-size:13px;padding:4px 10px;border-radius:6px;cursor:pointer}
#tfs button.a{color:#F0B90B;background:#2B3139}
#tfs button.nx{margin-left:10px;font-weight:700;color:#5E6673;border:1px solid #2B3139}
#tfs button.nx.on{color:#F0B90B;border-color:#F0B90B55}
#tfs button.nxq{margin-left:4px;font-weight:800;color:#F0B90B;border:1px solid #F0B90B55;border-radius:50%;width:26px;height:26px;padding:0}
#nxc{position:absolute;top:64px;left:8px;z-index:6;width:250px;touch-action:none;background:#181A20EE;border:1px solid #2B3139;border-radius:8px;padding:8px 10px;font-size:12px;direction:rtl;display:none;box-shadow:0 4px 18px #0008;line-height:1.5}
#nxc.min{width:auto;padding:3px 9px;cursor:grab} #nxc.drag{opacity:.85;cursor:grabbing;box-shadow:0 6px 24px #000c}
#nxc .grip{display:block;text-align:center;color:#5E6673;font-size:11px;letter-spacing:2px;margin:-4px -6px 4px;padding:3px 0;border-bottom:1px solid #2B3139;cursor:grab;user-select:none;-webkit-user-select:none}
#nxh{position:absolute;top:44px;left:8px;z-index:8;width:280px;max-width:calc(100% - 90px);background:#181A20F8;border:1px solid #F0B90B66;border-radius:8px;padding:10px 12px;font-size:12px;line-height:1.7;direction:rtl;display:none;color:#EAECEF;box-shadow:0 6px 24px #000a}
#nxh.open{display:block} #nxh b{color:#F0B90B} #nxh .x{float:left;color:#848E9C;cursor:pointer;font-size:14px} #nxh .r{display:flex;gap:6px;margin:3px 0}
#nxt{position:absolute;z-index:9;max-width:230px;background:#0B0E11F2;border:1px solid #2B3139;border-radius:8px;padding:6px 9px;font-size:12px;line-height:1.55;direction:rtl;color:#EAECEF;pointer-events:none;display:none;box-shadow:0 4px 14px #000a}
#nxc .h{display:flex;justify-content:space-between;font-size:14px} #nxc a{color:#848E9C;cursor:pointer;padding:0 4px;text-decoration:none}
#nxc .sm,#nxf .sm{color:#848E9C;font-size:11px} #nxc table{width:100%;border-collapse:collapse;margin:4px 0} #nxc td{padding:1px 0} #nxc td+td{text-align:left;direction:ltr;color:#EAECEF}
#nxc .mt{height:5px;background:#2B3139;border-radius:3px;margin:5px 0 2px;overflow:hidden} #nxc .mt i{display:block;height:100%}
#nxc .ck{font-size:11px;color:#B7BDC6;border-top:1px solid #2B3139;padding-top:4px} #nxc .ck span{color:#5E6673}
#nxc .tip{margin-top:6px;padding:6px;background:#0B0E11;border-radius:6px;color:#EAECEF}
#nxf{position:absolute;top:44px;left:8px;z-index:7;width:220px;background:#181A20F5;border:1px solid #2B3139;border-radius:8px;padding:8px 10px;font-size:12px;direction:rtl;display:none}
#nxf.open{display:block} #nxf label{display:block;margin:4px 0;cursor:pointer} #nxf input[type=range]{width:100%}
#nxc .lv{color:__UP__;font-size:11px;margin:-2px 0 2px} #nxc .lv i{display:inline-block;width:7px;height:7px;border-radius:50%;background:__UP__;margin-left:5px;vertical-align:middle;animation:p 1.2s infinite}
#nxc .lv.old{color:#848E9C} #nxc .lv.old i{background:#848E9C;animation:none}
#nxc.flash{animation:nxfl 1.2s} @keyframes nxfl{0%{box-shadow:0 0 0 2px #F0B90B,0 4px 18px #0008}100%{box-shadow:0 4px 18px #0008}}
#nxc .chg{animation:nxv 1.2s} @keyframes nxv{0%{background:#F0B90B33}100%{background:none}}
#nxc .mrow{display:flex;align-items:center;gap:8px;white-space:nowrap;overflow:hidden} #nxc .mrow .more{margin-right:auto;color:#F0B90B;font-size:12px}
@media (max-width:620px){#nxc{width:200px;font-size:11px} #nxc .ck{display:none}}
/* ===== الموبايل: أزرار أكبر، الشارت ياخد الشاشة، والتحليل شريط ثابت تحت الشارت بيفتح لوحة ===== */
@media (max-width:700px){
 #bar{gap:6px 12px;padding:6px 10px;border-radius:0} #name{font-size:14px} #price{font-size:21px;min-width:0}
 .st{font-size:10px} .st b{font-size:12px} #live{margin-left:0;flex-basis:100%;font-size:11px}
 #tfs{overflow-x:auto;scrollbar-width:none;gap:4px;padding:6px} #tfs::-webkit-scrollbar{display:none}
 #tfs button{flex:0 0 auto;min-height:38px;min-width:42px;font-size:14px;padding:6px 10px}
 #tfs button.nx{margin-left:6px} #tfs button.nxq{width:38px;height:38px;flex:0 0 38px} #note{display:none}
 #c,#m{border-left:none;border-right:none} #m{border-radius:0} #hint{font-size:13px;border-radius:0}
 #nxc.mob{left:0!important;right:0;top:auto!important;bottom:26px;width:auto;max-height:72%;overflow:auto;border-radius:12px 12px 0 0;border-left:none;border-right:none;font-size:13px;padding:8px 12px;touch-action:pan-y}
 #nxc.mob.min{padding:0 12px;cursor:pointer;max-height:none;overflow:hidden} #nxc.mob.min .mrow{height:38px;font-size:13px}
 #nxc.mob .ck{display:block;font-size:12px} #nxc.mob .h{font-size:15px} #nxc.mob a{padding:4px 8px;font-size:15px}
 #nxh{left:6px;right:6px;width:auto;max-width:none;top:6px;max-height:85%;overflow:auto}
 #nxf{left:6px;width:auto;right:6px;top:6px} #nxf label{padding:5px 0;font-size:14px}
}
#note{margin-left:auto;font-size:11px;color:#5E6673;align-self:center}
#c{position:relative;height:var(--H,__H__px);border:1px solid #2B3139;border-top:none;overflow:hidden;direction:ltr}
#lg{position:absolute;top:6px;left:8px;z-index:4;font-size:11px;pointer-events:none;line-height:1.6}
#lg span{margin-right:10px}
#cd{position:absolute;right:62px;z-index:4;font-size:10px;padding:1px 5px;border-radius:3px;background:#2B3139;color:#EAECEF;pointer-events:none;display:none}
#m{position:relative;height:var(--MH,__MH__px);border:1px solid #2B3139;border-top:none;border-radius:0 0 10px 10px;overflow:hidden;direction:ltr}
#ml{position:absolute;top:4px;left:8px;z-index:4;font-size:11px;pointer-events:none}
#price.fu{animation:fu .5s} #price.fd{animation:fd .5s}
@keyframes fu{0%{background:#0ECB8133}100%{background:none}} @keyframes fd{0%{background:#F6465D33}100%{background:none}}
#msg{position:absolute;inset:0;display:none;align-items:center;justify-content:center;color:#848E9C;z-index:5;text-align:center;direction:rtl;padding:20px}
.up{color:__UP__} .down{color:__DOWN__}
</style></head><body>
<div id="wrap"><div id="main">
<div id="bar"><span id="name"></span><span id="price">…</span>
<span class="st">تغيّر 24س<b id="chg">-</b></span><span class="st">أعلى 24س<b id="hi">-</b></span>
<span class="st">أقل 24س<b id="lo">-</b></span><span class="st">حجم 24س<b id="vol">-</b></span>
<span id="live"><i></i><span id="lt">بيتوصل…</span></span></div>
<div id="tfs"></div>
<div id="c"><div id="lg"></div><div id="nxc"></div><div id="nxf"></div><div id="nxh"></div><div id="nxt"></div><div id="cd"></div><div id="msg"></div></div>
<div id="m"><div id="ml"></div></div>
<div id="hint">…</div>
</div>
<div id="side"><h4>دفتر الأوامر <small>لحظي</small></h4><div id="asks"></div><div id="mid">…</div><div id="bids"></div>
<h4>آخر الصفقات <small>السعر · الكمية</small></h4><div id="trades"></div></div>
</div>
<script src="__LIB__"></script>
<script>
(function(){
const C = __CFG__;
const $ = id => document.getElementById(id);
const msg = t => { const m=$('msg'); m.textContent=t; m.style.display=t?'flex':'none'; };
if (!window.LightweightCharts) { msg('الشارت محتاج إنترنت عشان يتحمّل.'); return; }
$('name').textContent = C.title;
const PRO = C.mode !== 'beginner';
if (!PRO) document.body.className = 'beginner';
const OFF = -new Date().getTimezoneOffset()*60;  // نعرض الوقت بتوقيت جهازك
const el = $('c');
const chart = LightweightCharts.createChart(el, {
  width: el.clientWidth, height: el.clientHeight||__H__,
  layout:{background:{type:'solid',color:'#0B0E11'},textColor:'#848E9C',fontSize:12},
  grid:{vertLines:{color:'#1E2329'},horzLines:{color:'#1E2329'}},
  rightPriceScale:{borderColor:'#2B3139'}, timeScale:{borderColor:'#2B3139',timeVisible:true,secondsVisible:false},
  crosshair:{mode:0}, handleScroll:{vertTouchDrag:false},   // على الفون: السحب لفوق/تحت بيحرّك الصفحة مش الشارت
});
const cs = chart.addCandlestickSeries({upColor:'__UP__',downColor:'__DOWN__',borderVisible:false,wickUpColor:'__UP__',wickDownColor:'__DOWN__'});
const vs = chart.addHistogramSeries({priceFormat:{type:'volume'},priceScaleId:''});
vs.priceScale().applyOptions({scaleMargins:{top:0.80,bottom:0.035}});
// NX Trend: شريط ملون تحت الشارت (أخضر = EMA 7 فوق EMA 25، أحمر = تحته)
const nxs = chart.addHistogramSeries({priceScaleId:'nx',priceLineVisible:false,lastValueVisible:false,base:0});
chart.priceScale('nx').applyOptions({scaleMargins:{top:0.972,bottom:0},visible:false});
const EMA = PRO ? {7:'#F0B90B',25:'#E040FB',99:'#A855F7'}  // زي Binance: EMA 7/25/99
                : {25:'#F0B90B', 99:'#A855F7'};               // المبتدئ: متوسط سريع ومتوسط طويل بس
const es = {}; for (const n in EMA) es[n] = chart.addLineSeries({color:EMA[n],lineWidth:1,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
// دقة الأسعار على حسب حجم السعر (عشان العملات الصغيرة زي PEPE متظهرش 0.00)
function precise(p){ const d = p>=1000?2 : p>=1?4 : Math.min(12, Math.ceil(-Math.log10(p))+4), f={priceFormat:{type:'price',precision:d,minMove:Math.pow(10,-d)}};
  cs.applyOptions(f); for (const n in es) es[n].applyOptions(f); }
// الدعم والمقاومة بيتحسبوا لايف من الشارت نفسه (بيتحركوا مع السعر)، وخطوط الصفقة (شراء/خروج/أهداف) ثابتة
const LIVE_LV={'دعم':'sup','مقاومة':'res'}, lvLines={};
for (const l of C.levels){ const ln=cs.createPriceLine({price:l.price,color:l.color,lineWidth:1,lineStyle:l.style,axisLabelVisible:true,title:l.title});
  if (LIVE_LV[l.title]) lvLines[LIVE_LV[l.title]]=ln; }
function liveLevels(x){ if(!x || !isFinite(x.sup) || !isFinite(x.res)) return;
  for (const [k,t,c] of [['sup','دعم','__UP__'],['res','مقاومة','__DOWN__']]){
    if (lvLines[k]) lvLines[k].applyOptions({price:x[k]});
    else lvLines[k]=cs.createPriceLine({price:x[k],color:c,lineWidth:1,lineStyle:2,axisLabelVisible:true,title:t}); } }
// لوحة MACD تحت الشارت (زي Binance) ومتزامنة معاه
const mel=$('m');
const mc = LightweightCharts.createChart(mel, {width:mel.clientWidth, height:mel.clientHeight||__MH__,
  layout:{background:{type:'solid',color:'#0B0E11'},textColor:'#848E9C',fontSize:11},
  grid:{vertLines:{color:'#1E2329'},horzLines:{color:'#1E2329'}},
  rightPriceScale:{borderColor:'#2B3139',minimumWidth:70}, timeScale:{visible:false}, crosshair:{mode:0},
  handleScroll:false, handleScale:false});
chart.priceScale('right').applyOptions({minimumWidth:70});
const mh = mc.addHistogramSeries({priceLineVisible:false,lastValueVisible:false});
const md = mc.addLineSeries({color:'#F0B90B',lineWidth:1,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
const me = mc.addLineSeries({color:'#E040FB',lineWidth:1,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
chart.timeScale().subscribeVisibleLogicalRangeChange(r=>{ if(r) mc.timeScale().setVisibleLogicalRange(r); });
let moved=false;  // لو المستخدم حرّك الشارت بإيده منرجعش نغيّر الزوم
function view(){ const n=bars.length; if(!n) return;
  chart.timeScale().setVisibleLogicalRange({from:Math.max(0,n-150), to:n+3}); }  // آخر 150 شمعة زي المنصات
new ResizeObserver(()=>{ chart.applyOptions({width:el.clientWidth}); mc.applyOptions({width:mel.clientWidth}); if(!moved) view(); }).observe(el);
el.addEventListener('mousedown',()=>moved=true); el.addEventListener('wheel',()=>moved=true); el.addEventListener('touchmove',()=>moved=true,{passive:true});

const SEC={'1m':60,'5m':300,'15m':900,'30m':1800,'1h':3600,'4h':14400,'1d':86400,'1w':604800};
let bars=[], ema={}, macd=[], dirty=false, ws=null, tf=C.tf, gen=0, restI=0, wsI=0, lastPrice=null, retry=0, got=false, dog=null;
const fmt = x => x>=1000 ? x.toLocaleString('en-US',{maximumFractionDigits:2}) : x>=1 ? x.toFixed(x>=100?2:4) : x.toPrecision(5);
const fmtV = x => x>=1e9?(x/1e9).toFixed(2)+'B':x>=1e6?(x/1e6).toFixed(2)+'M':x>=1e3?(x/1e3).toFixed(1)+'K':x.toFixed(0);
const status = (s,t) => { $('live').className = s; $('lt').textContent = t; };

function bar(k){ return {time:Math.floor(k[0]/1000)+OFF, open:+k[1], high:+k[2], low:+k[3], close:+k[4], volume:+k[5]}; }
function vol(b){ return {time:b.time, value:b.volume, color:(b.close>=b.open?'__UP__':'__DOWN__')+'66'}; }
function emaAll(){
  for (const n in EMA){ const k=2/(+n+1); let e=null; ema[n]=bars.map(b=>{ e = e===null? b.close : b.close*k + e*(1-k); return {time:b.time,value:e}; });
    es[n].setData(ema[n]); }
  macdAll(); nxAll(); legend();
}
function macdAll(){
  const k12=2/13,k26=2/27,k9=2/10; let a=null,b=null,s=null;
  macd = bars.map(x=>{ a=a===null?x.close:x.close*k12+a*(1-k12); b=b===null?x.close:x.close*k26+b*(1-k26);
    const d=a-b; s=s===null?d:d*k9+s*(1-k9); return {time:x.time,a,b,d,s}; });
  mh.setData(macd.map(hist)); md.setData(macd.map(m=>({time:m.time,value:m.d}))); me.setData(macd.map(m=>({time:m.time,value:m.s})));
}
function hist(m){ const h=m.d-m.s; return {time:m.time,value:h,color:h>=0?'__UP__':'__DOWN__'}; }
function macdLast(){
  const i=bars.length-1, x=bars[i], p=macd[i-1]; if(!p){ macdAll(); return; }
  const a=x.close*2/13+p.a*(11/13), b=x.close*2/27+p.b*(25/27), d=a-b, s=d*0.2+p.s*0.8;
  const m={time:x.time,a,b,d,s}; macd[i]=m; mh.update(hist(m)); md.update({time:m.time,value:d}); me.update({time:m.time,value:s});
}
function legend(){
  const i=bars.length-1; if(i<0) return;
  if (!PRO){ hint(i); return; }
  $('lg').innerHTML = Object.keys(EMA).map(n=>'<span style="color:'+EMA[n]+'">EMA('+n+'): '+fmt(ema[n][i].value)+'</span>').join('')+'<br>'+nxLegend();
  const m=macd[i]; if(m) $('ml').innerHTML='<span style="color:#F0B90B">DIF: '+m.d.toFixed(4)+'</span> &nbsp;<span style="color:#E040FB">DEA: '+m.s.toFixed(4)+'</span> &nbsp;<span class="'+(m.d-m.s>=0?'up':'down')+'">MACD: '+(m.d-m.s).toFixed(4)+'</span>';
}
// شرح بسيط للمبتدئ بيتحدث مع كل حركة
let hintAt=0;
function hint(i){
  const e25=ema[25][i].value, e99=ema[99][i].value, p=bars[i].close, prev=ema[25][Math.max(0,i-5)].value;
  $('lg').innerHTML='<span style="color:#F0B90B">— المتوسط السريع: '+fmt(e25)+'</span><span style="color:#A855F7">— المتوسط الطويل: '+fmt(e99)+'</span><br>'+nxLegend();
  const now=Date.now(); if(now-hintAt<1000) return; hintAt=now;
  let t, c;
  if (p>e25 && e25>e99 && e25>=prev){ t='🟢 <b>الاتجاه طالع</b>: السعر فوق المتوسطين، والمتوسط السريع بيطلع.'; c='__UP__'; }
  else if (p<e25 && e25<e99 && e25<=prev){ t='🔴 <b>الاتجاه نازل</b>: السعر تحت المتوسطين. الأفضل تستنى ومتشتريش دلوقتي.'; c='__DOWN__'; }
  else { t='🟡 <b>السوق محتار</b>: مفيش اتجاه واضح. استنى لحد ما السعر يثبت فوق الخط الأصفر.'; c='#F0B90B'; }
  const tfA=C.tfAr[tf]||tf;
  $('hint').style.borderRight='4px solid '+c;
  $('hint').innerHTML=t+'<br><span style="color:#848E9C;font-size:12px">كل شمعة = '+tfA+'. الخضرا: السعر قفل أعلى من ما فتح، والحمرا: قفل أقل. الخطوط الملونة = سعر الشراء والخروج والأهداف لو فيه صفقة. ★ NX = وقت شراء محتمل، ▼ NX = لو معاك بيع.</span>';
}
function emaLast(){
  for (const n in EMA){ const k=2/(+n+1), a=ema[n], i=bars.length-1, prev = i>0 ? a[i-1].value : bars[i].close;
    const p = {time:bars[i].time, value: bars[i].close*k + prev*(1-k)}; a[i]=p; es[n].update(p); }
  macdLast(); nxLast(); legend();
}
// ===== مؤشرات NX (براند NEXUS) =====
// NX Trend = تقاطع EMA 7/25 (الشريط تحت الشارت) · NX Signal = نفس درجة ثقة "تحليل Li" (0-100) لكل شمعة:
// ★ ذهبي = إشارة شراء · ▼ أحمر = إشارة بيع · ● = "استعد" (الإشارة بتتكوّن وقربت تكتمل)
const NXF = Object.assign({on:true,buy:true,sell:true,prep:true,trend:true,min:70}, JSON.parse(localStorage.getItem('nxf')||'{}'));
const nxSave = () => localStorage.setItem('nxf', JSON.stringify(NXF));
let nx7=[], nx25=[], nxSig=[], nxAt=0, nxN=0, nxPick=null;
const NXC={buy:'#F0B90B', sell:'__DOWN__', pbuy:'#F0B90B', psell:'__DOWN__'};
function nxBar(i){ return {time:bars[i].time,value:1,color:(nx7[i]>=nx25[i]?'__UP__':'__DOWN__')+(NXF.on&&NXF.trend?'':'00')}; }
function nxAll(){
  let a=null,b=null; nx7=[]; nx25=[];
  for (const x of bars){ a=a===null?x.close:x.close*0.25+a*0.75; b=b===null?x.close:x.close*2/26+b*24/26; nx7.push(a); nx25.push(b); }
  nxs.setData(bars.map((x,i)=>nxBar(i))); nxSignals();
}
function nxLast(){
  const i=bars.length-1; if(i<1 || nx7.length<i){ nxAll(); return; }
  const c=bars[i].close; nx7[i]=c*0.25+nx7[i-1]*0.75; nx25[i]=c*2/26+nx25[i-1]*24/26; nxs.update(nxBar(i));
  const now=Date.now(); if(bars.length!==nxN || now-nxAt>3000) nxSignals();
}
function nxEma(v,n){ const k=2/(n+1); let e=null; return v.map(x=>e=e===null?x:x*k+e*(1-k)); }
function nxWilder(v,n){ const o=new Array(v.length).fill(null); if(v.length<=n) return o; let a=0; for(let i=1;i<=n;i++) a+=v[i]; a/=n; o[n]=a;
  for(let i=n+1;i<v.length;i++){ a=(a*(n-1)+v[i])/n; o[i]=a; } return o; }
function nxScore(){
  const c=bars.map(b=>b.close), h=bars.map(b=>b.high), l=bars.map(b=>b.low), v=bars.map(b=>b.volume), N=c.length;
  const e20=nxEma(c,20), e50=nxEma(c,50), e200=nxEma(c,200);
  const up=c.map((x,i)=>i?Math.max(x-c[i-1],0):0), dn=c.map((x,i)=>i?Math.max(c[i-1]-x,0):0);
  const ag=nxWilder(up,14), al=nxWilder(dn,14);
  const tr=c.map((x,i)=>i?Math.max(h[i]-l[i],Math.abs(h[i]-c[i-1]),Math.abs(l[i]-c[i-1])):h[i]-l[i]), at=nxWilder(tr,14);
  const out=[], lo=NXF.min, pr=Math.max(40,NXF.min-20);
  for (let n=35;n<N;n++){
    const p=c[n], R=al[n]===0?100:100-100/(1+ag[n]/al[n]), T=at[n];
    let sup=Infinity,res=-Infinity,va=0; for(let j=n-30;j<n;j++){ if(l[j]<sup) sup=l[j]; if(h[j]>res) res=h[j]; } for(let j=n-20;j<n;j++) va+=v[j]; va/=20;
    const t= p>e50[n]&&e50[n]>e200[n]?'up':p<e50[n]&&e50[n]<e200[n]?'down':'side', vo=v[n-1]>va;
    const B=[['الاتجاه العام طالع (فوق EMA 50 و200)',t==='up',25],['السعر فوق EMA 20',p>e20[n],15],['RSI صحي (40–65)',R>=40&&R<=65,15],
             ['مش متشبّع شرا (RSI تحت 70)',R<70,10],['حجم أعلى من المتوسط',vo,10],['قريب من الدعم (أقل من 2 ATR)',p-sup<2*T,15],['فيه مساحة للمقاومة (أكتر من 2 ATR)',res-p>2*T,10]];
    const S=[['الاتجاه العام نازل (تحت EMA 50 و200)',t==='down',25],['السعر تحت EMA 20',p<e20[n],15],['RSI ضعيف (35–60)',R>=35&&R<=60,15],
             ['مش متشبّع بيع (RSI فوق 30)',R>30,10],['حجم أعلى من المتوسط',vo,10],['قريب من المقاومة (أقل من 2 ATR)',res-p<2*T,15],['فيه مساحة للدعم (أكتر من 2 ATR)',p-sup>2*T,10]];
    const buy=B.reduce((s,x)=>s+(x[1]?x[2]:0),0), sell=S.reduce((s,x)=>s+(x[1]?x[2]:0),0);
    let s=null, cf=Math.max(buy,sell);
    if (t!=='down' && buy>=sell){ cf=buy; s = t==='up'&&buy>=lo ? 'buy' : buy>=pr ? 'pbuy' : null; }
    else if (t!=='up'){ cf=sell; s = t==='down'&&sell>=lo ? 'sell' : sell>=pr ? 'psell' : null; }
    out[n]={s,c:cf,buy,sell,t,p,R,T,sup,res,e20:e20[n],checks:(s==='sell'||s==='psell'||(t==='down'))?S:B};
  }
  return out;
}
function nxShow(x){ return x && x.s && NXF.on && ((x.s==='buy'&&NXF.buy)||(x.s==='sell'&&NXF.sell)||(x.s[0]==='p'&&NXF.prep&&NXF[x.s.slice(1)])); }
function nxSignals(){
  nxAt=Date.now(); nxN=bars.length;
  if (bars.length<40){ cs.setMarkers([]); nxCard(); return; }
  const sc=nxScore(); nxSig=sc; const mk=[];
  for (let i=36;i<sc.length;i++){ const x=sc[i]; if(!nxShow(x)) continue; const pv=sc[i-1]&&sc[i-1].s;
    if (pv===x.s || (x.s[0]==='p' && pv===x.s.slice(1))) continue;   // أول شمعة في الإشارة بس
    if (x.s[0]==='p'){ const d=x.s.slice(1); let near=false;          // "استعد" مرة واحدة كل 12 شمعة عشان الشارت ميزحمش
      for (let j=Math.max(36,i-12);j<i;j++){ const y=sc[j]; if(y&&y.s&&(y.s===x.s||y.s===d)){ near=true; break; } } if(near) continue; }
    if (x.s==='buy') mk.push({time:bars[i].time,position:'belowBar',color:'#F0B90B',shape:'arrowUp',text:'★ NX '+x.c});
    else if (x.s==='sell') mk.push({time:bars[i].time,position:'aboveBar',color:'__DOWN__',shape:'arrowDown',text:'▼ NX '+x.c});
    else mk.push({time:bars[i].time,position:x.s==='pbuy'?'belowBar':'aboveBar',color:NXC[x.s]+'99',shape:'circle',size:0.6,text:'استعد'}); }
  nxMk={}; for (let i=36;i<sc.length;i++){ const x=sc[i]; if(x&&mk.some(m=>m.time===bars[i].time)) nxMk[bars[i].time]=x; }
  cs.setMarkers(mk); liveLevels(sc[sc.length-1]); nxCard(); legend();
}
// كارت NX جنب السعر: الإشارة وعواملها (ليه ظهرت) + إمتى تستعد
// الكارت بيتحدث لايف: كل صفقة بتحرّك السعر → إعادة حساب كل 3 ثواني (nxLast) + عدّاد "اتحدّث من كام ثانية"
const MOB = () => window.matchMedia('(max-width:700px)').matches;
let nxPickAt=0, nxKey='', nxPrev={};
function nxCard(){
  const box=$('nxc'); if(!box) return;
  if (nxPick!==null && Date.now()-nxPickAt>20000) nxPick=null;   // شمعة قديمة اخترتها: بنرجع للحالي لوحدنا بعد 20 ثانية
  const i = nxPick!==null && nxSig[nxPick] ? nxPick : bars.length-1, x=nxSig[i];
  if (!NXF.on || !x){ box.style.display='none'; return; }
  box.style.display='block';
  const mob=MOB(); box.classList.toggle('mob',mob);
  const ms=localStorage.getItem(mob?'nxminm':'nxmin');   // من غير إشارة أو في شارت صغير: الكارت بيبقى صغير لوحده
  box.classList.toggle('min', mob ? (ms!=='0' && nxPick===null)      // الفون: شريط ثابت تحت الشارت، تلمسه يفتح التفاصيل
                                  : (ms==='1' || (ms!=='0' && nxPick===null && (!x.s || el.clientHeight<450))));
  nxPlace();
  // لما الإشارة أو قوتها تتغير: الكارت بينوّر لحظة عشان تاخد بالك
  const key=x.s+'|'+x.c+'|'+x.t;
  if (nxPick===null){ if(nxKey && key!==nxKey){ box.classList.remove('flash'); void box.offsetWidth; box.classList.add('flash'); } nxKey=key; }
  const rs=x.R.toFixed(1), sr=fmt(x.sup)+' / '+fmt(x.res), cR=nxPick===null&&nxPrev.R&&nxPrev.R!==rs?' class="chg"':'', cS=nxPick===null&&nxPrev.sr&&nxPrev.sr!==sr?' class="chg"':'';
  if (nxPick===null) nxPrev={R:rs,sr};
  const tUp=nx7[i]>=nx25[i];
  if (box.classList.contains('min')){
    box.innerHTML = mob
      ? '<div class="mrow"><b style="color:'+(x.s?NXC[x.s]:'#848E9C')+'">'+({buy:'★ شراء',sell:'▼ بيع',pbuy:'● استعد للشراء',psell:'● استعد للبيع'}[x.s]||'NX: استنى')+'</b>'+
        '<span>NX <b>'+x.c+'</b></span><span>RSI <b'+cR+'>'+rs+'</b></span><span class="'+(tUp?'up':'down')+'">'+(tUp?'▲':'▼')+'</span>'+
        '<span class="lv"><i></i></span><span class="more">التفاصيل ▲</span></div>'
      : '<b style="color:'+(x.s?NXC[x.s]:'#848E9C')+'">⠿ NX '+x.c+'</b>';
    return; }
  const T={buy:'★ إشارة شراء',sell:'▼ إشارة بيع',pbuy:'● استعد للشراء',psell:'● استعد للبيع'}[x.s]||'NX: مفيش إشارة',
        col=x.s?NXC[x.s]:'#848E9C', tAr={up:'طالع ▲',down:'نازل ▼',side:'عرضي ↔'}[x.t];
  let tip='';
  const ex=Math.max(x.p-1.5*x.T,x.sup-0.3*x.T);
  if (x.s==='buy') tip='👉 <b>وقت شراء</b>: لو عايز تشتري ادخل. بيع عند '+fmt(x.p+2*(x.p-ex))+'، ولو نزل تحت '+fmt(ex)+' بيع واخرج.';
  else if (x.s==='sell') tip='👉 <b>لو معاك منها: ده وقت بيع</b> (أو بيع جزء). <b>لو مش معاك: متشتريش، استنى.</b>';
  else if (x.s==='pbuy') tip='استعد للشراء (لسه مش وقته): الإشارة بتكتمل لو السعر قفل فوق '+fmt(Math.max(x.e20,x.p))+' والاتجاه فضل طالع. منطقة الشراء الأحسن قرب الدعم '+fmt(x.sup)+' → '+fmt(x.sup+2*x.T)+'.';
  else if (x.s==='psell') tip='لو معاك منها خلي بالك: لو السعر قفل تحت '+fmt(Math.min(x.e20,x.p))+' أو كسر '+fmt(x.sup)+' يبقى وقت بيع. لو مش معاك: استنى.';
  else tip='مفيش فرصة واضحة. استنى لحد ما الثقة تقرب من '+NXF.min+'.';
  box.innerHTML=(mob?'':'<span class="grip" data-grip="1" title="اسحب الكارت لأي مكان">⠿⠿ اسحب ⠿⠿</span>')+
    '<div class="h"><b style="color:'+col+'">'+T+'</b><span><a data-a="help" title="يعني إيه NX؟">؟</a><a data-a="min" title="تصغير">'+(mob?'▼':'–')+'</a></span></div>'+
    (nxPick!==null?'<div class="sm">شمعة '+new Date((bars[i].time-OFF)*1000).toLocaleString('en-GB',{hour12:false}).slice(0,17)+' · <a data-a="live">ارجع للحالي</a> <span id="nxback"></span></div>'
                  :'<div class="lv" id="nxago"><i></i>لايف · اتحدّث دلوقتي</div>')+
    '<div class="mt"><i style="width:'+x.c+'%;background:'+col+'"></i></div><div class="sm">قوة الإشارة <b style="color:#EAECEF">'+x.c+'/100</b> ('+nxLvl(x.c)+') · شراء '+x.buy+' · بيع '+x.sell+'</div>'+
    '<table><tr><td>الاتجاه</td><td>'+tAr+'</td></tr><tr><td>NX Trend</td><td class="'+(tUp?'up':'down')+'">'+(tUp?'طالع':'نازل')+'</td></tr>'+
    '<tr><td>RSI</td><td'+cR+'>'+rs+'</td></tr><tr><td>دعم / مقاومة</td><td'+cS+'>'+sr+'</td></tr></table>'+
    '<div class="ck">'+x.checks.map(c=>(c[1]?'✅ ':'❌ ')+c[0]+' <span>('+c[2]+')</span>').join('<br>')+'</div>'+
    '<div class="tip">'+tip+'</div>';
}
setInterval(()=>{
  if (nxPick!==null){ const left=Math.ceil((20000-(Date.now()-nxPickAt))/1000), b=$('nxback');
    if (left<=0){ nxPick=null; nxCard(); } else if (b) b.textContent='(بيرجع لوحده خلال '+left+'ث)'; return; }
  const a=$('nxago'); if(!a || !nxAt) return; const sec=Math.round((Date.now()-nxAt)/1000);
  a.className='lv'+(sec>60?' old':'');
  a.lastChild.textContent = sec<=3 ? 'لايف · اتحدّث دلوقتي' : sec<=60 ? 'لايف · اتحدّث من '+sec+'ث' : 'السوق هادي · آخر تحديث من '+Math.round(sec/60)+' د';
},1000);
// فلتر NX: تختار تشوف إيه
function nxPanel(){
  const f=$('nxf');
  f.innerHTML='<b>فلتر NX</b>'+
    [['on','إظهار مؤشرات NX'],['trend','NX Trend (الشريط الملون)'],['buy','★ إشارات الشراء'],['sell','▼ إشارات البيع'],['prep','● "استعد" قبل الإشارة']]
      .map(([k,t])=>'<label><input type="checkbox" data-k="'+k+'"'+(NXF[k]?' checked':'')+'> '+t+'</label>').join('')+
    '<label>أقل ثقة للإشارة: <b id="nxmv">'+NXF.min+'</b><input type="range" min="50" max="95" step="5" value="'+NXF.min+'" data-k="min"></label>'+
    '<div class="sm">الفريم من الأزرار فوق الشارت. اضغط على أي إشارة في الشارت يظهرلك عواملها.</div>';
}
function nxBind(){
  const f=$('nxf'), c=$('nxc');
  f.onchange=e=>{ const k=e.target.dataset.k; if(!k) return; NXF[k]= k==='min' ? +e.target.value : e.target.checked; nxSave(); nxAll(); };
  f.oninput=e=>{ if(e.target.dataset.k==='min') $('nxmv').textContent=e.target.value; };
  c.onclick=e=>{ if(nxDragged){ nxDragged=false; return; } const a=e.target.dataset.a;
    const k=MOB()?'nxminm':'nxmin';
    if(a==='min'){ localStorage.setItem(k,'1'); nxPick=null; nxCard(); } else if(a==='live'){ nxPick=null; nxCard(); } else if(a==='help'){ nxHelp(); }
    else if(c.classList.contains('min')){ localStorage.setItem(k,'0'); nxCard(); } };
  // سحب الكارت: من الشريط اللي فوق (أو الكارت الصغير كله)، ومكانه بيتحفظ
  let st=null;
  c.addEventListener('pointerdown',e=>{ if(MOB() || !(e.target.dataset.grip||c.classList.contains('min'))) return;   // على الفون الكارت ثابت تحت الشارت
    st={x:e.clientX,y:e.clientY,l:c.offsetLeft,t:c.offsetTop,id:e.pointerId,go:false}; });
  window.addEventListener('pointermove',e=>{ if(!st||e.pointerId!==st.id) return; const dx=e.clientX-st.x, dy=e.clientY-st.y;
    if(!st.go){ if(Math.abs(dx)+Math.abs(dy)<5) return; st.go=true; c.classList.add('drag'); try{c.setPointerCapture(st.id);}catch(_){} }
    e.preventDefault(); nxPos={l:st.l+dx,t:st.t+dy}; nxPlace(); });
  const up=()=>{ if(!st) return; if(st.go){ nxDragged=true; c.classList.remove('drag'); localStorage.setItem('nxpos',JSON.stringify(nxPos)); } st=null; };
  window.addEventListener('pointerup',up); window.addEventListener('pointercancel',up);
  $('nxh').onclick=e=>{ if(e.target.classList.contains('x')) nxHelp(false); };
  // لمس/وقوف على أي إشارة في الشارت: شرح قصير ليها
  chart.subscribeCrosshairMove(pa=>{ const t=$('nxt');
    if(!pa||pa.time===undefined||!pa.point||!NXF.on){ t.style.display='none'; return; }
    const m=nxMk[pa.time]; if(!m){ t.style.display='none'; return; }
    t.innerHTML=nxExplain(m); t.style.display='block';
    const W=el.clientWidth, w=t.offsetWidth, h=t.offsetHeight;
    t.style.left=Math.max(4,Math.min(W-w-74,pa.point.x-w/2))+'px';
    t.style.top=(pa.point.y>h+30?pa.point.y-h-14:pa.point.y+18)+'px'; });
  chart.subscribeClick(pa=>{ if(!pa || pa.time===undefined) return; const i=bars.findIndex(b=>b.time===pa.time);
    if(i<0) return; const x=nxSig[i]; nxPick = x && x.s && i!==bars.length-1 ? i : null; nxPickAt=Date.now(); nxCard(); });
}
// مكان كارت التحليل (على الشمال افتراضيًا، وبتسحبه فوق/تحت براحتك)
let nxPos=null, nxDragged=false; try{ nxPos=JSON.parse(localStorage.getItem('nxpos')||'null'); }catch(e){}
function nxPlace(){ const c=$('nxc'); if(!c||!nxPos||MOB()) return;
  const W=el.clientWidth, H=el.clientHeight, w=c.offsetWidth||200, h=c.offsetHeight||30;
  nxPos.l=Math.max(0,Math.min(W-w-2,nxPos.l)); nxPos.t=Math.max(0,Math.min(H-Math.min(h,60),nxPos.t));
  c.style.left=nxPos.l+'px'; c.style.top=nxPos.t+'px'; }
const nxLvl = c => c>=90?'قوية جدًا':c>=80?'قوية':c>=70?'متوسطة':'ضعيفة';
let nxMk={};   // وقت الشمعة → الإشارة اللي عليها (للشرح لما تلمسها)
function nxExplain(x){
  const T={buy:'<b style="color:#F0B90B">★ NX '+x.c+' = وقت شراء محتمل</b><br>لو عايز تشتري، ده وقت دخول. ',
           sell:'<b style="color:__DOWN__">▼ NX '+x.c+' = وقت بيع محتمل</b><br>لو معاك منها: فكّر تبيع. لو مش معاك: استنى. ',
           pbuy:'<b style="color:#F0B90B">● استعد للشراء</b><br>الإشارة بتتكون ولسه مكتملتش. ',
           psell:'<b style="color:__DOWN__">● استعد</b><br>لو معاك منها خلي بالك، ممكن تبقى وقت بيع قريب. '}[x.s]||'';
  return T+'<span style="color:#848E9C">الرقم = قوة الإشارة من 100 ('+nxLvl(x.c)+'). '+(x.s[0]==='p'?'':'اضغط عليها تشوف السبب.')+'</span>';
}
function nxHelp(open){
  const h=$('nxh'); if(open===undefined) open=!h.classList.contains('open');
  h.innerHTML='<span class="x">✕</span><b>يعني إيه NX؟</b><br>'+
    'NX = <b>Nexus Signal</b>، مؤشر المنصة. <b>الرقم = قوة الإشارة من 100</b>، بيتحسب من 7 فلاتر (الاتجاه، المتوسطات، RSI، الحجم، الدعم والمقاومة).'+
    '<div class="r"><b>★ NX</b><span>أصفر تحت الشمعة = <b>وقت شراء محتمل</b>.</span></div>'+
    '<div class="r"><b style="color:__DOWN__">▼ NX</b><span>أحمر فوق الشمعة = <b style="color:__DOWN__">لو معاك منها وقت بيع</b>، لو مش معاك استنى.</span></div>'+
    '<div class="r"><b>●</b><span>"استعد" = الإشارة بتتكون، لسه مش وقتها.</span></div>'+
    '<div style="margin-top:4px">القوة: <b>70–79</b> متوسطة · <b>80–89</b> قوية · <b>90+</b> قوية جدًا. يعني <b>NX 75</b> إشارة متوسطة و<b>NX 85</b> إشارة قوية.</div>'+
    '<div style="color:#848E9C;margin-top:4px">المسها في الشارت تشوف شرحها، والكارت بتاع التحليل تسحبه فوق/تحت براحتك. الإشارة احتمال مش ضمان.</div>';
  h.classList.toggle('open',open);
}
function nxLegend(){
  const i=bars.length-1; if(i<0||!nx7.length||!NXF.on) return '';
  const t=nx7[i]>=nx25[i], s=nxSig[i];
  return '<span style="color:'+(t?'__UP__':'__DOWN__')+'">NX Trend: '+(t?'طالع ▲':'نازل ▼')+'</span>'+
    (s&&s.s?'<span style="color:'+NXC[s.s]+'">NX Signal: '+({buy:'★ شراء ',sell:'▼ بيع ',pbuy:'● استعد للشراء ',psell:'● استعد للبيع '}[s.s])+s.c+'/100</span>':'<span style="color:#5E6673">NX Signal: مفيش</span>');
}
function setPrice(p){
  const el=$('price'); el.textContent=fmt(p);
  const mid=$('mid'); mid.textContent=fmt(p); if(lastPrice!==null&&p!==lastPrice) mid.className=p>lastPrice?'up':'down';
  if (lastPrice!==null && p!==lastPrice){ const up=p>lastPrice; el.className=''; void el.offsetWidth; el.className=(up?'up fu':'down fd'); }
  lastPrice=p; document.title = fmt(p)+' '+C.title;
}

async function getJSON(path){
  let err;
  for (let i=0;i<C.hosts.rest.length;i++){
    const h = C.hosts.rest[(restI+i)%C.hosts.rest.length];
    try { const r = await fetch(h+path); if(!r.ok) throw new Error(r.status); restI=(restI+i)%C.hosts.rest.length; return await r.json(); }
    catch(e){ err=e; }
  }
  throw err;
}

async function load(){
  const my = ++gen; msg('');
  try {
    const k = await getJSON(`/klines?symbol=${C.symbol}&interval=${tf}&limit=500`);
    if (my!==gen) return;
    bars = k.map(bar);
    cs.setData(bars); vs.setData(bars.map(vol)); emaAll(); moved=false; view();
    precise(bars[bars.length-1].close);
    setPrice(bars[bars.length-1].close);
    try { const t = await getJSON(`/ticker/24hr?symbol=${C.symbol}`); ticker({P:t.priceChangePercent,h:t.highPrice,l:t.lowPrice,q:t.quoteVolume}); } catch(e){}
    connect(my); connectBook(my); bookSnapshot();
  } catch(e){
    status('off','مفيش اتصال');
    msg('مش قادر أوصل لأسعار Binance دلوقتي ('+C.symbol+'). اتأكد من النت، وهجرب تاني لوحدي.');
    setTimeout(()=>{ if(my===gen) load(); }, 5000);
  }
}

function ticker(t){
  const p=+t.P; $('chg').textContent=(p>=0?'+':'')+p.toFixed(2)+'%'; $('chg').className=p>=0?'up':'down';
  $('hi').textContent=fmt(+t.h); $('lo').textContent=fmt(+t.l); $('vol').textContent=fmtV(+t.q)+' $';
}

// كل صفقة بتتعمل في السوق: السعر والشمعة الأخيرة بيتحركوا فورًا (زي تطبيق Binance)
let lastT=0;
function trade(p, q, T){
  const n=bars.length; if(!n) return;
  lastT=T; const t=Math.floor(T/1000)+OFF, last=bars[n-1], len=SEC[tf]||3600;
  if (tf==='1w' || tf==='1d' ? false : t>=last.time+len){
    const start=last.time+Math.floor((t-last.time)/len)*len;
    bars.push({time:start,open:p,high:p,low:p,close:p,volume:q});
  } else {
    last.close=p; if(p>last.high) last.high=p; if(p<last.low) last.low=p; last.volume+=q;
  }
  lastPrice!==p && setPrice(p); dirty=true;
}
function frame(){
  if (dirty && bars.length){ dirty=false; const b=bars[bars.length-1]; cs.update(b); vs.update(vol(b)); emaLast(); }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
// عدّاد لقفلة الشمعة جنب السعر (زي Binance)
setInterval(()=>{
  const n=bars.length, c=$('cd'); if(!n || !SEC[tf] || tf==='1w'){ c.style.display='none'; return; }
  const now=Math.floor(Date.now()/1000)+OFF, left=bars[n-1].time+SEC[tf]-now;
  if (left<0){ c.style.display='none'; return; }
  const h=Math.floor(left/3600), m=Math.floor(left%3600/60), sct=left%60, z=x=>String(x).padStart(2,'0');
  c.textContent=(h?z(h)+':':'')+z(m)+':'+z(sct);
  const y=cs.priceToCoordinate(bars[n-1].close);
  if (y==null){ c.style.display='none'; return; }
  c.style.top=(y+11)+'px'; c.style.display='block';
},1000);

// ===== دفتر الأوامر وآخر الصفقات (وضع المحترف) =====
let tradesL=[], bookWs=null, bookI=0;
function addTrade(p,q,T,sell){
  if(!PRO) return;
  tradesL.unshift({p,q,T,sell}); if(tradesL.length>22) tradesL.length=22; tradesDirty=true;
}
let tradesDirty=false;
setInterval(()=>{ if(!tradesDirty) return; tradesDirty=false;
  $('trades').innerHTML = tradesL.map(t=>{ const d=new Date(t.T);
    return '<div class="row"><span class="'+(t.sell?'down':'up')+'">'+fmt(t.p)+'</span><span class="q">'+fmtQ(t.q)+'</span><span class="q">'+d.toTimeString().slice(0,8)+'</span></div>'; }).join('');
},250);
const fmtQ = x => x>=1000?fmtV(x):x>=1?x.toFixed(3):x.toPrecision(3);
function book(bids, asks){
  const a=asks.slice(0,10).map(x=>[+x[0],+x[1]]).reverse(), b=bids.slice(0,10).map(x=>[+x[0],+x[1]]);
  const mx=Math.max(...a.map(x=>x[1]),...b.map(x=>x[1]),1e-12);
  const row=(x,c)=>'<div class="row"><i style="width:'+(x[1]/mx*100).toFixed(1)+'%;background:'+c+'"></i><span style="color:'+c+'">'+fmt(x[0])+'</span><span class="q">'+fmtQ(x[1])+'</span></div>';
  $('asks').innerHTML=a.map(x=>row(x,'__DOWN__')).join(''); $('bids').innerHTML=b.map(x=>row(x,'__UP__')).join('');
}
function connectBook(my){
  if(!PRO) return;
  if (bookWs){ bookWs.onclose=null; bookWs.close(); }
  const hs=C.hosts.book, s=C.symbol.toLowerCase();
  bookWs=new WebSocket(hs[bookI%hs.length]+'?streams='+s+'@depth20@100ms');
  let ok=false; const t=setTimeout(()=>{ if(!ok && my===gen){ bookI++; connectBook(my); } },15000);
  bookWs.onmessage=ev=>{ const d=(JSON.parse(ev.data).data)||{}; const bids=d.bids||d.b, asks=d.asks||d.a;
    if(bids&&asks){ ok=true; clearTimeout(t); book(bids,asks); } };
  bookWs.onclose=()=>{ clearTimeout(t); if(my===gen) setTimeout(()=>{ if(my===gen){ bookI++; connectBook(my); } },3000); };
  bookWs.onerror=()=>{ try{bookWs.close();}catch(e){} };
}
async function bookSnapshot(){
  if(!PRO) return;
  try { const d=await getJSON(`/depth?symbol=${C.symbol}&limit=20`); book(d.bids,d.asks); } catch(e){}
  try { const t=await getJSON(`/aggTrades?symbol=${C.symbol}&limit=22`); t.forEach(x=>addTrade(+x.p,+x.q,x.T,x.m)); } catch(e){}
}

function connect(my){
  if (ws) { ws.onclose=null; ws.close(); }
  const s = C.symbol.toLowerCase();
  const url = C.hosts.ws[wsI % C.hosts.ws.length] + `?streams=${s}@aggTrade/${s}@kline_${tf}/${s}@ticker`;
  ws = new WebSocket(url);
  got=false; clearTimeout(dog);
  ws.onopen = () => {
    retry=0; status('','متصل · مستني أول صفقة…');
    // لو مفيش ولا سعر وصل في 30 ثانية: نجرب السيرفر التاني (أو السوق هادي، زي السلع يوم الويك إند)
    dog = setTimeout(()=>{ if(my===gen && !got && C.hosts.ws.length>1){ wsI++; connect(my); }
                           else if(my===gen && !got){ status('','متصل · السوق هادي دلوقتي'); } }, 30000);
  };
  ws.onmessage = ev => {
    if (my!==gen) return;
    const m = JSON.parse(ev.data), d = m.data||m;
    if (!got && (d.e==='kline'||d.e==='24hrTicker'||d.e==='aggTrade')) { got=true; clearTimeout(dog); status('on','لايف · لحظة بلحظة'); }
    if (d.e==='kline'){
      const k=d.k, b={time:Math.floor(k.t/1000)+OFF, open:+k.o, high:+k.h, low:+k.l, close:+k.c, volume:+k.v};
      if (lastT>d.E && lastPrice!==null){ b.close=lastPrice; b.high=Math.max(b.high,lastPrice); b.low=Math.min(b.low,lastPrice); }  // الصفقة أحدث من الشمعة
      const last = bars[bars.length-1];
      if (last && b.time===last.time) bars[bars.length-1]=b; else if (!last || b.time>last.time) bars.push(b); else return;
      cs.update(b); vs.update(vol(b)); emaLast(); setPrice(b.close);
    } else if (d.e==='aggTrade'){ trade(+d.p, +d.q, d.T); addTrade(+d.p, +d.q, d.T, d.m); }
    else if (d.e==='24hrTicker'){ ticker(d); }
  };
  ws.onclose = () => {
    if (my!==gen) return;
    clearTimeout(dog);
    status('off','الاتصال وقع… بيرجع'); wsI++; retry=Math.min(retry+1,6);
    setTimeout(()=>{ if(my===gen) connect(my); }, 1000*retry);
  };
  ws.onerror = () => { try{ws.close();}catch(e){} };
}

const box=$('tfs');
for (const i of C.intervals){ const b=document.createElement('button'); b.textContent=C.tfAr[i]; b.dataset.i=i;
  if(i===tf) b.className='a';
  b.onclick=()=>{ tf=i; [...box.children].forEach(x=>{ if(x.dataset.i) x.className = x.dataset.i===tf?'a':''; }); load(); };
  box.appendChild(b); }
const nb=document.createElement('button'); nb.className='nx on'; nb.textContent='⚙ NX'; nb.title='فلتر مؤشرات NX: اختار تشوف إيه';
nb.onclick=()=>{ const f=$('nxf'); f.classList.toggle('open'); nb.className='nx'+(f.classList.contains('open')||NXF.on?' on':''); };
box.appendChild(nb);
const qb=document.createElement('button'); qb.className='nxq'; qb.textContent='؟'; qb.title='يعني إيه NX 75 و NX 85؟';
qb.onclick=()=>nxHelp(); box.appendChild(qb);
nxPanel(); nxBind();
// الفون: الشارت ياخد طول الشاشة كله (والـ MACD أصغر شوية)
function fit(){
  const r=document.documentElement.style;
  if (!MOB()){ if(fit.on){ r.removeProperty('--H'); r.removeProperty('--MH'); fit.on=false; chart.applyOptions({height:el.clientHeight}); mc.applyOptions({height:mel.clientHeight}); } return; }
  fit.on=true; if (PRO) r.setProperty('--MH','90px');
  const used=$('bar').offsetHeight+$('tfs').offsetHeight+(PRO?90:$('hint').offsetHeight)+4;
  r.setProperty('--H',Math.max(300,window.innerHeight-used)+'px');
  chart.applyOptions({height:el.clientHeight}); mc.applyOptions({height:mel.clientHeight}); nxCard();
}
fit(); window.addEventListener('resize',()=>{ clearTimeout(fit.t); fit.t=setTimeout(fit,150); });
const n=document.createElement('span'); n.id='note'; n.textContent='المصدر: '+C.note; box.appendChild(n);
load();
})();
</script></body></html>"""


STRIP = ["BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "GOLD", "SILVER", "OIL", "BRENT"]
STRIP_AR = {"GOLD": "الذهب", "SILVER": "الفضة", "OIL": "البترول", "BRENT": "برنت"}


def ticker_strip_html(symbols: list[str] | None = None) -> str:
    """شريط أسعار لحظي فوق (زي المنصات): متوصل بـ Binance بالـ WebSocket، من غير أي تحديث يدوي."""
    items = []
    for s in symbols or STRIP:
        market, sym, _ = feed_for(s)
        items.append({"key": s, "name": STRIP_AR.get(s, s), "market": market, "sym": sym})
    cfg = {"items": items, "hosts": HOSTS}
    return _STRIP.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)).replace("__UP__", UP).replace("__DOWN__", DOWN)


_STRIP = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;background:#0B0E11;font-family:'Segoe UI',Tahoma,sans-serif;overflow:hidden}
#w{overflow:hidden;direction:ltr}
#s{display:flex;gap:6px;padding:4px 2px;width:max-content;animation:m 45s linear infinite}
#w:hover #s{animation-play-state:paused}
@keyframes m{from{transform:translateX(0)}to{transform:translateX(-50%)}}
.t{flex:0 0 auto;background:#181A20;border:1px solid #2B3139;border-radius:8px;padding:5px 12px;color:#EAECEF;font-size:13px;white-space:nowrap}
.t b{margin-right:8px;color:#EAECEF;unicode-bidi:isolate} .t span{font-weight:700;margin-right:6px;transition:color .3s;unicode-bidi:isolate;direction:ltr;display:inline-block}
.up{color:__UP__} .down{color:__DOWN__} .f{color:#848E9C}
</style></head><body><div id="w"><div id="s"></div></div><script>
(function(){
const C = __CFG__, box = document.getElementById('s'), el = {}, last = {};
const fmt = x => x>=1000 ? x.toLocaleString('en-US',{maximumFractionDigits:2}) : x>=1 ? x.toFixed(x>=100?2:4) : x.toPrecision(5);
// القائمة مكررة مرتين عشان الشريط يلف من غير ما يقطع
for (let r=0;r<2;r++) for (const it of C.items){ const d=document.createElement('div'); d.className='t';
  d.innerHTML='<b>'+it.name+'</b><span class="p f">…</span><span class="c f"></span>'; box.appendChild(d);
  (el[it.sym] ||= []).push({p:d.querySelector('.p'), c:d.querySelector('.c')}); }
function show(sym, c, o){
  const es=el[sym]; if(!es) return; c=+c; o=+o;
  const dir = last[sym]!==undefined && c!==last[sym] ? (c>last[sym]?'up':'down') : null; last[sym]=c;
  for (const e of es){ e.p.textContent=fmt(c); if(dir) e.p.className='p '+dir;
    if(o){ const ch=(c-o)/o*100; e.c.textContent=(ch>=0?'+':'')+ch.toFixed(2)+'%'; e.c.className='c '+(ch>=0?'up':'down'); } }
}
function open(market){
  const syms=C.items.filter(i=>i.market===market).map(i=>i.sym); if(!syms.length) return;
  // أول قيمة من REST، وبعدين لحظي بالـ WebSocket
  for (const s of syms) fetch(C.hosts[market].rest[0]+'/ticker/24hr?symbol='+s).then(r=>r.json()).then(t=>show(s,t.lastPrice,t.openPrice)).catch(()=>{});
  let i=0;
  const go=()=>{ const ws=new WebSocket(C.hosts[market].ws[i%C.hosts[market].ws.length]+'?streams='+syms.map(s=>s.toLowerCase()+'@miniTicker').join('/'));
    ws.onmessage=ev=>{ const d=(JSON.parse(ev.data).data)||{}; if(d.e==='24hrMiniTicker') show(d.s,d.c,d.o); };
    ws.onclose=()=>{ i++; setTimeout(go,3000); }; ws.onerror=()=>{ try{ws.close();}catch(e){} }; };
  go();
}
open('spot'); open('futures');
})();
</script></body></html>"""


def market_board_html(symbols: list[str], mode: str = "pro") -> str:
    """لوحة أسعار السوق زي صفحة Markets في Binance: كل سعر بيتحرك لحظيًا بالـ WebSocket."""
    items, seen = [], set()
    for s in symbols:
        try:
            market, sym, _ = feed_for(s)
        except Exception:
            continue
        if sym in seen:
            continue
        seen.add(sym)
        items.append({"name": STRIP_AR.get(resolve(s).key, resolve(s).key), "market": market, "sym": sym})
    cfg = {"items": items, "hosts": HOSTS, "pro": mode != "beginner"}
    return _BOARD.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)).replace("__UP__", UP).replace("__DOWN__", DOWN)


def board_height(symbols: list[str]) -> int:
    return 52 + 37 * len(dict.fromkeys(symbols))


_BOARD = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;background:#0B0E11;color:#EAECEF;font-family:'Segoe UI',Tahoma,sans-serif}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums;direction:ltr}
th{color:#848E9C;font-weight:500;font-size:12px;text-align:right;padding:8px 12px;border-bottom:1px solid #2B3139;background:#181A20}
th:first-child,td:first-child{text-align:left}
td{padding:8px 12px;border-bottom:1px solid #1E2329;text-align:right;white-space:nowrap}
tr:hover td{background:#181A20}
td.n b{font-weight:700} td.n small{color:#848E9C;margin-left:6px}
td.p{font-weight:700;transition:background .4s}
.up{color:__UP__} .down{color:__DOWN__} .f-up{background:#0ECB8126} .f-down{background:#F6465D26}
.pill{display:inline-block;min-width:74px;text-align:center;padding:3px 8px;border-radius:5px;font-weight:700;color:#fff}
.pill.up{background:__UP__} .pill.down{background:__DOWN__}
.word{font-size:12px;color:#848E9C}
</style></head><body><table><thead><tr id="h"></tr></thead><tbody id="b"></tbody></table><script>
(function(){
const C=__CFG__, $=id=>document.getElementById(id), rows={}, last={};
const fmt = x => x>=1000 ? x.toLocaleString('en-US',{maximumFractionDigits:2}) : x>=1 ? x.toFixed(x>=100?2:4) : x.toPrecision(5);
const fmtV = x => x>=1e9?(x/1e9).toFixed(2)+'B':x>=1e6?(x/1e6).toFixed(2)+'M':x>=1e3?(x/1e3).toFixed(1)+'K':x.toFixed(0);
const cols = C.pro ? ['الأصل','آخر سعر','تغيّر 24س','أعلى 24س','أقل 24س','حجم 24س ($)'] : ['الأصل','السعر دلوقتي','النهارده','يعني إيه؟'];
$('h').innerHTML = cols.map(c=>'<th>'+c+'</th>').join('');
for (const it of C.items){ const tr=document.createElement('tr');
  tr.innerHTML = '<td class="n"><b>'+it.name+'</b><small>'+it.sym+'</small></td><td class="p">…</td><td><span class="pill">-</span></td>'
    + (C.pro ? '<td class="hi">-</td><td class="lo">-</td><td class="v">-</td>' : '<td class="word">-</td>');
  $('b').appendChild(tr); rows[it.sym]=tr; }
function show(d){
  const tr=rows[d.s]; if(!tr) return; const c=+d.c, o=+d.o, ch=o?(c-o)/o*100:0, p=tr.querySelector('.p');
  if (last[d.s]!==undefined && c!==last[d.s]){ const up=c>last[d.s]; p.className='p '+(up?'up f-up':'down f-down'); setTimeout(()=>p.classList.remove('f-up','f-down'),400); }
  last[d.s]=c; p.textContent=fmt(c);
  const pill=tr.querySelector('.pill'); pill.textContent=(ch>=0?'+':'')+ch.toFixed(2)+'%'; pill.className='pill '+(ch>=0?'up':'down');
  if (C.pro){ tr.querySelector('.hi').textContent=fmt(+d.h); tr.querySelector('.lo').textContent=fmt(+d.l); tr.querySelector('.v').textContent=fmtV(+d.q); }
  else { tr.querySelector('.word').textContent = ch>2?'طالع جامد النهارده':ch>0?'طالع شوية':ch>-2?'نازل شوية':'نازل جامد النهارده'; }
}
function open(market){
  const syms=C.items.filter(i=>i.market===market).map(i=>i.sym); if(!syms.length) return;
  for (const s of syms) fetch(C.hosts[market].rest[0]+'/ticker/24hr?symbol='+s).then(r=>r.json())
    .then(t=>show({s,c:t.lastPrice,o:t.openPrice,h:t.highPrice,l:t.lowPrice,q:t.quoteVolume})).catch(()=>{});
  let i=0;
  const go=()=>{ const ws=new WebSocket(C.hosts[market].ws[i%C.hosts[market].ws.length]+'?streams='+syms.map(s=>s.toLowerCase()+'@miniTicker').join('/'));
    ws.onmessage=ev=>{ const d=(JSON.parse(ev.data).data)||{}; if(d.e==='24hrMiniTicker') show(d); };
    ws.onclose=()=>{ i++; setTimeout(go,3000); }; ws.onerror=()=>{ try{ws.close();}catch(e){} }; };
  go();
}
open('spot'); open('futures');
})();
</script></body></html>"""
