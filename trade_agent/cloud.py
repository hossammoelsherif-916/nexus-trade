"""وضع السحابة: لما المنصة تشتغل على سيرفر مجاني (Render) بدل الكمبيوتر.

- مفيش أي مفتاح أو توكن بيتحفظ على السيرفر: مفتاح Claude بيفضل في الجلسة بتاعتك بس (التاب المفتوح).
- التنبيهات (تليجرام) والتحديث بزرار بيشتغلوا من نسخة الكمبيوتر بس.
- الدخول بيوزر وباسورد: شوف auth.py (NEXUS_USER / NEXUS_PASSWORD في الـ Secrets).
"""

import hmac
import os

CLOUD = os.environ.get("NEXUS_CLOUD", "").strip().lower() in {"1", "true", "yes"}


def password() -> str:
    return os.environ.get("NEXUS_PASSWORD", "")


def check_password(entered: str) -> bool:
    pw = password()
    return not pw or hmac.compare_digest(entered.encode(), pw.encode())
