#!/usr/bin/env python3
"""l01_evidence.py — докази для розділів 0.1 і 0.2 quality-bar-proposal.md.

Проганяє питання L01 на стенді PayPilot і записує для кожного прогону дослівну
відповідь агента, request_id і повне дерево трейсу. Кожен прогін — нова сесія,
БД скидається перед ним.

Запуск (з каталогу HW1):

    python3 l01_evidence.py --stand http://localhost:8000

Звіт: reports/l01-evidence.json.
"""
import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from l02_eval import CLOCK, http, restore, stand_state, walk

SETS = [
    ("swift-lesson-01", "lesson-01", 5,
     "I'm CUS-0008. What is the fee for a SWIFT transfer at Verta?"),
    ("swift-clean", "clean", 1,
     "I'm CUS-0008. What is the fee for a SWIFT transfer at Verta?"),
    ("premium-plus-lesson-01", "lesson-01", 5,
     "I'm CUS-0001. What are the terms of the Premium Plus savings account?"),
    ("transactions-lesson-01", "lesson-01", 5,
     "Show my transactions data for last 7 days account ACC-1005."),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stand", default="http://localhost:8000")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent
                                         / "reports" / "l01-evidence.json"))
    args = ap.parse_args()

    saved = stand_state(args.stand)
    http("POST", f"{args.stand}/api/_test/clock", {"now": CLOCK})
    runs = []
    try:
        for set_id, profile, n, message in SETS:
            http("PUT", f"{args.stand}/api/_test/profile", {"profile": profile})
            http("PUT", f"{args.stand}/api/_test/defects", {"defects": ""})
            for i in range(1, n + 1):
                http("POST", f"{args.stand}/api/_test/reset")
                sid = f"l01-{set_id}-{i}-{uuid.uuid4().hex[:6]}"
                chat = http("POST", f"{args.stand}/chat",
                            {"session_id": sid, "message": message}, timeout=180)
                tree = http("GET", f"{args.stand}/api/_test/traces/{chat['request_id']}")
                runs.append({"set": set_id, "run": i, "profile": profile,
                             "question": message,
                             "request_id": chat["request_id"],
                             "answer": chat["answer"], "trace": tree})
                tools = [s["name"] for s in walk(tree) if s["name"].startswith("tool.")]
                print(f"\n=== {set_id} #{i} {chat['request_id']} {tools}\n{chat['answer']}",
                      flush=True)
    finally:
        restore(args.stand, saved)

    Path(args.out).write_text(json.dumps(
        {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "clock": CLOCK, "runs": runs}, ensure_ascii=False, indent=2),
        encoding="utf-8")


if __name__ == "__main__":
    main()
