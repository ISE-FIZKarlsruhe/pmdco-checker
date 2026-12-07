"""Where results are stored on disk.

    reports/check/2026-12-03/2026-12-03T14-30-22-<id>/    compatibility checks
    reports/practices/2026-12-03/2026-12-03T14-30-40-<id>/ good-practices checks
    reports/detect/2026-12-03/2026-12-03T14-31-05-<id>/   PMDco version detections

One folder per day (UTC); inside, one folder per result whose name starts with the time it was created, so the
newest result is always last. Links use only the id (/r/<id>, /p/<id>, /d/<id>); the folder is looked up by it.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .config import REPORTS

KINDS = ("check", "practices", "detect")
ID = re.compile(r"^[0-9a-f]{16}$")


def root(kind: str) -> Path:
    return REPORTS / kind


def find(kind: str, rid: str) -> Path | None:
    """The newest folder of a result id, or None."""
    if not ID.match(rid):
        return None
    hits = sorted(root(kind).glob(f"*/*-{rid}"))
    return hits[-1] if hits else None


def create(kind: str, rid: str, when: datetime | None = None) -> Path:
    when = (when or datetime.now(timezone.utc)).astimezone(timezone.utc)
    d = root(kind) / when.strftime("%Y-%m-%d") / f"{when.strftime('%Y-%m-%dT%H-%M-%S')}-{rid}"
    d.mkdir(parents=True, exist_ok=False)
    return d


def all_dirs(kind: str):
    return sorted(root(kind).glob("*/*-*"))


def migrate() -> int:
    """Move results stored in the earlier flat layout (reports/<id>, reports/detect/<id>) into day folders."""
    moved = 0
    old = [("check", p) for p in REPORTS.iterdir() if p.is_dir() and ID.match(p.name)] if REPORTS.exists() else []
    old += [("detect", p) for p in root("detect").iterdir() if p.is_dir() and ID.match(p.name)] \
        if root("detect").exists() else []
    for kind, p in old:
        when = None
        st = p / "status.json"
        if st.exists():
            try:
                when = datetime.fromisoformat(json.loads(st.read_text()).get("submitted", ""))
            except Exception:
                when = None
        if when is None:
            when = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)
        target = root(kind) / when.strftime("%Y-%m-%d") / f"{when.strftime('%Y-%m-%dT%H-%M-%S')}-{p.name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(target))
        moved += 1
    return moved
