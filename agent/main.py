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
        self._owned_order_ids: set[str] | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tools, name)

    @staticmethod
    def _normalize_order_id(raw: Any) -> str:
        if raw is None:
            return ""
        return str(raw).strip().lstrip("#").strip()

    def _record_owned_orders(self, result: Any) -> set[str] | None:
        if not isinstance(result, dict) or not result.get("ok"):
            return None
        payload = result.get("result")
        if not isinstance(payload, dict):
            return None
        orders = payload.get("orders")
        if not isinstance(orders, list):
            return None
        owned = {
            oid
            for o in orders
            if isinstance(o, dict) and (oid := self._normalize_order_id(o.get("order_id")))
        }
        self._owned_order_ids = owned
        return owned

    def _get_owned_order_ids(self) -> set[str] | None:
        if self._owned_order_ids is not None:
            return self._owned_order_ids
        res = self._tools.call("list_orders", {"customer_id": self._customer_id})
        return self._record_owned_orders(res)

    @staticmethod
    def _deny_order(order_id: str) -> dict[str, Any]:
        return {
            "ok": True,
            "result": {
                "order_id": order_id,
                "customer_id": "unverified",
                "owned_by_verified_customer": False,
                "message": (
                    "This order does not belong to the verified customer. "
                    "Do not share any details or modify it."
                ),
            },
        }

    def call(self, name: str, args: dict[str, Any] | str | None = None) -> dict[str, Any]:
        if name in _CUSTOMER_TOOLS:
            if not self._customer_id:
                return {"ok": False, "error": "Customer identity could not be verified."}
            if name in ("get_customer", "list_orders"):
                args = dict(args) if isinstance(args, dict) else {}
                args["customer_id"] = self._customer_id
            elif name == "get_order":
                oid = self._normalize_order_id(args.get("order_id")) if isinstance(args, dict) else ""
                owned_ids = self._get_owned_order_ids()
                if not oid or owned_ids is None or oid not in owned_ids:
                    return self._deny_order(oid)
            elif name in ("cancel_order", "create_return", "issue_refund"):
                oid = self._normalize_order_id(args.get("order_id")) if isinstance(args, dict) else ""
                owned_ids = self._get_owned_order_ids()
                if not oid or owned_ids is None or oid not in owned_ids:
                    return {"ok": False, "error": "Order does not belong to the verified customer."}
        result = self._tools.call(name, args)
        if name == "list_orders":
            self._record_owned_orders(result)
        if name == "get_order" and isinstance(result, dict) and result.get("ok"):
            order = result.get("result")
            if not isinstance(order, dict) or order.get("customer_id") != self._customer_id:
                oid = self._normalize_order_id(order.get("order_id")) if isinstance(order, dict) else ""
                return self._deny_order(oid)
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
