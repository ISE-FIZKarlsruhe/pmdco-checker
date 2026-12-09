"""Rebuild data/aos/<id>.nt from the original release files in data/aos/sources/ with the checker's own
preparation (bundled PMDco copy removed axiom by axiom), and refresh the bundled-version note in aos.json.

    python3 scripts/build_reference.py            # prepare the reference ontologies, detect their PMDco version
    python3 scripts/build_reference.py --compat   # also test each against every PMDco version (slow, ~1 h)
    python3 scripts/build_reference.py --matrix   # only: merge every pair of reference ontologies (matrix.json)

--compat stores which PMDco versions each ontology is compatible with (pmdco_compatible) and which it fits
(pmdco_fits: it behaves on that version exactly as on the version it is built on — no additional contradiction,
missing term or PMDco class change). The compatibility check also merges an upload with a reference ontology on the
versions it fits, not only on the one it is built on.
"""
import json
import os
import sys
from pathlib import Path

# --matrix runs 2 pairs at a time; each Konclude process then uses 4 threads, so the machine keeps spare cores
MATRIX_WORKERS = 2
if "--matrix" in sys.argv:
    os.environ.setdefault("KONCLUDE_THREADS", "4")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from checker.analysis import Reference, prepare_own, run, version_set  # noqa: E402
from checker.detect import detect  # noqa: E402
from checker.config import CACHE, DATA  # noqa: E402

def version_details(res: dict) -> dict:
    """What the dashboard shows per PMDco version of an aligned ontology: why it does (not) fit."""
    keep = ("status", "consistent", "caused_by_version", "caused_by_version_count", "own_problems")
    return {v: {**{k: x.get(k) for k in keep},
                "deprecated": [{k: d.get(k) for k in ("iri", "label", "replaced_by", "replaced_by_label")}
                               for d in x.get("deprecated", [])]} for v, x in res.items()}


def save_version_details(name: str, res: dict):
    p = DATA / "aos" / "versions.json"
    allv = json.loads(p.read_text()) if p.exists() else {}
    allv[name] = version_details(res)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(sorted(allv.items())), indent=1, ensure_ascii=False))
    os.replace(tmp, p)


def _matrix_row(a: str, rest: list) -> tuple:
    """One ontology against the ones after it (runs in a worker process)."""
    meta = json.loads((DATA / "aos" / "aos.json").read_text())
    src = next(p for p in (DATA / "aos" / "sources").iterdir() if p.stem == a)
    # the fits are known from --compat, and reasoning with the stored data/aos/<a>.nt shares the reasoner
    # results with the pairs in which <a> is the partner
    r = run(src, CACHE / "ao-matrix" / a, declared_version=meta[a].get("pmdco_version") or "", mode="compat",
            only_aos=set(rest), known_fits=meta[a].get("pmdco_fits") or [], own_nt_path=DATA / "aos" / f"{a}.nt")
    return a, r["comparisons"]


def matrix():
    """Every pair of PMDco aligned ontologies, merged like an upload with an aligned ontology (compatibility check):
    on the newest PMDco version both are built on or fit. Written to data/aos/matrix.json for the dashboard.
    MATRIX_WORKERS rows run in parallel processes (with fewer reasoner threads each)."""
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from datetime import date
    from checker.analysis import reference
    reference()  # load once in this process; the worker processes share it
    meta = json.loads((DATA / "aos" / "aos.json").read_text())
    names = sorted(meta)
    pairs = {}
    with ProcessPoolExecutor(max_workers=MATRIX_WORKERS) as pool:
        jobs = [pool.submit(_matrix_row, a, names[i + 1:]) for i, a in enumerate(names) if names[i + 1:]]
        for job in as_completed(jobs):
            a, comparisons = job.result()
            for b, c in comparisons.items():
                pairs[f"{a}|{b}"] = {k: c.get(k) for k in (
                    "status", "reason", "compared_on", "upload_via", "ao_via", "consistent", "shared_terms",
                    "new_unsat", "class_changes", "class_change_count", "inferred_equivalences",
                    "inferred_equivalence_count", "label_duplicates", "label_duplicate_count")}
                print(f"{a:12} {b:12} {c['status']:14} {c.get('compared_on') or '–'}", flush=True)
            # progress goes to matrix.partial.json; matrix.json is only replaced once every pair is done, so an
            # interrupted run never leaves the dashboard with an incomplete matrix
            (DATA / "aos" / "matrix.partial.json").write_text(json.dumps(
                {"created": date.today().isoformat(), "pairs": dict(sorted(pairs.items()))}, indent=1, ensure_ascii=False))
    os.replace(DATA / "aos" / "matrix.partial.json", DATA / "aos" / "matrix.json")


if "--matrix" in sys.argv:
    matrix()
    sys.exit(0)

ref = Reference()
meta = json.loads((DATA / "aos" / "aos.json").read_text())
for src in sorted((DATA / "aos" / "sources").iterdir()):
    name = src.stem
    if name not in meta:
        print(f"skip {src.name}: add an entry to aos.json first")
        continue
    # PMDco version the ontology is built on (same detection as the "Version readability" tool); only that version's
    # statements count as the bundled PMDco copy, exactly as for an upload
    c = detect(src, ref, src_url=meta[name].get("source", ""))["conclusion"]
    built_on = version_set(c["answer"]) if c["basis"] in ("declared", "derived") else None
    full, own, m, steps = prepare_own(src, ref, DATA / "aos" / f"{name}.nt", built_on=built_on or None)
    m.pop("_strip", None)
    meta[name]["bundled_pmdco"] = m["bundled_pmdco"]
    meta[name]["pmdco_version"] = c["answer"] if c["basis"] in ("declared", "derived") else None
    meta[name]["pmdco_version_basis"] = c["basis"]
    meta[name]["pmdco_version_by"] = c.get("declared_by") if c["basis"] == "declared" else c.get("derived_by")
    meta[name]["own_axioms_on_pmdco"] = m["own_axioms_on_pmdco_count"]
    print(f"{name:12} built on PMDco {str(meta[name]['pmdco_version']):18} ({c['basis']}) "
          f"{len(own):6} triples  own axioms on PMDco terms "
          f"{m['own_axioms_on_pmdco_count']:4}  on upper terms {m['own_axioms_on_upper_count']:4}")
    if "--compat" in sys.argv:
        # same test as the compatibility check: the ontology fits v if it behaves on v exactly as on its own version
        r = run(src, CACHE / "ao-compat" / name, declared_version=meta[name]["pmdco_version"] or "", mode="versions")
        res = r["versions"]
        save_version_details(name, res)
        meta[name]["pmdco_results"] = {v: x["status"] for v, x in res.items()}
        meta[name]["pmdco_compatible"] = [v for v, x in res.items() if x["fits"] and x["own_problems"] == 0]
        meta[name]["pmdco_fits"] = r["fits"]
        meta[name].pop("pmdco_version_independent_problems", None)
        meta[name].pop("pmdco_problems_on_own_version", None)
        print(f"{'':12} {', '.join(f'{v}: {st}' for v, st in meta[name]['pmdco_results'].items())} "
              f"| fits: {', '.join(r['fits']) or 'none'} ({r['seconds']} s)", flush=True)
    (DATA / "aos" / "aos.json").write_text(json.dumps(meta, indent=1))
