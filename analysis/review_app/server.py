"""Review server for the Cartwheel error-analysis interface (Homework 4).

A standard-library HTTP server. It loads the final-run traces from Langfuse,
groups them into conversations by ``cartwheel.session_id``, and serves a
single-file UI plus a small JSON API. Human work is saved to ``analysis/state/``
and accepted binary labels are also written to Langfuse as scores.

Run from the repository root:

    uv run python -m analysis.review_app.server               # live Langfuse
    uv run python -m analysis.review_app.server --source export   # offline

API
    GET  /                         the review interface
    GET  /api/info                 data source, counts, Langfuse base URL
    GET  /api/conversations        one summary per conversation
    GET  /api/conversation/<id>    the full conversation (turns, tools, results)
    GET  /api/rules                SPEC rules shown in the side drawer
    GET  /api/key/<scenario_id>    scenario answer key (shown only on request)
    GET/POST /api/annotations      open-code notes            -> state/annotations.json
    GET/POST /api/manifest         sample batches             -> state/sample_manifest.json
    GET/POST /api/patterns         the taxonomy               -> state/patterns.json
    GET/POST /api/suggestions      AI suggestions + decisions -> state/suggestions.json
    GET/POST /api/labels           present/absent labels      -> state/labels/<mode>.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from analysis.review_app import data, rules

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("REVIEW_STATE_DIR") or HERE.parent / "state")
LABELS = STATE / "labels"

JSON_FILES: dict[str, tuple[Path, Any]] = {
    "/api/annotations": (STATE / "annotations.json", {"annotations": []}),
    "/api/manifest": (STATE / "sample_manifest.json", {"conversations": []}),
    "/api/patterns": (STATE / "patterns.json", {"modes": []}),
    "/api/suggestions": (STATE / "suggestions.json", []),
}

BACKUPS = HERE / ".cache" / "backups"  # git-ignored; one copy per save of a state file
MAX_DROPPED_NOTES = 3  # a save that removes more existing notes than this is refused

MODE_NAME = re.compile(r"^[a-z][a-z0-9_]{2,60}$")


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False))
    tmp.replace(path)


def backup_before_write(path: Path) -> None:
    """Keep a timestamped copy of a state file before it is overwritten."""
    if not path.exists():
        return
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    (BACKUPS / f"{path.stem}.{stamp}{path.suffix}").write_bytes(path.read_bytes())
    for old in sorted(BACKUPS.glob(f"{path.stem}.*{path.suffix}"))[:-200]:  # keep the newest 200
        old.unlink()


def dropped_annotation_ids(body: Any) -> list[str]:
    """Ids in the saved notes file that the incoming list would remove."""
    current = read_json(JSON_FILES["/api/annotations"][0], {"annotations": []}).get("annotations", [])
    incoming = body.get("annotations", []) if isinstance(body, dict) else []
    keep = {a.get("id") for a in incoming if isinstance(a, dict)}
    return [a["id"] for a in current if isinstance(a, dict) and a.get("id") not in keep]


def mode_names() -> list[str]:
    modes = read_json(JSON_FILES["/api/patterns"][0], {"modes": []}).get("modes", [])
    return [m["name"] for m in modes if isinstance(m, dict) and m.get("name")]


def read_labels(mode: str) -> list[dict[str, Any]]:
    path = LABELS / f"{mode}.jsonl"
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def write_labels(mode: str, records: list[dict[str, Any]]) -> None:
    LABELS.mkdir(parents=True, exist_ok=True)
    path = LABELS / f"{mode}.jsonl"
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    tmp.replace(path)


class App:
    """Holds the loaded conversations for the life of the server."""

    def __init__(self, source: str, refresh: bool) -> None:
        raws, self.info = data.load_raw_traces(source, refresh)
        self.convs = data.build_conversations(raws)
        self.keys = data.load_scenario_keys()
        self.summaries = sorted(
            (data.conversation_summary(c) for c in self.convs.values()),
            key=lambda s: s["scenario_id"],
        )
        self.info.update(
            {
                "conversations": len(self.convs),
                "traces": sum(len(c["turns"]) for c in self.convs.values()),
                "langfuse_base": os.environ.get("LANGFUSE_HOST", "http://localhost:3000").rstrip("/"),
            }
        )

    # -- Langfuse scores ---------------------------------------------------
    # The course helper (langfuse_io.write_label_score) queues the score in the
    # background and never reports a failure, so it cannot confirm a write. These
    # calls use the REST API directly, so a failure is reported to the reviewer.
    # One stable score id per conversation and mode means flipping Fail/Pass
    # updates the same score instead of creating a second one.

    @staticmethod
    def score_id(conv_id: str, mode: str) -> str:
        return f"{conv_id}-{mode}"

    def _rest(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        import base64
        import urllib.request

        host = os.environ.get("LANGFUSE_HOST", "").rstrip("/")
        pub, sec = os.environ.get("LANGFUSE_PUBLIC_KEY"), os.environ.get("LANGFUSE_SECRET_KEY")
        if not (host and pub and sec):
            raise RuntimeError("Langfuse is not configured (LANGFUSE_* variables)")
        auth = base64.b64encode(f"{pub}:{sec}".encode()).decode()
        headers = {"Authorization": "Basic " + auth, "Content-Type": "application/json"}
        req = urllib.request.Request(host + path, method=method, headers=headers, data=json.dumps(body).encode() if body is not None else None)
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
        return json.loads(raw) if raw else {}

    def write_score(self, conv_id: str, mode: str, label: int, comment: str | None) -> tuple[bool, str | None]:
        """Write a label to Langfuse as a score on the conversation's first trace."""
        try:
            self._rest("POST", "/api/public/scores", {"id": self.score_id(conv_id, mode), "traceId": conv_id, "name": mode, "value": int(label), "dataType": "NUMERIC", "comment": comment})
        except Exception as exc:  # noqa: BLE001
            return False, f"{type(exc).__name__}: {exc}"
        return True, None

    def delete_score(self, conv_id: str, mode: str) -> tuple[bool, str | None]:
        try:
            self._rest("DELETE", "/api/public/scores/" + self.score_id(conv_id, mode))
        except Exception as exc:  # noqa: BLE001
            if "404" in str(exc):
                return True, None
            return False, f"{type(exc).__name__}: {exc}"
        return True, None


APP: App


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:  # quiet
        return

    def _send(self, body: bytes, ctype: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: Any, status: int = 200) -> None:
        self._send(json.dumps(obj).encode(), "application/json", status)

    def _body(self) -> Any:
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return None
        try:
            return json.loads(self.rfile.read(n))
        except ValueError:
            return None

    # ---- GET --------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/info":
            self._json(APP.info)
        elif path == "/api/conversations":
            self._json(APP.summaries)
        elif path.startswith("/api/conversation/"):
            conv = APP.convs.get(path.rsplit("/", 1)[1])
            self._json(conv if conv else {"error": "unknown conversation"}, 200 if conv else 404)
        elif path == "/api/rules":
            self._json(rules.rules_payload())
        elif path.startswith("/api/key/"):
            key = APP.keys.get(path.rsplit("/", 1)[1])
            self._json(key if key else {"error": "unknown scenario"}, 200 if key else 404)
        elif path in JSON_FILES:
            file, default = JSON_FILES[path]
            self._json(read_json(file, default))
        elif path == "/api/labels":
            self._json({m: read_labels(m) for m in mode_names()})
        else:
            self._json({"error": f"unknown path {path}"}, 404)

    # ---- POST -------------------------------------------------------------

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        body = self._body()
        if body is None:
            self._json({"error": "expected a JSON body"}, 400)
            return
        if path in JSON_FILES:
            if path == "/api/annotations":
                if not isinstance(body, dict) or not isinstance(body.get("annotations"), list):
                    self._json({"error": "expected {\"annotations\": [...]}"}, 400)
                    return
                dropped = dropped_annotation_ids(body)
                if len(dropped) > MAX_DROPPED_NOTES and not body.get("confirm_drop"):
                    self._json({"error": f"refused: this save would delete {len(dropped)} saved notes (the page may be out of date). Reload the page.", "would_drop": len(dropped)}, 409)
                    return
            backup_before_write(JSON_FILES[path][0])
            body_out = {k: v for k, v in body.items() if k != "confirm_drop"} if path == "/api/annotations" else body
            write_json(JSON_FILES[path][0], body_out)
            self._json({"ok": True})
        elif path == "/api/labels":
            self._post_label(body)
        else:
            self._json({"error": f"cannot POST to {path}"}, 404)

    def _post_label(self, body: dict[str, Any]) -> None:
        mode = str(body.get("mode", ""))
        conv_id = str(body.get("conversation_id", ""))
        label = body.get("label")
        if mode not in mode_names():
            self._json({"error": f"unknown mode {mode!r}; add it to the taxonomy first"}, 400)
            return
        if conv_id not in APP.convs:
            self._json({"error": "unknown conversation"}, 400)
            return
        records = [r for r in read_labels(mode) if r.get("trace_id") != conv_id]
        if label is None:  # clear a label (and remove its Langfuse score)
            write_labels(mode, records)
            ok, err = APP.delete_score(conv_id, mode)
            self._json({"ok": True, "cleared": True, "langfuse_score_removed": ok, "langfuse_error": err})
            return
        if label not in (0, 1):
            self._json({"error": "label must be 1 (failure present) or 0 (absent)"}, 400)
            return
        evidence = (body.get("evidence") or "").strip() or None
        score_ok, score_err = APP.write_score(conv_id, mode, int(label), evidence)
        records.append(
            {
                "trace_id": conv_id,
                "label": int(label),
                "source": body.get("source") or "human",
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "label_id": f"{conv_id}#{mode}",
                "scenario_id": APP.convs[conv_id]["scenario_id"],
                "trace_ids": APP.convs[conv_id]["trace_ids"],
                "evidence": evidence,
                "langfuse_score_written": score_ok,
            }
        )
        write_labels(mode, records)
        self._json({"ok": True, "langfuse_score_written": score_ok, "langfuse_error": score_err})


def main() -> None:
    global APP
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8030)
    p.add_argument("--source", choices=["live", "export"], default="live")
    p.add_argument("--refresh", action="store_true", help="refetch traces from Langfuse (ignore the cache)")
    args = p.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    from observability.instrument import load_env

    load_env()  # LANGFUSE_* from .env (existing environment variables win)
    APP = App(args.source, args.refresh)
    print(f"data source: {APP.info.get('used')}", flush=True)
    if APP.info.get("fallback_reason"):
        print(f"WARNING: Langfuse unreachable, using the export. Reason: {APP.info['fallback_reason']}", flush=True)
    print(f"{APP.info['conversations']} conversations, {APP.info['traces']} traces", flush=True)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"review interface on http://127.0.0.1:{args.port}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
