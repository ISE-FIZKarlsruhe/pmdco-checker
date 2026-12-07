"""Detect which PMDco version an ontology is based on.

Evidence comes from two sides:
  declared – what the ontology or its repository states (ODK configuration at the release tag, versioned
             owl:imports, the PMDco import module, a bundled PMDco ontology header)
  derived  – what the content shows (axiom and annotation fingerprints of the bundled PMDco copy, and the range of
             versions that contain every PMDco term used)
Repository evidence is only collected for GitHub repositories that are built with the Ontology Development Kit.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import yaml
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS

from .config import DATA
from .owl import PMD, is_pmd, label_of, load, pmd_axiom_keys

VERSIONED = re.compile(r"w3id\.org/pmd/co/(?:pmdco-)?v?(\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?)")
# a reference to a PMDco version itself (not to a term below it, like …/co/2.0.8/CrossSectionArea)
VERSION_IRI = re.compile(r"^https?://w3id\.org/pmd/co/(?:pmdco-)?v?(\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?)"
                         r"(?:/?|/pmdco(?:-full|-base|-simple)?\.(?:owl|ttl)|\.(?:owl|ttl))$")


def base_version(v: str) -> str:
    """3.0.0-dev → 3.0.0 (a development state counts as that version when comparing evidence)."""
    return re.sub(r"-(dev|snapshot)[\w.-]*$", "", v or "")
GITHUB = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:[/#?].*)?$")
PAGES = re.compile(r"https?://([A-Za-z0-9-]+)\.github\.io/([A-Za-z0-9_.-]+)(?:/.*)?$")
RAW = re.compile(r"https?://raw\.githubusercontent\.com/([^/]+)/([^/]+)/(?:refs/(?:heads|tags)/)?([^/]+)/(.+)$")
BLOB = re.compile(r"https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/(?:blob|raw)/([^/]+)/(.+)$")
REPO_PREDICATES = ["http://usefulinc.com/ns/doap#repository", "https://schema.org/codeRepository",
                   "http://schema.org/codeRepository", "http://usefulinc.com/ns/doap#homepage",
                   "http://usefulinc.com/ns/doap#bug-database", str(RDFS.seeAlso), str(DCTERMS.source),
                   "http://xmlns.com/foaf/0.1/homepage"]
RELEASES = {k: v for k, v in json.loads((DATA / "pmdco" / "releases.json").read_text()).items() if not k.startswith("_")}


def version_key(v: str):
    """Order PMDco versions: 3.0.0-alpha1 < … < 3.0.0-rc2 < 3.0.0 < 3.1.0 < …"""
    m = re.match(r"(\d+)\.(\d+)\.(\d+)(?:-(alpha|rc)[-.]?([\w.-]*))?", v)
    if not m:
        return (99, 0, 0, 9, v)
    pre = {"alpha": 0, "rc": 1, None: 2}[m.group(4)]
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pre, m.group(5) or "")


# --------------------------------------------------------------------------- PMDco versions (all known)
class Versions:
    """Fingerprints of every known PMDco 3.x version (tested versions and archive)."""

    def __init__(self, ref):
        self.data = {}
        paths = [(v, p) for v, p in ((v, d["nt"]) for v, d in ref.versions.items())]
        paths += [(p.stem, p) for p in sorted((DATA / "pmdco" / "archive").glob("*.ttl"))]
        for v, p in paths:
            g = Graph().parse(p, format="nt" if str(p).endswith(".nt") else None)
            terms = {s for s in g.subjects(RDF.type, None) if is_pmd(s)}
            self.data[v] = {
                "axioms": pmd_axiom_keys(g), "terms": terms,
                "deprecated": {s for s, o in g.subject_objects(OWL.deprecated) if str(o).lower() == "true"},
                "annotations": _annotation_pairs(g),
            }
        self.order = sorted(self.data, key=version_key)


def _annotation_pairs(g: Graph) -> set:
    pairs = set()
    for p in (RDFS.label, SKOS.definition, URIRef("http://purl.obolibrary.org/obo/IAO_0000115")):
        for s, o in g.subject_objects(p):
            if is_pmd(s) and isinstance(o, Literal):
                pairs.add((str(s), str(p), " ".join(str(o).split()).lower(), o.language or ""))
    return pairs


_VERSIONS = None


def versions(ref) -> Versions:
    global _VERSIONS
    if _VERSIONS is None:
        _VERSIONS = Versions(ref)
    return _VERSIONS


# --------------------------------------------------------------------------- GitHub helpers (no API needed)
def _http(url: str, limit: int = 2_000_000, timeout: int = 20) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "pmdco-checker"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(limit).decode("utf-8", errors="replace")
    except Exception:
        return None


def _raw(owner, repo, ref, path, limit=2_000_000):
    return _http(f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}", limit)


def _ls_remote(owner, repo) -> tuple[list[str], str | None]:
    """Tags and default branch via git (not rate-limited like the GitHub API)."""
    url = f"https://github.com/{owner}/{repo}.git"
    try:
        tags = subprocess.run(["git", "ls-remote", "--tags", "--refs", url], capture_output=True, text=True,
                              timeout=30, env={"GIT_TERMINAL_PROMPT": "0", "PATH": "/usr/bin:/bin"})
        head = subprocess.run(["git", "ls-remote", "--symref", url, "HEAD"], capture_output=True, text=True,
                              timeout=30, env={"GIT_TERMINAL_PROMPT": "0", "PATH": "/usr/bin:/bin"})
    except Exception:
        return [], None
    if tags.returncode:
        return [], None
    names = [l.split("refs/tags/", 1)[1] for l in tags.stdout.splitlines() if "refs/tags/" in l]
    m = re.search(r"ref: refs/heads/(\S+)\s+HEAD", head.stdout)
    return names, (m.group(1) if m else None)


def _commit_date(owner, repo, ref) -> str | None:
    """Date of the commit behind a ref (one GitHub API call; optional)."""
    txt = _http(f"https://api.github.com/repos/{owner}/{repo}/commits/{ref}", limit=200_000)
    try:
        return json.loads(txt)["commit"]["committer"]["date"][:10]
    except Exception:
        return None


def _find_odk_config(owner, repo, ref, id_candidates) -> tuple[str | None, str | None]:
    """Locate src/ontology/<id>-odk.yaml; returns (path, text)."""
    for oid in id_candidates:
        path = f"src/ontology/{oid}-odk.yaml"
        txt = _raw(owner, repo, ref, path)
        if txt and "import_group" in txt or (txt and "export_formats" in txt):
            return path, txt
    # fall back to the GitHub API tree listing (one call)
    listing = _http(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{ref}?recursive=1", limit=5_000_000)
    try:
        for e in json.loads(listing).get("tree", []):
            if re.fullmatch(r"src/ontology/[^/]+-odk\.ya?ml", e["path"]):
                return e["path"], _raw(owner, repo, ref, e["path"])
    except Exception:
        pass
    return None, None


def _pmdco_product(cfg_text: str) -> dict | None:
    """The PMDco entry of an ODK configuration (import_group.products)."""
    try:
        cfg = yaml.safe_load(cfg_text) or {}
    except Exception:
        return None
    for prod in ((cfg.get("import_group") or {}).get("products") or []):
        src = str(prod.get("mirror_from") or prod.get("base_iri") or "")
        if prod.get("id") in ("pmdco", "pmd", "co") or "w3id.org/pmd/co" in src or "core-ontology" in src:
            return {"id": prod.get("id"), "mirror_from": src or None, "module_type": prod.get("module_type")}
    return {"id": None, "mirror_from": None, "missing": True}


def interpret_source(src: str | None) -> dict:
    """What a mirror_from / import IRI says about the PMDco version."""
    if not src:
        return {"version": None, "kind": "none", "text": "no PMDco source given"}
    m = VERSIONED.search(src) or re.search(r"core-ontology/(?:refs/tags/)?v(\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?)/", src)
    if m:
        return {"version": m.group(1), "kind": "versioned", "text": f"versioned source: {src}"}
    if re.search(r"refs/heads/|/main/|/master/|/develop", src):
        return {"version": None, "kind": "branch", "text": f"a development branch, not a release: {src}"}
    return {"version": None, "kind": "latest", "text": f"unversioned source (the release current at build time): {src}"}


def release_at(day: str | None) -> str | None:
    if not day:
        return None
    done = [v for v, d in RELEASES.items() if d <= day]
    return max(done, key=version_key) if done else None


def _match_tag(tags: list[str], version_info: str, version_iri: str) -> str | None:
    wanted = set()
    for v in (version_info, *re.findall(r"(?:/|^)v?(\d+\.\d+\.\d+[\w.-]*|\d{4}-\d{2}-\d{2})(?:/|$)", version_iri or "")):
        if v:
            v = v.strip()
            wanted |= {v, f"v{v}", v.lstrip("v")}
    for t in tags:
        if t in wanted:
            return t
    return None


# --------------------------------------------------------------------------- the detection
def detect(path: Path, ref, src_url: str = "", repo_override: str = "", final_url: str = "",
           progress=lambda msg: None) -> dict:
    t0 = time.time()
    V = versions(ref)
    progress("Reading the file")
    g, how = load(path)
    onts = [o for o in g.subjects(RDF.type, OWL.Ontology) if isinstance(o, URIRef)]
    own_ont = next((o for o in onts if str(o).rstrip("/") != PMD.rstrip("/")), None)
    pmd_ont = next((o for o in onts if str(o).rstrip("/") == PMD.rstrip("/")), None)
    head = {
        "file": path.name, "read_as": how, "triples": len(g),
        "ontology_iri": str(own_ont or ""), "title": str((g.value(own_ont, DCTERMS.title) or label_of(g, own_ont)
                                                           or "")) if own_ont else "",
        "version_iri": str(g.value(own_ont, OWL.versionIRI) or "") if own_ont else "",
        "version_info": str(g.value(own_ont, OWL.versionInfo) or "") if own_ont else "",
    }
    evidence = []

    def add(kind, method, version, strength, source, detail, rng=None):
        evidence.append({"kind": kind, "method": method, "version": version, "range": rng, "strength": strength,
                         "source": source, "detail": detail})

    # ---- declared in the file
    progress("Looking for PMDco versions stated in the file")
    if pmd_ont is not None:
        vi = g.value(pmd_ont, OWL.versionIRI)
        m = VERSIONED.search(str(vi or ""))
        if m:
            add("declared", "Header of the bundled PMDco copy", m.group(1), "strong", "owl:versionIRI of "
                "https://w3id.org/pmd/co/ in the file", f"The file contains the PMDco ontology header with {vi}.")
    seen = set()
    for s, p, o in g:
        for x in (o,):
            m = VERSION_IRI.match(str(x)) if isinstance(x, URIRef) else None
            if not m or s == pmd_ont or is_pmd(s) or (str(p), m.group(1)) in seen:
                continue
            seen.add((str(p), m.group(1)))
            pname = str(p).split("#")[-1].split("/")[-1]
            strong = p in (OWL.imports,) or pname in ("source", "wasDerivedFrom", "isBasedOn")
            add("declared", f"Versioned PMDco IRI ({pname})", m.group(1), "strong" if strong else "medium",
                f"{s.n3() if isinstance(s, URIRef) else '[…]'} {pname} {x}",
                f"The file refers to PMDco {m.group(1)} via {pname}.")

    # ---- derived from the content
    progress("Comparing the file's PMDco axioms and annotations with every PMDco version")
    keys = pmd_axiom_keys(g)
    ann = _annotation_pairs(g)
    used = {str(x) for t in g for x in t if is_pmd(x) and re.fullmatch(r"PMD_\d{7}", str(x)[len(PMD):])}
    fp = {}
    for v in V.order:
        d = V.data[v]
        fp[v] = {
            "axioms_shared": len(keys & d["axioms"]), "axiom_share": round(len(keys & d["axioms"]) / len(keys), 3) if keys else None,
            "annotations_shared": len(ann & d["annotations"]),
            "annotation_share": round(len(ann & d["annotations"]) / len(ann), 3) if ann else None,
            "missing_terms": sorted(t for t in used if URIRef(t) not in d["terms"]),
            "deprecated_terms": sorted(t for t in used if URIRef(t) in d["deprecated"]),
        }

    def best(field, minimum):
        vals = {v: fp[v][field] for v in V.order if fp[v][field] is not None}
        if not vals or max(vals.values()) == 0:
            return None
        top = max(vals.values())
        hits = [v for v in V.order if vals.get(v) is not None and vals[v] >= top - 0.02]
        return hits, top

    if len(keys) >= 20:
        b, top = best("axiom_share", 20)
        add("derived", "Axiom fingerprint of the bundled PMDco copy", " / ".join(b), "strong" if top >= 0.9 else "medium",
            f"{len(keys)} axioms about PMDco terms in the file",
            f"{top:.0%} of them occur in PMDco {' / '.join(b)} (best match among {len(V.order)} PMDco 3.x versions).")
    elif keys:
        add("derived", "Axiom fingerprint of the bundled PMDco copy", None, "weak", f"{len(keys)} axioms",
            "Too few axioms about PMDco terms to tell versions apart.")
    if len(ann) >= 20:
        b, top = best("annotation_share", 20)
        add("derived", "Label and definition fingerprint", " / ".join(b), "strong" if top >= 0.9 else "medium",
            f"{len(ann)} labels and definitions of PMDco terms in the file",
            f"{top:.0%} of them are worded exactly as in PMDco {' / '.join(b)}.")
    if used:
        ok = [v for v in V.order if not fp[v]["missing_terms"]]
        rng = _range_text(ok, V.order)
        add("derived", "Range of versions containing every PMDco term used", None,
            "medium" if ok else "weak", f"{len(used)} PMDco terms (PMD_…) occur in the file",
            (f"All of them exist in {rng}." if ok else
             "No PMDco 3.x version contains all of them: " + _closest(fp, V.order)), rng=ok)
    else:
        add("derived", "Range of versions containing every PMDco term used", None, "weak", "",
            "The file uses no PMDco 3.x term (PMD_…).", rng=[])

    # ---- repository (GitHub + ODK only)
    repo = _repo_evidence(g, own_ont, head, src_url, repo_override, path, add, progress, final_url)

    conclusion = _conclude(evidence, V.order)
    progress("Checking how well the PMDco version can be detected")
    own_use = _own_pmd_terms(g, ref)
    recs = recommendations(g, own_ont, head, repo, evidence, conclusion, fp, V, own_use, src_url, final_url)
    return {"head": head, "evidence": evidence, "fingerprints": fp, "repo": repo, "conclusion": conclusion,
            "recommendations": recs, "own_pmdco_terms": sorted(own_use),
            "versions_known": V.order, "pmdco_terms_used": len(used), "seconds": round(time.time() - t0, 1)}


def _range_text(ok: list, order: list) -> str:
    if not ok:
        return "none"
    if len(ok) == len(order):
        return f"every PMDco 3.x version ({order[0]} to {order[-1]})"
    idx = [order.index(v) for v in ok]
    if idx == list(range(idx[0], idx[-1] + 1)):
        return f"PMDco {ok[0]} to {ok[-1]}" if len(ok) > 1 else f"PMDco {ok[0]} only"
    return "PMDco " + ", ".join(ok)


def _closest(fp, order) -> str:
    v = min(order, key=lambda x: (len(fp[x]["missing_terms"]), -order.index(x)))
    n = len(fp[v]["missing_terms"])
    return f"closest is PMDco {v} with {n} missing term{'s' if n != 1 else ''}."


def _repo_evidence(g, own_ont, head, src_url, repo_override, path, add, progress, final_url="") -> dict:
    info = {"url": None, "found_via": None, "odk": False, "notes": []}
    owner = repo = ref_from_url = None
    sources = ([(repo_override, "entered on the form")] if repo_override else []) + [(src_url, "upload URL")]
    if final_url and final_url != src_url:
        sources.append((final_url, f"the address the URL redirects to ({final_url})"))
    for url, via in sources:
        if not url:
            continue
        m = RAW.match(url) or BLOB.match(url)
        if m:
            owner, repo, ref_from_url = m.group(1), m.group(2), m.group(3)
        else:
            m = GITHUB.match(url) or PAGES.match(url)  # <owner>.github.io/<repo> is served from that repository
            if m:
                owner, repo = m.group(1), m.group(2)
        if owner:
            info["found_via"] = via
            break
    if not owner and own_ont is not None:
        for p in REPO_PREDICATES:
            for o in g.objects(own_ont, URIRef(p)):
                m = GITHUB.match(str(o))
                if m:
                    owner, repo = m.group(1), m.group(2)
                    info["found_via"] = f"{p.split('#')[-1].split('/')[-1]} in the ontology header"
                    break
            if owner:
                break
    if not owner:
        info["notes"].append("No GitHub repository is named in the file (e.g. doap:repository), so no repository "
                             "information was used. Name it in the ontology header, or check the file via its GitHub link (raw or "
                             "blob URL), which identifies the repository and tag.")
        return info
    info["url"] = f"https://github.com/{owner}/{repo}"
    progress(f"Reading the tags of {owner}/{repo}")
    tags, default = _ls_remote(owner, repo)
    if default is None and not tags:
        info["notes"].append(f"The repository {info['url']} could not be read (private, renamed or offline).")
        return info
    info["default_branch"], info["tags"] = default, tags
    ids = []
    for cand in (Path(path.name).stem, Path(src_url.split("?")[0]).stem if src_url else "",
                 head["ontology_iri"].rstrip("/").split("/")[-1], *[s for s in head["ontology_iri"].split("/") if s]):
        c = re.sub(r"(-full|-base|-simple|-minimal)$", "", re.sub(r"\.(owl|ttl|rdf|ofn|owx)$", "", cand or ""))
        if c and c not in ids and re.fullmatch(r"[A-Za-z][\w.-]{0,40}", c):
            ids.append(c)
    progress(f"Looking for an ODK configuration in {owner}/{repo}")
    tag = ref_from_url if ref_from_url in tags else _match_tag(tags, head["version_info"], head["version_iri"])
    ref = tag or ref_from_url or default
    cfg_path, cfg = _find_odk_config(owner, repo, ref, ids)
    if not cfg and ref != default:
        cfg_path, cfg = _find_odk_config(owner, repo, default, ids)
    if not cfg:
        info["notes"].append(f"{info['url']} is not built with the Ontology Development Kit (no src/ontology/*-odk.yaml "
                             "found), so no repository information was used.")
        return info
    info.update(odk=True, config_path=cfg_path, ref=ref, ref_is_tag=bool(tag), matched_tag=tag,
                ref_reason=("the tag in the upload URL" if ref_from_url and ref_from_url == tag else
                            f"the tag matching the ontology version '{head['version_info'] or head['version_iri']}'"
                            if tag else f"the default branch '{default}' (no tag matches the ontology version "
                            f"'{head['version_info'] or head['version_iri'] or 'not stated'}')"))
    prod = _pmdco_product(cfg)
    src = interpret_source((prod or {}).get("mirror_from"))
    info["pmdco_product"], info["interpretation"] = prod, src
    where = f"{cfg_path} at {'tag' if tag else 'branch'} {ref}"
    if prod is None or prod.get("missing"):
        info["notes"].append(f"The ODK configuration ({where}) has no PMDco import.")
    elif src["kind"] == "versioned":
        add("declared", "ODK configuration (mirror_from of the PMDco import)", src["version"],
            "strong" if tag else "medium", where,
            f"The PMDco import is mirrored from {prod['mirror_from']}." + ("" if tag else
            " This is the current development state, not a release tag."))
    else:
        day = _commit_date(owner, repo, ref) if src["kind"] == "latest" else None
        guess = release_at(day)
        add("declared", "ODK configuration (mirror_from of the PMDco import)", guess, "weak", where,
            f"The PMDco import uses {src['text']}." + (f" The {'tag' if tag else 'branch'} was committed on {day}; "
            f"the PMDco release current then was {guess}." if guess else " The PMDco version cannot be read from it."))
    # PMDco imported directly in the edit file (ODK repos that do not use import_group for PMDco)
    try:
        cfg_id = (yaml.safe_load(cfg) or {}).get("id")
    except Exception:
        cfg_id = None
    info["cfg_id"], info["owner"], info["repo"], info["id_candidates"] = cfg_id, owner, repo, ids
    for oid in dict.fromkeys([cfg_id, *ids]):
        if not oid:
            continue
        for ext in ("owl", "ofn", "omn", "obo"):
            edit = _raw(owner, repo, ref, f"src/ontology/{oid}-edit.{ext}", limit=3_000_000)
            if not edit:
                continue
            found = sorted(set(re.findall(r"(?:Import\(<|owl:imports\s+rdf:resource=\"|owl:imports\s+<)"
                                          r"(https?://w3id\.org/pmd/co[^>\"]*)", edit)))
            for imp in found:
                src_i = interpret_source(imp)
                note = (" '-dev' marks a development state, not a release." if "-dev" in imp else "")
                add("declared", "PMDco import in the edit file", src_i["version"],
                    ("medium" if "-dev" in imp else "strong") if src_i["version"] and tag else "medium" if src_i["version"] else "weak",
                    f"src/ontology/{oid}-edit.{ext} at {'tag' if tag else 'branch'} {ref}",
                    f"The edit file imports {imp}." + note)
            break
        else:
            continue
        break
    # the import module itself
    mod = _raw(owner, repo, ref, "src/ontology/imports/pmdco_import.owl", limit=60_000)
    if mod:
        found = sorted(set(VERSIONED.findall(mod)))
        if found:
            add("declared", "Header of the PMDco import module", " / ".join(found), "medium",
                f"src/ontology/imports/pmdco_import.owl at {ref}",
                f"The extracted PMDco module names PMDco {' / '.join(found)} as its source.")
    # history: PMDco version declared at each tag
    progress(f"Reading the ODK configuration at every tag of {owner}/{repo}")
    def at_tag(t):
        txt = _raw(owner, repo, t, cfg_path, limit=500_000)
        p = _pmdco_product(txt) if txt else None
        src, via = (p or {}).get("mirror_from"), "ODK configuration"
        if txt and not src and cfg_id:  # PMDco imported in the edit file instead
            for ext in ("owl", "ofn"):
                edit = _raw(owner, repo, t, f"src/ontology/{cfg_id}-edit.{ext}", limit=3_000_000)
                m = re.search(r"(?:Import\(<|owl:imports\s+rdf:resource=\"|owl:imports\s+<)(https?://w3id\.org/pmd/co[^>\"]*)",
                              edit or "")
                if m:
                    src, via = m.group(1), "edit file"
                    break
        return {"tag": t, "mirror_from": src, "via": via if src else None,
                "version": interpret_source(src)["version"] if src else None, "config_found": bool(txt)}
    recent = sorted(tags, key=lambda t: version_key(t.lstrip("v")), reverse=True)[:40]
    with ThreadPoolExecutor(max_workers=8) as ex:
        info["history"] = list(ex.map(at_tag, recent))
    return info


def _conclude(evidence: list, order: list) -> dict:
    rank = {"strong": 3, "medium": 2, "weak": 1}
    declared = sorted([e for e in evidence if e["kind"] == "declared" and e["version"]],
                      key=lambda e: -rank[e["strength"]])
    derived = sorted([e for e in evidence if e["kind"] == "derived" and e["version"]],
                     key=lambda e: -rank[e["strength"]])
    rng = next((e["range"] for e in evidence if e["range"] is not None), None)
    out = {"declared": declared[0]["version"] if declared else None,
           "declared_by": declared[0]["method"] if declared else None,
           "derived": derived[0]["version"] if derived else None,
           "derived_by": derived[0]["method"] if derived else None,
           "range": rng, "conflicts": []}
    norm = lambda v: {base_version(x) for x in (v or "").split(" / ") if x}
    dv = norm(out["declared"])
    for e in declared[1:]:
        if e["version"] and not dv & norm(e["version"]):
            out["conflicts"].append(f"{e['method']} says {e['version']}, {out['declared_by']} says {out['declared']}.")
    if dv and out["derived"] and not dv & norm(out["derived"]):
        out["conflicts"].append(f"Declared {out['declared']} ({out['declared_by']}), but the content matches "
                                f"{out['derived']} best ({out['derived_by']}).")
    if dv and rng and not dv & {base_version(x) for x in rng}:
        out["conflicts"].append(f"Declared {out['declared']}, but the PMDco terms the ontology uses only all exist in "
                                f"{rng[0]}{' to ' + rng[-1] if len(rng) > 1 else ''}.")
    if rng == [] and any(e["method"].startswith("Range") and "No PMDco" in e["detail"] for e in evidence):
        out["conflicts"].append("The ontology uses PMDco terms that no single PMDco 3.x version contains together "
                                "(see the range of versions below).")
    if out["declared"] and out["derived"] and not dv & norm(out["derived"]) \
            and declared[0]["strength"] != "strong" and derived[0]["strength"] == "strong":
        # a declaration not read at a release tag (e.g. the current branch) loses against clear content evidence
        out["answer"], out["basis"] = out["derived"], "derived"
        out["conflicts"].append(f"The declaration ({out['declared_by']}) was not read at a release tag of this "
                                f"version, so the content ({out['derived']}) was given precedence.")
    elif out["declared"]:
        out["answer"], out["basis"] = out["declared"], "declared"
    elif out["derived"]:
        out["answer"], out["basis"] = out["derived"], "derived"
    elif rng:
        out["answer"], out["basis"] = (f"{rng[0]} to {rng[-1]}" if len(rng) > 1 else rng[0]), "range"
    else:
        out["answer"], out["basis"] = None, "none"
    return out


# --------------------------------------------------------------------------- recommendations
def _own_pmd_terms(g: Graph, ref) -> set:
    """PMDco terms the ontology's own content refers to (its bundled PMDco copy removed)."""
    from .analysis import usage
    from .owl import strip_bundled
    own = Graph()
    for t in g:
        own.add(t)
    strip_bundled(own, ref.terms, ref.known)
    return {str(i) for i in usage(own) if re.fullmatch(r"PMD_\d{7}", str(i)[len(PMD):])}


def _probe(url: str, accept: str | None) -> tuple[int | None, str, str]:
    """(status, content type, final URL) of a GET request with the given Accept header (None = no header)."""
    headers = {"User-Agent": "pmdco-checker"}
    if accept:
        headers["Accept"] = accept
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as r:
            r.read(2048)
            return r.status, (r.headers.get("Content-Type") or "").split(";")[0].strip().lower(), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, "", getattr(e, "url", url)
    except Exception as e:
        return None, "", str(e)[:120]


def _fetch_version(url: str, accept: str) -> tuple:
    """GET url with one RDF media type; returns (status, content type, final URL, owl:versionIRI found or None)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "pmdco-checker", "Accept": accept})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read(40_000_000)
            ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            fin = r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, "", getattr(e, "url", url), None
    except Exception as e:
        return None, "", str(e)[:120], None
    fmt = {"text/turtle": "turtle", "application/rdf+xml": "xml", "application/ld+json": "json-ld"}.get(ct)
    for f in dict.fromkeys([fmt, "xml", "turtle", "json-ld"]):
        try:
            g = Graph().parse(data=data, format=f)
            vi = [str(v) for o in g.subjects(RDF.type, OWL.Ontology) for v in g.objects(o, OWL.versionIRI)
                  if "pmd/co" not in str(o).rstrip("/")[-8:]]
            return 200, ct, fin, (vi[0] if vi else None)
        except Exception:
            continue
    return 200, ct, fin, None


RDF_CTYPES = {"text/turtle", "application/rdf+xml", "application/ld+json", "application/n-triples", "text/n3",
              "application/owl+xml", "application/xml", "text/xml", "application/octet-stream", "text/plain"}


# titles by result: (fulfilled, not fulfilled); points that do not apply keep the recommendation as title
TITLES = {
    1: ("The repository is named in the ontology header", "The repository is not named in the ontology header"),
    2: ("Every published version has a Git tag or GitHub release",
        "Not every published version has a Git tag or GitHub release"),
    3: ("Tags are named after the version (v + owl:versionInfo)",
        "Tags are not named after the version (v + owl:versionInfo)"),
    4: ("owl:versionIRI and owl:versionInfo are set consistently",
        "owl:versionIRI and owl:versionInfo are missing or inconsistent"),
    5: ("The ODK configuration uses a versioned PMDco IRI", "The ODK configuration does not use a versioned PMDco IRI"),
    6: ("The release imports a released PMDco version", "The release imports a development state of PMDco"),
    9: ("All PMDco terms used exist in the declared version", "Not all PMDco terms used exist in the declared version"),
    10: ("The bundled PMDco copy matches the declared version",
         "The bundled PMDco copy does not match the declared version"),
    11: ("No deprecated PMDco terms are used", "Deprecated PMDco terms are used"),
    12: ("w3id redirects work for every request", "w3id redirects do not work for every request"),
    13: ("The version IRI resolves to that release", "The version IRI does not resolve to that release"),
}


def recommendations(g, own_ont, head, repo, evidence, conc, fp, V, own_use, src_url, final_url) -> list[dict]:
    recs = []

    def rec(rid, group, title, status, finding, fix="", details=None, need=""):
        if status in ("ok", "fail") and rid in TITLES:
            title = TITLES[rid][status == "fail"]
        recs.append({"id": rid, "group": group, "title": title, "status": status, "finding": finding, "fix": fix,
                     "why": WHY.get(rid, ""), "details": details or [], "need": need})

    repo_url = repo.get("url")
    vinfo, viri = head["version_info"], head["version_iri"]
    ont = head["ontology_iri"]
    answer = (conc.get("declared") or conc.get("derived") or "").split(" / ")[0]
    answer = answer if answer in V.data else (conc.get("derived") or "").split(" / ")[0]

    # 1 doap:repository
    has_doap = own_ont is not None and any(GITHUB.match(str(o)) for o in
                                           g.objects(own_ont, URIRef("http://usefulinc.com/ns/doap#repository")))
    if has_doap:
        rec(1, "Repository and releases", "Name the repository in the ontology header", "ok",
            "The header has doap:repository.")
    else:
        rec(1, "Repository and releases", "Name the repository in the ontology header", "fail",
            "The header has no doap:repository pointing to the source repository"
            + (f"; it was found via {repo.get('found_via')} instead." if repo_url else "."),
            f"<{ont or 'ONTOLOGY-IRI'}> doap:repository <{repo_url or 'https://github.com/OWNER/REPO'}> .\n"
            "# prefix doap: <http://usefulinc.com/ns/doap#>")
    # 2 tag for this version / 3 tag name = v + versionInfo
    tags = repo.get("tags")
    if not repo_url or tags is None:
        rec(2, "Repository and releases", "Create a Git tag or GitHub release for every published version", "na",
            "No repository is known, so tags could not be checked.")
        rec(3, "Repository and releases", "Name tags after the version: v + owl:versionInfo", "na",
            "No repository is known, so tags could not be checked.")
    else:
        tag = repo.get("matched_tag")
        if tag:
            rec(2, "Repository and releases", "Create a Git tag or GitHub release for every published version", "ok",
                f"Tag {tag} matches this version.")
        else:
            rec(2, "Repository and releases", "Create a Git tag or GitHub release for every published version", "fail",
                f"No tag of {repo_url} matches the version of this file ({vinfo or viri or 'not stated'})."
                + (f" Existing tags: {', '.join(sorted(tags)[-8:])}." if tags else " The repository has no tags."),
                f"git tag {(vinfo if vinfo.startswith('v') else 'v' + vinfo) if vinfo else 'vVERSION'} && "
                f"git push origin {(vinfo if vinfo.startswith('v') else 'v' + vinfo) if vinfo else 'vVERSION'}"
                "\n# or create a GitHub release with this tag")
        want_tag = vinfo if vinfo.startswith("v") else f"v{vinfo}"
        if not vinfo:
            rec(3, "Repository and releases", "Name tags after the version: v + owl:versionInfo", "na",
                "The file has no owl:versionInfo (see the next point).")
        elif tag in (f"v{vinfo}", vinfo):
            rec(3, "Repository and releases", "Name tags after the version: v + owl:versionInfo", "ok",
                f"Tag {tag} matches owl:versionInfo '{vinfo}'.")
        else:
            rec(3, "Repository and releases", "Name tags after the version: v + owl:versionInfo", "fail",
                f"owl:versionInfo is '{vinfo}'" + (f", but the matching tag is called {tag}." if tag else
                f", and no tag is called {want_tag}."),
                f"owl:versionInfo \"{vinfo}\" → tag {want_tag}")
    # 4 versionIRI + versionInfo consistent
    if not vinfo or not viri:
        missing = " and ".join(x for x, v in (("owl:versionIRI", viri), ("owl:versionInfo", vinfo)) if not v)
        rec(4, "Repository and releases", "Set owl:versionIRI and owl:versionInfo consistently", "fail",
            f"The header has no {missing}.",
            f"<{ont or 'ONTOLOGY-IRI'}> owl:versionIRI <{(ont or 'ONTOLOGY-IRI').rstrip('/')}/VERSION> ;\n"
            f"    owl:versionInfo \"VERSION\" .")
    elif vinfo.lstrip("v") in viri:
        rec(4, "Repository and releases", "Set owl:versionIRI and owl:versionInfo consistently", "ok",
            f"owl:versionIRI {viri} contains owl:versionInfo '{vinfo}'.")
    else:
        rec(4, "Repository and releases", "Set owl:versionIRI and owl:versionInfo consistently", "fail",
            f"owl:versionInfo '{vinfo}' does not appear in owl:versionIRI {viri}.",
            "Use the same version string in both, e.g. versionIRI …/releases/2026-05-11/… with versionInfo \"2026-05-11\".")

    # 5 versioned mirror_from
    interp = repo.get("interpretation") or {}
    prod = repo.get("pmdco_product") or {}
    if not repo.get("odk"):
        rec(5, "Declaring the PMDco basis", "Use a versioned PMDco IRI in the ODK configuration", "na",
            "Only applies to repositories built with the Ontology Development Kit; none was found.")
    elif prod.get("missing") or not prod:
        rec(5, "Declaring the PMDco basis", "Use a versioned PMDco IRI in the ODK configuration", "na",
            f"The ODK configuration ({repo.get('config_path')}) has no PMDco import.")
    elif interp.get("kind") == "versioned":
        rec(5, "Declaring the PMDco basis", "Use a versioned PMDco IRI in the ODK configuration", "ok",
            f"mirror_from: {prod.get('mirror_from')}")
    else:
        rec(5, "Declaring the PMDco basis", "Use a versioned PMDco IRI in the ODK configuration", "fail",
            f"mirror_from is {prod.get('mirror_from')}, which does not name a PMDco version; the version can only be "
            "guessed from the commit date.",
            f"# {repo.get('config_path')}\nimport_group:\n  products:\n    - id: pmdco\n"
            f"      mirror_from: https://w3id.org/pmd/co/{answer or 'X.Y.Z'}")
    # 6 no development states
    dev = [e for e in evidence if e["kind"] == "declared" and e["version"] and re.search(r"-(dev|snapshot)", e["version"])]
    if interp.get("kind") == "branch":
        dev.append({"detail": f"mirror_from points to a branch: {prod.get('mirror_from')}"})
    if dev:
        rec(6, "Declaring the PMDco basis", "Do not import development states of PMDco in a release", "fail",
            " ".join(e["detail"] for e in dev),
            f"Import a released version instead, e.g. https://w3id.org/pmd/co/{base_version(answer) or 'X.Y.Z'}")
    elif any(e["kind"] == "declared" for e in evidence):
        rec(6, "Declaring the PMDco basis", "Do not import development states of PMDco in a release", "ok",
            "The declared PMDco source is a released version.")
    else:
        rec(6, "Declaring the PMDco basis", "Do not import development states of PMDco in a release", "na",
            "No PMDco source is declared.")

    # 9 terms exist in the declared version
    target = conc.get("declared") or conc.get("derived")
    cands = [v for v in (target or "").split(" / ") if v]
    tv = next((v for v in cands + [base_version(c) for c in cands] if v in V.data), None)
    if not own_use:
        rec(9, "Content consistent with the declaration", "Use only PMDco terms that exist in the declared version",
            "na", "The ontology's own content refers to no PMDco 3.x term.")
    elif not tv:
        rec(9, "Content consistent with the declaration", "Use only PMDco terms that exist in the declared version",
            "na", "No PMDco version could be determined to check against.")
    else:
        missing = sorted(t for t in own_use if URIRef(t) not in V.data[tv]["terms"])
        nowhere = [t for t in missing if not any(URIRef(t) in d["terms"] for d in V.data.values())]
        if missing:
            rec(9, "Content consistent with the declaration", "Use only PMDco terms that exist in the declared version",
                "fail", f"{len(missing)} PMDco term(s) used by the ontology do not exist in PMDco {tv}: "
                + ", ".join(t.split("/")[-1] for t in missing[:12]) + ("…" if len(missing) > 12 else "")
                + (f". {len(nowhere)} of them exist in no PMDco 3.x version at all (unreleased or self-minted IDs)."
                   if nowhere else "."),
                "Replace them with terms of the declared version, or get new terms released in PMDco first.")
        else:
            rec(9, "Content consistent with the declaration", "Use only PMDco terms that exist in the declared version",
                "ok", f"All {len(own_use)} PMDco terms the ontology uses exist in PMDco {tv}.")
    # 10 bundled copy matches declaration
    if conc.get("declared") and conc.get("derived"):
        norm = lambda v: {base_version(x) for x in v.split(" / ")}
        if norm(conc["declared"]) & norm(conc["derived"]):
            rec(10, "Content consistent with the declaration", "The bundled PMDco copy matches the declared version",
                "ok", f"Declared {conc['declared']}, the bundled copy matches {conc['derived']}.")
        else:
            rec(10, "Content consistent with the declaration", "The bundled PMDco copy matches the declared version",
                "fail", f"Declared {conc['declared']}, but the bundled copy matches {conc['derived']}.",
                "sh run.sh make refresh-imports   # rebuild the PMDco import after changing mirror_from\n"
                "sh run.sh make prepare_release")
    else:
        rec(10, "Content consistent with the declaration", "The bundled PMDco copy matches the declared version", "na",
            "Needs both a declared version and a bundled PMDco copy.")
    # 11 deprecated terms
    if tv and own_use:
        dep = sorted(t for t in own_use if URIRef(t) in V.data[tv]["deprecated"])
        if dep:
            rec(11, "Content consistent with the declaration", "Replace deprecated PMDco terms", "fail",
                f"{len(dep)} PMDco term(s) used by the ontology are deprecated in PMDco {tv}: "
                + ", ".join(t.split("/")[-1] for t in dep[:12]) + ".",
                "Replace them with their successors (see owl:deprecated and IAO:0100001 'term replaced by').")
        else:
            rec(11, "Content consistent with the declaration", "Replace deprecated PMDco terms", "ok",
                f"None of the PMDco terms used is deprecated in PMDco {tv}.")
    else:
        rec(11, "Content consistent with the declaration", "Replace deprecated PMDco terms", "na",
            "No PMDco version or no PMDco terms to check.")

    # 12 / 13 w3id
    w3 = [u for u in dict.fromkeys((src_url, ont)) if u and "w3id.org/" in u]
    if not w3:
        rec(12, "Persistent identifiers (w3id)", "w3id redirects work for every request", "na",
            "Only applies to w3id-based IRIs; neither the ontology IRI nor the upload URL is one.")
    else:
        details, bad, works = [], False, {}
        for u in w3:
            for acc, label in ((None, "no Accept header"), ("text/turtle", "Turtle (text/turtle)"),
                               ("application/rdf+xml", "RDF/XML (application/rdf+xml)")):
                st, ct, fin = _probe(u, acc)
                ok = st == 200 and (not ct or ct in RDF_CTYPES)
                bad |= not ok
                if ok and acc:
                    works.setdefault(acc, fin)
                details.append(f"{'✓' if ok else '✗'} {u} requested with {label} → "
                               f"{('HTTP ' + str(st)) if st else 'no answer'}{(' ' + ct) if ct else ''}, ended at {fin}")
        if bad:
            fix = _htaccess_fix(w3[0], works)
            rec(12, "Persistent identifiers (w3id)", "w3id redirects work for every request", "fail",
                "Not every request ends at an ontology file. Results per request:", fix, details,
                need="Every request to the w3id address must end at an existing ontology file: requests for Turtle at "
                     "the Turtle file, requests for RDF/XML at the RDF/XML file, and requests without an Accept header "
                     "(as many tools send them) at one of the two, usually Turtle. Browsers may still get the HTML "
                     "documentation.")
        else:
            rec(12, "Persistent identifiers (w3id)", "w3id redirects work for every request", "ok",
                "Requests without Accept header, for Turtle and for RDF/XML all end at an ontology file.",
                details=details)
    if not viri or "w3id.org/" not in viri:
        rec(13, "Persistent identifiers (w3id)", "The version IRI resolves to that release", "na",
            "Only applies to w3id-based IRIs" + ("; the version IRI is not one." if viri else "; there is no version IRI."))
    else:
        details, bad = [], False
        for acc, label in (("text/turtle", "Turtle"), ("application/rdf+xml", "RDF/XML")):
            st, ct, fin, got = _fetch_version(viri, acc)
            if st != 200:
                details.append(f"✗ {label}: {('HTTP ' + str(st)) if st else 'no answer'}, ended at {fin}")
                bad = True
            elif got and got.rstrip("/") != viri.rstrip("/"):
                details.append(f"✗ {label}: delivers {fin}, but that file is version {got}")
                bad = True
            elif not got:
                details.append(f"✗ {label}: delivers {fin}, which states no owl:versionIRI")
                bad = True
            else:
                details.append(f"✓ {label}: delivers {fin}, which is this release")
        if bad:
            target = _release_file(repo)
            rule = _w3id_rule(viri, target or "https://raw.githubusercontent.com/OWNER/REPO/TAG/ONTOLOGY-full.owl")
            rec(13, "Persistent identifiers (w3id)", "The version IRI resolves to that release", "fail",
                f"{viri} should deliver exactly this release. Results:",
                rule + ("" if target else "\n# replace the target with the release file of this version"), details,
                need=f"A w3id rule that sends {viri} to the files of exactly this release, not to the latest version"
                     + (f". The release file at tag {repo.get('matched_tag')} exists: {target}" if target else
                        ", e.g. the file at the release tag or the file attached to the GitHub release") + ".")
        else:
            rec(13, "Persistent identifiers (w3id)", "The version IRI resolves to that release", "ok",
                f"{viri} delivers this release.", details=details)
    return recs


WHY = {
    1: "Often the ontology file is all a tool gets. If its header names the source repository, tools can go there and "
       "read what is not in the file: the release tags, the ODK configuration with the exact PMDco version, the "
       "history of earlier versions. Without it, the repository has to be guessed or entered by hand.",
    2: "A tag records exactly which state of the repository a release was built from. Tools use it to read the "
       "configuration that belongs to this release, instead of today's state, which may already use a newer PMDco.",
    3: "If the tag is named after the version in the file, a tool finds the right tag without guessing. Different "
       "spellings in different places (a date here, a number there) break that link.",
    4: "owl:versionIRI and owl:versionInfo are the standard places where tools read the version of an ontology. They "
       "should say the same thing, so the version can be matched with tags and release files.",
    5: "mirror_from tells ODK which PMDco to download when the ontology is built. With a version number in it, the "
       "configuration itself documents the PMDco version. Without one, it is whatever was current at build time and "
       "can only be guessed from dates.",
    6: "Development states keep changing and are not published. Nobody can later check against exactly the same "
       "PMDco, so comparisons with other ontologies become unreliable.",
    9: "If the ontology uses PMDco terms that the declared version does not contain, declaration and content disagree. "
       "Tools that load the declared PMDco cannot find these terms and report them as errors.",
    10: "The PMDco copy inside the file is what reasoners actually work with. If it belongs to a different version "
        "than the one declared, results depend on which of the two a tool trusts.",
    11: "Deprecated terms are scheduled for removal. Using them ties the ontology to older PMDco versions and makes "
        "the next upgrade harder.",
    12: "A w3id IRI is a permanent address. Tools ask it for the ontology in a machine-readable format: they send an "
        "Accept header such as text/turtle, or none at all. The w3id redirect rules decide where each request ends up. "
        "If some requests end at a missing file, tools fail to load the ontology even though it exists.",
    13: "The version IRI names one particular release. Tools that need exactly this version, for example to repeat a "
        "comparison later, look it up. It must lead to that release, not to whatever is newest today.",
}


def _exists(url: str) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "pmdco-checker"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def _w3id_path(iri: str) -> tuple[str, str]:
    """('pmd', 'tto/') for https://w3id.org/pmd/tto/ – the w3id folder and the path below it."""
    rest = iri.split("w3id.org/", 1)[1]
    folder, _, sub = rest.partition("/")
    return folder, sub


def _w3id_rule(iri: str, target: str, accept: str | None = None) -> str:
    folder, sub = _w3id_path(iri)
    pattern = "^" + re.escape(sub.rstrip("/")).replace("\\/", "/") + "/?$"
    cond = f"RewriteCond %{{HTTP_ACCEPT}} {accept}\n" if accept else ""
    return f"{cond}RewriteRule {pattern} {target} [R=303,L]"


def _htaccess_fix(iri: str, works: dict) -> str:
    """Example rules for github.com/perma-id/w3id.org/<folder>/.htaccess, using targets that exist."""
    folder, sub = _w3id_path(iri)
    base = next(iter(works.values()), "")
    base_dir = base.rsplit("/", 1)[0] + "/" if base else "https://OWNER.github.io/REPO/"
    ttl = works.get("text/turtle") or next((base_dir + n for n in ("ontology.ttl",) if _exists(base_dir + n)), None)
    rdf = works.get("application/rdf+xml") or next((base_dir + n for n in ("ontology.rdf", "ontology.owl", "ontology.xml")
                                                    if _exists(base_dir + n)), None)
    lines = [f"# in github.com/perma-id/w3id.org: {folder}/.htaccess (example; adapt to the existing rules)",
             "RewriteEngine on"]
    html = next((base_dir + n for n in ("index-en.html", "index.html") if _exists(base_dir + n)), None)
    if html:
        lines.append("# browsers get the documentation page")
        lines.append(_w3id_rule(iri, html, "text/html"))
    if ttl:
        lines.append(_w3id_rule(iri, ttl, "text/turtle"))
    if rdf:
        lines.append(_w3id_rule(iri, rdf, "application/rdf\\+xml"))
    lines.append("# everything else, including requests without an Accept header:")
    lines.append(_w3id_rule(iri, ttl or rdf or base_dir + "ontology.ttl"))
    if not rdf:
        lines.append("# no RDF/XML file was found next to the Turtle file; publish one or drop the RDF/XML rule")
    return "\n".join(lines)


def _release_file(repo: dict) -> str | None:
    """URL of the ontology file at the matched release tag, if it exists."""
    owner, name, tag = repo.get("owner"), repo.get("repo"), repo.get("matched_tag")
    if not (owner and name and tag):
        return None
    ids = [i for i in dict.fromkeys([repo.get("cfg_id"), *(repo.get("id_candidates") or [])]) if i]
    for i in ids:
        for f in (f"{i}-full.owl", f"{i}-full.ttl", f"{i}.owl", f"{i}.ttl"):
            url = f"https://raw.githubusercontent.com/{owner}/{name}/{tag}/{f}"
            if _exists(url):
                return url
    return None
