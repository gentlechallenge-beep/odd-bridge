# -*- coding: utf-8 -*-
"""Append-only ledger (runs/ledger.jsonl).  /  추가만 하는 원장.

One JSON object per line. A verdict row is written once per event_id; approval
decisions (approved / held / rejected / revoked) are appended as separate rows with
kind="action", so nothing is ever rewritten.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "runs" / "ledger.jsonl"


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def read(path=DEFAULT):
    p = Path(path)
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def append(row, path=DEFAULT):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": now_iso(), **row}
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def verdict_rows(path=DEFAULT):
    return [r for r in read(path) if r.get("kind") == "verdict"]


def processed_ids(path=DEFAULT):
    return {r["event_id"] for r in verdict_rows(path)}


def find(event_id, path=DEFAULT):
    """The verdict row for an event and the latest action on it (or None)."""
    verdict, action = None, None
    for r in read(path):
        if r.get("event_id") != event_id:
            continue
        if r.get("kind") == "verdict":
            verdict = r
        elif r.get("kind") == "action":
            action = r
    return verdict, action
