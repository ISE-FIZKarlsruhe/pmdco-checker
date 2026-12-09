# PMDco checker

Web app with three tools, introduced on a landing page (`/`) and meant to be used in this order. Every result has a
permanent link, and every result page can run the other tools on the same file ("Same file" buttons, no new upload).

* **1 · Version readability** (`/detect` → `/d/<id>`): can tools detect which PMDco version an ontology is built on?
  Seconds, no reasoner (details below).
* **2 · Good practices** (`/practices` → `/p/<id>`): does the ontology respect PMDco? Checked on the PMDco version it
  is built on (if that version is not tested: the first tested release after it; if unknown: the newest version).
  Design issues with severity, "why" and "how to fix": contradictions with PMDco, own axioms on PMDco terms, PMDco
  classes that get new superclasses, own IRIs in the PMDco namespace, PMDco terms the version does not contain,
  type conflicts (high); own axioms on upper-level terms, duplicates of PMDco terms, deprecated terms (medium).
  Own axioms on PMDco terms count as "changes the meaning" only if they do not follow from that PMDco version
  (`entailed_by_pmdco()` in `checker/analysis.py`: named superclasses from PMDco's hierarchy; class expressions,
  disjointness, domains and ranges via one extra reasoner run with test classes; property hierarchy axioms against
  PMDco's stated property hierarchy). Axioms that follow from PMDco are a recommendation: "restates what PMDco
  already says" (low).
  Further rules: if the version an ontology is built on is known, only that version's statements count as the bundled
  PMDco copy; statements that only other versions contain are kept and reported ("Contains PMDco statements from
  another version", medium). Equivalences, inverses and superclass links between PMDco terms and external ontologies
  (neither PMDco, its upper-level terms, nor the ontology's own namespace) are reported ("Links PMDco terms with
  external ontologies", medium); equivalences with own terms are fine unless they lead to a contradiction. Statements
  about PMDco individuals are kept and reasoned with, and only reported when they refer to external ontologies.
  General (anonymous) axioms over PMDco terms go through the same entailment test as named ones. Own labels or
  definitions in a language PMDco covers are "Overrides PMDco labels or definitions" (medium); added translations and
  annotations are listed for information. Class expressions are shown in Manchester style ("p some C").
  About a minute (one reasoner run).
* **3 · Compatibility** (`/check` → `/r/<id>`): with which PMDco versions and which other ontologies can it be used?
  A few minutes.
  * **PMDco versions** (default 3.0.0, 3.1.0, 3.1.1, 3.1.2): the ontology *fits* a version if it behaves on it exactly
    as on the version it is built on: the merge is consistent and every problem on that version (missing term, type
    conflict, unsatisfiable class, PMDco class change) also occurs on its own version. Problems occurring on its own
    version are design issues (tool 2) and do not count here. Without a known own version, the problems occurring on
    every tested version are the baseline. Results: fits / fits, deprecated terms / does not fit / no PMDco terms.
  * **Other application ontologies** (10 PMDco aligned ontologies, `data/aos/aos.json`): merged with the upload on the
    newest PMDco version both are built on or fit (symmetric). Reported: contradictions (inconsistency, new
    unsatisfiable classes), PMDco classes that get new superclasses only through the combination, equivalences the
    reasoner derives, identical labels, shared IRIs. Ontologies without a common version are "not compared".

* **PMDco aligned ontologies** (`/aos`): dashboard of the 10 PMDco aligned ontologies — a matrix ontology × PMDco version
  (fits / deprecated / does not fit, built-on version marked) and a compatibility matrix ontology × ontology (each pair
  merged like an upload: contradiction, changes PMDco classes, overlapping terms, no conflict, no common version, one
  includes the other), with the findings per pair. Computed by `scripts/build_reference.py --matrix`
  (`data/aos/matrix.json`, 45 pairs, roughly an hour). It replaces the reference-ontology tables on the other pages.
  Each result in the version table that is not a plain "fits" links to a short report (problems the version causes,
  deprecated terms; stored by `--compat` in `data/aos/versions.json`), like the pair results of the matrix.
  The dashboard also lists **uplifting candidates**: terms that several aligned ontologies define as their own (or
  that one defines and others need), found through the identical labels and derived equivalences of the pairwise
  comparisons; candidates to move into PMDco. Labels PMDco already has are listed separately ("use the PMDco term").
  Terms of other vocabularies (NFDIcore, OBI, UO, …) and ontologies bundled in others do not count. The compatibility
  report shows the same for an upload: its own terms that aligned ontologies define or need as well.

Each problem is reported once: issues of the ontology itself under good practices, problems caused by another PMDco
version or by combining ontologies under compatibility.

Each PMDco aligned ontology is used in its most recent official GitHub release (the main branch for ontologies
without a release; `release` / `release_date` in `aos.json`, release files in `data/aos/releases/`).
The PMDco version of each PMDco aligned ontology is stored in `aos.json` (`pmdco_version`) by
`scripts/build_reference.py`. With `--compat` (about 30 min) it also runs the compatibility test on every PMDco
version (`run(..., mode="versions")`) and stores `pmdco_fits` (versions it fits), `pmdco_compatible` (fits without
own problems) and `pmdco_results`.

The **Version readability** tool (`/detect`, title "Is your PMDco version really machine-readable?"), checks whether tools can detect automatically which PMDco version an ontology is based on — the prerequisite for comparing and checking ontologies across PMDco.
It takes seconds and needs no reasoner. Evidence:

* *declared*: the ODK configuration (`mirror_from` of the PMDco import in `src/ontology/<id>-odk.yaml`) at the
  release tag matching the ontology's `owl:versionInfo`/`owl:versionIRI`, a PMDco import in the edit file, the header
  of `imports/pmdco_import.owl`, versioned PMDco IRIs in the file (`owl:imports …/pmd/co/3.0.0`), the header of a
  bundled PMDco copy. Unversioned sources are resolved to the PMDco release current at the tag's commit date
  (`data/pmdco/releases.json`).
* *derived*: axiom and label/definition fingerprints of the bundled PMDco copy against every PMDco 3.x version
  (alpha, rc and releases), and the range of versions that contain every PMDco term used.

The result page also shows **how to make your PMDco version machine-readable**: 11 recommendations, each evaluated
for the ontology (fulfilled / not fulfilled / not applicable) with a fix built from the values found: `doap:repository`
in the header; a tag per release; tag = `v` + `owl:versionInfo`; consistent `owl:versionIRI`/`owl:versionInfo`; a
versioned `mirror_from` in the ODK configuration; no development states of PMDco (`-dev`, branches); only PMDco terms
that exist in the declared version; bundled copy = declared version; no deprecated PMDco terms; and, for w3id-based
IRIs only, working redirects (with and without `Accept` header) and a version IRI that delivers exactly that release. Each
recommendation has an "ⓘ Why does this matter?" explanation; for the w3id checks the page lists every test request
with its result, says what is needed, and suggests `.htaccess` rules for the w3id repository whose targets were
checked to exist (and, for the version IRI, the release file at the matching tag).

The repository comes from the upload URL (GitHub raw or blob links carry repository and tag), the form, or the
ontology header (`doap:repository`, `schema:codeRepository`, …). It is only used if it is built with the Ontology
Development Kit (a `src/ontology/*-odk.yaml` exists). Tags are read with `git ls-remote`; only the commit date of an
unversioned source needs the GitHub API. Results are stored under `/d/<id>` and `/d/<id>.json`.

Results are stored in one folder per day (UTC), each result in a folder whose name starts with its creation time,
so the newest is always last:

```
reports/check/2026-12-03/2026-12-03T14-30-22-<id>/      compatibility checks (input, status, report.json, meta.json)
reports/practices/2026-12-03/2026-12-03T14-30-40-<id>/  good-practices checks (same files)
reports/detect/2026-12-03/2026-12-03T14-31-05-<id>/   PMDco version detections (input, result.json, meta.json)
```

Links use only the id; the folder is looked up by it (the newest one, if a check was repeated after an error).
Results in the earlier flat layout (`reports/<id>`) are moved into this structure when the app starts.

Reports live under `/r/<id>`, `/p/<id>`, `/d/<id>` (HTML), with `.json` and (for queued checks) `/status`. Every
check gets its own random id. Pages are rendered from the stored JSON on every request. Above each check button the
user chooses how long the report is kept (24 hours by default, up to unlimited); expired reports are removed
automatically, and the creator gets a link to delete a report earlier.

## Logo

`brand/` holds the logo for reuse: `logo.svg` (icon + wordmark), `logo-stacked.svg`, `-dark` variants for dark
backgrounds, `icon.svg` (the favicon) and PNG exports. The icon is a body-centred cubic unit cell whose centre atom is
green; the wordmark is Share (the Platform MaterialDigital navigation font) converted to outlines, so the SVGs need no font
(`brand/fonts`, SIL Open Font License). Rebuild with `python3 scripts/make_logo.py`; the icon itself is
`FAVICON_SVG` in `checker/report.py`.

## Run

```bash
pip install -r requirements.txt          # Python 3.11
# system (Debian/Ubuntu): openjdk-17-jre-headless, and for Konclude:
#   libjemalloc2 libqt5core5a libqt5network5 libqt5xml5 libqt5concurrent5 librdf0 libraptor2-0 librasqal3
uvicorn checker.web:app --host 0.0.0.0 --port 8000 --workers 1
```

or with Docker:

```bash
docker build -t pmdco-checker .
docker run -p 8000:8000 -v pmdco-reports:/reports -v pmdco-cache:/app/data/cache \
       -e PUBLIC_BASE_URL=https://checker.example.org pmdco-checker
```

Keep `--workers 1`: checks run one at a time from an in-process queue (Konclude uses all cores). The first check
after a start computes the reference baselines (about 10 minutes, cached in `data/cache`); later checks take a few
minutes each.

| Variable | Default | Meaning |
|---|---|---|
| `PUBLIC_BASE_URL` | – | base URL shown as permanent link in reports |
| `PMDCO_VERSIONS` | `3.0.0 3.1.0 3.1.1 3.1.2` | versions to test, files in `data/pmdco/<v>.ttl` |
| `UNRELEASED_VERSIONS` | – | versions to mark "unreleased" in reports (e.g. a release candidate) |
| `PAIR_BASE_VERSION` | `3.1.2` | PMDco version for the label comparison with PMDco (duplicates) |
| `MAX_UPLOAD_MB` | `50` | upload limit |
| `KONCLUDE_TIMEOUT`, `KONCLUDE_RETRIES` | `300`, `2` | limit per reasoner run and restarts after a hang |
| `KONCLUDE`, `ROBOT_JAR` | `tools/…` | reasoner binary and ROBOT jar |
| `CHECKER_REPORTS` | `reports/` | where reports are stored (mount a volume) |

## Testing

`tests/data/` holds 13 small test ontologies, each provoking one result. `tests/expected.json` states what the
report must say for each of them, and `tests/run_tests.py` uploads them to a running checker, waits for the
reports and compares (standard library only):

```bash
python3 tests/run_tests.py --base http://localhost:8000          # all tests
python3 tests/run_tests.py --base http://localhost:8000 --only 06 07
```

| File | What it does | Expected |
|---|---|---|
| `01-compatible.ttl` | subclasses of *material* and *tensile testing process* | compatible with all versions |
| `02-deprecated.ttl` | uses *mechanical property* (deprecated in 3.1.0) | compatible with 3.0.0, warnings from 3.1.0 |
| `03-missing-term.ttl` | uses `PMD_0040129`, in no release | missing term in all versions |
| `04-newer-term.ttl` | uses *intensive property* (new in 3.1.0) | missing in 3.0.0, compatible from 3.1.0 |
| `05-type-conflict.ttl` | uses the datatype property *has value* as a class | type conflict in all versions |
| `06-force-as-realizable.ttl` | a *force* realised in a process | contradiction with 3.1.0 and 3.1.1 only (force is a quality there) |
| `07-unsatisfiable.ttl` | a class that is both a material and a process | contradiction with all versions |
| `08-changes-core.ttl` | states *tensile testing process* ⊑ *manufacturing process* | changes PMDco (or contradiction) |
| `09-no-pmdco.ttl` | uses only BFO | "no PMDco 3.x terms used" |
| `10-duplicates.ttl` | own *polymer* and *original gauge length* | duplicate of PMDco, overlap with TTO |
| `11-contradicts-tto.ttl` | declares TTO's *original gauge length* a process | contradiction with TTO |
| `12-compatible-functional-syntax.ofn` | test 01 in OWL Functional Syntax | read via ROBOT, compatible |
| `13-invalid.owl` | not an ontology | error page |

Detection tests (`tests/data/detect/`, `tests/expected_detect.json`; a few seconds, needs network for the
GitHub repositories):

```bash
python3 tests/run_tests.py --base http://localhost:8000 --detect
```

A full run takes about 1–1.5 hours on 10 cores (each file needs about 14 reasoner runs); repeated runs use the
cache and finish in seconds. You can also upload the files by hand on the start page and compare with the table.

## Update the reference data

* New PMDco version: add `data/pmdco/<version>.ttl` (a `-full` release) and set `PMDCO_VERSIONS`.
* PMDco aligned ontologies: put the release file into `data/aos/sources/<id>.<ext>`, add an entry
  (label, source, retrieved) to `data/aos/aos.json` and run `python3 scripts/build_reference.py`. It writes
  `data/aos/<id>.nt`, the ontology's own content prepared exactly like an upload.

## Notes

* `tools/` holds the FIZ Konclude builds; the binary for the current CPU is picked by its ELF header
  (`…-Linux-amd64` is an ARM build, `…-Linux-x64` the x86-64 one).
* Konclude occasionally hangs (about 15 minutes for inputs it normally classifies in 10 s). Each run is limited to
  `KONCLUDE_TIMEOUT` seconds and restarted up to `KONCLUDE_RETRIES` times.
* Konclude occasionally produced a wrong result in tests. Any inconsistency or unsatisfiable class it reports is
  therefore confirmed by a second run (a third one decides if the two disagree).
* Uploaded files are only parsed. `owl:imports` are removed before any conversion, so nothing is fetched from the
  network except a URL the user submits.
* A bundled PMDco copy is removed axiom by axiom: only statements that literally occur in some PMDco 3.x version
  (including alpha and rc versions) are removed. An ontology's own axioms about PMDco terms or about the upper-level
  terms PMDco ships (BFO, RO, IAO, OBI, …) stay and are reasoned with.
* Not covered: external imports that are not bundled in the uploaded file are not fetched.
