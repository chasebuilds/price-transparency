"""Self-contained HTML report: no CDN, no external assets, inline SVG chart."""

from __future__ import annotations

import re
from collections import Counter
from html import escape

from price_transparency import __version__
from price_transparency.analysis import Analysis
from price_transparency.quality import RULES
from price_transparency.reports import CASH_NOTE, NOTE, SHOP_NOTE, money, ratio, rule_counts

CSS = """:root{--ink:#2b1d16;--muted:#6f5648;--panel:rgba(255,250,244,.58);
--edge:rgba(255,255,255,.7);
--shadow:0 10px 40px rgba(120,60,20,.18);--accent:#c2551f;--accent2:#e08a2c;--ok:#4f8a4b;
--warn:#c98a12;--bad:#b8322a;--track:rgba(80,40,20,.12);--pill:rgba(255,255,255,.55);
--pill-on:#2b1d16;--pill-on-ink:#fff7ef;
--bg:radial-gradient(1200px 700px at 8% 0%,#ffd3a8 0,transparent 60%),
radial-gradient(900px 600px at 95% 10%,#ffb3a1 0,transparent 55%),
radial-gradient(1000px 800px at 60% 100%,#ffe2a6 0,transparent 60%),
radial-gradient(700px 500px at 0% 90%,#f7b7c8 0,transparent 55%),#fbe9da}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--ink:#f6e8dc;--muted:#c9ab98;
--panel:rgba(40,24,22,.55);--edge:rgba(255,220,190,.14);--shadow:0 10px 40px rgba(0,0,0,.45);
--accent:#ff9a5c;--accent2:#ffc36b;--ok:#8fd28a;--warn:#ffcf5c;--bad:#ff7a6e;
--track:rgba(255,230,210,.12);--pill:rgba(255,235,220,.08);--pill-on:#ffe3cc;--pill-on-ink:#2b1d16;
--bg:radial-gradient(1200px 700px at 8% 0%,#5a2a1c 0,transparent 60%),
radial-gradient(900px 600px at 95% 10%,#4a1f33 0,transparent 55%),
radial-gradient(1000px 800px at 60% 100%,#55361a 0,transparent 60%),#1d1210}}
:root[data-theme=dark]{--ink:#f6e8dc;--muted:#c9ab98;--panel:rgba(40,24,22,.55);
--edge:rgba(255,220,190,.14);--shadow:0 10px 40px rgba(0,0,0,.45);--accent:#ff9a5c;
--accent2:#ffc36b;--ok:#8fd28a;--warn:#ffcf5c;--bad:#ff7a6e;--track:rgba(255,230,210,.12);
--pill:rgba(255,235,220,.08);--pill-on:#ffe3cc;--pill-on-ink:#2b1d16;
--bg:radial-gradient(1200px 700px at 8% 0%,#5a2a1c 0,transparent 60%),
radial-gradient(900px 600px at 95% 10%,#4a1f33 0,transparent 55%),
radial-gradient(1000px 800px at 60% 100%,#55361a 0,transparent 60%),#1d1210}
*{box-sizing:border-box}
html{background:var(--bg);background-attachment:fixed;min-height:100%}
body{margin:0;min-height:100vh;color:var(--ink);background:transparent;
font:15px/1.5 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:24px 16px 48px}
header{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;justify-content:space-between;
margin-bottom:18px}
h1{font-size:26px;margin:0;letter-spacing:-.01em}
h2{font-size:18px;margin:0 0 12px}
.sub{color:var(--muted);font-size:13px}
nav{display:flex;flex-wrap:wrap;gap:6px;padding:6px;border-radius:999px;background:var(--panel);
border:1px solid var(--edge);backdrop-filter:blur(16px) saturate(140%);
-webkit-backdrop-filter:blur(16px) saturate(140%);box-shadow:var(--shadow)}
nav a,nav button{border:0;font:inherit;font-size:13px;padding:6px 14px;border-radius:999px;
color:var(--ink);background:transparent;text-decoration:none;cursor:pointer}
nav a.on{background:var(--pill-on);color:var(--pill-on-ink)}
.panel{background:var(--panel);border:1px solid var(--edge);border-radius:22px;padding:20px;
margin-bottom:18px;backdrop-filter:blur(18px) saturate(140%);
-webkit-backdrop-filter:blur(18px) saturate(140%);box-shadow:var(--shadow)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:12px}
.tile{padding:14px 16px;border-radius:18px;background:var(--pill);border:1px solid var(--edge)}
.tile .k{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.tile .v{font-size:22px;font-weight:650;margin-top:2px;font-variant-numeric:tabular-nums}
.tile.hi .v{color:var(--accent)}
.scroll{overflow-x:auto}
.chart{display:block;min-width:520px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 8px;text-align:left;border-bottom:1px solid var(--track);vertical-align:top}
th{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
td.id{white-space:nowrap}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.sev{display:inline-block;padding:1px 9px;border-radius:999px;font-size:11px;font-weight:600;
color:#fff}
.sev.error{background:var(--bad)}.sev.warning{background:var(--warn);color:#2b1d16}
.sig-above{color:var(--bad);font-weight:600}.sig-below{color:var(--ok);font-weight:600}
.note{color:var(--muted);font-size:13px;margin:0 0 10px}
.mono{font-family:Consolas,"Cascadia Mono",ui-monospace,monospace;font-size:12px}
.detail{color:var(--muted);font-size:12px}
.filters{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.filters button{border:1px solid var(--edge);background:var(--pill);color:var(--ink);
border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
.filters button.on{background:var(--pill-on);color:var(--pill-on-ink)}
svg text{fill:var(--ink);font:12px "Segoe UI",system-ui,sans-serif}
svg .muted{fill:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--muted);margin-top:8px}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;
vertical-align:-1px}
footer{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}
@media (max-width:640px){h1{font-size:21px}.tile .v{font-size:20px}}"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=['overview','spread','compare','shoppable','flags'];
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[href="#'+x+'"]');if(a){a.classList.toggle('on',x===id);
if(x===id)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}});}
window.addEventListener('hashchange',function(){show(location.hash.slice(1));});
show(location.hash.slice(1));window.scrollTo(0,0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
function wire(box,table,attr){document.querySelectorAll(box+' button').forEach(function(b){
b.addEventListener('click',function(){var r=b.getAttribute('data-k');
document.querySelectorAll(box+' button').forEach(function(x){x.classList.toggle('on',x===b);
x.setAttribute('aria-pressed',x===b?'true':'false');});
document.querySelectorAll(table+' tbody tr').forEach(function(tr){
tr.hidden=!(r==='all'||tr.getAttribute(attr)===r);});});});}
wire('#hfilter','#stable','data-h');wire('#rfilter','#flagtable','data-rule');
})();
"""


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _tiles(an: Analysis) -> str:
    items = [("Files", f"{len(an.summaries)}", True),
             ("Rows read", f"{sum(s.rows_read for s in an.summaries):,}", False),
             ("Codes priced", f"{sum(s.codes for s in an.summaries):,}", False),
             ("Shared codes", f"{len(an.compare):,}", True),
             ("Flags", f"{len(an.flags):,}", True),
             ("Errors", f"{sum(s.errors for s in an.summaries):,}", False)]
    return "".join(f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
                   f'<div class="v">{_e(v)}</div></div>' for k, v, hi in items)


def _files_table(an: Analysis) -> str:
    body = "".join(
        f"<tr><td>{_e(s.name)}</td><td>{_e(s.label)}</td><td>{_e(s.source_format)}</td>"
        f"<td>{_e(s.spec)}</td>"
        f'<td class="n">{s.rows_read:,}</td><td class="n">{s.rows_used:,}</td>'
        f'<td class="n">{s.codes:,}</td><td class="n">{s.errors}</td>'
        f'<td class="n">{s.warnings}</td></tr>' for s in an.summaries)
    return ('<div class="scroll"><table><thead><tr><th>File</th><th>Name in file</th>'
            '<th>Format</th><th>Spec</th><th class="n">Rows</th><th class="n">Used</th>'
            '<th class="n">Codes</th><th class="n">Errors</th><th class="n">Warnings</th></tr>'
            f"</thead><tbody>{body}</tbody></table></div>")


def _rule_table(an: Analysis) -> str:
    counts = rule_counts(an)
    body = "".join(
        f'<tr><td class="id">{r}</td><td>{_e(t)}</td><td><span class="sev {sv}">{sv}</span></td>'
        f'<td class="n">{counts[r]}</td></tr>' for r, (t, sv, _e2) in RULES.items())
    return ('<div class="scroll"><table><thead><tr><th>Rule</th><th>Flag</th><th>Severity</th>'
            f'<th class="n">Count</th></tr></thead><tbody>{body}</tbody></table></div>')


def _chart(an: Analysis) -> str:
    """Bars: median negotiated rate over cash price is not charted; show ratio per code."""
    items = sorted((s for n in an.names for s in an.spreads[n]),
                   key=lambda s: -s.ratio)[:12]
    if not items:
        return ""
    width, h, left = 640, 22 * len(items) + 30, 170
    top = max(s.ratio for s in items)
    labels = Counter((s.hospital, s.ctype, s.code) for s in items)
    rows = []
    for i, s in enumerate(items):
        y = 12 + i * 22
        w = (width - left - 60) * (s.ratio - 1) / (top - 1) if top > 1 else 0
        rows.append(
            f'<text x="0" y="{y + 12}">{_e(s.hospital)} {_e(s.ctype)} {_e(s.code)}'
            + (f' ({_e(s.variant)})' if labels[(s.hospital, s.ctype, s.code)] > 1 else '')
            + '</text>'
            f'<rect x="{left}" y="{y}" width="{max(w, 1):.1f}" height="14" rx="4" '
            f'fill="var(--accent)"/><text class="muted" x="{left + w + 6:.1f}" y="{y + 12}">'
            f"{s.ratio:.2f}x</text>")
    return (f'<div class="scroll"><svg class="chart" viewBox="0 0 {width} {h}" width="100%" '
            'role="img" aria-label="Widest max over min price ratio by code">'
            f'{"".join(rows)}</svg></div>')


def _spread_table(an: Analysis) -> str:
    rows = "".join(
        f'<tr data-h="{_e(s.hospital)}"><td>{_e(s.hospital)}</td>'
        f'<td class="id">{_e(s.ctype)} {_e(s.code)}</td><td>{_e(s.variant)}</td>'
        f'<td>{_e(s.description)}</td><td class="n">{s.n}</td><td class="n">{money(s.minimum)}</td>'
        f'<td class="n">{money(s.median)}</td><td class="n">{money(s.maximum)}</td>'
        f'<td class="n">{money(s.iqr)}</td><td class="n">{ratio(s.ratio)}</td>'
        f'<td class="n">{money(s.cash)}</td><td class="n">{ratio(s.cash_vs_median)}</td></tr>'
        for n in an.names for s in an.spreads[n])
    btns = '<button class="on" data-k="all" aria-pressed="true">all</button>' + "".join(
        f'<button aria-pressed="false" data-k="{_e(n)}">{_e(n)}</button>' for n in an.names)
    return (f'<div class="filters" id="hfilter">{btns}</div><div class="scroll">'
            '<table id="stable"><thead><tr><th>File</th><th>Code</th><th>Setting</th>'
            '<th>Description</th>'
            '<th class="n">Rates</th><th class="n">Min</th><th class="n">Median</th>'
            '<th class="n">Max</th><th class="n">IQR</th><th class="n">Max/min</th>'
            '<th class="n">Cash</th><th class="n">Cash/med</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")


def _compare_table(an: Analysis) -> str:
    if len(an.names) < 2:
        return '<p class="note">Needs at least two files.</p>'
    head = "".join(f'<th class="n">{_e(n)}</th>' for n in an.names)
    rows = "".join(
        f'<tr><td class="id">{_e(c.ctype)} {_e(c.code)}</td><td>{_e(c.variant)}</td>'
        f'<td>{_e(c.description)}</td>'
        + "".join(f'<td class="n">{money(c.medians.get(n))}</td>' for n in an.names)
        + f'<td>{_e(c.low)}</td><td>{_e(c.high)}</td><td class="n">{ratio(c.ratio)}</td></tr>'
        for c in an.compare)
    return ('<div class="scroll"><table><thead><tr><th>Code</th><th>Setting</th>'
            f'<th>Description</th>{head}<th>Lowest</th><th>Highest</th>'
            '<th class="n">High/low</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")


def _shoppable_table(an: Analysis) -> str:
    head = "".join(f'<th class="n">{_e(n)}</th>' for n in an.names)
    rows = "".join(
        f'<tr><td class="id">{_e(s.ctype)} {_e(s.code)}</td>'
        f'<td>{_e(s.variant if s.description else "-")}</td>'
        f'<td>{_e(s.description or "-")}</td>'
        + "".join(f'<td class="n">{money(sp.median if sp else None)}</td>'
                  for sp in s.spreads.values()) + "</tr>" for s in an.shoppable)
    return ('<div class="scroll"><table><thead><tr><th>Code</th><th>Setting</th>'
            f"<th>Description</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>")


def _flag_table(an: Analysis) -> str:
    rows = "".join(
        f'<tr data-rule="{f.rule}"><td class="id mono">{_e(f.id)}</td><td>{_e(f.file)}</td>'
        f'<td><span class="sev {f.severity}">{f.severity}</span></td><td>{_e(f.where)}</td>'
        f'<td class="detail">{_e(f.message)}</td></tr>' for f in an.flags)
    btns = '<button class="on" data-k="all" aria-pressed="true">all</button>' + "".join(
        f'<button aria-pressed="false" data-k="{r}">{r}</button>' for r in RULES)
    return (f'<div class="filters" id="rfilter">{btns}</div><div class="scroll">'
            '<table id="flagtable"><thead><tr><th>Flag</th><th>File</th><th>Severity</th>'
            f"<th>Where</th><th>Message</th></tr></thead><tbody>{rows}</tbody></table></div>")


def to_html(an: Analysis) -> str:
    title = an.policy.org_name or "Hospital price files"
    nav = "".join(f'<a href="#{i}">{t}</a>' for i, t in (
        ("overview", "Overview"), ("spread", "Spread"), ("compare", "Compare"),
        ("shoppable", "Shoppable"), ("flags", "Flags")))
    # every table has one header row; data text is escaped, so "<th" only appears in markup
    return re.sub(r"<th(?=[ >])", '<th scope="col"', f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Price transparency: {_e(title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header><div><h1>Price transparency check</h1><div class="sub">{_e(title)} &middot; v{__version__}
</div></div><nav>{nav}<button id="theme" type="button">Theme</button></nav></header>
<section id="overview"><div class="panel"><h2>Overview</h2><p class="note">{_e(NOTE)}</p>
<div class="tiles">{_tiles(an)}</div></div>
<div class="panel"><h2>Files</h2>{_files_table(an)}</div>
<div class="panel"><h2>Flags by rule</h2>{_rule_table(an)}</div>
<div class="panel"><h2>Widest spread within a code</h2>{_chart(an)}</div></section>
<section id="spread" class="panel" hidden><h2>Price spread per code</h2>
<p class="note">Negotiated dollar rates across payer plans. {_e(CASH_NOTE)}</p>
{_spread_table(an)}</section>
<section id="compare" class="panel" hidden><h2>Hospital comparison on shared codes</h2>
<p class="note">Median negotiated dollar rate per hospital. Review only: files differ in
payers, so a wide gap is a prompt for a closer look, not a finding.</p>{_compare_table(an)}
</section>
<section id="shoppable" class="panel" hidden><h2>Shoppable services (illustrative)</h2>
<p class="note">{_e(SHOP_NOTE)}</p>{_shoppable_table(an)}</section>
<section id="flags" class="panel" hidden><h2>Flags</h2>
<p class="note">A flag says look at this row. It does not say the row is wrong.</p>
{_flag_table(an)}</section>
<footer>price-transparency {__version__}. Synthetic data only. Not affiliated with CMS.
This tool does not certify compliance.</footer>
</div>
<script>{JS}</script>
</body>
</html>
""")
