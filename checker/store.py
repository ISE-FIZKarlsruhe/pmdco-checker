"""Where results are stored on disk.

    reports/check/2026-12-03/2026-12-03T14-30-22-<id>/    compatibility checks
    reports/practices/2026-12-03/2026-12-03T14-30-40-<id>/ good-practices checks
    reports/detect/2026-12-03/2026-12-03T14-31-05-<id>/   PMDco version detections

One folder per day (UTC); inside, one folder per result whose name starts with the time it was created, so the
newest result is always last. Links use only the id (/r/<id>, /p/<id>, /d/<id>); the folder is looked up by it.

Ids are random. Each result folder has a meta.json with its retention: when it expires (None = kept without limit)
and the SHA-256 hash of its secret deletion key (the key itself is shown to the creator once and never stored).
cleanup() deletes expired results. Results without meta.json (created before retention existed) are kept.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import REPORTS

KINDS = ("check", "practices", "detect")
# retention choices: key -> (label, lifetime; None = unlimited)
RETENTION = {"24h": ("24 hours", timedelta(hours=24)), "1w": ("1 week", timedelta(days=7)),
             "1m": ("1 month", timedelta(days=30)), "1y": ("1 year", timedelta(days=365)),
             "unlimited": ("unlimited", None)}
DEFAULT_RETENTION = "24h"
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


def new_id() -> str:
    """A random result id (16 hex characters), not derived from the content."""
    return secrets.token_hex(8)


def set_retention(d: Path, retention: str) -> str:
    """Write meta.json for a new result; returns the secret deletion key (to be shown to the creator once)."""
    retention = retention if retention in RETENTION else DEFAULT_RETENTION
    key = secrets.token_urlsafe(24)
    life = RETENTION[retention][1]
    now = datetime.now(timezone.utc)
    (d / "meta.json").write_text(json.dumps({
        "retention": retention, "created": now.isoformat(timespec="seconds"),
        "expires": (now + life).isoformat(timespec="seconds") if life else None,
        "delete_hash": hashlib.sha256(key.encode()).hexdigest()}))
    return key


def meta(d: Path) -> dict:
    p = d / "meta.json"
    try:
        return json.loads(p.read_text()) if p.exists() else {}
    except Exception:
        return {}


def check_key(d: Path, key: str) -> bool:
    h = meta(d).get("delete_hash")
    return bool(h and key) and hmac.compare_digest(h, hashlib.sha256(key.encode()).hexdigest())


def delete(d: Path):
    shutil.rmtree(d, ignore_errors=True)
    try:  # remove the day folder when it is empty
        d.parent.rmdir()
    except OSError:
        pass


def cleanup() -> int:
    """Delete expired results; returns how many."""
    now, n = datetime.now(timezone.utc), 0
    for kind in KINDS:
        for d in all_dirs(kind):
            exp = meta(d).get("expires")
            try:
                if exp and datetime.fromisoformat(exp) <= now:
                    delete(d)
                    n += 1
            except ValueError:
                continue
    return n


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
