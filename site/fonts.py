#!/usr/bin/env python3
"""Fetch the site's fonts from Google Fonts into src/assets/fonts and write src/css/fonts.css.

Run it by hand, only when FAMILIES changes, and commit what it writes: the site build itself needs no network,
and a visitor's browser asks abofles.com for the fonts, never Google.
Python 3.8+, standard library only.
"""
import hashlib
import re
import shutil
import urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent / 'src'
OUT = SRC / 'assets' / 'fonts'
FAMILIES = [
    'Bricolage+Grotesque:opsz,wght@12..96,700;12..96,800',
    'Geist:wght@400;500;600;700',
    'Geist+Mono:wght@400;500;600;700',
    'Marhey:wght@700',
    'IBM+Plex+Sans+Arabic:wght@400;500;700',
]
LETTERS = {'arabic', 'latin', 'latin-ext'}
# With a current browser's name Google answers with woff2, one file per alphabet.
AGENT = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
        return r.read()


def main():
    sheet = get('https://fonts.googleapis.com/css2?' + '&'.join('family=' + f for f in FAMILIES) + '&display=swap').decode()
    faces = [face for letters, face in re.findall(r'/\*\s*([\w-]+)\s*\*/\s*(@font-face\s*\{.*?\})', sheet, re.S) if letters in LETTERS]
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    names = {}
    for url in sorted(set(re.findall(r'url\((https://fonts\.gstatic\.com/[^)]+)\)', '\n'.join(faces)))):
        body = get(url)
        if body[:4] != b'wOF2':
            raise SystemExit(f'not a woff2 font: {url}')
        names[url] = hashlib.sha256(body).hexdigest()[:16] + '.woff2'
        (OUT / names[url]).write_bytes(body)
    css = re.sub(r'url\(([^)]+)\)', lambda m: f'url(/assets/fonts/{names[m.group(1)]})', '\n'.join(faces))
    (SRC / 'css' / 'fonts.css').write_text('/* Written by site/fonts.py. Licenses: /assets/fonts/LICENSES.txt */\n' + css + '\n')
    texts = []
    for name in sorted(f.split(':')[0].replace('+', ' ') for f in FAMILIES):
        folder = name.lower().replace(' ', '')
        texts.append(f'{name}\n{"=" * len(name)}\n\n' + get(f'https://raw.githubusercontent.com/google/fonts/main/ofl/{folder}/OFL.txt').decode().strip())
    (OUT / 'LICENSES.txt').write_text('\n\n\n'.join(texts) + '\n')
    print(f'{len(names)} fonts, {sum(p.stat().st_size for p in OUT.glob("*.woff2")) // 1024} KB')


if __name__ == '__main__':
    main()
