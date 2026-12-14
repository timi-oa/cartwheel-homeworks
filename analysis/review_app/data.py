"""Load Cartwheel traces from Langfuse and group them into conversations.

Cartwheel records one Langfuse trace per user turn, so a multi-turn
conversation spans several traces that share ``cartwheel.session_id`` in
``metadata.attributes``. This module fetches the traces (live Langfuse by
default, the committed export as an offline fallback), keeps the final-run
``sup-*`` scenarios, and builds one record per session with every turn, tool
call, and tool result in order. Each message remembers the trace it came from,
so the interface can link each turn back to Langfuse.

Standard library only, apart from the course's own ``normalization._data``.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
EXPORT_PATH = REPO / "traces" / "support_traces.json"
CACHE_PATH = Path(__file__).resolve().parent / ".cache" / "traces.json"
SCENARIOS_PATH = REPO / "scenarios" / "support_scenarios.jsonl"
SCENARIO_PREFIX = "sup-"


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _json(value: Any) -> Any:
    """Parse a JSON string if needed; return other values unchanged."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _attrs(raw: dict[str, Any]) -> dict[str, Any]:
    """Return ``metadata.attributes`` merged with top-level metadata keys."""
    meta = _json(raw.get("metadata"))
    if not isinstance(meta, dict):
        return {}
    attrs = _json(meta.get("attributes"))
    merged = dict(attrs) if isinstance(attrs, dict) else {}
    merged.update({k: v for k, v in meta.items() if k != "attributes"})
    return merged


def scenario_of(raw: dict[str, Any]) -> str | None:
    a = _attrs(raw)
    return raw.get("cartwheel_scenario_id") or a.get("cartwheel.scenario_id")


def session_of(raw: dict[str, Any]) -> str | None:
    return _attrs(raw).get("cartwheel.session_id")


def _message_text(messages: Any, role: str, last: bool = False) -> str:
    """Text of the first (or last) message with ``role`` in a parts-style list."""
    messages = _json(messages)
    if isinstance(messages, str):
        return messages
    if not isinstance(messages, list):
        return ""
    texts = []
    for m in messages:
        if not isinstance(m, dict) or m.get("role") != role:
            continue
        parts = m.get("parts")
        if isinstance(parts, list):
            text = "\n".join(
                str(p.get("content", "")) for p in parts if isinstance(p, dict)
            )
        else:
            text = str(m.get("content", ""))
        texts.append(text)
    if not texts:
        return ""
    return texts[-1] if last else texts[0]


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------


def _live_get(host: str, auth: str, path: str) -> Any:
    req = urllib.request.Request(host + path, headers={"Authorization": "Basic " + auth})
    return json.load(urllib.request.urlopen(req, timeout=90))


def fetch_live() -> list[dict[str, Any]]:
    """Fetch every full trace from the live Langfuse project (REST API)."""
    import os

    from observability.instrument import load_env

    load_env()
    host = os.environ.get("LANGFUSE_HOST", "").rstrip("/")
    pub = os.environ.get("LANGFUSE_PUBLIC_KEY")
    sec = os.environ.get("LANGFUSE_SECRET_KEY")
    if not (host and pub and sec):
        raise RuntimeError("LANGFUSE_HOST / LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY not set")
    auth = base64.b64encode(f"{pub}:{sec}".encode()).decode()

    ids: list[str] = []
    page = 1
    while True:
        q = urllib.parse.urlencode({"limit": 100, "page": page})
        batch = _live_get(host, auth, "/api/public/traces?" + q)["data"]
        ids += [t["id"] for t in batch]
        if len(batch) < 100:
            break
        page += 1

    def one(tid: str) -> dict[str, Any]:
        return _live_get(host, auth, "/api/public/traces/" + tid)

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, ids))


def load_raw_traces(source: str = "live", refresh: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return ``(raw_traces, info)``; ``info`` records where the data came from.

    ``source='live'`` reads Langfuse (cached on disk after the first fetch;
    ``refresh=True`` refetches). If Langfuse is unreachable the committed
    export is used and the reason is recorded in ``info['fallback_reason']``.
    """
    info: dict[str, Any] = {"requested": source}
    if source == "export":
        return json.loads(EXPORT_PATH.read_text())["traces"], {**info, "used": "export"}
    if CACHE_PATH.exists() and not refresh:
        return json.loads(CACHE_PATH.read_text()), {**info, "used": "live (cached)"}
    try:
        raws = fetch_live()
    except Exception as exc:  # noqa: BLE001 - any network or config failure
        info["fallback_reason"] = f"{type(exc).__name__}: {exc}"
        return json.loads(EXPORT_PATH.read_text())["traces"], {**info, "used": "export"}
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(raws))
    return raws, {**info, "used": "live"}


# ---------------------------------------------------------------------------
# building conversations
# ---------------------------------------------------------------------------


def summarize_result(name: str, content: Any) -> str:
    """One line describing a tool result, for the collapsed view."""
    if not isinstance(content, dict):
        return str(content)[:100]
    if content.get("ok") is False:
        return f"ERROR {content.get('error')}: {content.get('reason', '')}"[:140]
    if name == "get_order" and isinstance(content.get("order"), dict):
        o = content["order"]
        bits = [f"status {o.get('status')}", f"refund_eligible {o.get('refund_eligible')}"]
        if o.get("delivered_at"):
            bits.append(f"delivered {o['delivered_at']}")
        elif o.get("status") == "delivered":
            bits.append("delivered_at MISSING")
        if o.get("total_usd") is not None:
            bits.append(f"${o['total_usd']}")
        return " · ".join(bits)
    if name == "get_return_window":
        return f"{content.get('return_window_days')} days from {content.get('counts_from')} ({content.get('source')}, {content.get('policy_id')})"
    if name == "issue_refund":
        return f"refund {content.get('status')} · ${content.get('amount_usd')}"
    if name == "cancel_order":
        return f"order {content.get('order_id')} {content.get('status')}"
    if name == "escalate_to_human":
        return f"ticket #{content.get('ticket_id')} · SLA {content.get('sla_hours')}h"
    if name in ("find_order", "list_my_orders"):
        return f"{len(content.get('orders', []))} order(s)"
    if name == "search_products":
        return f"{content.get('count', len(content.get('products', [])))} product(s)"
    if name == "search_help_center":
        return f"{len(content.get('results', []))} result(s)"
    if name == "get_policy":
        return f"policy {content.get('policy_id')}: {content.get('title')}"
    return json.dumps(content)[:100]


def _system_prompt(raw: dict[str, Any]) -> str:
    for o in sorted(raw.get("observations", []), key=lambda o: o.get("startTime", "")):
        if o.get("type") == "GENERATION":
            text = _message_text(o.get("input"), "system")
            if text:
                return text
    return ""


def _turn_messages(raw: dict[str, Any], turn: int) -> list[dict[str, Any]]:
    msgs: list[dict[str, Any]] = []
    tid = raw["id"]
    user = _message_text(raw.get("input"), "user", last=True)
    msgs.append({"role": "user", "text": user, "turn": turn, "trace_id": tid})
    for o in sorted(raw.get("observations", []), key=lambda o: o.get("startTime", "")):
        if o.get("type") != "TOOL":
            continue
        args = _json(o.get("input"))
        result = _json(o.get("output"))
        msgs.append({"role": "tool_call", "name": o.get("name"), "arguments": args, "turn": turn, "trace_id": tid})
        msgs.append(
            {
                "role": "tool_result",
                "name": o.get("name"),
                "content": result,
                "summary": summarize_result(o.get("name") or "", result),
                "turn": turn,
                "trace_id": tid,
            }
        )
    reply = _message_text(raw.get("output"), "assistant", last=True)
    msgs.append({"role": "assistant", "text": reply, "turn": turn, "trace_id": tid})
    return msgs


def build_conversations(raws: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Group final-run traces by session; return ``{conversation_id: record}``.

    The conversation id is the id of its first trace, which is also the trace
    that receives the conversation's Langfuse scores.
    """
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for raw in raws:
        sid = scenario_of(raw)
        if not sid or not sid.startswith(SCENARIO_PREFIX):
            continue
        groups[session_of(raw) or sid].append(raw)

    out: dict[str, dict[str, Any]] = {}
    for session, traces in groups.items():
        traces.sort(key=lambda r: r.get("timestamp", ""))
        first = traces[0]
        prompt = _system_prompt(first)
        role = re.search(r"User role:\s*(\w+)", prompt)
        uid = re.search(r"User id:\s*(\w+)", prompt)
        store = re.search(r"Store id:\s*(\w+)", prompt)
        attrs = _attrs(first)
        messages: list[dict[str, Any]] = []
        turns = []
        for i, raw in enumerate(traces):
            messages += _turn_messages(raw, i)
            turns.append(
                {
                    "turn": i,
                    "trace_id": raw["id"],
                    "timestamp": raw.get("timestamp"),
                    "latency": raw.get("latency"),
                    "path": raw.get("htmlPath") or f"/project/{raw.get('projectId', 'cartwheel-dev')}/traces/{raw['id']}",
                }
            )
        for idx, m in enumerate(messages):
            m["idx"] = idx
        models = sorted(
            {o.get("model") for r in traces for o in r.get("observations", []) if o.get("model")}
        )
        out[first["id"]] = {
            "id": first["id"],
            "scenario_id": scenario_of(first),
            "session_id": session,
            "role": (role.group(1) if role else attrs.get("cartwheel.user_role")),
            "user_id": (uid.group(1) if uid else attrs.get("cartwheel.user_id")),
            "store_id": (store.group(1) if store else None),
            "system_prompt": prompt,
            "models": models,
            "turns": turns,
            "trace_ids": [t["trace_id"] for t in turns],
            "messages": messages,
            "tools": sorted({m["name"] for m in messages if m["role"] == "tool_call"}),
        }
    return out


def conversation_summary(conv: dict[str, Any]) -> dict[str, Any]:
    first_user = next((m["text"] for m in conv["messages"] if m["role"] == "user"), "")
    return {
        "id": conv["id"],
        "scenario_id": conv["scenario_id"],
        "session_id": conv["session_id"],
        "role": conv["role"],
        "user_id": conv["user_id"],
        "n_turns": len(conv["turns"]),
        "tools": conv["tools"],
        "preview": first_user[:140],
    }


def load_scenario_keys() -> dict[str, dict[str, Any]]:
    """Scenario answer keys, served only when the reviewer asks to reveal them."""
    keys: dict[str, dict[str, Any]] = {}
    if SCENARIOS_PATH.exists():
        for line in SCENARIOS_PATH.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                t = rec.get("tuple", {})
                keys[rec["id"]] = {
                    "scenario_group": rec.get("scenario_group"),
                    "intent": t.get("intent"),
                    "difficulty": t.get("difficulty"),
                    "data_quality_case_id": rec.get("data_quality_case_id"),
                    "expected": rec.get("expected"),
                }
    return keys
