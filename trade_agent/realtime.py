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
    },
    "futures": {
        "rest": ["https://fapi.binance.com/fapi/v1"],
        "ws": ["wss://fstream.binance.com/market/stream", "wss://fstream.binance.com/stream"],
    },
}

INTERVALS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"]
TF_AR = {"1m": "1د", "5m": "5د", "15m": "15د", "30m": "30د", "1h": "1س", "4h": "4س", "1d": "يوم", "1w": "أسبوع"}


def feed_for(symbol: str) -> tuple[str, str, str]:
    """يرجع (نوع السوق، رمز Binance، اسم للعرض)."""
    a = resolve(symbol)
    if a.key in COMMODITY_FEEDS:
        market, sym = COMMODITY_FEEDS[a.key]
        return market, sym, a.name_ar
    return "spot", f"{a.key}USDT", f"{a.key}/USDT"


def realtime_html(symbol: str, timeframe: str = "1h", levels: list[dict] | None = None, height: int = 680) -> str:
    market, sym, title = feed_for(symbol)
    cfg = {
        "symbol": sym, "title": title, "market": market, "tf": timeframe if timeframe in INTERVALS else "1h",
        "hosts": HOSTS[market], "levels": levels or [], "intervals": INTERVALS, "tfAr": TF_AR,
        "note": "عقود Binance الدائمة كمصدر سعر لحظي (ممكن تفرق سنتات عن منصتك)" if market == "futures" else "Binance Spot",
    }
    return (_TEMPLATE
            .replace("__CFG__", json.dumps(cfg, ensure_ascii=False))
            .replace("__LIB__", LIB).replace("__UP__", UP).replace("__DOWN__", DOWN)
            .replace("__H__", str(height)))


def levels_from(a, setup=None) -> list[dict]:
    lv = [
        {"price": a.support, "color": UP, "title": "دعم", "style": 2},
        {"price": a.resistance, "color": DOWN, "title": "مقاومة", "style": 2},
    ]
    if setup is not None:
        lv += [
            {"price": setup.entry, "color": "#F0B90B", "title": "دخول", "style": 0},
            {"price": setup.stop, "color": DOWN, "title": "وقف", "style": 0},
            {"price": setup.target1, "color": UP, "title": "هدف 1", "style": 0},
            {"price": setup.target2, "color": UP, "title": "هدف 2", "style": 1},
        ]
    return lv


_TEMPLATE = r"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>
html,body{margin:0;padding:0;background:#0B0E11;color:#EAECEF;font-family:'Segoe UI',Tahoma,sans-serif}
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
#note{margin-left:auto;font-size:11px;color:#5E6673;align-self:center}
#c{position:relative;height:__H__px;border:1px solid #2B3139;border-top:none;border-radius:0 0 10px 10px;overflow:hidden;direction:ltr}
#msg{position:absolute;inset:0;display:none;align-items:center;justify-content:center;color:#848E9C;z-index:5;text-align:center;direction:rtl;padding:20px}
.up{color:__UP__} .down{color:__DOWN__}
</style></head><body>
<div id="bar"><span id="name"></span><span id="price">…</span>
<span class="st">تغيّر 24س<b id="chg">-</b></span><span class="st">أعلى 24س<b id="hi">-</b></span>
<span class="st">أقل 24س<b id="lo">-</b></span><span class="st">حجم 24س<b id="vol">-</b></span>
<span id="live"><i></i><span id="lt">بيتوصل…</span></span></div>
<div id="tfs"></div>
<div id="c"><div id="msg"></div></div>
<script src="__LIB__"></script>
<script>
(function(){
const C = __CFG__;
const $ = id => document.getElementById(id);
const msg = t => { const m=$('msg'); m.textContent=t; m.style.display=t?'flex':'none'; };
if (!window.LightweightCharts) { msg('الشارت محتاج إنترنت عشان يتحمّل.'); return; }
$('name').textContent = C.title;
const OFF = -new Date().getTimezoneOffset()*60;  // نعرض الوقت بتوقيت جهازك
const el = $('c');
const chart = LightweightCharts.createChart(el, {
  width: el.clientWidth, height: __H__,
  layout:{background:{type:'solid',color:'#0B0E11'},textColor:'#848E9C',fontSize:12},
  grid:{vertLines:{color:'#1E2329'},horzLines:{color:'#1E2329'}},
  rightPriceScale:{borderColor:'#2B3139'}, timeScale:{borderColor:'#2B3139',timeVisible:true,secondsVisible:false},
  crosshair:{mode:0},
});
const cs = chart.addCandlestickSeries({upColor:'__UP__',downColor:'__DOWN__',borderVisible:false,wickUpColor:'__UP__',wickDownColor:'__DOWN__'});
const vs = chart.addHistogramSeries({priceFormat:{type:'volume'},priceScaleId:''});
vs.priceScale().applyOptions({scaleMargins:{top:0.82,bottom:0}});
const EMA = {20:'#F0B90B',50:'#3B82F6',200:'#A855F7'};
const es = {}; for (const n in EMA) es[n] = chart.addLineSeries({color:EMA[n],lineWidth:1,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
for (const l of C.levels) cs.createPriceLine({price:l.price,color:l.color,lineWidth:1,lineStyle:l.style,axisLabelVisible:true,title:l.title});
let moved=false;  // لو المستخدم حرّك الشارت بإيده منرجعش نغيّر الزوم
function view(){ const n=bars.length; if(!n) return;
  chart.timeScale().setVisibleLogicalRange({from:Math.max(0,n-150), to:n+3}); }  // آخر 150 شمعة زي المنصات
new ResizeObserver(()=>{ chart.applyOptions({width:el.clientWidth}); if(!moved) view(); }).observe(el);
el.addEventListener('mousedown',()=>moved=true); el.addEventListener('wheel',()=>moved=true);

let bars=[], ema={}, ws=null, tf=C.tf, gen=0, restI=0, wsI=0, lastPrice=null, retry=0, got=false, dog=null;
const fmt = x => x>=1000 ? x.toLocaleString('en-US',{maximumFractionDigits:2}) : x>=1 ? x.toFixed(x>=100?2:4) : x.toPrecision(5);
const fmtV = x => x>=1e9?(x/1e9).toFixed(2)+'B':x>=1e6?(x/1e6).toFixed(2)+'M':x>=1e3?(x/1e3).toFixed(1)+'K':x.toFixed(0);
const status = (s,t) => { $('live').className = s; $('lt').textContent = t; };

function bar(k){ return {time:Math.floor(k[0]/1000)+OFF, open:+k[1], high:+k[2], low:+k[3], close:+k[4], volume:+k[5]}; }
function vol(b){ return {time:b.time, value:b.volume, color:(b.close>=b.open?'__UP__':'__DOWN__')+'66'}; }
function emaAll(){
  for (const n in EMA){ const k=2/(+n+1); let e=null; ema[n]=bars.map(b=>{ e = e===null? b.close : b.close*k + e*(1-k); return {time:b.time,value:e}; });
    es[n].setData(ema[n]); }
}
function emaLast(){
  for (const n in EMA){ const k=2/(+n+1), a=ema[n], i=bars.length-1, prev = i>0 ? a[i-1].value : bars[i].close;
    const p = {time:bars[i].time, value: bars[i].close*k + prev*(1-k)}; a[i]=p; es[n].update(p); }
}
function setPrice(p){
  const el=$('price'); el.textContent=fmt(p);
  if (lastPrice!==null && p!==lastPrice){ el.className = p>lastPrice?'up':'down'; }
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
    setPrice(bars[bars.length-1].close);
    try { const t = await getJSON(`/ticker/24hr?symbol=${C.symbol}`); ticker({P:t.priceChangePercent,h:t.highPrice,l:t.lowPrice,q:t.quoteVolume}); } catch(e){}
    connect(my);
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

function connect(my){
  if (ws) { ws.onclose=null; ws.close(); }
  const s = C.symbol.toLowerCase();
  const url = C.hosts.ws[wsI % C.hosts.ws.length] + `?streams=${s}@kline_${tf}/${s}@ticker`;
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
    if (!got && (d.e==='kline'||d.e==='24hrTicker')) { got=true; clearTimeout(dog); status('on','لايف · لحظة بلحظة'); }
    if (d.e==='kline'){
      const k=d.k, b={time:Math.floor(k.t/1000)+OFF, open:+k.o, high:+k.h, low:+k.l, close:+k.c, volume:+k.v};
      const last = bars[bars.length-1];
      if (last && b.time===last.time) bars[bars.length-1]=b; else if (!last || b.time>last.time) bars.push(b); else return;
      cs.update(b); vs.update(vol(b)); emaLast(); setPrice(b.close);
    } else if (d.e==='24hrTicker'){ ticker(d); }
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
