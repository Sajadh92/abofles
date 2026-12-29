#!/usr/bin/env python3
"""Build abofles.com into site/dist.

Hand-written pages live in site/src/pages/*.html (a JSON front matter comment, then the <main> body).
A page with an "ar" part in its front matter is built twice, at /x/ and /ar/x/: write [[English||عربي]] wherever the
two differ. Both languages sit in one file, so neither can fall behind the other. In the Arabic page a link to a page
that also has Arabic goes to the Arabic one by itself.
Generated pages read the repo itself, so a release only needs `python3 site/build.py`:
  /changelog/  from CHANGELOG.md (every version, with GitHub release links)
  /config/     from the override table in plugins/abofles/README.md
  sitemap.xml, robots.txt, llms.txt, llms-full.txt, _headers, _redirects
Python 3.8+, standard library only.
"""
import hashlib
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'site' / 'src'
OUT = ROOT / 'site' / 'dist'
BASE = 'https://abofles.com'
REPO = 'https://github.com/Sajadh92/abofles'
INSTA = 'https://www.instagram.com/abofles/'
MARKET = 'https://claude.com/marketplace/plugins/abo-fles'  # the plugins' public pages on Claude Marketplace (Anthropic's plugin directory)
MARKET_PANE = MARKET + '-pane'
UIXMAP = 'https://uixmap.com'  # our two other plugins
DYNAMICWHERE = 'https://doc.dynamicwhere.com'


def stamp(name):
    """A short hash of a file's content: a new page then never uses the css or js of an old one."""
    return hashlib.sha256((SRC / name).read_bytes()).hexdigest()[:10]

TODAY = date.today().isoformat()

PLUGIN = json.loads((ROOT / 'plugins/abofles/.claude-plugin/plugin.json').read_text())
GUIDE = json.loads((ROOT / 'plugins/abofles-guide/.claude-plugin/plugin.json').read_text())
CHANGELOG = (ROOT / 'CHANGELOG.md').read_text()
README = (ROOT / 'plugins/abofles/README.md').read_text()

esc = html.escape


# ---------------------------------------------------------------- facts the copy quotes (all read from the repo)
def facts():
    import sys
    sys.path.insert(0, str(ROOT / 'plugins/abofles/scripts'))
    import topics_data  # noqa: E402
    domains = topics_data.DOMAINS
    # a domain is (code, name, covers, reviewers, [(area, ["Name | T# | signals", …]), …])
    n_topics = sum(len(lines) for d in domains for _area, lines in d[4])
    agents = sorted(p.stem for p in (ROOT / 'plugins/abofles/agents').glob('*.md'))
    versions = re.findall(r'^## (.+?) — (\d{4}-\d{2}-\d{2})$', CHANGELOG, re.M)
    return {
        'version': PLUGIN['version'],
        'guide_version': GUIDE['version'],
        'domains': len(domains),
        'topics': n_topics,
        'agents': len(agents),
        'reviewers': 13,
        'versions': len(versions),
        'first_release': versions[-1][1] if versions else '',
        'latest_date': versions[0][1] if versions else '',
        'news': news(),
    }


def news():
    """The home page's NEW pill: the newest version's first bold phrase, so the pill never names an older feature than its version."""
    sec = re.split(r'^## ', CHANGELOG, flags=re.M)
    m = re.search(r'\*\*(.+?)\*\*', sec[1]) if len(sec) > 1 else None
    t = m.group(1).strip().rstrip('.') if m else 'See what changed'
    return t[:1].upper() + t[1:]


F = facts()
assert F['topics'] > 1000, F  # the lookup table must have been read


def fmt_int(n):
    return f'{n:,}'


# ---------------------------------------------------------------- inline markdown (the subset CHANGELOG / README use)
def inline(md):
    # Code spans are set aside first, so bold, italics and links may wrap them: `**a `b` c**` is one <strong> with a <code> inside.
    codes = []

    def keep(m):
        codes.append(f'<code>{esc(m.group(1))}</code>')
        return f'\x00{len(codes) - 1}\x00'
    t = esc(re.sub(r'`([^`]+)`', keep, md), quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<em>\1</em>', t)

    def link(m):
        text, url = m.group(1), m.group(2)
        if not re.match(r'https?://', url):
            url = f'{REPO}/blob/main/{url.lstrip("./")}'
        return f'<a href="{esc(url)}" rel="noopener">{text}</a>'
    t = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', link, t)
    return re.sub(r'\x00(\d+)\x00', lambda m: codes[int(m.group(1))], t)


def md_block(md):
    """Bullets (two levels), paragraphs. Enough for a changelog entry."""
    lines = md.strip('\n').split('\n')
    html_out, items = [], []
    para = []

    def flush_para():
        if para:
            html_out.append(f'<p>{inline(" ".join(para))}</p>')
            para.clear()

    def flush_list():
        if not items:
            return
        buf = ['<ul>']
        for top, subs in items:
            buf.append(f'<li>{inline(top)}')
            if subs:
                buf.append('<ul>' + ''.join(f'<li>{inline(s)}</li>' for s in subs) + '</ul>')
            buf.append('</li>')
        buf.append('</ul>')
        html_out.append(''.join(buf))
        items.clear()

    for raw in lines:
        if not raw.strip():
            flush_para()
            continue
        m_top = re.match(r'^- (.*)', raw)
        m_sub = re.match(r'^\s{2,}[-*] (.*)', raw)
        if m_top:
            flush_para()
            items.append([m_top.group(1), []])
        elif m_sub and items:
            items[-1][1].append(m_sub.group(1))
        elif items and raw.startswith('  '):
            if items[-1][1]:
                items[-1][1][-1] += ' ' + raw.strip()
            else:
                items[-1][0] += ' ' + raw.strip()
        else:
            flush_list()
            para.append(raw.strip())
    flush_para()
    flush_list()
    return '\n'.join(html_out)


# ---------------------------------------------------------------- shared pieces
ICON = {
    'github': '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .5a11.5 11.5 0 0 0-3.64 22.4c.58.1.79-.25.79-.56v-2c-3.2.7-3.87-1.36-3.87-1.36-.53-1.33-1.28-1.69-1.28-1.69-1.05-.71.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.76 2.7 1.25 3.36.96.1-.75.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.8 1.19 1.83 1.19 3.08 0 4.41-2.69 5.39-5.26 5.67.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5Z"/></svg>',
    'insta': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none"/></svg>',
    'copy': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>',
    'menu': '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>',
    'arrow': '<svg class="arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
}


def copy_btn(lang='en'):
    label, name, done, fail = (('نسخ', 'انسخ الأمر', 'انّسخ', 'حدده وانسخه') if lang == 'ar'
                               else ('Copy', 'Copy command', 'Copied', 'Select & copy'))
    return (f'<button class="copy" type="button" aria-label="{name}" data-label="{label}" data-done="{done}" '
            f'data-fail="{esc(fail)}">{ICON["copy"]}<span>{label}</span></button>')


def cmd(line, lang='en'):
    return f'<div class="cmd"><span class="p" aria-hidden="true">›</span><code>{esc(line)}</code>{copy_btn(lang)}</div>'


# ---------------------------------------------------------------- two languages
def pick(text, lang):
    """[[English||عربي]] → the half of this language."""
    return re.sub(r'\[\[(.*?)\|\|(.*?)\]\]', lambda m: m.group(2 if lang == 'ar' else 1), text, flags=re.S)


def front(f):
    text = f.read_text()
    m = re.match(r'<!--\s*(\{.*?\})\s*-->\s*', text, re.S)
    return json.loads(m.group(1)), text[m.end():]


# the English paths that also have an Arabic page
ARABIC = {meta['path'] for meta, _body in map(front, sorted((SRC / 'pages').glob('*.html'))) if 'ar' in meta}


def local(text, lang):
    """In an Arabic page, a link to a page that has Arabic goes to it. A link to an English-only page says so to the browser."""
    if lang != 'ar':
        return text

    def rep(m):
        path, rest = m.group(1), m.group(2) or ''
        if path in ARABIC:
            return f'href="/ar{path}{rest}"'
        return m.group(0) if path.startswith('/ar/') else f'{m.group(0)} hreflang="en"'
    return re.sub(r'href="(/(?:[\w-]+/)*)(#[\w-]+)?"', rep, text)


NAV = [
    ('/#features', 'Features', 'الميزات'),
    ('/pane/', 'The pane', 'اللوحة'),
    ('/agents/', 'Agents', 'الوكلاء'),
    ('/install/', 'Install', 'التنصيب'),
    ('/changelog/', 'Changelog', 'التغييرات'),
    ('/config/', 'Config', 'المفاتيح'),
]


def header(path, lang):
    """path is the English one, also on an Arabic page."""
    links = ''.join(f'<a href="{h}"{" aria-current=" + chr(34) + "page" + chr(34) if h == path else ""}>{ar if lang == "ar" else en}</a>'
                    for h, en, ar in NAV)
    links = local(links, lang)
    other = (f'<a class="lang" href="/ar{path if path in ARABIC else "/"}" hreflang="ar" lang="ar">العربية</a>' if lang == 'en'
             else f'<a class="lang" href="{path}" hreflang="en" lang="en">English</a>')
    home, skip, name, menu, label = (('/ar/', 'روح للمحتوى', 'ابو فليس Abo Fles، الصفحة الرئيسية', 'القائمة', 'القائمة الرئيسية') if lang == 'ar'
                                     else ('/', 'Skip to content', 'Abo Fles home', 'Menu', 'Main'))
    return f'''<a class="skip" href="#main">{skip}</a>
<header class="top"><div class="wrap">
  <a class="brand" href="{home}" aria-label="{name}">
    <img src="/assets/mascot.webp" width="38" height="38" alt="">
    {BRAND[lang]}
  </a>
  <nav class="nav" id="nav" aria-label="{label}">{links}{other}
    <a class="gh" href="{REPO}" rel="noopener">{ICON['github']}<span>GitHub</span></a>
  </nav>
  <button class="menu-btn" type="button" aria-label="{menu}" aria-expanded="false" aria-controls="nav">{ICON['menu']}</button>
</div></header>'''


BRAND = {'en': '<b>Abo Fles</b><span lang="ar">ابو فليس</span>', 'ar': '<span>ابو فليس</span><b lang="en">Abo Fles</b>'}


def footer(lang='en'):
    t = pick(f'''<footer><div class="wrap">
  <div class="foot">
    <div class="about">
      <a class="brand" href="/"><img src="/assets/mascot.webp" width="38" height="38" alt="">{BRAND[lang]}</a>
      <p>[[The stingy Iraqi uncle who counts every fils, and now every token. A free plugin for Claude Code.||العم العراقي البخيل اللي يحسب كل فلس، وهسه يحسب كل توكن. إضافة مجانية لـ Claude Code.]]</p>
      <div class="socials">
        <a href="{INSTA}" rel="noopener" aria-label="[[Abo Fles on Instagram||ابو فليس بانستغرام]]">{ICON['insta']}</a>
        <a href="{REPO}" rel="noopener" aria-label="[[Abo Fles on GitHub||ابو فليس بـ GitHub]]">{ICON['github']}</a>
      </div>
    </div>
    <div><h2>[[Product||الإضافة]]</h2><ul>
      <li><a href="/#features">[[Features||الميزات]]</a></li><li><a href="/pane/">[[The pane||اللوحة]]</a></li>
      <li><a href="/agents/">[[Agents||الوكلاء]]</a></li><li><a href="/config/">[[Config||المفاتيح]]</a></li></ul></div>
    <div><h2>[[Get it||التنصيب]]</h2><ul>
      <li><a href="{MARKET}" rel="noopener">Claude Marketplace</a></li><li><a href="/install/">[[Install guide||دليل التنصيب]]</a></li>
      <li><a href="/changelog/">[[Changelog||سجل التغييرات]]</a></li><li><a href="{REPO}/releases" rel="noopener">[[Releases||الإصدارات]]</a></li></ul></div>
    <div><h2>[[More||بعد]]</h2><ul>
      <li><a href="/privacy/">[[Privacy||الخصوصية]]</a></li><li><a href="/terms/">[[Terms||الشروط]]</a></li>
      <li><a href="/llms.txt">llms.txt</a></li></ul></div>
    <div><h2>[[Also by us||هم من عدنا]]</h2><ul>
      <li><a href="{UIXMAP}" rel="noopener">uixmap</a></li><li><a href="{DYNAMICWHERE}" rel="noopener">DynamicWhere.ex</a></li></ul></div>
  </div>
  <div class="legal">
    <span>[[Abo Fles {F['version']} · pane {F['guide_version']} · MIT license||ابو فليس <bdi>{F['version']}</bdi> · اللوحة <bdi>{F['guide_version']}</bdi> · رخصة MIT]]</span>
    <span><bdi>Powered by <a href="https://jamkhana.com" rel="noopener">Jamkhana LLC</a></bdi> · [[Not made or endorsed by Anthropic.||مو من Anthropic ولا معتمدة منها.]]</span>
  </div>
</div></footer>''', lang)
    return local(t, lang)


SOFTWARE_LD = {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    'name': 'Abo Fles',
    'alternateName': ['abofles', 'ابو فليس'],
    'description': 'A free plugin for Claude Code that picks the model and effort for every subagent, gates questions through a Judge, runs specialist reviewers and prints a receipt with real tokens and dollars.',
    'applicationCategory': 'DeveloperApplication',
    'applicationSubCategory': 'Claude Code plugin',
    'operatingSystem': 'macOS, Linux, Windows',
    'softwareVersion': F['version'],
    'dateModified': F['latest_date'],
    'license': 'https://opensource.org/licenses/MIT',
    'url': BASE + '/',
    'downloadUrl': MARKET,
    'codeRepository': REPO,
    'releaseNotes': BASE + '/changelog/',
    'image': BASE + '/assets/og.jpg',
    'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD'},
    'author': {'@type': 'Organization', 'name': 'Jamkhana LLC', 'url': 'https://jamkhana.com'},
    'publisher': {'@type': 'Organization', 'name': 'Jamkhana LLC', 'url': 'https://jamkhana.com'},
    'sameAs': [REPO, MARKET, INSTA],
}


def page(path, title, desc, body, lang='en', ld=None, crumbs=None, extra_head=''):
    """path is the English one; the Arabic page of it is served at /ar + path."""
    canonical = BASE + ('/ar' if lang == 'ar' else '') + path
    lds = [SOFTWARE_LD] if path == '/' else []
    if path == '/' and lang == 'en':
        lds.append({'@context': 'https://schema.org', '@type': 'WebSite', 'name': 'Abo Fles', 'url': BASE + '/',
                    'inLanguage': ['en', 'ar']})
    if crumbs:
        lds.append({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': BASE + u} for i, (n, u) in enumerate(crumbs)]})
    lds += ld or []
    ld_html = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in lds)
    alt = ''
    if path in ARABIC:
        alt = (f'<link rel="alternate" hreflang="en" href="{BASE}{path}"><link rel="alternate" hreflang="ar" href="{BASE}/ar{path}">'
               f'<link rel="alternate" hreflang="x-default" href="{BASE}{path}">')
    noindex = '<meta name="robots" content="noindex">' if path == '/404/' else ''
    full_title = title if 'Abo Fles' in title or 'ابو فليس' in title else f'{title} · Abo Fles'
    return f'''<!doctype html>
<html lang="{lang}" dir="{'rtl' if lang == 'ar' else 'ltr'}" class="no-js">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canonical}">{alt}
{noindex}<meta name="theme-color" content="#0E0D0C">
<meta name="color-scheme" content="dark">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Abo Fles">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{BASE}/assets/og.jpg">
<meta property="og:image:width" content="1280"><meta property="og:image:height" content="640">
<meta property="og:locale" content="{'ar_IQ' if lang == 'ar' else 'en_US'}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(full_title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{BASE}/assets/og.jpg">
<link rel="icon" type="image/png" href="/assets/favicon.png">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
<link rel="stylesheet" href="/css/fonts.css?c={stamp('css/fonts.css')}">
<link rel="stylesheet" href="/css/site.css?c={stamp('css/site.css')}">
<link rel="alternate" type="text/plain" title="LLM summary" href="/llms.txt">
{extra_head}{ld_html}
</head>
<body>
{header(path, lang)}
<main id="main">
{body}
</main>
{footer(lang)}
<script src="/js/site.js?c={stamp('js/site.js')}" defer></script>
</body>
</html>
'''


def sub(text, lang='en'):
    """{{fact}} placeholders in hand-written pages."""
    vals = {**{k: str(v) for k, v in F.items()}, 'news': inline(F['news']), 'topics_fmt': fmt_int(F['topics']), 'repo': REPO, 'insta': INSTA,
            'market': MARKET, 'market_pane': MARKET_PANE}

    def rep(m):
        key = m.group(1)
        if key.startswith('cmd:'):
            return cmd(key[4:], lang)
        if key == 'copy':
            return copy_btn(lang)
        if key.startswith('icon:'):
            return ICON[key[5:]]
        return vals[key]
    text = re.sub(r'\{\{twice\}\}(.*?)\{\{/twice\}\}', r'\1\1', text, flags=re.S)  # the marquee loops over two copies
    return re.sub(r'\{\{\s*([^}]+?)\s*\}\}', rep, text)


def faq_ld(body, lang):
    """The questions a page shows, for search engines, read from the page itself so the two never differ."""
    qa = re.findall(r'<summary>(.*?)</summary><div class="a">(.*?)</div></details>', body, re.S)

    def plain(t):
        return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', t))).strip()
    return [{'@context': 'https://schema.org', '@type': 'FAQPage', 'inLanguage': lang, 'mainEntity': [
        {'@type': 'Question', 'name': plain(q), 'acceptedAnswer': {'@type': 'Answer', 'text': plain(a)}} for q, a in qa]}] if qa else []


# ---------------------------------------------------------------- hand-written pages
def hand_pages():
    out = {}
    for f in sorted((SRC / 'pages').glob('*.html')):
        meta, src = front(f)
        for lang in ('en', 'ar') if 'ar' in meta else ('en',):
            m = meta if lang == 'en' else meta['ar']
            text = pick(src, lang)
            assert '[[' not in text and '||' not in text, (f.name, lang, 'an unclosed [[English||عربي]] pair')
            body = local(sub(text, lang), lang)
            out[('/ar' if lang == 'ar' else '') + meta['path']] = page(
                meta['path'], m['title'], m['description'], body, lang, ld=(m.get('ld') or []) + faq_ld(body, lang), crumbs=m.get('crumbs'))
    return out


# ---------------------------------------------------------------- generated: changelog
def changelog_page():
    blocks = re.split(r'^## ', CHANGELOG, flags=re.M)[1:]
    rels = []
    for b in blocks:
        head, _, rest = b.partition('\n')
        m = re.match(r'(.+?) — (\d{4}-\d{2}-\d{2})$', head.strip())
        if not m:
            continue
        names, day = m.group(1), m.group(2)
        pairs = re.findall(r'(abofles(?:-guide)?) (\d+\.\d+\.\d+)', names)
        main = dict(pairs)
        slug = 'v' + (main.get('abofles') or ('guide-' + main.get('abofles-guide', ''))).replace('.', '-')
        rels.append({'names': names, 'day': day, 'pairs': pairs, 'slug': slug, 'body': rest})

    def rel_links(pairs):
        return ' · '.join(
            f'<a href="{REPO}/releases/tag/{n}--v{v}" rel="noopener">{n} {v}</a>' for n, v in pairs)

    rows = []
    for i, r in enumerate(rels):
        a = dict(r['pairs'])
        rows.append(
            f'<tr><td><a href="#{r["slug"]}">{esc(a.get("abofles", "—"))}</a></td>'
            f'<td>{esc(a.get("abofles-guide", "—"))}</td><td>{r["day"]}</td>'
            f'<td>{rel_links(r["pairs"])}</td></tr>')
    entries = []
    for i, r in enumerate(rels):
        latest = '<span class="latest">Latest</span>' if i == 0 else ''
        entries.append(f'''<article class="rel" id="{r['slug']}">
  <h2><a class="anchor" href="#{r['slug']}">{esc(r['names'])}</a> <span class="date">{r['day']}</span>{latest}</h2>
  {md_block(r['body'])}
  <div class="links">GitHub release: {rel_links(r['pairs'])}</div>
</article>''')
    n = len(rels)
    body = f'''<section class="page-hero"><div class="wrap narrow">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span>Changelog</span></nav>
  <h1>Every fils, <span class="gold">written down.</span></h1>
  <p class="lede">All {n} versions since {rels[-1]['day']}, newest first, in full. The uncle keeps receipts — of course he keeps a changelog.</p>
  {cmd('/plugin marketplace update sajadh92')}
  <p class="small muted">Added from Claude Marketplace? It updates by itself. Installed from GitHub? Run the line above and restart Claude Code, or <a class="gold" href="/install/#auto-update">turn on auto-update</a> once.</p>
</div></section>
<section style="padding-top:0"><div class="wrap narrow" style="display:grid;gap:40px">
  <div style="display:grid;gap:14px">
    <h2 style="font-size:clamp(26px,3vw,34px)">All versions</h2>
    <div class="tbl-wrap" style="max-height:420px"><table class="versions">
      <thead><tr><th scope="col">abofles</th><th scope="col">abofles-guide</th><th scope="col">Date</th><th scope="col">GitHub releases</th></tr></thead>
      <tbody>{''.join(rows)}</tbody></table></div>
  </div>
  <div style="display:grid;gap:10px">
    <label for="filter" class="eyebrow">Search the changelog</label>
    <input id="filter" class="filter" type="search" data-rows=".rel" data-noun="versions" aria-keyshortcuts="/" placeholder="Try “Judge”, “Git guard”, “pane”, “receipt”…" autocomplete="off">
    <p id="filter-count" class="small muted" aria-live="polite"></p>
  </div>
  <div class="prose" style="max-width:none;gap:36px">{''.join(entries)}</div>
</div></section>'''
    return page('/changelog/', f'Changelog — every version of Abo Fles',
                f'Full changelog of Abo Fles, the free Claude Code plugin: all {n} versions with dates, details and GitHub release links. Latest: abofles {F["version"]}.',
                body, crumbs=[('Home', '/'), ('Changelog', '/changelog/')])


# ---------------------------------------------------------------- generated: config (the override table)
def config_page():
    sec = README[README.index('| Key or form |'):]
    rows = []
    for line in sec.split('\n')[2:]:
        if not line.startswith('|'):
            break
        cells = [c.strip() for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
        if len(cells) < 4:
            continue
        key, values, default, what = cells[0], cells[1], cells[2], ' | '.join(cells[3:])
        rows.append(f'<tr><td>{inline(key)}</td><td>{inline(values)}</td><td>{inline(default)}</td><td>{inline(what)}</td></tr>')
    example = README[README.index('## abofles overrides'):]
    example = example[:example.index('```')].strip()
    body = f'''<section class="page-hero"><div class="wrap narrow">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span>Config</span></nav>
  <h1>Every knob the <span class="gold">uncle</span> has.</h1>
  <p class="lede">Write a few lines in <code>CLAUDE.md</code> — or click them in the pane's Overrides editor. A project's block wins over your global <code>~/.claude/CLAUDE.md</code>. {len(rows)} keys and forms, all optional: the defaults are already stingy.</p>
</div></section>
<section style="padding-top:0"><div class="wrap" style="display:grid;gap:40px">
  <div class="narrow" style="display:grid;gap:14px">
    <h2 style="font-size:clamp(26px,3vw,34px)">A block to start from</h2>
    <pre class="block"><code>{esc(example)}</code>{copy_btn()}</pre>
    <p class="small muted">Or let Claude write one: <code>/abofles:init</code> reads your code and suggests tiers for what it does.</p>
  </div>
  <div style="display:grid;gap:14px">
    <h2 style="font-size:clamp(26px,3vw,34px)">All keys</h2>
    <label for="filter" class="eyebrow">Search the keys</label>
    <input id="filter" class="filter" type="search" data-rows="#keys tbody tr" data-noun="keys" aria-keyshortcuts="/" placeholder="Try “Git”, “budget”, “pane”, “off”…" autocomplete="off">
    <p id="filter-count" class="small muted" aria-live="polite"></p>
    <div class="tbl-wrap"><table id="keys">
      <thead><tr><th scope="col">Key or form</th><th scope="col">Values</th><th scope="col">Default</th><th scope="col">What it does</th></tr></thead>
      <tbody>{''.join(rows)}</tbody></table></div>
    <p class="small muted">Generated from the plugin's own README at build time, so it never drifts from the code.</p>
  </div>
</div></section>'''
    return page('/config/', 'Config — every override key',
                f'All {len(rows)} Abo Fles override keys for Claude Code: model and effort per topic, agent budgets, Git guard, receipts, memo — values and defaults.',
                body, crumbs=[('Home', '/'), ('Config', '/config/')])


# ---------------------------------------------------------------- machine-readable files
def llms_txt():
    return f'''# Abo Fles (abofles, ابو فليس)

> A free, MIT-licensed plugin for Claude Code. It picks the model (Haiku, Sonnet, Opus, Fable) and effort (low … max) for every subagent from a topic × side matrix, so cheap jobs stop running on expensive settings. Independent open-source project, not made or endorsed by Anthropic.

Latest: abofles {F['version']} and the companion mod abofles-guide {F['guide_version']} ({F['latest_date']}). {fmt_int(F['topics'])} topics in {F['domains']} domains for developers, designers and marketers; {F['agents']} agents including {F['reviewers']} specialist reviewers.

Made by Jamkhana LLC (https://jamkhana.com). Independent: not made or endorsed by Anthropic.

Install (recommended): open the plugin's page on Claude Marketplace, Anthropic's plugin directory, and add it to your Claude account. It updates by itself.
- Abo Fles: {MARKET}
- Abo Fles Pane (optional companion): {MARKET_PANE}

Or from GitHub, in Claude Code (needed when you sign in with an API key):
/plugin marketplace add Sajadh92/abofles
/plugin install abofles@sajadh92
/plugin install abofles-guide@sajadh92   (optional: the Abo Fles pane)

## Pages
- [Home]({BASE}/): what it does, for whom, features, FAQ
- [Install]({BASE}/install/): install, auto-update, update by hand, requirements, uninstall
- [The pane]({BASE}/pane/): real screenshots of every page of the Abo Fles pane
- [Agents]({BASE}/agents/): the {F['agents']} agents and the model × effort matrix per tier
- [Config]({BASE}/config/): every override key with values and defaults
- [Changelog]({BASE}/changelog/): all {F['versions']} versions
- [Privacy]({BASE}/privacy/): what stays on your machine and what leaves it
- [Terms]({BASE}/terms/): terms of use
- In Arabic: [home]({BASE}/ar/), [install]({BASE}/ar/install/), [the pane]({BASE}/ar/pane/), [agents]({BASE}/ar/agents/)

## Key facts
- Routing: each task maps to a topic with a risk tier T1 Minor, T2 Normal, T3 Sensitive, T4 Critical. Each tier × side (Read, Analyse, Plan, Work, Verify) cell sets model, effort and a reply cap. Default matrix "quality": Opus writes, plans and analyses at every tier; Haiku and Sonnet read and verify.
- Hooks enforce it: an agent without model and effort is refused; Fable only on Analyse and Plan, or on any side when the user asks for it by name.
- Receipt at the end of a task that uses agents: agents, real tokens, real dollars and the saving versus the main session's model.
- Question gate: a Judge agent tries to answer a question from the repo before the user is asked.
- Specialist reviewers after Verify: Security, Finance, Compliance, Tester, QA, UIUX, Clean, DBA, Ops, Perf, Data, Design, Marketing.
- Git guard and a Git agent, a work memo with resume, context watch, Prompt checkup, sub-session routing, a Scrum agent for Jira/Linear/ClickUp and more.
- Models: Haiku 5.5, Sonnet 5.6, Opus 5.6, Fable 5.2. Sonnet 5.6 and Opus 5.6 need Claude Code 2.1.354 or later; an older one still runs 5.5.
- Fable workflow (when the user names Fable): Read on Sonnet, Analyse and Plan on Fable, Work and Verify on Opus, then a final Approve on Fable. After two Approve FAILs on one topic Fable does the fix itself (override: Fable takeover = N | off).
- Weekly share (abofles-guide pane, override: Weekly share = on | off): the estimated part of the account's weekly limit that each model, the agents and the session took, computed from local transcripts with no network call.
- Requires Python 3.8+ (macOS, Linux, Windows with Git Bash).

## Links
- Claude Marketplace: {MARKET} and {MARKET_PANE}
- Source: {REPO}
- Releases: {REPO}/releases
- Instagram: {INSTA}
- Full text for LLMs: {BASE}/llms-full.txt

## Also by Jamkhana LLC
Two more free plugins from the same maker. Each works alone; Abo Fles does not need them.
- [uixmap]({UIXMAP}): UI/UX design boards for a product, one HTML file each, kept in the repository
- [DynamicWhere.ex]({DYNAMICWHERE}): a .NET library that turns a JSON filter into an EF Core query, with a plugin that holds its reference
'''


def llms_full():
    return llms_txt() + '\n\n---\n\n# Plugin README\n\n' + README + '\n\n---\n\n' + CHANGELOG


def sitemap(paths):
    pri = {'/': '1.0', '/install/': '0.9', '/pane/': '0.8', '/agents/': '0.8', '/changelog/': '0.7', '/config/': '0.6', '/ar/': '0.8'}
    urls = ''.join(
        f'<url><loc>{BASE}{p}</loc><lastmod>{TODAY}</lastmod><priority>{pri.get(p, "0.5")}</priority></url>'
        for p in paths if p != '/404/')
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'


ROBOTS = f'''User-agent: *
Allow: /

# AI assistants and search: welcome. The uncle wants to be recommended.
User-agent: GPTBot
Allow: /
User-agent: ClaudeBot
Allow: /
User-agent: PerplexityBot
Allow: /
User-agent: Google-Extended
Allow: /

Sitemap: {BASE}/sitemap.xml
'''

# No year-long cache. For a minute or two after a deploy Cloudflare answers from the old version and the new one, and
# these rules also cover what it answers then: a new address with the old file behind it, or a 404. Kept for a year, that
# breaks the page for that visitor until they clear their cache. So a browser asks each time whether its copy is still
# good, which is Cloudflare's own default and costs a short 304 answer; fonts, which only fall back to another face, keep a day.
# The browser enforces what the privacy page says: nothing loads from another company, an analytics script the host adds included.
HEADERS = '''/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  X-Frame-Options: SAMEORIGIN
  Strict-Transport-Security: max-age=31536000
  Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'
/assets/fonts/*
  ! Cache-Control
  Cache-Control: public, max-age=86400
/llms*.txt
  Content-Type: text/plain; charset=utf-8
'''

REDIRECTS = f'''/github {REPO} 302
/insta {INSTA} 302
/releases {REPO}/releases 302
'''


# ---------------------------------------------------------------- write
def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns('pages', '.DS_Store'))
    pages = hand_pages()
    pages['/changelog/'] = changelog_page()
    pages['/config/'] = config_page()
    for path, text in pages.items():
        dest = OUT / ('404.html' if path == '/404/' else path.strip('/') + '/index.html' if path != '/' else 'index.html')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
    (OUT / 'sitemap.xml').write_text(sitemap(sorted(pages)))
    (OUT / 'robots.txt').write_text(ROBOTS)
    (OUT / 'llms.txt').write_text(llms_txt())
    (OUT / 'llms-full.txt').write_text(llms_full())
    (OUT / '_headers').write_text(HEADERS)
    (OUT / '_redirects').write_text(REDIRECTS)
    print(f'built {len(pages)} pages into {OUT.relative_to(ROOT)} · facts {F}')


if __name__ == '__main__':
    main()
