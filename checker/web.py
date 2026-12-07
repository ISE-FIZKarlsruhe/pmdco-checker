"""Web app: three tools on one upload, each with a permanent result link.

    /detect → /d/<id>     1 · Version readability (immediate)
    /practices → /p/<id>  2 · Good practices (queued, reasoner)
    /check → /r/<id>      3 · Compatibility (queued, reasoner)
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import threading
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from . import analysis, store
from .config import DATA, MAX_UPLOAD_MB, PUBLIC_BASE_URL, REPORTS, ROOT
from .report import (VERSION_CHOICES, aos_html, detect_form_html, detect_html, landing_html, practices_form_html,
                     practices_html, progress_html, report_html, upload_html)

app = FastAPI(title="PMDco Compatibility Check")
JOBS: "queue.Queue[tuple[str, str]]" = queue.Queue()  # (kind, id); kind is "check" or "practices"
QUEUED = {"check": ("r", "compat", report_html), "practices": ("p", "practices", practices_html)}
ALLOWED = (".owl", ".ttl", ".rdf", ".xml", ".ofn", ".owx", ".omn", ".nt", ".n3", ".jsonld")
RID = re.compile(r"^[0-9a-f]{16}$")


def fingerprint() -> str:
    """Identifies the reference set and the checker version; part of every report id."""
    h = hashlib.sha256()
    for p in sorted(x for x in (DATA / "pmdco").rglob("*.ttl")) + sorted(x for x in (DATA / "aos").glob("*") if x.is_file()):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    for p in sorted((ROOT / "checker").glob("*.py")):
        h.update(p.read_bytes())
    return h.hexdigest()


FINGERPRINT = fingerprint()


def _status_path(kind, rid):
    d = store.find(kind, rid)
    return (d / "status.json") if d else REPORTS / "_none" / "status.json"


_status_lock = threading.Lock()


def _load_status(kind, rid) -> dict:
    p = _status_path(kind, rid)
    for _ in range(5):  # a rename is not atomic for readers on every file system (e.g. Docker volume mounts)
        try:
            return json.loads(p.read_text()) if p.exists() else {}
        except (json.JSONDecodeError, FileNotFoundError):
            time.sleep(0.05)
    return {}


def _read_status(kind, rid) -> dict:
    with _status_lock:
        return _load_status(kind, rid)


def _write_status(kind, rid, **kw):
    """Atomic update: readers never see a half-written file. Does nothing if the result folder no longer exists
    (e.g. deleted from outside while the check runs)."""
    if store.find(kind, rid) is None:
        return
    with _status_lock:
        st = _load_status(kind, rid)
        st.update(kw)
        tmp = _status_path(kind, rid).with_suffix(".tmp")
        tmp.write_text(json.dumps(st))
        os.replace(tmp, _status_path(kind, rid))


def worker():
    analysis.reference()  # load reference data once, before the first job
    while True:
        kind, rid = JOBS.get()
        prefix, mode, render = QUEUED[kind]
        d = store.find(kind, rid)
        try:
            src = next(p for p in d.iterdir() if p.name.startswith("input"))
            _write_status(kind, rid, state="running", message="Starting", progress=0.01, steps=[],
                          started=datetime.now(timezone.utc).isoformat(timespec="seconds"))

            def report_progress(msg, frac, steps=None):
                _write_status(kind, rid, message=msg, progress=frac,
                              **({"steps": list(steps)} if steps is not None else {}))
            st0 = _read_status(kind, rid)
            res = analysis.run(src, d / "work", report_progress, source_url=st0.get("source_url", ""),
                               declared_version=st0.get("declared_version", ""), mode=mode)
            created = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            res.update(id=rid, created=created, reference_fingerprint=FINGERPRINT[:16],
                       source_url=st0.get("source_url", ""))
            res["meta"]["file"] = st0.get("file", src.name)
            (d / "report.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
            url = f"{PUBLIC_BASE_URL}/{prefix}/{rid}" if PUBLIC_BASE_URL else f"/{prefix}/{rid}"
            (d / "report.html").write_text(render(rid, res, url, created))
            _write_status(kind, rid, state="done", progress=1.0, message="Done")
        except Exception as e:
            msg = str(e) if isinstance(e, ValueError) else f"Internal error: {type(e).__name__}: {e}"
            try:  # the folder may have been deleted from outside; the worker must go on with the next job
                (d / "error.log").write_text(traceback.format_exc())
                _write_status(kind, rid, state="error", message=msg)
            except Exception:
                traceback.print_exc()
        finally:
            JOBS.task_done()


@app.on_event("startup")
def startup():
    REPORTS.mkdir(parents=True, exist_ok=True)
    store.migrate()  # results stored in the earlier flat layout → day folders
    for kind in QUEUED:  # re-queue checks interrupted by a restart
        for st in store.root(kind).glob("*/*/status.json"):
            s = json.loads(st.read_text())
            if s.get("state") in ("queued", "running"):
                JOBS.put((kind, st.parent.name.rsplit("-", 1)[-1]))
    threading.Thread(target=worker, daemon=True).start()


@app.get("/", response_class=HTMLResponse)
def index():
    return landing_html(analysis.reference().describe())


@app.get("/aos", response_class=HTMLResponse)
def aos_dashboard():
    p = DATA / "aos" / "matrix.json"
    return aos_html(analysis.reference().describe(), json.loads(p.read_text()) if p.exists() else {})


@app.get("/check", response_class=HTMLResponse)
def check_form():
    return upload_html(analysis.reference().describe(), MAX_UPLOAD_MB)


def _fetch(url: str) -> tuple[bytes, str, str]:
    if not re.match(r"^https?://", url):
        raise ValueError("Only http(s) links are supported.")
    # Ask for RDF explicitly: persistent-identifier services (w3id.org, purl) redirect by Accept header, and some
    # of their rules send requests without one to files that do not exist.
    req = urllib.request.Request(url, headers={
        "User-Agent": "pmdco-checker",
        "Accept": ", ".join(f"{t};q={q}" for t, q in RDF_TYPES) + ", */*;q=0.1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
            ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            final = r.geturl()
    except urllib.error.HTTPError as e:
        where = f" (redirected to {e.url})" if getattr(e, "url", "") and e.url != url else ""
        raise ValueError(f"The URL could not be loaded: HTTP {e.code} {e.reason}{where}.")
    if ctype in ("text/html", "application/xhtml+xml") and not data.lstrip()[:200].lower().startswith((b"<?xml", b"@prefix", b"@base")):
        raise ValueError(f"The URL returned a web page (HTML), not an ontology file ({final}). Use the link to the "
                         "ontology file itself, e.g. the .ttl or .owl release file.")
    # name the file after what was delivered, so the right parser is tried first
    ext = {"text/turtle": ".ttl", "application/rdf+xml": ".owl", "application/ld+json": ".jsonld",
           "application/n-triples": ".nt", "text/n3": ".n3"}.get(ctype)
    name = (final or url).split("?")[0].split("#")[0].rstrip("/").split("/")[-1] or "ontology"
    if ext and not name.endswith(ext):
        name = name.rsplit(".", 1)[0] + ext if "." in name else name + ext
    return data, name, final or url


RDF_TYPES = [("text/turtle", 1.0), ("application/rdf+xml", 0.9), ("application/ld+json", 0.8),
             ("application/n-triples", 0.7), ("text/owl-functional", 0.7), ("application/owl+xml", 0.7)]


def _reused(reuse: str) -> tuple[bytes, str, str]:
    """The input of an earlier result ("<kind>:<id>"): (bytes, file name, source URL)."""
    kind, _, rid = reuse.partition(":")
    d = store.find(kind, rid) if kind in store.KINDS else None
    src = next((p for p in d.iterdir() if p.name.startswith("input")), None) if d else None
    if src is None:
        raise ValueError("The earlier file is no longer available. Please upload it again.")
    info = {}
    for f in ("status.json", "result.json"):
        if (d / f).exists():
            info.update(json.loads((d / f).read_text()))
    name = info.get("file") or (info.get("head") or {}).get("file") or src.name
    return src.read_bytes(), name, info.get("source_url", "")


async def _submit(kind: str, file, url: str, pmdco_version: str, reuse: str, form_html):
    """Store the input, queue the job and redirect to its result page (identical input → same link)."""
    try:
        if reuse:
            data, name, src_url = _reused(reuse)
        else:
            data, name, _ = await _read_input(file, url)
            src_url = url.strip() if not (file is not None and file.filename) else ""
    except ValueError as e:
        return HTMLResponse(form_html(str(e)), status_code=400)
    except Exception as e:
        return HTMLResponse(form_html(f"The URL could not be loaded: {e}"), status_code=400)
    declared = pmdco_version.strip() if pmdco_version.strip() in VERSION_CHOICES else ""
    # the stated version and the source URL (which identifies the repository) can change the result
    extra = (f"|{declared}|{src_url}" if declared or src_url else "").encode()
    salt = b"" if kind == "check" else kind.encode()
    rid = hashlib.sha256(data + extra + FINGERPRINT.encode() + salt).hexdigest()[:16]
    d = store.find(kind, rid)
    if d is None or not ((d / "report.html").exists() or _read_status(kind, rid).get("state") in ("queued", "running")):
        d = store.create(kind, rid)  # new, or a retry after an error: a new folder with the current time
        suffix = Path(name).suffix.lower()
        (d / ("input" + (suffix if suffix in ALLOWED else ".owl"))).write_bytes(data)
        _write_status(kind, rid, state="queued", file=Path(name).name, message="Queued", progress=0.0,
                      source_url=src_url, declared_version=declared,
                      submitted=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        JOBS.put((kind, rid))
    return RedirectResponse(f"{QUEUED[kind][0]}/{rid}", status_code=303)


@app.post("/check")
async def check(file: UploadFile | None = File(None), url: str = Form(""), pmdco_version: str = Form(""),
                reuse: str = Form("")):
    ref = analysis.reference().describe()
    return await _submit("check", file, url, pmdco_version, reuse, lambda e: upload_html(ref, MAX_UPLOAD_MB, e))


@app.get("/practices", response_class=HTMLResponse)
def practices_form():
    return practices_form_html(MAX_UPLOAD_MB)


@app.post("/practices")
async def practices(file: UploadFile | None = File(None), url: str = Form(""), pmdco_version: str = Form(""),
                    reuse: str = Form("")):
    return await _submit("practices", file, url, pmdco_version, reuse,
                         lambda e: practices_form_html(MAX_UPLOAD_MB, e))


def _result_routes(kind: str):
    prefix = QUEUED[kind][0]

    def as_json(rid: str):
        d = store.find(kind, rid)
        p = d / "report.json" if d else None
        if p is None or not p.exists():
            return JSONResponse({"error": "no such report"}, status_code=404)
        return FileResponse(p, media_type="application/json")

    def status(rid: str):
        """Machine-readable state: queued, running, done or error."""
        if store.find(kind, rid) is None or not _status_path(kind, rid).exists():
            return JSONResponse({"error": "no such report"}, status_code=404)
        return JSONResponse(_read_status(kind, rid))

    def html(rid: str):
        d = store.find(kind, rid)
        if d is None:
            return HTMLResponse("<h1>Report not found</h1>", status_code=404)
        if (d / "report.html").exists():
            return FileResponse(d / "report.html", media_type="text/html")
        st = _read_status(kind, rid)
        st["queue"] = JOBS.qsize() if st.get("state") == "queued" else 0
        return HTMLResponse(progress_html(rid, st, kind))
    app.get(f"/{prefix}/{{rid}}.json")(as_json)
    app.get(f"/{prefix}/{{rid}}/status")(status)
    app.get(f"/{prefix}/{{rid}}", response_class=HTMLResponse)(html)


for _kind in QUEUED:
    _result_routes(_kind)



# --------------------------------------------------------------------------- PMDco version detection
async def _read_input(file, url) -> tuple[bytes, str, str]:
    """Returns (bytes, file name, URL the content finally came from — empty for uploads)."""
    final = ""
    if file is not None and file.filename:
        data, name = await file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1), file.filename
    elif url.strip():
        data, name, final = _fetch(url.strip())
    else:
        raise ValueError("Choose a file or enter a URL.")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"The file is larger than {MAX_UPLOAD_MB} MB.")
    if not data.strip():
        raise ValueError("The file is empty.")
    return data, name, final


@app.get("/detect", response_class=HTMLResponse)
def detect_form():
    return detect_form_html(MAX_UPLOAD_MB)


@app.post("/detect")
async def detect_post(file: UploadFile | None = File(None), url: str = Form(""), repo: str = Form(""),
                      reuse: str = Form("")):
    from starlette.concurrency import run_in_threadpool
    from .detect import detect
    try:
        if reuse:
            data, name, url = _reused(reuse)
            final_url = url
        else:
            data, name, final_url = await _read_input(file, url)
    except ValueError as e:
        return HTMLResponse(detect_form_html(MAX_UPLOAD_MB, str(e)), status_code=400)
    except Exception as e:
        return HTMLResponse(detect_form_html(MAX_UPLOAD_MB, f"The URL could not be loaded: {e}"), status_code=400)
    src_url = url.strip() if reuse or not (file is not None and file.filename) else ""
    did = hashlib.sha256(data + repo.strip().encode() + src_url.encode() + FINGERPRINT.encode()
                         + b"detect").hexdigest()[:16]
    d = store.find("detect", did)
    if d is None or not (d / "page.html").exists():
        d = store.create("detect", did)
        suffix = Path(name).suffix.lower()
        src = d / ("input" + (suffix if suffix in ALLOWED else ".owl"))
        src.write_bytes(data)
        try:
            res = await run_in_threadpool(detect, src, analysis.reference(), src_url, repo.strip(), final_url)
        except ValueError as e:
            return HTMLResponse(detect_form_html(MAX_UPLOAD_MB, str(e)), status_code=400)
        res["head"]["file"] = Path(name).name
        created = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        res.update(id=did, created=created, reference_fingerprint=FINGERPRINT[:16], source_url=src_url)
        (d / "result.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        link = f"{PUBLIC_BASE_URL}/d/{did}" if PUBLIC_BASE_URL else f"/d/{did}"
        (d / "page.html").write_text(detect_html(did, res, link, created))
    return RedirectResponse(f"d/{did}", status_code=303)


@app.get("/d/{did}.json")
def detect_json(did: str):
    d = store.find("detect", did)
    p = d / "result.json" if d else None
    if p is None or not p.exists():
        return JSONResponse({"error": "no such result"}, status_code=404)
    return FileResponse(p, media_type="application/json")


@app.get("/d/{did}", response_class=HTMLResponse)
def detect_result(did: str):
    d = store.find("detect", did)
    p = d / "page.html" if d else None
    if p is None or not p.exists():
        return HTMLResponse("<h1>Result not found</h1>", status_code=404)
    return FileResponse(p, media_type="text/html")


@app.get("/brand/{name}")
def brand(name: str):
    """Logo files (brand/, made by scripts/make_logo.py)."""
    p = ROOT / "brand" / name
    if "/" in name or not p.is_file() or p.suffix not in (".svg", ".png"):
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(p, headers={"Cache-Control": "public, max-age=86400"})


@app.get("/favicon.ico")
@app.get("/favicon.svg")
def favicon():
    from fastapi.responses import Response
    from .report import FAVICON_SVG
    return Response(FAVICON_SVG, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/healthz")
def health():
    return {"ok": True, "queued": JOBS.qsize(), "reference": FINGERPRINT[:16]}
