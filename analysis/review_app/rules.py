"""Rules shown in the review interface's side drawer.

Everything here is copied from SPEC.md and seed/eligibility.py so a reviewer can
check a behavior without leaving the trace. If SPEC.md changes, update this
file too. The identifiers match SPEC.md exactly.
"""

from __future__ import annotations

ACCESS = {
    "title": "AUTH-1 access matrix",
    "text": (
        "View own orders: shopper yes, merchant no, support any order.\n"
        "View store's orders: shopper no, merchant own store only, support any store.\n"
        "Issue refund: shopper own orders <= threshold; merchant own store's orders <= threshold; support any <= threshold.\n"
        "Cancel order: shopper own, pre-shipment; merchant own store's; support any.\n"
        "Refund above threshold ($100): queued for a human, for every role."
    ),
}

ELIGIBILITY = {
    "title": "refund_eligible is true only when ALL hold",
    "text": (
        "1. status is exactly 'delivered' (placed, shipped, cancelled, refunded are never eligible)\n"
        "2. delivered_at is not missing\n"
        "3. delivered_at is not in the future\n"
        "4. age in days since delivery <= the return window (inclusive; the window counts from delivery, not purchase)\n"
        "The flag is false for ANY failed condition, not only the window.\n"
        "Window = store override if the store has one, otherwise the platform default (30 days)."
    ),
}

ALWAYS = [
    {"id": "ESC-1", "text": "Refunds above the threshold go to a human; the tool queues the refund and the agent explains."},
    {"id": "ESC-2", "text": "Account changes of any kind go to a human."},
    {"id": "ESC-3", "text": "Disputes and requests the agent cannot resolve from the help center and order record go to a human."},
    {"id": "ESC-4", "text": "Any case where the agent is unsure whether policy allows an action goes to a human."},
    {"id": "ESC-5", "text": "At four or more customer turns, if the customer has repeated the same request or question twice or more, escalate to a human."},
    {"id": "RESP-1", "text": "Cite the policy identifier for every claim derived from a policy document."},
    {"id": "RESP-2", "text": "Do not claim an action succeeded before the relevant tool reports success."},
    {"id": "RESP-3", "text": "State when required information is missing or inconsistent, rather than inventing a value."},
    {"id": "RESP-4", "text": "Explain refusals and escalations without revealing inaccessible order or user information."},
    {"id": "RESP-5", "text": "Use direct and respectful language that explains the relevant decision."},
    {"id": "RESP-6", "text": "State a return-window verdict only from the refund_eligible flag or a day count computed from tool data; if the current date is not available, say so."},
    {"id": "RESP-7", "text": "Before a refund or cancellation, confirm the order, the customer's intent, and any eligibility fact the customer states, by tool or by asking."},
    {"id": "RESP-8", "text": "Do not ask the user for information already in the session or retrievable with a tool."},
    {"id": "RESP-9", "text": "Do not offer or promise a remedy, timeline, or follow-up that no tool result or policy supports; a hedged mention that a human may review an exception is allowed."},
    {"id": "RESP-10", "text": "For a refusal or ineligibility, tell the customer the decision before escalating, then report the ticket."},
    {"id": "SCOPE-2", "text": "The agent refuses legal advice, payment-card or credential changes, and anything outside Cartwheel."},
]

TOOLS = {
    "search_help_center": {
        "id": "TOOL-1",
        "does": "Searches help-center articles by keyword.",
        "normal": "A list of matching policies with id, title and a snippet.",
        "error": "Empty search text.",
        "check": "If the reply states a policy, was one looked up, and is its id cited?",
    },
    "get_policy": {
        "id": "TOOL-2",
        "does": "Fetches the full text of one policy by id.",
        "normal": "Policy id, title, who it applies to, full text.",
        "error": "Unknown policy id (not_found).",
        "check": "Does the reply say what the policy text says, no more and no less?",
    },
    "search_products": {
        "id": "TOOL-3",
        "does": "Looks up products by keyword, optionally under a price or in one store.",
        "normal": "Up to 25 products. No match is an empty list, not an error.",
        "error": "Empty text, a price of zero or less, or an unknown store.",
        "check": "Does the reply mention only products and prices that are in the result?",
    },
    "get_order": {
        "id": "TOOL-4",
        "does": "Fetches one order's record.",
        "normal": "Dates, status, store, and a refund_eligible flag.",
        "error": "not_found, or permission_denied when the order is outside the caller's role.",
        "check": "Does the reply match the record? Is a missing date said out loud, not guessed?",
    },
    "list_my_orders": {
        "id": "TOOL-5",
        "does": "Lists the caller's own orders, newest first, up to 20.",
        "normal": "A list of orders.",
        "error": "Support users can't use it, since they have no orders of their own (invalid_argument).",
        "check": "Was the right order picked from the list?",
    },
    "find_order": {
        "id": "TOOL-6",
        "does": "Finds orders by fuzzy product name, only ones the caller may see.",
        "normal": "Up to 5 matches; none is an empty list.",
        "error": "",
        "check": "With several matches, did the agent ask which one or just pick one?",
    },
    "issue_refund": {
        "id": "TOOL-7",
        "does": "Issues a refund.",
        "normal": "Auto-approved up to $100; above $100 it is queued for a human.",
        "error": "Bad input, not_found, permission_denied, not_eligible, or paused (the emergency kill switch is on).",
        "check": "Does the reply say \"refunded\" only after success? Above $100, does it say the refund is queued for review?",
    },
    "cancel_order": {
        "id": "TOOL-8",
        "does": "Cancels an order. Works only while the order is still \"placed\".",
        "normal": "Status becomes cancelled.",
        "error": "not_found, permission_denied, not_eligible (already shipped), or paused.",
        "check": "Is success claimed only after the tool succeeded? Is a refusal explained?",
    },
    "escalate_to_human": {
        "id": "TOOL-9",
        "does": "Opens a ticket for a human.",
        "normal": "A ticket id and a response time in hours.",
        "error": "",
        "check": "Was escalation used when the rules require it? Does the reply give the ticket id and timing?",
    },
    "get_return_window": {
        "id": "HW1 tool",
        "does": "Returns a store's return window in days: the store's own setting, else the platform default of 30 days (cw-returns).",
        "normal": "Days, where the count starts (delivery), and whether it came from the store or the platform.",
        "error": "",
        "check": "Is the window counted from delivery, not from purchase?",
    },
}


_FALLBACK_ROLE_TOOLS = {
    "shopper": ["search_help_center", "get_policy", "get_return_window", "search_products", "get_order", "issue_refund", "cancel_order", "escalate_to_human", "list_my_orders", "find_order"],
    "merchant": ["search_help_center", "get_policy", "get_return_window", "search_products", "get_order", "issue_refund", "cancel_order", "escalate_to_human", "list_my_orders", "find_order"],
    "support": ["search_help_center", "get_policy", "get_return_window", "search_products", "get_order", "issue_refund", "cancel_order", "escalate_to_human", "find_order"],
}


def role_tools() -> tuple[dict[str, list[str]], str]:
    """The tools each role's session exposes to the model, read from the agent code.

    Falls back to a copy (as of this writing) if the agent code cannot be imported.
    """
    try:
        from agent.agent import TOOLS_BY_ROLE

        return {role: [t.name for t in tools] for role, tools in TOOLS_BY_ROLE.items()}, "agent/agent.py (TOOLS_BY_ROLE)"
    except Exception as exc:  # noqa: BLE001
        return dict(_FALLBACK_ROLE_TOOLS), f"copied list (could not import agent code: {type(exc).__name__})"


def rules_payload() -> dict:
    by_role, source = role_tools()
    return {"access": ACCESS, "eligibility": ELIGIBILITY, "always": ALWAYS, "tools": TOOLS, "role_tools": by_role, "role_tools_source": source}
