#!/usr/bin/env python3
"""Build the static GitHub Pages site from README.md and docs/*.md.

Usage:
  python3 tools/build-site.py [--check]

Requires pandoc (https://pandoc.org). Output is written to site/:
one HTML page per source document, a landing page, and assets/.

The page order is deliberate: user-facing material (overview, status,
compatibility, recovery) comes first, project material next, and the
advanced firmware-internals deep dives last. Every advanced page ends with
a "Related topics" block generated from the RELATED graph below.

--check rebuilds into a temporary directory and exits non-zero if the
committed site/ differs, which is useful in CI.
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'site'
REPO = 'https://github.com/brrrassica/cezanne-m715q'
BRANCH = 'main'

SECTIONS = [
    ('start', 'Start here',
     'What this is, whether your machine is supported, and how to get out of trouble.'),
    ('project', 'The project',
     'Porting strategy, image history and the tooling.'),
    ('advanced', 'Advanced: firmware internals',
     'Deep dives into the UEFI image. These pages cross-reference each other.'),
    ('reference', 'Reference',
     'Indexes and definitions.'),
]

# id, title, source, section, summary, related ids
PAGES = [
    dict(id='overview', title='Overview', src='README.md', section='start',
         summary='What this project is, what it targets, and what it does not.',
         related=['status', 'compatibility', 'porting']),
    dict(id='status', title='Status', src='docs/status.md', section='start',
         summary='What is done, what is unverified, and what is blocked.',
         related=['overview', 'compatibility', 'recovery', 'build-history']),
    dict(id='compatibility', title='Hardware & compatibility',
         src='docs/hardware-bringup.md', section='start',
         summary='Machine types, preparing a mule, flashing, and power targets.',
         related=['recovery', 'status', 'porting']),
    dict(id='recovery', title='Recovery', src='docs/recovery.md', section='start',
         summary='Diagnose a brick and recover the SPI flash externally.',
         related=['compatibility', 'porting', 'status']),

    dict(id='porting', title='Porting strategy',
         src='docs/firmware-porting.md', section='project',
         summary='How the firmware is ported, step by step, and how failures look.',
         related=['modding-plan', 'build-history', 'compatibility', 'firmware-map']),
    dict(id='modding-plan', title='Modding plan', src='docs/modding-plan.md',
         section='project',
         summary='What to excise and insert, module correspondence, and risks.',
         related=['porting', 'build-history', 'firmware-map', 'status']),
    dict(id='8mb-plan', title='Fitting into 8 MiB', src='docs/8mb-port-plan.md',
         section='project',
         summary='Measured size budget, strategy choice, and the pruning catalogue.',
         related=['modding-plan', 'firmware-map-gen1', 'status', 'tools']),
    dict(id='build-history', title='Build history', src='docs/transplant-log.md',
         section='project',
         summary='Every built image v1-v7 and what it changed.',
         related=['modding-plan', 'porting', 'status', 'tools']),
    dict(id='tools', title='Tools', src='docs/tools.md', section='project',
         summary='Every script and driver: usage, inputs, outputs and caveats.',
         related=['power-delivery', 'superio', 'memory-training', 'build-history']),

    dict(id='firmware-map', title='Firmware map', src='docs/firmware-map.md',
         section='advanced',
         summary='The full 16 MiB layout: FVs, PSP/BIOS directories, microcode, NVAR.',
         related=['firmware-map-gen1', 'power-delivery', 'superio',
                  'memory-training', 'modding-plan']),
    dict(id='firmware-map-gen1', title='Firmware map (Gen 1)',
         src='docs/firmware-map-gen1.md', section='advanced',
         summary='The 8 MiB M11KT53A layout, space use, and whether AGESA fits.',
         related=['firmware-map', 'modding-plan', 'memory-training',
                  'power-delivery']),
    dict(id='power-delivery', title='Power delivery', src='docs/power-delivery.md',
         section='advanced',
         summary='CPU/SoC VRM, DLDOs, DRAM rails and board sequencing in firmware.',
         related=['firmware-map', 'superio', 'memory-training', 'power-limits',
                  'ctdp']),
    dict(id='superio', title='Super I/O', src='docs/superio.md', section='advanced',
         summary='The IT8738 LPC Super I/O and its ACPI index/data access.',
         related=['firmware-map', 'power-delivery', 'memory-training', 'tools']),
    dict(id='memory-training', title='Memory training', src='docs/memory-training.md',
         section='advanced',
         summary='The DRAM init and PMU training pipeline, from SPD to APOB.',
         related=['firmware-map', 'power-delivery', 'superio', 'tools']),
    dict(id='power-limits', title='Power limits', src='docs/power-limit.md',
         section='advanced',
         summary='What the firmware can and cannot cap, and the runtime cap.',
         related=['ctdp', 'eco-mode', 'power-delivery']),
    dict(id='ctdp', title='cTDP & CBS limits', src='docs/ctdp.md',
         section='advanced',
         summary='cTDP and the PPT/TDC/EDC knobs in the Lenovo image.',
         related=['power-limits', 'eco-mode', 'power-delivery']),
    dict(id='eco-mode', title='Eco Mode', src='docs/eco-mode.md', section='advanced',
         summary='How AMD AOD "Eco Mode" really works.',
         related=['power-limits', 'ctdp']),

    dict(id='glossary', title='Glossary', src='docs/glossary.md', section='reference',
         summary='Acronyms and firmware/CPU terms used throughout the repo.',
         related=['docs-index']),
    dict(id='docs-index', title='Documentation index', src='docs/README.md',
         section='reference',
         summary='The documentation map, reading paths and conventions.',
         related=['glossary', 'overview']),
]

PAGE_BY_ID = {p['id']: p for p in PAGES}
SRC_TO_PAGE = {p['src']: p['id'] for p in PAGES}

# Extra aliases so links written from a different directory still resolve.
ALIASES = {
    'docs/README.md': 'docs-index',
    'README.md': 'overview',
}


def repo_path(src, href):
    """Resolve a link in a source document to a repo-relative path."""
    base = os.path.dirname(src)
    return os.path.normpath(os.path.join(base, href)).replace(os.sep, '/')


def rewrite_links(body, src):
    def repl(m):
        quote, href = m.group(1), html.unescape(m.group(2))
        if not href or href.startswith(('#', 'http://', 'https://', 'mailto:',
                                        'data:', 'javascript:')):
            return m.group(0)
        parts = urlsplit(href)
        path, frag = parts.path, parts.fragment
        if not path:
            return m.group(0)
        target = repo_path(src, path)
        page = SRC_TO_PAGE.get(target) or ALIASES.get(target)
        if page:
            new = page + '.html'
        else:
            # Point anything outside the site at the GitHub source.
            kind = 'tree' if (ROOT / target).is_dir() else 'blob'
            new = f'{REPO}/{kind}/{BRANCH}/{target}'
        if frag:
            new += '#' + frag
        return f'href={quote}{html.escape(new, quote=True)}{quote}'
    return re.sub(r'href=(["\'])(.*?)\1', repl, body)


def md_to_html(src):
    proc = subprocess.run(
        ['pandoc', '-f', 'gfm', '-t', 'html5', '--wrap=none',
         str(ROOT / src)],
        capture_output=True, text=True)
    if proc.returncode:
        sys.exit(f'pandoc failed for {src}:\n{proc.stderr}')
    return rewrite_links(proc.stdout, src)


def strip_tags(text):
    return html.unescape(re.sub(r'<[^>]+>', '', text)).strip()


def toc(body):
    items = []
    for m in re.finditer(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body, re.S):
        level, anchor, text = m.group(1), m.group(2), strip_tags(m.group(3))
        items.append((int(level), anchor, text))
    if len(items) < 3:
        return ''
    out = ['<nav class="toc" aria-label="On this page">',
           '<p class="toc-title">On this page</p>', '<ul>']
    for level, anchor, text in items:
        out.append(f'<li class="lvl{level}"><a href="#{anchor}">{html.escape(text)}</a></li>')
    out.append('</ul></nav>')
    return '\n'.join(out)


def related_html(page):
    items = [PAGE_BY_ID[r] for r in page['related'] if r in PAGE_BY_ID]
    if not items:
        return ''
    cards = '\n'.join(
        f'<a class="related-card" href="{p["id"]}.html">'
        f'<span class="related-title">{html.escape(p["title"])}</span>'
        f'<span class="related-sum">{html.escape(p["summary"])}</span></a>'
        for p in items)
    return ('<section class="related" aria-label="Related topics">'
            '<h2>Related topics</h2>'
            f'<div class="related-grid">{cards}</div></section>')


def sidebar(active):
    out = ['<nav class="sidebar" id="sidebar" aria-label="Topics">']
    for sid, label, _ in SECTIONS:
        pages = [p for p in PAGES if p['section'] == sid]
        out.append(f'<div class="side-group"><p class="side-label">{html.escape(label)}</p><ul>')
        for p in pages:
            cls = ' class="active"' if p['id'] == active else ''
            out.append(f'<li><a{cls} href="{p["id"]}.html">{html.escape(p["title"])}</a></li>')
        out.append('</ul></div>')
    out.append('</nav>')
    return '\n'.join(out)


def crumbs(page):
    section = next(s for s in SECTIONS if s[0] == page['section'])
    return (f'<nav class="crumbs" aria-label="Breadcrumb">'
            f'<a href="index.html">Home</a> <span>/</span> '
            f'<span>{html.escape(section[1])}</span> <span>/</span> '
            f'<span aria-current="page">{html.escape(page["title"])}</span></nav>')


def pager(index):
    prev = PAGES[index - 1] if index > 0 else None
    nxt = PAGES[index + 1] if index + 1 < len(PAGES) else None
    parts = ['<nav class="pager" aria-label="Previous and next">']
    if prev:
        parts.append(f'<a class="prev" href="{prev["id"]}.html">'
                     f'<span>Previous</span>{html.escape(prev["title"])}</a>')
    else:
        parts.append('<span></span>')
    if nxt:
        parts.append(f'<a class="next" href="{nxt["id"]}.html">'
                     f'<span>Next</span>{html.escape(nxt["title"])}</a>')
    parts.append('</nav>')
    return ''.join(parts)


TEMPLATE = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · M715q firmware notes</title>
<meta name="description" content="{description}">
<link rel="stylesheet" href="assets/style.css">
<link rel="icon" href="assets/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="assets/favicon-32.png">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<link rel="manifest" href="assets/site.webmanifest">
<meta name="theme-color" content="#a8480a">
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="topbar">
  <button class="menu-toggle" id="menu-toggle" aria-controls="sidebar" aria-expanded="false">Menu</button>
  <a class="brand" href="index.html"><span class="brand-mark">M715q</span> <span class="brand-sub">firmware notes</span></a>
  <div class="search"><input id="filter" type="search" placeholder="Filter topics…" aria-label="Filter topics"></div>
  <a class="gh" href="{repo}">GitHub ↗</a>
</header>
<div class="layout">
{sidebar}
<main id="content" class="content">
{crumbs}
<article class="prose">
{body}
</article>
{related}
{pager}
</main>
{toc}
</div>
<footer class="footer">
  <p>Firmware notes for the ThinkCentre M715q · <a href="{repo}">source on GitHub</a> · generated from <code>README.md</code> and <code>docs/</code> by <code>tools/build-site.py</code></p>
</footer>
<script src="assets/app.js"></script>
</body>
</html>
'''


def render_page(page, index):
    body = md_to_html(page['src'])
    page_toc = toc(body)
    out = TEMPLATE.format(
        title=html.escape(page['title']),
        description=html.escape(page['summary']),
        repo=REPO,
        sidebar=sidebar(page['id']),
        crumbs=crumbs(page),
        body=body,
        related=related_html(page),
        pager=pager(index),
        toc=page_toc,
    )
    return out


def cards(ids):
    out = ['<div class="cards">']
    for pid in ids:
        p = PAGE_BY_ID[pid]
        out.append(
            f'<a class="card" href="{p["id"]}.html">'
            f'<span class="card-kicker">{html.escape(next(s[1] for s in SECTIONS if s[0] == p["section"]))}</span>'
            f'<span class="card-title">{html.escape(p["title"])}</span>'
            f'<span class="card-sum">{html.escape(p["summary"])}</span>'
            f'<span class="card-arrow">Read →</span></a>')
    out.append('</div>')
    return '\n'.join(out)


LANDING = '''
<section class="hero">
  <p class="kicker">ThinkCentre M715q · AMD Ryzen port · firmware research</p>
  <h1>Running Ryzen 3000/5000G on the M715q</h1>
  <p class="lede">This is a working notebook for porting newer AMD Ryzen support
  onto the Lenovo ThinkCentre M715q. It records what the UEFI image actually
  contains, which parts of it control power, Super I/O and memory training,
  and how to compare a Gen-2 image with the older Gen-1 mule.</p>
  <div class="cta">
    <a class="primary" href="overview.html">Start with the overview</a>
    <a href="status.html">Current status</a>
  </div>
</section>

<div class="notice">
  <strong>Before you flash anything.</strong> Firmware modding can brick the
  machine. Read <a href="compatibility.html">Hardware &amp; compatibility</a>
  and <a href="recovery.html">Recovery</a> first, and keep hardware
  experiments on the mule, never the working daily machine.
</div>

<section class="home-section">
  <div class="section-head"><h2>Start here</h2>
  <p>Human-facing information first: what the project is, whether it applies
  to your machine, and how to recover if something goes wrong.</p></div>
  ''' + cards(['overview', 'status', 'compatibility', 'recovery']) + '''
</section>

<section class="home-section">
  <div class="section-head"><h2>The project</h2>
  <p>How the port is put together, what each image changed, and the tools
  used to inspect and build it.</p></div>
  ''' + cards(['porting', 'modding-plan', 'build-history', 'tools']) + '''
</section>

<section class="home-section">
  <div class="section-head"><h2>Advanced: firmware internals</h2>
  <p>Deep dives into the UEFI image. Each page links to the others it
  depends on, so the set reads as a graph rather than a flat list.</p></div>
  ''' + cards(['firmware-map', 'power-delivery', 'superio', 'memory-training',
               'power-limits', 'ctdp', 'eco-mode']) + '''
  <div class="topic-map">
    <h3>How the advanced topics connect</h3>
    <ul>
      <li><a href="firmware-map.html">Firmware map</a> is the index of the image:
      it locates the modules discussed by
      <a href="power-delivery.html">Power delivery</a>,
      <a href="superio.html">Super I/O</a> and
      <a href="memory-training.html">Memory training</a>.</li>
      <li><a href="power-delivery.html">Power delivery</a> covers the VRM,
      DLDO and DRAM rails; the limits applied to them are in
      <a href="power-limits.html">Power limits</a>,
      <a href="ctdp.html">cTDP &amp; CBS limits</a> and
      <a href="eco-mode.html">Eco Mode</a>.</li>
      <li><a href="memory-training.html">Memory training</a> and
      <a href="superio.html">Super I/O</a> both touch board GPIO and
      sequencing described in <a href="power-delivery.html">Power delivery</a>.</li>
      <li><a href="tools.html">Tools</a> documents the comparison scripts used
      by all three deep dives.</li>
    </ul>
  </div>
</section>

<section class="home-section">
  <div class="section-head"><h2>Reference</h2>
  <p>Definitions and the documentation index.</p></div>
  ''' + cards(['glossary', 'docs-index']) + '''
</section>
'''


def render_landing():
    return TEMPLATE.format(
        title='Home',
        description='Running Ryzen 3000/5000G on the ThinkCentre M715q: firmware research notes.',
        repo=REPO,
        sidebar=sidebar('index'),
        crumbs='',
        body=LANDING,
        related='',
        pager='',
        toc='',
    )


CSS = r'''/* M715q firmware notes - no external dependencies */
:root {
  --bg: #fbfaf7;
  --panel: #f2efe9;
  --panel-2: #e9e5dd;
  --text: #1d1b18;
  --muted: #655f56;
  --line: #ddd7cc;
  --accent: #a8480a;
  --accent-soft: #f6e3d3;
  --code-bg: #efebe3;
  --radius: 10px;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #151412;
    --panel: #1d1b18;
    --panel-2: #26231f;
    --text: #e9e4da;
    --muted: #a39b8e;
    --line: #35312b;
    --accent: #f0a35e;
    --accent-soft: #3a2617;
    --code-bg: #23201c;
  }
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 16px/1.65 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
a { color: var(--accent); text-decoration-thickness: 1px; text-underline-offset: 2px; }
a:hover { text-decoration-thickness: 2px; }
.skip { position: absolute; left: -999px; top: 0; background: var(--accent); color: #fff; padding: .5rem .8rem; z-index: 20; }
.skip:focus { left: .5rem; top: .5rem; }

.topbar {
  position: sticky; top: 0; z-index: 10;
  display: flex; align-items: center; gap: 1rem;
  padding: .65rem 1.2rem;
  background: color-mix(in srgb, var(--bg) 88%, transparent);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--line);
}
.brand { color: var(--text); text-decoration: none; font-weight: 700; letter-spacing: -.01em; }
.brand-mark { color: var(--accent); }
.brand-sub { font-weight: 400; color: var(--muted); }
.search { margin-left: auto; }
.search input {
  width: min(22rem, 34vw); padding: .45rem .7rem;
  border: 1px solid var(--line); border-radius: 999px;
  background: var(--panel); color: var(--text); font: inherit; font-size: .9rem;
}
.search input:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
.gh { color: var(--muted); text-decoration: none; font-size: .9rem; white-space: nowrap; }
.gh:hover { color: var(--accent); }
.menu-toggle { display: none; font: inherit; background: var(--panel); color: var(--text); border: 1px solid var(--line); border-radius: 8px; padding: .35rem .6rem; }

.layout {
  display: grid;
  grid-template-columns: clamp(14rem, 16vw, 19rem) minmax(0, 1fr) clamp(12rem, 14vw, 17rem);
  gap: clamp(1.2rem, 2.4vw, 2.8rem);
  width: 100%;
  max-width: none;
  margin: 0;
  padding: 1.6rem clamp(1rem, 2vw, 2.2rem) 3rem;
  align-items: start;
}
.sidebar { position: sticky; top: 4.4rem; max-height: calc(100vh - 5rem); overflow: auto; padding-right: .4rem; }
.side-group { margin-bottom: 1.3rem; }
.side-label {
  margin: 0 0 .3rem; font-size: .72rem; letter-spacing: .09em;
  text-transform: uppercase; color: var(--muted); font-weight: 700;
}
.sidebar ul { list-style: none; margin: 0; padding: 0; }
.sidebar li a {
  display: block; padding: .28rem .55rem; margin: .05rem 0;
  color: var(--text); text-decoration: none; border-radius: 7px; font-size: .93rem;
}
.sidebar li a:hover { background: var(--panel); }
.sidebar li a.active { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.sidebar li.hidden { display: none; }

.content { min-width: 0; }
.crumbs { font-size: .8rem; color: var(--muted); margin: 0 0 1rem; }
.crumbs a { color: var(--muted); }
.crumbs span { margin: 0 .25rem; }

.prose { max-width: none; }
.prose h1 { font-size: clamp(1.8rem, 3vw, 2.5rem); line-height: 1.15; letter-spacing: -.02em; margin: 0 0 1rem; }
.prose h2 { margin-top: 2.2rem; padding-top: .4rem; border-top: 1px solid var(--line); font-size: 1.35rem; letter-spacing: -.01em; }
.prose h3 { margin-top: 1.7rem; font-size: 1.1rem; }
.prose p, .prose li { color: var(--text); }
.prose img { max-width: 100%; height: auto; }
.prose code { background: var(--code-bg); padding: .12em .35em; border-radius: 4px; font-size: .88em; }
.prose pre { background: var(--code-bg); padding: .9rem 1rem; border-radius: var(--radius); overflow: auto; border: 1px solid var(--line); }
.prose pre code { background: none; padding: 0; }
.prose table { width: 100%; border-collapse: collapse; display: block; overflow-x: auto; margin: 1rem 0; font-size: .9rem; }
.prose th, .prose td { border: 1px solid var(--line); padding: .45rem .6rem; text-align: left; vertical-align: top; }
.prose th { background: var(--panel); }
.prose blockquote { margin: 1rem 0; padding: .2rem 1rem; border-left: 3px solid var(--accent); background: var(--panel); color: var(--muted); }
.prose hr { border: 0; border-top: 1px solid var(--line); margin: 2rem 0; }

.toc { position: sticky; top: 4.4rem; max-height: calc(100vh - 5rem); overflow: auto; font-size: .85rem; }
.toc-title { margin: 0 0 .4rem; font-size: .72rem; letter-spacing: .09em; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.toc ul { list-style: none; margin: 0; padding: 0; border-left: 1px solid var(--line); }
.toc li a { display: block; padding: .18rem .7rem; color: var(--muted); text-decoration: none; }
.toc li a:hover { color: var(--accent); }
.toc li.lvl3 a { padding-left: 1.5rem; font-size: .8rem; }

.related { margin-top: 3rem; padding-top: .4rem; border-top: 1px solid var(--line); }
.related h2 { font-size: 1.1rem; }
.related-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); gap: .7rem; }
.related-card { display: flex; flex-direction: column; gap: .15rem; padding: .75rem .85rem; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); text-decoration: none; color: var(--text); }
.related-card:hover { border-color: var(--accent); }
.related-title { font-weight: 650; color: var(--accent); }
.related-sum { font-size: .85rem; color: var(--muted); }

.pager { display: flex; justify-content: space-between; gap: 1rem; margin-top: 2.5rem; padding-top: 1.2rem; border-top: 1px solid var(--line); }
.pager a { display: flex; flex-direction: column; text-decoration: none; color: var(--text); font-weight: 600; max-width: 45%; }
.pager a span { font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.pager .next { text-align: right; margin-left: auto; }

/* landing */
.hero { max-width: 52rem; padding: 1rem 0 2rem; }
.kicker { margin: 0 0 .6rem; font-size: .78rem; letter-spacing: .1em; text-transform: uppercase; color: var(--accent); font-weight: 700; }
.hero h1 { font-size: clamp(2rem, 4.5vw, 3.4rem); line-height: 1.07; letter-spacing: -.03em; margin: 0 0 1rem; }
.lede { font-size: 1.12rem; color: var(--muted); max-width: 44rem; }
.cta { display: flex; flex-wrap: wrap; gap: .7rem; margin-top: 1.3rem; }
.cta a { display: inline-block; padding: .55rem .95rem; border-radius: 999px; border: 1px solid var(--line); text-decoration: none; color: var(--text); font-weight: 600; font-size: .92rem; }
.cta a.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.cta a:hover { border-color: var(--accent); }
.notice { max-width: 52rem; padding: .9rem 1.1rem; border-left: 4px solid var(--accent); background: var(--panel); border-radius: 0 var(--radius) var(--radius) 0; font-size: .92rem; }
.home-section { margin-top: 2.8rem; }
.section-head h2 { font-size: 1.4rem; margin: 0 0 .2rem; letter-spacing: -.01em; }
.section-head p { margin: 0 0 1rem; color: var(--muted); max-width: 46rem; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: .8rem; }
.card { display: flex; flex-direction: column; gap: .2rem; padding: 1rem 1.05rem; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); color: var(--text); text-decoration: none; transition: border-color .15s ease, transform .15s ease; }
.card:hover { border-color: var(--accent); transform: translateY(-1px); }
.card-kicker { font-size: .68rem; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.card-title { font-size: 1.02rem; font-weight: 700; }
.card-sum { font-size: .86rem; color: var(--muted); line-height: 1.45; }
.card-arrow { margin-top: .35rem; font-size: .8rem; color: var(--accent); font-weight: 600; }
.topic-map { margin-top: 1.4rem; padding: 1rem 1.2rem; background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); }
.topic-map h3 { margin: 0 0 .5rem; font-size: .95rem; }
.topic-map ul { margin: 0; padding-left: 1.2rem; }
.topic-map li { margin: .3rem 0; font-size: .9rem; color: var(--muted); }

.footer { border-top: 1px solid var(--line); padding: 1.4rem 1.2rem 2rem; text-align: center; color: var(--muted); font-size: .82rem; }
.footer p { max-width: 60rem; margin: 0 auto; }

@media (max-width: 72rem) {
  .layout { grid-template-columns: 15rem minmax(0, 1fr); }
  .toc { display: none; }
}
@media (max-width: 54rem) {
  .topbar { flex-wrap: wrap; }
  .menu-toggle { display: inline-block; }
  .search { order: 3; width: 100%; margin-left: 0; }
  .search input { width: 100%; }
  .layout { grid-template-columns: 1fr; padding-top: 1rem; }
  .sidebar { display: none; position: static; max-height: none; }
  .sidebar.open { display: block; }
  .prose { max-width: none; }
}
'''


JS = r'''// Minimal site behaviour: mobile menu + sidebar filter.
(function () {
  var toggle = document.getElementById('menu-toggle');
  var sidebar = document.getElementById('sidebar');
  if (toggle && sidebar) {
    toggle.addEventListener('click', function () {
      var open = sidebar.classList.toggle('open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  var filter = document.getElementById('filter');
  if (filter && sidebar) {
    filter.addEventListener('input', function () {
      var q = filter.value.trim().toLowerCase();
      sidebar.querySelectorAll('.side-group').forEach(function (group) {
        var shown = 0;
        group.querySelectorAll('li').forEach(function (li) {
          var hit = !q || li.textContent.toLowerCase().indexOf(q) !== -1;
          li.classList.toggle('hidden', !hit);
          if (hit) shown++;
        });
        group.style.display = shown ? '' : 'none';
      });
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === '/' && document.activeElement !== filter) {
        e.preventDefault(); filter.focus();
      }
    });
  }
})();
'''


def build(out_dir):
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / 'assets').mkdir(parents=True)
    (out / 'assets' / 'style.css').write_text(CSS)
    (out / 'assets' / 'app.js').write_text(JS)
    # Static binary assets (favicons, manifest) live outside the generated
    # text so the generator stays deterministic and CI needs no imagemagick.
    src_assets = ROOT / 'site-src' / 'assets'
    if src_assets.is_dir():
        for f in sorted(src_assets.iterdir()):
            if f.is_file():
                shutil.copy2(f, out / 'assets' / f.name)
    (out / '.nojekyll').write_text('')
    (out / 'index.html').write_text(render_landing())
    for i, page in enumerate(PAGES):
        (out / f'{page["id"]}.html').write_text(render_page(page, i))


def main():
    if '--check' in sys.argv[1:]:
        with tempfile.TemporaryDirectory() as tmp:
            build(tmp)
            proc = subprocess.run(['diff', '-r', '-q', str(OUT), tmp])
            if proc.returncode:
                print('site/ is out of date; run python3 tools/build-site.py')
                return 1
        print('site/ is up to date')
        return 0
    build(OUT)
    print(f'wrote {len(PAGES) + 1} pages to {OUT.relative_to(ROOT)}/')
    return 0


if __name__ == '__main__':
    sys.exit(main())
