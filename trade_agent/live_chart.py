"""شارت لايف زي Binance، باستخدام ويدجت TradingView المجانية (أسعار لحظية وكل الفريمات)."""

import json

from .assets import resolve

TV_SYMBOLS = {
    "GOLD": "OANDA:XAUUSD",     # الذهب فوري (Spot)
    "SILVER": "OANDA:XAGUSD",   # الفضة فوري
    "OIL": "TVC:USOIL",         # خام أمريكي
    "BRENT": "TVC:UKOIL",       # برنت
}

TV_INTERVALS = {"1m": "1", "5m": "5", "15m": "15", "30m": "30", "1h": "60", "4h": "240", "1d": "D", "1w": "W"}


def tv_symbol(symbol: str) -> str:
    a = resolve(symbol)
    return TV_SYMBOLS.get(a.key, f"BINANCE:{a.key}USDT")


def widget_html(symbol: str, timeframe: str = "1h", height: int = 780, theme: str = "dark") -> str:
    # مقاس ثابت بدل autosize: الويدجت جوه تبويب مخفي كان بيقيس نفسه غلط ويطلع شريط رفيع
    cfg = {
        "autosize": False,
        "width": "100%",
        "height": height,
        "symbol": tv_symbol(symbol),
        "interval": TV_INTERVALS.get(timeframe, "60"),
        "timezone": "Africa/Cairo",
        "theme": theme,
        "style": "1",
        "locale": "ar_AE",
        "allow_symbol_change": True,
        "hide_side_toolbar": False,
        "studies": ["STD;RSI", "STD;MACD"],
        "support_host": "https://www.tradingview.com",
    }
    return f"""
<style>html,body{{margin:0;padding:0;background:#0e1117}}</style>
<div class="tradingview-widget-container" style="height:{height}px;width:100%">
  <div class="tradingview-widget-container__widget" style="height:{height}px;width:100%"></div>
  <script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
  {json.dumps(cfg)}
  </script>
</div>"""
