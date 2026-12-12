"""شارت احترافي بشكل المنصات العالمية (Binance وغيرها).

مبني على مكتبة TradingView Lightweight Charts (مفتوحة المصدر، رخصة Apache-2.0،
https://github.com/tradingview/lightweight-charts). المكتبة بتتحمّل من الإنترنت جوه الشارت.
بيعرض: شموع + حجم تداول + متوسطات 20/50/200 + دعم/مقاومة + خطوط الصفقة (دخول/وقف/أهداف).
"""

import json
import math

from .analyzer import Analysis

LIB = "https://unpkg.com/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js"
UP, DOWN = "#0ECB81", "#F6465D"
BARS = 300


def _t(ts) -> int:
    return int(ts.timestamp())


def _num(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def chart_data(a: Analysis, setup=None, bars: int = BARS) -> dict:
    d = a.candles.tail(bars)
    candles, volume = [], []
    lines = {"ema20": [], "ema50": [], "ema200": []}
    for ts, r in d.iterrows():
        t = _t(ts)
        candles.append({"time": t, "open": float(r["open"]), "high": float(r["high"]),
                        "low": float(r["low"]), "close": float(r["close"])})
        v = _num(r.get("volume"))
        if v is not None:
            volume.append({"time": t, "value": v,
                           "color": (UP if r["close"] >= r["open"] else DOWN) + "66"})
        for k in lines:
            y = _num(r.get(k))
            if y is not None:
                lines[k].append({"time": t, "value": y})
    levels = [
        {"price": a.support, "color": UP, "title": "دعم", "style": 2},
        {"price": a.resistance, "color": DOWN, "title": "مقاومة", "style": 2},
    ]
    if setup is not None:
        levels += [
            {"price": setup.entry, "color": "#F0B90B", "title": "دخول", "style": 0},
            {"price": setup.stop, "color": DOWN, "title": "وقف", "style": 0},
            {"price": setup.target1, "color": UP, "title": "هدف 1", "style": 0},
            {"price": setup.target2, "color": UP, "title": "هدف 2", "style": 1},
        ]
    return {"candles": candles, "volume": volume, "lines": lines, "levels": levels}


def pro_chart_html(a: Analysis, setup=None, height: int = 620) -> str:
    data = json.dumps(chart_data(a, setup))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>
html,body{{margin:0;padding:0;background:#0B0E11;font-family:'Segoe UI',Tahoma,sans-serif}}
#wrap{{position:relative;direction:ltr}}
#legend{{position:absolute;left:12px;top:8px;z-index:3;color:#EAECEF;font-size:12px;pointer-events:none}}
#legend b{{color:#F0B90B}} .e20{{color:#F0B90B}} .e50{{color:#3B82F6}} .e200{{color:#A855F7}}
#err{{color:#848E9C;padding:20px;display:none}}
</style></head><body>
<div id="wrap"><div id="legend"><b>{a.symbol}</b> · {a.timeframe} &nbsp;
<span class="e20">EMA20</span> <span class="e50">EMA50</span> <span class="e200">EMA200</span></div>
<div id="c" style="height:{height}px"></div></div>
<div id="err">الشارت محتاج إنترنت عشان يتحمّل.</div>
<script src="{LIB}"></script>
<script>
(function(){{
  if (!window.LightweightCharts) {{ document.getElementById('err').style.display='block'; return; }}
  const D = {data};
  const el = document.getElementById('c');
  const chart = LightweightCharts.createChart(el, {{
    width: el.clientWidth, height: {height},
    layout: {{ background: {{type:'solid', color:'#0B0E11'}}, textColor:'#848E9C', fontSize:12 }},
    grid: {{ vertLines:{{color:'#1E2329'}}, horzLines:{{color:'#1E2329'}} }},
    rightPriceScale: {{ borderColor:'#2B3139' }},
    timeScale: {{ borderColor:'#2B3139', timeVisible:true, secondsVisible:false }},
    crosshair: {{ mode: 0 }},
  }});
  const c = chart.addCandlestickSeries({{ upColor:'{UP}', downColor:'{DOWN}', borderVisible:false,
    wickUpColor:'{UP}', wickDownColor:'{DOWN}' }});
  c.setData(D.candles);
  if (D.volume.length) {{
    const v = chart.addHistogramSeries({{ priceFormat:{{type:'volume'}}, priceScaleId:'' }});
    v.priceScale().applyOptions({{ scaleMargins:{{ top:0.82, bottom:0 }} }});
    v.setData(D.volume);
  }}
  const colors = {{ema20:'#F0B90B', ema50:'#3B82F6', ema200:'#A855F7'}};
  for (const k in D.lines) {{
    const s = chart.addLineSeries({{ color:colors[k], lineWidth:1, priceLineVisible:false, lastValueVisible:false }});
    s.setData(D.lines[k]);
  }}
  for (const l of D.levels) {{
    c.createPriceLine({{ price:l.price, color:l.color, lineWidth:1, lineStyle:l.style, axisLabelVisible:true, title:l.title }});
  }}
  chart.timeScale().fitContent();
  new ResizeObserver(() => chart.applyOptions({{ width: el.clientWidth }})).observe(el);
}})();
</script></body></html>"""
