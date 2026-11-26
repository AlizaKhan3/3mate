"""Kinara Store support agent.

Actions only count through tools. Policy and ownership are checked here because the
tools will happily cancel a shipped order or refund a cancellation. Policies are read
with get_policy (they can change in the live final). The verified sender is
case['customer_id'].
"""

from __future__ import annotations

from typing import Any

from agent.desk import handle
from agent.model import ModelLimitError


def run(case: dict[str, Any], tools, model) -> dict[str, Any]:
    try:
        out = handle(case, tools, model)
        if not isinstance(out, dict):
            return {"reply": "Sorry, could you tell me a bit more?"}
        reply = str(out.get("reply") or "").strip()
        if not reply:
            reply = "Sorry, could you tell me a bit more?"
        body: dict[str, Any] = {"reply": reply[:2000]}
        products = out.get("products") or []
        if products:
            body["products"] = [str(p) for p in products][:3]
        return body
    except ModelLimitError:
        return {"reply": "Sorry, I could not finish looking into this. A colleague will follow up."}
    except Exception:
        return {"reply": "Sorry, something went wrong on my side. Please send your request again."}
