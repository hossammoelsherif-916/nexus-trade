"""استخدام من سطر الأوامر:

    python -m trade_agent analyze GOLD
    python -m trade_agent ideas
    python -m trade_agent setups --capital 500 --risk 1
    python -m trade_agent backtest GOLD BTC
    python -m trade_agent --tf 1h scan        (ماسح NX: فرص شراء/بيع قوية في السوق كله)
    python -m trade_agent bot                 (بوت تليجرام: اختار العملة بالزراير وخد إشارة NX)
"""

import argparse
import sys

from .analyzer import analyze
from .backtest import backtest
from .ideas import suggest
from .setups import find_setups

DISCLAIMER = "⚠️ للتعليم فقط، مش نصيحة مالية. الأداة مش بتنفذ صفقات. كل صفقة لازم يبقى ليها وقف خسارة."


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="trade_agent", description="مساعد التداول للمبتدئين (Spot)")
    p.add_argument("--tf", default="1d", help="الفريم: 1h, 4h, 1d, 1w (الافتراضي 1d)")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="الأداة 1: حلل أصل")
    a.add_argument("symbol")
    i = sub.add_parser("ideas", help="الأداة 2: اقتراحات")
    i.add_argument("symbols", nargs="*")
    s = sub.add_parser("setups", help="الأداة 3: صفقات جاهزة")
    s.add_argument("symbols", nargs="*")
    s.add_argument("--capital", type=float, default=1000)
    s.add_argument("--risk", type=float, default=1.0)
    s.add_argument("--min-confidence", type=int, default=65)
    b = sub.add_parser("backtest", help="اختبار تاريخي: نسبة النجاح الحقيقية")
    b.add_argument("symbols", nargs="+")
    b.add_argument("--min-confidence", type=int, default=65)
    al = sub.add_parser("alerts", help="تنبيهات الحركات الشاذة")
    al.add_argument("--once", action="store_true", help="افحص مرة واحدة بس")
    sc = sub.add_parser("scan", help="ماسح NX: أقوى فرص الشراء/البيع في أكبر عملات Binance")
    sc.add_argument("--top", type=int, default=100)
    sc.add_argument("--min-confidence", type=int, default=70)
    sc.add_argument("--send", action="store_true", help="ابعتها على تليجرام/ntfy من alerts_config.json")
    sub.add_parser("bot", help="بوت تليجرام NEXUS TRADE (زراير + إشارات NX + مراقبة)")
    args = p.parse_args(argv)

    if args.cmd == "bot":
        from .telegram_bot import main as bot_main
        return bot_main()

    if args.cmd == "scan":
        from . import nx
        signals, errors = nx.scan({"timeframes": [args.tf], "top": args.top, "min_confidence": args.min_confidence})
        if not signals:
            print("مفيش إشارات NX قوية دلوقتي. عدم الدخول قرار برضه.")
        for x in signals:
            print(nx.message(x), "\n" + "-" * 30)
            if args.send:
                from .alerts import load_config, notify
                notify(load_config(), nx.message(x))
        print(f"({len(errors)} عملة متعذرة)" if errors else "")
        return 0

    if args.cmd == "alerts":
        from .alerts import check_once, run_forever
        if args.once:
            new, errors = check_once()
            for x in new:
                print(x.text)
            for e in errors:
                print("تعذّر:", e)
            return 0
        run_forever()
        return 0

    print(DISCLAIMER, "\n")
    if args.cmd == "analyze":
        r = analyze(args.symbol, args.tf)
        print(f"{r.name_ar} ({r.symbol}) · السعر {r.price:,.6g} · التقييم {r.score_label} ({r.score})")
        for n in r.notes:
            print(" -", n)
    elif args.cmd == "ideas":
        ideas, errors = suggest(args.symbols or None, args.tf)
        for x in ideas:
            print(f"[{x.verdict}] {x.analysis.symbol}: {x.reason}")
        for e in errors:
            print("تعذّر:", e)
    elif args.cmd == "backtest":
        for sym in args.symbols:
            print(backtest(sym, args.tf, args.min_confidence).summary_ar())
    else:
        setups, errors = find_setups(args.symbols or None, args.tf, args.capital, args.risk, args.min_confidence)
        if not setups:
            print("مفيش صفقات مناسبة دلوقتي. عدم الدخول قرار برضه.")
        for x in setups:
            print(
                f"{x.analysis.symbol} · {x.kind} · الثقة {x.confidence}/100\n  دخول {x.entry:.6g} | وقف {x.stop:.6g} (-{x.stop_pct:.1f}%) | "
                f"هدف1 {x.target1:.6g} | هدف2 {x.target2:.6g} | R:R 1:{x.rr:.1f}\n"
                f"  الكمية {x.quantity:.6g} (≈{x.position_value:,.0f}$) · أقصى خسارة {x.risk_amount:,.2f}$\n"
                f"  {x.how_to}"
            )
            for w in x.warnings:
                print("  ⚠️", w)
        for e in errors:
            print("تعذّر:", e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
