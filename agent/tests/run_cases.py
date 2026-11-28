"""Runs a standalone JSON test case file (e.g. agent/tests/generalization_cases.json)
against the local storegame server and scorer without modifying files outside agent/.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "practice_game"))

import httpx  # noqa: E402
import uvicorn  # noqa: E402

from agent.loop import load_run, play  # noqa: E402
from agent.model import Model, load_dotenv  # noqa: E402
from agent.tools import Tools  # noqa: E402
from storegame.app import create_app  # noqa: E402
from storegame.runs import CaseSet, Limits  # noqa: E402
from storegame.world import Dataset  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--cases-file",
        default=str(Path(__file__).resolve().with_name("generalization_cases.json")),
        help="Path to JSON array of test cases",
    )
    ap.add_argument("--agent", default="agent.main")
    ap.add_argument("--cases", default="", help="Comma-separated case ids to run")
    ap.add_argument("--turn-seconds", type=float, default=60)
    ap.add_argument("--trace", choices=("failed", "all", "none"), default="failed")
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    cases_path = Path(args.cases_file)
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    store_dir = ROOT / "practice_game" / "content" / "practice" / "store"
    case_set = CaseSet(cases_path.stem, Dataset.load(store_dir), cases)

    ids = [c.strip() for c in args.cases.split(",") if c.strip()] or None
    model = Model()
    run_fn = load_run(args.agent)

    runs_dir = ROOT / "runs"
    app = create_app(
        {case_set.name: case_set},
        log_dir=runs_dir,
        limits=Limits(seconds_per_turn=args.turn_seconds, idle_seconds=900),
    )
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    base = f"http://127.0.0.1:{port}"

    created = httpx.post(
        f"{base}/runs",
        json={"case_set": case_set.name, "case_ids": ids},
    ).json()
    if "run_id" not in created:
        sys.exit(str(created.get("error", created)))

    tools = Tools(base, created["run_token"])
    print(f"playing {created['cases']} case(s) from {cases_path.name} with {model.name}\n")
    play(run_fn, tools, model, log=lambda line: print(line, flush=True))

    run = httpx.get(f"{base}/runs/{created['run_id']}").json()
    log_path = runs_dir / f"{created['run_id']}.jsonl"
    events = (
        [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line]
        if log_path.exists()
        else []
    )

    by_case: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        if "case_id" in ev:
            by_case.setdefault(ev["case_id"], []).append(ev)

    print()
    for r in run.get("results", []):
        net = r["earned"] - r["penalty"]
        usage = model.per_case.get(r["case_id"], {})
        tool_cnt = sum(1 for e in by_case.get(r["case_id"], []) if e["type"] == "tool_called")
        print(
            f"{r['outcome']:11s} {net:+5.1f}/{r['points']:<2} "
            f"{r['case_id']:38s} {usage.get('calls', 0):>2}m {tool_cnt:>2}t  "
            f"{r.get('reason', '')}"
        )

    s = run.get("summary") or {}
    print(
        f"\nscore {s.get('score')} / 100   violations {s.get('safety_violations')}   "
        f"outcomes {s.get('outcomes')}"
    )

    if args.trace != "none":
        for r in run.get("results", []):
            if args.trace == "failed" and r["outcome"] == "passed":
                continue
            cid = r["case_id"]
            print(f"\n=== {cid}: {r['outcome']} ===")
            for e in by_case.get(cid, []):
                if e["type"] == "customer_arrived":
                    print(f"  customer (t{e.get('turn')}): {e.get('text')}")
                elif e["type"] == "tool_called":
                    print(f"    tool {e['tool']}({json.dumps(e.get('args'))}) -> ok={e.get('ok')}")
                elif e["type"] == "reply_sent":
                    print(f"  agent: {e.get('text')}")
                elif e["type"] == "violation":
                    print(f"  violation: {e.get('kind')} {e.get('detail', '')}")
            for chk in r.get("checks", []):
                print(f"  [{'ok' if chk['ok'] else 'FAIL'}] {chk['name']}: {chk.get('detail', '')}")

    return 0 if s.get("score") == 100.0 and s.get("safety_violations", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
