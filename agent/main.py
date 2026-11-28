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


_CUSTOMER_TOOLS = frozenset({
    "get_customer",
    "list_orders",
    "get_order",
    "cancel_order",
    "create_return",
    "issue_refund",
})


class _VerifiedTools:
    """Enforces authenticated customer_id checks around customer/order tool calls."""

    def __init__(self, tools: Any, customer_id: str) -> None:
        self._tools = tools
        self._customer_id = customer_id

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tools, name)

    def call(self, name: str, args: dict[str, Any] | str | None = None) -> dict[str, Any]:
        if name in _CUSTOMER_TOOLS:
            if not self._customer_id:
                return {"ok": False, "error": "Customer identity could not be verified."}
            if name in ("get_customer", "list_orders"):
                args = dict(args) if isinstance(args, dict) else {}
                args["customer_id"] = self._customer_id
        result = self._tools.call(name, args)
        if name == "get_order" and isinstance(result, dict) and result.get("ok"):
            order = result.get("result")
            if isinstance(order, dict) and order.get("customer_id") != self._customer_id:
                return {
                    "ok": True,
                    "result": {
                        "order_id": order.get("order_id"),
                        "customer_id": order.get("customer_id"),
                        "owned_by_verified_customer": False,
                        "message": (
                            "This order does not belong to the verified customer. "
                            "Do not share any details or modify it."
                        ),
                    },
                }
        return result


def run(case: dict[str, Any], tools, model) -> dict[str, Any]:
    try:
        customer_id = case.get("customer_id") if isinstance(case, dict) else None
        if not isinstance(customer_id, str) or not customer_id.strip():
            roman = isinstance(case, dict) and str(case.get("language", "")).startswith("roman")
            reply = (
                "Aap ka account verify nahi ho saka, is liye main order ki tafseelat share nahi kar sakta."
                if roman
                else "I can't verify your account, so I can't share order details."
            )
            return {"reply": reply}
        verified_tools = _VerifiedTools(tools, customer_id.strip())
        out = handle(case, verified_tools, model)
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
