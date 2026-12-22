#!/usr/bin/env python3
"""abofles week — what this computer spent in the current weekly window, for the pane's weekly share.

  week.py --resets <ISO time of the weekly reset> [--session <sid>] [--json]

The window is the 7 days before --resets. Reads the transcripts under <Claude folder>/projects written since then: each message once (its last
usage line wins), at its own model's price. A file in <sid>/ (subagents) is the session's agents, <sid>.jsonl its main. Prints one JSON line:
{"v":1,"start":ISO,"usd":all sessions,"unpriced_tokens":n,"session":{"main":usd,"agents":usd,"by_model":{"Opus 5.6":agents' usd}}}.
A cache in ~/.abofles/week makes the next run read only what the files grew by. No network. A bad --resets: exit 2.
"""
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
from abofles_hook import LONG_PROMPT_FACTOR, LONG_PROMPT_TOKENS, PRICE_USD, USAGE_KEYS, LockBusy
from abofles_hook import atomic_write, entry_ts, label, lock_file, price_of, private_dir, unlock_file, usage_vals, usd

USAGE = "usage: week.py --resets <ISO time of the weekly reset> [--session <sid>] [--json]"
CACHE = Path.home() / ".abofles" / "week" / "cache.json"
PRICES = hashlib.sha1(repr((sorted(PRICE_USD.items()), sorted(LONG_PROMPT_FACTOR.items()), LONG_PROMPT_TOKENS)).encode()).hexdigest()[:12]


def projects_dir():
    """The Claude folder's projects: ABOFLES_CLAUDE_HOME (the hooks' own setting), else Claude Code's CLAUDE_CONFIG_DIR, else ~/.claude."""
    return Path(os.environ.get("ABOFLES_CLAUDE_HOME") or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def parse_reset(v):
    """The reset as a UTC datetime on a whole minute (the usage call's seconds jitter, and a new start drops the cache). No zone = UTC. Raises ValueError."""
    m = re.fullmatch(r"(\d{4}-\d\d-\d\d[T ]\d\d:\d\d)(:\d\d)?(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?", (v or "").strip(), re.I)
    if not m:
        raise ValueError(v)
    z = (m.group(3) or "Z").upper()
    z = "+00:00" if z == "Z" else z if ":" in z else f"{z[:3]}:{z[3:]}"
    t = datetime.fromisoformat(f"{m.group(1)}{m.group(2) or ':00'}{z}").astimezone(timezone.utc) + timedelta(seconds=30)
    return t.replace(second=0, microsecond=0)


def read_cache(head):
    """{path: {size, offset, first: its first timestamp, born: when the file was made, msgs: {message id: [model, usd, unpriced tokens, sent here]}}} of the cache written for the same window, prices and folder, else {}
    (another week, a new price list, a damaged file: everything is read again)."""
    try:
        c = json.loads(CACHE.read_text(encoding="utf-8"))
        if c["head"] != head:
            return {}
        for f in c["files"].values():
            if not (type(f["size"]) is int and type(f["offset"]) is int and 0 <= f["offset"] <= f["size"]
                    and (f["first"] is None or math.isfinite(f["first"])) and math.isfinite(f["born"])
                    and all(isinstance(m, str) and math.isfinite(cost) and cost >= 0 and type(tok) is int and tok >= 0 and here in (0, 1)
                            for m, cost, tok, here in f["msgs"].values())):
                return {}
        return c["files"]
    except Exception:
        return {}


def session_of(k):
    """(session id, whether it is an agent's file) of a path under projects: <project>/<sid>.jsonl, or <project>/<sid>/subagents/…/agent-<id>.jsonl."""
    parts = k.split("/")
    return (parts[1], True) if len(parts) > 2 else (parts[-1][:-len(".jsonl")], False)


def read_file(path, sid, old, start, end):
    """The file's cache entry after reading on from the old one's offset (a file now shorter: from 0). A last line still being written waits."""
    size = os.path.getsize(path)
    if not old or size < old["size"]:
        old = {"size": 0, "offset": 0, "first": None, "msgs": {}}
    pos, first, msgs = old["offset"], old["first"], dict(old["msgs"])
    with open(path, "rb") as fh:
        fh.seek(pos)
        for raw in fh:
            if not raw.endswith(b"\n"):
                break
            pos += len(raw)
            if first is None and b'"timestamp"' in raw:
                try:
                    first = entry_ts(json.loads(raw))
                except Exception:
                    pass
            if b'"usage"' not in raw or b'"assistant"' not in raw:
                continue
            try:
                r = json.loads(raw)
                m = r.get("message") or {}
                u, ts, model = m.get("usage"), entry_ts(r), m.get("model")
                if r.get("type") != "assistant" or not u or not model or model == "<synthetic>" or ts is None or not start <= ts < end:
                    continue
                vals, big = usage_vals(u)
            except Exception:
                continue
            tokens = 0 if price_of(model) else sum(vals[k] for k in USAGE_KEYS)
            msgs[str(m.get("id") or f"{path}@{pos}")] = [model, round(usd(model, dict(vals, long=vals) if big else vals), 8), tokens, int(r.get("sessionId") == sid)]
    return {"size": max(size, pos), "offset": pos, "first": first, "msgs": msgs}


def born(p):
    """When the file was made, where the system says so (macOS, Windows); else 0.0: every file then ties here and the path decides."""
    try:
        s = os.stat(p)
        return float(getattr(s, "st_birthtime", s.st_ctime if os.name == "nt" else 0.0))
    except OSError:
        return 0.0


def scan(root, files, start, end):
    """The cache's `files` brought up to date, and whether anything changed. A file that is gone keeps its messages: they were spent."""
    found = []
    for d, _, names in os.walk(root):
        for n in names:
            if n.endswith(".jsonl"):
                p = os.path.join(d, n)
                try:
                    s = os.stat(p)
                except OSError:
                    continue
                if s.st_mtime >= start:
                    found.append((p, s.st_size))
    files, changed = dict(files), False
    for p, size in found:
        k = os.path.relpath(p, root).replace(os.sep, "/")
        if k in files and files[k]["size"] == size:
            continue
        try:
            files[k] = dict(read_file(p, session_of(k)[0], files.get(k), start, end), born=born(p))
            changed = True
        except OSError:
            continue
    return files, changed


def report(files, sid):
    """The sums, each message once. A fork copies its history, old stamps and all: a copied message goes to the file whose own session id its line
    carries, else to the file that started first, else to the one made first (whichever was written last)."""
    total, unpriced, main, by_model, owner = 0.0, 0, 0.0, {}, {}
    for k, f in files.items():
        age = (math.inf if f["first"] is None else f["first"], f["born"], k)
        for mid, m in f["msgs"].items():
            rank = (not m[3], age)
            if mid not in owner or rank < owner[mid][0]:
                owner[mid] = (rank, k, m)
    for _, k, (model, cost, tokens, _) in owner.values():
        total += cost
        unpriced += tokens
        s, agents = session_of(k)
        if not sid or s != sid:
            continue
        if not agents:
            main += cost
        elif not tokens:
            by_model[label(model)] = by_model.get(label(model), 0.0) + cost
    return {"usd": round(total, 4), "unpriced_tokens": unpriced,
            "session": {"main": round(main, 4), "agents": round(sum(by_model.values()), 4), "by_model": {m: round(c, 4) for m, c in sorted(by_model.items())}}}


def week(resets, sid):
    start, root = resets - timedelta(days=7), projects_dir()
    head = {"v": 3, "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "prices": PRICES, "root": str(root)}
    lock = None
    try:  # one session reads at a time, the others then find its cache; a lock that cannot be had only costs a second read
        private_dir(CACHE.parent)
        lock = open(CACHE.with_name("lock"), "a+b")
        lock_file(lock, 5)
    except (OSError, LockBusy):
        pass
    try:
        files, changed = scan(str(root), read_cache(head), start.timestamp(), resets.timestamp())
        if changed:
            try:
                atomic_write(CACHE, json.dumps({"head": head, "files": files}, separators=(",", ":")))  # whole or not at all: any writer's file is valid
            except OSError:
                pass
    finally:
        if lock:
            try:
                unlock_file(lock)
            except OSError:
                pass
            lock.close()
    return {"v": 1, "start": head["start"], **report(files, sid)}


def main():
    args, opts = sys.argv[1:], {}
    while args:
        a = args.pop(0)
        if a == "--json":
            continue
        if a not in ("--resets", "--session") or not args:
            print(USAGE, file=sys.stderr)
            sys.exit(2)
        opts[a] = args.pop(0)
    try:
        resets = parse_reset(opts.get("--resets"))
        resets - timedelta(days=7)
    except (ValueError, OverflowError):
        print(f"week.py: --resets '{opts.get('--resets', '')}' is not an ISO time (e.g. 2026-12-26T14:00:00Z)", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(week(resets, opts.get("--session", "")), ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
