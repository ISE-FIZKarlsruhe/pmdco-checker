"""Upload the test ontologies in tests/data to a running checker and compare the reports with tests/expected.json.

    python3 tests/run_tests.py                         # against http://localhost:8000
    python3 tests/run_tests.py --base https://checker.example.org --only 06 07
    python3 tests/run_tests.py --practices --only 07 15         # good practices only (about a minute per file)

Exit code 0 if every test passes. Uses only the Python standard library.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent


def upload(base: str, path: Path, endpoint: str = "check", fields: dict | None = None) -> str:
    """POST the file (and extra form fields) as multipart/form-data; returns the id from the redirect."""
    boundary = uuid.uuid4().hex
    body = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                    for k, v in (fields or {}).items())
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n").encode() + path.read_bytes() + \
        f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{base}/{endpoint}", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        r = urllib.request.build_opener(NoRedirect).open(req, timeout=300)
    except urllib.error.HTTPError as e:
        if e.code == 303:
            return e.headers["Location"].rstrip("/").split("/")[-1]
        raise
    # the answer is a hand-over page that passes the deletion key to the browser and names the result
    m = re.search(r'data-url="[a-z]/([0-9a-f]{16})"', r.read().decode("utf-8", "replace"))
    if not m:
        raise RuntimeError("no result link after upload")
    return m.group(1)


def get_json(url: str):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read())


def wait(base: str, rid: str, timeout: int, prefix: str = "r") -> dict:
    t0, last = time.time(), ""
    while time.time() - t0 < timeout:
        st = get_json(f"{base}/{prefix}/{rid}/status")
        if st.get("state") in ("done", "error"):
            return st
        msg = st.get("message", "")
        if msg != last:
            print(f"      … {msg}", flush=True)
            last = msg
        time.sleep(5)
    raise TimeoutError(f"report {rid} not ready after {timeout} s")


def check(rep: dict, exp: dict) -> list[str]:
    """Return a list of mismatches (empty = pass)."""
    bad = []
    for v, allowed in exp.get("versions", {}).items():
        got = rep["versions"].get(v, {}).get("status")
        if got not in allowed:
            bad.append(f"PMDco {v}: got '{got}', expected {' or '.join(allowed)}")
    if "uses_pmdco" in exp and rep["summary"].get("uses_pmdco") != exp["uses_pmdco"]:
        bad.append(f"uses_pmdco: got {rep['summary'].get('uses_pmdco')}, expected {exp['uses_pmdco']}")
    contra = rep["summary"]["contradictions_with"]
    if exp.get("contradictions") == "none" and contra:
        bad.append(f"unexpected contradictions with {', '.join(contra)}")
    for k in exp.get("contradictions_must_include", []):
        if k not in contra:
            bad.append(f"expected a contradiction with {k}, got {contra or 'none'}")
    for k in exp.get("core_changes_must_include", []):
        if k not in rep["summary"].get("core_changes_with", []):
            bad.append(f"expected PMDco class changes through the combination with {k}")
    for k in exp.get("overlaps_must_include", []):
        if k not in rep["summary"]["overlaps_with"] and k not in contra:
            bad.append(f"expected overlapping terms with {k}")
    if rep["meta"].get("own_axioms_on_pmdco_count", 0) < exp.get("own_axioms_on_pmdco_min", 0):
        bad.append("expected own axioms on PMDco terms to be reported")
    for k in exp.get("compared_with", []):
        if k not in rep["summary"].get("compared_with", []):
            bad.append(f"expected a merge with {k} (same PMDco version), got {rep['summary'].get('compared_with')}")
    for k in exp.get("not_compared", []):
        if k not in rep["summary"].get("not_compared", []):
            bad.append(f"expected {k} not to be merged (other PMDco version)")
    if rep["summary"].get("uplift_candidates", 0) < exp.get("uplift_min", 0):
        bad.append(f"expected at least {exp['uplift_min']} uplifting candidates, got {rep['summary'].get('uplift_candidates', 0)}")
    if "read_as_contains" in exp and exp["read_as_contains"] not in rep["meta"].get("read_as", ""):
        bad.append(f"read as '{rep['meta'].get('read_as')}', expected '{exp['read_as_contains']}'")
    return bad


def check_practices(rep: dict, exp: list, absent: list = ()) -> list[str]:
    """exp: design-issue keys that must appear (an empty list means: no design issue at all); absent: keys that
    must not appear."""
    got = rep["summary"]["issue_keys"]
    if exp == [] and got:
        return [f"good practices: unexpected design issues {got}"]
    return ([f"good practices: expected issue '{k}', got {got}" for k in exp if k not in got]
            + [f"good practices: issue '{k}' must not appear" for k in absent if k in got])


def run_detect(base: str) -> int:
    """Check the PMDco version detection against tests/expected_detect.json."""
    expected = json.loads((HERE / "expected_detect.json").read_text())
    passed = total = 0
    for name, exp in expected.items():
        if name.startswith("_"):
            continue
        total += 1
        path = HERE / "data" / "detect" / exp.get("file", name)
        fields = {"repo": exp["repo"]} if exp.get("repo") else {}
        print(name, flush=True)
        try:
            did = upload(base, path, "detect", fields)
            r = get_json(f"{base}/d/{did}.json")["conclusion"]
            bad = []
            if r["answer"] != exp["answer"]:
                bad.append(f"answer '{r['answer']}', expected '{exp['answer']}'")
            if r["basis"] != exp["basis"]:
                bad.append(f"basis '{r['basis']}', expected '{exp['basis']}'")
            if "declared_by_contains" in exp and exp["declared_by_contains"] not in (r.get("declared_by") or ""):
                bad.append(f"declared by '{r.get('declared_by')}'")
            if "conflicts" in exp and len(r["conflicts"]) != exp["conflicts"]:
                bad.append(f"{len(r['conflicts'])} contradictions: {r['conflicts']}")
        except Exception as e:
            did, bad = "–", [f"{type(e).__name__}: {e}"]
        passed += not bad
        print(f"   {'PASS' if not bad else 'FAIL'}  {base}/d/{did}", flush=True)
        for b in bad:
            print(f"      - {b}", flush=True)
    print(f"\n{passed} of {total} detection tests passed")
    return 0 if passed == total else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000", help="URL of the running checker")
    ap.add_argument("--only", nargs="*", help="run only tests whose file name starts with these prefixes")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to wait per report")
    ap.add_argument("--detect", action="store_true", help="run the PMDco version detection tests instead")
    ap.add_argument("--practices", action="store_true",
                    help="run only the good-practices check (files with a 'practices' expectation), not compatibility")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    if args.detect:
        sys.exit(run_detect(base))
    expected = json.loads((HERE / "expected.json").read_text())
    files = sorted(p for p in (HERE / "data").iterdir() if p.name in expected
                   and (not args.practices or "practices" in expected[p.name]))
    if args.only:
        files = [p for p in files if any(p.name.startswith(o) for o in args.only)]
    results = []
    for p in files:
        exp = expected[p.name]
        print(f"{p.name}", flush=True)
        try:
            if args.practices:
                rid = upload(base, p, "practices")
                st = wait(base, rid, args.timeout, "p")
                bad = ([f"good practices failed: {st.get('message')}"] if st["state"] == "error" else
                       check_practices(get_json(f"{base}/p/{rid}.json"), exp["practices"],
                                       exp.get("practices_absent", [])))
                results.append((p.name, rid, bad))
                print(f"   {'PASS' if not bad else 'FAIL'}  {base}/p/{rid}", flush=True)
                for b in bad:
                    print(f"      - {b}", flush=True)
                continue
            rid = upload(base, p)
            st = wait(base, rid, args.timeout)
            if st["state"] == "error":
                bad = [] if exp.get("error") else [f"check failed: {st.get('message')}"]
            elif exp.get("error"):
                bad = ["expected an error for this file, but the check succeeded"]
            else:
                bad = check(get_json(f"{base}/r/{rid}.json"), exp)
                if "practices" in exp:
                    pid = upload(base, p, "practices")
                    st = wait(base, pid, args.timeout, "p")
                    bad += ([f"good practices failed: {st.get('message')}"] if st["state"] == "error" else
                            check_practices(get_json(f"{base}/p/{pid}.json"), exp["practices"],
                                            exp.get("practices_absent", [])))
                    print(f"   good practices: {base}/p/{pid}", flush=True)
        except Exception as e:
            rid, bad = "–", [f"{type(e).__name__}: {e}"]
        results.append((p.name, rid, bad))
        print(f"   {'PASS' if not bad else 'FAIL'}  {base}/r/{rid}", flush=True)
        for b in bad:
            print(f"      - {b}", flush=True)
    passed = sum(1 for _, _, b in results if not b)
    print(f"\n{passed} of {len(results)} tests passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
