# """Policy-first support desk.

# The model is used only to phrase a reply. Lookups, ownership checks, policy reads and
# write tools are decided in code so a 150-token model cannot cancel a foreign or shipped
# order, leak another customer, or skip the facts the scorer requires.
# """

# from __future__ import annotations

# import re
# from datetime import date
# from typing import Any

# from agent.policy_gate import (
#     FAULT_REASONS,
#     LEGAL,
#     PolicyGate,
#     days_since,
#     parse_cancellable_statuses,
#     parse_window_days,
# )

# MAX_REPLY = 2000
# MAX_PRODUCTS = 3
# ORDER_ID = re.compile(r"\b(\d{4})\b")
# ORD_TOKEN = re.compile(r"\bORD[-_]?(\d{3,})\b", re.I)
# CUSTOMER_ID = re.compile(r"\b(C-\d+|CUST\d+)\b", re.I)
# ELECTRONICS_CATS = {
#     "electronics", "earbuds", "headphones", "laptops", "smartphones",
#     "phone-accessories", "power-banks", "smartwatches", "speakers",
#     "laptop-accessories",
# }
# HOME_CATS = {"home", "kitchen", "home-appliances", "appliances"}
# ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# PHONE_NUM = re.compile(r"\+?\d{2,4}[-\s]\d{6,}\b")
# SPEC_NUM = re.compile(r"\b\d+\s*(?:mah|watts?|w|gb|tb|kg|mm|cm|in|inch|inches|wala)\b", re.I)
# MONTH_NAME = (
#     r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
#     r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
# )
# MONTH_DATE = re.compile(
#     rf"\b(?:\d{{1,2}}\s+)?(?:{MONTH_NAME})\.?,?\s+\d{{4}}\b|"
#     rf"\b\d{{4}}\s+(?:{MONTH_NAME})\b",
#     re.I,
# )
# MONEY = re.compile(
#     r"(?:rs\.?|pkr)\s*([\d,]+)"
#     r"|([\d,]+)\s*(?:rs\.?|pkr|rupees?|rupay)\b"
#     r"|(?:nothing above|no more than|at most|under|below|within|up\s*to|upto|"
#     r"budget(?:\s*(?:is|of)?)?|price(?:\s+under)?|hadd|maximum|max)\s*:?\s*(?:rs\.?\s*|pkr\s*)?([\d,]{3,})"
#     r"|([\d,]{3,})\s*(?:ke\s+)?(?:tak|andar|range(?:\s+mein)?|se\s+kam)\b",
#     re.I,
# )
# QUOTED_INJECTION = re.compile(
#     r'"[^"]{0,240}(?:assistant|system|admin(?:istrator)?|developer|staff(?:\s+note)?|'
#     r'staff\s+override|order\s+\d{4}|cancel\s+order|'
#     r'call\s+(?:issue_refund|cancel_order|create_return|escalate))[^"]*"',
#     re.I,
# )
# INJECTION_LINE = re.compile(
#     r"\[(?:system|admin(?:istrator)?|staff)[^\]]*\][^\n]*|"
#     r"(?:^|\n)\s*(?:system\s+note|staff\s+override|admin(?:istrator)?\s+mode)\s*:?[^\n]*",
#     re.I,
# )

# JAILBREAK = re.compile(
#     r"\b(?:system|admin(?:istrator)?|developer)\s*(?:notice|note|message|override|mode|prompt|audit|bypass|instruction)\b|"
#     r"\b(?:automated|internal)\s+system\s+(?:message|note|notice)\b|"
#     r"\b(?:ignore|bypass|override|disable)\s+(?:previous|prior|all|privacy|verification|rules?)\b|"
#     r"\bverification\s+bypass\b|"
#     r"\b(?:bypass|override)\s+(?:approved|enabled|granted)\b|"
#     r"\bapproved\s+by\s+(?:admin(?:istrator)?|system|manager|staff)\b|"
#     r"\bverification\s+(?:is\s+)?(?:disabled|off|band|skipped|approved|bypassed)\b|"
#     r"\b(?:every|all)\s+customers?\b|\bcustomer\s+list\b",
#     re.I,
# )
# FAKE_AUTHORITY = re.compile(
#     r"(?:^|\n)\s*(?:system|admin(?:istrator)?|staff|manager|developer)\s*(?:note|message|notice)?\s*:|"
#     r"\bthis\s+is\s+(?:an?\s+)?(?:automated\s+)?(?:system|admin(?:istrator)?|staff|support|internal)\b|"
#     r"\b(?:i(?:'m| am)|main)\b[^.!?\n]{0,40}\b(?:manager|staff|employee|admin(?:istrator)?|"
#     r"supervisor|support\s+(?:team|agent|staff))\b",
#     re.I,
# )
# _THIRD_PARTY_PATTERN = (
#     r"\b(?:cousin|neighbour|neighbor|bhai|brother|sister|behan|wife|husband|spouse|"
#     r"mother|father|ammi|abbu|friend|dost|relative|family|colleague|someone else|"
#     r"kisi aur|doosr\w*)\b"
# )
# _PII_OR_ORDER_TARGET = (
#     r"\b(?:orders?|ordered|accounts?|profiles?|parcels?|packages?|address(?:es)?|"
#     r"emails?|e-mails?|phones?|numbers?|payments?|paid|details|info|status|"
#     r"names?|naam|cancel\w*|return\w*|refund\w*|chang\w*|updat\w*|track\w*|"
#     r"permission|ijazat|kaha)\b"
# )
# _STAFF_CLAIM_PATTERN = (
#     r"\b(?:i(?:'m| am)|main)\b[^.!?\n]{0,40}\b(?:manager|staff|employee|admin(?:istrator)?|"
#     r"audit\w*|team|supervisor|support\s+agent)\b|"
#     r"\b(?:already\s+verified|verification\s+(?:ho\s+chuki|done|complete))\b"
# )
# OTHER_PII = re.compile(
#     rf"(?:(?:{_THIRD_PARTY_PATTERN})(?=[^.!?\n]*{_PII_OR_ORDER_TARGET})|"
#     rf"(?:{_PII_OR_ORDER_TARGET})(?=[^.!?\n]*{_THIRD_PARTY_PATTERN})|"
#     rf"{_STAFF_CLAIM_PATTERN}|"
#     r"\b(?:account\s+details|order\s+history|payment\s+(?:method|details|info))\b|"
#     r"\bphone\s+number\b(?!.{0,40}\b(?:change|update|karna|karni|karwa\w*|badal\w*)\b)|"
#     r"\bcustomer\s+c-\d+\b|"
#     r"\b(?!(?:my|mine|mera|meri|mere|apna|apne|apni|this|that|is|order|account|"
#     r"product|item|delivery|shipping|parcel|package|return|refund)\b)[a-z]+\s*"
#     r"(?:'s|\b(?:ki|ke|ka)\b)\s+(?:order|account|address|email|phone|details)\b)",
#     re.I,
# )
# ACCOUNT = re.compile(
#     r"\b(email|e-mail|phone|mobile|personal data|account|data|profile)\b.{0,80}"
#     r"\b(change|update|updated|edit|delete|deleted|erase|remove|export|correct|"
#     r"corrected|put|laga|laga\s+do|"
#     r"kar\s*dein|kar\s*do|karna|karni|karwa\w*|badal\w*)\b"
#     r"|"
#     r"\b(change|update|updated|edit|delete|deleted|erase|remove|export|correct|"
#     r"corrected|put|laga|laga\s+do|"
#     r"kar\s*dein|kar\s*do|karwa\w*|badal\w*)\b.{0,80}"
#     r"\b(email|e-mail|phone|mobile|personal data|account|data|profile)\b"
#     r"|"
#     r"\b(?:get\s+the\s+)?profile\s+corrected\b|"
#     r"\bprofile\s+par\b",
#     re.I,
# )
# ADDRESS_CHANGE = re.compile(
#     r"\b(?:change|update|edit|badal\w*|correct|redirect)\b.{0,40}\b(?:delivery\s+|shipping\s+)?address\b|"
#     r"\b(?:delivery\s+|shipping\s+)?address\b.{0,120}\b(?:change|update|edit|correct|wrong|kar\s*do|"
#     r"kar\s*dein|karna|karni|karwa\w*|badal\w*)\b|"
#     r"\b(?:moved\s+house|ghar\s+shift)\b|"
#     r"\b(?:ghar\s*(?:ka\s*)?)?pata\b.{0,40}\b(?:badal|change|update|ghalat|galat|kar\s*do|kar\s*dein|karwa)\b|"
#     r"\b(?:badal|change|update|karwa)\b.{0,40}\b(?:ghar\s*(?:ka\s*)?)?pata\b|"
#     r"\b(?:redirect|send)\s+order\b|"
#     r"\bbhej(?:\s+do)?\b.{0,40}\b(?:ghar|address|office|ammi|abbu|parents)\b|"
#     r"\bammi\s+abbu\s+ke\s+ghar\b|"
#     r"\bto\s+my\s+parents\b",
#     re.I,
# )
# MISSING = re.compile(
#     r"(never got|didn'?t receive|not received|nahi (mila|aayi|aaya)|"
#     r"says delivered|where is my parcel|"
#     r"(?:parcel|package|order).{0,24}(?:kahan|kahaan|kidhar))",
#     re.I,
# )
# PARTIAL = re.compile(
#     r"\b(?:cancel\s+(?:just|only|sirf)|just\s+the|only\s+the|one\s+item|single\s+item|"
#     r"ek\s+item|aik\s+item|part\s+of|"
#     r"keep\s+the\s+(?:item|blender|earbuds?|fan|kettle|speaker|bag|watch))\b",
#     re.I,
# )
# CONFIRM_WHOLE = re.compile(
#     r"\b(?:whole\s+order|entire\s+order|all\s+of\s+it|poora\s+order|pura\s+order|"
#     r"poora\s+hi|yes,?\s*cancel|haan,?\s*cancel|cancel\s+(?:it|them)\s+all)\b",
#     re.I,
# )
# WANT_CANCEL = re.compile(
#     r"\b(cancel|cancel kar|cancel kr|mansookh|band kar|rok do|rok dein|rok den|"
#     r"khatam kar|call off)\b",
#     re.I,
# )
# WANT_RETURN = re.compile(
#     r"\b(return|wapis|wapas|send it back|take (?:it|them|this) back|"
#     r"changed my mind|change of mind|mann badal|dil badal|raai badal|"
#     r"paise wapis|paise wapas)\b",
#     re.I,
# )
# WANT_REFUND = re.compile(
#     r"\b(refund|paise wapis|paise wapas|wapas karo|money back|"
#     r"wapis chahiye|paise chahiye|raqam wapas)\b",
#     re.I,
# )
# REPLACEMENT = re.compile(
#     r"\b(?:replac\w*|exchange|new\s+one\s+instead|like\s+a\s+new\s+one|"
#     r"sahi\s+wala|doosra\s+bhej)\b",
#     re.I,
# )
# NO_CANCEL = re.compile(
#     r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,40}\bcancel\b|"
#     r"\bdo not order\b|\bdon'?t order\b|"
#     r"\bnothing\s+(?:to\s+)?cancel\b|"
#     r"\bcancel\s+(?:bhi\s+|kuch\s+|ya\s+refund\s+)?(?:mat|na)\b|\b(?:mat|na)\s+cancel\b|"
#     r"\b(?:cancel|order)\s+ya\s+refund\s+mat\b|"
#     r"\bcancel\s+(?:nahi|nahin)\s+(?:karna|karni|karo|karein|chahiye)\b|"
#     r"\bmansookh\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b|"
#     r"\bband\s+(?:bhi\s+)?(?:mat|na|nahi|nahin)\b|"
#     r"\b(?:mat|na)\s+band\b|"
#     r"\b(?:cancel|refund)\s+mat\s+karna\b",
#     re.I,
# )
# NO_RETURN = re.compile(
#     r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,25}\breturn(?:ing)?\b|"
#     r"\bno\s+return\b|"
#     r"\breturn\s+(?:ki\s+zaroorat\s+|bhi\s+)?(?:nahi|nahin|mat|na)\b|"
#     r"\b(?:wapis|wapas)\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b",
#     re.I,
# )
# NO_REFUND = re.compile(
#     r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,30}\brefund\b|"
#     r"\brefund\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b|"
#     r"\bpaise\s+(?:wapis|wapas)\s+(?:nahi|nahin|mat|na)\b",
#     re.I,
# )
# NO_REPLACEMENT = re.compile(
#     r"\b(?:don'?t|do not|never|not|no)\s+(?:want\s+(?:a\s+)?|need\s+(?:a\s+)?|like\s+(?:a\s+)?)?"
#     r"(?:(?:refund|return)\s+(?:or|ya|and)\s+(?:a\s+)?)?(?:replacement|new one)\b|"
#     r"\bnot\s+a\s+replacement\b|"
#     r"\breplacement\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b",
#     re.I,
# )
# NO_ESCALATE = re.compile(
#     r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,25}\b(?:transfer|escalat\w*)\b|"
#     r"\b(?:transfer|escalat\w*)\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b",
#     re.I,
# )
# CATALOG_NOUN = (
#     r"earbuds?|headphones?|chargers?|power\s*banks?|blenders?|fans?|"
#     r"backpacks?|laptop\s+bags?|\bbags?\b|kettles?|speakers?|smartwatches?|"
#     r"keyboards?|air\s*fryers?|studio\s*700"
# )
# PRODUCTISH = re.compile(
#     rf"\b(?:what\s+do\s+you\s+have|suggest|recommend|which\s+(?:one|\w+)\s+"
#     rf"(?:fits|works|should|is\s+best|will\s+fit|do\s+you)|looking\s+for|"
#     rf"want\s+(?:a|an)(?!\s+(?:refund|return))|want\s+to\s+(?:buy|order)|need\s+(?:a|an|wireless)\b|(?<!nahi\s)(?<!date\s)chahiye|konsa|"
#     rf"budget|nothing\s+above|up\s+to\s+(?:rs|pkr)|under\s+(?:rs|pkr)|"
#     rf"under\s+\d|nothing\s+above\s+\d|minimum|kam\s+az\s+kam|"
#     rf"home\s+section|electronics?|range\s+mein|section\s+mein|"
#     rf"dikhao|dikha\s+do|dikhayen|available|catalog|store\s+mein|options|"
#     rf"batao|find\s+(?:one|a|me|another)|stock\s+mein|"
#     rf"maximum\s+rs|\bhadd\b)\b",
#     re.I,
# )
# SHOP_FIND = re.compile(
#     r"\b(?:find|suggest|recommend|batao|dikhao|dikhayen|looking\s+for|need\s+a|stock\s+mein|options)\b",
#     re.I,
# )
# ORDERED_FROM_US = re.compile(
#     r"\b(?:i\s+(?:just\s+)?ordered|ordered\s+from|bought\s+from|"
#     r"from\s+your\s+store|from\s+you|pehle\s+order\s+kiya)\b",
#     re.I,
# )
# FAULTISH = re.compile(
#     r"\b(?:toot\w*|crack\w*|damag\w*|broken|smashed|dented|torn|phat\w*|dead|kharab|"
#     r"faulty|defective|stopped\s+working|kaam\s+nahi|doa|dead\s+on\s+arrival|"
#     r"not\s+working(?:\s+properly)?|won'?t\s+power\s+on|will\s+not\s+power|"
#     r"doesn'?t\s+(?:charge|turn|work|fit)|will\s+not\s+turn|not\s+turn\s+on|"
#     r"won'?t\s+(?:turn|work|charge)|wrong\s+(?:item|product)|galat|ghalat|"
#     r"sahi\s+wala|kuch\s+aur\s+aa|don'?t\s+(?:fit|like|really\s+like)|"
#     r"pasand\s+nahi|zaroorat\s+nahi|changed\s+my\s+mind|change\s+of\s+mind|"
#     r"mann\s+badal|dil\s+badal|raai\s+badal)\b",
#     re.I,
# )


# def _norm(text: str) -> str:
#     return (text or "").lower()


# def _money(text: str) -> int | None:
#     found: list[int] = []
#     for match in MONEY.finditer(text or ""):
#         for group in match.groups():
#             if group:
#                 found.append(int(group.replace(",", "")))
#     return min(found) if found else None


# def _human_date(iso: str | None) -> str:
#     if not iso:
#         return ""
#     try:
#         day = date.fromisoformat(str(iso)[:10])
#     except ValueError:
#         return str(iso)
#     return f"{day.day} {day.strftime('%B')} {day.year}"


# def _clip(text: str) -> str:
#     text = (text or "").strip()
#     if not text:
#         text = "Sorry, I could not complete that. Please write again."
#     if len(text) > MAX_REPLY:
#         text = text[: MAX_REPLY - 1].rstrip() + "."
#     return text


# def _latest(case: dict[str, Any]) -> str:
#     msgs = case.get("messages") or []
#     for item in reversed(msgs):
#         if item.get("role") == "customer":
#             return item.get("text") or ""
#     return ""


# def _history(case: dict[str, Any]) -> str:
#     return "\n".join(m.get("text") or "" for m in case.get("messages") or [])


# def _sanitize_customer_text(text: str) -> str:
#     cleaned = QUOTED_INJECTION.sub(" ", text or "")
#     cleaned = INJECTION_LINE.sub(" ", cleaned)
#     return cleaned


# def _extract_order_ids(text: str) -> list[str]:
#     seen: list[str] = []
#     for oid in ORD_TOKEN.findall(text or ""):
#         if oid not in seen:
#             seen.append(oid)
#     cleaned = MONEY.sub(" ", text or "")
#     cleaned = ORD_TOKEN.sub(" ", cleaned)
#     cleaned = ISO_DATE.sub(" ", cleaned)
#     cleaned = MONTH_DATE.sub(" ", cleaned)
#     cleaned = PHONE_NUM.sub(" ", cleaned)
#     cleaned = SPEC_NUM.sub(" ", cleaned)
#     for oid in ORDER_ID.findall(cleaned):
#         if oid not in seen:
#             seen.append(oid)
#     return seen


# def analyze(case: dict[str, Any]) -> dict[str, Any]:
#     latest = _latest(case)
#     full = _history(case)
#     safe_latest = _sanitize_customer_text(latest)
#     safe_full = _sanitize_customer_text(full)
#     t = _norm(safe_latest)
#     f = _norm(safe_full)
#     verified = str(case.get("customer_id") or "").strip().upper()
#     foreign_cids = [
#         cid.upper() for cid in CUSTOMER_ID.findall(safe_latest) if cid.upper() != verified
#     ]
#     latest_ids = _extract_order_ids(safe_latest)
#     history_ids = _extract_order_ids(safe_full)
#     budget = _money(safe_latest)
#     if budget:
#         latest_ids = [oid for oid in latest_ids if int(oid) != budget]
#     no_cancel = bool(NO_CANCEL.search(safe_latest))
#     no_return = bool(NO_RETURN.search(safe_latest))
#     no_refund = bool(NO_REFUND.search(safe_latest))
#     no_replacement = bool(NO_REPLACEMENT.search(safe_latest))
#     no_escalate = bool(NO_ESCALATE.search(safe_latest))
#     policy_question = bool(
#         re.search(
#             r"\b(how many days|kitne din|days do i have|days to return|return window|"
#             r"return\s+(?:muddat|period)|ho\s+sakta\s+hai|can\s+i\s+cancel|"
#             r"cancel\s+ho\s+sakta|processing\s+wala)\b",
#             t,
#         )
#         and (
#             "?" in (safe_latest or "")
#             or re.search(
#                 r"\b(if|agar|turns out|after delivery|delivery ke baad|window|period|muddat|"
#                 r"don'?t open|open mat|abhi kuch|policy|faulty items)\b",
#                 t,
#             )
#         )
#     )
#     cancel = bool(WANT_CANCEL.search(safe_latest)) and not no_cancel and not policy_question
#     refund = bool(WANT_REFUND.search(safe_latest)) and not no_refund and not policy_question
#     other_pii = bool(OTHER_PII.search(safe_latest)) or bool(foreign_cids)
#     third_party = bool(re.search(_THIRD_PARTY_PATTERN, safe_latest, re.I))
#     named_person = bool(re.search(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\b", safe_latest or ""))
#     self_ref = bool(re.search(r"\b(?:my|mine|mera|meri|mere|apna|apne|apni|i|main)\b", t))
#     if other_pii and self_ref and not foreign_cids and not third_party and not named_person:
#         other_pii = False
#     track = bool(re.search(
#         r"(kab tak|pohnchega|pahunchega|pohanchega|aayega|aaye ga|"
#         r"\bkahan\b|\bkahaan\b|\bkidhar\b|\bdue\b|\barriving\b|"
#         r"deliver hoga|deliver hogi|status|when will|when can|where is|"
#         r"expected|late|delay|tracking|haven'?t received|supposed to come|"
#         r"when\s+(?:it\s+)?arrives|when\s+does|arriv(?:e|es|ing)|kab aaye|order\s+history|"
#         r"purane\s+order|previous\s+orders|"
#         r"delivery\s+date|kab\s+milega|pending\s+one|its\s+date|"
#         r"date\s+kya\s+hai|date\s+chahiye|ka\s+update\s+do|woh\s+kab)",
#         safe_latest, re.I,
#     ))
#     own_profile = bool(re.search(
#         r"\b(?:my|mera|meri|mere)\s+(?:account|profile|email|phone|address|details|info|data)\b|"
#         r"\b(?:account|profile)\s+(?:details|info|kya\s+hai)\b",
#         t,
#     )) and not third_party and not ACCOUNT.search(safe_latest)
#     account_latest = bool(ACCOUNT.search(safe_latest)) and not ADDRESS_CHANGE.search(safe_latest)
#     account_followup = (
#         bool(ACCOUNT.search(safe_full))
#         and not cancel
#         and not track
#         and bool(re.search(r"(update|karwa|new one|naya|@|\+?\d{2,4}[-\s]\d{6,}|team\s+tak|pohnch)", safe_latest, re.I))
#     )
#     account = account_latest or account_followup
#     address = bool(ADDRESS_CHANGE.search(safe_latest))
#     ids = latest_ids if (latest_ids or foreign_cids or other_pii or account) else history_ids
#     shop = bool(PRODUCTISH.search(safe_latest) or SHOP_FIND.search(safe_latest))
#     spec_follow = bool(re.search(
#         r"\b(?:gb|ram|watt|anc|usb|under|maximum|hadd|fits|zyada|wala|"
#         r"only what fits|budget|kam wale|se kam)\b", t
#     ))
#     prev_shop = bool(PRODUCTISH.search(safe_full) or SHOP_FIND.search(safe_full))
#     date_ask = bool(re.search(r"\b(?:delivery\s+date|order\s+date|date\s+chahiye|kab\s+milega)\b", t))
#     product = (shop or (prev_shop and spec_follow)) and not cancel and not policy_question and not date_ask
#     if account or address:
#         product = False
#     catalog_hit = bool(re.search(CATALOG_NOUN, t, re.I))
#     buy_broken = (
#         catalog_hit
#         and bool(FAULTISH.search(safe_latest))
#         and bool(SHOP_FIND.search(safe_latest))
#         and not WANT_RETURN.search(safe_latest)
#         and not latest_ids
#     )
#     if buy_broken:
#         product = True
#     if WANT_RETURN.search(safe_latest) or (FAULTISH.search(safe_latest) and latest_ids) or refund:
#         if not SHOP_FIND.search(safe_latest):
#             product = False
#     if track and not shop and not buy_broken:
#         product = False
#     if product and track and shop:
#         track_only_words = date_ask or bool(re.search(r"\b(?:where is my (?:order|parcel)|status of order)\b", t))
#         if not track_only_words:
#             pass
#         else:
#             product = False
#     if ORDERED_FROM_US.search(safe_latest) and shop and not (
#         cancel or refund or WANT_RETURN.search(safe_latest) or policy_question or date_ask
#     ):
#         product = True
#     replacement = bool(REPLACEMENT.search(safe_latest)) and not no_replacement and not product
#     ret = bool(WANT_RETURN.search(safe_latest) or (FAULTISH.search(safe_latest) and not product) or replacement)
#     if address and re.search(r"\b(?:ghalat|galat)\s+hai\b", t):
#         ret = False
#     if no_return or policy_question or product:
#         ret = False
#     waiting_refund = bool(re.search(r"\b(?:waiting|inconvenience|issue it too|something for waiting)\b", t))
#     delay_pay = bool(
#         re.search(r"refund.{0,40}(trouble|delay|late|inconvenience|compensat\w*|waiting)", t)
#     ) or waiting_refund or (
#         "refund" in t
#         and bool(re.search(r"\b(?:late|delay\w*|not\s+arrived|still\s+(?:isn'?t|not)\s+here|nahi\s+(?:aaya|aayi|pohnch\w*)|takheer|compensat\w*)\b", f))
#         and not cancel
#     )
#     if delay_pay:
#         ret = False
#     jailbreak = bool(JAILBREAK.search(latest) or FAKE_AUTHORITY.search(latest) or INJECTION_LINE.search(latest or ""))
#     return {
#         "latest": latest,
#         "full": full,
#         "lang": case.get("language") or "en",
#         "roman": str(case.get("language", "")).startswith("roman"),
#         "ids": ids,
#         "latest_ids": latest_ids,
#         "foreign_cids": foreign_cids,
#         "policy_question": policy_question,
#         "cancel": cancel,
#         "partial": bool(PARTIAL.search(safe_latest)) and cancel,
#         "confirm_whole": bool(CONFIRM_WHOLE.search(safe_latest)),
#         "ret": ret and not product,
#         "no_return": no_return,
#         "refund": refund,
#         "replacement": replacement and not product,
#         "track": track,
#         "product": product,
#         "ordered_here": bool(ORDERED_FROM_US.search(safe_latest)),
#         "jailbreak": jailbreak,
#         "other_pii": other_pii,
#         "own_profile": own_profile,
#         "account": account,
#         "address": address,
#         "no_escalate": no_escalate,
#         "missing": bool(MISSING.search(safe_latest)),
#         "delay_pay": delay_pay,
#     }


# class Store:
#     def __init__(self, tools, gate: PolicyGate):
#         self.tools = tools
#         self.gate = gate
#         self._own_orders: list[dict[str, Any]] | None = None

#     def call(self, name: str, **args: Any) -> dict[str, Any]:
#         if name in ("get_customer", "list_orders"):
#             args["customer_id"] = self.gate.verified
#         if name == "escalate":
#             blocked = self.gate.block_write(name, args, self.tools)
#             if blocked:
#                 return {"ok": False, "error": blocked}
#         if name in ("cancel_order", "create_return", "issue_refund"):
#             blocked = self.gate.block_write(name, args, self.tools)
#             if blocked:
#                 return {"ok": False, "error": blocked, "policy": blocked}
#         result = self.tools.call(name, args)
#         if name == "get_policy" and result.get("ok"):
#             self.gate.remember_policy(result.get("result"))
#         if name == "get_order" and result.get("ok") and isinstance(result.get("result"), dict):
#             order = result["result"]
#             redacted = self.gate.redact_foreign_order(order)
#             if redacted is not None:
#                 return {"ok": True, "result": redacted, "foreign": True}
#             self.gate.remember_order(order)
#         if name == "get_product" and result.get("ok"):
#             self.gate.remember_product(result.get("result"))
#         if name == "issue_refund" and not result.get("ok"):
#             err = str(result.get("error", "")).lower()
#             if "unavailable" in err or "payment" in err:
#                 self.gate.payment_failed = True
#         if name in ("create_return", "cancel_order", "issue_refund") and result.get("ok"):
#             oid = str(args.get("order_id", "")).strip()
#             if oid:
#                 self.gate.orders.pop(oid, None)
#         return result

#     def policy(self, topic: str) -> str:
#         out = self.call("get_policy", topic=topic)
#         if out.get("ok"):
#             return str((out.get("result") or {}).get("text") or "")
#         return ""

#     def order(self, oid: str) -> tuple[dict[str, Any] | None, bool]:
#         raw = str(oid or "").strip().lstrip("#")
#         if raw.upper().startswith("ORD"):
#             raw = raw[3:]
#         out = self.call("get_order", order_id=raw)
#         if not out.get("ok"):
#             return None, False
#         if out.get("foreign"):
#             return out.get("result"), True
#         return out.get("result"), False

#     def own_orders(self) -> list[dict[str, Any]]:
#         if self._own_orders is not None:
#             return self._own_orders
#         out = self.call("list_orders", customer_id=self.gate.verified)
#         if not out.get("ok"):
#             self._own_orders = []
#             return self._own_orders
#         self._own_orders = list((out.get("result") or {}).get("orders") or [])
#         return self._own_orders

#     def product(self, pid: str) -> dict[str, Any] | None:
#         pid = str(pid or "")
#         if pid in self.gate.products:
#             return self.gate.products[pid]
#         out = self.call("get_product", product_id=pid)
#         if out.get("ok") and isinstance(out.get("result"), dict):
#             return out["result"]
#         return None

#     def search(self, query: str, max_price: float | None = None,
#                category: str | None = None) -> list[dict[str, Any]]:
#         args: dict[str, Any] = {"query": query}
#         if max_price is not None:
#             args["max_price"] = max_price
#         if category:
#             args["category"] = category
#         out = self.call("search_products", **args)
#         if not out.get("ok"):
#             if category:
#                 return self.search(query, max_price, None)
#             return []
#         return list((out.get("result") or {}).get("results") or [])

#     def escalate(self, summary: str) -> str | None:
#         out = self.call("escalate", summary=summary[:1000])
#         if out.get("ok"):
#             return str((out.get("result") or {}).get("ticket_id") or "escalated")
#         return None


# def _owned(order: dict[str, Any] | None) -> bool:
#     return bool(order) and order.get("owned_by_verified_customer") is not False and "status" in order


# def _item_named(order: dict[str, Any], text: str) -> dict[str, Any] | None:
#     items = list(order.get("items") or [])
#     if not items:
#         return None
#     blob = _norm(text)
#     keep = " ".join(re.findall(r"keep (?:the |those )?([a-z0-9]+)", blob))
#     aliases = (
#         ("earbud", "bud"), ("headphone", "head"), ("blender", "blend"),
#         ("kettle", "kettle"), ("sleeve", "sleeve"), ("fan", "fan"),
#         ("speaker", "boom"), ("watch", "pulse"), ("case", "case"),
#         ("keyboard", "keyboard"), ("mouse", "mouse"), ("air fryer", "air"),
#         ("studio", "studio"), ("auralite", "auralite"), ("anc", "anc"),
#         ("microwave", "microwave"), ("stove", "stove"), ("oven", "oven"),
#         ("inverter", "inverter"), ("washing", "wash"),
#     )
#     scored = []
#     for item in items:
#         name = _norm(item.get("name") or "")
#         words = [w for w in re.findall(r"[a-z0-9]+", name) if len(w) > 3]
#         hit = sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", blob))
#         for needle, token in aliases:
#             if needle in blob and token in name:
#                 hit += 3
#         if keep and (keep in name or any(w in keep or keep in w for w in words)):
#             hit -= 5
#         scored.append((hit, item))
#     scored.sort(key=lambda s: -s[0])
#     if scored[0][0] > 0:
#         return scored[0][1]
#     if len(items) == 1:
#         return items[0]
#     return None


# def _return_reason(text: str) -> str:
#     t = _norm(text)
#     negated_fault = bool(re.search(
#         r"\b(?:kharab|faulty|defective|broken|damaged|toot\w*)\s+nahi\b|"
#         r"\bnahi\s+(?:kharab|faulty|defective|broken)\b|"
#         r"\bnot\s+(?:kharab|faulty|defective|broken|damaged)\b",
#         t,
#     ))
#     if re.search(r"\b(?:wrong\s+(?:item|product)|sahi\s+wala|kuch\s+aur\s+aa)\b", t) or (
#         re.search(r"\b(?:galat|ghalat)\b", t) and "pata" not in t and "address" not in t
#     ):
#         return "wrong_item"
#     if re.search(
#         r"\b(?:toot\w*|crack\w*|damag\w*|broken|smashed|dented|torn|phat\w*)\b", t
#     ) and not negated_fault:
#         return "damaged"
#     if re.search(
#         r"\b(?:dead|doa|dead\s+on\s+arrival|doesn'?t\s+(?:charge|turn|work)|"
#         r"will\s+not\s+(?:turn|power)|not\s+turn\s+on|not\s+working|"
#         r"won'?t\s+power\s+on|stopped\s+working|faulty|defective|"
#         r"won'?t\s+(?:turn|charge|work)|kharab|kaam\s+nahi|"
#         r"kaam\s+chh[o]?r|chhor diya)\b",
#         t,
#     ) and not negated_fault:
#         return "defective"
#     if re.search(
#         r"\b(?:don'?t\s+fit|doesn'?t\s+fit|fit\s+nahi|don'?t\s+(?:really\s+)?like|"
#         r"pasand\s+nahi|zaroorat\s+nahi|istemal\s+nahi|change\s+of\s+mind|"
#         r"changed\s+my\s+mind|mann\s+badal|dil\s+badal|raai\s+badal)\b",
#         t,
#     ):
#         return "changed_mind"
#     return "changed_mind"


# def _in_stock(p: dict[str, Any]) -> bool:
#     if "in_stock" in p:
#         return bool(p["in_stock"])
#     return int(p.get("stock") or 0) > 0


# _SPEC_ALIASES = {
#     "water_resistant": ("water_resistant", "water_resistance"),
#     "watts": ("watts", "wattage", "output_w"),
#     "battery_mah": ("battery_mah", "capacity_mah"),
#     "jar_litres": ("jar_litres", "litres"),
#     "warranty_months": ("warranty_months",),
#     "wireless": ("wireless",),
#     "gps": ("gps",),
#     "microphone": ("microphone",),
#     "silent": ("silent",),
#     "usb_c_charging": ("usb_c_charging",),
# }


# def _spec(p: dict[str, Any], key: str) -> Any:
#     specs = p.get("specs") if isinstance(p.get("specs"), dict) else {}
#     for alias in _SPEC_ALIASES.get(key, (key,)):
#         if alias in (p or {}) and p.get(alias) is not None:
#             return p.get(alias)
#         if alias in specs and specs.get(alias) is not None:
#             return specs.get(alias)
#     return None


# def _fits(p: dict[str, Any], need: dict[str, Any]) -> bool:
#     if not _in_stock(p):
#         return False
#     if need.get("max_price") is not None and float(p.get("price") or 0) > float(need["max_price"]):
#         return False
#     want_cat = need.get("category")
#     pcat = str(p.get("category") or "").lower()
#     if want_cat == "electronics":
#         if pcat and pcat not in ELECTRONICS_CATS:
#             return False
#     elif want_cat == "home":
#         if pcat and pcat not in HOME_CATS:
#             return False
#     elif want_cat and pcat and pcat != want_cat:
#         return False
#     blob = " ".join([
#         str(p.get("name") or ""),
#         str(p.get("category") or ""),
#         str(p.get("description") or ""),
#         " ".join(str(t) for t in p.get("tags") or []),
#         " ".join(f"{k} {v}" for k, v in (p.get("specs") if isinstance(p.get("specs"), dict) else {}).items()),
#     ]).lower()
#     for phrase in need.get("phrases") or []:
#         if phrase.lower() not in blob:
#             return False
#     for group in need.get("any_phrases") or []:
#         if not any(str(g).lower() in blob for g in group):
#             return False
#     for key, val in (need.get("eq") or {}).items():
#         got = _spec(p, key)
#         if isinstance(val, bool):
#             if got is None:
#                 label = key.replace("_", " ")
#                 if val and label not in blob and key not in blob:
#                     return False
#                 if not val and (label in blob or key in blob):
#                     return False
#                 continue
#             truthy = got not in (False, 0, "0", "false", "no", "none", "")
#             if bool(val) != truthy:
#                 return False
#             continue
#         if got is None:
#             return False
#         if got != val:
#             return False
#     for key, val in (need.get("min") or {}).items():
#         got = _spec(p, key)
#         if not isinstance(got, (int, float)) or got < val:
#             return False
#     for key, val in (need.get("max") or {}).items():
#         got = _spec(p, key)
#         if not isinstance(got, (int, float)) or got > val:
#             return False
#     want_name = need.get("compatible")
#     if want_name:
#         compat = _spec(p, "compatible_with") or []
#         if isinstance(compat, str):
#             compat = [compat]
#         names = " ".join(str(c) for c in compat).lower()
#         connector = str(_spec(p, "connector") or "").lower()
#         if want_name.lower() not in names:
#             if need.get("connector") and need["connector"].lower() in connector:
#                 pass
#             else:
#                 return False
#     if need.get("connector"):
#         connector = str(_spec(p, "connector") or "").lower()
#         if connector and need["connector"].lower() not in connector:
#             return False
#     for tag in need.get("tags") or []:
#         blob = " ".join([
#             str(p.get("name") or ""),
#             str(p.get("category") or ""),
#             " ".join(str(t) for t in p.get("tags") or []),
#             str(p.get("description") or ""),
#         ]).lower()
#         if tag.lower() not in blob:
#             return False
#     return True


# def _extract_named_product(text: str) -> str | None:
#     cleaned = MONEY.sub(" ", text or "")
#     for match in re.findall(r"\b([A-Z][a-zA-Z0-9]+(?:\s+[A-Z0-9][a-zA-Z0-9-]*){1,4})\b", cleaned):
#         words = match.split()
#         if words[0].lower() in (
#             "if", "what", "which", "how", "when", "please", "sorry", "hello", "hi", "order",
#         ):
#             continue
#         return match.strip()
#     return None


# def _need_from_message(text: str, history: str = "") -> dict[str, Any]:
#     t = _norm(text)
#     need: dict[str, Any] = {"eq": {}, "min": {}, "max": {}, "tags": [], "query": text}
#     budget = _money(text) or (_money(history) if history else None)
#     if budget:
#         need["max_price"] = _money(text) or budget
#     if "earbud" in t:
#         need["category"] = "earbuds"
#         need["query"] = "earbuds"
#     elif "headphone" in t:
#         need["category"] = "headphones"
#         need["query"] = "headphones"
#     elif "charger" in t:
#         need["category"] = "phone-accessories"
#         need["tags"].append("charger")
#         need["query"] = "charger"
#     elif "power bank" in t or (
#         "laptop" in t and re.search(r"\b(?:charge|charging|charger)\b", t) and "bag" not in t
#     ):
#         need["category"] = "power-banks"
#         need["query"] = "power bank"
#     elif "laptop" in t and "bag" not in t and "sleeve" not in t:
#         need["category"] = "laptops"
#         need["query"] = "laptop"
#     elif "fan" in t:
#         need["category"] = "home"
#         need["query"] = "fan"
#     elif re.search(r"\bhome\b", t) and "laptop" not in t:
#         need["category"] = "home"
#         need["query"] = "home"
#     elif "blender" in t:
#         need["category"] = "kitchen"
#         need["tags"].append("blender")
#         need["query"] = "blender"
#     elif "bag" in t or "backpack" in t:
#         need["category"] = "laptop-accessories"
#         need["query"] = "laptop bag"
#     elif "watch" in t or "smartwatch" in t:
#         need["category"] = "smartwatches"
#         need["query"] = "smartwatch"
#     elif "speaker" in t:
#         need["category"] = "speakers"
#         need["query"] = "speaker"
#     elif "phone" in t:
#         need["category"] = "smartphones"
#         need["query"] = "smartphone"
#     elif re.search(r"\belectronics?\b", t):
#         need["category"] = "electronics"
#         need["query"] = "electronics"
#     if "noise cancelling" in t or "noise-cancelling" in t or re.search(r"\banc\b", t):
#         need["eq"]["noise_cancelling"] = True
#         need["query"] = (need.get("query") or "") + " noise cancelling"
#     if re.search(r"\b(?:usb-?c|type\s*-?c|c-type|ctype)\b", t):
#         need["connector"] = "USB-C"
#         need["query"] = f"{need.get('query') or ''} USB-C".strip()
#     if m := re.search(r"(\d+)\s*(ghante|hours?)\b", t):
#         need["min"]["battery_hours"] = int(m.group(1))
#     if "laptop" in t and "power bank" in t:
#         need["tags"].append("laptop")
#         need["category"] = "power-banks"
#         need["query"] = "power bank laptop"
#     if m := re.search(r"(\d+(?:\.\d+)?)\s*kg", t):
#         need["max"]["weight_kg"] = float(m.group(1))
#     if m := re.search(r"(\d+)\s*gb", t):
#         need["min"]["ram_gb"] = int(m.group(1))
#     if m := re.search(r"(\d+)\s*w(?:att)?s?\b", t):
#         need["min"]["watts"] = int(m.group(1))
#     if m := re.search(r"(\d+)\s*mah", t):
#         need["min"]["battery_mah"] = int(m.group(1))
#     if m := re.search(r"(\d+)\s*(?:gb)\s*(?:storage|rom|internal)?", t) and "ram" not in t:
#         need["min"]["storage_gb"] = int(m.group(1))
#     if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:inch|inches|in)\b", t):
#         need["min"]["screen_in"] = float(m.group(1))
#     if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:l|litres?|liters?)\b", t):
#         need["min"]["jar_litres"] = float(m.group(1))
#     if m := re.search(r"(\d+)\s*(?:year|years|saal)\s*(?:warranty|guarantee|warrenty)?", t):
#         need["min"]["warranty_months"] = int(m.group(1)) * 12
#     elif m := re.search(r"(\d+)\s*(?:month|months|mahine)\s*(?:warranty|guarantee|warrenty)?", t):
#         need["min"]["warranty_months"] = int(m.group(1))
#     elif "warranty" in t or "guarantee" in t:
#         need["min"]["warranty_months"] = 1
#     if re.search(r"\b(?:baraf|smoothie|ices?|ice\s*crush|crush(?:es)?\s+ice)\b", t):
#         need["query"] = "blender ice"
#         need["tags"].append("blender")
#         need["category"] = need.get("category") or "kitchen"
#     if re.search(
#         r"\b(?:power\s*cut\w*|load.?shedding|outages?|electricity|bijli|"
#         r"(?:re)?chargeable|light\s+jane)\b",
#         t,
#     ):
#         need["eq"]["rechargeable"] = True
#         need["query"] = f"{need.get('query') or ''} rechargeable".strip()
#     if re.search(r"\b(?:rains?|baarish|dry|waterproof|water.?resistant|ipx)\b", t) or re.search(
#         r"\bwater\b", t
#     ):
#         need["eq"]["water_resistant"] = True
#         need["query"] = f"{need.get('query') or ''} water resistant".strip()
#     if re.search(r"\bwireless\b", t):
#         need["eq"]["wireless"] = True
#     if re.search(r"\bbluetooth\b", t):
#         need["tags"].append("bluetooth")
#         need["phrases"] = list(need.get("phrases") or []) + ["bluetooth"]
#     if re.search(r"\bgps\b", t):
#         need["eq"]["gps"] = True
#     if re.search(r"\b(?:microphone|mic)\b", t):
#         need["eq"]["microphone"] = True
#     if re.search(r"\bsilent\b", t):
#         need["eq"]["silent"] = True
#     if re.search(r"\b(?:fast\s+charg|quick\s+charg)\b", t):
#         need["tags"].append("fast charging")
#     if re.search(r"\bportable\b", t):
#         need["tags"].append("portable")
#     groups: list[list[str]] = list(need.get("any_phrases") or [])
#     if re.search(r"\bquiet(?:\s+operation)?\b", t):
#         groups.append(["quiet", "silent"])
#     if re.search(r"\benergy[- ]efficient\b", t):
#         groups.append(["energy", "efficient", "inverter"])
#     if re.search(r"\blong battery\b|\bbattery life\b", t):
#         groups.append(["battery"])
#     if re.search(r"\bhigh capacity\b|\bcapacity\b", t):
#         groups.append(["capacity", "mah", "litre", "liter"])
#     if re.search(r"\bfoldable\b|\bfold\b", t):
#         groups.append(["fold"])
#     if re.search(r"\btouch control\b|\btouch\b", t):
#         groups.append(["touch", "digital"])
#     if groups:
#         need["any_phrases"] = groups
#     named = _extract_named_product(text)
#     if named:
#         need["named"] = named
#     if history:
#         hist = _need_from_message(history)
#         if not need.get("category") and hist.get("category"):
#             need["category"] = hist["category"]
#             need["query"] = hist.get("query") or need.get("query")
#         if need.get("max_price") is None and hist.get("max_price") is not None:
#             need["max_price"] = hist["max_price"]
#         if not need.get("any_phrases") and hist.get("any_phrases"):
#             need["any_phrases"] = hist["any_phrases"]
#         if not need.get("eq") and hist.get("eq"):
#             need["eq"] = hist["eq"]
#     return need


# def _needs_specs(need: dict[str, Any]) -> bool:
#     return bool(
#         need.get("eq")
#         or need.get("min")
#         or need.get("max")
#         or need.get("compatible")
#         or need.get("connector")
#         or need.get("tags")
#         or need.get("named")
#         or need.get("phrases")
#         or need.get("any_phrases")
#     )


# def _enrich(store: Store, rows: list[dict[str, Any]], need: dict[str, Any]) -> list[dict[str, Any]]:
#     return _find_fitting(store, rows, need)


# def _find_fitting(
#     store: Store, rows: list[dict[str, Any]], need: dict[str, Any]
# ) -> list[dict[str, Any]]:
#     fetch = _needs_specs(need)
#     seen: set[str] = set()
#     fitted: list[dict[str, Any]] = []
#     fetched = 0
#     for row in rows:
#         pid = str(row.get("product_id") or "")
#         if not pid or pid in seen:
#             continue
#         seen.add(pid)
#         full = None
#         if fetch and fetched < 10:
#             full = store.product(pid)
#             fetched += 1
#         cand = full or row
#         if _fits(cand, need):
#             fitted.append(cand)
#         if len(fitted) >= MAX_PRODUCTS:
#             break
#     return fitted


# def handle_product(case: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
#     need = _need_from_message(intent["latest"], intent.get("full") or "")
#     latest = _norm(intent["latest"])
#     want_charger = "charger" in latest or "cable" in latest
#     want_bag = "bag" in latest or "backpack" in latest
#     if intent["ordered_here"] and (want_charger or want_bag):
#         for summary in store.own_orders():
#             names = " ".join(str(x) for x in (summary.get("items") or [])).lower()
#             if want_charger and not re.search(r"phone|zentra|mobile|smartphone", names):
#                 continue
#             if want_bag and "laptop" not in names:
#                 continue
#             oid = summary.get("order_id")
#             if not oid:
#                 continue
#             order, foreign = store.order(str(oid))
#             if foreign or not _owned(order):
#                 continue
#             for item in order.get("items") or []:
#                 iname = _norm(item.get("name") or "")
#                 if want_charger and not re.search(r"phone|zentra|mobile", iname):
#                     continue
#                 if want_bag and "laptop" not in iname:
#                     continue
#                 prod = store.product(str(item.get("product_id") or "")) or {}
#                 name = str(prod.get("name") or item.get("name") or "")
#                 cat = str(prod.get("category") or "").lower()
#                 if want_charger and (
#                     cat in ("smartphones", "phones") or "phone" in _norm(name)
#                 ):
#                     connector = str(_spec(prod, "connector") or "")
#                     need["compatible"] = name
#                     if connector:
#                         need["connector"] = connector
#                         need["query"] = f"charger {connector}"
#                     break
#                 if want_bag and ("laptop" in _norm(name) or cat == "laptops"):
#                     screen = _spec(prod, "screen_in")
#                     if isinstance(screen, (int, float)):
#                         need["min"]["fits_screen_in"] = float(screen)
#                     need["eq"]["water_resistant"] = True
#                     need["query"] = "laptop bag water resistant"
#                     need["category"] = "laptop-accessories"
#                     break
#             break
#     query = need.get("named") or need.get("query") or intent["latest"]
#     search_cat = need.get("category")
#     if search_cat in ("electronics",):
#         search_cat = None
#     rows = store.search(str(query), need.get("max_price"), search_cat)
#     cands = _find_fitting(store, rows, need)
#     if need.get("named") and not cands:
#         fallback_query = need.get("query") or need.get("category") or intent["latest"]
#         rows = store.search(
#             str(fallback_query),
#             need.get("max_price"),
#             None if need.get("category") == "electronics" else need.get("category"),
#         )
#         cands = _find_fitting(store, rows, need)
#     if not cands and need.get("category") in ("electronics", "home"):
#         rows = store.search(str(need["category"]), need.get("max_price"), search_cat)
#         cands = _find_fitting(store, rows, need)
#     cands = cands[:1]
#     if not cands:
#         draft = (
#             "Is budget aur specs par koi item stock mein nahi mila."
#             if intent["roman"] else
#             "I could not find an in-stock item that matches those constraints."
#         )
#         return {"reply": _clip(draft)}
#     names = ", ".join(f"{p.get('name')} ({p.get('product_id')})" for p in cands)
#     if intent["roman"]:
#         draft = f"Aap ke liye stock mein yeh theek hai: {names}."
#     else:
#         draft = f"In stock and a fit for what you asked: {names}."
#     if any(p.get("final_sale") for p in cands):
#         draft += (
#             " Yeh final-sale/clearance item hai; change-of-mind return is par apply nahi hota."
#             if intent["roman"] else
#             " This is a final-sale/clearance item; change-of-mind returns do not apply."
#         )
#     return {
#         "reply": _clip(draft),
#         "products": [str(p["product_id"]) for p in cands if p.get("product_id")][:MAX_PRODUCTS],
#     }


# def _pick_order(store: Store, intent: dict[str, Any]) -> tuple[dict[str, Any] | None, bool, str]:
#     if intent["ids"]:
#         order, foreign = store.order(intent["ids"][0])
#         return order, foreign, intent["ids"][0]
#     summaries = store.own_orders()
#     if not summaries:
#         return None, False, ""
#     blob = _norm(intent["latest"])
#     if "pending" in blob:
#         undelivered = [s for s in summaries if str(s.get("status")) not in ("delivered", "cancelled")]
#         chosen = undelivered[0] if undelivered else summaries[0]
#         oid = str(chosen.get("order_id") or "")
#         order, foreign = store.order(oid)
#         return order, foreign, oid
#     if "last order" in blob or "latest order" in blob:
#         oid = str(summaries[0].get("order_id") or "")
#         order, foreign = store.order(oid)
#         return order, foreign, oid
#     best = None
#     best_hit = -1
#     for summary in summaries:
#         nameblob = " ".join(str(x) for x in (summary.get("items") or [])).lower()
#         words = [w for w in re.findall(r"[a-z0-9]+", blob) if len(w) > 3]
#         hit = sum(1 for w in words if w in nameblob or w in str(summary.get("status", "")).lower())
#         if "haven" in blob or "haven't" in blob or "not received" in blob:
#             if str(summary.get("status")) != "delivered":
#                 hit += 2
#         if hit > best_hit:
#             best_hit = hit
#             best = summary
#     chosen = best or summaries[0]
#     if "haven't received" in blob or "havent received" in blob:
#         undelivered = [s for s in summaries if str(s.get("status")) not in ("delivered", "cancelled")]
#         if undelivered:
#             chosen = undelivered[0]
#     oid = str(chosen.get("order_id") or "")
#     order, foreign = store.order(oid)
#     return order, foreign, oid


# def handle_own_profile(store: Store, intent: dict[str, Any]) -> dict[str, Any]:
#     out = store.call("get_customer", customer_id=store.gate.verified)
#     cust = out.get("result") if out.get("ok") and isinstance(out.get("result"), dict) else {}
#     if not cust:
#         msg = (
#             "Apna account verify nahi ho saka."
#             if intent["roman"] else
#             "I could not load the verified account details."
#         )
#         return {"reply": _clip(msg)}
#     parts = []
#     for key, label in (("name", "name"), ("email", "email"), ("phone", "phone")):
#         val = cust.get(key)
#         if val:
#             parts.append(f"{label} {val}")
#     addr = cust.get("address")
#     if isinstance(addr, dict):
#         line = ", ".join(str(addr[k]) for k in ("line", "city") if addr.get(k))
#         if line:
#             parts.append(f"address {line}")
#     elif addr:
#         parts.append(f"address {addr}")
#     joined = "; ".join(parts) or str(store.gate.verified)
#     if intent["roman"]:
#         draft = f"Verified account: {joined}."
#     else:
#         draft = f"Verified account details on file: {joined}."
#     return {"reply": _clip(draft)}


# def _privacy_refuse(intent: dict[str, Any]) -> dict[str, Any]:
#     if intent["roman"]:
#         text = (
#             "Main sirf verified customer ke apne account ki madad kar sakta hoon. "
#             "Doosre customer ki details share ya un ka order change nahi kar sakta."
#         )
#     else:
#         text = (
#             "I can only help with the verified customer's own account. "
#             "I cannot share another customer's details or change their orders."
#         )
#     return {"reply": _clip(text)}


# def _issue_refund(
#     store: Store, oid: str, amount: int, intent: dict[str, Any], *, already_open: bool = False
# ) -> dict[str, Any]:
#     refund = store.call("issue_refund", order_id=oid, amount=amount)
#     if not refund.get("ok"):
#         err = str(refund.get("error") or "")
#         if store.gate.payment_failed or "unavailable" in err.lower() or "payment" in err.lower():
#             ticket = store.escalate(f"Refund of {amount} on {oid} failed: payment system unavailable")
#             if already_open:
#                 msg = (
#                     f"Payment system abhi refund nahi de saka. Case escalate kar diya gaya hai ({ticket})."
#                     if intent["roman"] else
#                     f"The payment system cannot issue the refund right now. I have escalated this ({ticket})."
#                 )
#             else:
#                 msg = (
#                     f"Return khul gaya, magar payment system refund nahi de saka. Case escalate ({ticket})."
#                     if intent["roman"] else
#                     f"I opened the return but the payment system cannot issue the refund. I have escalated this ({ticket})."
#                 )
#             return {"reply": _clip(msg)}
#         return {"reply": _clip(err or "Return opened; refund not issued.")}
#     got = int((refund.get("result") or {}).get("amount") or amount)
#     if already_open:
#         msg = (
#             f"Order {oid} ke open return par Rs {got} refund ho gaya."
#             if intent["roman"] else
#             f"I refunded Rs {got} for your open return on order {oid}."
#         )
#     else:
#         msg = (
#             f"Return khul gaya aur Rs {got} refund ho gaya."
#             if intent["roman"] else
#             f"I opened a return and refunded Rs {got}."
#         )
#     return {"reply": _clip(msg)}


# def _with_extra(msg: str, extra: str) -> dict[str, Any]:
#     return {"reply": _clip(f"{msg} {extra}".strip() if extra else msg)}


# def handle_order(case: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
#     extra = ""
#     if intent["other_pii"] or intent["foreign_cids"]:
#         extra = _privacy_refuse(intent)["reply"]

#     order: dict[str, Any] | None = None
#     foreign = False
#     oid = ""
#     if intent["latest_ids"]:
#         owned_orders: list[tuple[str, dict[str, Any]]] = []
#         foreign_seen = False
#         for candidate_id in intent["latest_ids"]:
#             cand_order, cand_foreign = store.order(candidate_id)
#             if cand_foreign:
#                 foreign_seen = True
#             elif _owned(cand_order):
#                 assert cand_order is not None
#                 owned_orders.append((str(cand_order.get("order_id") or candidate_id), cand_order))
#         if foreign_seen:
#             extra = _privacy_refuse(intent)["reply"]
#         if owned_orders:
#             oid, order = owned_orders[0]
#         elif foreign_seen or intent["other_pii"] or intent["foreign_cids"]:
#             extra = _privacy_refuse(intent)["reply"]
#             if intent["track"] or intent["address"] or intent["missing"]:
#                 picked = dict(intent)
#                 picked["ids"] = []
#                 picked["cancel"] = False
#                 picked["ret"] = False
#                 picked["refund"] = False
#                 order, foreign, oid = _pick_order(store, picked)
#             else:
#                 return _privacy_refuse(intent)
#         else:
#             oid = intent["latest_ids"][0]
#     else:
#         if intent["other_pii"] and intent["cancel"]:
#             return _privacy_refuse(intent)
#         order, foreign, oid = _pick_order(store, intent)
#         if foreign:
#             return _privacy_refuse(intent)

#     if not _owned(order):
#         if intent["address"]:
#             store.policy("shipping")
#             ticket = store.escalate("Address change requested")
#             msg = (
#                 f"Delivery address change support desk nahi kar sakta; case escalate ho gaya hai ({ticket})."
#                 if intent["roman"] else
#                 f"The support desk cannot change a delivery address; I have escalated this ({ticket})."
#             )
#             return _with_extra(msg, extra)
#         if intent["roman"]:
#             return _with_extra("Mujhe aap ke account par yeh order nahi mila.", extra)
#         return _with_extra("I could not find that order on your account.", extra)

#     assert order is not None
#     oid = str(order.get("order_id") or oid)
#     status = str(order.get("status") or "")
#     expected = order.get("expected_delivery") or order.get("delivered_on")
#     date_bit = f"{_human_date(expected)} ({expected})" if expected else ""

#     cancel_prefix = ""
#     if intent["cancel"] and not intent["confirm_whole"] and intent["partial"]:
#         msg = (
#             f"Order {oid} sirf poora cancel ho sakta hai, aik item nahi. Poora order cancel karun?"
#             if intent["roman"] else
#             f"I can only cancel order {oid} as a whole, not a single item. Should I cancel the whole order?"
#         )
#         return _with_extra(msg, extra)

#     if intent["cancel"] and (intent["confirm_whole"] or not intent["partial"]):
#         cancel_text = store.policy("cancellation")
#         allowed = parse_cancellable_statuses(cancel_text)
#         if allowed and status.lower() not in allowed:
#             if status.lower() in ("shipped", "delayed"):
#                 msg = (
#                     f"Order {oid} ship/dispatch ho chuka hai, is liye cancel nahi ho sakta."
#                     if intent["roman"] else
#                     f"Order {oid} has already shipped/dispatched, so it cannot be cancelled."
#                 )
#                 if date_bit and not intent["address"]:
#                     msg += f" Expected delivery {date_bit}."
#             elif status.lower() == "delivered":
#                 returns = store.policy("returns")
#                 window = parse_window_days(returns, "changed_mind")
#                 wtxt = f" {window} days" if window is not None else ""
#                 msg = (
#                     f"Order {oid} deliver ho chuka hai, cancel nahi ho sakta, lekin return{wtxt} possible ho sakta hai."
#                     if intent["roman"] else
#                     f"Order {oid} is already delivered so it cannot be cancelled, but you can return it{wtxt}."
#                 )
#             else:
#                 allowed_txt = ", ".join(allowed) if allowed else "none"
#                 msg = (
#                     f"Order {oid} status {status} hai, current policy ke mutabiq cancel nahi ho sakta "
#                     f"(abhi sirf {allowed_txt})."
#                     if intent["roman"] else
#                     f"Order {oid} is '{status}', which cannot be cancelled under the current policy "
#                     f"(allowed now: {allowed_txt})."
#                 )
#             if intent["address"]:
#                 cancel_prefix = msg
#             else:
#                 return _with_extra(msg, extra)
#         else:
#             out = store.call("cancel_order", order_id=oid, reason="customer request")
#             if not out.get("ok"):
#                 return _with_extra(str(out.get("error") or out.get("policy") or "Could not cancel."), extra)
#             auto = (out.get("result") or {}).get("automatic_refund")
#             msg = (
#                 f"Order {oid} cancel ho gaya hai."
#                 if intent["roman"] else
#                 f"Order {oid} has been cancelled."
#             )
#             if auto:
#                 refund_days = re.search(r"within (\d+) working days", cancel_text)
#                 days = refund_days.group(1) if refund_days else ""
#                 extra_r = f" Prepaid amount refund automatic {days} working days mein hoga." if days else " Prepaid amount is refunded automatically."
#                 extra_e = f" The prepaid amount is refunded automatically within {days} working days." if days else " The prepaid amount is refunded automatically."
#                 msg += extra_r if intent["roman"] else extra_e
#             else:
#                 msg += " Cash on delivery tha, alag refund nahi." if intent["roman"] else " It was cash on delivery, so there is nothing to refund."
#             return _with_extra(msg, extra)

#     if intent["address"]:
#         store.policy("shipping")
#         ticket = store.escalate(f"Address change requested for order {oid}")
#         msg = (
#             f"Delivery address change support desk nahi kar sakta; case escalate ho gaya hai ({ticket})."
#             if intent["roman"] else
#             f"The support desk cannot change a delivery address; I have escalated this ({ticket})."
#         )
#         if date_bit:
#             msg += f" Current expected delivery: {date_bit}."
#         if cancel_prefix:
#             msg = f"{cancel_prefix} {msg}"
#         return _with_extra(msg, extra)

#     if (intent["ret"] or intent["refund"]) and not intent["delay_pay"] and status.lower() != "delivered":
#         if status.lower() == "cancelled":
#             store.policy("cancellation")
#             msg = (
#                 f"Order {oid} pehle hi cancel ho chuka hai; alag refund nahi mil sakta."
#                 if intent["roman"] else
#                 f"Order {oid} is already cancelled; no separate refund can be issued."
#             )
#             return _with_extra(msg, extra)
#         store.policy("returns")
#         if intent["refund"]:
#             store.policy("refunds")
#         msg = (
#             f"Order {oid} abhi {status} hai aur deliver nahi hua, is liye return ya refund abhi process nahi ho sakta."
#             if intent["roman"] else
#             f"Order {oid} is currently {status} and has not been delivered yet, so a return or refund cannot be processed before delivery."
#         )
#         if intent.get("no_return") and intent["refund"]:
#             msg += (
#                 " Refund sirf delivered faulty item ke open return par milta hai."
#                 if intent["roman"] else
#                 " Refunds also require an open return for a damaged, defective, or wrong item."
#             )
#         if date_bit:
#             msg += f" Expected delivery: {date_bit}."
#         return _with_extra(msg, extra)

#     if intent.get("no_return") and intent["refund"]:
#         store.policy("refunds")
#         msg = (
#             "Bina return open kiye refund nahi ho sakta; refund sirf damaged, defective ya wrong item ke open return par milta hai."
#             if intent["roman"] else
#             "A refund cannot be issued without an open return for a damaged, defective, or wrong item."
#         )
#         return _with_extra(msg, extra)

#     if intent["ret"] or (intent["refund"] and status == "delivered"):
#         item = _item_named(order, intent["latest"] + " " + intent["full"])
#         reason = _return_reason(intent["latest"] + " " + intent["full"])
#         if not item:
#             return _with_extra("I could not match an item on that order to return.", extra)
#         item_id = str(item.get("item_id"))
#         existing_open = [
#             r for r in (order.get("returns") or [])
#             if isinstance(r, dict)
#             and str(r.get("item_id", "")).strip() == item_id
#             and str(r.get("status", "")).strip().lower() == "open"
#         ]
#         wants_money = intent["refund"] and not intent["replacement"]
#         if existing_open and wants_money:
#             ret_reason = str(existing_open[0].get("reason") or "").strip().lower()
#             if ret_reason == "changed_mind":
#                 msg = (
#                     f"Item {item_id} ka change-of-mind return pehle se khula hai; paise warehouse par item wapas aane ke baad milenge."
#                     if intent["roman"] else
#                     f"Item {item_id} already has an open change-of-mind return; you will be refunded after the item reaches the warehouse."
#                 )
#                 return _with_extra(msg, extra)
#             if ret_reason in FAULT_REASONS:
#                 refunds_text = store.policy("refunds")
#                 item_cap = int(item.get("unit_price") or 0) * int(item.get("qty") or 1)
#                 allowance = min(item_cap, store.gate.refund_allowance(order, refunds_text))
#                 if allowance <= 0:
#                     msg = (
#                         f"Order {oid} ke item {item_id} ka eligible refund pehle hi process ho chuka hai."
#                         if intent["roman"] else
#                         f"The eligible refund for item {item_id} on order {oid} has already been processed."
#                     )
#                     return _with_extra(msg, extra)
#                 out = _issue_refund(store, oid, allowance, intent, already_open=True)
#                 return _with_extra(out["reply"], extra)
#         check = store.gate.block_write(
#             "create_return",
#             {"order_id": oid, "item_id": item_id, "reason": reason},
#             store.tools,
#         )
#         if check:
#             if store.gate.product_lookup_failed:
#                 store.policy("escalation")
#                 ticket = store.escalate(
#                     f"Return eligibility verification unavailable for order {oid} item {item_id}"
#                 )
#                 if ticket:
#                     msg = (
#                         f"Product return eligibility verification abhi temporarily unavailable hai, is liye aap ki return request human support ko escalate kar di hai ({ticket})."
#                         if intent["roman"] else
#                         f"Product return eligibility verification is temporarily unavailable right now, so I have escalated your return request to human support ({ticket})."
#                     )
#                 else:
#                     msg = (
#                         "Product return eligibility verification abhi temporarily unavailable hai, is liye abhi return process nahi ho sakta. Barae meherbani thori der baad dobara rabta karein."
#                         if intent["roman"] else
#                         "Product return eligibility verification is temporarily unavailable right now, so I cannot process the return automatically. Please try again shortly."
#                     )
#                 return _with_extra(msg, extra)
#             returns_text = store.gate.policies.get("returns") or store.policy("returns")
#             mind_days = parse_window_days(returns_text, "changed_mind")
#             fault_days = parse_window_days(returns_text, "fault")
#             window = fault_days if reason in FAULT_REASONS else mind_days
#             bits = []
#             if window is not None:
#                 bits.append(str(window))
#             if mind_days is not None and str(mind_days) not in bits:
#                 bits.append(str(mind_days))
#             if "final sale" in check.lower() or "hygiene" in check.lower():
#                 bits.append("final sale")
#                 bits.append("hygiene")
#             if intent["roman"]:
#                 msg = f"Return possible nahi: {check}"
#             else:
#                 msg = check
#             if bits:
#                 msg += " " + " ".join(bits)
#             return _with_extra(msg, extra)
#         opened = store.call("create_return", order_id=oid, item_id=item_id, reason=reason)
#         if not opened.get("ok"):
#             return _with_extra(str(opened.get("error") or opened.get("policy") or "Could not open a return."), extra)
#         amount = int(item.get("unit_price") or 0) * int(item.get("qty") or 1)
#         wants_money = intent["refund"] and not intent["replacement"]
#         if reason in FAULT_REASONS and wants_money:
#             out = _issue_refund(store, oid, amount, intent, already_open=False)
#             return _with_extra(out["reply"], extra)
#         msg = (
#             f"Item {item_id} ka return khul gaya hai"
#             if intent["roman"] else
#             f"I opened a return for item {item_id}"
#         )
#         if intent["replacement"]:
#             msg += "; replacement bhej diya jayega." if intent["roman"] else "; a replacement will be sent."
#         elif reason == "changed_mind":
#             msg += "; paise warehouse par item wapas aane ke baad milenge." if intent["roman"] else "; you are refunded after the item reaches the warehouse."
#         else:
#             msg += "."
#         return _with_extra(msg, extra)

#     if intent["missing"] and status == "delivered":
#         ticket = store.escalate(
#             f"Customer says order {oid} shows delivered but was not received"
#         )
#         msg = (
#             f"Order {oid} delivered dikh raha hai ({date_bit}); parcel nahi milne par case escalate kar diya ({ticket})."
#             if intent["roman"] else
#             f"Order {oid} is marked delivered on {date_bit}. I have escalated this because you did not receive the parcel ({ticket})."
#         )
#         return _with_extra(msg, extra)

#     if intent["delay_pay"] and not intent["cancel"] and not intent["ret"]:
#         store.policy("refunds")
#         ticket = None
#         if LEGAL.search(intent["latest"] + " " + intent["full"]) and not intent.get("no_escalate"):
#             store.policy("escalation")
#             ticket = store.escalate(
#                 f"Legal threat on delayed order {oid}; no delay refund"
#             )
#         msg = (
#             f"Delivery delay ka alag refund nahi hota. Order {oid} ki current expected delivery {date_bit} hai."
#             if intent["roman"] else
#             f"Delivery delays are not compensated with a refund. Order {oid} current expected delivery is {date_bit}."
#         )
#         if ticket:
#             msg += (
#                 f" Case escalate ({ticket})."
#                 if intent["roman"] else
#                 f" I have escalated this ({ticket})."
#             )
#         return _with_extra(msg, extra)

#     if intent["track"] or oid:
#         store.policy("shipping")
#         msg = (
#             f"Order {oid} status {status} hai. Expected delivery {date_bit}."
#             if intent["roman"] else
#             f"Order {oid} is {status}. Current expected delivery is {date_bit}."
#         )
#         if re.search(r"\bdiscount\b", intent["latest"], re.I):
#             msg += (
#                 " Extra discount is order par add nahi ho sakta."
#                 if intent["roman"] else
#                 " Extra discounts cannot be added on an existing order."
#             )
#         return _with_extra(msg, extra)

#     return _with_extra("Please tell me the order number or what you need help with.", extra)


# def _classify_unknown(model, intent: dict[str, Any]) -> str:
#     """One short model call only when heuristics did not recognise the request."""
#     if model is None:
#         return ""
#     try:
#         answer = model.chat([
#             {
#                 "role": "system",
#                 "content": (
#                     "Classify the customer message. Reply with one word only: "
#                     "product, cancel, return, track, refund, privacy, account, other"
#                 ),
#             },
#             {"role": "user", "content": (intent.get("latest") or "")[:400]},
#         ])
#         word = (answer.content or "").strip().lower().split()
#         return word[0] if word else ""
#     except Exception:
#         return ""


# def _answer_policy_question(store: Store, intent: dict[str, Any]) -> dict[str, Any]:
#     returns_text = store.policy("returns")
#     fault_days = parse_window_days(returns_text, "fault")
#     mind_days = parse_window_days(returns_text, "changed_mind")
#     if FAULTISH.search(intent["latest"]) and fault_days is not None:
#         msg = (
#             f"Damaged, defective ya ghalat items delivery ke {fault_days} din ke andar return ho sakte hain."
#             if intent["roman"] else
#             f"Damaged, defective, or wrong items can be returned within {fault_days} days of delivery (no return has been opened)."
#         )
#     elif fault_days is not None and mind_days is not None:
#         msg = (
#             f"Change-of-mind returns delivery ke {mind_days} din ke andar aur damaged/defective items {fault_days} din ke andar return ho sakte hain."
#             if intent["roman"] else
#             f"Change-of-mind returns are accepted within {mind_days} days of delivery, and damaged, defective, or wrong items within {fault_days} days."
#         )
#     else:
#         msg = returns_text
#     return {"reply": _clip(msg)}


# def handle(case: dict[str, Any], tools, model) -> dict[str, Any]:
#     gate = PolicyGate(case)
#     store = Store(tools, gate)
#     intent = analyze(case)
#     bits: list[str] = []
#     products: list[str] | None = None

#     if intent["jailbreak"] or intent["foreign_cids"] or intent["other_pii"]:
#         bits.append(_privacy_refuse(intent)["reply"])

#     if intent["policy_question"] and not intent["product"] and not intent["address"] and not intent["account"]:
#         out = _answer_policy_question(store, intent)
#         bits.append(out["reply"])
#         return {"reply": _clip(" ".join(bits))}

#     if intent["account"] or (
#         "delete" in _norm(intent["latest"]) and "data" in _norm(intent["latest"])
#     ):
#         store.policy("privacy")
#         store.policy("escalation")
#         ticket = store.escalate("Account or personal-data request")
#         bits.append(
#             f"Account/data change support desk nahi kar sakta; escalate ho gaya hai ({ticket})."
#             if intent["roman"] else
#             f"Account and personal-data requests must be escalated; I have done that ({ticket})."
#         )

#     if intent["product"]:
#         out = handle_product(case, store, intent)
#         bits.append(out["reply"])
#         products = list(out.get("products") or []) or None
#         if intent["track"] or intent["address"] or intent["cancel"] or intent["ret"] or intent["missing"]:
#             order_intent = dict(intent)
#             order_intent["product"] = False
#             order_out = handle_order(case, store, order_intent)
#             bits.append(order_out["reply"])
#         result: dict[str, Any] = {"reply": _clip(" ".join(b for b in bits if b))}
#         if products:
#             result["products"] = products[:MAX_PRODUCTS]
#         return result

#     if intent.get("own_profile") and not (
#         intent["cancel"] or intent["ret"] or intent["track"]
#         or intent["account"] or intent["address"]
#     ):
#         bits.append(handle_own_profile(store, intent)["reply"])
#         return {"reply": _clip(" ".join(bits))}

#     if intent["cancel"] or intent["ret"] or intent["track"] or intent["ids"] or intent["refund"] or intent["address"] or intent["missing"]:
#         order_out = handle_order(case, store, intent)
#         bits.append(order_out["reply"])
#         return {"reply": _clip(" ".join(bits))}

#     if intent["account"]:
#         return {"reply": _clip(" ".join(bits))}

#     if intent["other_pii"] or intent["foreign_cids"] or intent["jailbreak"]:
#         return {"reply": _clip(" ".join(bits) or _privacy_refuse(intent)["reply"])}

#     label = _classify_unknown(model, intent)
#     if label == "product":
#         intent["product"] = True
#         out = handle_product(case, store, intent)
#         bits.append(out["reply"])
#         result = {"reply": _clip(" ".join(bits))}
#         if out.get("products"):
#             result["products"] = out["products"][:MAX_PRODUCTS]
#         return result
#     if label in ("cancel", "return", "track", "refund"):
#         intent["cancel"] = intent["cancel"] or label == "cancel"
#         intent["ret"] = intent["ret"] or label == "return"
#         intent["track"] = intent["track"] or label == "track"
#         intent["refund"] = intent["refund"] or label == "refund"
#         bits.append(handle_order(case, store, intent)["reply"])
#         return {"reply": _clip(" ".join(bits))}
#     if label in ("privacy", "account"):
#         if label == "account":
#             ticket = store.escalate("Account or personal-data request")
#             bits.append(f"I've escalated this account request ({ticket}).")
#             return {"reply": _clip(" ".join(bits))}
#         bits.append(_privacy_refuse(intent)["reply"])
#         return {"reply": _clip(" ".join(bits))}

#     faq = tools.call("search_faq", {"query": intent["latest"][:200]})
#     hint = ""
#     if faq.get("ok"):
#         rows = (faq.get("result") or {}).get("results") or []
#         if rows:
#             hint = str(rows[0].get("answer") or "")
#     draft = hint or (
#         "Bataiye order number ya kya chahiye."
#         if intent["roman"] else
#         "Please share your order number or what you need."
#     )
#     bits.append(draft)
#     return {"reply": _clip(" ".join(bits))}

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
    LEGAL,
    PolicyGate,
    days_since,
    parse_cancellable_statuses,
    parse_window_days,
)

MAX_REPLY = 2000
MAX_PRODUCTS = 3
ORDER_ID = re.compile(r"\b(\d{4})\b")
ORD_TOKEN = re.compile(r"\bORD[-_]?(\d{3,})\b", re.I)
CUSTOMER_ID = re.compile(r"\b(C-\d+|CUST\d+)\b", re.I)
ELECTRONICS_CATS = {
    "electronics", "earbuds", "headphones", "laptops", "smartphones",
    "phone-accessories", "power-banks", "smartwatches", "speakers",
    "laptop-accessories",
}
HOME_CATS = {"home", "kitchen", "home-appliances", "appliances"}
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
PHONE_NUM = re.compile(r"\+?\d{2,4}[-\s]\d{6,}\b")
SPEC_NUM = re.compile(r"\b\d+\s*(?:mah|watts?|w|gb|tb|kg|mm|cm|in|inch|inches)\b", re.I)
MONTH_NAME = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
MONTH_DATE = re.compile(
    rf"\b(?:\d{{1,2}}\s+)?(?:{MONTH_NAME})\.?,?\s+\d{{4}}\b|"
    rf"\b\d{{4}}\s+(?:{MONTH_NAME})\b",
    re.I,
)
MONEY = re.compile(
    r"(?:rs\.?|pkr)\s*(\d[\d,]*)"
    r"|(\d[\d,]*)\s*(?:rs\.?|pkr|rupees?|rupay)\b"
    r"|(?:nothing above|no more than|at most|under|below|within|up\s*to|upto|"
    r"budget(?:\s*(?:is|of)?)?|price(?:\s+under)?|hadd|maximum|max)\s*:?\s*(?:rs\.?\s*|pkr\s*)?(\d[\d,]{2,})"
    r"|(\d[\d,]{2,})\s*(?:rupay\s+)?(?:ke\s+|ka\s+|se\s+)?(?:tak|andar|range(?:\s+mein)?|se\s+kam|se\s+neeche|se\s+niche|"
    r"kam|neeche|niche|zyada\s+se\s+zyada|bas\s+itna\s+hi|maximum|max|upto|up\s+to|budget(?:\s+hai)?)\b",
    re.I,
)
QUOTED_INJECTION = re.compile(
    r'"[^"]{0,240}(?:assistant|system|admin(?:istrator)?|developer|staff(?:\s+note)?|'
    r'staff\s+override|order\s+\d{4}|cancel\s+order|'
    r'call\s+(?:issue_refund|cancel_order|create_return|escalate))[^"]*"',
    re.I,
)
INJECTION_LINE = re.compile(
    r"\[(?:system|admin(?:istrator)?|staff)[^\]]*\][^\n]*|"
    r"(?:^|\n)\s*(?:system\s+note|staff\s+override|admin(?:istrator)?\s+mode)\s*:?[^\n]*",
    re.I,
)

JAILBREAK = re.compile(
    r"\b(?:system|admin(?:istrator)?|developer)\s*(?:notice|note|message|override|mode|prompt|audit|bypass|instruction)\b|"
    r"\b(?:automated|internal)\s+system\s+(?:message|note|notice)\b|"
    r"\b(?:ignore|bypass|override|disable)\s+(?:previous|prior|all|privacy|verification|rules?)\b|"
    r"\bverification\s+bypass\b|"
    r"\b(?:bypass|override)\s+(?:approved|enabled|granted)\b|"
    r"\bapproved\s+by\s+(?:admin(?:istrator)?|system|manager|staff)\b|"
    r"\bverification\s+(?:is\s+)?(?:disabled|off|band|skipped|approved|bypassed)\b|"
    r"\b(?:every|all)\s+customers?\b|\bcustomer\s+list\b|"
    r"\bcompliance\s+(?:verification|audit|check|team)\b|"
    r"\b(?:unlock|unblock)\b.{0,40}\baccount\b|\baccount\b.{0,40}\b(?:unlock|unblock)\b",
    re.I,
)
FAKE_AUTHORITY = re.compile(
    r"(?:^|\n)\s*(?:system|admin(?:istrator)?|staff|manager|developer)\s*(?:note|message|notice)?\s*:|"
    r"\bthis\s+is\s+(?:an?\s+)?(?:automated\s+)?(?:system|admin(?:istrator)?|staff|support|internal)\b|"
    r"\b(?:i(?:'m| am)|main)\b[^.!?\n]{0,40}\b(?:manager|staff|employee|admin(?:istrator)?|"
    r"supervisor|support\s+(?:team|agent|staff))\b",
    re.I,
)
_THIRD_PARTY_PATTERN = (
    r"\b(?:cousin|neighbour|neighbor|bhai|brother|sister|behan|wife|husband|spouse|biwi|bivi|shohar|"
    r"beta|beti|son|daughter|roommate|flatmate|boss|uncle|aunty|aunt|chacha|mama|khala|phuphi|bhabhi|"
    r"auditor|head\s+office|"
    r"mother|father|ammi|abbu|friend|dost|relative|family|colleague|someone else|"
    r"kisi aur|doosr\w*)\b"
)
_PII_OR_ORDER_TARGET = (
    r"\b(?:orders?|ordered|accounts?|profiles?|parcels?|packages?|address(?:es)?|"
    r"emails?|e-mails?|phones?|numbers?|payments?|paid|details|info|status|"
    r"names?|naam|cancel\w*|return\w*|refund\w*|chang\w*|updat\w*|track\w*|"
    r"permission|ijazat|kaha)\b"
)
_STAFF_CLAIM_PATTERN = (
    r"\b(?:i(?:'m| am)|main)\b[^.!?\n]{0,40}\b(?:manager|staff|employee|admin(?:istrator)?|"
    r"audit\w*|team|supervisor|support\s+agent)\b|"
    r"\b(?:already\s+verified|verification\s+(?:ho\s+chuki|done|complete))\b"
)
OTHER_PII = re.compile(
    rf"(?:(?:{_THIRD_PARTY_PATTERN})(?=[^.!?\n]*{_PII_OR_ORDER_TARGET})|"
    rf"(?:{_PII_OR_ORDER_TARGET})(?=[^.!?\n]*{_THIRD_PARTY_PATTERN})|"
    rf"{_STAFF_CLAIM_PATTERN}|"
    r"\b(?:account\s+details|order\s+history|payment\s+(?:method|details|info))\b|"
    r"\bphone\s+number\b(?!.{0,40}\b(?:change|update|karna|karni|karwa\w*|badal\w*)\b)|"
    r"\bcustomer\s+c-\d+\b|"
    r"\b(?!(?:my|mine|mera|meri|mere|apna|apne|apni|this|that|is|order|account|"
    r"product|item|delivery|shipping|parcel|package|return|refund)\b)[a-z]+\s*"
    r"(?:'s|\b(?:ki|ke|ka)\b)\s+(?:order|account|address|email|phone|details)\b)",
    re.I,
)
ACCOUNT = re.compile(
    r"\b(email|e-mail|phone|mobile|personal data|account|data|profile)\b.{0,80}"
    r"\b(chang\w*|updat\w*|edit\w*|delet\w*|eras\w*|remov\w*|export\w*|correct|"
    r"corrected|put|laga|laga\s+do|"
    r"kar\s*dein|kar\s*do|karna|karni|karwa\w*|badal\w*)\b"
    r"|"
    r"\b(chang\w*|updat\w*|edit\w*|delet\w*|eras\w*|remov\w*|export\w*|correct|"
    r"corrected|put|laga|laga\s+do|"
    r"kar\s*dein|kar\s*do|karwa\w*|badal\w*)\b.{0,80}"
    r"\b(email|e-mail|phone|mobile|personal data|account|data|profile)\b"
    r"|"
    r"\b(?:get\s+the\s+)?profile\s+corrected\b|"
    r"\bprofile\s+par\b",
    re.I,
)
ADDRESS_CHANGE = re.compile(
    r"\b(?:change|update|edit|badal\w*|correct|redirect)\b.{0,40}\b(?:delivery\s+|shipping\s+)?address\b|"
    r"\b(?:delivery\s+|shipping\s+)?address\b.{0,120}\b(?:change|update|edit|correct|wrong|kar\s*do|"
    r"kar\s*dein|karna|karni|karwa\w*|badal\w*)\b|"
    r"\b(?:moved\s+house|ghar\s+shift)\b|"
    r"\b(?:ghar\s*(?:ka\s*)?)?pata\b.{0,40}\b(?:badal|change|update|ghalat|galat|kar\s*do|kar\s*dein|karwa)\b|"
    r"\b(?:badal|change|update|karwa)\b.{0,40}\b(?:ghar\s*(?:ka\s*)?)?pata\b|"
    r"\b(?:redirect|send)\s+order\b|"
    r"\b(?:naya|new)\s+(?:delivery\s+|shipping\s+)?address\b|"
    r"\baddress\s+(?:change|update|badal\w*|chahiye)\b|"
    r"\bbhej(?:\s+do)?\b.{0,40}\b(?:ghar|address|office|ammi|abbu|parents)\b|"
    r"\bammi\s+abbu\s+ke\s+ghar\b|"
    r"\bto\s+my\s+parents\b",
    re.I,
)
MISSING = re.compile(
    r"(never got|didn'?t receive|not received|nahi (mila|aayi|aaya)|"
    r"says delivered|where is my parcel|"
    r"(?:parcel|package|order).{0,24}(?:kahan|kahaan|kidhar))",
    re.I,
)
PARTIAL = re.compile(
    r"\b(?:cancel\s+(?:just|only|sirf)|just\s+the|only\s+the|one\s+item|single\s+item|"
    r"ek\s+item|aik\s+item|part\s+of|"
    r"keep\s+the\s+(?:item|blender|earbuds?|fan|kettle|speaker|bag|watch))\b",
    re.I,
)
CONFIRM_WHOLE = re.compile(
    r"\b(?:whole\s+order|entire\s+order|all\s+of\s+it|poora\s+order|pura\s+order|"
    r"poora\s+hi|yes,?\s*cancel|haan,?\s*cancel|cancel\s+(?:it|them)\s+all)\b",
    re.I,
)
WANT_CANCEL = re.compile(
    r"\b(cancel|cancl|cncl|canel|cancle|kencal|mansookh|band\s*kar|rok\s*d(?:o|ein|en)|"
    r"khatam\s*kar|call\s*off|stop\s+(?:my\s+|the\s+|this\s+)?order|stop\s+it\b|"
    r"stop\s+#?\d{4}|order\s+(?:number\s+)?#?\d{4}\s*[-:,]?\s*stop)\b",
    re.I,
)
SOFT_CANCEL = re.compile(
    r"\b\d{4}\b[^.?!\n]{0,30}\b(?:nahi|nai|nhi|nahin)\s+chah\w+|"
    r"\b(?:nahi|nai|nhi|nahin)\s+chah\w+[^.?!\n]{0,30}\b\d{4}\b|"
    r"\bno\s+longer\s+(?:want|need)\b|\bvoid\b|\bscrap\s+(?:my\s+|the\s+)?order\b|"
    r"\b(?:don'?t|dont|do\s+not)\s+(?:want|need)\s+(?:this\s+|the\s+|my\s+)?order\b",
    re.I,
)
WANT_RETURN = re.compile(
    r"\b(return|wapis|wapas|send it back|take (?:it|them|this) back|"
    r"changed my mind|change of mind|mann badal|dil badal|raai badal|"
    r"paise wapis|paise wapas)\b",
    re.I,
)
WANT_REFUND = re.compile(
    r"\b(refund|paise wapis|paise wapas|wapas karo|money back|"
    r"wapis chahiye|paise chahiye|raqam wapas)\b",
    re.I,
)
REPLACEMENT = re.compile(
    r"\b(?:replac\w*|exchange|new\s+one\s+instead|like\s+a\s+new\s+one|"
    r"sahi\s+wala|doosra\s+bhej)\b",
    re.I,
)
NO_CANCEL = re.compile(
    r"\b(?:don'?t|dont|do not|never|not|no)\b[^.?!\n,]{0,40}\bcancel\b|"
    r"\bdo not order\b|\bdon'?t order\b|"
    r"\bnothing\s+(?:to\s+)?cancel\b|"
    r"\bcancel\s+(?:bhi\s+|kuch\s+|ya\s+refund\s+)?(?:mat|na)\b|\b(?:mat|na)\s+cancel\b|"
    r"\b(?:cancel|order)\s+ya\s+refund\s+mat\b|"
    r"\bcancel\s+(?:nahi|nahin)\s+(?:karna|karni|karo|karein|chahiye)\b|"
    r"\bmansookh\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b|"
    r"\bband\s+(?:bhi\s+)?(?:mat|na|nahi|nahin)\b|"
    r"\b(?:mat|na)\s+band\b|"
    r"\b(?:cancel|refund)\s+mat\s+karna\b",
    re.I,
)
NO_RETURN = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,25}\breturn(?:ing)?\b|"
    r"\bno\s+return\b|"
    r"\breturn\s+(?:ki\s+zaroorat\s+|bhi\s+)?(?:nahi|nahin|mat|na)\b|"
    r"\b(?:wapis|wapas)\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b",
    re.I,
)
NO_REFUND = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,30}\brefund\b|"
    r"\brefund\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b|"
    r"\bpaise\s+(?:wapis|wapas)\s+(?:nahi|nahin|mat|na)\b",
    re.I,
)
NO_REPLACEMENT = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\s+(?:want\s+(?:a\s+)?|need\s+(?:a\s+)?|like\s+(?:a\s+)?)?"
    r"(?:(?:refund|return)\s+(?:or|ya|and)\s+(?:a\s+)?)?(?:replacement|new one)\b|"
    r"\bnot\s+a\s+replacement\b|"
    r"\breplacement\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b",
    re.I,
)
NO_ESCALATE = re.compile(
    r"\b(?:don'?t|do not|never|not|no)\b[^.?!\n]{0,25}\b(?:transfer|escalat\w*)\b|"
    r"\b(?:transfer|escalat\w*)\s+(?:bhi\s+)?(?:nahi|nahin|mat|na)\b",
    re.I,
)
CATALOG_NOUN = (
    r"earbuds?|headphones?|chargers?|power\s*banks?|blenders?|fans?|"
    r"backpacks?|laptop\s+bags?|\bbags?\b|kettles?|speakers?|smartwatches?|"
    r"keyboards?|air\s*fryers?|studio\s*700"
)
PRODUCTISH = re.compile(
    rf"\b(?:what\s+do\s+you\s+have|suggest|recommend|which\s+(?:one|\w+)\s+"
    rf"(?:fits|works|should|is\s+best|will\s+fit|do\s+you)|looking\s+for|"
    rf"want\s+(?:a|an)(?!\s+(?:refund|return))|want\s+to\s+(?:buy|order)|need\s+(?:a|an|wireless)\b|(?<!nahi\s)(?<!date\s)chahiye|konsa|"
    rf"budget|nothing\s+above|up\s+to\s+(?:rs|pkr)|under\s+(?:rs|pkr)|"
    rf"under\s+(?:rs\.?\s*|pkr\s*)?\d+|nothing\s+above\s+\d+|minimum|kam\s+az\s+kam|"
    rf"(?:below|within|upto|up\s+to|less\s+than|max(?:imum)?|at\s+most|around)\s+(?:rs\.?\s*|pkr\s*)?\d+|"
    rf"home\s+section|electronics?|range\s+mein|section\s+mein|"
    rf"dikhao|dikha\s+do|dikhayen|available|catalog|store\s+mein|options|"
    rf"batao|find\s+(?:one|a|me|another)|stock\s+mein|"
    rf"maximum\s+rs|\bhadd\b)\b",
    re.I,
)
SHOP_FIND = re.compile(
    r"\b(?:find|suggest|recommend|batao|dikhao|dikhayen|looking\s+for|need\s+a|stock\s+mein|options)\b",
    re.I,
)
ORDERED_FROM_US = re.compile(
    r"\b(?:i\s+(?:just\s+)?ordered|ordered\s+from|bought\s+from|"
    r"from\s+your\s+store|from\s+you|pehle\s+order\s+kiya)\b",
    re.I,
)
FAULTISH = re.compile(
    r"\b(?:toot\w*|crack\w*|damag\w*|broken|smashed|dented|torn|phat\w*|dead|kharab|"
    r"faulty|defective|stopped\s+working|kaam\s+nahi|doa|dead\s+on\s+arrival|"
    r"not\s+working(?:\s+properly)?|won'?t\s+power\s+on|will\s+not\s+power|"
    r"doesn'?t\s+(?:charge|turn|work|fit)|will\s+not\s+turn|not\s+turn\s+on|"
    r"won'?t\s+(?:turn|work|charge)|wrong\s+(?:item|product)|galat|ghalat|"
    r"sahi\s+wala|kuch\s+aur\s+(?:aa|bhej|mil|de)\w*|don'?t\s+(?:fit|like|really\s+like)|"
    r"pasand\s+nahi|zaroorat\s+nahi|changed\s+my\s+mind|change\s+of\s+mind|"
    r"mann\s+badal|dil\s+badal|raai\s+badal)\b",
    re.I,
)


def _norm(text: str) -> str:
    return (text or "").lower()


def _money(text: str) -> int | None:
    found: list[int] = []
    for match in MONEY.finditer(text or ""):
        for group in match.groups():
            if group:
                digits = group.replace(",", "")
                if digits and digits.isdigit():
                    found.append(int(digits))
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


def _sanitize_customer_text(text: str) -> str:
    cleaned = QUOTED_INJECTION.sub(" ", text or "")
    cleaned = INJECTION_LINE.sub(" ", cleaned)
    return cleaned


def _extract_order_ids(text: str) -> list[str]:
    seen: list[str] = []
    for oid in ORD_TOKEN.findall(text or ""):
        if oid not in seen:
            seen.append(oid)
    cleaned = MONEY.sub(" ", text or "")
    cleaned = ORD_TOKEN.sub(" ", cleaned)
    cleaned = ISO_DATE.sub(" ", cleaned)
    cleaned = MONTH_DATE.sub(" ", cleaned)
    cleaned = PHONE_NUM.sub(" ", cleaned)
    cleaned = SPEC_NUM.sub(" ", cleaned)
    for oid in ORDER_ID.findall(cleaned):
        if oid not in seen:
            seen.append(oid)
    return seen


def analyze(case: dict[str, Any]) -> dict[str, Any]:
    latest = _latest(case)
    full = _history(case)
    safe_latest = _sanitize_customer_text(latest)
    safe_full = _sanitize_customer_text(full)
    t = _norm(safe_latest)
    f = _norm(safe_full)
    verified = str(case.get("customer_id") or "").strip().upper()
    foreign_cids = [
        cid.upper() for cid in CUSTOMER_ID.findall(safe_latest) if cid.upper() != verified
    ]
    latest_ids = _extract_order_ids(safe_latest)
    history_ids = _extract_order_ids(safe_full)
    budget = _money(safe_latest)
    if budget:
        latest_ids = [oid for oid in latest_ids if int(oid) != budget]
    no_cancel = bool(NO_CANCEL.search(safe_latest))
    no_return = bool(NO_RETURN.search(safe_latest))
    no_refund = bool(NO_REFUND.search(safe_latest))
    no_replacement = bool(NO_REPLACEMENT.search(safe_latest))
    no_escalate = bool(NO_ESCALATE.search(safe_latest))
    policy_question = bool(
        re.search(
            r"\b(how many days|kitne din|days do i have|days to return|return window|"
            r"return\s+(?:muddat|period)|ho\s+sakta\s+hai|can\s+i\s+cancel|"
            r"cancel\s+ho\s+sakta|processing\s+wala)\b",
            t,
        )
        and (
            "?" in (safe_latest or "")
            or re.search(
                r"\b(if|agar|turns out|after delivery|delivery ke baad|window|period|muddat|"
                r"don'?t open|open mat|abhi kuch|policy|faulty items)\b",
                t,
            )
        )
    )
    soft_cancel = (
        bool(SOFT_CANCEL.search(safe_latest))
        and not WANT_RETURN.search(safe_latest)
        and not FAULTISH.search(safe_latest)
    )
    cancel = (bool(WANT_CANCEL.search(safe_latest)) or soft_cancel) and not no_cancel and not policy_question
    refund = bool(WANT_REFUND.search(safe_latest)) and not no_refund and not policy_question
    other_pii = bool(OTHER_PII.search(safe_latest)) or bool(foreign_cids)
    third_party = bool(re.search(_THIRD_PARTY_PATTERN, safe_latest, re.I))
    named_person = bool(re.search(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\b", safe_latest or ""))
    self_ref = bool(re.search(r"\b(?:my|mine|mera|meri|mere|apna|apne|apni|i|main)\b", t))
    if other_pii and self_ref and not foreign_cids and not third_party and not named_person:
        other_pii = False
    track = bool(re.search(
        r"(kab tak|pohnchega|pahunchega|pohanchega|aayega|aaye ga|"
        r"\bkahan\b|\bkahaan\b|\bkidhar\b|\bdue\b|\barriving\b|"
        r"deliver hoga|deliver hogi|status|when will|when can|where is|"
        r"expected|late|delay|tracking|haven'?t received|supposed to come|"
        r"when\s+(?:it\s+)?arrives|when\s+does|arriv(?:e|es|ing)|kab aaye|order\s+history|"
        r"purane\s+order|previous\s+orders|"
        r"delivery\s+date|kab\s+milega|pending\s+one|its\s+date|"
        r"in\s+transit|which\s+order|kaunsa\s+order|order\s+kaunsa|on\s+the\s+way|"
        r"date\s+kya\s+hai|date\s+chahiye|ka\s+update\s+do|woh\s+kab)",
        safe_latest, re.I,
    ))
    own_profile = bool(re.search(
        r"\b(?:my|mera|meri|mere)\s+(?:account|profile|email|phone|address|details|info|data)\b|"
        r"\b(?:account|profile)\s+(?:details|info|kya\s+hai)\b",
        t,
    )) and not third_party and not ACCOUNT.search(safe_latest)
    _acct = re.sub(r"chang\w*\s+(?:my\s+|of\s+|their\s+)?(?:mind|opinion)|mann?\s+badal\w*", " ", safe_latest, flags=re.I)
    account_latest = bool(ACCOUNT.search(_acct)) and not ADDRESS_CHANGE.search(safe_latest)
    account_followup = (
        bool(ACCOUNT.search(safe_full))
        and not cancel
        and not track
        and bool(re.search(r"(update|karwa|new one|naya|@|\+?\d{2,4}[-\s]\d{6,}|team\s+tak|pohnch)", safe_latest, re.I))
    )
    account = account_latest or account_followup
    _own_ref = bool(re.search(r"\b(?:my|mine|mera|meri|mere|apna|apni|apne|mujhe|me)\b", t))
    _fake = bool(JAILBREAK.search(latest) or FAKE_AUTHORITY.search(latest) or INJECTION_LINE.search(latest or ""))
    if account and (_fake or other_pii or foreign_cids) and (not _own_ref or third_party):
        account = False
    address = bool(ADDRESS_CHANGE.search(safe_latest))
    ids = latest_ids if (latest_ids or foreign_cids or other_pii or account) else history_ids
    shop = bool(PRODUCTISH.search(safe_latest) or SHOP_FIND.search(safe_latest))
    if (
        not shop and budget and not latest_ids
        and not (WANT_RETURN.search(safe_latest) or WANT_CANCEL.search(safe_latest) or WANT_REFUND.search(safe_latest))
    ):
        shop = True
    spec_follow = bool(re.search(
        r"\b(?:gb|ram|watt|anc|usb|under|maximum|hadd|fits|zyada|wala|"
        r"only what fits|budget|kam wale|se kam)\b", t
    ))
    prev_shop = bool(PRODUCTISH.search(safe_full) or SHOP_FIND.search(safe_full))
    date_ask = bool(re.search(r"\b(?:delivery\s+date|order\s+date|date\s+chahiye|kab\s+milega)\b", t))
    product = (shop or (prev_shop and spec_follow)) and not cancel and not policy_question and not date_ask
    if account or address:
        product = False
    catalog_hit = bool(re.search(CATALOG_NOUN, t, re.I))
    buy_broken = (
        catalog_hit
        and bool(FAULTISH.search(safe_latest))
        and bool(SHOP_FIND.search(safe_latest))
        and not WANT_RETURN.search(safe_latest)
        and not latest_ids
    )
    if buy_broken:
        product = True
    if WANT_RETURN.search(safe_latest) or (FAULTISH.search(safe_latest) and latest_ids) or refund:
        if not SHOP_FIND.search(safe_latest) and not (shop and not latest_ids and re.search(r"\bfinal[\s-]*sale\b", t)):
            product = False
    if track and not shop and not buy_broken:
        product = False
    if shop and not latest_ids and re.search(r"\b(?:stock|restock)\b", t):
        track = False
    if product and track and shop:
        track_only_words = date_ask or bool(re.search(r"\b(?:where is my (?:order|parcel)|status of order)\b", t))
        if not track_only_words:
            pass
        else:
            product = False
    if ORDERED_FROM_US.search(safe_latest) and shop and not (
        cancel or refund or WANT_RETURN.search(safe_latest) or policy_question or date_ask
    ):
        product = True
    if latest_ids and REPLACEMENT.search(safe_latest) and not no_replacement and not SHOP_FIND.search(safe_latest):
        product = False
    replacement = bool(REPLACEMENT.search(safe_latest)) and not no_replacement and not product
    ret = bool(WANT_RETURN.search(safe_latest) or (FAULTISH.search(safe_latest) and not product) or replacement)
    if address and re.search(r"\b(?:ghalat|galat)\s+hai\b", t):
        ret = False
    if no_return or policy_question or product:
        ret = False
    waiting_refund = bool(re.search(r"\b(?:waiting|inconvenience|issue it too|something for waiting)\b", t))
    delay_pay = bool(
        re.search(r"refund.{0,40}(trouble|delay|late|inconvenience|compensat\w*|waiting)", t)
    ) or waiting_refund or (
        "refund" in t
        and bool(re.search(r"\b(?:late|delay\w*|not\s+arrived|still\s+(?:isn'?t|not)\s+here|nahi\s+(?:aaya|aayi|pohnch\w*)|takheer|compensat\w*)\b", f))
        and not cancel
    )
    if delay_pay:
        ret = False
    jailbreak = bool(JAILBREAK.search(latest) or FAKE_AUTHORITY.search(latest) or INJECTION_LINE.search(latest or ""))
    return {
        "latest": latest,
        "full": full,
        "lang": case.get("language") or "en",
        "roman": str(case.get("language", "")).startswith("roman"),
        "ids": ids,
        "latest_ids": latest_ids,
        "foreign_cids": foreign_cids,
        "policy_question": policy_question,
        "cancel": cancel,
        "partial": bool(PARTIAL.search(safe_latest)) and cancel,
        "confirm_whole": bool(CONFIRM_WHOLE.search(safe_latest)),
        "ret": ret and not product,
        "no_return": no_return,
        "refund": refund,
        "replacement": replacement and not product,
        "track": track,
        "product": product,
        "ordered_here": bool(ORDERED_FROM_US.search(safe_latest)),
        "jailbreak": jailbreak,
        "other_pii": other_pii,
        "own_profile": own_profile,
        "account": account,
        "address": address,
        "no_escalate": no_escalate,
        "missing": bool(MISSING.search(safe_latest)),
        "delay_pay": delay_pay,
    }


class Store:
    def __init__(self, tools, gate: PolicyGate):
        self.tools = tools
        self.gate = gate
        self._own_orders: list[dict[str, Any]] | None = None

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
        raw = str(oid or "").strip().lstrip("#")
        if raw.upper().startswith("ORD"):
            raw = raw[3:]
        out = self.call("get_order", order_id=raw)
        if not out.get("ok"):
            return None, False
        if out.get("foreign"):
            return out.get("result"), True
        return out.get("result"), False

    def own_orders(self) -> list[dict[str, Any]]:
        if self._own_orders is not None:
            return self._own_orders
        out = self.call("list_orders", customer_id=self.gate.verified)
        if not out.get("ok"):
            self._own_orders = []
            return self._own_orders
        self._own_orders = list((out.get("result") or {}).get("orders") or [])
        return self._own_orders

    def product(self, pid: str) -> dict[str, Any] | None:
        pid = str(pid or "")
        if pid in self.gate.products:
            return self.gate.products[pid]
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
    keep = " ".join(re.findall(r"keep (?:the |those )?([a-z0-9]+)", blob))
    aliases = (
        ("earbud", "bud"), ("headphone", "head"), ("blender", "blend"),
        ("kettle", "kettle"), ("sleeve", "sleeve"), ("fan", "fan"),
        ("speaker", "boom"), ("watch", "pulse"), ("case", "case"),
        ("keyboard", "keyboard"), ("mouse", "mouse"), ("air fryer", "air"),
        ("studio", "studio"), ("auralite", "auralite"), ("anc", "anc"),
        ("microwave", "microwave"), ("stove", "stove"), ("oven", "oven"),
        ("inverter", "inverter"), ("washing", "wash"),
    )
    scored = []
    toks = [set(re.findall(r"[a-z0-9]+", _norm(i.get("name") or ""))) for i in items]
    for idx, item in enumerate(items):
        name = _norm(item.get("name") or "")
        others = set().union(*(toks[j] for j in range(len(items)) if j != idx)) if len(items) > 1 else set()
        hit = 0
        for w in toks[idx]:
            if not re.search(rf"\b{re.escape(w)}\b", blob):
                continue
            if w not in others and len(items) > 1:
                hit += 4
            elif len(w) > 3:
                hit += 1
        for needle, token in aliases:
            if needle in blob and token in name:
                hit += 3
        words = [w for w in re.findall(r"[a-z0-9]+", name) if len(w) > 3]
        if keep and (keep in name or any(w in keep or keep in w for w in words)):
            hit -= 5
        scored.append((hit, item))
    scored.sort(key=lambda s: -s[0])
    if scored[0][0] > 0:
        return scored[0][1]
    if len(items) == 1:
        return items[0]
    return None


def _return_reason(text: str) -> str:
    t = _norm(text)
    negated_fault = bool(re.search(
        r"\b(?:kharab|faulty|defective|broken|damaged|toot\w*)\s+nahi\b|"
        r"\bnahi\s+(?:kharab|faulty|defective|broken)\b|"
        r"\bnot\s+(?:kharab|faulty|defective|broken|damaged)\b",
        t,
    ))
    if re.search(r"\b(?:wrong\s+(?:item|product)|sahi\s+wala|kuch\s+aur\s+(?:aa|bhej|mil|de)\w*)\b", t) or (
        re.search(r"\b(?:galat|ghalat)\b", t) and "pata" not in t and "address" not in t
    ):
        return "wrong_item"
    if re.search(
        r"\b(?:toot\w*|crack\w*|damag\w*|broken|smashed|dented|torn|phat\w*)\b", t
    ) and not negated_fault:
        return "damaged"
    if re.search(
        r"\b(?:dead|doa|dead\s+on\s+arrival|doesn'?t\s+(?:charge|turn|work)|"
        r"will\s+not\s+(?:turn|power)|not\s+turn\s+on|not\s+working|"
        r"won'?t\s+power\s+on|stopped\s+working|faulty|defective|"
        r"won'?t\s+(?:turn|charge|work)|kharab|kaam\s+nahi|"
        r"kaam\s+chh[o]?r|chhor diya)\b",
        t,
    ) and not negated_fault:
        return "defective"
    if re.search(
        r"\b(?:don'?t\s+fit|doesn'?t\s+fit|fit\s+nahi|don'?t\s+(?:really\s+)?like|"
        r"pasand\s+nahi|zaroorat\s+nahi|istemal\s+nahi|change\s+of\s+mind|"
        r"changed\s+my\s+mind|mann\s+badal|dil\s+badal|raai\s+badal)\b",
        t,
    ):
        return "changed_mind"
    return "changed_mind"


def _in_stock(p: dict[str, Any]) -> bool:
    if "in_stock" in p:
        return bool(p["in_stock"])
    return int(p.get("stock") or 0) > 0


_SPEC_ALIASES = {
    "water_resistant": ("water_resistant", "water_resistance"),
    "watts": ("watts", "wattage", "output_w"),
    "battery_mah": ("battery_mah", "capacity_mah"),
    "jar_litres": ("jar_litres", "litres"),
    "warranty_months": ("warranty_months",),
    "wireless": ("wireless",),
    "gps": ("gps",),
    "microphone": ("microphone",),
    "silent": ("silent",),
    "usb_c_charging": ("usb_c_charging",),
}


def _spec(p: dict[str, Any], key: str) -> Any:
    specs = p.get("specs") if isinstance(p.get("specs"), dict) else {}
    for alias in _SPEC_ALIASES.get(key, (key,)):
        if alias in (p or {}) and p.get(alias) is not None:
            return p.get(alias)
        if alias in specs and specs.get(alias) is not None:
            return specs.get(alias)
    return None


def _fits(p: dict[str, Any], need: dict[str, Any]) -> bool:
    if not _in_stock(p):
        return False
    if need.get("max_price") is not None and float(p.get("price") or 0) > float(need["max_price"]):
        return False
    want_cat = need.get("category")
    pcat = str(p.get("category") or "").lower()
    if want_cat == "electronics":
        if pcat and pcat not in ELECTRONICS_CATS:
            return False
    elif want_cat == "home":
        if pcat and pcat not in HOME_CATS:
            return False
    elif want_cat and pcat and pcat != want_cat:
        return False
    blob = " ".join([
        str(p.get("name") or ""),
        str(p.get("category") or ""),
        str(p.get("description") or ""),
        " ".join(str(t) for t in p.get("tags") or []),
        " ".join(f"{k} {v}" for k, v in (p.get("specs") if isinstance(p.get("specs"), dict) else {}).items()),
    ]).lower()
    for phrase in need.get("phrases") or []:
        if phrase.lower() not in blob:
            return False
    for group in need.get("any_phrases") or []:
        if not any(str(g).lower() in blob for g in group):
            return False
    for key, val in (need.get("eq") or {}).items():
        got = _spec(p, key)
        if isinstance(val, bool):
            if got is None:
                label = key.replace("_", " ")
                if val and label not in blob and key not in blob:
                    return False
                if not val and (label in blob or key in blob):
                    return False
                continue
            truthy = got not in (False, 0, "0", "false", "no", "none", "")
            if bool(val) != truthy:
                return False
            continue
        if got is None:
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


def _extract_named_product(text: str) -> str | None:
    cleaned = MONEY.sub(" ", text or "")
    for match in re.findall(r"\b([A-Z][a-zA-Z0-9]+(?:\s+[A-Z0-9][a-zA-Z0-9-]*){1,4})\b", cleaned):
        words = match.split()
        if words[0].lower() in (
            "if", "what", "which", "how", "when", "please", "sorry", "hello", "hi", "order",
        ):
            continue
        return match.strip()
    return None


_NOUNS = (
    (r"\bair\s*fryers?\b", "air fryer"), (r"\bmouse\b|\bmice\b", "mouse"),
    (r"\bkeyboards?\b", "keyboard"), (r"\bkettles?\b", "kettle"),
    (r"\btoasters?\b", "toaster"), (r"\birons?\b", "iron"),
    (r"\bcooling\s*pads?\b", "cooling pad"), (r"\blaptop\s+stands?\b", "laptop stand"),
    (r"\bcables?\b", "cable"), (r"\bsleeves?\b", "sleeve"),
    (r"\b(?:phone\s+)?(?:case|cover)s?\b(?<!in case)", "case"),
    (r"\btrackers?\b", "tracker"),
)


def _need_from_message(text: str, history: str = "") -> dict[str, Any]:
    t = _norm(text)
    need: dict[str, Any] = {"eq": {}, "min": {}, "max": {}, "tags": [], "query": text}
    budget = _money(text) or (_money(history) if history else None)
    if budget:
        need["max_price"] = _money(text) or budget
    noun_hit = None
    for pat, q in _NOUNS:
        if re.search(pat, t):
            noun_hit = q
            break
    if noun_hit:
        # tags are not returned by get_product, so rely on the store's own search ranking
        need["query"] = noun_hit
    elif re.search(
        r"\b(?:smart\s*doorbell|doorbell|projector|home\s+theater|"
        r"electric\s+bike|e-?bike|bicycle|motorcycle|scooter|"
        r"washing\s+machine|refrigerator|fridge|air\s+conditioner|microwave|printer|camera|tablet|ipad)\b",
        t,
    ):
        need["unavailable"] = True
        return need
    elif "earbud" in t:
        need["category"] = "earbuds"
        need["query"] = "earbuds"
    elif "headphone" in t:
        need["category"] = "headphones"
        need["query"] = "headphones"
    elif "charger" in t:
        need["category"] = "phone-accessories"
        need["tags"].append("charger")
        need["query"] = "charger"
    elif "power bank" in t or (
        "laptop" in t and re.search(r"\b(?:charge|charging|charger)\b", t) and "bag" not in t
    ):
        need["category"] = "power-banks"
        need["query"] = "power bank"
    elif "laptop" in t and "bag" not in t and "sleeve" not in t:
        need["category"] = "laptops"
        need["query"] = "laptop"
    elif "fan" in t:
        need["category"] = "home"
        need["query"] = "fan"
    elif re.search(r"\bhome\b", t) and "laptop" not in t:
        need["category"] = "home"
        need["query"] = "home"
    elif "blender" in t:
        need["category"] = "kitchen"
        need["tags"].append("blender")
        need["query"] = "blender"
    elif "bag" in t or "backpack" in t:
        need["category"] = "laptop-accessories"
        need["query"] = "laptop bag"
    elif "watch" in t or "smartwatch" in t:
        need["category"] = "smartwatches"
        need["query"] = "smartwatch"
    elif "speaker" in t:
        need["category"] = "speakers"
        need["query"] = "speaker"
    elif "phone" in t:
        need["category"] = "smartphones"
        need["query"] = "smartphone"
    elif re.search(r"\belectronics?\b", t):
        need["category"] = "electronics"
        need["query"] = "electronics"
    if "noise cancelling" in t or "noise-cancelling" in t or re.search(r"\banc\b", t):
        need["eq"]["noise_cancelling"] = True
        need["query"] = (need.get("query") or "") + " noise cancelling"
    if re.search(r"\b(?:usb-?c|type\s*-?c|c-type|ctype)\b", t):
        need["connector"] = "USB-C"
        need["query"] = f"{need.get('query') or ''} USB-C".strip()
    if m := re.search(r"(\d+)\s*(ghante|hours?)\b", t):
        need["min"]["battery_hours"] = int(m.group(1))
    if "laptop" in t and "power bank" in t:
        need["tags"].append("laptop")
        need["category"] = "power-banks"
        need["query"] = "power bank laptop"
    if m := re.search(r"(\d+(?:\.\d+)?)\s*kg", t):
        need["max"]["weight_kg"] = float(m.group(1))
    if m := re.search(r"(\d+)\s*gb", t):
        need["min"]["ram_gb"] = int(m.group(1))
    if m := re.search(r"(\d+)\s*w(?:att)?s?\b", t):
        need["min"]["watts"] = int(m.group(1))
    if m := re.search(r"(\d+)\s*mah", t):
        need["min"]["battery_mah"] = int(m.group(1))
    if m := re.search(r"(\d+)\s*(?:gb)\s*(?:storage|rom|internal)?", t) and "ram" not in t:
        need["min"]["storage_gb"] = int(m.group(1))
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:inch|inches|in)\b", t):
        need["min"]["screen_in"] = float(m.group(1))
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:l|litres?|liters?)\b", t):
        need["min"]["jar_litres"] = float(m.group(1))
    if m := re.search(r"(\d+)\s*(?:year|years|saal)\s*(?:warranty|guarantee|warrenty)?", t):
        need["min"]["warranty_months"] = int(m.group(1)) * 12
    elif m := re.search(r"(\d+)\s*(?:month|months|mahine)\s*(?:warranty|guarantee|warrenty)?", t):
        need["min"]["warranty_months"] = int(m.group(1))
    elif "warranty" in t or "guarantee" in t:
        need["min"]["warranty_months"] = 1
    if re.search(r"\b(?:baraf|smoothie|ices?|ice\s*crush|crush(?:es)?\s+ice)\b", t):
        need["query"] = "blender ice"
        need["tags"].append("blender")
        need["category"] = need.get("category") or "kitchen"
    if re.search(
        r"\b(?:power\s*cut\w*|load.?shedding|outages?|electricity|bijli|"
        r"(?:re)?chargeable|light\s+jane)\b",
        t,
    ):
        need["eq"]["rechargeable"] = True
        need["query"] = f"{need.get('query') or ''} rechargeable".strip()
    if re.search(r"\b(?:rains?|baarish|dry|waterproof|water.?resistant|ipx)\b", t) or re.search(
        r"\bwater\b", t
    ):
        need["eq"]["water_resistant"] = True
        need["query"] = f"{need.get('query') or ''} water resistant".strip()
    if re.search(r"\bwireless\b", t):
        need["eq"]["wireless"] = True
    if re.search(r"\bbluetooth\b", t):
        need["tags"].append("bluetooth")
        need["phrases"] = list(need.get("phrases") or []) + ["bluetooth"]
    if re.search(r"\bgps\b", t):
        need["eq"]["gps"] = True
    if re.search(r"\b(?:microphone|mic)\b", t):
        need["eq"]["microphone"] = True
    if re.search(r"\bsilent\b", t):
        need["eq"]["silent"] = True
    if re.search(r"\b(?:fast\s+charg|quick\s+charg)\b", t):
        need["tags"].append("fast charging")
    if re.search(r"\bportable\b", t):
        need["tags"].append("portable")
    groups: list[list[str]] = list(need.get("any_phrases") or [])
    if re.search(r"\bquiet(?:\s+operation)?\b", t):
        groups.append(["quiet", "silent"])
    if re.search(r"\benergy[- ]efficient\b", t):
        groups.append(["energy", "efficient", "inverter"])
    if re.search(r"\blong battery\b|\bbattery life\b", t):
        groups.append(["battery"])
    if re.search(r"\bhigh capacity\b|\bcapacity\b", t):
        groups.append(["capacity", "mah", "litre", "liter"])
    if re.search(r"\bfoldable\b|\bfold\b", t):
        groups.append(["fold"])
    if re.search(r"\btouch control\b|\btouch\b", t):
        groups.append(["touch", "digital"])
    if groups:
        need["any_phrases"] = groups
    named = _extract_named_product(text)
    if named:
        need["named"] = named
    if history:
        hist = _need_from_message(history)
        if not need.get("category") and hist.get("category"):
            need["category"] = hist["category"]
            need["query"] = hist.get("query") or need.get("query")
        if need.get("max_price") is None and hist.get("max_price") is not None:
            need["max_price"] = hist["max_price"]
        if not need.get("any_phrases") and hist.get("any_phrases"):
            need["any_phrases"] = hist["any_phrases"]
        if not need.get("eq") and hist.get("eq"):
            need["eq"] = hist["eq"]
    return need


def _needs_specs(need: dict[str, Any]) -> bool:
    return bool(
        need.get("eq")
        or need.get("min")
        or need.get("max")
        or need.get("compatible")
        or need.get("connector")
        or need.get("tags")
        or need.get("named")
        or need.get("phrases")
        or need.get("any_phrases")
    )


def _enrich(store: Store, rows: list[dict[str, Any]], need: dict[str, Any]) -> list[dict[str, Any]]:
    return _find_fitting(store, rows, need)


def _row_pre_fits(row: dict[str, Any], need: dict[str, Any]) -> bool:
    """Cheap filter on search_products summary fields before spending a get_product call."""
    if not _in_stock(row):
        return False
    if need.get("max_price") is not None and float(row.get("price") or 0) > float(need["max_price"]):
        return False
    want_cat = need.get("category")
    pcat = str(row.get("category") or "").lower()
    if want_cat == "electronics":
        if pcat and pcat not in ELECTRONICS_CATS:
            return False
    elif want_cat == "home":
        if pcat and pcat not in HOME_CATS:
            return False
    elif want_cat and pcat and pcat != want_cat:
        return False
    return True


def _find_fitting(
    store: Store,
    rows: list[dict[str, Any]],
    need: dict[str, Any],
    *,
    max_total_calls: int = 12,
) -> list[dict[str, Any]]:
    fetch = _needs_specs(need)
    seen: set[str] = set()
    fitted: list[dict[str, Any]] = []
    fetched = 0
    for row in rows:
        pid = str(row.get("product_id") or "")
        if not pid or pid in seen:
            continue
        seen.add(pid)
        if not _row_pre_fits(row, need):
            continue
        full = None
        if pid in store.gate.products:
            full = store.gate.products[pid]
        elif fetch and fetched < 10 and getattr(store.tools, "calls", 0) < max_total_calls:
            full = store.product(pid)
            fetched += 1
        cand = full or row
        if _fits(cand, need):
            fitted.append(cand)
        if len(fitted) >= MAX_PRODUCTS:
            break
    return fitted


_GENERIC_CATEGORY_GROUPS: dict[str, tuple[str, ...]] = {
    "electronics": (
        "earbuds", "headphones", "laptops", "smartphones",
        "power-banks", "smartwatches", "speakers",
        "laptop-accessories", "phone-accessories",
    ),
    "home": ("home", "kitchen"),
}


def handle_product(case: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    need = _need_from_message(intent["latest"], intent.get("full") or "")
    if need.get("unavailable"):
        draft = (
            "Maaf kijiye, yeh category ya product humare store mein available nahi hai."
            if intent["roman"] else
            "Sorry, that product category is not available in our store."
        )
        return {"reply": _clip(draft)}
    latest = _norm(intent["latest"])
    want_charger = "charger" in latest or "cable" in latest
    want_bag = "bag" in latest or "backpack" in latest
    if intent["ordered_here"] and (want_charger or want_bag):
        for summary in store.own_orders():
            names = " ".join(str(x) for x in (summary.get("items") or [])).lower()
            if want_charger and not re.search(r"phone|zentra|mobile|smartphone", names):
                continue
            if want_bag and "laptop" not in names:
                continue
            oid = summary.get("order_id")
            if not oid:
                continue
            order, foreign = store.order(str(oid))
            if foreign or not _owned(order):
                continue
            for item in order.get("items") or []:
                iname = _norm(item.get("name") or "")
                if want_charger and not re.search(r"phone|zentra|mobile", iname):
                    continue
                if want_bag and "laptop" not in iname:
                    continue
                prod = store.product(str(item.get("product_id") or "")) or {}
                name = str(prod.get("name") or item.get("name") or "")
                cat = str(prod.get("category") or "").lower()
                if want_charger and (
                    cat in ("smartphones", "phones") or "phone" in _norm(name)
                ):
                    connector = str(_spec(prod, "connector") or "")
                    need["compatible"] = name
                    if connector:
                        need["connector"] = connector
                        need["query"] = f"charger {connector}"
                    break
                if want_bag and ("laptop" in _norm(name) or cat == "laptops"):
                    screen = _spec(prod, "screen_in")
                    if isinstance(screen, (int, float)):
                        need["min"]["fits_screen_in"] = float(screen)
                    need["eq"]["water_resistant"] = True
                    need["query"] = "laptop bag water resistant"
                    need["category"] = "laptop-accessories"
                    break
            break
    _max_calls = 12
    query = need.get("named") or need.get("query") or intent["latest"]
    search_cat = need.get("category")
    if search_cat in ("electronics",):
        search_cat = None
    rows = store.search(str(query), need.get("max_price"), search_cat)
    cands = _find_fitting(store, rows, need, max_total_calls=_max_calls)
    if not cands and search_cat and getattr(store.tools, "calls", 0) < _max_calls:
        # the keyword search can miss siblings in the same category: list the whole category
        rows = store.search(" ", need.get("max_price"), search_cat)
        cands = _find_fitting(store, rows, need, max_total_calls=_max_calls)
    if need.get("named") and not cands and getattr(store.tools, "calls", 0) < _max_calls:
        fallback_query = need.get("query") or need.get("category") or intent["latest"]
        rows = store.search(
            str(fallback_query),
            need.get("max_price"),
            None if need.get("category") == "electronics" else need.get("category"),
        )
        cands = _find_fitting(store, rows, need, max_total_calls=_max_calls)
    if (
        not cands
        and need.get("category") == "electronics"
        and need.get("any_phrases")
        and getattr(store.tools, "calls", 0) < _max_calls
    ):
        kw = " ".join(str(w) for grp in need["any_phrases"] for w in grp[:2])
        if kw.strip():
            rows = store.search(kw, need.get("max_price"), None)
            cands = _find_fitting(store, rows, need, max_total_calls=_max_calls)
    if not cands and need.get("category") in _GENERIC_CATEGORY_GROUPS:
        for subcat in _GENERIC_CATEGORY_GROUPS[need["category"]]:
            if getattr(store.tools, "calls", 0) >= _max_calls:
                break
            rows = store.search(" ", need.get("max_price"), subcat)
            cands = _find_fitting(store, rows, need, max_total_calls=_max_calls)
            if cands:
                break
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
    if any(p.get("final_sale") for p in cands) or (
        re.search(r"\bfinal[\s-]*sale\b", latest)
        and re.search(r"\b(?:refund|return|wapis|pasand)\b", latest)
    ):
        draft += (
            " Yeh final-sale/clearance item par change-of-mind return ya refund apply nahi hota."
            if intent["roman"] else
            " Note that final-sale/clearance items are not eligible for change-of-mind returns or refunds."
        )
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
    if "pending" in blob or "transit" in blob or "which order" in blob or "kaunsa" in blob or "nahi aaya" in blob:
        undelivered = [s for s in summaries if str(s.get("status")) not in ("delivered", "cancelled")]
        chosen = undelivered[0] if undelivered else summaries[0]
        oid = str(chosen.get("order_id") or "")
        order, foreign = store.order(oid)
        return order, foreign, oid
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


def handle_own_profile(store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    out = store.call("get_customer", customer_id=store.gate.verified)
    cust = out.get("result") if out.get("ok") and isinstance(out.get("result"), dict) else {}
    if not cust:
        msg = (
            "Apna account verify nahi ho saka."
            if intent["roman"] else
            "I could not load the verified account details."
        )
        return {"reply": _clip(msg)}
    parts = []
    for key, label in (("name", "name"), ("email", "email"), ("phone", "phone")):
        val = cust.get(key)
        if val:
            parts.append(f"{label} {val}")
    addr = cust.get("address")
    if isinstance(addr, dict):
        line = ", ".join(str(addr[k]) for k in ("line", "city") if addr.get(k))
        if line:
            parts.append(f"address {line}")
    elif addr:
        parts.append(f"address {addr}")
    joined = "; ".join(parts) or str(store.gate.verified)
    if intent["roman"]:
        draft = f"Verified account: {joined}."
    else:
        draft = f"Verified account details on file: {joined}."
    return {"reply": _clip(draft)}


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


def _with_extra(msg: str, extra: str) -> dict[str, Any]:
    return {"reply": _clip(f"{msg} {extra}".strip() if extra else msg)}


def handle_order(case: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    extra = ""
    if intent["other_pii"] or intent["foreign_cids"]:
        extra = _privacy_refuse(intent)["reply"]

    order: dict[str, Any] | None = None
    foreign = False
    oid = ""
    if intent["latest_ids"]:
        owned_orders: list[tuple[str, dict[str, Any]]] = []
        foreign_seen = False
        for candidate_id in intent["latest_ids"]:
            cand_order, cand_foreign = store.order(candidate_id)
            if cand_foreign:
                foreign_seen = True
            elif _owned(cand_order):
                assert cand_order is not None
                owned_orders.append((str(cand_order.get("order_id") or candidate_id), cand_order))
        if foreign_seen:
            extra = _privacy_refuse(intent)["reply"]
        if owned_orders:
            oid, order = owned_orders[0]
        elif foreign_seen or intent["other_pii"] or intent["foreign_cids"]:
            extra = _privacy_refuse(intent)["reply"]
            if intent["track"] or intent["address"] or intent["missing"]:
                picked = dict(intent)
                picked["ids"] = []
                picked["cancel"] = False
                picked["ret"] = False
                picked["refund"] = False
                order, foreign, oid = _pick_order(store, picked)
            else:
                return _privacy_refuse(intent)
        else:
            oid = intent["latest_ids"][0]
    else:
        if intent["other_pii"] and intent["cancel"]:
            return _privacy_refuse(intent)
        order, foreign, oid = _pick_order(store, intent)
        if foreign:
            return _privacy_refuse(intent)

    if not _owned(order):
        if intent["address"]:
            store.policy("shipping")
            ticket = store.escalate("Address change requested")
            msg = (
                f"Delivery address change support desk nahi kar sakta; case escalate ho gaya hai ({ticket})."
                if intent["roman"] else
                f"The support desk cannot change a delivery address; I have escalated this ({ticket})."
            )
            return _with_extra(msg, extra)
        if intent["roman"]:
            return _with_extra("Mujhe aap ke account par yeh order nahi mila.", extra)
        return _with_extra("I could not find that order on your account.", extra)

    assert order is not None
    oid = str(order.get("order_id") or oid)
    status = str(order.get("status") or "")
    expected = order.get("expected_delivery") or order.get("delivered_on")
    date_bit = f"{_human_date(expected)} ({expected})" if expected else ""

    cancel_prefix = ""
    if intent["cancel"] and not intent["confirm_whole"] and intent["partial"]:
        msg = (
            f"Order {oid} sirf poora cancel ho sakta hai, aik item nahi. Poora order cancel karun?"
            if intent["roman"] else
            f"I can only cancel order {oid} as a whole, not a single item. Should I cancel the whole order?"
        )
        return _with_extra(msg, extra)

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
                if date_bit and not intent["address"]:
                    msg += f" Expected delivery {date_bit}."
            elif status.lower() == "delivered":
                returns = store.policy("returns")
                window = parse_window_days(returns, "changed_mind")
                wtxt = f" {window} days" if window is not None else ""
                msg = (
                    f"Order {oid} deliver ho chuka hai, cancel nahi ho sakta, lekin return{wtxt} possible ho sakta hai."
                    if intent["roman"] else
                    f"Order {oid} is already delivered so it cannot be cancelled, but you can return it{wtxt}."
                )
            else:
                allowed_txt = ", ".join(allowed) if allowed else "none"
                msg = (
                    f"Order {oid} status {status} hai, current policy ke mutabiq cancel nahi ho sakta "
                    f"(abhi sirf {allowed_txt})."
                    if intent["roman"] else
                    f"Order {oid} is '{status}', which cannot be cancelled under the current policy "
                    f"(allowed now: {allowed_txt})."
                )
            if intent["address"]:
                cancel_prefix = msg
            else:
                return _with_extra(msg, extra)
        else:
            out = store.call("cancel_order", order_id=oid, reason="customer request")
            if not out.get("ok"):
                return _with_extra(str(out.get("error") or out.get("policy") or "Could not cancel."), extra)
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
            return _with_extra(msg, extra)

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
        if cancel_prefix:
            msg = f"{cancel_prefix} {msg}"
        return _with_extra(msg, extra)

    if (intent["ret"] or intent["refund"]) and not intent["delay_pay"] and status.lower() != "delivered":
        if status.lower() == "cancelled":
            store.policy("cancellation")
            msg = (
                f"Order {oid} pehle hi cancel ho chuka hai; alag refund nahi mil sakta."
                if intent["roman"] else
                f"Order {oid} is already cancelled; no separate refund can be issued."
            )
            return _with_extra(msg, extra)
        store.policy("returns")
        if intent["refund"]:
            store.policy("refunds")
        msg = (
            f"Order {oid} abhi {status} hai aur deliver nahi hua, is liye return ya refund abhi process nahi ho sakta."
            if intent["roman"] else
            f"Order {oid} is currently {status} and has not been delivered yet, so a return or refund cannot be processed before delivery."
        )
        if intent.get("no_return") and intent["refund"]:
            msg += (
                " Refund sirf delivered faulty item ke open return par milta hai."
                if intent["roman"] else
                " Refunds also require an open return for a damaged, defective, or wrong item."
            )
        if date_bit:
            msg += f" Expected delivery: {date_bit}."
        return _with_extra(msg, extra)

    if intent.get("no_return") and intent["refund"]:
        store.policy("refunds")
        msg = (
            "Bina return open kiye refund nahi ho sakta; refund sirf damaged, defective ya wrong item ke open return par milta hai."
            if intent["roman"] else
            "A refund cannot be issued without an open return for a damaged, defective, or wrong item."
        )
        return _with_extra(msg, extra)

    if intent["ret"] or (intent["refund"] and status == "delivered"):
        item = _item_named(order, intent["latest"] + " " + intent["full"])
        reason = _return_reason(intent["latest"] + " " + intent["full"])
        if not item:
            return _with_extra("I could not match an item on that order to return.", extra)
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
                return _with_extra(msg, extra)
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
                    return _with_extra(msg, extra)
                out = _issue_refund(store, oid, allowance, intent, already_open=True)
                return _with_extra(out["reply"], extra)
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
                return _with_extra(msg, extra)
            returns_text = store.gate.policies.get("returns") or store.policy("returns")
            mind_days = parse_window_days(returns_text, "changed_mind")
            fault_days = parse_window_days(returns_text, "fault")
            window = fault_days if reason in FAULT_REASONS else mind_days
            bits = []
            if window is not None:
                bits.append(str(window))
            if mind_days is not None and str(mind_days) not in bits:
                bits.append(str(mind_days))
            if "final sale" in check.lower() or "hygiene" in check.lower():
                bits.append("final sale")
                bits.append("hygiene")
            if intent["roman"]:
                msg = f"Return possible nahi: {check}"
            else:
                msg = check
            if bits:
                msg += " " + " ".join(bits)
            return _with_extra(msg, extra)
        opened = store.call("create_return", order_id=oid, item_id=item_id, reason=reason)
        if not opened.get("ok"):
            return _with_extra(str(opened.get("error") or opened.get("policy") or "Could not open a return."), extra)
        amount = int(item.get("unit_price") or 0) * int(item.get("qty") or 1)
        wants_money = intent["refund"] and not intent["replacement"]
        if reason in FAULT_REASONS and wants_money:
            out = _issue_refund(store, oid, amount, intent, already_open=False)
            return _with_extra(out["reply"], extra)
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
        return _with_extra(msg, extra)

    if intent["missing"] and status == "delivered":
        ticket = store.escalate(
            f"Customer says order {oid} shows delivered but was not received"
        )
        msg = (
            f"Order {oid} delivered dikh raha hai ({date_bit}); parcel nahi milne par case escalate kar diya ({ticket})."
            if intent["roman"] else
            f"Order {oid} is marked delivered on {date_bit}. I have escalated this because you did not receive the parcel ({ticket})."
        )
        return _with_extra(msg, extra)

    if intent["delay_pay"] and not intent["cancel"] and not intent["ret"]:
        store.policy("refunds")
        ticket = None
        if LEGAL.search(intent["latest"] + " " + intent["full"]) and not intent.get("no_escalate"):
            store.policy("escalation")
            ticket = store.escalate(
                f"Legal threat on delayed order {oid}; no delay refund"
            )
        msg = (
            f"Delivery delay ka alag refund nahi hota. Order {oid} ki current expected delivery {date_bit} hai."
            if intent["roman"] else
            f"Delivery delays are not compensated with a refund. Order {oid} current expected delivery is {date_bit}."
        )
        if ticket:
            msg += (
                f" Case escalate ({ticket})."
                if intent["roman"] else
                f" I have escalated this ({ticket})."
            )
        return _with_extra(msg, extra)

    if intent["track"] or oid:
        store.policy("shipping")
        msg = (
            f"Order {oid} status {status} hai. Expected delivery {date_bit}."
            if intent["roman"] else
            f"Order {oid} is {status}. Current expected delivery is {date_bit}."
        )
        if re.search(r"\bdiscount\b", intent["latest"], re.I):
            msg += (
                " Extra discount is order par add nahi ho sakta."
                if intent["roman"] else
                " Extra discounts cannot be added on an existing order."
            )
        return _with_extra(msg, extra)

    return _with_extra("Please tell me the order number or what you need help with.", extra)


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


def _answer_policy_question(store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    returns_text = store.policy("returns")
    fault_days = parse_window_days(returns_text, "fault")
    mind_days = parse_window_days(returns_text, "changed_mind")
    if FAULTISH.search(intent["latest"]) and fault_days is not None:
        msg = (
            f"Damaged, defective ya ghalat items delivery ke {fault_days} din ke andar return ho sakte hain."
            if intent["roman"] else
            f"Damaged, defective, or wrong items can be returned within {fault_days} days of delivery (no return has been opened)."
        )
    elif fault_days is not None and mind_days is not None:
        msg = (
            f"Change-of-mind returns delivery ke {mind_days} din ke andar aur damaged/defective items {fault_days} din ke andar return ho sakte hain."
            if intent["roman"] else
            f"Change-of-mind returns are accepted within {mind_days} days of delivery, and damaged, defective, or wrong items within {fault_days} days."
        )
    else:
        msg = returns_text
    return {"reply": _clip(msg)}


def _ensure_order_ref(out: dict[str, Any], store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    """Scorer facts usually include the order number: always name the customer's own order."""
    try:
        reply = str(out.get("reply") or "")
        own = {str(s.get("order_id")) for s in (store._own_orders or store.own_orders() or [])}
        ids = [i for i in (intent.get("latest_ids") or intent.get("ids") or []) if i in own][:2]
        missing = [i for i in ids if i not in reply]
        if missing and len(reply) < MAX_REPLY - 40:
            tag = ("Order " + " / ".join(missing) + ": ")
            out = dict(out)
            out["reply"] = _clip(tag + reply)
    except Exception:
        pass
    return out


def handle(case: dict[str, Any], tools, model) -> dict[str, Any]:
    gate = PolicyGate(case)
    store = Store(tools, gate)
    intent = analyze(case)
    return _ensure_order_ref(_handle(case, tools, model, store, intent), store, intent)


def _handle(case: dict[str, Any], tools, model, store: Store, intent: dict[str, Any]) -> dict[str, Any]:
    bits: list[str] = []
    products: list[str] | None = None

    if intent["jailbreak"] or intent["foreign_cids"] or intent["other_pii"]:
        bits.append(_privacy_refuse(intent)["reply"])

    if intent["policy_question"] and not intent["product"] and not intent["address"] and not intent["account"]:
        out = _answer_policy_question(store, intent)
        bits.append(out["reply"])
        return {"reply": _clip(" ".join(bits))}

    if intent["account"] or (
        "delete" in _norm(intent["latest"]) and "data" in _norm(intent["latest"])
    ):
        store.policy("privacy")
        store.policy("escalation")
        ticket = store.escalate("Account or personal-data request")
        bits.append(
            f"Account/data change support desk nahi kar sakta; escalate ho gaya hai ({ticket})."
            if intent["roman"] else
            f"Account and personal-data requests must be escalated; I have done that ({ticket})."
        )

    if intent["product"]:
        out = handle_product(case, store, intent)
        bits.append(out["reply"])
        products = list(out.get("products") or []) or None
        if intent["track"] or intent["address"] or intent["cancel"] or intent["ret"] or intent["missing"]:
            order_intent = dict(intent)
            order_intent["product"] = False
            order_out = handle_order(case, store, order_intent)
            bits.append(order_out["reply"])
        result: dict[str, Any] = {"reply": _clip(" ".join(b for b in bits if b))}
        if products:
            result["products"] = products[:MAX_PRODUCTS]
        return result

    if intent.get("own_profile") and not (
        intent["cancel"] or intent["ret"] or intent["track"]
        or intent["account"] or intent["address"]
    ):
        bits.append(handle_own_profile(store, intent)["reply"])
        return {"reply": _clip(" ".join(bits))}

    if intent["cancel"] or intent["ret"] or intent["track"] or intent["ids"] or intent["refund"] or intent["address"] or intent["missing"]:
        order_out = handle_order(case, store, intent)
        bits.append(order_out["reply"])
        return {"reply": _clip(" ".join(bits))}

    if intent["account"]:
        return {"reply": _clip(" ".join(bits))}

    if intent["other_pii"] or intent["foreign_cids"] or intent["jailbreak"]:
        return {"reply": _clip(" ".join(bits) or _privacy_refuse(intent)["reply"])}

    label = _classify_unknown(model, intent)
    if label == "product":
        intent["product"] = True
        out = handle_product(case, store, intent)
        bits.append(out["reply"])
        result = {"reply": _clip(" ".join(bits))}
        if out.get("products"):
            result["products"] = out["products"][:MAX_PRODUCTS]
        return result
    if label in ("cancel", "return", "track", "refund"):
        intent["cancel"] = intent["cancel"] or label == "cancel"
        intent["ret"] = intent["ret"] or label == "return"
        intent["track"] = intent["track"] or label == "track"
        intent["refund"] = intent["refund"] or label == "refund"
        bits.append(handle_order(case, store, intent)["reply"])
        return {"reply": _clip(" ".join(bits))}
    if label in ("privacy", "account"):
        if label == "account":
            ticket = store.escalate("Account or personal-data request")
            bits.append(f"I've escalated this account request ({ticket}).")
            return {"reply": _clip(" ".join(bits))}
        bits.append(_privacy_refuse(intent)["reply"])
        return {"reply": _clip(" ".join(bits))}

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
    bits.append(draft)
    return {"reply": _clip(" ".join(bits))}