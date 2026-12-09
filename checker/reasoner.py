"""Konclude wrapper: consistency + classification, cached by input hash, problems confirmed by a second run."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from .config import CACHE, KONCLUDE_RETRIES, KONCLUDE_THREADS, KONCLUDE_TIMEOUT, konclude_binary

OWL_NS = "{http://www.w3.org/2002/07/owl#}"
NOTHING = "http://www.w3.org/2002/07/owl#Nothing"
THING = "http://www.w3.org/2002/07/owl#Thing"
_lock = threading.Lock()  # one reasoner run at a time: Konclude uses all cores, and parallel runs misbehaved


def _konclude(*args) -> str:
    p = subprocess.run([str(konclude_binary()), *args, "-w", KONCLUDE_THREADS],
                       capture_output=True, text=True, timeout=KONCLUDE_TIMEOUT)
    if p.returncode:
        raise RuntimeError(f"Konclude stopped with exit code {p.returncode}: " + (p.stderr or p.stdout)[-300:].strip())
    return p.stdout + p.stderr


def _run_once(path: Path) -> dict:
    """One consistency check + classification. Konclude occasionally hangs or crashes on inputs it otherwise handles
    fine; such a run is killed or discarded and repeated."""
    problems = []
    for attempt in range(KONCLUDE_RETRIES + 1):
        try:
            res = _run_once_unguarded(path)
            res["timeouts"] = attempt
            res["restarts"] = problems
            return res
        except subprocess.TimeoutExpired:
            problems.append(f"no result after {KONCLUDE_TIMEOUT} s")
        except RuntimeError as e:
            problems.append(str(e).splitlines()[0][:200])
    raise RuntimeError(f"The reasoner failed {KONCLUDE_RETRIES + 1} times on this input ({'; '.join(problems)}). "
                       "The ontology may be too large or too complex for this service.")


def _run_once_unguarded(path: Path) -> dict:
    """One Konclude classification. It also reports an inconsistent input (log "is inconsistent", output
    owl:Thing ≡ owl:Nothing), so no separate consistency run is needed."""
    res = {"unsat": [], "subclass": [], "equivalent": []}
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "cls.owl"
        log = _konclude("classification", "-i", str(path), "-o", str(out))
        res["parse_errors"] = log.count("{error}")
        inconsistent = "is inconsistent" in log
        if not inconsistent and out.exists():
            for ax in ET.parse(out).getroot():
                iris = [c.get("IRI") for c in ax.iter(OWL_NS + "Class")]
                if ax.tag == OWL_NS + "SubClassOf" and len(iris) == 2:
                    res["subclass"].append(iris)
                elif ax.tag == OWL_NS + "EquivalentClasses":
                    if NOTHING in iris:
                        if THING in iris:
                            inconsistent = True
                            break
                        res["unsat"] += [i for i in iris if i != NOTHING]
                    else:
                        res["equivalent"].append(iris)
        elif not out.exists() and not inconsistent:
            raise RuntimeError("Konclude wrote no classification: " + log[-300:].strip())
    res["consistent"] = not inconsistent
    if inconsistent:
        res["unsat"], res["subclass"], res["equivalent"] = [], [], []
    return res


# annotations do not take part in reasoning: they are left out of the reasoner's input (about half of PMDco), and the
# cache key is computed without them, so changes to labels or definitions do not cause new reasoner runs
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
ANNOTATION_PROPERTY = "<http://www.w3.org/2002/07/owl#AnnotationProperty>"
STANDARD_ANNOTATIONS = {
    "<http://www.w3.org/2000/01/rdf-schema#label>", "<http://www.w3.org/2000/01/rdf-schema#comment>",
    "<http://www.w3.org/2000/01/rdf-schema#seeAlso>", "<http://www.w3.org/2000/01/rdf-schema#isDefinedBy>",
    "<http://www.w3.org/2002/07/owl#versionInfo>", "<http://www.w3.org/2002/07/owl#deprecated>"}
ANNOTATION_NAMESPACES = ("<http://www.w3.org/2004/02/skos/core#", "<http://purl.org/dc/terms/",
                         "<http://purl.org/dc/elements/1.1/")
_TRIPLE = re.compile(r"^(\S+)\s+(<[^>]*>)\s+(.*?)\s*\.\s*$")


def reasoning_input(parts: list[Path]) -> str:
    """The N-Triples of all parts without annotation triples (declared annotation properties and the standard ones)."""
    texts = [p.read_text(encoding="utf-8") for p in parts]
    declared = set()
    for t in texts:
        for line in t.splitlines():
            if ANNOTATION_PROPERTY in line and RDF_TYPE in line:
                m = _TRIPLE.match(line)
                if m and m.group(2) == RDF_TYPE and m.group(3) == ANNOTATION_PROPERTY:
                    declared.add(m.group(1))
    keep = []
    for t in texts:
        for line in t.splitlines():
            m = _TRIPLE.match(line)
            if m:
                pred = m.group(2)
                if pred in declared or pred in STANDARD_ANNOTATIONS or pred.startswith(ANNOTATION_NAMESPACES):
                    continue
            if line.strip():
                keep.append(line)
    return "\n".join(keep) + "\n"


def classify(parts: list[Path], label: str = "", run: int = 1, known_unsat: set | None = None) -> dict:
    """Reason over the concatenation of N-Triples files. Cached; inconsistency or unsatisfiable classes are only
    reported when a second, independent run confirms them. run > 1 requests an independent repetition (own cache
    entry), used to confirm inferred hierarchies. Unsatisfiable classes listed in known_unsat (already established
    for a part of the input) do not trigger a confirmation run."""
    content = reasoning_input(parts)
    key = "v2-" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:24] + (f"-run{run}" if run > 1 else "")
    cache = CACHE / f"reason-{key}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    with _lock, tempfile.TemporaryDirectory() as d:
        merged = Path(d) / "input.ttl"  # N-Triples is valid Turtle
        merged.write_text(content, encoding="utf-8")
        t0 = time.time()
        res = _run_once(merged)
        res["runs"] = 1
        if not res["consistent"] or set(res["unsat"]) - set(known_unsat or ()):
            second = _run_once(merged)
            res["runs"] = 2
            if second["consistent"] and not second["unsat"]:
                # contradicting runs: take a third as tie-breaker
                third = _run_once(merged)
                res = {**third, "runs": 3, "unstable": True}
        res["seconds"] = round(time.time() - t0, 1)
        res["hung_runs_restarted"] = res.get("timeouts", 0)
    res["label"] = label
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(f".{os.getpid()}.tmp")  # atomic: parallel processes never read a half-written entry
    tmp.write_text(json.dumps(res))
    os.replace(tmp, cache)
    return res


class Hierarchy:
    def __init__(self, res: dict):
        self.up = defaultdict(set)
        for a, b in res.get("subclass", []):
            self.up[a].add(b)
        for grp in res.get("equivalent", []):
            for a in grp:
                self.up[a] |= set(grp) - {a}
        self.unsat = set(res.get("unsat", []))
        self.classes = set(self.up) | {b for s in self.up.values() for b in s}
        self._anc = {}

    def ancestors(self, c: str) -> set:
        if c not in self._anc:
            seen, todo = set(), [c]
            while todo:
                for n in self.up.get(todo.pop(), ()):
                    if n not in seen:
                        seen.add(n)
                        todo.append(n)
            seen -= {c, THING}
            self._anc[c] = seen
        return self._anc[c]

    def equivalents(self, c: str) -> set:
        return {x for x in self.up.get(c, ()) if c in self.up.get(x, ())}
