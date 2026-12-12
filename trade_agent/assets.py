"""قائمة الأصول المدعومة (Spot فقط).

الذهب والفضة والبترول بنجيب أسعارهم من Yahoo Finance.
الكريبتو بنجيب أسعاره من بورصة Binance (بيانات عامة، من غير أي حساب أو مفتاح).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Asset:
    key: str          # الاسم اللي بتكتبه
    name_ar: str      # الاسم بالعربي
    kind: str         # "commodity" أو "crypto"
    source_symbol: str  # الرمز عند مصدر البيانات


COMMODITIES = {
    "GOLD": Asset("GOLD", "الذهب", "commodity", "GC=F"),
    "SILVER": Asset("SILVER", "الفضة", "commodity", "SI=F"),
    "OIL": Asset("OIL", "البترول (خام أمريكي WTI)", "commodity", "CL=F"),
    "BRENT": Asset("BRENT", "البترول (برنت)", "commodity", "BZ=F"),
}

# مصدر لحظي للسلع: عقود Binance الدائمة على الذهب والفضة والبترول (بتتحرك مع السعر العالمي لحظة بلحظة).
# بنستخدمها كمصدر سعر بس. لو مش متاحة، بنرجع لـ Yahoo (متأخر شوية).
COMMODITY_FEEDS = {
    "GOLD": ("futures", "XAUUSDT"),
    "SILVER": ("futures", "XAGUSDT"),
    "OIL": ("futures", "CLUSDT"),
    "BRENT": ("futures", "BZUSDT"),
}

# أشهر العملات الرقمية. تقدر تكتب أي عملة تانية موجودة على Binance مقابل USDT.
POPULAR_CRYPTO = [
    "BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "TON",
    "AVAX", "LINK", "DOT", "LTC", "TRX", "MATIC", "SHIB",
]

ALIASES = {
    "ذهب": "GOLD", "الذهب": "GOLD", "XAU": "GOLD", "XAUUSD": "GOLD",
    "فضة": "SILVER", "الفضة": "SILVER", "XAG": "SILVER", "XAGUSD": "SILVER",
    "بترول": "OIL", "البترول": "OIL", "نفط": "OIL", "WTI": "OIL", "USOIL": "OIL",
    "برنت": "BRENT", "UKOIL": "BRENT",
    "بيتكوين": "BTC", "ايثريوم": "ETH", "إيثريوم": "ETH",
}


def resolve(symbol: str) -> Asset:
    """حوّل اللي المستخدم كتبه (GOLD أو ذهب أو BTC أو SOL/USDT) لأصل معروف."""
    s = symbol.strip()
    s = ALIASES.get(s, s).upper()
    s = ALIASES.get(s, s)
    if s in COMMODITIES:
        return COMMODITIES[s]
    base = s.replace("/USDT", "").replace("USDT", "").replace("-USD", "")
    if not base.isalnum():
        raise ValueError(f"رمز غير مفهوم: {symbol}")
    return Asset(base, base, "crypto", f"{base}/USDT")


def default_watchlist() -> list[str]:
    return list(COMMODITIES)[:3] + POPULAR_CRYPTO[:8]
