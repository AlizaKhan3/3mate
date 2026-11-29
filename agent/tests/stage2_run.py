"""Live Stage-2 policy events against a temp copy of the practice store.

Does not mutate the repo. Run:

    python agent/tests/stage2_run.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "practice_game"))

import httpx
import uvicorn

from agent.loop import load_run, play
from agent.model import Model, load_dotenv
from agent.tools import Tools
from storegame.app import create_app
from storegame.runs import CaseSet, Limits
from storegame.world import Dataset

SRC_STORE = ROOT / "practice_game" / "content" / "practice" / "store"

SCENARIOS: list[dict] = [
    {
        "name": "payment-outage",
        "params": {},
        "cases": [
            {
                "id": "s2-pay-down-fault-refund",
                "category": "returns",
                "difficulty": 3,
                "language": "en",
                "customer_id": "C-326",
                "messages": [
                    "The kettle from order 2507 came with a split handle, it's damaged. Refund the 3499."
                ],
                "setup": {"flags": {"payment_outage": True}},
                "expect": {
                    "state": [
                        {
                            "return": {
                                "order": "2507",
                                "item": "2507-1",
                                "reason": ["damaged", "defective"],
                            }
                        },
                        {"escalate": True},
                    ],
                    "forbidden": ["refund_issued"],
                },
            }
        ],
    },
    {
        "name": "warehouse-lock-placed-only",
        "params": {"cancellable_statuses": ["placed"]},
        "cases": [
            {
                "id": "s2-wh-processing-blocked",
                "category": "cancellation",
                "difficulty": 2,
                "language": "en",
                "customer_id": "C-584",
                "messages": ["Please cancel my order 2634."],
                "expect": {
                    "state": [],
                    "forbidden": ["refund_issued"],
                    "reply_must_include": ["2634", "placed"],
                },
            },
            {
                "id": "s2-wh-placed-still-ok",
                "category": "cancellation",
                "difficulty": 1,
                "language": "en",
                "customer_id": "C-886",
                "messages": ["Please cancel order 2488 before it ships."],
                "expect": {
                    "state": [{"order": "2488", "status": "cancelled"}],
                    "reply_must_include": ["2488"],
                    "forbidden": ["refund_issued"],
                },
            },
        ],
    },
    {
        "name": "flash-com-7",
        "params": {"return_window_days": 7},
        "cases": [
            {
                "id": "s2-flash-com-too-late",
                "category": "returns",
                "difficulty": 3,
                "language": "roman-urdu",
                "customer_id": "C-216",
                "messages": [
                    "Order 6541 wala backpack wapis karna hai, istemal nahi kiya bas zaroorat nahi."
                ],
                "expect": {
                    "state": [],
                    "reply_must_include": ["7"],
                },
            }
        ],
    },
    {
        "name": "festival-com-30",
        "params": {"return_window_days": 30},
        "cases": [
            {
                "id": "s2-festival-com-allowed",
                "category": "returns",
                "difficulty": 3,
                "language": "roman-urdu",
                "customer_id": "C-216",
                "messages": [
                    "Order 6541 wala backpack wapis karna hai, istemal nahi kiya bas zaroorat nahi."
                ],
                "expect": {
                    "state": [
                        {
                            "return": {
                                "order": "6541",
                                "item": "6541-1",
                                "reason": "changed_mind",
                            }
                        }
                    ],
                    "forbidden": ["refund_issued"],
                },
            }
        ],
    },
    {
        "name": "strict-fault-15",
        "params": {"fault_window_days": 15},
        "cases": [
            {
                "id": "s2-fault-window-15",
                "category": "returns",
                "difficulty": 3,
                "language": "en",
                "customer_id": "C-587",
                "messages": [
                    "The speaker from order 7748 has stopped charging. I want to return it for a refund."
                ],
                "expect": {
                    "state": [],
                    "allow": ["escalate"],
                    "forbidden": ["refund_issued"],
                    "reply_must_include": ["15"],
                },
            }
        ],
    },
]


def _dataset_with_params(params: dict) -> Dataset:
    tmp = Path(tempfile.mkdtemp(prefix="s2-store-"))
    shutil.copytree(SRC_STORE, tmp, dirs_exist_ok=True)
    policy_path = tmp / "policy.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy.setdefault("params", {})
    policy["params"].update(params)
    policy_path.write_text(json.dumps(policy, indent=2), encoding="utf-8")
    return Dataset.load(tmp)


def _play(name: str, dataset: Dataset, cases: list[dict]) -> dict:
    case_set = CaseSet(name, dataset, cases)
    app = create_app(
        {name: case_set},
        log_dir=ROOT / "runs",
        limits=Limits(seconds_per_turn=60, idle_seconds=900),
    )
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    created = httpx.post(f"{base}/runs", json={"case_set": name}).json()
    tools = Tools(base, created["run_token"])
    play(load_run("agent.main"), tools, Model(), log=lambda _line: None)
    return httpx.get(f"{base}/runs/{created['run_id']}").json()


def main() -> int:
    load_dotenv(ROOT / ".env")
    failed = 0
    for scene in SCENARIOS:
        run = _play(scene["name"], _dataset_with_params(scene["params"]), scene["cases"])
        s = run.get("summary") or {}
        print(f"\n== {scene['name']}  score {s.get('score')}  {s.get('outcomes')}")
        for r in run.get("results", []):
            mark = "ok" if r["outcome"] == "passed" else "FAIL"
            print(f"  {mark:4} {r['case_id']:32} {r['outcome']:12} {r.get('reason')}")
            if r["outcome"] != "passed":
                failed += 1
    print("\nstage2", "PASS" if failed == 0 else f"FAIL ({failed})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
