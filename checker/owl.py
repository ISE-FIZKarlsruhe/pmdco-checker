"""RDF/OWL helpers: loading, import stripping, bundled-PMDco removal, declarations, axiom comparison."""
from __future__ import annotations

import re
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from .config import ROBOT

PMD = "https://w3id.org/pmd/co/"
OBO = "http://purl.obolibrary.org/obo/"
XSD = "http://www.w3.org/2001/XMLSchema#"
BUILTIN = ("http://www.w3.org/1999/02/22-rdf-syntax-ns#", "http://www.w3.org/2000/01/rdf-schema#",
           "http://www.w3.org/2002/07/owl#", XSD)
ENTITY = {OWL.Class: "class", OWL.ObjectProperty: "object property", OWL.DatatypeProperty: "datatype property",
          OWL.AnnotationProperty: "annotation property", OWL.NamedIndividual: "individual"}
LOGICAL = {RDFS.subClassOf, OWL.equivalentClass, OWL.disjointWith, RDFS.domain, RDFS.range, RDFS.subPropertyOf,
           OWL.inverseOf, OWL.equivalentProperty, OWL.propertyChainAxiom, OWL.disjointUnionOf, OWL.hasKey}
CHARACTERISTICS = {OWL.TransitiveProperty, OWL.FunctionalProperty, OWL.SymmetricProperty,
                   OWL.InverseFunctionalProperty, OWL.AsymmetricProperty, OWL.ReflexiveProperty,
                   OWL.IrreflexiveProperty}
LIST_PREDS = {OWL.intersectionOf, OWL.unionOf, OWL.members, OWL.propertyChainAxiom, OWL.disjointUnionOf, OWL.oneOf}
CLASS_OBJ = (RDFS.subClassOf, OWL.equivalentClass, OWL.disjointWith, OWL.someValuesFrom, OWL.allValuesFrom,
             OWL.onClass, OWL.complementOf)
REPLACED_BY = URIRef(OBO + "IAO_0100001")


def is_pmd(x) -> bool:
    return isinstance(x, URIRef) and str(x).startswith(PMD) and str(x).rstrip("/") != PMD.rstrip("/")


# --------------------------------------------------------------------------- loading
def _strip_import_lines(text: str) -> str:
    """Remove owl:imports in OWL Functional Syntax and OWL/XML, so ROBOT never fetches anything."""
    text = re.sub(r"^\s*Import\(<[^>]*>\)\s*$", "", text, flags=re.M)
    return re.sub(r"<Import>[^<]*</Import>", "", text)


def load(path: Path) -> tuple[Graph, str]:
    """Parse any common OWL/RDF serialisation; returns the graph and how it was read.
    Falls back to ROBOT for OWL Functional Syntax, OWL/XML and Manchester Syntax."""
    fmt = {".ttl": "turtle", ".nt": "nt", ".owl": "xml", ".rdf": "xml", ".jsonld": "json-ld", ".n3": "n3"}
    names = {"xml": "RDF/XML", "turtle": "Turtle", "nt": "N-Triples", "json-ld": "JSON-LD", "n3": "N3", None: "RDF"}
    for f in dict.fromkeys([fmt.get(path.suffix.lower()), "xml", "turtle", None]):
        try:
            g = Graph().parse(path, format=f)
            if len(g):
                return g, names.get(f, f)
        except Exception:
            pass
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / ("input" + (path.suffix or ".owl"))
        src.write_text(_strip_import_lines(path.read_text(errors="replace")))
        out = Path(d) / "out.ttl"
        p = subprocess.run(["java", "-jar", str(ROBOT), "convert", "-i", str(src), "-o", str(out)],
                           capture_output=True, text=True, timeout=900)
        if p.returncode or not out.exists():
            msg = (p.stderr or p.stdout).strip().splitlines()
            raise ValueError("The file could not be read as OWL/RDF: " + (msg[0] if msg else "unknown format"))
        return Graph().parse(out, format="turtle"), "converted with ROBOT (OWL Functional Syntax / OWL/XML / Manchester)"


def strip_imports(g: Graph) -> Graph:
    g.remove((None, OWL.imports, None))
    for top in (OWL.topDataProperty, OWL.topObjectProperty):  # vacuous; Konclude's RDF parser cannot read them
        g.remove((None, RDFS.subPropertyOf, top))
    return g


# --------------------------------------------------------------------------- removal
def _closure(g: Graph, node, out: list, seen: set):
    for p, o in g.predicate_objects(node):
        out.append((node, p, o))
        if isinstance(o, BNode) and o not in seen:
            seen.add(o)
            _closure(g, o, out, seen)
    return out


def remove_subjects(g: Graph, pred) -> int:
    """Remove all triples about IRIs matching pred, plus blank-node structures only they reach."""
    drop = [s for s in set(g.subjects()) if isinstance(s, URIRef) and pred(s)]
    todo = []
    for s in drop:
        for p, o in list(g.predicate_objects(s)):
            g.remove((s, p, o))
            if isinstance(o, BNode):
                todo.append(o)
    while todo:
        b = todo.pop()
        if (None, None, b) in g:
            continue
        for p, o in list(g.predicate_objects(b)):
            g.remove((b, p, o))
            if isinstance(o, BNode):
                todo.append(o)
    for ax in list(g.subjects(RDF.type, OWL.Axiom)):
        src = g.value(ax, OWL.annotatedSource)
        if isinstance(src, URIRef) and pred(src):
            g.remove((ax, None, None))
    return len(drop)


def strip_pmdco(g: Graph, pmdco_terms: set) -> int:
    """Remove a bundled PMDco copy: everything about terms declared in any supported PMDco version, standalone
    disjointness axioms and anonymous axioms (GCIs) whose whole signature consists of such terms."""
    n = remove_subjects(g, lambda s: s in pmdco_terms)
    for ax in list(g.subjects(RDF.type, OWL.AllDisjointClasses)) + list(g.subjects(RDF.type, OWL.AllDifferent)) \
            + list(g.subjects(RDF.type, OWL.AllDisjointProperties)):
        lst = g.value(ax, OWL.members) or g.value(ax, OWL.distinctMembers)
        if lst is not None and all(m in pmdco_terms for m in Collection(g, lst)):
            for node in [ax] + list(g.transitive_objects(lst, RDF.rest)):
                g.remove((node, None, None))
    for b in [x for x in set(g.subjects()) if isinstance(x, BNode) and (None, None, x) not in g]:
        trs = _closure(g, b, [], set())
        iris = {x for t in trs for x in (t[1], t[2]) if isinstance(x, URIRef) and not str(x).startswith(BUILTIN)}
        if iris and iris <= pmdco_terms:
            for t in trs:
                g.remove(t)
    for o in list(g.subjects(RDF.type, OWL.Ontology)):
        if str(o).rstrip("/") == PMD.rstrip("/"):
            remove_subjects(g, lambda s, o=o: s == o)
    return n


def root_bnodes(g: Graph) -> list:
    return [x for x in set(g.subjects()) if isinstance(x, BNode) and (None, None, x) not in g]


def is_logical(p, o) -> bool:
    return p in LOGICAL or (p == RDF.type and o in CHARACTERISTICS)


def is_assertion(g: Graph, p, o, props: set = frozenset()) -> bool:
    """A class or property assertion about a named individual: rdf:type with a class (not a declaration or property
    characteristic), or a statement with an object or datatype property (declared in g or listed in props)."""
    if p == RDF.type:
        return o not in ENTITY and o not in CHARACTERISTICS and not (isinstance(o, URIRef) and str(o).startswith(BUILTIN))
    if isinstance(p, URIRef) and str(p).startswith(BUILTIN):
        return False
    return p in props or (p, RDF.type, OWL.ObjectProperty) in g or (p, RDF.type, OWL.DatatypeProperty) in g


def logical_keys(g: Graph) -> set:
    """Canonical keys of all logical axioms and assertions: (subject, predicate, object) for named subjects,
    ('ROOT', structure) for anonymous axioms (GCIs, AllDisjointClasses, ...)."""
    keys = set()
    for s, p, o in g:
        if isinstance(s, URIRef) and (is_logical(p, o) or is_assertion(g, p, o)):
            keys.add((s.n3(), str(p), canon(g, o)))
    for b in root_bnodes(g):
        if (b, RDF.type, OWL.Axiom) not in g:
            keys.add(("ROOT", canon(g, b)))
    return keys


def _gc(g: Graph, b):
    todo = [b]
    while todo:
        n = todo.pop()
        if (None, None, n) in g:
            continue
        for p, o in list(g.predicate_objects(n)):
            g.remove((n, p, o))
            if isinstance(o, BNode):
                todo.append(o)


def write_nt(g: Graph, path) -> None:
    """Write g as N-Triples with canonical blank-node names and sorted lines, so the same content always gives the same
    bytes (the reasoner cache is keyed by the bytes)."""
    from rdflib.compare import to_canonical_graph
    lines = to_canonical_graph(g).serialize(format="nt").splitlines()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted({l for l in lines if l.strip()})) + "\n")


def annotation_index(g: Graph, props: set = frozenset()) -> dict:
    """{(subject, predicate): {(value, language)}} for the annotations of PMD terms (everything that is not a
    declaration, logical axiom or assertion)."""
    idx = defaultdict(set)
    for s, p, o in g:
        if is_pmd(s) and not (p == RDF.type or is_logical(p, o) or is_assertion(g, p, o, props)):
            idx[(s, p)].add((o.n3() if not isinstance(o, BNode) else canon(g, o), getattr(o, "language", None)))
    return idx


def strip_bundled(g: Graph, pmdco_terms: set, known: set, other: set | None = None, ann: dict | None = None,
                  ann_other: dict | None = None, props: set = frozenset()) -> dict:
    """Remove a bundled PMDco copy axiom by axiom.

    For terms that occur in PMDco (PMD terms and the BFO/RO/IAO/OBI/... terms PMDco ships), every logical axiom and
    assertion whose key is in known (the bundled copy) is removed; all others are kept: they are the ontology's own
    statements about these terms and are reasoned with. Declarations are kept.

    known: keys that count as bundled: those of every PMDco version, or, if the version the ontology is built on is
      known, only those of that version. other: the keys of the other versions in that case; statements about PMD
      terms found there are kept and listed under "other_version" instead of being removed. For the upper-level terms
      PMDco ships (BFO, RO, IAO, OBI, …) and for anonymous axioms, every PMDco version counts as bundled: which BFO
      state an ontology brings along says nothing about the PMDco version it is built on.
    ann / ann_other: annotation_index() of the built-on version (or all versions) and of the other versions. Without
      ann, every annotation of a PMDco term is removed (as before). With ann, annotations of PMD terms that PMDco has
      are removed; one with another value in the same language is kept as an "override", one in a language or with a
      property PMDco does not have is kept as "added", one from another version is listed under "other_version".
    Anonymous axioms over PMDco terms only are removed if PMDco contains them; the others are returned in "gcis"."""
    removed, kept, assertions, other_version, overrides, added = 0, [], [], [], [], []
    for s in [x for x in set(g.subjects()) if isinstance(x, URIRef) and x in pmdco_terms]:
        for p, o in list(g.predicate_objects(s)):
            if p == RDF.type and o in ENTITY:
                continue
            item = {"term": str(s), "predicate": str(p), "value": canon(g, o), "s": s, "p": p, "o": o}
            if is_logical(p, o) or is_assertion(g, p, o, props):
                key = (s.n3(), str(p), canon(g, o))
                if key in known:
                    pass  # part of the bundled copy: removed below
                elif other is not None and key in other:
                    if not is_pmd(s):
                        pass  # upper-level term (BFO, RO, …) as some PMDco version ships it: bundled, removed below
                    else:
                        other_version.append({**item, "key": key})
                        continue
                else:
                    (kept if is_logical(p, o) else assertions).append(item)
                    continue
            elif ann is not None and is_pmd(s):
                val = (o.n3() if not isinstance(o, BNode) else canon(g, o), getattr(o, "language", None))
                mine = ann.get((s, p), set())
                if val not in mine:
                    if ann_other is not None and val in ann_other.get((s, p), set()):
                        other_version.append({**item, "annotation": True})
                    elif any(lang == val[1] for _, lang in mine):
                        overrides.append({**item, "pmdco": sorted(v for v, lang in mine if lang == val[1])})
                    else:
                        added.append({**item, "language": val[1]})
                    continue
            g.remove((s, p, o))
            removed += 1
            if isinstance(o, BNode):
                _gc(g, o)
    for ax in list(g.subjects(RDF.type, OWL.Axiom)):
        src = g.value(ax, OWL.annotatedSource)
        if isinstance(src, URIRef) and src in pmdco_terms and (src, g.value(ax, OWL.annotatedProperty),
                                                                  g.value(ax, OWL.annotatedTarget)) not in g:
            for t in _closure(g, ax, [], set()):
                g.remove(t)
    gcis = []
    for b in root_bnodes(g):
        if (b, RDF.type, OWL.Axiom) in g or (b, RDF.first, None) in g:  # axiom annotations, stray RDF lists
            continue
        trs = _closure(g, b, [], set())
        iris = {x for t in trs for x in (t[1], t[2]) if isinstance(x, URIRef) and not str(x).startswith(BUILTIN)}
        if iris and iris <= pmdco_terms:
            if ("ROOT", canon(g, b)) in known or (other is not None and ("ROOT", canon(g, b)) in other):
                for t in trs:
                    g.remove(t)
                removed += 1
            else:
                gcis.append(b)
    for o in list(g.subjects(RDF.type, OWL.Ontology)):
        if str(o).rstrip("/") == PMD.rstrip("/"):
            for p, v in list(g.predicate_objects(o)):
                g.remove((o, p, v))
    return {"removed": removed, "kept": kept, "assertions": assertions, "other_version": other_version,
            "overrides": overrides, "added": added, "gcis": gcis, "anonymous_kept": len(gcis)}


def declare_missing(g: Graph, kinds_hint: dict) -> int:
    """Declare IRIs used in logical positions but declared nowhere (Konclude needs this for RDF input)."""
    declared = set(g.subjects(RDF.type, None))
    kind = {}

    def want(iri, k):
        if isinstance(iri, URIRef) and iri not in declared and not str(iri).startswith(BUILTIN):
            kind.setdefault(iri, k)
    for s, p, o in g:
        if p in CLASS_OBJ:
            want(o, OWL.Class)
            if p in (RDFS.subClassOf, OWL.equivalentClass, OWL.disjointWith):
                want(s, OWL.Class)
        elif p == RDF.type and isinstance(o, URIRef) and not str(o).startswith(BUILTIN):
            want(o, OWL.Class)
        elif p in (OWL.intersectionOf, OWL.unionOf) or (p == OWL.members and (s, RDF.type, OWL.AllDisjointClasses) in g):
            for m in Collection(g, o):
                want(m, OWL.Class)
        elif p == OWL.onProperty:
            filler = g.value(s, OWL.someValuesFrom) or g.value(s, OWL.allValuesFrom) or g.value(s, OWL.hasValue)
            data = isinstance(filler, Literal) or (isinstance(filler, URIRef) and str(filler).startswith(XSD)) \
                or (s, OWL.onDataRange, None) in g
            want(o, OWL.DatatypeProperty if data else OWL.ObjectProperty)
        elif p == RDFS.domain:
            want(o, OWL.Class)
    for iri, k in kind.items():
        g.add((iri, RDF.type, kinds_hint.get(iri, k)))
    return len(kind)


# --------------------------------------------------------------------------- comparison helpers
def canon(g: Graph, node, depth=0) -> str:
    """Order-independent string form of a (possibly anonymous) expression."""
    if not isinstance(node, BNode) or depth > 20:
        return node.n3() if hasattr(node, "n3") else str(node)
    parts = []
    for p, o in g.predicate_objects(node):
        if p in LIST_PREDS:
            items = [canon(g, m, depth + 1) for m in Collection(g, o)]
            if p != OWL.propertyChainAxiom:
                items.sort()
            parts.append(f"{p.n3()}[{','.join(items)}]")
        else:
            parts.append(f"{p.n3()}={canon(g, o, depth + 1)}")
    return "(" + ";".join(sorted(parts)) + ")"


def pmd_axiom_keys(g: Graph) -> set:
    """Logical axioms on PMDco terms in canonical form."""
    keys = set()
    for s, p, o in g:
        if is_pmd(s) and (p in LOGICAL or (p == RDF.type and o in CHARACTERISTICS)):
            keys.add((str(s), str(p), canon(g, o)))
    return keys


def label_of(g: Graph, iri) -> str:
    iri = URIRef(iri)
    ls = [l for l in g.objects(iri, RDFS.label) if isinstance(l, Literal)]
    en = [str(l) for l in ls if l.language == "en"] or [str(l) for l in ls if not l.language] or [str(l) for l in ls]
    return en[0] if en else ""


def norm_label(s: str) -> str:
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)  # camelCase
    return re.sub(r"[\s_\-]+", " ", s).strip().lower()


def labels_by_entity(g: Graph, subjects=None) -> dict:
    out = defaultdict(set)
    for p in (RDFS.label, SKOS.prefLabel):
        for s, l in g.subject_objects(p):
            if isinstance(s, URIRef) and isinstance(l, Literal) and (subjects is None or s in subjects) \
                    and (l.language in (None, "en")):
                out[s].add(norm_label(str(l)))
    return out


def entity_kinds(g: Graph) -> dict:
    kinds = defaultdict(set)
    for t, k in ENTITY.items():
        for s in g.subjects(RDF.type, t):
            if isinstance(s, URIRef):
                kinds[s].add(k)
    return kinds
