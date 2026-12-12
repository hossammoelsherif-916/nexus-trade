"""عقل NEXUS من Claude Opus (اختياري، بمفتاح API مدفوع حسب الاستخدام).

المفتاح بيتخزن على جهازك بس في nexus_secrets.json (مش بيترفع على GitLab)،
أو تقدر تحطه في متغير البيئة ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / "nexus_secrets.json"
MODEL = "claude-opus-5-5"


def load_key() -> str:
    env = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if env:
        return env
    try:
        return json.loads(SECRETS.read_text(encoding="utf-8")).get("anthropic_api_key", "").strip()
    except (OSError, ValueError):
        return ""


def save_key(key: str) -> None:
    data = {}
    if SECRETS.exists():
        try:
            data = json.loads(SECRETS.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    data["anthropic_api_key"] = key.strip()
    SECRETS.write_text(json.dumps(data), encoding="utf-8")


def available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def _clean_history(history: list[dict], question: str) -> list[dict]:
    msgs = [{"role": m["role"], "content": m["content"]} for m in history[-10:]
            if m.get("role") in ("user", "assistant") and m.get("content")]
    while msgs and msgs[0]["role"] != "user":  # أول رسالة لازم تكون من المستخدم
        msgs.pop(0)
    msgs.append({"role": "user", "content": question})
    return msgs


def ask_claude(question: str, history: list[dict], system: str, api_key: str | None = None,
               effort: str = "medium") -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    try:
        msg = client.beta.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=system,
            messages=_clean_history(history, question),
            output_config={"effort": effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        return "🔑 مفتاح Claude مش صح أو اتلغى. حط مفتاح جديد من الإعدادات."
    except anthropic.PermissionDeniedError:
        return "🔑 المفتاح ده معندوش صلاحية يستخدم Claude Opus."
    except anthropic.RateLimitError:
        return "⏳ Claude عليه ضغط دلوقتي أو وصلت للحد المسموح. جرب كمان شوية."
    except anthropic.BadRequestError as e:
        if "credit" in str(e).lower():
            return "💳 رصيدك في حساب Anthropic خلص. اشحن من console.anthropic.com وجرب تاني."
        return f"حصلت مشكلة في الطلب لـ Claude: {e.message}"
    except anthropic.APIConnectionError:
        return "🌐 مش قادر أوصل لـ Claude. اتأكد إن النت شغال."
    except anthropic.APIStatusError as e:
        return f"Claude رجّع خطأ ({e.status_code}). جرب تاني بعد شوية."

    if msg.stop_reason == "refusal":
        return "Claude رفض يرد على السؤال ده. جرب تصيغه بشكل تاني."
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    if msg.stop_reason == "max_tokens":
        text += "\n\n_(الرد اتقطع لأنه طويل)_"
    return text or "Claude مردش بحاجة. جرب تاني."
