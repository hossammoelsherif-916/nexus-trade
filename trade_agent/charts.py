"""الشارتات: شموع + متوسطات + دعم/مقاومة + خطوط الصفقة."""

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analyzer import Analysis

BARS = 150  # كام شمعة نعرض (عشان الشارت يبقى واضح ومش زحمة)


def price_chart(a: Analysis, setup=None, bars: int = BARS) -> go.Figure:
    d = a.candles.tail(bars)
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25], vertical_spacing=0.03,
    )
    fig.add_trace(
        go.Candlestick(
            x=d.index, open=d["open"], high=d["high"], low=d["low"], close=d["close"],
            name="السعر", increasing_line_color="#16a34a", decreasing_line_color="#dc2626",
        ),
        row=1, col=1,
    )
    for col, color, name in [("ema20", "#f59e0b", "متوسط 20"), ("ema50", "#3b82f6", "متوسط 50"),
                             ("ema200", "#a855f7", "متوسط 200")]:
        fig.add_trace(go.Scatter(x=d.index, y=d[col], name=name, line=dict(color=color, width=1.4)), row=1, col=1)

    def hline(y, text, color, dash="dot"):
        fig.add_hline(y=y, line=dict(color=color, dash=dash, width=1.3), row=1, col=1,
                      annotation_text=text, annotation_position="top left", annotation_font_color=color)

    hline(a.support, f"دعم {a.support:,.6g}", "#16a34a")
    hline(a.resistance, f"مقاومة {a.resistance:,.6g}", "#dc2626")
    if setup is not None:
        hline(setup.entry, f"دخول {setup.entry:,.6g}", "#0ea5e9", "solid")
        hline(setup.stop, f"وقف {setup.stop:,.6g}", "#b91c1c", "solid")
        hline(setup.target1, f"هدف 1 {setup.target1:,.6g}", "#15803d", "solid")
        hline(setup.target2, f"هدف 2 {setup.target2:,.6g}", "#15803d", "dash")

    fig.add_trace(go.Scatter(x=d.index, y=d["rsi"], name="RSI", line=dict(color="#6366f1", width=1.3)), row=2, col=1)
    for y, c in [(70, "#dc2626"), (30, "#16a34a")]:
        fig.add_hline(y=y, line=dict(color=c, dash="dot", width=1), row=2, col=1)

    fig.update_layout(
        height=760, margin=dict(l=10, r=10, t=30, b=10), xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", y=1.04, x=0), hovermode="x unified",
        title=f"{a.name_ar} ({a.symbol}) · {a.timeframe}",
    )
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=2, col=1)
    return fig
