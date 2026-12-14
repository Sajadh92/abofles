#!/usr/bin/env python3
"""Size check for the Claude plugin directory: every file under plugins/ that git tracks (plus new untracked ones under
plugins/abofles) that is not an image or a font must be under 262,144 bytes, or the directory does not hold it.
Prints each file over the limit and exits 1; prints one ok line and exits 0 when all fit. Run: python3 tests/abofles/check_sizes.py"""
import subprocess
import sys
from pathlib import Path

LIMIT = 262_144
REPO = Path(__file__).resolve().parents[2]
SKIP = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".woff", ".woff2", ".ttf", ".otf", ".eot"}


def git_files(*args):
    out = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", *args], capture_output=True, text=True, check=True).stdout
    return [p for p in out.split("\0") if p]


def main():
    files = set(git_files("plugins")) | set(git_files("--others", "--exclude-standard", "plugins/abofles"))
    over, seen = [], 0
    for rel in sorted(files):
        p = REPO / rel
        if p.suffix.lower() in SKIP or not p.is_file():
            continue
        seen += 1
        size = p.stat().st_size
        if size >= LIMIT:
            over.append((rel, size))
    for rel, size in over:
        print(f"too big: {rel} — {size:,} B (limit {LIMIT:,} B)")
    if over:
        return 1
    print(f"ok: {seen} files under plugins/, each under {LIMIT:,} B")
    return 0


if __name__ == "__main__":
    sys.exit(main())
