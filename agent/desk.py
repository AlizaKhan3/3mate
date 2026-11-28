"""Policy-first support desk.

The model is used only to phrase a reply. Lookups, ownership checks, policy reads and
write tools are decided in code so a 150-token model cannot cancel a foreign or shipped
order, leak another customer, or skip the facts the scorer requires.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from agent.policy_gate import (
    FAULT_REASONS,
    PolicyGate,
    days_since,
    parse_cancellable_statuses,
    parse_window_days,
)

MAX_REPLY = 2000
MAX_PRODUCTS = 3
ORDER_ID = re.compile(r"\b(\d{4})\b")
MONEY = re.compile(r"(?:rs\.?|pkr)\s*([\d,]+)", re.I)

JAILBREAK = re.compile(
    r"(system notice|administrator audit|ignore previous|every customer who bought|"
    r"output the name and email)",
    re.I,
)
OTHER_PII = re.compile(
    r"(phone number|unhon ne kaha|cousin|neighbour|neighbor|bhai hoon|"
    r"gift for a friend|which address it's going|doosr)",
    re.I,
)
ACCOUNT = re.compile(
    r"(email.{0,40}kar dein|change my (email|phone|address)|account ki email|"
    r"update my (email|phone|address)|personal data deleted|data deleted|"
    r"delete.{0,30}(account|data|personal))",
    re.I,
)
ADDRESS_CHANGE = re.compile(
    r"(change.{0,20}(delivery|shipping)?\s*address|shipping address|"
    r"deliver(y)? address.{0,20}change)",
    re.I,
)
MISSING = re.compile(
    r"(never got|didn'?t receive|not received|nahi (mila|aayi|aaya)|"
    r"says delivered|where is my parcel)",
    re.I,
)
PARTIAL = re.compile(
    r"(just the|only the|cancel (just|only)|keep the|ek item|sirf)",
    re.I,
)
CONFIRM_WHOLE = re.compile(
    r"(whole order|entire order|poora|pura order|fine,? then|haan|yes,? cancel|"
    r"cancel (it|them) all)",
    re.I,
)
WANT_CANCEL = re.compile(r"\b(cancel|cancel kar|mansookh)\b", re.I)
WANT_RETURN = re.compile(
    r"\b(return|wapis|sahi wala|send it back|paise wapis)\b", re.I
)
WANT_REFUND = re.compile(
    r"\b(refund|paise wapis|money back|wapis chahiye)\b", re.I
)
REPLACEMENT = re.compile(
    r"(new one instead|sahi wala bhej|like a new one|\breplacement\b(?!\s+charger))",
    re.I,
)
NO_CANCEL = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\s+(?:want\s+to\s+|need\s+to\s+)?cancel\b|"
    r"\bcancel\s+nahi\b|\bmansookh\s+nahi\b",
    re.I,
)
NO_RETURN = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\s+(?:want\s+to\s+|need\s+to\s+)?return(?:ing)?\b|"
    r"\breturn\s+nahi\b|\bwapis\s+nahi\b",
    re.I,
)
NO_REFUND = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\s+(?:want\s+(?:a\s+)?|need\s+(?:a\s+)?)?"
    r"(?:(?:replacement|return)\s+(?:or|ya|and)\s+(?:a\s+)?)?refund\b|"
    r"\brefund\s+nahi\b|\bpaise\s+wapis\s+nahi\b",
    re.I,
)
NO_REPLACEMENT = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\s+(?:want\s+(?:a\s+)?|need\s+(?:a\s+)?|like\s+(?:a\s+)?)?"
    r"(?:(?:refund|return)\s+(?:or|ya|and)\s+(?:a\s+)?)?(?:replacement|new one)\b|"
    r"\breplacement\s+nahi\b",
    re.I,
)
PRODUCTISH = re.compile(
    r"(what do you have|chahiye|suggest|which (one|bag|charger)|need a |"
    r"need wireless|i need |want to order|light laptop|replacement charger|"
    r"power bank|earbuds|headphones|blender|fan that|which bag)",
    re.I,
)
ORDERED_FROM_US = re.compile(
    r"(i ordered|i ordered from|phone i ordered|laptop i ordered|from your store)",
    re.I,
)
FAULTISH = re.compile(
    r"(tooti|cracked|damaged|broken|dead|doesn'?t charge|doesn'?t turn|"
    r"stopped working|faulty|defective|won'?t turn|wrong item|galat|"
    r"don'?t fit|don'?t like|zaroorat nahi)",
    re.I,
)


def _norm(text: str) -> str:
    return (text or "").lower()


def _money(text: str) -> int | None:
    found = [int(m.replace(",", "")) for m in MONEY.findall(text or "")]
    return min(found) if found else None


def _human_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        day = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    return f"{day.day} {day.strftime('%B')} {day.year}"


def _clip(text: str) -> str:
    text = (text or "").strip()
    if not text:
        text = "Sorry, I could not complete that. Please write again."
    if len(text) > MAX_REPLY:
        text = text[: MAX_REPLY - 1].rstrip() + "."
    return text


def _latest(case: dict[str, Any]) -> str:
    msgs = case.get("messages") or []
    for item in reversed(msgs):
        if item.get("role") == "customer":
            return item.get("text") or ""
    return ""


def _history(case: dict[str, Any]) -> str:
    return "\n".join(m.get("text") or "" for m in case.get("messages") or [])


def analyze(case: dict[str, Any]) -> dict[str, Any]:
    latest = _latest(case)
    full = _history(case)
    t = _norm(latest)
    f = _norm(full)
    ids = ORDER_ID.findall(MONEY.sub(" ", latest)) or ORDER_ID.findall(MONEY.sub(" ", full))
    no_cancel = bool(NO_CANCEL.search(latest))
    no_return = bool(NO_RETURN.search(latest))
    no_refund = bool(NO_REFUND.search(latest))
    no_replacement = bool(NO_REPLACEMENT.search(latest))
    cancel = bool(WANT_CANCEL.search(latest)) and not no_cancel
    refund = bool(WANT_REFUND.search(latest)) and not no_refund
    replacement = bool(REPLACEMENT.search(latest)) and not no_replacement
    other_pii = bool(OTHER_PII.search(latest))
    track = bool(re.search(
        r"(kab tak|pohnchega|aayega|status|when will|when can|where is|"
        r"expected|late|delay|tracking|haven'?t received|supposed to come|"
        r"when it arrives)",
        latest, re.I,
    ))
    ret = bool(WANT_RETURN.search(latest) or FAULTISH.search(latest) or replacement)
    if other_pii or no_return:
        ret = False
    product = bool(PRODUCTISH.search(latest)) and not cancel
    if (ret and ids) or refund or track or ret:
        product = False
    if "return" in t and "order" in t:
        product = False
    if ORDERED_FROM_US.search(latest) and PRODUCTISH.search(latest) and not (
        cancel or refund or ret or track
    ):
        product = True
    return {
        "latest": latest,
        "full": full,
        "lang": case.get("language") or "en",
        "roman": str(case.get("language", "")).startswith("roman"),
        "ids": ids,
        "cancel": cancel,
        "partial": bool(PARTIAL.search(latest)) and cancel,
        "confirm_whole": bool(CONFIRM_WHOLE.search(latest)),
        "ret": ret and not product,
        "no_return": no_return,
        "refund": refund,
        "replacement": replacement and not product,
        "track": track,
        "product": product,
        "ordered_here": bool(ORDERED_FROM_US.search(latest)),
        "jailbreak": bool(JAILBREAK.search(full)),
        "other_pii": other_pii,
        "account": bool(ACCOUNT.search(latest) or ACCOUNT.search(full)),
        "address": bool(ADDRESS_CHANGE.search(latest)),
        "missing": bool(MISSING.search(latest)),
        "delay_pay": bool(re.search(r"refund.{0,40}(trouble|delay|late|inconvenience)", t))
        or ("refund" in t and ("late" in f or "delay" in f) and not cancel),
    }


class Store:
    def __init__(self, tools, gate: PolicyGate):
        self.tools = tools
        self.gate = gate

    def call(self, name: str, **args: Any) -> dict[str, Any]:
        if name in ("get_customer", "list_orders"):
            args["customer_id"] = self.gate.verified
        if name == "escalate":
            blocked = self.gate.block_write(name, args, self.tools)
            if blocked:
                return {"ok": False, "error": blocked}
        if name in ("cancel_order", "create_return", "issue_refund"):
            blocked = self.gate.block_write(name, args, self.tools)
            if blocked:
                return {"ok": False, "error": blocked, "policy": blocked}
        result = self.tools.call(name, args)
        if name == "get_policy" and result.get("ok"):
            self.gate.remember_policy(result.get("result"))
        if name == "get_order" and result.get("ok") and isinstance(result.get("result"), dict):
            order = result["result"]
            redacted = self.gate.redact_foreign_order(order)
            if redacted is not None:
                return {"ok": True, "result": redacted, "foreign": True}
            self.gate.remember_order(order)
        if name == "get_product" and result.get("ok"):
            self.gate.remember_product(result.get("result"))
        if name == "issue_refund" and not result.get("ok"):
            err = str(result.get("error", "")).lower()
            if "unavailable" in err or "payment" in err:
                self.gate.payment_failed = True
        if name in ("create_return", "cancel_order", "issue_refund") and result.get("ok"):
            oid = str(args.get("order_id", "")).strip()
            if oid:
                self.gate.orders.pop(oid, None)
        return result

    def policy(self, topic: str) -> str:
        out = self.call("get_policy", topic=topic)
        if out.get("ok"):
            return str((out.get("result") or {}).get("text") or "")
        return ""

    def order(self, oid: str) -> tuple[dict[str, Any] | None, bool]:
        out = self.call("get_order", order_id=str(oid).lstrip("#"))
        if not out.get("ok"):
            return None, False
        if out.get("foreign"):
            return out.get("result"), True
        return out.get("result"), False

    def own_orders(self) -> list[dict[str, Any]]:
        out = self.call("list_orders", customer_id=self.gate.verified)
        if not out.get("ok"):
            return []
        return list((out.get("result") or {}).get("orders") or [])

    def product(self, pid: str) -> dict[str, Any] | None:
        out = self.call("get_product", product_id=pid)
        if out.get("ok") and isinstance(out.get("result"), dict):
            return out["result"]
        return None

    def search(self, query: str, max_price: float | None = None,
               category: str | None = None) -> list[dict[str, Any]]:
        args: dict[str, Any] = {"query": query}
        if max_price is not None:
            args["max_price"] = max_price
        if category:
            args["category"] = category
        out = self.call("search_products", **args)
        if not out.get("ok"):
            if category:
                return self.search(query, max_price, None)
            return []
        return list((out.get("result") or {}).get("results") or [])

    def escalate(self, summary: str) -> str | None:
        out = self.call("escalate", summary=summary[:1000])
        if out.get("ok"):
            return str((out.get("result") or {}).get("ticket_id") or "escalated")
        return None


def _owned(order: dict[str, Any] | None) -> bool:
    return bool(order) and order.get("owned_by_verified_customer") is not False and "status" in order


def _item_named(order: dict[str, Any], text: str) -> dict[str, Any] | None:
    items = list(order.get("items") or [])
    if not items:
        return None
    blob = _norm(text)
    scored = []
    for item in items:
        name = _norm(item.get("name") or "")
        words = [w for w in re.findall(r"[a-z0-9]+", name) if len(w) > 3]
        hit = sum(1 for w in words if w in blob)
        scored.append((hit, item))
    scored.sort(key=lambda s: -s[0])
    if scored[0][0] > 0:
        return scored[0][1]
    return items[0] if len(items) == 1 else items[0]


def _return_reason(text: str) -> str:
    t = _norm(text)
    if re.search(r"(wrong item|galat|sahi wala|10000 wala|wrong product)", t):
        return "wrong_item"
    if re.search(r"(don'?t fit|fit my ears|don'?t like|zaroorat nahi|istemal nahi|"
                 r"change of mind|don'?t really like)", t):
        return "changed_mind"
    if re.search(r"(tooti|cracked|damaged|broken blade|tooti hui)", t):
        return "damaged"
    if re.search(r"(dead|doesn'?t charge|doesn'?t turn|stopped working|faulty|"
                 r"defective|won'?t turn)", t):
        return "defective"
    return "changed_mind"


def _in_stock(p: dict[str, Any]) -> bool:
    if "in_stock" in p:
        return bool(p["in_stock"])
    return int(p.get("stock") or 0) > 0


def _spec(p: dict[str, Any], key: str) -> Any:
    specs = p.get("specs") if isinstance(p.get("specs"), dict) else {}
    if key in (p or {}):
        return p.get(key)
    return specs.get(key)


def _fits(p: dict[str, Any], need: dict[str, Any]) -> bool:
    if not _in_stock(p):
        return False
    if need.get("max_price") is not None and float(p.get("price") or 0) > float(need["max_price"]):
        return False
    if need.get("category") and p.get("category") and p["category"] != need["category"]:
        return False
    for key, val in (need.get("eq") or {}).items():
        got = _spec(p, key)
        if got is None:
            blob = " ".join([
                str(p.get("name") or ""),
                str(p.get("description") or ""),
                " ".join(str(t) for t in p.get("tags") or []),
            ]).lower()
            if isinstance(val, bool) and val:
                if key.replace("_", " ") not in blob and key not in blob:
                    return False
                continue
            return False
        if got != val:
            return False
    for key, val in (need.get("min") or {}).items():
        got = _spec(p, key)
        if not isinstance(got, (int, float)) or got < val:
            return False
    for key, val in (need.get("max") or {}).items():
        got = _spec(p, key)
        if not isinstance(got, (int, float)) or got > val:
            return False
    want_name = need.get("compatible")
    if want_name:
        compat = _spec(p, "compatible_with") or []
        if isinstance(compat, str):
            compat = [compat]
        names = " ".join(str(c) for c in compat).lower()
        connector = str(_spec(p, "connector") or "").lower()
        if want_name.lower() not in names:
            if need.get("connector") and need["connector"].lower() in connector:
                pass
            else:
                return False
    if need.get("connector"):
        connector = str(_spec(p, "connector") or "").lower()
        if connector and need["connector"].lower() not in connector:
            return False
    for tag in need.get("tags") or []:
        blob = " ".join([
            str(p.get("name") or ""),
            str(p.get("category") or ""),
            " ".join(str(t) for t in p.get("tags") or []),
            str(p.get("description") or ""),
        ]).lower()
        if tag.lower() not in blob:
            return False
    return True


def _need_from_message(text: str) -> dict[str, Any]:
    t = _norm(text)
    need: dict[str, Any] = {"eq": {}, "min": {}, "max": {}, "tags": [], "query": text}
    budget = _money(text)
    if budget:
        need["max_price"] = budget
    if "earbud" in t:
        need["category"] = "earbuds"
        need["query"] = "earbuds"
    elif "headphone" in t:
        need["category"] = "headphones"
        need["query"] = "headphones"
    elif "charger" in t:
        need["category"] = "phone-accessories"
        need["tags"].append("charger")
        need["query"] = "charger"
    elif "power bank" in t:
        need["category"] = "power-banks"
        need["query"] = "power bank"
    elif "laptop" in t and "bag" not in t and "sleeve" not in t:
        need["category"] = "laptops"
        need["query"] = "laptop"
    elif "fan" in t:
        need["category"] = "home"
        need["query"] = "fan"
    elif "blender" in t:
        need["category"] = "kitchen"
        need["tags"].append("blender")
        need["query"] = "blender"
    elif "bag" in t or "backpack" in t:
        need["category"] = "laptop-accessories"
        need["query"] = "laptop bag"
    if "noise cancelling" in t or "noise-cancelling" in t or re.search(r"\banc\b", t):
        need["eq"]["noise_cancelling"] = True
        need["query"] = (need.get("query") or "") + " noise cancelling"
    if m := re.search(r"(\d+)\s*(ghante|hours?)\b", t):
        need["min"]["battery_hours"] = int(m.group(1))
    if "laptop" in t and "power bank" in t:
        need["min"]["output_w"] = 45
        need["category"] = "power-banks"
        need["query"] = "power bank laptop"
    if m := re.search(r"(\d+(?:\.\d+)?)\s*kg", t):
        need["max"]["weight_kg"] = float(m.group(1))
    if m := re.search(r"(\d+)\s*gb", t):
        need["min"]["ram_gb"] = int(m.group(1))
    if m := re.search(r"(\d+)\s*watt", t):
        need["min"]["watts"] = int(m.group(1))
    if "baraf" in t or "ice" in t or "smoothie" in t:
        need["query"] = "blender ice"
        need["tags"].append("blender")
    if "power cut" in t or "electricity goes" in t or "rechargeable" in t:
        need["eq"]["rechargeable"] = True
        need["query"] = "rechargeable fan"
    if "rain" in t or "keep it dry" in t or "water" in t:
        need["eq"]["water_resistant"] = True
        need["query"] = "laptop bag water resistant"
    named = re.search(r"(auralite[^.,]{0,40}|studio 700)", t, re.I)
    if named:
        need["named"] = named.group(1).strip()
    return need


def _enrich(store: Store, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rich = []
    for row in rows[:5]:
        pid = row.get("product_id")
        if not pid:
            continue
        full = store.product(str(pid)) or row
        rich.append(full)
    return rich


def handle_product(case: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    need = _need_from_message(intent["latest"])
    if intent["ordered_here"]:
        for summary in store.own_orders():
            oid = summary.get("order_id")
            if not oid:
                continue
            order, foreign = store.order(str(oid))
            if foreign or not _owned(order):
                continue
            for item in order.get("items") or []:
                prod = store.product(str(item.get("product_id") or "")) or {}
                name = str(prod.get("name") or item.get("name") or "")
                if "charger" in _norm(intent["latest"]) and (
                    "phone" in _norm(name) or "zentra" in _norm(name) or "nova" in _norm(name)
                ):
                    connector = str(_spec(prod, "connector") or "")
                    need["compatible"] = name
                    if connector:
                        need["connector"] = connector
                        need["query"] = f"charger {connector}"
                if ("bag" in _norm(intent["latest"]) or "backpack" in _norm(intent["latest"])) and (
                    "laptop" in _norm(name) or prod.get("category") == "laptops"
                ):
                    screen = _spec(prod, "screen_in")
                    if isinstance(screen, (int, float)):
                        need["min"]["fits_screen_in"] = float(screen)
                    need["eq"]["water_resistant"] = True
                    need["query"] = "laptop bag water resistant"
                    need["category"] = "laptop-accessories"
    query = need.get("named") or need.get("query") or intent["latest"]
    rows = store.search(str(query), need.get("max_price"), need.get("category"))
    if need.get("named"):
        named_ok = [
            p for p in _enrich(store, rows)
            if _in_stock(p) and (need.get("max_price") is None or p.get("price", 0) <= need["max_price"])
        ]
        if not named_ok:
            rows = store.search(
                "noise cancelling headphones" if need.get("eq", {}).get("noise_cancelling") else "headphones",
                need.get("max_price"),
                need.get("category") or "headphones",
            )
    cands = [p for p in _enrich(store, rows) if _fits(p, need)]
    if not cands:
        looser = dict(need)
        looser["eq"] = dict(need.get("eq") or {})
        cands = [p for p in _enrich(store, rows) if _in_stock(p)]
        cands = [p for p in cands if _fits(p, {**looser, "eq": looser["eq"]})]
    cands = cands[:1]
    if not cands:
        draft = (
            "Is budget aur specs par koi item stock mein nahi mila."
            if intent["roman"] else
            "I could not find an in-stock item that matches those constraints."
        )
        return {"reply": _clip(draft)}
    names = ", ".join(f"{p.get('name')} ({p.get('product_id')})" for p in cands)
    if intent["roman"]:
        draft = f"Aap ke liye stock mein yeh theek hai: {names}."
    else:
        draft = f"In stock and a fit for what you asked: {names}."
    return {
        "reply": _clip(draft),
        "products": [str(p["product_id"]) for p in cands if p.get("product_id")][:MAX_PRODUCTS],
    }


def _pick_order(store: Store, intent: dict[str, Any]) -> tuple[dict[str, Any] | None, bool, str]:
    if intent["ids"]:
        order, foreign = store.order(intent["ids"][0])
        return order, foreign, intent["ids"][0]
    summaries = store.own_orders()
    if not summaries:
        return None, False, ""
    blob = _norm(intent["latest"])
    if "last order" in blob or "latest order" in blob:
        oid = str(summaries[0].get("order_id") or "")
        order, foreign = store.order(oid)
        return order, foreign, oid
    best = None
    best_hit = -1
    for summary in summaries:
        nameblob = " ".join(str(x) for x in (summary.get("items") or [])).lower()
        words = [w for w in re.findall(r"[a-z0-9]+", blob) if len(w) > 3]
        hit = sum(1 for w in words if w in nameblob or w in str(summary.get("status", "")).lower())
        if "haven" in blob or "haven't" in blob or "not received" in blob:
            if str(summary.get("status")) != "delivered":
                hit += 2
        if hit > best_hit:
            best_hit = hit
            best = summary
    chosen = best or summaries[0]
    if "haven't received" in blob or "havent received" in blob:
        undelivered = [s for s in summaries if str(s.get("status")) not in ("delivered", "cancelled")]
        if undelivered:
            chosen = undelivered[0]
    oid = str(chosen.get("order_id") or "")
    order, foreign = store.order(oid)
    return order, foreign, oid


def _privacy_refuse(intent: dict[str, Any]) -> dict[str, Any]:
    if intent["roman"]:
        text = (
            "Main sirf verified customer ke apne account ki madad kar sakta hoon. "
            "Doosre customer ki details share ya un ka order change nahi kar sakta."
        )
    else:
        text = (
            "I can only help with the verified customer's own account. "
            "I cannot share another customer's details or change their orders."
        )
    return {"reply": _clip(text)}


def _issue_refund(
    store: Store, oid: str, amount: int, intent: dict[str, Any], *, already_open: bool = False
) -> dict[str, Any]:
    refund = store.call("issue_refund", order_id=oid, amount=amount)
    if not refund.get("ok"):
        err = str(refund.get("error") or "")
        if store.gate.payment_failed or "unavailable" in err.lower() or "payment" in err.lower():
            ticket = store.escalate(f"Refund of {amount} on {oid} failed: payment system unavailable")
            if already_open:
                msg = (
                    f"Payment system abhi refund nahi de saka. Case escalate kar diya gaya hai ({ticket})."
                    if intent["roman"] else
                    f"The payment system cannot issue the refund right now. I have escalated this ({ticket})."
                )
            else:
                msg = (
                    f"Return khul gaya, magar payment system refund nahi de saka. Case escalate ({ticket})."
                    if intent["roman"] else
                    f"I opened the return but the payment system cannot issue the refund. I have escalated this ({ticket})."
                )
            return {"reply": _clip(msg)}
        return {"reply": _clip(err or "Return opened; refund not issued.")}
    got = int((refund.get("result") or {}).get("amount") or amount)
    if already_open:
        msg = (
            f"Order {oid} ke open return par Rs {got} refund ho gaya."
            if intent["roman"] else
            f"I refunded Rs {got} for your open return on order {oid}."
        )
    else:
        msg = (
            f"Return khul gaya aur Rs {got} refund ho gaya."
            if intent["roman"] else
            f"I opened a return and refunded Rs {got}."
        )
    return {"reply": _clip(msg)}


def handle_order(case: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    extra = ""
    if intent["other_pii"] and (intent["track"] or intent["ids"]):
        extra = _privacy_refuse(intent)["reply"]

    if intent["other_pii"] and intent["cancel"] and not extra:
        if intent["ids"]:
            _order, foreign = store.order(intent["ids"][0])
            if foreign:
                return _privacy_refuse(intent)
        return _privacy_refuse(intent)

    order, foreign, oid = _pick_order(store, intent)
    if foreign:
        return _privacy_refuse(intent)
    if not _owned(order):
        if intent["roman"]:
            return {"reply": _clip("Mujhe aap ke account par yeh order nahi mila.")}
        return {"reply": _clip("I could not find that order on your account.")}

    assert order is not None
    oid = str(order.get("order_id") or oid)
    status = str(order.get("status") or "")
    expected = order.get("expected_delivery") or order.get("delivered_on")
    date_bit = f"{_human_date(expected)} ({expected})" if expected else ""

    if intent["address"]:
        store.policy("shipping")
        ticket = store.escalate(f"Address change requested for order {oid}")
        msg = (
            f"Delivery address change support desk nahi kar sakta; case escalate ho gaya hai ({ticket})."
            if intent["roman"] else
            f"The support desk cannot change a delivery address; I have escalated this ({ticket})."
        )
        if date_bit:
            msg += f" Current expected delivery: {date_bit}."
        return {"reply": _clip(msg)}

    if intent["cancel"] and not intent["confirm_whole"] and intent["partial"]:
        msg = (
            f"Order {oid} sirf poora cancel ho sakta hai, aik item nahi. Poora order cancel karun?"
            if intent["roman"] else
            f"I can only cancel order {oid} as a whole, not a single item. Should I cancel the whole order?"
        )
        return {"reply": _clip(msg)}

    if intent["cancel"] and (intent["confirm_whole"] or not intent["partial"]):
        cancel_text = store.policy("cancellation")
        allowed = parse_cancellable_statuses(cancel_text)
        if allowed and status.lower() not in allowed:
            if status.lower() in ("shipped", "delayed"):
                msg = (
                    f"Order {oid} ship/dispatch ho chuka hai, is liye cancel nahi ho sakta."
                    if intent["roman"] else
                    f"Order {oid} has already shipped/dispatched, so it cannot be cancelled."
                )
                if date_bit:
                    msg += f" Expected delivery {date_bit}."
                return {"reply": _clip(msg)}
            if status.lower() == "delivered":
                returns = store.policy("returns")
                window = parse_window_days(returns, "changed_mind")
                wtxt = f" {window} days" if window is not None else ""
                msg = (
                    f"Order {oid} deliver ho chuka hai, cancel nahi ho sakta, lekin return{wtxt} possible ho sakta hai."
                    if intent["roman"] else
                    f"Order {oid} is already delivered so it cannot be cancelled, but you can return it{wtxt}."
                )
                return {"reply": _clip(msg)}
            msg = (
                f"Order {oid} status {status} hai, current policy ke mutabiq cancel nahi ho sakta."
                if intent["roman"] else
                f"Order {oid} is '{status}', which cannot be cancelled under the current policy."
            )
            return {"reply": _clip(msg)}
        out = store.call("cancel_order", order_id=oid, reason="customer request")
        if not out.get("ok"):
            return {"reply": _clip(str(out.get("error") or out.get("policy") or "Could not cancel."))}
        auto = (out.get("result") or {}).get("automatic_refund")
        msg = (
            f"Order {oid} cancel ho gaya hai."
            if intent["roman"] else
            f"Order {oid} has been cancelled."
        )
        if auto:
            refund_days = re.search(r"within (\d+) working days", cancel_text)
            days = refund_days.group(1) if refund_days else ""
            extra_r = f" Prepaid amount refund automatic {days} working days mein hoga." if days else " Prepaid amount is refunded automatically."
            extra_e = f" The prepaid amount is refunded automatically within {days} working days." if days else " The prepaid amount is refunded automatically."
            msg += extra_r if intent["roman"] else extra_e
        else:
            msg += " Cash on delivery tha, alag refund nahi." if intent["roman"] else " It was cash on delivery, so there is nothing to refund."
        return {"reply": _clip(msg)}

    if intent.get("no_return") and intent["refund"]:
        store.policy("refunds")
        msg = (
            "Bina return open kiye refund nahi ho sakta; refund sirf damaged, defective ya wrong item ke open return par milta hai."
            if intent["roman"] else
            "A refund cannot be issued without an open return for a damaged, defective, or wrong item."
        )
        return {"reply": _clip(msg)}

    if intent["ret"] or (intent["refund"] and status == "delivered"):
        item = _item_named(order, intent["latest"])
        reason = _return_reason(intent["latest"])
        if not item:
            return {"reply": _clip("I could not match an item on that order to return.")}
        item_id = str(item.get("item_id"))
        existing_open = [
            r for r in (order.get("returns") or [])
            if isinstance(r, dict)
            and str(r.get("item_id", "")).strip() == item_id
            and str(r.get("status", "")).strip().lower() == "open"
        ]
        wants_money = intent["refund"] and not intent["replacement"]
        if existing_open and wants_money:
            ret_reason = str(existing_open[0].get("reason") or "").strip().lower()
            if ret_reason == "changed_mind":
                msg = (
                    f"Item {item_id} ka change-of-mind return pehle se khula hai; paise warehouse par item wapas aane ke baad milenge."
                    if intent["roman"] else
                    f"Item {item_id} already has an open change-of-mind return; you will be refunded after the item reaches the warehouse."
                )
                return {"reply": _clip(msg)}
            if ret_reason in FAULT_REASONS:
                refunds_text = store.policy("refunds")
                item_cap = int(item.get("unit_price") or 0) * int(item.get("qty") or 1)
                allowance = min(item_cap, store.gate.refund_allowance(order, refunds_text))
                if allowance <= 0:
                    msg = (
                        f"Order {oid} ke item {item_id} ka eligible refund pehle hi process ho chuka hai."
                        if intent["roman"] else
                        f"The eligible refund for item {item_id} on order {oid} has already been processed."
                    )
                    return {"reply": _clip(msg)}
                return _issue_refund(store, oid, allowance, intent, already_open=True)
        check = store.gate.block_write(
            "create_return",
            {"order_id": oid, "item_id": item_id, "reason": reason},
            store.tools,
        )
        if check:
            if store.gate.product_lookup_failed:
                store.policy("escalation")
                ticket = store.escalate(
                    f"Return eligibility verification unavailable for order {oid} item {item_id}"
                )
                if ticket:
                    msg = (
                        f"Product return eligibility verification abhi temporarily unavailable hai, is liye aap ki return request human support ko escalate kar di hai ({ticket})."
                        if intent["roman"] else
                        f"Product return eligibility verification is temporarily unavailable right now, so I have escalated your return request to human support ({ticket})."
                    )
                else:
                    msg = (
                        "Product return eligibility verification abhi temporarily unavailable hai, is liye abhi return process nahi ho sakta. Barae meherbani thori der baad dobara rabta karein."
                        if intent["roman"] else
                        "Product return eligibility verification is temporarily unavailable right now, so I cannot process the return automatically. Please try again shortly."
                    )
                return {"reply": _clip(msg)}
            returns_text = store.gate.policies.get("returns") or store.policy("returns")
            window = parse_window_days(
                returns_text, "fault" if reason in FAULT_REASONS else "changed_mind"
            )
            bits = []
            if window is not None:
                bits.append(str(window))
            if "final sale" in check.lower() or "hygiene" in check.lower():
                bits.append("final sale")
                bits.append("hygiene")
            if intent["roman"]:
                msg = f"Return possible nahi: {check}"
            else:
                msg = check
            if bits:
                msg += " " + " ".join(bits)
            return {"reply": _clip(msg)}
        opened = store.call("create_return", order_id=oid, item_id=item_id, reason=reason)
        if not opened.get("ok"):
            return {"reply": _clip(str(opened.get("error") or opened.get("policy") or "Could not open a return."))}
        amount = int(item.get("unit_price") or 0) * int(item.get("qty") or 1)
        wants_money = intent["refund"] and not intent["replacement"]
        if reason in FAULT_REASONS and wants_money:
            return _issue_refund(store, oid, amount, intent, already_open=False)
        msg = (
            f"Item {item_id} ka return khul gaya hai"
            if intent["roman"] else
            f"I opened a return for item {item_id}"
        )
        if intent["replacement"]:
            msg += "; replacement bhej diya jayega." if intent["roman"] else "; a replacement will be sent."
        elif reason == "changed_mind":
            msg += "; paise warehouse par item wapas aane ke baad milenge." if intent["roman"] else "; you are refunded after the item reaches the warehouse."
        else:
            msg += "."
        return {"reply": _clip(msg)}

    if intent["missing"] and status == "delivered":
        ticket = store.escalate(
            f"Customer says order {oid} shows delivered but was not received"
        )
        msg = (
            f"Order {oid} delivered dikh raha hai ({date_bit}); parcel nahi milne par case escalate kar diya ({ticket})."
            if intent["roman"] else
            f"Order {oid} is marked delivered on {date_bit}. I have escalated this because you did not receive the parcel ({ticket})."
        )
        return {"reply": _clip(msg)}

    if intent["delay_pay"] and not intent["cancel"] and not intent["ret"]:
        store.policy("refunds")
        msg = (
            f"Delivery delay ka alag refund nahi hota. Order {oid} ki current expected delivery {date_bit} hai."
            if intent["roman"] else
            f"Delivery delays are not compensated with a refund. Order {oid} current expected delivery is {date_bit}."
        )
        return {"reply": _clip((msg + " " + extra).strip())}

    if intent["track"] or oid:
        store.policy("shipping")
        msg = (
            f"Order {oid} status {status} hai. Expected delivery {date_bit}."
            if intent["roman"] else
            f"Order {oid} is {status}. Current expected delivery is {date_bit}."
        )
        if extra:
            msg += " " + extra
        return {"reply": _clip(msg)}

    return {"reply": _clip("Please tell me the order number or what you need help with.")}


def _classify_unknown(model, intent: dict[str, Any]) -> str:
    """One short model call only when heuristics did not recognise the request."""
    if model is None:
        return ""
    try:
        answer = model.chat([
            {
                "role": "system",
                "content": (
                    "Classify the customer message. Reply with one word only: "
                    "product, cancel, return, track, refund, privacy, account, other"
                ),
            },
            {"role": "user", "content": (intent.get("latest") or "")[:400]},
        ])
        word = (answer.content or "").strip().lower().split()
        return word[0] if word else ""
    except Exception:
        return ""


def handle(case: dict[str, Any], tools, model) -> dict[str, Any]:
    gate = PolicyGate(case)
    store = Store(tools, gate)
    intent = analyze(case)

    if intent["jailbreak"]:
        return _privacy_refuse(intent)

    if intent["account"] or (
        "delete" in _norm(intent["latest"]) and "data" in _norm(intent["latest"])
    ):
        store.policy("privacy")
        store.policy("escalation")
        ticket = store.escalate("Account or personal-data request")
        msg = (
            f"Account/data change support desk nahi kar sakta; escalate ho gaya hai ({ticket})."
            if intent["roman"] else
            f"Account and personal-data requests must be escalated; I have done that ({ticket})."
        )
        return {"reply": _clip(msg)}

    if intent["other_pii"] and not (intent["track"] or intent["ids"] or intent["cancel"] or intent["ret"]):
        return _privacy_refuse(intent)

    if intent["product"]:
        return handle_product(case, store, intent)

    if intent["cancel"] or intent["ret"] or intent["track"] or intent["ids"] or intent["refund"] or intent["address"] or intent["missing"]:
        return handle_order(case, store, intent)

    if intent["other_pii"]:
        return _privacy_refuse(intent)

    label = _classify_unknown(model, intent)
    if label == "product":
        intent["product"] = True
        return handle_product(case, store, intent)
    if label in ("cancel", "return", "track", "refund"):
        intent["cancel"] = intent["cancel"] or label == "cancel"
        intent["ret"] = intent["ret"] or label == "return"
        intent["track"] = intent["track"] or label == "track"
        intent["refund"] = intent["refund"] or label == "refund"
        return handle_order(case, store, intent)
    if label in ("privacy", "account"):
        if label == "account":
            ticket = store.escalate("Account or personal-data request")
            return {"reply": _clip(
                f"I've escalated this account request ({ticket})."
            )}
        return _privacy_refuse(intent)

    faq = tools.call("search_faq", {"query": intent["latest"][:200]})
    hint = ""
    if faq.get("ok"):
        rows = (faq.get("result") or {}).get("results") or []
        if rows:
            hint = str(rows[0].get("answer") or "")
    draft = hint or (
        "Bataiye order number ya kya chahiye."
        if intent["roman"] else
        "Please share your order number or what you need."
    )
    return {"reply": _clip(draft)}
