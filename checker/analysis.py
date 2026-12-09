"""The check behind one upload: PMDco version compatibility and comparison with PMDco aligned ontologies."""
from __future__ import annotations

import json
import re
import time
import traceback
from collections import defaultdict
from pathlib import Path

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS

from .config import CACHE, DATA, PAIR_BASE, PMDCO_ARCHIVE, PMDCO_VERSIONS, UNRELEASED
from .owl import (BUILTIN, CLASS_OBJ, ENTITY, LIST_PREDS, PMD, REPLACED_BY, declare_missing, entity_kinds,
                  is_pmd, label_of, labels_by_entity, load, logical_keys, pmd_axiom_keys, strip_bundled,
                  strip_imports, _closure, canon, is_logical, annotation_index, is_assertion, LOGICAL, OBO, write_nt)
from .reasoner import NOTHING, THING, Hierarchy, classify

RANK = {"incoherent": 5, "broken": 4, "changes core": 3, "no pmdco": 2, "warnings": 2, "compatible": 1, "error": 6}


def prepare_own(path: Path, ref: "Reference", out_nt: Path, built_on: set | None = None) -> tuple:
    """Read a file and separate the ontology's own content from a bundled PMDco copy.
    built_on: the PMDco version(s) the ontology is built on, if known: then only their statements count as the bundled
    copy (see Reference.bundle_sets). Returns (full graph, own graph, metadata, list of human-readable steps);
    meta["_strip"] holds the detailed result of strip_bundled (with graph nodes; not serialisable, popped by run())."""
    full, how = load(path)
    steps = [f"Read {path.name} ({how}): {len(full)} triples."]
    strip_imports(full)
    onts = list(full.subjects(RDF.type, OWL.Ontology))
    o = next((x for x in onts if str(x).rstrip("/") != PMD.rstrip("/")), onts[0] if onts else None)
    meta = {
        "triples": len(full), "read_as": how, "ontology_iri": str(o or ""),
        "version_iri": str(full.value(o, OWL.versionIRI) or "") if o is not None else "",
        "version_info": str(full.value(o, OWL.versionInfo) or "") if o is not None else "",
        "title": str(full.value(o, DCTERMS.title) or label_of(full, o) or "") if o is not None else "",
        "pmdco_v1_terms": len({x for t in full for x in t if str(x).startswith("https://material-digital.de/pmdco/")}),
    }
    # which PMDco version does a bundled copy correspond to?
    keys = pmd_axiom_keys(full)
    match = {}
    for v, d in list(ref.versions.items()) + [(k, {"axioms": a}) for k, a in ref.archive_axioms.items()]:
        shared = len(keys & d["axioms"])
        match[v] = {"shared": shared, "only_in_file": len(keys - d["axioms"]),
                    "share": round(shared / len(keys), 3) if keys else 0}
    best = max((x["share"] for x in match.values()), default=0)
    bundled = ("none" if not keys else "undetermined" if len(keys) < 20 else
               " / ".join(v for v in match if match[v]["share"] >= best - 0.02))
    if not keys:
        steps.append("No bundled PMDco copy: the file contains no axioms about PMDco terms.")
    else:
        steps.append(f"Bundled PMDco copy: the file contains {len(keys)} axioms about PMDco terms; "
                     f"{best:.0%} of them occur in PMDco {bundled}, which is the best match among all PMDco 3.x "
                     f"versions (including alpha and rc versions).")
    own = Graph()
    for t in full:
        own.add(t)
    known, other, ann, ann_other = ref.bundle_sets(built_on)
    res = strip_bundled(own, ref.terms, known, other, ann, ann_other, ref.props)
    for x in res["other_version"]:
        x["versions"] = (ref.versions_with(key=x["key"]) if "key" in x else
                         ref.versions_with(ann=(x["s"], x["p"], (x["o"].n3(), getattr(x["o"], "language", None)))))
    # IRIs in the PMD namespace the file itself declares (before declarations for merely used terms are added)
    self_declared = sorted(str(x) for x in own.subjects(RDF.type, None) if is_pmd(x) and x not in ref.terms)
    added = declare_missing(own, ref.kind_hint)
    write_nt(own, out_nt)
    kept_pmd = [k for k in res["kept"] if is_pmd(URIRef(k["term"]))]
    kept_upper = [k for k in res["kept"] if not is_pmd(URIRef(k["term"]))]
    which = ("PMDco " + " / ".join(sorted(built_on)) + ", the version the ontology is built on,") if other is not None \
        else "some PMDco 3.x version"
    steps.append(f"Removed {res['removed']} statements that occur literally in {which} "
                 f"(annotations and axioms of PMDco terms, including the BFO/RO/IAO/OBI terms PMDco ships). "
                 f"Kept {len(kept_pmd)} own axioms about PMDco terms and {len(kept_upper)} own axioms about the "
                 f"upper-level terms PMDco ships"
                 + (f", and {res['anonymous_kept']} anonymous axioms over PMDco terms" if res["anonymous_kept"] else "")
                 + ": they occur in no PMDco version and are part of the reasoning."
                 + (f" Kept {len(res['assertions'])} own statements about PMDco individuals (reasoned with)."
                    if res["assertions"] else "")
                 + (f" Kept {len(res['other_version'])} statements that only other PMDco versions contain."
                    if res["other_version"] else "")
                 + (f" Kept {len(res['overrides'])} annotations that differ from PMDco's and "
                    f"{len(res['added'])} that PMDco does not have." if res["overrides"] or res["added"] else "")
                 + (f" Added {added} declarations for terms used but not declared." if added else ""))
    fmt = lambda k: {"term": k["term"], "label": ref.label(k["term"], full), "predicate": k["predicate"],
                     "value": k["value"][:200]}
    meta.update(bundled_pmdco=bundled, bundled_match=match, own_triples=len(own),
                removed_statements=res["removed"],
                own_axioms_on_pmdco=[fmt(k) for k in kept_pmd[:100]], own_axioms_on_pmdco_count=len(kept_pmd),
                own_axioms_on_upper=[fmt(k) for k in kept_upper[:100]], own_axioms_on_upper_count=len(kept_upper),
                own_pmd_namespace_terms=sorted(set(self_declared)), _strip=res)
    return full, own, meta, steps


# --------------------------------------------------------------------------- reference data (loaded once)
class Reference:
    def __init__(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        self.versions = {}
        self.terms, self.kind_hint, self.known = set(), {}, set()
        self.keys_by_version, self.ann_by_version, self._bundle = {}, {}, {}
        for v, path in PMDCO_VERSIONS:
            g = Graph().parse(path)
            nt = CACHE / f"pmdco-{v}.nt"
            if not nt.exists():
                write_nt(g, nt)
            kinds = entity_kinds(g)
            self.terms |= {s for s in g.subjects(RDF.type, None) if isinstance(s, URIRef)}
            for t in ENTITY:
                for s in g.subjects(RDF.type, t):
                    self.kind_hint.setdefault(s, t)
            self.keys_by_version[v] = logical_keys(g)
            self.known |= self.keys_by_version[v]
            self.ann_by_version[v] = annotation_index(g)
            self.versions[v] = {
                "graph": g, "nt": nt, "kinds": kinds, "classes": sum(1 for x in kinds if is_pmd(x) and "class" in kinds[x]),
                "deprecated": {s for s, o in g.subject_objects(OWL.deprecated) if str(o).lower() == "true"},
                "replaced_by": {s: o for s, o in g.subject_objects(REPLACED_BY)},
                "axioms": pmd_axiom_keys(g),
                "labels": labels_by_entity(g, {s for s in kinds if is_pmd(s)}),
            }
        # archive versions: their terms and axioms count as "PMDco" when removing a bundled copy
        self.archive_axioms, self.archive_paths = {}, {}
        for path in PMDCO_ARCHIVE:
            self.archive_paths[path.stem] = path
            g = Graph().parse(path)
            self.terms |= {s for s in g.subjects(RDF.type, None) if isinstance(s, URIRef)}
            for t in ENTITY:
                for s in g.subjects(RDF.type, t):
                    self.kind_hint.setdefault(s, t)
            self.archive_axioms[path.stem] = pmd_axiom_keys(g)
            self.keys_by_version[path.stem] = logical_keys(g)
            self.known |= self.keys_by_version[path.stem]
            self.ann_by_version[path.stem] = annotation_index(g)
        meta = json.loads((DATA / "aos" / "aos.json").read_text())
        self.aos = {}
        for name, m in meta.items():
            nt = DATA / "aos" / f"{name}.nt"
            if not nt.exists():  # newly added, not prepared yet (scripts/build_reference.py creates the file)
                continue
            g = Graph().parse(nt, format="nt")
            own = {s for s in g.subjects(RDF.type, None) if isinstance(s, URIRef) and s not in self.terms
                   and not is_pmd(s) and not str(s).startswith(BUILTIN)}
            onts = [str(o) for o in g.subjects(RDF.type, OWL.Ontology)]
            self.aos[name] = {**m, "nt": nt, "graph": g, "own": own, "ontology_iri": onts[0] if onts else "",
                              "labels": labels_by_entity(g, own)}
            self.aos[name]["namespaces"] = own_namespaces(str(onts[0]) if onts else "", own, g)

    def pmdco_label_index(self) -> dict:
        """normalised label → PMDco term (newest version that has it)."""
        out = {}
        for v in self.versions:
            for s_, ls in self.versions[v]["labels"].items():
                for l in ls:
                    out[l] = s_
        return out

    @property
    def props(self) -> set:
        return {x for x, t in self.kind_hint.items() if t in (OWL.ObjectProperty, OWL.DatatypeProperty)}

    def bundle_sets(self, built_on: set | None) -> tuple:
        """(known, other, ann, ann_other) for strip_bundled(): if the ontology is built on a known PMDco version, only
        that version's statements count as the bundled copy, and those of the other versions are reported; otherwise
        every version counts (other and ann_other are None)."""
        vs = tuple(sorted(v for v in (built_on or ()) if v in self.keys_by_version))
        if vs not in self._bundle:
            def merged(idx_list):
                out = defaultdict(set)
                for idx in idx_list:
                    for k, vals in idx.items():
                        out[k] |= vals
                return out
            if vs:
                known = set().union(*(self.keys_by_version[v] for v in vs))
                others = [v for v in self.keys_by_version if v not in vs]
                self._bundle[vs] = (known, self.known - known, merged(self.ann_by_version[v] for v in vs),
                                    merged(self.ann_by_version[v] for v in others))
            else:
                self._bundle[vs] = (self.known, None, merged(self.ann_by_version.values()), None)
        return self._bundle[vs]

    def versions_with(self, key=None, ann=None) -> list:
        """PMDco versions that contain a statement (logical key, or (subject, predicate, value, language))."""
        if key is not None:
            return [v for v, ks in self.keys_by_version.items() if key in ks]
        s_, p_, val = ann
        return [v for v, idx in self.ann_by_version.items() if val in idx.get((s_, p_), ())]

    def version_nt(self, v: str) -> Path | None:
        """N-Triples file of any known PMDco version (tested or archive), created on first use."""
        if v in self.versions:
            return self.versions[v]["nt"]
        src = self.archive_paths.get(v)
        if src is None:
            return None
        nt = CACHE / f"pmdco-{v}.nt"
        if not nt.exists():
            write_nt(Graph().parse(src), nt)
        return nt

    def label(self, iri, *extra) -> str:
        """The label of a term: PMDco's own label for PMDco terms (an ontology may override it), else the first found."""
        pmdco = [self.versions[v]["graph"] for v in reversed(list(self.versions))]
        for g in (pmdco + list(extra) if iri in self.terms else list(extra) + pmdco):
            l = label_of(g, iri)
            if l:
                return l
        return ""

    def describe(self) -> dict:
        return {"pmdco_versions": [{"version": v, "unreleased": v in UNRELEASED} for v in self.versions],
                "pair_base": PAIR_BASE,
                "aos": [{"id": k, "label": a["label"], "source": a["source"], "retrieved": a["retrieved"],
                         "release": a.get("release"), "release_date": a.get("release_date"),
                         "bundled_pmdco": a["bundled_pmdco"], "pmdco_version": a.get("pmdco_version"),
                         "pmdco_version_basis": a.get("pmdco_version_basis"),
                         "pmdco_compatible": a.get("pmdco_compatible"), "pmdco_fits": a.get("pmdco_fits"),
                         "pmdco_results": a.get("pmdco_results")} for k, a in self.aos.items()]}


_REF = None


def reference() -> Reference:
    global _REF
    if _REF is None:
        _REF = Reference()
    return _REF


# --------------------------------------------------------------------------- term usage
def usage(g: Graph) -> dict:
    """How the ontology uses each PMDco IRI."""
    ann = set(g.subjects(RDF.type, OWL.AnnotationProperty))
    u = defaultdict(lambda: {"as": set(), "logical": False})
    for s, p, o in g:
        if is_pmd(p) and p not in ann:
            u[p]["logical"] = True
            u[p]["as"].add("property (literal value)" if isinstance(o, Literal) else "property")
        if is_pmd(s) and p in (RDFS.subClassOf, OWL.equivalentClass):
            u[s]["as"].add("class"); u[s]["logical"] = True
        if not is_pmd(o):
            continue
        if (p == RDF.type and o not in ENTITY) or p in CLASS_OBJ or p in (RDFS.domain, RDFS.range):
            u[o]["as"].add("class"); u[o]["logical"] = True
        elif p in (OWL.onProperty, RDFS.subPropertyOf, OWL.inverseOf, OWL.equivalentProperty):
            u[o]["as"].add("property"); u[o]["logical"] = True
        elif p == RDF.first:
            u[o]["logical"] = True
        elif p != RDF.type:
            u[o]["as"].add("annotation value")
    for s, p, o in g:
        if p in LIST_PREDS and not isinstance(o, URIRef):
            for m in Collection(g, o):
                if is_pmd(m):
                    u[m]["as"].add("property" if p == OWL.propertyChainAxiom else "class")
    return u


def conflicts(kinds: set, used_as: set) -> set:
    bad = set()
    if "class" in kinds and used_as & {"property", "property (literal value)"}:
        bad.add("used as property")
    if kinds & {"object property", "datatype property", "annotation property"} and "class" in used_as:
        bad.add("used as class")
    if kinds == {"object property"} and "property (literal value)" in used_as:
        bad.add("object property with literal values")
    return bad


def hierarchy_changes(ref, own, base_runs: list, merge_runs: list) -> tuple[list, list]:
    """PMDco classes with new superclasses: present in every merge run, absent from every baseline run."""
    core, under = [], []
    rclasses = set.intersection(*(h.classes for h in base_runs))
    for c in sorted(rclasses):
        if not c.startswith(PMD) or any(c in h.unsat for h in merge_runs):
            continue
        anc_m = set.intersection(*(h.ancestors(c) for h in merge_runs))
        anc_r = set.union(*(h.ancestors(c) for h in base_runs))
        anc_new = anc_m - anc_r - {NOTHING}
        inside = sorted(anc_new & rclasses)
        outside = sorted(x for x in anc_new - rclasses if not x.startswith(PMD))
        if inside:
            core.append({"class": c, "label": ref.label(c), "new": [{"iri": x, "label": ref.label(x, own)}
                                                                    for x in inside[:6]], "count": len(inside)})
        if outside:
            under.append({"class": c, "label": ref.label(c), "new": [{"iri": x, "label": ref.label(x, own)}
                                                                     for x in outside[:6]], "count": len(outside)})
    return core, under


# --------------------------------------------------------------------------- the job
def _plural(n, word):
    if n == 1:
        return f"{n} {word}"
    return f"{n} {word[:-2] + 'sses' if word.endswith('ss') else word + 's'}"


RESULT_TEXT = {"fits": "fits", "deprecated": "fits, but uses deprecated terms", "does not fit": "does not fit",
               "no pmdco": "no PMDco 3.x terms used"}


def version_set(v: str | None) -> set:
    """'3.1.0 / 3.1.1' → {'3.1.0', '3.1.1'}; '3.0.0-dev' → {'3.0.0'}; ranges and None → empty set."""
    from .detect import base_version
    if not v or " to " in v:
        return set()
    return {base_version(x.strip()) for x in v.split(" / ") if x.strip()}


def _newest(versions: set) -> str | None:
    from .detect import version_key
    return max(versions, key=version_key) if versions else None


DESIGN_WHY = {
    "own_axioms": "Statements about PMDco terms change what these terms mean for everyone who loads your ontology "
                  "together with PMDco or with other ontologies. Specialise PMDco terms with your own subclasses instead.",
    "core": "The reasoner concludes new superclasses for PMDco classes once your ontology is added. Every other "
            "ontology that uses these PMDco classes then inherits your modelling decisions.",
    "self_minted": "IRIs in the PMDco namespace that no PMDco release contains look like PMDco terms but are not. Tools "
                   "and other ontologies cannot resolve them, and the IDs may later be assigned to something else.",
    "type": "A PMDco term used as the wrong kind of entity (for example a property used as a class) is a modelling "
            "error that OWL tools handle as two unrelated entities with the same name.",
    "upper": "Your file states axioms about upper-level terms (BFO, RO, IAO, OBI, …) that differ from the versions "
             "PMDco uses. Combined with PMDco, they can change or contradict the foundation all PMDco ontologies share.",
    "duplicates": "Own terms with the same label as a PMDco term usually duplicate a concept PMDco already has. Reuse "
                  "the PMDco term, or make the difference explicit in label and definition.",
    "deprecated": "Deprecated PMDco terms are scheduled for removal; relying on them makes the next upgrade harder.",
    "external": "These statements tie PMDco terms to terms of other ontologies (equivalences, inverses, superclasses, "
                "or statements about PMDco individuals). They change what the PMDco terms mean for everyone who loads "
                "your ontology, and this check cannot evaluate the consequences, because the other ontologies are not "
                "loaded. Alignments belong in a separate, optional alignment module.",
    "other_version": "These statements about PMDco terms are part of another PMDco version, not of the version your "
                     "ontology is built on. They usually stem from an outdated copy of PMDco and bring back modelling "
                     "that PMDco has changed or dropped.",
    "ann_override": "Your ontology gives PMDco terms another label, definition or other annotation in a language PMDco "
                    "already covers. Loaded together with PMDco, a term then has two values, and tools show either.",
    "ann_added": "Your ontology adds annotations to PMDco terms, for example translations into other languages or "
                 "annotation properties PMDco does not use. This is not a problem; it is listed for information.",
    "redundant": "These statements follow from PMDco already, so they change nothing today. But they copy PMDco's "
                 "modelling into your ontology: when PMDco reorganises these terms in a later version, the copies stay "
                 "behind and then do change their meaning.",
    "missing": "These IRIs are used like PMDco terms, but the PMDco version the ontology is built on does not contain "
               "them (for example IRIs of PMDco 2.x or terms from a development state). Tools cannot resolve them, and "
               "the ontology does not mean what it seems to mean.",
    "own_inconsistent": "The ontology is inconsistent on its own, before PMDco is added: it has no model, so a reasoner "
                        "can derive any statement from it. Every further check, including the merge with PMDco, is "
                        "meaningless until this is fixed.",
    "own_unsat": "These classes are unsatisfiable in the ontology on its own (they can have no instances), usually because "
                 "of a modelling error such as two disjoint superclasses or contradicting restrictions.",
    "contradiction": "Together with the PMDco version it is built on, the ontology is inconsistent or has unsatisfiable "
                     "classes. A reasoner can then derive anything, and no other ontology can be combined with it safely.",
}


DESIGN_FIX = {
    "own_axioms": "Remove these statements, or state them about your own subclass of the PMDco term. If PMDco itself "
                  "should say this, propose it to PMDco.",
    "core": "Find the own axioms that cause the new superclass (usually one of the statements above, or an "
            "equivalence that pulls the PMDco class under your class) and remove or move them to your own classes.",
    "self_minted": "Mint own terms in your ontology's own namespace. Request new PMDco terms from PMDco.",
    "type": "Use the PMDco term as the kind of entity PMDco defines (class, object property, data property or "
            "individual), or create an own term.",
    "upper": "Import the upper-level ontologies through PMDco instead of bundling own copies in other versions, and "
             "do not add statements to BFO, RO, IAO or OBI terms.",
    "duplicates": "Replace the own term by the PMDco term, or rename and define it so that the difference is clear.",
    "deprecated": "Switch to the replacement term given by PMDco.",
    "redundant": "Remove these statements; PMDco already provides them.",
    "external": "Move these statements into a separate alignment module that users can load when they need it, or "
                "use SKOS mapping properties (skos:exactMatch, skos:closeMatch), which do not change the meaning.",
    "other_version": "Update the bundled PMDco copy to the version the ontology is built on and remove the statements "
                     "that only the other version contains.",
    "ann_override": "Remove your own values, or propose the better wording to PMDco.",
    "ann_added": "Nothing to do. If the annotations are useful for others, consider proposing them to PMDco.",
    "missing": "Replace each IRI by the PMDco 3.x term it stands for, or by an own term.",
    "own_inconsistent": "Open the ontology alone in Protégé, start a reasoner (e.g. HermiT) and use \"Explain "
                        "inconsistency\" to find the axioms that cause it.",
    "own_unsat": "Open the ontology alone in Protégé, start a reasoner and follow the explanation of each unsatisfiable "
                 "class (shown under owl:Nothing) to the axioms that cause it.",
    "contradiction": "Use a reasoner (e.g. HermiT in Protégé) on the ontology together with this PMDco version and "
                     "follow the explanation of each unsatisfiable class to the axioms that cause it.",
}
PRED_TEXT = {"subClassOf": "is a subclass of", "equivalentClass": "is equivalent to", "disjointWith": "is disjoint with",
             "subPropertyOf": "is a subproperty of", "equivalentProperty": "is equivalent to", "domain": "has domain",
             "range": "has range", "inverseOf": "is the inverse of", "propertyChainAxiom": "has the property chain",
             "type": "is of type", "propertyDisjointWith": "is disjoint with", "disjointUnionOf": "is the disjoint union of"}
IRI_IN_TEXT = re.compile(r"<([^<>\s]+)>")


def parts(text: str, label) -> list:
    """Split a text with <IRI>s into strings and {"iri", "label"} parts, so the report can link every term."""
    out, pos = [], 0
    for m in IRI_IN_TEXT.finditer(text):
        if m.start() > pos:
            out.append(text[pos:m.start()])
        out.append({"iri": m.group(1), "label": label(m.group(1))})
        pos = m.end()
    if pos < len(text):
        out.append(text[pos:])
    return out


def expr(g: Graph, n, term, exclude=(), depth: int = 0) -> list:
    """A class or property expression as readable text (Manchester style: "p some C", "A and B", "not C"), as a list
    of strings and term dicts (term(iri) gives the dict), so the report can link every term."""
    if isinstance(n, Literal):
        return [f'"{n}"' + (f"@{n.language}" if n.language else "")]
    if isinstance(n, URIRef):
        return [term(n)]
    if depth > 8:
        return [canon(g, n)[:160]]
    P = {p_: o for p_, o in g.predicate_objects(n) if p_ not in exclude}

    def sub(x):
        r = expr(g, x, term, depth=depth + 1)
        return ["("] + r + [")"] if isinstance(x, BNode) and len(r) > 1 else r
    if OWL.onProperty in P:
        prop = sub(P[OWL.onProperty])
        for k, w in ((OWL.someValuesFrom, "some"), (OWL.allValuesFrom, "only"), (OWL.hasValue, "value")):
            if k in P:
                return prop + [f" {w} "] + sub(P[k])
        if OWL.hasSelf in P:
            return prop + [" Self"]
        for k, w in ((OWL.minQualifiedCardinality, "min"), (OWL.maxQualifiedCardinality, "max"),
                     (OWL.qualifiedCardinality, "exactly"), (OWL.minCardinality, "min"), (OWL.maxCardinality, "max"),
                     (OWL.cardinality, "exactly")):
            if k in P:
                filler = P.get(OWL.onClass, P.get(OWL.onDataRange))
                return prop + [f" {w} {P[k]}"] + ([" "] + sub(filler) if filler is not None else [])
    if OWL.inverseOf in P:
        return ["inverse "] + sub(P[OWL.inverseOf])
    for k, w in ((OWL.intersectionOf, " and "), (OWL.unionOf, " or ")):
        if k in P:
            out = []
            for i, m in enumerate(Collection(g, P[k])):
                out += ([w] if i else []) + sub(m)
            return out
    if OWL.complementOf in P:
        return ["not "] + sub(P[OWL.complementOf])
    if OWL.oneOf in P:
        out = ["{"]
        for i, m in enumerate(Collection(g, P[OWL.oneOf])):
            out += ([", "] if i else []) + sub(m)
        return out + ["}"]
    return [canon(g, n)[:160]]


TEST_NS = "urn:pmdco-checker:entailment/"


def entailed_by_pmdco(ref, own: Graph, axioms: list, v: str, workdir: Path) -> set:
    """Indexes of the axioms (s, p, o) from the own content that already follow from PMDco version v alone.

    Named superclasses and equivalences are read from PMDco's inferred class hierarchy. Class expressions, disjointness,
    domains and ranges are tested in one extra reasoner run: PMDco plus fresh test classes (X ≡ expression; A ⊓ B;
    ∃p.⊤ and ∃p⁻.⊤), checking A ⊑ X, unsatisfiability of A ⊓ B, and ∃p.⊤ ⊑ domain / ∃p⁻.⊤ ⊑ range. Property
    hierarchy axioms are checked against PMDco's stated property hierarchy (transitive, with equivalences and
    inverses). Property characteristics and other axioms count as entailed only if PMDco states them literally
    (they then never reach this function)."""
    d = ref.versions[v]
    G = d["graph"]
    R = classify([d["nt"]], f"PMDco {v}")
    H = Hierarchy(R) if R["consistent"] else None
    entailed, probes, tests = set(), {}, Graph()

    def test_class(name, expr=None):
        x = URIRef(TEST_NS + name)
        tests.add((x, RDF.type, OWL.Class))
        if expr is not None:
            tests.add((x, OWL.equivalentClass, expr))
        return x

    def copy(o):
        for t in _closure(own, o, [], set()):
            tests.add(t)
        return o

    def target(i, o):
        """The class to compare with: a named class as it is, an expression through a fresh test class."""
        return str(o) if isinstance(o, URIRef) else str(test_class(f"x{i}", copy(o)))

    def exists(i, prop, inverse=False, datatype=False):
        r = BNode()
        tests.add((r, RDF.type, OWL.Restriction))
        if inverse:
            inv = BNode()
            tests.add((inv, OWL.inverseOf, prop))
            tests.add((r, OWL.onProperty, inv))
        else:
            tests.add((r, OWL.onProperty, prop))
        tests.add((r, OWL.someValuesFrom, RDFS.Literal if datatype else OWL.Thing))
        return str(test_class(f"z{i}", r))

    # PMDco's stated property hierarchy: p → everything p is a subproperty of (transitively), equivalences both ways
    up = defaultdict(set)
    for a, b in G.subject_objects(RDFS.subPropertyOf):
        up[a].add(b)
    for a, b in G.subject_objects(OWL.equivalentProperty):
        up[a].add(b)
        up[b].add(a)

    def supers(p_):
        seen, todo = set(), [p_]
        while todo:
            for n in up.get(todo.pop(), ()):
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen
    inverses = {(a, b) for a, b in G.subject_objects(OWL.inverseOf)}
    inverses |= {(b, a) for a, b in inverses}

    def same(a, b):  # equal or stated as equivalent (possibly through subproperty cycles)
        return a == b or (a in supers(b) and b in supers(a))

    for i, (s_, p_, o) in enumerate(axioms):
        if isinstance(s_, BNode):  # anonymous axiom over PMDco terms only
            if (s_, RDF.type, OWL.AllDisjointClasses) in own:
                ids = []
                ms = list(Collection(own, own.value(s_, OWL.members)))
                for j, (x, y) in enumerate((x, y) for k, x in enumerate(ms) for y in ms[k + 1:]):
                    lst, both = BNode(), BNode()
                    Collection(tests, lst, [x if isinstance(x, URIRef) else copy(x), y if isinstance(y, URIRef) else copy(y)])
                    tests.add((both, RDF.type, OWL.Class))
                    tests.add((both, OWL.intersectionOf, lst))
                    ids.append(str(test_class(f"d{i}_{j}", both)))
                probes[i] = ("allunsat", ids, None)
                continue
            rhs, eq = own.value(s_, RDFS.subClassOf), own.value(s_, OWL.equivalentClass)
            if rhs is None and eq is None:
                continue
            lhs = BNode()
            for p2, o2 in own.predicate_objects(s_):
                if p2 not in (RDFS.subClassOf, OWL.equivalentClass):
                    tests.add((lhs, p2, o2))
                    if isinstance(o2, BNode):
                        copy(o2)
            x = str(test_class(f"g{i}", lhs))
            probes[i] = ("sub", x, target(i, rhs)) if rhs is not None else ("eq", x, target(i, eq))
            continue
        S, kinds = str(s_), d["kinds"].get(s_, set())
        if p_ == RDFS.subClassOf:
            if isinstance(o, URIRef):
                if H and (str(o) == THING or str(o) in H.ancestors(S)):
                    entailed.add(i)
            else:
                probes[i] = ("sub", S, target(i, o))
        elif p_ == OWL.equivalentClass:
            if isinstance(o, URIRef):
                if H and str(o) in H.equivalents(S):
                    entailed.add(i)
            else:
                probes[i] = ("eq", S, target(i, o))
        elif p_ == OWL.disjointWith:
            lst = BNode()
            Collection(tests, lst, [s_, copy(o) if not isinstance(o, URIRef) else o])
            both = BNode()
            tests.add((both, RDF.type, OWL.Class))
            tests.add((both, OWL.intersectionOf, lst))
            probes[i] = ("unsat", str(test_class(f"d{i}", both)), None)
        elif p_ == RDFS.domain and kinds & {"object property", "datatype property"}:
            probes[i] = ("sub", exists(i, s_, datatype="datatype property" in kinds), target(i, o))
        elif p_ == RDFS.range and "object property" in kinds:
            probes[i] = ("sub", exists(i, s_, inverse=True), target(i, o))
        elif p_ == RDFS.subPropertyOf and isinstance(o, URIRef):
            if o in supers(s_):
                entailed.add(i)
        elif p_ == OWL.equivalentProperty and isinstance(o, URIRef):
            if o in supers(s_) and s_ in supers(o):
                entailed.add(i)
        elif p_ == OWL.inverseOf and isinstance(o, URIRef):
            if any(same(a, s_) and same(b, o) for a, b in inverses):
                entailed.add(i)
    if probes:
        # declare the ontology's own terms used in the test expressions (class, property, …), so the reasoner can read
        # them; declarations add no logical statements, the test still asks what follows from PMDco alone
        used = {x for t in tests for x in t if isinstance(x, URIRef) and not str(x).startswith((*BUILTIN, TEST_NS))}
        for x in used:
            for kind in own.objects(x, RDF.type):
                if kind in ENTITY:
                    tests.add((x, RDF.type, kind))
        nt = workdir / "entailment-tests.nt"
        write_nt(tests, nt)
        try:
            T = classify([d["nt"], nt], f"entailment tests on PMDco {v}",
                         known_unsat=set(R.get("unsat", [])) | {str(x) for x in tests.subjects(RDF.type, OWL.Class)
                                                                if str(x).startswith(TEST_NS)})
        except RuntimeError:
            # the extra test is not essential: without it every such axiom counts as changing the meaning
            traceback.print_exc()
            return entailed
        if T["consistent"]:
            HT, unsat = Hierarchy(T), set(T.get("unsat", []))
            for i, (kind, a, b) in probes.items():
                if (kind == "allunsat" and all(x in unsat for x in a)) or \
                        (kind == "unsat" and a in unsat) or \
                        (kind == "sub" and (a in unsat or b == THING or b in HT.ancestors(a))) or \
                        (kind == "eq" and b in HT.equivalents(a)):
                    entailed.add(i)
    return entailed


def own_namespaces(ontology_iri: str, own_entities: set, g: Graph | None = None) -> set:
    """The ontology's own namespaces: derived from the ontology IRI (with /, # and _), plus the most common namespace
    of the terms the file labels itself, if it is on the same host as the ontology IRI (or there is no ontology IRI).
    Bundled third-party ontologies often have more labelled terms than the ontology itself, so the most common
    namespace alone is not reliable."""
    from urllib.parse import urlparse
    out = set()
    if ontology_iri:
        base = ontology_iri.rstrip("/#")
        out |= {base + "/", base + "#", base + "_"}
        if base.endswith((".owl", ".ttl", ".rdf")):
            stem = base.rsplit(".", 1)[0]
            out |= {stem + "/", stem + "#", stem + "_"}
    ns = defaultdict(int)
    labelled = {x for x in own_entities if g is None or (x, RDFS.label, None) in g or (x, SKOS.prefLabel, None) in g}
    for x in labelled:
        x = str(x)
        cut = max(x.rfind("#"), x.rfind("/"))
        if cut > 8:
            ns[x[:cut + 1]] += 1
    host = urlparse(ontology_iri).hostname if ontology_iri else None
    candidates = {k: v for k, v in ns.items() if host is None or urlparse(k).hostname == host}
    if candidates:
        out.add(max(candidates, key=candidates.get))
    return out


ID_PREFIX = re.compile(r"[/#]([A-Za-z][A-Za-z0-9]*)_\d+$")


def home_of(iri: str, homes: dict) -> str | None:
    """Which participating ontology a term belongs to: the one whose ID prefix (LOG_, DIGITRUBBER_, …) or own
    namespace it has; None for terms of other vocabularies (NFDIcore, OBI, UO, QUDT, FOAF, …)."""
    m = ID_PREFIX.search(iri)
    for name, (prefix, namespaces) in homes.items():
        if m:  # IDs like OBI_0000947: only the prefix decides (OBO-style ontologies share one namespace)
            if prefix and m.group(1).upper() == prefix:
                return name
        elif any(iri.startswith(n) for n in namespaces):
            return name
    if m and "upload" in homes:  # the upload's own ID prefix: the most common one among its own terms
        if m.group(1).upper() == homes["upload"][0]:
            return "upload"
    return None


def uplift_candidates(pairs: list, homes: dict, pmdco_labels: dict, labels_of=None) -> dict:
    """Terms that might be moved ("uplifted") into PMDco because several aligned ontologies need them.

    pairs: (a, b, comparison) with the identical labels and derived equivalences of a pairwise comparison (a's terms
    in "iri", b's in "other"); pairs whose status is "same ontology" are skipped. homes: name → (ID prefix,
    own namespaces). A label is
      - "use PMDco": PMDco already has a term with it (the ontologies should use that one);
      - "independent": at least two ontologies define it as their own term;
      - "reused": one ontology defines it, others use it as well (its term, or one of another vocabulary);
    labels used only with terms of other vocabularies are left out."""
    from .owl import norm_label
    found = defaultdict(lambda: {"label": "", "uses": defaultdict(set)})
    for a, b, c in pairs:
        if c.get("status") == "same ontology":
            continue
        for d in c.get("label_duplicates") or []:
            f = found[norm_label(d["label"])]
            f["label"] = f["label"] or d["label"]
            f["uses"][a].add(d["iri"])
            for o in d["other"]:
                f["uses"][b].add(o["iri"])
        for e in c.get("inferred_equivalences") or []:
            f = found[norm_label(e["label"])]
            f["label"] = f["label"] or e["label"]
            f["uses"][a].add(e["iri"])
            f["uses"][b].add(e["other"]["iri"])
    out = {"candidates": [], "use_pmdco": []}
    for key, f in sorted(found.items()):
        definers = defaultdict(set)
        for name, iris in f["uses"].items():
            for iri in iris:
                h = home_of(iri, homes)
                if h:
                    definers[h].add(iri)
        if not definers:
            continue  # only terms of other vocabularies
        item = {"label": f["label"], "definers": {h: sorted(i) for h, i in sorted(definers.items())},
                "used_by": {n: sorted(i) for n, i in sorted(f["uses"].items())}}
        if key in pmdco_labels:
            out["use_pmdco"].append({**item, "pmdco": str(pmdco_labels[key])})
        elif len(definers) >= 2:
            out["candidates"].append({**item, "kind": "independent"})
        elif len(f["uses"]) >= 2:
            out["candidates"].append({**item, "kind": "reused"})
    out["candidates"].sort(key=lambda x: (-len(x["used_by"]), x["kind"] != "independent", x["label"].lower()))
    out["use_pmdco"].sort(key=lambda x: (-len(x["used_by"]), x["label"].lower()))
    return out


def homes_of(ref) -> dict:
    """name → (ID prefix, own namespaces) of the aligned ontologies."""
    return {k: (k.upper(), a.get("namespaces", set())) for k, a in ref.aos.items()}


def uplift_from_matrix(ref, matrix: dict) -> dict:
    """Uplifting candidates among the aligned ontologies, from the stored pairwise comparisons."""
    pairs = [(*k.split("|"), c) for k, c in matrix.get("pairs", {}).items()]
    return uplift_candidates(pairs, homes_of(ref), ref.pmdco_label_index())


def _check_version(up_set: set, tested: list) -> str:
    """The tested PMDco version that stands for the version an ontology is built on (good practices): that version if
    it is tested, else the first tested release at or after it (3.0.0-rc1 → 3.0.0), else the newest tested version."""
    from .detect import version_key
    hits = [v for v in tested if v in up_set]
    if hits:
        return max(hits, key=version_key)
    for u in sorted(up_set, key=version_key, reverse=True):
        later = [v for v in tested if version_key(v) >= version_key(u)]
        if later:
            return min(later, key=version_key)
    return max(tested, key=version_key)


def run(upload: Path, workdir: Path, progress=lambda msg, frac, steps=None: None, source_url: str = "",
        declared_version: str = "", mode: str = "compat", only_aos: set | None = None,
        known_fits: list | None = None, own_nt_path: Path | None = None) -> dict:
    """progress(message, fraction, steps) is called whenever something happens: message describes what runs now,
    steps is the log of completed steps (shown live on the progress page and kept in the report).

    mode "practices": good practices, checked on the PMDco version the ontology is built on (design issues).
    mode "compat": which PMDco versions the ontology fits, and how it combines with the PMDco aligned ontologies.
    mode "versions": the PMDco versions only (used for the PMDco aligned ontologies themselves).
    only_aos: compare only with these PMDco aligned ontologies (used for the matrix of the PMDco aligned ontologies).
    known_fits: the PMDco versions the ontology is known to fit (a PMDco aligned ontology: aos.json); the per-version
      tests are then skipped. own_nt_path: reason with this prepared file (a PMDco aligned ontology's data/aos/<id>.nt,
      the same bytes its partners use, so reasoner results are shared through the cache)."""
    from .detect import detect as detect_version, version_key
    t0 = time.time()
    ref = reference()
    workdir.mkdir(parents=True, exist_ok=True)
    state = {"frac": 0.02}

    def now(msg, frac=None):  # what is running at this moment
        if frac is not None:
            state["frac"] = frac
        progress(msg, state["frac"], steps)

    def log(text):  # a completed step
        steps.append(text)
        progress(text, state["frac"], steps)

    steps = []
    # ---- which PMDco version is the ontology built on?
    now("Determining which PMDco version the ontology is built on", 0.02)
    if declared_version:
        up_version, up_basis = declared_version, "stated on the upload form"
    else:
        try:
            dc = detect_version(upload, ref, src_url=source_url)["conclusion"]
        except Exception:
            dc = {"basis": "none", "answer": None}
        up_version = dc["answer"] if dc["basis"] in ("declared", "derived") else None
        up_basis = {"declared": f"declared by: {dc.get('declared_by')}",
                    "derived": f"derived from the content: {dc.get('derived_by')}",
                    "range": f"not determinable, only a range: {dc.get('answer')}"}.get(dc["basis"], "not determinable")
    up_set = version_set(up_version)
    log(f"The ontology is built on PMDco {up_version or '(unknown)'}: {up_basis}.")

    # ---- the ontology's own content: the bundled PMDco copy removed (only the built-on version counts as bundled)
    now("Reading the file and separating the ontology from a bundled PMDco copy", 0.04)
    full, own, meta, prep_steps = prepare_own(upload, ref, workdir / "own.nt", built_on=up_set or None)
    strip = meta.pop("_strip")
    for st in prep_steps:
        log(st)
    own_nt = own_nt_path if own_nt_path is not None else workdir / "own.nt"
    own_entities = {s for s in own.subjects(RDF.type, None) if isinstance(s, URIRef) and s not in ref.terms
                    and not is_pmd(s) and not str(s).startswith(BUILTIN)}
    own_classes = {s for s in own_entities if (s, RDF.type, OWL.Class) in own}
    meta.update(file=upload.name, own_entities=len(own_entities), own_classes=len(own_classes))
    keys = pmd_axiom_keys(full)
    use = usage(own)
    pmd3 = {i for i in use if re.fullmatch(r"PMD_\d{7}", str(i)[len(PMD):])}
    meta["pmdco_terms_used"] = len(pmd3)
    meta["pmdco_old_style_terms_used"] = sorted(str(i) for i in use if i not in pmd3)
    no_pmdco = not use
    log(f"Own content: {len(own):,} triples, {_plural(len(own_entities), 'own term')} "
                 f"({_plural(len(own_classes), 'class')}). "
                 f"It refers to {_plural(len(pmd3), 'PMDco 3.x term')}"
                 + (f" and {len(use) - len(pmd3)} PMD IRIs in the older 2.x naming style" if len(use) > len(pmd3) else "")
                 + (f"; it also uses {meta['pmdco_v1_terms']} IRIs of PMDco v1 (material-digital.de/pmdco/)"
                    if meta["pmdco_v1_terms"] else "") + ".")

    def lab(iri):
        return ref.label(iri, own, full)

    def term(iri, label=None):
        return {"iri": str(iri), "label": label if label is not None else lab(iri)}

    def axiom(a):
        pred = a["predicate"].split("#")[-1].split("/")[-1]
        return [term(a["term"], a["label"]), f" {PRED_TEXT.get(pred, pred)} "] + parts(a["value"], lab)

    def classes(c, outside=False):
        out = [term(c["class"], c["label"]), " gets the new superclass" + ("es " if len(c["new"]) > 1 else " ")]
        for i, n in enumerate(c["new"]):
            out += ([", "] if i else []) + [term(n["iri"], n["label"])]
        return out + ([" (a class outside PMDco)"] if outside else [])

    tested = list(ref.versions)
    if mode == "practices":
        check_v = _check_version(up_set, tested)
        versions = [check_v]
        log(f"Good practices are checked on PMDco {check_v}"
            + (" (the version the ontology is built on)." if check_v in up_set else
               f" (the first tested release at or after {up_version})." if up_set else
               " (the newest version, because the version the ontology is built on is not known)."))
    elif known_fits is not None:
        versions = []
        log(f"The ontology is known to fit PMDco {', '.join(known_fits) or '(no tested version)'}; the per-version "
            f"tests are skipped.")
    else:
        versions = tested
        log(f"Testing against PMDco {', '.join(tested)}: for each version, every PMDco term the ontology refers to is "
            f"looked up (exists, deprecated, right kind of entity), the own content is merged with that version, the "
            f"Konclude reasoner checks consistency and unsatisfiable classes, and the inferred class hierarchy of the "
            f"merge is compared with that of PMDco alone.")

    # ---- good practices: is the ontology consistent on its own, before it is merged with PMDco?
    alone = None
    if mode == "practices":
        now("Konclude is checking the ontology on its own (without PMDco) for consistency and unsatisfiable classes",
            0.15)
        alone = classify([own_nt], "upload alone")
        alone_unsat = sorted(alone.get("unsat", [])) if alone["consistent"] else []
        log("The ontology on its own (without PMDco) is " + (
            "INCONSISTENT; the merge with PMDco is skipped, because its result would be meaningless" if not alone["consistent"]
            else f"consistent, with {_plural(len(alone_unsat), 'unsatisfiable class')}" if alone_unsat
            else "consistent, with no unsatisfiable classes")
            + (f" (confirmed by {alone['runs']} reasoner runs)." if alone.get("runs", 1) > 1 else "."))

    # ---- per PMDco version: what happens when the ontology is used with it
    results, probs, n = {}, {}, len(versions)
    for i, v in enumerate(versions):
        d = ref.versions[v]
        now(f"PMDco {v}: looking up {_plural(len(use), 'PMDco term')}", 0.1 + (0.45 if mode == "compat" else 0.8) * i / n)
        missing, missing_ann, deprecated, typec = [], [], [], []
        for iri, uu in sorted(use.items()):
            kinds = d["kinds"].get(iri, set())
            entry = {"iri": str(iri), "label": ref.label(iri, own, full)}
            if not kinds:
                if uu["logical"]:
                    missing.append({**entry, "used_as": sorted(uu["as"])})
                else:
                    missing_ann.append(entry)
                continue
            if iri in d["deprecated"]:
                r = d["replaced_by"].get(iri)
                deprecated.append({**entry, "label": label_of(d["graph"], iri),
                                   "replaced_by": str(r) if r else None,
                                   "replaced_by_label": ref.label(r) if r else ""})
            bad = conflicts(kinds, uu["as"])
            if bad:
                typec.append({**entry, "pmdco_kind": "/".join(sorted(kinds)), "problem": sorted(bad)})
        if alone is not None and not alone["consistent"]:  # nothing to merge: the ontology alone is inconsistent
            R = M = {"consistent": False, "unsat": [], "runs": 0, "seconds": None, "skipped": True}
        else:
            now(f"PMDco {v}: Konclude is classifying PMDco {v} alone (reference hierarchy; cached after the first check)")
            R = classify([d["nt"]], f"PMDco {v}")
            now(f"PMDco {v}: Konclude is checking the merge of the ontology with PMDco {v} for consistency and "
                f"unsatisfiable classes")
            M = classify([d["nt"], own_nt], f"upload + PMDco {v}", known_unsat=set(R["unsat"]))
        merged_triples = sum(1 for _ in open(d["nt"], encoding="utf-8")) + len(own)
        new_unsat, core, under, hier_runs = [], [], [], 1
        if M["consistent"]:
            new_unsat = sorted(set(M["unsat"]) - set(R["unsat"]))
            core, under = hierarchy_changes(ref, own, [Hierarchy(R)], [Hierarchy(M)])
            if core or under:
                # the reasoner's classification is not always complete: a change only counts if it appears in two
                # independent runs of the merge and in neither of two runs of PMDco alone
                now(f"PMDco {v}: {_plural(len(core) + len(under), 'PMDco class')} seem to get new superclasses; "
                    f"confirming with a second, independent reasoner run")
                R2 = classify([d["nt"]], f"PMDco {v}", run=2)
                M2 = classify([d["nt"], own_nt], f"upload + PMDco {v}", run=2)
                hier_runs = 2
                if M2["consistent"]:
                    core, under = hierarchy_changes(ref, own, [Hierarchy(R), Hierarchy(R2)], [Hierarchy(M), Hierarchy(M2)])
        # every problem as a key (to compare versions) with a description (to show it)
        pv = {}
        for m_ in missing:
            pv[("missing", m_["iri"])] = [term(m_["iri"], m_["label"]), " is used as a "
                                          + " and ".join(m_["used_as"] or ["term"]) + ", but this version does not contain it"]
        for t in typec:
            pv[("type", t["iri"])] = [term(t["iri"], t["label"]),
                                      f" is a {t['pmdco_kind']} in PMDco, but {', '.join(t['problem'])}"]
        for x in new_unsat:
            pv[("unsat", x)] = [term(x), " is unsatisfiable (it can have no instances)"]
        for c in core:
            pv[("class", c["class"], frozenset(n_["iri"] for n_ in c["new"]))] = classes(c)
        for c in under:
            pv[("class", c["class"], frozenset(n_["iri"] for n_ in c["new"]))] = classes(c, outside=True)
        probs[v] = pv
        facts = [f"{len(use) - len(missing) - len(missing_ann)} of {_plural(len(use), 'PMDco term')} found"]
        if missing or missing_ann:
            facts.append(f"{len(missing) + len(missing_ann)} missing")
        if deprecated:
            facts.append(f"{len(deprecated)} deprecated")
        if typec:
            facts.append(_plural(len(typec), "type conflict"))
        merge = ("merge skipped (the ontology alone is inconsistent)" if M.get("skipped") else
                 f"merge of {merged_triples:,} triples " + ("is consistent" if M["consistent"] else "is INCONSISTENT")
                 + (f", {_plural(len(new_unsat), 'unsatisfiable class')}" if new_unsat else
                    (", no unsatisfiable classes" if M["consistent"] else ""))
                 + (f" (confirmed by {M['runs']} reasoner runs)" if M.get("runs", 1) > 1 else ""))
        hier = (f"{_plural(len(core) + len(under), 'PMDco class')} get new superclasses" if core or under else
                "no PMDco class changes its superclasses" if M["consistent"] else "")
        took = f"reasoner {M['seconds']} s" if M.get("seconds") else "reasoner result from cache"
        log(f"PMDco {v}{' (unreleased)' if v in UNRELEASED else ''}: {'; '.join(facts)}; {merge}"
            + (f"; {hier}" if hier else "") + f" ({took}).")
        results[v] = {
            "unreleased": v in UNRELEASED,
            "consistent": M["consistent"], "reasoner_runs": M.get("runs"), "parse_errors": M.get("parse_errors"),
            "new_unsat": [{"iri": x, "label": ref.label(x, own)} for x in new_unsat],
            "missing": missing, "missing_annotation_only": missing_ann, "deprecated": deprecated,
            "type_conflicts": typec, "core_changes": core[:60], "core_change_count": len(core),
            "under_non_pmdco": under[:60], "under_non_pmdco_count": len(under),
            "axioms_on_pmdco_not_in_version": len(keys - d["axioms"]),
            "checked": {"terms_checked": len(use), "terms_found": len(use) - len(missing) - len(missing_ann),
                        "merge_triples": merged_triples, "reasoner_seconds": M.get("seconds"),
                        "pmdco_classes_compared": d["classes"], "hierarchy_runs": hier_runs},
        }

    # ---- does the ontology fit each version? It fits v if it behaves on v exactly as on its own version: the merge
    # is consistent and every problem on v also occurs on its own version. Problems occurring there are its own design
    # issues (good practices), not caused by the version. Without a known own version, the problems occurring on
    # every tested version are the baseline.
    own_tested = [v for v in up_set if v in results] or list(results)
    baseline = set.intersection(*(set(probs[v]) for v in own_tested)) if results else set()
    for v, x in results.items():
        extra = sorted(set(probs[v]) - baseline, key=str)
        x["fits"] = bool(x["consistent"]) and not extra
        x["caused_by_version"] = [probs[v][k] for k in extra][:60]
        x["caused_by_version_count"] = len(extra)
        x["own_problems"] = len(set(probs[v]) & baseline)
        x["status"] = ("does not fit" if not x["fits"] else "no pmdco" if no_pmdco else
                       "deprecated" if x["deprecated"] else "fits")
        if mode != "practices":
            log(f"PMDco {v}: {RESULT_TEXT[x['status']]}"
                + (": the merge is inconsistent" if not x["consistent"] else
                   f": {_plural(len(extra), 'problem')} that the version {up_version or 'it fits best'} does not "
                   f"have" if extra else "")
                + (f" ({_plural(x['own_problems'], 'own problem')} occur on every version; see Good practices)"
                   if x["own_problems"] and x["fits"] else "") + ".")
    fits = [v for v in results if results[v]["fits"]] if known_fits is None else list(known_fits)

    if mode == "versions":
        return {"meta": meta, "steps": steps, "versions": results, "fits": fits, "pmdco_version": up_version,
                "seconds": round(time.time() - t0, 1)}

    newest_tested = tested[-1]
    up_labels = labels_by_entity(own, own_entities)

    def duplicates_of(v):
        pmd_labels = defaultdict(set)
        for s_, ls in ref.versions[v]["labels"].items():
            for l in ls:
                pmd_labels[l].add(s_)
        out = []
        for s_, ls in up_labels.items():
            hits = {p for l in ls for p in pmd_labels.get(l, ())}
            if hits:
                out.append({"iri": str(s_), "label": ref.label(s_, own), "pmdco": [
                    {"iri": str(h), "label": ref.label(h)} for h in sorted(hits)]})
        return out

    # ---- good practices: design issues, checked on the version the ontology is built on
    if mode == "practices":
        ref_v = versions[0]
        rv = results[ref_v]
        # duplicates only among the ontology's own terms: terms of bundled third-party ontologies (e.g. NFDIcore) that
        # share a label with a PMDco term are not the ontology's doing
        own_ns = own_namespaces(meta["ontology_iri"], own_entities, own)
        dup_pmdco = [d_ for d_ in duplicates_of(ref_v) if any(d_["iri"].startswith(n_) for n_ in own_ns)]
        design = []
        self_minted = set(meta["own_pmd_namespace_terms"])

        def issue(key, severity, title, count, examples):
            if count:
                design.append({"key": key, "severity": severity, "title": title, "count": count,
                               "examples": examples[:50], "why": DESIGN_WHY[key], "fix": DESIGN_FIX[key],
                               "version": ref_v})
        if not alone["consistent"]:
            issue("own_inconsistent", "high", "Inconsistent on its own (before PMDco is added)", 1,
                  [["The ontology alone has no model; the merge with PMDco was not checked"]])
        own_unsat = set(alone_unsat)
        issue("own_unsat", "high", "Unsatisfiable classes in the ontology on its own", len(own_unsat),
              [[term(x), " is unsatisfiable without PMDco"] for x in sorted(own_unsat)])
        contra = [] if rv["consistent"] or not alone["consistent"] else \
            [["Together with PMDco " + ref_v + ", the ontology is inconsistent, although it is consistent on its own"]]
        contra += [[term(x["iri"], x["label"]), " becomes unsatisfiable together with PMDco"]
                   for x in rv["new_unsat"] if x["iri"] not in own_unsat]
        issue("contradiction", "high", f"Contradicts PMDco {ref_v}", len(contra), contra)
        # own statements about PMDco terms, sorted out (see DESIGN_WHY): external links, local equivalences (fine),
        # and the rest, which either already follows from PMDco (restated) or changes the meaning of the terms

        def external(x):
            return (isinstance(x, URIRef) and not str(x).startswith(BUILTIN) and x not in ref.terms and not is_pmd(x)
                    and not any(str(x).startswith(n_) for n_ in own_ns))

        def mentions_external(n):
            if isinstance(n, BNode):
                return any(external(x) for t in _closure(own, n, [], set()) for x in (t[1], t[2]))
            return external(n)

        ann_text = {RDFS.label: "has the label", RDFS.comment: "has the comment", SKOS.definition: "has the definition",
                    URIRef("http://purl.obolibrary.org/obo/IAO_0000115"): "has the definition",
                    SKOS.prefLabel: "has the preferred label", SKOS.altLabel: "has the alternative label"}

        def stmt(x):  # an item of strip_bundled as readable parts
            if x["p"] in ann_text:
                return [term(x["s"]), f" {ann_text[x['p']]} "] + expr(own, x["o"], term)
            if x["p"] == RDF.type:
                return [term(x["s"]), " is a "] + expr(own, x["o"], term)
            pred = str(x["p"]).split("#")[-1].split("/")[-1]
            if x["p"] in LOGICAL or (x["p"], RDF.type, OWL.AnnotationProperty) not in own and pred in PRED_TEXT:
                return [term(x["s"]), f" {PRED_TEXT.get(pred, pred)} "] + expr(own, x["o"], term)
            return [term(x["s"]), " ", term(x["p"]), " "] + expr(own, x["o"], term)

        def gci(b):
            if (b, RDF.type, OWL.AllDisjointClasses) in own:
                out = ["All disjoint: "]
                for i, m_ in enumerate(Collection(own, own.value(b, OWL.members))):
                    out += ([", "] if i else []) + expr(own, m_, term)
                return out
            rhs = own.value(b, RDFS.subClassOf)
            eq = own.value(b, OWL.equivalentClass)
            lhs = expr(own, b, term, exclude=(RDFS.subClassOf, OWL.equivalentClass))
            if rhs is not None:
                return ["General axiom: "] + lhs + [" is a subclass of "] + expr(own, rhs, term)
            if eq is not None:
                return ["General axiom: "] + lhs + [" is equivalent to "] + expr(own, eq, term)
            return ["General axiom: "] + expr(own, b, term)
        key = lambda x: (x["term"], x["predicate"], x["value"])
        aligned, local_eq, candidates = [], 0, []
        for x in sorted((x for x in strip["kept"] if is_pmd(x["s"])), key=key):
            if mentions_external(x["o"]):
                aligned.append(stmt(x))
            elif x["p"] in (OWL.equivalentClass, OWL.equivalentProperty, OWL.inverseOf) and isinstance(x["o"], URIRef) \
                    and not external(x["o"]) and x["o"] not in ref.terms:
                local_eq += 1  # equivalent or inverse to an own term: fine unless it causes a contradiction
            else:
                candidates.append((x["s"], x["p"], x["o"]))
        for x in sorted(strip["assertions"], key=key):  # statements about PMDco individuals
            if mentions_external(x["p"]) or mentions_external(x["o"]):
                aligned.append(stmt(x))
        for x_, p_, y_ in sorted(own.triples((None, None, None)), key=lambda t: (str(t[0]), str(t[1]), str(t[2]))):
            if p_ in (OWL.equivalentClass, OWL.equivalentProperty, OWL.inverseOf) and external(x_) \
                    and isinstance(y_, URIRef) and is_pmd(y_) and y_ in ref.terms:
                aligned.append([term(x_), f" {PRED_TEXT.get(str(p_).split('#')[-1], 'is related to')} ", term(y_)])
        gcis = sorted(strip["gcis"], key=lambda b: canon(own, b))
        candidates += [(b, None, None) for b in gcis]
        restated = set()
        if candidates and (alone is None or alone["consistent"]):
            now(f"Checking which of {_plural(len(candidates), 'own axiom')} on PMDco terms already follow from PMDco {ref_v}")
            restated = entailed_by_pmdco(ref, own, candidates, ref_v, workdir)
        shown = [gci(s_) if isinstance(s_, BNode) else stmt({"s": s_, "p": p_, "o": o}) for s_, p_, o in candidates]
        changing = [x for i, x in enumerate(shown) if i not in restated]
        repeated = [x for i, x in enumerate(shown) if i in restated]
        if candidates or aligned or local_eq:
            log(f"Own statements about PMDco terms: {len(changing)} change their meaning, {len(repeated)} already "
                f"follow from PMDco {ref_v} (restated), {len(aligned)} link PMDco terms with external ontologies, "
                f"{local_eq} make PMDco terms equivalent or inverse to own terms (fine unless contradictory).")
        issue("own_axioms", "high", "Changes the meaning of PMDco terms", len(changing), changing)
        issue("core", "high", f"PMDco classes get new superclasses (PMDco {ref_v})",
              rv["core_change_count"] + rv["under_non_pmdco_count"],
              [classes(c) for c in rv["core_changes"]] + [classes(c, True) for c in rv["under_non_pmdco"]])
        issue("self_minted", "high", "IRIs in the PMDco namespace that no PMDco release contains", len(self_minted),
              [[term(t), " is declared, but no PMDco 3.x version contains it"] for t in sorted(self_minted)])
        miss = [m_ for m_ in rv["missing"] if m_["iri"] not in self_minted]
        issue("missing", "high", f"PMDco terms that PMDco {ref_v} does not contain", len(miss),
              [probs[ref_v][("missing", m_["iri"])] for m_ in miss])
        issue("type", "high", f"PMDco terms used as the wrong kind of entity (PMDco {ref_v})",
              len(rv["type_conflicts"]), [probs[ref_v][("type", t["iri"])] for t in rv["type_conflicts"]])
        issue("external", "medium", "Links PMDco terms with external ontologies", len(aligned), aligned)
        ov = sorted(strip["other_version"], key=key)
        issue("other_version", "medium", f"Contains PMDco statements from another version (not {ref_v})", len(ov),
              [stmt(x) + [f" (in PMDco {', '.join(x.get('versions') or ['another version'])})"] for x in ov])
        issue("ann_override", "medium", "Overrides PMDco labels or definitions", len(strip["overrides"]),
              [stmt(x) + [" (PMDco: " + "; ".join(x["pmdco"]) + ")"] for x in sorted(strip["overrides"], key=key)])
        # own axioms on upper-level terms: only those that involve nothing but terms PMDco ships (PMDco, BFO, RO, IAO,
        # OBI, …) and own terms (a different upper-level version, or a change by the ontology itself). Axioms that
        # involve terms PMDco does not ship (NFDIcore, SKOS, UO, COB, …) are those ontologies' own definitions, bundled
        # with the file: they stay in the reasoning but are not reported.
        def third_party(n):
            nodes = [n] if not isinstance(n, BNode) else [x for t in _closure(own, n, [], set()) for x in (t[1], t[2])]
            return any(isinstance(x, URIRef) and not str(x).startswith(BUILTIN) and not is_pmd(x)
                       and x not in ref.terms and not any(str(x).startswith(n_) for n_ in own_ns)
                       for x in nodes)
        upper_all = [x for x in strip["kept"] if not is_pmd(x["s"])]
        upper = sorted((x for x in upper_all if not (third_party(x["s"]) or third_party(x["o"]))), key=key)
        if len(upper_all) > len(upper):
            log(f"{_plural(len(upper_all) - len(upper), 'axiom')} on upper-level terms come from other ontologies "
                f"bundled with the file (they involve terms of other namespaces); they are reasoned with but not "
                f"reported.")
        issue("upper", "medium", "Own axioms on upper-level terms (BFO, RO, IAO, OBI, …)", len(upper),
              [stmt(x) for x in upper])
        issue("duplicates", "medium", "Own terms that duplicate PMDco terms", len(dup_pmdco),
              [[term(d_["iri"], d_["label"]), " has the same label as PMDco's "]
               + [x for i, p_ in enumerate(d_["pmdco"]) for x in ([", "] if i else []) + [term(p_["iri"], p_["label"])]]
               for d_ in dup_pmdco])
        issue("deprecated", "medium", f"Deprecated PMDco terms used (PMDco {ref_v})", len(rv["deprecated"]),
              [[term(d_["iri"], d_["label"]), " is deprecated"]
               + (["; use ", term(d_["replaced_by"], d_["replaced_by_label"]), " instead"] if d_["replaced_by"] else
                  ["; PMDco names no replacement"]) for d_ in rv["deprecated"]])
        issue("redundant", "low", f"Restates what PMDco {ref_v} already says", len(repeated),
              [x + [" (already follows from PMDco)"] for x in repeated])
        added = sorted(strip["added"], key=key)
        issue("ann_added", "info", "Adds annotations to PMDco terms (e.g. translations)", len(added),
              [stmt(x) + ([f" (language: {x['language']})"] if x.get("language") else []) for x in added])
        high = sum(1 for i in design if i["severity"] == "high")
        log(f"Good practices on PMDco {ref_v}: " + (", ".join(f"{i['count']} × {i['title']}" for i in design)
                                                    or "no design issues") + ".")
        log(f"Done after {time.time() - t0:.0f} s.")
        now("Writing the report", 0.99)
        return {"meta": meta, "steps": steps, "checked_on": ref_v, "design_issues": design,
                "alone": {"consistent": alone["consistent"], "unsat": alone_unsat, "runs": alone.get("runs")},
                "summary": {"pmdco_version": up_version, "pmdco_version_basis": up_basis, "checked_on": ref_v,
                            "issues": len(design), "high": high, "uses_pmdco": not no_pmdco,
                            "issue_keys": [i["key"] for i in design]},
                "version_result": rv, "reference": ref.describe(), "seconds": round(time.time() - t0, 1)}

    # ---- compatibility with the PMDco aligned ontologies (symmetric): merged on a PMDco version both are
    # built on or fit, the newest such version
    up_fits = set(fits) | up_set
    log(f"Comparing with {len(ref.aos)} PMDco aligned ontologies. Each is merged with yours on the newest "
        f"PMDco version that both are built on or fit (yours: {', '.join(sorted(up_fits, key=version_key)) or 'none'}); "
        f"contradictions, changes to PMDco classes that only the combination causes, equivalences the reasoner derives "
        f"between your classes and theirs, identical labels and shared IRIs are recorded.")
    aos = {k: a for k, a in ref.aos.items() if only_aos is None or k in only_aos}
    comparisons, m, baselines = {}, max(1, len(aos)), {}
    for j, (name, ao) in enumerate(aos.items()):
        now(f"{ao['label']}: comparing labels and terms", 0.58 + 0.4 * j / m)
        shared_iris = own_entities & ao["own"]
        # same ontology: same IRI, or most own terms shared (e.g. an edit file vs. the published release)
        same = (ao["ontology_iri"] and ao["ontology_iri"] == meta["ontology_iri"]) or \
            (len(shared_iris) >= 0.5 * max(1, min(len(own_entities), len(ao["own"]))) and len(shared_iris) >= 10)
        lab_index = defaultdict(set)
        for s_, ls in ao["labels"].items():
            for l in ls:
                lab_index[l].add(s_)
        label_dups = []
        for s_, ls in up_labels.items():
            hits = {h for l in ls for h in lab_index.get(l, ()) if h != s_}
            if hits:
                label_dups.append({"iri": str(s_), "label": ref.label(s_, own),
                                   "other": [{"iri": str(h), "label": label_of(ao["graph"], h)} for h in sorted(hits)]})
        ao_version = ao.get("pmdco_version")
        ao_fit = set(ao.get("pmdco_fits") or [])
        ao_all = version_set(ao_version) | ao_fit
        on = _newest({v for v in up_fits & ao_all if ref.version_nt(v)})
        entry = {"label": ao["label"], "source": ao["source"], "same_ontology": bool(same),
                 "retrieved": ao["retrieved"], "pmdco_version": ao_version,
                 "pmdco_fits": sorted(ao_fit, key=version_key),
                 "pmdco_version_basis": ao.get("pmdco_version_basis"), "compared_on": on,
                 "upload_via": None if not on else "built on" if on in up_set else "fits",
                 "ao_via": None if not on else "built on" if on in version_set(ao_version) else "fits",
                 "shared_terms": len(shared_iris), "label_duplicates": label_dups[:80],
                 "label_duplicate_count": len(label_dups)}
        if same:
            entry.update(status="same ontology", compared_on=None)
            comparisons[name] = entry
            log(f"{ao['label']}: this is a version of the uploaded ontology ({len(shared_iris)} shared terms), "
                f"so it is not merged with it.")
            continue
        if not on:
            entry["status"] = "not compared"
            theirs = (f"built on PMDco {ao_version}" if version_set(ao_version) else "PMDco version not determinable") \
                + (f", fits {', '.join(entry['pmdco_fits'])}" if ao_fit else "")
            entry["reason"] = (f"no common PMDco version: {theirs}; yours "
                               + (f"is built on or fits {', '.join(sorted(up_fits, key=version_key))}" if up_fits else
                                  "fits no tested version and its own version is not known"))
            comparisons[name] = entry
            log(f"{ao['label']}: not compared ({entry['reason']}); {_plural(len(label_dups), 'identical label')}.")
            continue
        vnt = ref.version_nt(on)
        if on not in baselines:
            baselines[on] = classify([vnt, own_nt], f"upload + PMDco {on}")
        B_up = baselines[on]
        now(f"{ao['label']}: Konclude is reasoning over your ontology + {ao['label']} + PMDco {on}")
        B_ao = classify([vnt, ao["nt"]], f"{name} + PMDco {on}")
        P = classify([vnt, own_nt, ao["nt"]], f"upload + {name} + PMDco {on}",
                     known_unsat=set(B_up.get("unsat", [])) | set(B_ao.get("unsat", [])))
        entry.update(consistent=P["consistent"], reasoner_runs=P.get("runs"))
        pair_core = []
        if P["consistent"]:
            hP = Hierarchy(P)
            new_unsat = sorted(set(P["unsat"]) - set(B_up.get("unsat", [])) - set(B_ao.get("unsat", [])))

            def equivalences(h):
                return {(c, e) for c in (str(x) for x in own_classes) for e in h.equivalents(c)
                        if URIRef(e) in ao["own"] and URIRef(e) not in own_entities}
            pairs = equivalences(hP)
            singles = [Hierarchy(B_up), Hierarchy(B_ao)] if B_up["consistent"] and B_ao["consistent"] else []
            if singles:  # PMDco classes that get new superclasses only through the combination
                pc, pu = hierarchy_changes(ref, own, singles, [hP])
                pair_core = pc + pu
            if pairs or pair_core:  # confirm with an independent second run
                now(f"{ao['label']}: findings to confirm with a second reasoner run")
                P2 = classify([vnt, own_nt, ao["nt"]], f"upload + {name} + PMDco {on}", run=2)
                if P2["consistent"]:
                    hP2 = Hierarchy(P2)
                    pairs &= equivalences(hP2)
                    if pair_core:
                        pc, pu = hierarchy_changes(ref, own, singles, [hP, hP2])
                        pair_core = pc + pu
                else:
                    pairs, pair_core = set(), []
            equiv = [{"iri": c, "label": ref.label(c, own), "other": {"iri": e, "label": label_of(ao["graph"], e)}}
                     for c, e in sorted(pairs)]
            entry.update(new_unsat=[{"iri": x, "label": ref.label(x, own, ao["graph"])} for x in new_unsat],
                         inferred_equivalences=equiv[:80], inferred_equivalence_count=len(equiv))
        else:
            entry.update(new_unsat=[], inferred_equivalences=[], inferred_equivalence_count=0,
                         singles_consistent=B_up["consistent"] and B_ao["consistent"])
        entry["class_changes"] = [classes(c) for c in pair_core[:40]]
        entry["class_change_count"] = len(pair_core)
        if not P["consistent"] and B_up["consistent"] and B_ao["consistent"]:
            entry["status"] = "contradiction"
        elif entry.get("new_unsat"):
            entry["status"] = "contradiction"
        elif pair_core:
            entry["status"] = "changes core"
        elif entry.get("inferred_equivalence_count") or label_dups:
            entry["status"] = "overlap"
        else:
            entry["status"] = "fine"
        comparisons[name] = entry
        bits = [("merge is INCONSISTENT" if not P["consistent"] else
                 _plural(len(entry.get("new_unsat", [])), "new unsatisfiable class") if entry.get("new_unsat") else
                 "no contradiction"),
                _plural(len(pair_core), "PMDco class change"),
                _plural(entry.get("inferred_equivalence_count", 0), "derived equivalence"),
                _plural(len(label_dups), "identical label"), _plural(len(shared_iris), "shared term")]
        took = f"reasoner {P['seconds']} s" if P.get("seconds") else "reasoner result from cache"
        log(f"{ao['label']}: compared on PMDco {on}: {', '.join(bits)} ({took}).")

    summary = {"fits": fits, "newest_fit": fits[-1] if fits else None, "uses_pmdco": not no_pmdco,
               "pmdco_version": up_version, "pmdco_version_basis": up_basis,
               "own_problems": len(baseline),
               "compared_with": [k for k, c in comparisons.items() if c.get("compared_on")],
               "not_compared": [k for k, c in comparisons.items() if c["status"] == "not compared"],
               "contradictions_with": [k for k, c in comparisons.items() if c["status"] == "contradiction"],
               "core_changes_with": [k for k, c in comparisons.items() if c["status"] == "changes core"],
               "overlaps_with": [k for k, c in comparisons.items() if c["status"] == "overlap"]}
    log(f"Done after {time.time() - t0:.0f} s.")
    now("Writing the report", 0.99)
    # ---- uplifting candidates: own terms of the upload that aligned ontologies also define or need
    homes = homes_of(ref)
    up_ns = own_namespaces(meta["ontology_iri"], own_entities, own)
    prefixes = defaultdict(int)
    for x in own_entities:
        mm = ID_PREFIX.search(str(x))
        if mm and any(str(x).startswith(n_) for n_ in up_ns):
            prefixes[mm.group(1).upper()] += 1
    homes["upload"] = (max(prefixes, key=prefixes.get) if prefixes else "", up_ns)
    up = uplift_candidates([("upload", k, c) for k, c in comparisons.items()], homes, ref.pmdco_label_index())
    uplift = {kind: [x for x in items if "upload" in x["definers"]] for kind, items in up.items()}
    summary["uplift_candidates"] = len(uplift["candidates"])
    if uplift["candidates"] or uplift["use_pmdco"]:
        log(f"Uplifting candidates: {_plural(len(uplift['candidates']), 'own term')} also defined or needed by PMDco "
            f"aligned ontologies; {len(uplift['use_pmdco'])} with a label PMDco already has.")
    return {"meta": meta, "steps": steps, "versions": results, "comparisons": comparisons, "summary": summary,
            "uplift": uplift,
            "reference": ref.describe(), "seconds": round(time.time() - t0, 1)}
