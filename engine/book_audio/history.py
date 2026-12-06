"""Snapshot and undo support for a split book directory."""
from __future__ import annotations

import json
import os
import shutil
import time
import uuid

HISTORY = ".history"
KEEP = 20
FILES = ("report.json", "timeline.csv")


def _base(out_dir: str) -> str:
    return os.path.join(out_dir, HISTORY)


def snapshot(out_dir: str, label: str = "edit") -> dict:
    base = _base(out_dir)
    os.makedirs(base, exist_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    target = os.path.join(base, name)
    os.makedirs(target, exist_ok=True)
    for name_ in FILES:
        path = os.path.join(out_dir, name_)
        if os.path.exists(path):
            shutil.copy2(path, os.path.join(target, name_))
    for name_ in os.listdir(out_dir):
        if name_.endswith(".mp3"):
            shutil.copy2(os.path.join(out_dir, name_), os.path.join(target, name_))
    with open(os.path.join(target, "meta.json"), "w", encoding="utf-8") as handle:
        json.dump({"label": label, "time": time.time()}, handle, ensure_ascii=False)

    snapshots = sorted(entry for entry in os.listdir(base) if os.path.isdir(os.path.join(base, entry)))
    for stale in snapshots[:-KEEP]:
        shutil.rmtree(os.path.join(base, stale), ignore_errors=True)
    return {"snapshot": name, "count": len(snapshots)}


def undo(out_dir: str) -> dict:
    base = _base(out_dir)
    if not os.path.isdir(base):
        raise ValueError("没有可撤销的修改")
    snapshots = sorted(entry for entry in os.listdir(base) if os.path.isdir(os.path.join(base, entry)))
    if not snapshots:
        raise ValueError("没有可撤销的修改")
    latest = os.path.join(base, snapshots[-1])

    for name_ in os.listdir(out_dir):
        if name_.endswith(".mp3") or name_ in FILES:
            try:
                os.unlink(os.path.join(out_dir, name_))
            except OSError:
                pass
    for name_ in os.listdir(latest):
        if name_ == "meta.json":
            continue
        shutil.copy2(os.path.join(latest, name_), os.path.join(out_dir, name_))
    shutil.rmtree(latest, ignore_errors=True)

    with open(os.path.join(out_dir, "report.json"), encoding="utf-8") as handle:
        report = json.load(handle)
    return {"report": report, "restored": snapshots[-1], "remaining": len(snapshots) - 1}
