"""HTML pages: report (static, permanent), progress page, upload page."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

STYLE = """
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Yantramanav:wght@300;400;500;700&family=Share:wght@400;700&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* Look and feel of the Platform MaterialDigital (material-digital.de): blue #27529c, green #80a733, ink #161c2d,
   Yantramanav for text, Share for navigation and labels. Layout: one reading column. */
:root {
  --bg: #f4f6fa; --surface: #ffffff; --ink: #161c2d; --muted: #59627a; --line: #dfe4ee;
  --accent: #27529c; --accent-hover: #3263b8; --deep: #10406e; --green: #80a733; --green-light: #bdd34e;
  --ok: #4c7a1c; --ok-bg: #edf5dc; --warn: #8a6a00; --warn-bg: #fbf1cf; --core: #a4520f; --core-bg: #fde6d2;
  --broken: #b3261e; --broken-bg: #fbdcd9; --incoh: #ffffff; --incoh-bg: #7a1d1a; --neutral-bg: #e8ecf3;
  --shadow: 0 1px 2px rgba(22,28,45,.06), 0 2px 8px rgba(22,28,45,.04);
  --shadow-lift: 0 20px 25px -5px rgba(0,0,0,.12), 0 10px 10px -5px rgba(0,0,0,.04);
  --font-body: "Yantramanav", system-ui, sans-serif;
  --font-head: "Yantramanav", system-ui, sans-serif;
  --font-label: "Share", "Yantramanav", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, monospace;
  color-scheme: light;
}
@media (prefers-color-scheme: dark) { :root {
  --bg: #0e1524; --surface: #152036; --ink: #e6eaf2; --muted: #9ba7be; --line: #26324a;
  --accent: #8fb0ec; --accent-hover: #adc6f2; --deep: #0a2a4a; --green: #a8c95a; --green-light: #cfe27a;
  --ok: #b5d86a; --ok-bg: #24321a; --warn: #f0cf6b; --warn-bg: #3a3215; --core: #f5a66a; --core-bg: #43291a;
  --broken: #ff9a91; --broken-bg: #4a1f1c; --incoh: #ffe1de; --incoh-bg: #8c2722; --neutral-bg: #222d44;
  --shadow: 0 1px 2px rgba(0,0,0,.3); --shadow-lift: 0 16px 24px -6px rgba(0,0,0,.5); color-scheme: dark } }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16.5px/1.55 var(--font-body); }
body::before { content: ""; display: block; height: 5px; background: linear-gradient(90deg, var(--accent), var(--green)); }
.wrap { max-width: 1080px; margin: 0 auto; padding-block: 28px 64px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px));
  display: grid; gap: 26px; }
h1, h2, h3 { font-family: var(--font-head); font-weight: 700; margin: 0; text-wrap: balance; color: var(--ink); }
h1 { font-size: 2rem; line-height: 1.12; letter-spacing: -.01em; } h2 { font-size: 1.4rem; } h3 { font-size: 1.06rem; font-weight: 500; }
p { margin: 0; max-width: 72ch; }
a { color: var(--accent); text-underline-offset: 2px; } a:hover { color: var(--accent-hover); }
.muted { color: var(--muted); }
.mono, code { font-family: var(--font-mono); font-size: .86em; overflow-wrap: anywhere; }
.eyebrow { font-family: var(--font-label); font-size: .82rem; text-transform: uppercase; letter-spacing: .1em; color: var(--green); font-weight: 700; }
@media (prefers-color-scheme: light) { .eyebrow { color: #5f8a1f; } }
section { display: grid; gap: 12px; min-width: 0; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; display: grid; gap: 10px; min-width: 0; box-shadow: var(--shadow); }
.chip { display: inline-flex; align-items: center; padding: 1px 8px; border-radius: 4px; font-weight: 600;
  font-size: .78rem; white-space: nowrap; }
.s-compatible, .s-fine, .s-fits { background: var(--ok-bg); color: var(--ok); }
.s-warnings, .s-overlap, .s-deprecated { background: var(--warn-bg); color: var(--warn); }
.s-changes-core { background: var(--core-bg); color: var(--core); }
.s-broken, .s-does-not-fit { background: var(--broken-bg); color: var(--broken); }
.reuse { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.reuse form { display: inline; }
.btn.btn-ghost, button.btn-ghost { background: transparent; color: var(--accent); }
.btn.btn-ghost:hover, button.btn-ghost:hover { background: var(--accent); color: #fff; }
.s-incoherent, .s-contradiction { background: var(--incoh-bg); color: var(--incoh); }
.s-same-ontology, .s-error, .s-no-pmdco, .s-not-compared { background: var(--neutral-bg); color: var(--muted); }
.issues { display: grid; gap: 10px; }
.keep { border: 1px solid var(--line); border-radius: 8px; padding: 10px 14px; margin: 0; display: flex; flex-wrap: wrap;
  gap: 6px 18px; align-items: center; }
.keep legend { font-weight: 500; padding: 0 4px; }
.keep label { display: inline-flex; gap: 6px; align-items: center; font-weight: 400; }
.keep p { flex-basis: 100%; font-size: .86rem; }
.delkey { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-size: .86rem; color: var(--muted); }
.delkey input { flex: 1 1 260px; min-width: 0; font: inherit; font-family: var(--font-mono); font-size: .8rem; padding: 3px 6px;
  border: 1px solid var(--line); border-radius: 5px; background: var(--bg); color: var(--muted); }
.delkey button { font-size: .8rem; padding: 3px 10px; background: transparent; color: var(--accent); border-color: var(--line); }
.delkey button:hover { background: var(--neutral-bg); color: var(--accent); border-color: var(--line); }
table.mx { width: auto; }
table.mx th, table.mx td { text-align: center; padding: 6px 8px; white-space: nowrap; }
table.mx th.rowh, table.mx td.rowh { text-align: left; }
table.mx td a { color: inherit; text-decoration: none; display: block; font-weight: 600; font-size: .8rem; }
table.mx td.diag { background: var(--line); }
table.mx thead th.colh { writing-mode: vertical-rl; transform: rotate(180deg); text-transform: none; letter-spacing: 0;
  font-size: .8rem; padding: 8px 4px; vertical-align: bottom; }
.legend { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; font-size: .86rem; }
.issue a, .rec a { text-underline-offset: 3px; }
.issue { background: var(--surface); border: 1px solid var(--line); border-left: 5px solid var(--broken); border-radius: 8px;
  padding: 12px 14px; display: grid; gap: 6px; }
.issue.sev-medium { border-left-color: var(--warn); }
.issue.sev-low { border-left-color: var(--accent); }
.issue.sev-info { border-left-color: var(--line); }
.issue h3 { display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; font-size: 1.02rem; margin: 0; }
.issue .n { font-family: var(--font-head); font-size: 1.15rem; }
.sev { padding: 1px 8px; border-radius: 4px; font-size: .76rem; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; }
.sev-high .sev { background: var(--broken-bg); color: var(--broken); }
.sev-medium .sev { background: var(--warn-bg); color: var(--warn); }
.sev-low .sev { background: var(--neutral-bg); color: var(--accent); }
.sev-info .sev { background: var(--neutral-bg); color: var(--muted); }
.tools { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }
.tool { background: var(--surface); border: 1px solid var(--line); border-top: 4px solid var(--accent); border-radius: 10px;
  padding: 18px; display: grid; gap: 10px; align-content: start; box-shadow: var(--shadow); transition: transform .15s, box-shadow .15s; }
.tool:hover { transform: translateY(-3px); box-shadow: var(--shadow-lift); }
.tool h2 { margin: 0; } .tool .num { color: var(--green); font-family: var(--font-label); font-weight: 700; text-transform: uppercase; letter-spacing: .08em; font-size: .85rem; }
.tool ul { margin: 0; padding-left: 18px; display: grid; gap: 4px; }
select { font: inherit; padding: 7px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface);
  color: var(--ink); max-width: 100%; }
.tabs { display: flex; gap: 2px 6px; border-bottom: 1px solid var(--line); flex-wrap: wrap; font-family: var(--font-label); }
.tabs a { padding: 10px 12px 8px; border-bottom: 3px solid transparent; text-decoration: none; font-weight: 400;
  font-size: 1.02rem; color: var(--muted); margin-bottom: -1px; }
.tabs a[aria-current="page"] { color: var(--accent); border-bottom-color: var(--green); font-weight: 700; }
.tabs a:hover { color: var(--accent); border-bottom-color: var(--line); }
details.why { border: 0; padding: 0; margin-top: 2px; }
details.why summary { font-weight: 500; font-size: .86rem; color: var(--accent); list-style: none; }
details.why summary::-webkit-details-marker { display: none; }
details.why p { margin-top: 4px; padding: 8px 10px; background: var(--bg); border-radius: 6px; font-size: .9rem; }
.need { font-size: .92rem; max-width: 100ch; } .need b { font-weight: 600; }
ul.probe { margin: 4px 0 0; padding-left: 18px; font-size: .85rem; font-family: var(--font-mono); }
ul.probe li { overflow-wrap: anywhere; }
pre.fix { margin: 6px 0 0; padding: 8px 10px; background: var(--bg); border: 1px solid var(--line); border-radius: 6px;
  font-family: var(--font-mono); font-size: .8rem; white-space: pre-wrap; overflow-wrap: anywhere; }
.rec { display: grid; gap: 4px; padding-block: 10px; border-bottom: 1px solid var(--line); }
.rec:last-child { border-bottom: 0; }
.rec h3 { display: flex; gap: 8px; align-items: baseline; font-size: 1rem; }
.mark { font-weight: 700; } .mark-fail { color: var(--broken); } .mark-ok { color: var(--ok); } .mark-na { color: var(--muted); }
.light { display: flex; gap: 14px; align-items: flex-start; padding: 14px 16px; border-radius: 8px; border: 1px solid; }
.light .dot { flex: none; width: 22px; height: 22px; border-radius: 50%; margin-top: 2px; }
.light b { font-size: 1.05rem; } .light ul { margin: 6px 0 0; padding-left: 18px; }
.light-green { background: var(--ok-bg); border-color: var(--ok); color: var(--ink); } .light-green .dot { background: var(--ok); }
.light-yellow { background: var(--warn-bg); border-color: var(--warn); color: var(--ink); } .light-yellow .dot { background: var(--warn); }
.light-red { background: var(--broken-bg); border-color: var(--broken); color: var(--ink); } .light-red .dot { background: var(--broken); }
.answer { font-family: var(--font-head); font-size: 2.2rem; line-height: 1.1; }
.k-declared { background: var(--ok-bg); color: var(--ok); } .k-derived { background: var(--neutral-bg); color: var(--ink); }
footer.foot { border-top: 1px solid var(--line); padding-top: 16px; margin-top: 8px; font-size: .86rem; color: var(--muted);
  display: grid; gap: 6px; }
footer.foot .row { display: flex; flex-wrap: wrap; gap: 6px 18px; justify-content: space-between; }
footer.foot .heart { color: var(--broken); }
.hero { display: grid; gap: 12px; }
.hero h1 { font-size: 2.2rem; }
.lead { font-size: 1.08rem; max-width: 70ch; }
.steps3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 4px 0 0; padding: 0; list-style: none; counter-reset: st; }
.steps3 li { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; counter-increment: st; box-shadow: var(--shadow); }
.steps3 li::before { content: counter(st); display: inline-grid; place-items: center; width: 1.6em; height: 1.6em; margin-right: 8px;
  border-radius: 50%; background: var(--green); color: #fff; font-weight: 700; font-size: .85rem; font-family: var(--font-label); }
.busy { position: fixed; inset: 0; display: grid; place-items: center; background: color-mix(in srgb, var(--bg) 82%, transparent);
  z-index: 10; padding: 16px; }
.busy .box { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 20px 22px; max-width: 460px;
  width: 100%; display: grid; gap: 12px; box-shadow: 0 8px 30px rgba(0,0,0,.12); }
.bar.moving > i, .busy .bar > i { background-image: repeating-linear-gradient(45deg, rgba(255,255,255,.28) 0 10px, transparent 10px 20px);
  background-size: 28px 28px; animation: stripes 1s linear infinite; }
.busy .bar > i { width: 100% !important; }
@keyframes stripes { to { background-position: 28px 0; } }
@media (prefers-reduced-motion: reduce) { .bar.moving > i, .busy .bar > i { animation: none; } }
nav.top { display: flex; justify-content: space-between; align-items: center; gap: 12px; font-size: .9rem; }
nav.top a { font-weight: 600; text-decoration: none; }
nav.top a:hover { text-decoration: underline; }
ol.steps { margin: 0; padding-left: 20px; display: grid; gap: 8px; max-width: 86ch; }
.facts { display: grid; grid-template-columns: max-content 1fr; gap: 3px 16px; font-size: .9rem; margin: 0; }
.facts dt { color: var(--muted); } .facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
.tile { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; display: grid; gap: 4px; box-shadow: var(--shadow); }
.tile b { font-family: var(--font-label); font-size: 1.45rem; line-height: 1.15; color: var(--accent); }
.tbl { overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--shadow); }
table { border-collapse: collapse; width: 100%; font-size: .88rem; font-variant-numeric: tabular-nums; }
th, td { padding: 7px 10px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
thead th { font-family: var(--font-label); font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); font-weight: 700; }
tbody tr:last-child td { border-bottom: 0; }
details { border-top: 1px solid var(--line); padding-top: 8px; }
summary { cursor: pointer; font-weight: 500; }
summary:focus-visible, a:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
ul.items { margin: 6px 0 0; padding-left: 18px; display: grid; gap: 3px; font-size: .88rem; }
ul.items li { overflow-wrap: anywhere; }
.link { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.link input { flex: 1 1 320px; min-width: 0; font: inherit; font-family: var(--font-mono); font-size: .85rem; padding: 6px 8px;
  border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--ink); }
button, .btn { font: inherit; font-family: var(--font-label); font-weight: 700; letter-spacing: .02em; padding: 8px 16px;
  border-radius: 6px; border: 1px solid var(--accent); background: var(--accent); color: #fff; cursor: pointer;
  text-decoration: none; transition: background .15s, border-color .15s; }
button:hover, .btn:hover { background: var(--accent-hover); border-color: var(--accent-hover); color: #fff; }
.bar { height: 8px; background: var(--line); border-radius: 4px; overflow: hidden; }
.bar > i { display: block; height: 100%; background: var(--accent); }
form { display: grid; gap: 14px; }
label { display: grid; gap: 4px; font-weight: 500; }
input[type=file], input[type=url] { font: inherit; padding: 8px; border: 1px solid var(--line); border-radius: 6px;
  background: var(--surface); color: var(--ink); min-width: 0; }
.ol { margin: 0; padding-left: 20px; display: grid; gap: 6px; max-width: 80ch; }
</style>"""

LABEL = {"fits": "fits", "deprecated": "fits, deprecated terms", "does not fit": "does not fit",
         "fine": "no conflict", "overlap": "overlapping terms", "contradiction": "contradiction",
         "changes core": "changes PMDco classes", "same ontology": "same ontology (reference version)",
         "no pmdco": "no PMDco 3.x terms used", "not compared": "not compared (no common PMDco version)",
         # results of reports created before the split into good practices and compatibility
         "compatible": "compatible", "warnings": "compatible, with warnings", "broken": "missing terms / type conflicts",
         "incoherent": "contradiction", "error": "error"}
EXPLAIN = {
    "fits": "the ontology behaves on this version exactly as on the version it is built on: the merge is consistent, "
            "and this version causes no missing term, type conflict, unsatisfiable class or change to PMDco classes",
    "deprecated": "fits, but terms the ontology uses are deprecated in this version",
    "does not fit": "the merge with this version is inconsistent, or this version causes problems that the version "
                    "the ontology is built on does not have",
    "no pmdco": "the ontology does not refer to any PMDco 3.x term; the merge was still checked for contradictions",
}


def _e(x) -> str:
    return escape(str(x if x is not None else ""))


def _href(url) -> str | None:
    """A link target taken from data (term IRIs, sources) only if it is http(s); anything else (javascript:, data:, …)
    must not become a link."""
    u = str(url or "").strip()
    return _e(u) if u.lower().startswith(("http://", "https://")) else None


def _a(url, text: str, attrs: str = "") -> str:
    """<a href=url>text</a> for http(s) URLs, plain text otherwise (text must already be escaped)."""
    h = _href(url)
    return f'<a href="{h}"{attrs}>{text}</a>' if h else f"<span{attrs}>{text}</span>"


def _short(iri: str) -> str:
    for ns, p in (("https://w3id.org/pmd/co/", "pmd:"), ("http://purl.obolibrary.org/obo/", "obo:")):
        if iri.startswith(ns):
            return p + iri[len(ns):]
    return iri


def _term(t: dict) -> str:
    lab = f"{_e(t.get('label'))} " if t.get("label") else ""
    return lab + _a(t["iri"], _e(_short(t["iri"])), ' class="mono"')


def _chip(status: str) -> str:
    return f'<span class="chip s-{_e(status.replace(" ", "-"))}">{_e(LABEL.get(status, status))}</span>'


def _list(items, fmt, empty="none") -> str:
    if not items:
        return f'<p class="muted">{empty}</p>'
    return '<ul class="items">' + "".join(f"<li>{fmt(i)}</li>" for i in items) + "</ul>"


def page(title: str, body: str, refresh: int | None = None, home: str | None = None,
         home_label: str = "New check") -> str:
    meta = f'<noscript><meta http-equiv="refresh" content="{refresh}"></noscript>' if refresh else ""
    prefix = (home.rsplit("/", 1)[0] + "/" if home and "/" in home else "")  # path back to the site root
    if home is not None:
        body = (f'<nav class="top"><a href="{home}">← {home_label}</a>'
                f'<a href="{home.rsplit("/", 1)[0] or "."}/">{logo(home.rsplit("/", 1)[0] + "/" if "/" in home else "", 28)}</a>'
                f'</nav>') + body
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">{meta}'
            f'<link rel="icon" type="image/svg+xml" href="{FAVICON}">'
            f"<title>{_e(title)}</title>{STYLE}</head><body><div class=\"wrap\">{body}{FOOTER}</div>"
            + BUSY.replace("{script}", f'<script src="{prefix}assets/app.js" defer></script>') + "</body></html>")


# favicon: a body-centred cubic unit cell (a crystal lattice) whose centre atom is green ("checked")
FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
               '<rect width="64" height="64" rx="14" fill="#27529c"/>'
               '<path d="M14 24 H38 V48 H14 Z M26 14 H50 V38 H26 Z M14 24 L26 14 M38 24 L50 14 M38 48 L50 38 '
               'M14 48 L26 38" stroke="#fff" stroke-width="2.6" stroke-linejoin="round" fill="none" opacity=".85"/>'
               '<g fill="#fff"><circle cx="14" cy="24" r="4.6"/><circle cx="38" cy="24" r="4.6"/>'
               '<circle cx="14" cy="48" r="4.6"/><circle cx="38" cy="48" r="4.6"/><circle cx="26" cy="14" r="4.6"/>'
               '<circle cx="50" cy="14" r="4.6"/><circle cx="50" cy="38" r="4.6"/><circle cx="26" cy="38" r="4.6"/></g>'
               '<circle cx="32" cy="31" r="7" fill="#80a733" stroke="#fff" stroke-width="2.4"/></svg>')
FAVICON = "data:image/svg+xml," + quote(FAVICON_SVG)
def logo(prefix: str = "", height: int = 40) -> str:
    """The logo (brand/, made by scripts/make_logo.py), switching to the light-text version in dark mode."""
    return (f'<picture><source srcset="{prefix}brand/logo-dark.svg" media="(prefers-color-scheme: dark)">'
            f'<img src="{prefix}brand/logo.svg" alt="PMDco checker" height="{height}" style="display:block;height:{height}px;width:auto">'
            f'</picture>')


FIZ = "https://www.fiz-karlsruhe.de/en"
ISE = "https://www.fiz-karlsruhe.de/en/bereiche/information-service-engineering"
IMPRINT = "https://www.fiz-karlsruhe.de/en/ueber-uns/impressum-rechtliches"
MATERIALDIGITAL = "https://www.material-digital.de/"
FOOTER = (f'<footer class="foot">'
          f'<span class="fund">Supported by the Federal Ministry of Research, Technology and Space (BMFTR).</span>'
          f'<span>A tool for the <a href="{MATERIALDIGITAL}">Platform MaterialDigital</a> and its core ontology PMDco.</span>'
          f'<div class="row"><span>Created with <span class="heart" aria-label="love">♥</span> by '
          f'<a href="{ISE}">ISE</a> · <a href="{FIZ}">FIZ Karlsruhe</a></span>'
          f'<span><a href="{IMPRINT}">Legal notice (Impressum)</a></span></div></footer>')
# overlay shown while a form is being submitted (behaviour in assets/app.js; text from the form's data-busy attribute)
BUSY = """<div class="busy" id="busy" hidden><div class="box" role="status" aria-live="polite">
<b id="busy-title">Working …</b><div class="bar"><i style="width:100%"></i></div>
<p class="muted" id="busy-text"></p></div></div>
{script}"""


def _vkey(v) -> tuple:
    """Sort key for a PMDco version text ('3.1.0 / 3.1.1', '3.0.0-dev', None): newest first when reversed."""
    from .detect import base_version, version_key
    if not v:
        return (0,)
    return (1, max(version_key(base_version(x.strip())) for x in str(v).replace(" to ", " / ").split(" / ")))


def _ref(t: dict) -> str:
    """A term as "label" (ID), linked to its IRI."""
    iri = t["iri"]
    short = _short(iri).split(":", 1)[-1] if _short(iri) != iri else iri.rstrip("/#").replace("#", "/").split("/")[-1]
    short = short or iri
    text = f'"{_e(t["label"])}" ({_e(short)})' if t.get("label") else _e(short)
    return _a(iri, text, f' title="{_e(iri)}"')


def _example(x) -> str:
    if isinstance(x, str):  # reports created before examples were structured
        return _e(x)
    return "".join(_e(p) if isinstance(p, str) else _ref(p) for p in x)


def _issues_html(issues: list) -> str:
    if not issues:
        return ('<div class="light light-green"><span class="dot"></span><div><b>No design issues found.</b>'
                '<p>The ontology does not change the meaning of PMDco terms, mints no IRIs in the PMDco namespace and '
                'duplicates no PMDco term.</p></div></div>')
    out = []
    for i in issues:
        shown, rest = i["examples"][:8], i["examples"][8:]
        ex = "".join(f"<li>{_example(x)}</li>" for x in shown)
        more = (f'<details><summary>Show {len(rest)} more</summary><ul class="items">'
                + "".join(f"<li>{_example(x)}</li>" for x in rest) + "</ul></details>") if rest else ""
        cut = (f'<p class="muted">{i["count"] - len(i["examples"])} more are not listed.</p>'
               if i["count"] > len(i["examples"]) else "")
        fix = f'<p><b>How to fix:</b> {_e(i["fix"])}</p>' if i.get("fix") else ""
        out.append(f'<div class="issue sev-{_e(i["severity"])}"><h3><span class="sev">{_e(i["severity"])}</span>'
                   f'<span class="n">{i["count"]}</span> {_e(i["title"])}</h3>'
                   f'<p><b>Why this is a problem:</b> {_e(i["why"])}</p>{fix}'
                   f'<ul class="items">{ex}</ul>{more}{cut}</div>')
    return '<div class="issues">' + "".join(out) + "</div>"


TOOLS = {"detect": ("1 · Version readability", "detect", "d"), "practices": ("2 · Good practices", "practices", "p"),
         "check": ("3 · Compatibility", "check", "r")}


def _reuse_bar(kind: str, rid: str, prefix: str = "../") -> str:
    """Buttons that run the other tools on the same file, without uploading it again."""
    forms = "".join(
        f'<form action="{prefix}{path}" method="post" data-busy="Starting {_e(label.split(" · ")[1])} …">'
        f'<input type="hidden" name="reuse" value="{_e(kind)}:{_e(rid)}">'
        f'<button type="submit" class="btn-ghost btn">{_e(label)}</button></form>'
        for k, (label, path, _) in TOOLS.items() if k != kind)
    return f'<div class="reuse"><span class="muted">Same file:</span>{forms}</div>'


def _permalink(url: str, rid: str) -> str:
    return (f'<div class="link"><input id="permalink" readonly value="{_e(url)}" aria-label="Permanent link">'
            f'<button type="button" data-copy="permalink">Copy link</button>'
            f'<a class="btn btn-ghost" href="{_e(rid)}.json">JSON</a></div>')


def _facts(m: dict, r: dict, created: str) -> str:
    return (f'<dl class="facts"><dt>Ontology IRI</dt><dd class="mono">{_e(m["ontology_iri"] or "–")}</dd>'
            f'<dt>Version</dt><dd class="mono">{_e(m["version_iri"] or m["version_info"] or "–")}</dd>'
            f'<dt>Uploaded file</dt><dd>{_e(m["file"])} · {m["triples"]} triples · {m["own_entities"]} own terms '
            f'({m["own_classes"]} classes) · {m["pmdco_terms_used"]} PMDco terms used</dd>'
            f'<dt>Checked</dt><dd>{_e(created)} · {r["seconds"]} s</dd></dl>')


def _log_html(r: dict) -> str:
    return (f'<section><h2>What was done</h2><p class="muted">The log of this check, step by step.</p>'
            f'<div class="card"><ol class="steps">{"".join(f"<li>{_e(st)}</li>" for st in r.get("steps", []))}'
            f'</ol></div></section>')


def report_html(rid: str, r: dict, url: str, created: str) -> str:
    """Compatibility report: which PMDco versions the ontology fits, and how it combines with other ontologies."""
    m, s, ref = r["meta"], r["summary"], r["reference"]
    name = m.get("title") or m.get("ontology_iri") or m["file"]
    fits = sorted(s.get("fits", []), key=_vkey, reverse=True)
    upv = s.get("pmdco_version")
    tiles = (
        f'<div class="tile"><span class="muted">Built on PMDco</span><b>{_e(upv or "unknown")}</b></div>'
        f'<div class="tile"><span class="muted">Fits PMDco</span><b>{_e(", ".join(fits) or "none")}</b></div>'
        f'<div class="tile"><span class="muted">Contradictions with other ontologies</span><b>{len(s["contradictions_with"])}</b></div>'
        f'<div class="tile"><span class="muted">Combinations that change PMDco</span><b>{len(s.get("core_changes_with", []))}</b></div>'
        f'<div class="tile"><span class="muted">Ontologies with overlapping terms</span><b>{len(s["overlaps_with"])}</b></div>')
    own_note = ""
    if s.get("own_problems"):
        n = s["own_problems"]
        own_note = (f'<div class="light light-yellow"><span class="dot"></span><div><b>{_plural_s(n, "problem")} '
                    f'{"occurs" if n == 1 else "occur"} with every PMDco version</b><p>{"It is" if n == 1 else "They are"} '
                    f'not caused by a version, so {"it does" if n == 1 else "they do"} not count against compatibility, '
                    f'but {"is a design issue" if n == 1 else "are design issues"} of the ontology itself.</p>'
                    f'<form action="../practices" method="post" data-busy="Starting Good practices …">'
                    f'<input type="hidden" name="reuse" value="check:{_e(rid)}">'
                    f'<button type="submit" class="btn btn-ghost">Check good practices for this file</button></form>'
                    f'</div></div>')

    rows, details = [], []
    for v, x in sorted(r["versions"].items(), key=lambda kv: _vkey(kv[0]), reverse=True):
        cause = ("the merge is inconsistent" if not x["consistent"] else
                 _plural_s(x["caused_by_version_count"], "problem") + " caused by this version"
                 if x["caused_by_version_count"] else "–")
        if x["deprecated"]:
            cause += f'; {len(x["deprecated"])} deprecated terms'
        ck = x.get("checked", {})
        checked = (f'{ck.get("terms_found", 0)} of {ck.get("terms_checked", 0)} PMDco terms found; merge of '
                   f'{ck.get("merge_triples", 0):,} triples; reasoner {x["reasoner_runs"]} run(s)'
                   + (f', {ck["reasoner_seconds"]} s' if ck.get("reasoner_seconds") else ", cached")
                   + f'; {ck.get("pmdco_classes_compared", 0)} PMDco classes compared') if ck else ""
        vlabel = f'{_e(v)}{" <span class=muted>(built on)</span>" if v in _vset(upv) else ""}'
        rows.append(f"<tr><td>{vlabel}</td><td>{_chip(x['status'])}</td><td>{_e(cause)}</td>"
                    f"<td class=\"muted\">{_e(checked)}</td></tr>")
        if x["caused_by_version_count"] or x["deprecated"] or not x["consistent"]:
            more = (f'<p class="muted">… and {x["caused_by_version_count"] - len(x["caused_by_version"])} more</p>'
                    if x["caused_by_version_count"] > len(x["caused_by_version"]) else "")
            details.append(f"""<details><summary>PMDco {_e(v)}: {_e(LABEL[x['status']])}</summary>
              {'<p><b>The merge with this version is inconsistent.</b></p>' if not x['consistent'] else ''}
              <h3>Problems caused by this version</h3>{_list(x['caused_by_version'], _example, 'none')}{more}
              <h3>Deprecated terms</h3>{_list(x['deprecated'], lambda t: _term(t) + (f' → {_term({"iri": t["replaced_by"], "label": t["replaced_by_label"]})}' if t['replaced_by'] else ' <span class=muted>no replacement given</span>'))}
            </details>""")

    crow, cdet = [], []
    order = sorted(r["comparisons"].items(), key=lambda kc: _vkey(kc[1].get("pmdco_version")), reverse=True)
    order.sort(key=lambda kc: 0 if kc[1].get("compared_on") else 1 if kc[1]["status"] == "same ontology" else 2)
    for k, c in order:
        merged = bool(c.get("compared_on"))
        why = f'<br><span class="muted">{_e(c["reason"])}</span>' if c.get("reason") else ""
        fitsc = f'<br><span class="muted">fits: {_e(_compat(c.get("pmdco_fits")))}</span>'
        via = ""
        if merged:
            via = (f'<br><span class="muted">yours: {_e(c.get("upload_via"))}, theirs: {_e(c.get("ao_via"))}</span>')
        crow.append(f"<tr><td>{_e(c['label'])}</td><td>{_e(c.get('pmdco_version') or 'unknown')}{fitsc}</td>"
                    f"<td>{_chip(c['status'])}{why}</td><td>{_e(c.get('compared_on') or '–')}{via}</td>"
                    f"<td>{c['shared_terms']}</td>"
                    f"<td>{c.get('class_change_count', '–') if merged else '–'}</td>"
                    f"<td>{c.get('inferred_equivalence_count', '–') if merged else '–'}</td><td>{c['label_duplicate_count']}</td>"
                    f"<td>{len(c.get('new_unsat', [])) if merged else '–'}</td></tr>")
        if c["status"] == "same ontology" or (not merged and not c["label_duplicates"]):
            continue
        incons = '' if c.get('consistent', True) else '<p><b>The merge of both ontologies with PMDco is inconsistent.</b></p>'
        cdet.append(f"""<details><summary>{_e(c['label'])}: {_e(LABEL.get(c['status'], c['status']))}</summary>
          <p class="muted">Source: {_a(c['source'], _e(c['source']))}</p>{incons}
          <h3>Unsatisfiable classes caused by combining both</h3>{_list(c.get('new_unsat', []), _term)}
          <h3>PMDco classes that get new superclasses only through the combination</h3>{_list(c.get('class_changes', []), _example)}
          <h3>Classes the reasoner derives as equivalent</h3>{_list(c.get('inferred_equivalences', []), lambda e: _term(e) + ' ≡ ' + _term(e['other']))}
          <h3>Classes with identical labels</h3>{_list(c['label_duplicates'], lambda e: _term(e) + ' ↔ ' + ', '.join(_term(o) for o in e['other']))}
        </details>""")

    versions = ", ".join(v["version"] for v in sorted(ref["pmdco_versions"], key=lambda v: _vkey(v["version"]), reverse=True))
    n_cmp = len(s.get("compared_with", []))
    basis = (f'<p>Your ontology is built on <b>PMDco {_e(upv)}</b> ({_e(s.get("pmdco_version_basis"))}).</p>' if upv else
             f'<div class="light light-yellow"><span class="dot"></span><div><b>The PMDco version of your ontology '
             f'could not be determined</b> ({_e(s.get("pmdco_version_basis"))}). The problems occurring with every '
             f'version serve as its baseline instead. Make the version machine-readable (see Version readability) or '
             f'state it on the upload form.</div></div>')
    body = f"""
<header style="display:grid;gap:10px">
  <div class="eyebrow">3 · PMDco Compatibility · report {_e(rid)}</div>
  <h1>{_e(name)}</h1>{_facts(m, r, created)}{_permalink(url, rid)}{retention_note(r)}{_reuse_bar("check", rid)}
  {delkey_box("r", rid)}
</header>
<div class="tiles">{tiles}</div>
{'' if s.get('uses_pmdco', True) else '<div class="card"><p><b>This ontology does not refer to any PMDco 3.x term.</b> The merges below still show whether it contradicts PMDco or the other ontologies when used together.</p></div>'}
{basis}
{own_note}
<section><h2>PMDco versions</h2>
  <p class="muted">An ontology <b>fits</b> a PMDco version if it behaves on it exactly as on the version it is built
  on. Problems it has on its own version too are its own design issues (good practices) and do not count here.</p>
  <div class="tbl"><table><thead><tr><th>Version</th><th>Result</th><th>Caused by this version</th><th>What was checked</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
  {('<div class="card">' + ''.join(details) + '</div>') if details else ''}</section>

<section><h2>Other application ontologies</h2>
  <p>Your ontology is merged with each PMDco aligned ontology, in its most recent official release, on the newest
  PMDco version that both are built on or fit
  ({n_cmp} of {len(r["comparisons"])}). Ontologies without a common version are not merged, because the differences
  between PMDco versions alone would show up as contradictions. Identical labels are listed for all.</p>
  <p class="muted">A combination is reported if it is inconsistent, makes classes unsatisfiable or gives PMDco classes
  new superclasses that neither ontology causes alone. Shared terms are terms both define with the same IRI (usually
  reuse); equivalences are derived by the reasoner; identical labels point to duplicated concepts. If the uploaded
  file is a version of a PMDco aligned ontology, that one is not merged.</p>
  <div class="tbl"><table><thead><tr><th>Ontology</th><th>Built on PMDco</th><th>Result</th><th>Merged on</th><th>Shared terms</th><th>PMDco class changes</th><th>Derived equivalences</th><th>Identical labels</th><th>Unsatisfiable</th></tr></thead><tbody>{''.join(crow)}</tbody></table></div>
  <div class="card">{''.join(cdet) or '<p class="muted">nothing to show</p>'}</div></section>

{uplift_html(r.get("uplift") or {}, {**{a["id"]: a["label"] for a in ref["aos"]}, "upload": "your ontology"},
             '<p class="muted">Own terms of your ontology that PMDco aligned ontologies define as well, or that they '
             'also need: candidates to be moved into PMDco. Labels PMDco already has are listed separately: use the '
             'PMDco term.</p>') if "uplift" in r else ""}
{_log_html(r)}
<section><h2>How this was checked</h2>
  <ol class="ol">
    <li>The PMDco copy bundled in the file was identified by comparing its axioms with every PMDco 3.x version (including alpha and rc versions) and removed; the rest is the ontology's own content.</li>
    <li>The PMDco version the ontology is built on was determined as in the Version readability tool (or taken from the upload form).</li>
    <li>For each PMDco version ({_e(versions)}) the own content was checked term by term (missing, deprecated, wrong kind) and merged with that version. The Konclude reasoner checked consistency and unsatisfiable classes, and the inferred hierarchy was compared with PMDco alone to find changes to PMDco classes. Problems reported by the reasoner were confirmed by a second run. Each version's problems were compared with those on the version the ontology is built on.</li>
    <li>The own content was merged pairwise with each PMDco aligned ontology on the newest PMDco version both are built on or fit, and compared with the merges of each ontology alone.</li>
  </ol>
  <p class="muted">Results: {' · '.join(f"<b>{_e(LABEL[k])}</b>: {_e(v)}" for k, v in EXPLAIN.items())}.</p>
  <p class="muted">Not covered: external imports that are not bundled in the uploaded file are not fetched.</p>
  <h3>PMDco aligned ontologies</h3><p class="muted">The PMDco aligned ontologies, in their most recent official releases, the PMDco
      versions they fit and how they combine with each other are shown in the <a href="../aos">PMDco aligned
      ontologies</a> dashboard.</p>
</section>"""
    return page(f"{name} · PMDco compatibility", body, home="../check")


def _plural_s(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _vset(v) -> set:
    return {x.strip() for x in str(v or "").split(" / ") if x.strip()}


def practices_html(pid: str, r: dict, url: str, created: str) -> str:
    """Good-practices report: design issues, checked on the PMDco version the ontology is built on."""
    m, s = r["meta"], r["summary"]
    name = m.get("title") or m.get("ontology_iri") or m["file"]
    issues = r["design_issues"]
    high = [i for i in issues if i["severity"] == "high"]
    med = [i for i in issues if i["severity"] == "medium"]
    low = [i for i in issues if i["severity"] == "low"]
    if high:
        light = ("red", f"{len(high)} serious design issue{'s' if len(high) > 1 else ''}",
                 "The ontology changes or contradicts PMDco, or uses IRIs that PMDco does not have. Fix these first.")
    elif med:
        light = ("yellow", f"{len(med)} design issue{'s' if len(med) > 1 else ''} to improve",
                 "Nothing changes or contradicts PMDco, but some modelling choices make reuse harder.")
    elif low:
        light = ("green", "No design issues, only recommendations",
                 "Nothing changes or contradicts PMDco. Some statements only repeat what PMDco already says.")
    else:
        light = ("green", "No design issues found", "The ontology respects PMDco as far as this check can tell.")
    upv, chk = s.get("pmdco_version"), s["checked_on"]
    al = r.get("alone") or {}
    alone_txt = ("not checked" if not al else "INCONSISTENT" if not al["consistent"] else
                 f'consistent, {len(al["unsat"])} unsatisfiable' if al["unsat"] else "consistent")
    tiles = (f'<div class="tile"><span class="muted">Built on PMDco</span><b>{_e(upv or "unknown")}</b></div>'
             f'<div class="tile"><span class="muted">On its own (without PMDco)</span><b>{_e(alone_txt)}</b></div>'
             f'<div class="tile"><span class="muted">Checked on PMDco</span><b>{_e(chk)}</b></div>'
             f'<div class="tile"><span class="muted">Serious issues</span><b>{len(high)}</b></div>'
             f'<div class="tile"><span class="muted">Issues to improve</span><b>{len(med)}</b></div>'
             f'<div class="tile"><span class="muted">Recommendations</span><b>{len(low)}</b></div>')
    note = ("" if upv and chk in _vset(upv) else
            f'<p class="muted">Checked on PMDco {_e(chk)}, because '
            + (f'PMDco {_e(upv)} itself is not among the tested versions.' if upv else
               'the version the ontology is built on is not known (see Version readability).') + '</p>')
    body = f"""
<header style="display:grid;gap:10px">
  <div class="eyebrow">2 · PMDco Good practices · report {_e(pid)}</div>
  <h1>{_e(name)}</h1>{_facts(m, r, created)}{_permalink(url, pid)}{retention_note(r)}{_reuse_bar("practices", pid)}
  {delkey_box("p", pid)}
</header>
<div class="light light-{light[0]}" role="status"><span class="dot"></span><div><b>{_e(light[1])}</b><p>{_e(light[2])}</p></div></div>
<div class="tiles">{tiles}</div>
{note}
<section><h2>Design issues</h2>
  <p class="muted">Modelling decisions that change the meaning of PMDco or break good ontology practice. They affect
  everyone who uses your ontology together with PMDco, whichever version.</p>
  {_issues_html(issues)}</section>
{_log_html(r)}
<section><h2>How this was checked</h2>
  <ol class="ol">
    <li>The PMDco copy bundled in the file was identified and removed axiom by axiom; the rest is the ontology's own content.</li>
    <li>The PMDco version the ontology is built on was determined as in the Version readability tool (or taken from the upload form).</li>
    <li>Before anything is merged, the Konclude reasoner checked the own content on its own for consistency and unsatisfiable classes. If it is inconsistent on its own, the merge with PMDco is skipped, because its result would be meaningless.</li>
    <li>Each own statement about a PMDco term was tested against that PMDco version with the reasoner: if it already follows from PMDco (for example A ⊑ C where PMDco has A ⊑ B ⊑ C), it only restates PMDco; otherwise it changes the meaning of the term.</li>
    <li>The own content was checked against that PMDco version: own statements about PMDco and upper-level terms, IRIs in the PMDco namespace, PMDco terms that do not exist or are used as the wrong kind of entity, duplicated labels and deprecated terms.</li>
    <li>The Konclude reasoner merged the own content with that version, checked consistency and unsatisfiable classes, and compared the class hierarchy with PMDco alone to find PMDco classes that get new superclasses (confirmed by a second run).</li>
  </ol>
  <p class="muted">Whether the ontology also fits other PMDco versions and other application ontologies is the subject of the compatibility check.</p>
</section>
<section><h2>Other ontology checkers</h2>
      <p class="muted">This check is about PMDco. These free online tools check general OWL good practice and
      complement it. We strongly recommend to also test your ontology with these tools:</p>
      <ul class="items">
        <li><a href="https://lod-4tu.tudelft.nl/askwol/">Ask Wol</a>, an OWL ontology checker and reviewer by the
          TDCC-NES ontology engineers (TU Delft): checks metadata, imports, IRI strategy, namespaces, term naming,
          domains and ranges, labels, comments and reasoning, and draws an interactive class diagram.</li>
        <li><a href="https://oops.linkeddata.es/">OOPS! (OntOlogy Pitfall Scanner!)</a> by the Ontology Engineering
          Group, Universidad Politécnica de Madrid: scans an ontology, given by URI or upload, for the pitfalls in its
          pitfall catalogue.</li>
      </ul></section>"""
    return page(f"{name} · PMDco good practices", body, home="../practices")


def _elapsed(iso: str) -> str:
    from datetime import datetime, timezone
    try:
        s = int((datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds())
    except Exception:
        return ""
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def _steps_html(steps: list) -> str:
    return (f'<section id="steps-section"{"" if steps else " hidden"}><h2>Steps so far</h2><div class="card">'
            f'<ol class="steps" id="steps-list">' + "".join(f"<li>{_e(st)}</li>" for st in steps) + "</ol></div></section>")


def keep_choice() -> str:
    """Radio buttons for how long the report is kept (above every check button)."""
    from .store import DEFAULT_RETENTION, RETENTION
    opts = "".join(f'<label><input type="radio" name="keep" value="{k}"{" checked" if k == DEFAULT_RETENTION else ""}>'
                   f'{_e(label)}</label>' for k, (label, _) in RETENTION.items())
    return (f'<fieldset class="keep"><legend>Keep the report for</legend>{opts}'
            f'<p class="muted">The report and the uploaded file are deleted automatically afterwards. You also get a '
            f'secret link to delete them yourself at any time.</p></fieldset>')


def delkey_box(prefix: str, rid: str) -> str:
    """The secret deletion link, filled in by assets/app.js while the key is in this browser tab (shown only to the
    creator, right after the submission)."""
    return (f'<div class="delkey" id="delkey" data-store="del:{prefix}/{_e(rid)}" data-path="{_e(rid)}/delete" hidden>'
            f'<span title="Deletes the report and the uploaded file. Shown only now; keep it private.">'
            f'Private deletion link (shown once):</span>'
            f'<input id="delkey-link" readonly aria-label="Private deletion link, shown once">'
            f'<button type="button" data-copy="delkey-link">Copy</button>'
            f'<button type="button" id="delkey-done">Hide</button></div>')


def retention_note(r: dict) -> str:
    """When the report is deleted automatically (reports from before retention existed: nothing)."""
    if "retention" not in r:
        return ""
    if not r.get("expires"):
        return '<p class="muted">This report is kept without time limit. It can be deleted with its secret deletion link.</p>'
    from datetime import datetime
    try:
        when = datetime.fromisoformat(r["expires"]).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        when = r["expires"]
    return (f'<p class="muted">This report and the uploaded file are deleted automatically on {_e(when)}, or earlier '
            f'with the secret deletion link.</p>')


def handoff_html(url: str, store: str, key: str) -> str:
    """Answer to a submission: hands the deletion key to the browser tab (sessionStorage) and moves on to the
    result, so the key never appears in a URL, the browser history or a server log."""
    body = (f'<div id="handoff" data-url="{_e(url)}" data-store="{_e(store)}" data-key="{_e(key)}"></div>'
            f'<header class="hero"><h1>Starting …</h1><p><a href="{_e(url)}">Continue to the result</a></p>'
            f'<noscript><p>Without JavaScript the secret deletion link cannot be shown; the report is deleted '
            f'automatically when its time is up.</p></noscript></header>')
    return page("Starting …", body)


def delete_page_html(kind: str, rid: str, error: str = "") -> str:
    """Confirmation page of the deletion link; the key comes from the part after '#' (assets/app.js)."""
    what = {"check": "compatibility report", "practices": "good-practices report", "detect": "version readability result"}[kind]
    err = f'<p style="color:var(--broken)"><b>{_e(error)}</b></p>' if error else ""
    body = f"""<header class="hero"><div class="eyebrow">Delete · {_e(rid)}</div>
      <h1>Delete this {what}?</h1>
      <p>The report and the uploaded file are deleted for good. The permanent link stops working.</p></header>
    <div class="card">{err}
      <form id="delform" method="post" action="delete">
        <input type="hidden" name="key">
        <label id="manual-key" hidden>Secret deletion key (the part after "#" in your deletion link)
          <input type="password" name="manual_key" autocomplete="off"></label>
        <div><button type="submit">Delete for good</button> <a class="btn btn-ghost" href="../{_e(rid)}">Cancel</a></div>
      </form></div>"""
    return page("Delete report", body, home="../../", home_label="Overview")


def deleted_html() -> str:
    body = ('<header class="hero"><h1>Deleted</h1><p>The report and the uploaded file have been deleted.</p>'
            '<p><a href="../../">Back to the overview</a></p></header>')
    return page("Deleted", body, home="../../", home_label="Overview")


def progress_html(rid: str, status: dict, kind: str = "check") -> str:
    tool = {"check": "PMDco Compatibility", "practices": "PMDco Good practices"}[kind]
    form = TOOLS[kind][1]
    frac = max(0.02, min(1.0, status.get("progress", 0)))
    if status.get("state") == "error":
        body = (f'<header style="display:grid;gap:10px"><div class="eyebrow">{tool} · {_e(rid)}</div>'
                f'<h1>The check could not be completed</h1><p>{_e(status.get("message"))}</p>'
                f'<p><a href="../{form}">Check another file</a></p></header>') + _steps_html(status.get("steps", []))
        return page("Check failed", body, home=f"../{form}")
    steps = status.get("steps", [])
    state = status.get("state")
    if state == "queued":
        current = "Waiting for the checks ahead of it" + (f" ({status['queue']} in the queue)" if status.get("queue") else "")
    else:
        current = status.get("message", "Starting")
        if steps and current == steps[-1]:
            current = "Preparing the next step"
    elapsed = _elapsed(status.get("started", "")) if state == "running" else ""
    prefix = TOOLS[kind][2]
    body = f"""<div id="progress" data-status="{_e(rid)}/status" hidden></div>
      <header style="display:grid;gap:12px"><div class="eyebrow">{tool} · {_e(rid)}</div>
      <h1>Checking {_e(status.get('file', 'your ontology'))}</h1>
      <div class="bar moving" role="progressbar" aria-valuemin="0" aria-valuemax="100"><i id="bar-i" style="width:{frac*100:.0f}%"></i></div>
      <div class="card" aria-live="polite"><p><span class="eyebrow">Now</span><br><b id="now-msg">{_e(current)}</b></p>
        <p class="muted"><span id="pct">{int(frac*100)}</span> % done{(' · running for ' + elapsed) if elapsed else ''}</p></div>
      {delkey_box(prefix, rid)}
      <p class="muted">The report appears here as soon as the check is done. This link stays valid.</p></header>
      {_steps_html(steps)}"""
    return page("Checking …", body, refresh=5, home=f"../{form}")


def tabs(active: str, prefix: str = "") -> str:
    items = ([("home", f"{prefix}./", "Overview")] + [(k, f"{prefix}{path}", label) for k, (label, path, _) in TOOLS.items()]
             + [("aos", f"{prefix}aos", "PMDco aligned ontologies")])
    return '<nav class="tabs" aria-label="Tools">' + "".join(
        f'<a href="{href}"{" aria-current=page" if key == active else ""}>{_e(label)}</a>' for key, href, label in items) + "</nav>"


def _compat(vs) -> str:
    """Versions a PMDco aligned ontology is compatible with, newest first; None = not tested."""
    if vs is None:
        return "not tested"
    return ", ".join(sorted(vs, key=_vkey, reverse=True)) or "none"


def _release(a: dict) -> str:
    """The release an aligned ontology is used in: its most recent GitHub release, or its main branch."""
    if a.get("release"):
        return f'{_e(a["release"])} <span class="muted">({_e(a.get("release_date") or "")})</span>'
    return f'<span class="muted">main branch, no release (retrieved {_e(a.get("retrieved") or "")})</span>'


def uplift_html(u: dict, names: dict, intro: str) -> str:
    """The uplifting candidates: terms several aligned ontologies define or need (candidates to move into PMDco), and
    labels PMDco already has (the ontologies should use the PMDco term)."""
    def name(k):
        return _e(names.get(k, k))

    def terms(defs: dict) -> str:
        return "; ".join(f"{name(k)}: " + ", ".join(_ref({"iri": i, "label": ""}) for i in iris)
                         for k, iris in defs.items())
    rows = "".join(
        f'<tr><td><b>{_e(x["label"])}</b></td>'
        f'<td>{"defined independently" if x["kind"] == "independent" else "defined once, used by several"}</td>'
        f'<td>{terms(x["definers"])}</td><td>{", ".join(name(k) for k in x["used_by"])}</td></tr>'
        for x in u.get("candidates", []))
    pm = "".join(
        f'<tr><td><b>{_e(x["label"])}</b></td><td>{_ref({"iri": x["pmdco"], "label": ""})}</td>'
        f'<td>{terms(x["definers"])}</td></tr>' for x in u.get("use_pmdco", []))
    if not rows and not pm:
        return f'<section id="uplift"><h2>Uplifting candidates</h2>{intro}<p class="muted">No candidates.</p></section>'
    return (f'<section id="uplift"><h2>Uplifting candidates</h2>{intro}'
            + (f'<div class="tbl"><table><thead><tr><th>Label</th><th>Why</th><th>Own terms</th><th>Used by</th></tr>'
               f'</thead><tbody>{rows}</tbody></table></div>' if rows else '<p class="muted">No candidates.</p>')
            + (f'<h3>Already in PMDco: use the PMDco term</h3><p class="muted">These labels are defined as own terms, '
               f'although PMDco already has a term with that label.</p><div class="tbl"><table><thead><tr><th>Label</th>'
               f'<th>PMDco term</th><th>Own terms</th></tr></thead><tbody>{pm}</tbody></table></div>' if pm else "")
            + "</section>")


def _versions_detail_html(aos: list, versions: dict, vs: list) -> str:
    """Why each aligned ontology does (not) fit each PMDco version: the problems this version causes, deprecated terms,
    an inconsistent merge, and its own problems (on every version)."""
    out = []
    for a in aos:
        for v in vs:
            d = (versions.get(a["id"]) or {}).get(v)
            if not d:
                continue
            st = d.get("status")
            if not (st in ("does not fit", "deprecated") or d.get("own_problems") or not d.get("consistent", True)):
                continue
            n, shown = d.get("caused_by_version_count") or 0, d.get("caused_by_version") or []
            more = f'<p class="muted">… and {n - len(shown)} more</p>' if n > len(shown) else ""
            dep = d.get("deprecated") or []
            own = d.get("own_problems") or 0
            out.append(f"""<details id="ver-{_e(a["id"])}-{_e(v)}"><summary>{_e(a["label"])} on PMDco {_e(v)}:
              {_e(LABEL.get(st, st))}</summary>
              {'' if d.get("consistent", True) else '<p><b>The merge with this PMDco version is inconsistent.</b></p>'}
              <h3>Problems caused by this version ({n})</h3>{_list(shown, _example, 'none')}{more}
              <h3>Deprecated terms ({len(dep)})</h3>{_list(dep, lambda t: _term(t) + (f' → {_term({"iri": t["replaced_by"], "label": t["replaced_by_label"]})}' if t.get("replaced_by") else ' <span class=muted>no replacement given</span>'), 'none')}
              {f'<p class="muted">{own} problem{"s" if own != 1 else ""} occur with this ontology on every PMDco version: its own design issues, which do not count against fitting (see Good practices).</p>' if own else ''}
            </details>""")
    if not out:
        return ""
    return ('<section id="versions-detail"><h2>Versions in detail</h2><p class="muted">Why an ontology does not fit a '
            'PMDco version, or fits it only with deprecated terms: the problems this version causes compared with the '
            'version the ontology is built on. Click a result in the table above to jump here.</p>'
            f'<div class="card">{"".join(out)}</div></section>')


def aos_html(ref: dict, matrix: dict, uplift: dict | None = None, versions: dict | None = None) -> str:
    """Dashboard of the PMDco aligned ontologies: which PMDco versions each fits, and how each pair combines."""
    aos = sorted(ref["aos"], key=lambda a: a["label"])
    ids = [a["id"] for a in aos]
    by_id = {a["id"]: a for a in aos}
    pairs = matrix.get("pairs", {})

    def pair(a, b):
        return pairs.get(f"{a}|{b}") or pairs.get(f"{b}|{a}")
    vs = sorted({v["version"] for v in ref["pmdco_versions"]}, key=_vkey, reverse=True)

    # ontology × PMDco version
    vrows = []
    for a in aos:
        res = a.get("pmdco_results") or {}
        own = {x.strip() for x in str(a.get("pmdco_version") or "").replace("-dev", "").split(" / ")}
        det = (versions or {}).get(a["id"], {})

        def cell_chip(v):
            st = res[v]
            d = det.get(v) or {}
            if st in ("does not fit", "deprecated") or d.get("own_problems") or not d.get("consistent", True):
                return f'<a href="#ver-{_e(a["id"])}-{_e(v)}" title="Why?">{_chip(st)}</a>'
            return _chip(st)
        cells = "".join(
            f'<td>{cell_chip(v) if v in res else "<span class=muted>–</span>"}'
            f'{"<br><span class=muted>built on</span>" if v in own else ""}</td>' for v in vs)
        vrows.append(f'<tr><td class="rowh">{_a(a["source"], _e(a["label"]))} '
                     f'<span class="muted mono">{_e(a["id"])}</span></td><td>{_release(a)}</td>'
                     f'<td>{_e(a.get("pmdco_version") or "unknown")}</td>{cells}</tr>')

    # ontology × ontology
    short = {"fine": "✓", "overlap": "≈", "contradiction": "✗", "changes core": "!", "not compared": "–",
             "same ontology": "⊃"}
    head = "".join(f'<th class="colh" title="{_e(by_id[i]["label"])}">{_e(i)}</th>' for i in ids)
    mrows, counts = [], {}
    for a in ids:
        cells = []
        for b in ids:
            if a == b:
                cells.append('<td class="diag"></td>')
                continue
            c = pair(a, b)
            if not c:
                cells.append('<td class="muted">?</td>')
                continue
            st = c["status"]
            tip = (f'{by_id[a]["label"]} + {by_id[b]["label"]}: '
                   + (f'one includes the other ({c["shared_terms"]} shared terms), not merged' if st == "same ontology"
                      else LABEL.get(st, st) + (f' (merged on PMDco {c["compared_on"]})' if c.get("compared_on")
                                                else f' ({c.get("reason")})')))
            anchor = "pair-" + "-".join(sorted((a, b)))
            cells.append(f'<td class="s-{_e(st.replace(" ", "-"))}" title="{_e(tip)}"><a href="#{anchor}">'
                         f'{short.get(st, "?")} {_e(c.get("compared_on") or "")}</a></td>')
        mrows.append(f'<tr><th class="rowh" scope="row">{_e(by_id[a]["label"])} <span class="muted mono">{_e(a)}</span>'
                     f'</th>{"".join(cells)}</tr>')
    for k, c in pairs.items():
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    n_pairs = len(ids) * (len(ids) - 1) // 2
    merged = sum(v for k, v in counts.items() if k not in ("not compared", "same ontology"))
    tiles = (f'<div class="tile"><span class="muted">PMDco aligned ontologies</span><b>{len(ids)}</b></div>'
             f'<div class="tile"><span class="muted">Pairs merged</span><b>{merged} of {n_pairs}</b></div>'
             f'<div class="tile"><span class="muted">Contradictions</span><b>{counts.get("contradiction", 0)}</b></div>'
             f'<div class="tile"><span class="muted">Pairs that change PMDco</span><b>{counts.get("changes core", 0)}</b></div>'
             f'<div class="tile"><span class="muted">Pairs with overlapping terms</span><b>{counts.get("overlap", 0)}</b></div>')
    legend = "".join(f'<span>{_chip(st)} <b>{short[st]}</b></span>' for st in
                     ("contradiction", "changes core", "overlap", "fine", "not compared")) + \
        '<span><span class="chip s-same-ontology">one includes the other</span> <b>⊃</b></span>'

    # pairs in detail: everything that was found
    order = {"contradiction": 0, "changes core": 1, "overlap": 2, "fine": 3, "not compared": 4}
    det = []
    for k, c in sorted(pairs.items(), key=lambda kc: (order.get(kc[1]["status"], 9), kc[0])):
        a, b = k.split("|")
        if a not in by_id or b not in by_id or c["status"] in ("fine", "not compared", "same ontology"):
            continue
        anchor = "pair-" + "-".join(sorted((a, b)))
        inc = "" if c.get("consistent", True) else "<p><b>The merge of both ontologies with PMDco is inconsistent.</b></p>"
        det.append(f"""<details id="{anchor}"><summary>{_e(by_id[a]["label"])} + {_e(by_id[b]["label"])}:
          {_e(LABEL.get(c["status"], c["status"]))} <span class="muted">(PMDco {_e(c.get("compared_on"))})</span></summary>{inc}
          <h3>Unsatisfiable classes caused by combining both</h3>{_list(c.get("new_unsat") or [], _term)}
          <h3>PMDco classes that get new superclasses only through the combination</h3>{_list(c.get("class_changes") or [], _example)}
          <h3>Classes the reasoner derives as equivalent</h3>{_list(c.get("inferred_equivalences") or [], lambda e: _term(e) + ' ≡ ' + _term(e['other']))}
          <h3>Classes with identical labels</h3>{_list(c.get("label_duplicates") or [], lambda e: _term(e) + ' ↔ ' + ', '.join(_term(o) for o in e['other']))}
        </details>""")
    nc = [f'<li>{_e(by_id[k.split("|")[0]]["label"])} + {_e(by_id[k.split("|")[1]]["label"])}: '
          + (_e(c.get("reason")) if c["status"] == "not compared" else
             f'one includes the other ({c["shared_terms"]} shared terms), so they are not merged') + '</li>'
          for k, c in sorted(pairs.items()) if c["status"] in ("not compared", "same ontology")
          and all(x in by_id for x in k.split("|"))]
    src = "".join(f'<li>{_a(a["source"], _e(a["label"]))} <span class="muted">({_e(a["id"])}; '
                  + (f'release {_e(a["release"])} of {_e(a.get("release_date") or "")}' if a.get("release") else
                     'main branch, no release') + f'; retrieved {_e(a["retrieved"])})</span></li>' for a in aos)
    missing = ("" if pairs else '<p class="muted">The pairwise results have not been computed yet.</p>')
    body = f"""{tabs("aos")}<header class="hero"><div class="eyebrow">PMDco aligned ontologies · compatibility dashboard</div>
      <h1>How do the PMDco aligned ontologies fit together?</h1>
      <p class="lead">The application ontologies your upload is compared with, checked like an upload: which PMDco
      versions each one fits, and what happens when two of them are used together.</p>
      <p>Each ontology is used in its <b>most recent official release</b> on GitHub; ontologies without a release in the current state of their main branch.</p></header>
    <div class="tiles">{tiles}</div>
    <section><h2>PMDco versions</h2>
      <p class="muted">An ontology <b>fits</b> a PMDco version if it behaves on it exactly as on the version it is built
      on. Problems it has on its own version too are its own design issues and do not count here.</p>
      <div class="tbl"><table><thead><tr><th>Ontology</th><th>Release</th><th>Built on</th>{"".join(f"<th>{_e(v)}</th>" for v in vs)}</tr></thead>
      <tbody>{"".join(vrows)}</tbody></table></div></section>
    <section><h2>Compatibility matrix</h2>
      <p class="muted">Each pair is merged on the newest PMDco version both are built on or fit (shown in the cell) and
      compared with the merges of each ontology alone. Click a cell for the details.</p>{missing}
      <div class="legend">{legend}</div>
      <div class="tbl"><table class="mx"><thead><tr><th class="rowh"></th>{head}</tr></thead><tbody>{"".join(mrows)}</tbody></table></div>
    </section>
    {_versions_detail_html(aos, versions or {}, vs)}
    {uplift_html(uplift or {}, {a["id"]: a["label"] for a in aos},
                 '<p class="muted">Terms that several PMDco aligned ontologies define themselves, or that one defines '
                 'and others need as well: candidates to be moved into PMDco. Found through the identical labels and the '
                 'equivalences the reasoner derives in the pairwise comparisons; terms of other vocabularies (e.g. '
                 'NFDIcore, OBI, UO) and ontologies bundled in others are not counted.</p>')}
    <section><h2>Pairs in detail</h2>
      <div class="card">{"".join(det) or '<p class="muted">No pair shows a contradiction, a change to PMDco or overlapping terms.</p>'}</div>
      {f'<h3>Not compared</h3><ul class="items">{"".join(nc)}</ul>' if nc else ''}</section>
    <section><h2>About the data</h2>
      <p class="muted">Pairwise results computed on {_e(matrix.get("created", "–"))}. Sources:</p>
      <ul class="items">{src}</ul></section>"""
    return page("PMDco aligned ontologies", body)


def landing_html(ref: dict) -> str:
    versions = ", ".join(v["version"] for v in sorted(ref["pmdco_versions"], key=lambda v: _vkey(v["version"]), reverse=True))
    body = f"""{tabs("home")}<header class="hero">{logo("", 56)}<div class="eyebrow"><a href="{MATERIALDIGITAL}" style="color:inherit;text-decoration:none">Platform MaterialDigital</a></div>
      <h1>Is your ontology ready for the PMDco universe?</h1>
      <p class="lead">The Platform MaterialDigital Core Ontology (PMDco) provides a shared semantic foundation for
      materials science and engineering. Domain and application ontologies build on this foundation to address
      specific areas, such as tensile testing or heat treatment.</p>
      <p>To ensure interoperability across the PMDco ecosystem, ontologies should clearly identify the PMDco version they
      build on, preserve its intended semantics, and avoid unintended semantic conflicts with other ontologies.</p>
      <p>This tool helps you assess your ontology’s compatibility with PMDco and identify potential modelling and design
      issues.</p>
      <p>Our goal is to support the development of consistent, interoperable, and reusable ontologies across PMDco
      versions, domains, and applications — contributing to a coherent and sustainable ontology ecosystem.</p>
</header>
    <div class="tools">
      <div class="tool"><div class="num">Step 1</div><h2>Version readability</h2>
        <p><b>Can a program find out which PMDco version your ontology is built on?</b></p>
        <ul><li>Reads the ontology header, the PMDco import and, for ontologies built with the Ontology Development
          Kit, the configuration in the GitHub repository at the matching release tag.</li>
          <li>Compares the PMDco terms inside the file with every PMDco version.</li>
          <li>Shows a traffic light and tells you what to add so that tools can read the version.</li></ul>
        <p class="muted">Takes a few seconds.</p>
        <div><a class="btn" href="detect">Check readability</a></div></div>
      <div class="tool"><div class="num">Step 2</div><h2>Good practices</h2>
        <p><b>Does your ontology respect PMDco?</b></p>
        <ul><li>Checks your ontology against the PMDco version it is built on.</li>
          <li>Checks first that the ontology is consistent on its own.</li>
          <li>Finds design issues: own statements that change the meaning of PMDco terms, PMDco classes that get new
            superclasses, own IRIs in the PMDco namespace, terms PMDco does not have or that are used as the wrong kind
            of entity, duplicates of PMDco terms, deprecated terms.</li>
          <li>Explains for each issue why it is a problem and how to fix it.</li></ul>
        <p class="muted">Takes about a minute.</p>
        <div><a class="btn" href="practices">Check good practices</a></div></div>
      <div class="tool"><div class="num">Step 3</div><h2>Compatibility</h2>
        <p><b>With which PMDco versions and which other application ontologies can it be used?</b></p>
        <ul><li>Tests your ontology against PMDco {_e(versions)} with the Konclude reasoner and tells you which
          versions it <b>fits</b>: where it behaves exactly as on the version it is built on.</li>
          <li>Merges it with the PMDco aligned ontologies (their most recent official releases) on a PMDco version
            both fit, and reports
            contradictions, changes to PMDco that only the combination causes, and overlapping terms.</li></ul>
        <p class="muted">Takes a few minutes.</p>
        <div><a class="btn" href="check">Check compatibility</a></div></div>
    </div>
    <section><h2>PMDco aligned ontologies</h2><p class="muted">The PMDco aligned ontologies, in their most recent official releases, the PMDco
      versions they fit and how they combine with each other are shown in the <a href="aos">PMDco aligned
      ontologies</a> dashboard.</p></section>"""
    return page("PMDco checker", body)


VERSION_CHOICES = ["3.1.2", "3.1.1", "3.1.0", "3.0.0", "3.0.0-rc2", "3.0.0-rc1"]


def _upload_form(action: str, max_mb: int, err: str, busy: str, button: str) -> str:
    opts = "".join(f'<option value="{v}">PMDco {v}</option>' for v in VERSION_CHOICES)
    return f"""<div class="card">{err}
      <form action="{action}" method="post" enctype="multipart/form-data" data-busy="{_e(busy)}"
            data-busy-text="The check starts as soon as the file has arrived. You will then see its progress.">
        <label for="file">Ontology file <span class="muted" style="font-weight:400">(.owl, .ttl, .rdf, .ofn, .owx, .nt; up to {max_mb} MB, a -full release works best)</span>
          <input id="file" name="file" type="file" accept=".owl,.ttl,.rdf,.xml,.ofn,.owx,.omn,.nt,.n3,.jsonld"></label>
        <label for="url">or a URL to the file
          <input id="url" name="url" type="url" placeholder="https://raw.githubusercontent.com/…/my-ontology-full.owl"></label>
        <label for="pmdco_version">Built on PMDco <span class="muted" style="font-weight:400">(if tools cannot detect it, see Version readability)</span>
          <select id="pmdco_version" name="pmdco_version"><option value="">detect automatically</option>{opts}</select></label>
        {keep_choice()}
        <div><button type="submit">{_e(button)}</button></div>
      </form></div>"""


def upload_html(ref: dict, max_mb: int, error: str = "") -> str:
    versions = ", ".join(v["version"] + (" (unreleased)" if v["unreleased"] else "")
                         for v in sorted(ref["pmdco_versions"], key=lambda v: _vkey(v["version"]), reverse=True))
    err = f'<p style="color:var(--broken)"><b>{_e(error)}</b></p>' if error else ""
    body = f"""{tabs("check")}<header class="hero"><div class="eyebrow">Step 3 · PMDco Compatibility</div>
      <h1>Where does your ontology fit?</h1>
      <p class="lead">When PMDco gets a new version, terms can change, move or disappear, and an ontology built on an
      older version may no longer fit. Ontologies that are used together must also not contradict each other.</p>
      <p>This check tests your ontology against PMDco {_e(versions)} and tells you which versions it fits, that is,
      where it behaves exactly as on the version it is built on. It then merges it with the PMDco aligned
      ontologies below on a PMDco version both fit. Problems of your ontology itself are reported by
      <a href="practices">Good practices</a>.</p>
      <ol class="steps3">
        <li>Upload your ontology file or paste a link to it.</li>
        <li>A reasoner, a program that draws logical conclusions, tests it against each PMDco version and each other
          ontology.</li>
        <li>After a few minutes you get a report with a permanent link that you can share.</li>
      </ol></header>
    {_upload_form("check", max_mb, err, "Uploading your ontology …", "Check compatibility")}
    <section><h2>Compared with</h2><p class="muted">The PMDco aligned ontologies, in their most recent official releases, the PMDco
      versions they fit and how they combine with each other are shown in the <a href="aos">PMDco aligned
      ontologies</a> dashboard.</p></section>"""
    return page("PMDco Compatibility", body)


def practices_form_html(max_mb: int, error: str = "") -> str:
    err = f'<p style="color:var(--broken)"><b>{_e(error)}</b></p>' if error else ""
    body = f"""{tabs("practices")}<header class="hero"><div class="eyebrow">Step 2 · PMDco Good practices</div>
      <h1>Does your ontology respect PMDco?</h1>
      <p class="lead">An application ontology should build on PMDco without bending it: it adds its own terms below
      PMDco's, uses PMDco terms as PMDco defines them, and does not change what they mean.</p>
      <p>This check looks at your ontology together with the PMDco version it is built on and lists every design issue,
      with why it matters and how to fix it.</p>
      <ol class="steps3">
        <li>Upload your ontology file or paste a link to it.</li>
        <li>The tool separates your own content from the copy of PMDco it contains and checks it against PMDco with a
          reasoner.</li>
        <li>After about a minute you get a report with a permanent link that you can share.</li>
      </ol></header>
    {_upload_form("practices", max_mb, err, "Uploading your ontology …", "Check good practices")}
    <section><h2>What is checked</h2><div class="card"><ul class="items">
      <li><b>Serious</b>: inconsistency or unsatisfiable classes in the ontology on its own; contradictions with PMDco; own statements about PMDco terms; PMDco classes that get new
        superclasses; own IRIs in the PMDco namespace; PMDco terms the version does not contain; PMDco terms used as
        the wrong kind of entity.</li>
      <li><b>To improve</b>: own statements about upper-level terms (BFO, RO, IAO, OBI, …); own terms that duplicate
        PMDco terms; deprecated PMDco terms.</li>
      <li><b>Recommendation</b>: own statements about PMDco terms that already follow from PMDco (they change nothing
        today, but stay behind when PMDco changes). Every own statement about a PMDco term, including general axioms,
        is tested against PMDco with the reasoner: only those that do not follow from PMDco count as changing its
        meaning.</li>
      <li><b>To improve</b> also: links between PMDco terms and external ontologies; PMDco statements from another
        version than the one the ontology is built on; labels or definitions that override PMDco's.</li>
      <li><b>Information</b>: annotations the ontology adds to PMDco terms, such as translations. Making PMDco terms
        equivalent or inverse to own terms is fine, unless it leads to a contradiction.</li></ul></div></section>
    <section><h2>Other ontology checkers</h2>
      <p class="muted">This check is about PMDco. These free online tools check general OWL good practice and
      complement it. We strongly recommend to also test your ontology with these tools:</p>
      <ul class="items">
        <li><a href="https://lod-4tu.tudelft.nl/askwol/">Ask Wol</a>, an OWL ontology checker and reviewer by the
          TDCC-NES ontology engineers (TU Delft): checks metadata, imports, IRI strategy, namespaces, term naming,
          domains and ranges, labels, comments and reasoning, and draws an interactive class diagram.</li>
        <li><a href="https://oops.linkeddata.es/">OOPS! (OntOlogy Pitfall Scanner!)</a> by the Ontology Engineering
          Group, Universidad Politécnica de Madrid: scans an ontology, given by URI or upload, for the pitfalls in its
          pitfall catalogue.</li>
      </ul></section>"""
    return page("PMDco Good practices", body)


# --------------------------------------------------------------------------- PMDco version detection
def detect_form_html(max_mb: int, error: str = "") -> str:
    err = f'<p style="color:var(--broken)"><b>{_e(error)}</b></p>' if error else ""
    body = f"""{tabs("detect")}<header class="hero"><div class="eyebrow">Step 1 · PMDco Version readability</div>
      <h1>Is your PMDco version really machine-readable?</h1>
      <p class="lead">You know which version of PMDco, the Platform MaterialDigital Core Ontology, your ontology is
      built on. But can a program find that out on its own? Only then can your ontology be compared automatically with
      PMDco and the other application ontologies, and be checked for consistency across the PMDco universe.</p>
      <p>This check reads what your ontology and its repository reveal about the PMDco version, shows how reliably
      tools can detect it, and tells you what to add so that they can.</p>
      <ol class="steps3">
        <li>Upload your ontology file or paste a link to it.</li>
        <li>The tool reads what the ontology and its GitHub repository state about PMDco, and compares the PMDco terms
          inside the file with every PMDco version.</li>
        <li>Within seconds you see the version a tool detects, how reliable that is (green, yellow or red) and what
          to add so that tools can read it.</li>
      </ol></header>
    <div class="card">{err}
      <form action="detect" method="post" enctype="multipart/form-data" data-busy="Reading your PMDco version …"
            data-busy-text="Reading the file, comparing it with every PMDco version and, if it names one, looking at its GitHub repository. This takes a few seconds.">
        <label for="file">Ontology file <span class="muted" style="font-weight:400">(up to {max_mb} MB)</span>
          <input id="file" name="file" type="file" accept=".owl,.ttl,.rdf,.xml,.ofn,.owx,.omn,.nt,.n3,.jsonld"></label>
        <label for="url">or a URL to the file <span class="muted" style="font-weight:400">(a GitHub link also identifies the repository and tag)</span>
          <input id="url" name="url" type="url" placeholder="https://raw.githubusercontent.com/materialdigital/tensile-test-ontology/v3.0.0/tto-full.owl"></label>
        {keep_choice()}
        <div><button type="submit">Check readability</button></div>
      </form></div>
    <section><h2>Why the version matters</h2><div class="card"><p>PMDco evolves over time: terms may be added,
      deprecated, or reorganised. As a result, ontologies built on different PMDco versions may appear incompatible
      simply because of changes in their underlying semantic foundation.</p>
      <p>The good practice check therefore evaluates your ontology against the PMDco version it builds on, while the
      compatibility check evaluates ontologies together against a common PMDco version with which both are compatible.
      Identifying the underlying version is a prerequisite for both checks, which is why the version readability check
      comes first.</p></div></section>
    <section><h2>Which evidence is used</h2><div class="card"><ul class="items">
      <li><b>Declared</b>: the ODK configuration (<code>mirror_from</code> of the PMDco import) at the release tag that
        matches the ontology's version, a PMDco import in the edit file, the header of the PMDco import module,
        versioned PMDco IRIs in the file (e.g. <code>owl:imports</code>).</li>
      <li><b>Derived</b>: which PMDco version the axioms and the labels/definitions of the bundled PMDco copy match,
        and which versions contain every PMDco term the ontology uses.</li>
      <li>Repository information is only used for GitHub repositories built with the Ontology Development Kit.</li>
    </ul></div></section>"""
    return page("PMDco version readability", body)


def detect_html(did: str, r: dict, url: str, created: str) -> str:
    h, c, rp = r["head"], r["conclusion"], r["repo"]
    name = h.get("title") or h.get("ontology_iri") or h["file"]
    basis = {"declared": f"declared by {c['declared_by']}", "derived": f"derived from {c['derived_by']}",
             "range": "range of versions containing all PMDco terms used", "none": "no PMDco 3.x evidence found"}[c["basis"]]
    conflicts = "".join(f"<li>{_e(x)}</li>" for x in c["conflicts"])
    rows = "".join(
        f"<tr><td><span class=\"chip k-{e['kind']}\">{_e(e['kind'])}</span></td><td>{_e(e['method'])}</td>"
        f"<td><b>{_e(e['version'] or ('–' if not e.get('range') else _range(e['range'])))}</b></td>"
        f"<td>{_e(e['strength'])}</td><td>{_e(e['detail'])}<br><span class=\"muted mono\">{_e(e['source'])}</span></td></tr>"
        for e in sorted(r["evidence"], key=lambda e: (e["kind"] != "declared", {"strong": 0, "medium": 1, "weak": 2}[e["strength"]])))
    fp = r["fingerprints"]
    def pct(x):
        return "" if x is None else f"{x:.0%}"
    fprows = "".join(
        f"<tr><td>{_e(v)}</td><td>{pct(fp[v]['axiom_share'])}</td><td>{pct(fp[v]['annotation_share'])}</td>"
        f"<td>{len(fp[v]['missing_terms'])}</td><td>{len(fp[v]['deprecated_terms'])}</td></tr>"
        for v in reversed(r["versions_known"]))  # newest first
    if rp.get("odk"):
        hist = "".join(f"<tr><td class=\"mono\">{_e(x['tag'])}</td><td><b>{_e(x['version'] or '–')}</b></td>"
                       f"<td class=\"mono\">{_e(x['mirror_from'] or ('no PMDco import' if x['config_found'] else 'no ODK configuration at this tag'))}</td>"
                       f"<td>{_e(x.get('via') or '')}</td></tr>" for x in rp.get("history", []))
        repo_html = f"""<dl class="facts"><dt>Repository</dt><dd>{_a(rp['url'], _e(rp['url']))} (found via {_e(rp['found_via'])})</dd>
          <dt>Built with ODK</dt><dd>yes, configuration <code>{_e(rp.get('config_path'))}</code></dd>
          <dt>Read at</dt><dd>{_e(rp.get('ref'))}: {_e(rp.get('ref_reason'))}</dd></dl>
          <h3>PMDco version declared at each tag</h3>
          <div class="tbl"><table><thead><tr><th>Tag</th><th>PMDco</th><th>Source</th><th>Where</th></tr></thead><tbody>{hist or '<tr><td colspan=4 class=muted>no tags</td></tr>'}</tbody></table></div>"""
    else:
        repo_html = f"<p>{_e(' '.join(rp.get('notes', [])) or 'No repository information used.')}</p>" + (
            f'<p class="muted">Repository: {_a(rp["url"], _e(rp["url"]))}</p>' if rp.get("url") else "")
    notes = "".join(f"<li>{_e(n)}</li>" for n in rp.get("notes", []) if rp.get("odk"))
    body = f"""{tabs("detect", "../")}
<header style="display:grid;gap:10px">
  <div class="eyebrow">1 · PMDco Version readability · {_e(did)}</div>
  <h1>{_e(name)}</h1>
  <dl class="facts"><dt>Ontology IRI</dt><dd class="mono">{_e(h['ontology_iri'] or '–')}</dd>
    <dt>Ontology version</dt><dd class="mono">{_e(h['version_info'] or h['version_iri'] or '–')}</dd>
    <dt>File</dt><dd>{_e(h['file'])} ({_e(h['read_as'])}, {h['triples']:,} triples, {r['pmdco_terms_used']} PMDco terms)</dd>
    <dt>Checked</dt><dd>{_e(created)} · {r['seconds']} s</dd></dl>
  <div class="link"><input id="permalink" readonly value="{_e(url)}" aria-label="Permanent link">
    <a class="btn" href="{_e(did)}.json" style="background:transparent;color:var(--accent)">JSON</a></div>
  {retention_note(r)}{_reuse_bar("detect", did)}
  {delkey_box("d", did)}
</header>
{_light(c, r.get("recommendations", []), len(r.get("versions_known", [])))}
<div class="card"><span class="eyebrow">Based on PMDco</span><div class="answer">{_e(c['answer'] or 'unknown')}</div>
  <p class="muted">{_e(basis)}{(' · derived from the content: ' + c['derived']) if c['basis'] == 'declared' and c['derived'] else ''}</p>
  {('<p><b>Contradictions</b></p><ul class="items">' + conflicts + '</ul>') if conflicts else '<p class="muted">The evidence does not contradict itself.</p>'}</div>
{_recommendations_html(r.get("recommendations", []))}
<section><h2>Evidence</h2>
  <div class="tbl"><table><thead><tr><th>Kind</th><th>Method</th><th>PMDco</th><th>Strength</th><th>Details</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section><h2>Repository</h2><div class="card">{repo_html}{('<ul class="items">' + notes + '</ul>') if notes else ''}</div></section>
<section><h2>Comparison with every PMDco 3.x version</h2>
  <p class="muted">Share of the file's PMDco axioms and of its PMDco labels/definitions found in each version; PMDco terms used that are missing or deprecated there.</p>
  <div class="tbl"><table><thead><tr><th>PMDco</th><th>Axioms</th><th>Labels/definitions</th><th>Missing terms</th><th>Deprecated terms</th></tr></thead><tbody>{fprows}</tbody></table></div></section>"""
    return page(f"{name} · PMDco version", body, home="../detect", home_label="New detection")


def _range(vs: list) -> str:
    return vs[0] if len(vs) == 1 else f"{vs[0]} to {vs[-1]}"


def _recommendations_html(recs: list) -> str:
    if not recs:
        return ""
    mark = {"fail": ("✗", "not fulfilled"), "ok": ("✓", "fulfilled"), "na": ("–", "not applicable")}

    def one(x):
        sym, word = mark[x["status"]]
        fix = (f'<p class="muted" style="font-size:.86rem;margin-top:4px">Suggested fix:</p><pre class="fix">{_e(x["fix"])}</pre>'
               if x["status"] == "fail" and x.get("fix") else "")
        details = ('<ul class="probe">' + "".join(f"<li>{_e(d)}</li>" for d in x["details"]) + "</ul>"
                   if x.get("details") else "")
        need = (f'<p class="need"><b>What is needed:</b> {_e(x["need"])}</p>'
                if x["status"] == "fail" and x.get("need") else "")
        why = (f'<details class="why"><summary>ⓘ Why does this matter?</summary><p>{_e(x["why"])}</p></details>'
               if x.get("why") else "")
        return (f'<div class="rec"><h3><span class="mark mark-{x["status"]}" aria-label="{word}">{sym}</span>'
                f'{_e(x["title"])} <span class="muted" style="font-weight:400;font-size:.8rem">{_e(x["group"])}</span></h3>'
                f'<p>{_e(x["finding"])}</p>{details}{need}{fix}{why}</div>')
    fails = [x for x in recs if x["status"] == "fail"]
    rest = [x for x in recs if x["status"] != "fail"]
    n_ok = sum(1 for x in rest if x["status"] == "ok")
    head = (f"{len(fails)} of {len(recs)} points can be improved" if fails else
            "Nothing to improve: every applicable point is fulfilled")
    return (f'<section><h2>How to make your PMDco version machine-readable</h2>'
            f'<p class="muted">{_e(head)}. The fixes use the values found for this ontology.</p>'
            f'<div class="card">{"".join(one(x) for x in fails) or "<p>All applicable recommendations are fulfilled.</p>"}'
            + (f'<details><summary>Fulfilled ({n_ok}) and not applicable ({len(rest) - n_ok})</summary>'
               f'{"".join(one(x) for x in rest)}</details>' if rest else "")
            + "</div></section>")


def _light(c: dict, recs: list, n_versions: int = 0) -> str:
    """Traffic light: red = no PMDco version detectable, green = no issues, yellow = issues."""
    fails = [x for x in recs if x["status"] == "fail"]
    issues = [f"Contradiction: {x}" for x in c.get("conflicts", [])] + [x["title"] for x in fails]
    rng = c.get("range") or []
    if c.get("basis") == "range" and n_versions and len(rng) >= n_versions:
        color, head, text = "red", "Tools cannot detect your PMDco version", (
            "Nothing states a PMDco version and no PMDco copy is bundled. The few PMDco terms used exist in every "
            "PMDco 3.x version, so any of them fits. See the recommendations below.")
        return (f'<div class="light light-red" role="status"><span class="dot" aria-label="Red"></span>'
                f'<div><b>{_e(head)}</b><p>{_e(text)}</p></div></div>')
    if c.get("basis") == "range":
        issues.insert(0, f"Only a range of possible versions ({c['answer']}): nothing states the PMDco version and no "
                         "PMDco copy is bundled")
    if not c.get("answer"):
        color, head, text = "red", "Tools cannot detect your PMDco version", (
            "Neither the file nor a repository states a PMDco version, and the content gives no usable evidence. "
            "See the recommendations below.")
    elif not issues:
        color, head, text = "green", f"PMDco {c['answer']} is detected automatically, no issues", (
            "The evidence agrees and every applicable recommendation is fulfilled.")
    else:
        color, head = "yellow", f"PMDco {c['answer']} is detected, but {len(issues)} issue{'s' if len(issues) != 1 else ''} make it less reliable"
        text = ""
    lst = "<ul>" + "".join(f"<li>{_e(i)}</li>" for i in issues) + "</ul>" if color == "yellow" else ""
    word = {"red": "Red", "green": "Green", "yellow": "Yellow"}[color]
    return (f'<div class="light light-{color}" role="status"><span class="dot" aria-label="{word}"></span>'
            f'<div><b>{_e(head)}</b>{f"<p>{_e(text)}</p>" if text else ""}{lst}</div></div>')
