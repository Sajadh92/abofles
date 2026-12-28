#!/usr/bin/env python3
"""Abo Fles hooks for the Agent tool.

    abofles_hook.py pre   -- PreToolUse:   block an agent with no model/effort
    abofles_hook.py post  -- PostToolUse:  log the agent; check the reply (sync) or log `pending` (async)
    abofles_hook.py stop  -- SubagentStop: fill the pending async entry from last_assistant_message (ledger only, prints nothing)
    abofles_hook.py guard   -- PreToolUse(Read|Grep|Glob): orchestrator guard — too many direct reads in a row
    abofles_hook.py start   -- SessionStart: write the session marker the guard gates on
    abofles_hook.py notice  -- UserPromptSubmit, Stop: with the first message the user sends in a session (or at the end of its turn), one line for the user while the Abo Fles pane is not installed or is turned off: a `systemMessage` in the terminal, context for Claude's first reply to end with in the desktop app (`Pane notice by`)
    abofles_hook.py receipt -- Stop: refuse the stop once when the turn started agents and no receipt was printed
    abofles_hook.py prompt   -- UserPromptSubmit: effort note; resume block after a break (`Break = N` minutes; none with `Resume = off | none | 0`; with `Resume place = pane` it goes to Claude as hidden context, not to print)
    abofles_hook.py decision -- PostToolUse(AskUserQuestion): log the question + answer to the memo; parse the agent-gate answer
    abofles_hook.py qgate    -- PreToolUse(AskUserQuestion): deny a question no Judge/Explainer has seen (a re-ask of the same round passes)
    abofles_hook.py sendmsg  -- PostToolUse(SendMessage): a message to a Judge/Explainer unlocks one question
    abofles_hook.py edit     -- PostToolUse(Edit|Write|MultiEdit|NotebookEdit): count where edits land; move the memo to the repository most edits go to
    abofles_hook.py session_pre  -- PreToolUse(start_session): the Sub sessions cap, then the Session cell's model and effort on a fresh start
    abofles_hook.py session_post -- PostToolUse(start_session): one `Session` ledger row (status open until archived, then done; no agent); the set_session_model line
    abofles_hook.py tokens   -- CLI: print the context size of the newest session transcript (no stdin)

The context watch runs only in `receipt` (Stop): a passed mark refuses the stop once so the block is the last thing
the user sees in the turn; one send per mark, never re-sent, marks re-arm after a compact. The block carries both
advice branches; the model picks. `receipt` also journals every printed receipt into the memo, enforces the receipt,
expires a per-task agent-gate answer, and closes the task. Real tokens and dollars come from each subagent's own
transcript (`<transcript dir>/<session_id>/subagents/agent-<id>.jsonl`, usage deduplicated by message id).
Hooks fired inside a subagent (agent_id in the input, or an `agent-*`
transcript) never touch the guard streak or the context watch — their output would go to the subagent.
Debug: `touch ~/.abofles/debug` makes every hook append its input keys (and a prompt's first 120 characters) to `~/.abofles/debug.log`. Marks come from `- Context marks = 500, 600, ...` (thousands of
tokens) in the project's `## abofles overrides` block, else the defaults above.

Reads the hook JSON on stdin. Never raises: a broken hook must not block work.
"""
import calendar
import contextlib
import errno
import hashlib
import itertools
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import sys
import threading
import time
from pathlib import Path

try:
    import fcntl  # Linux, macOS
    msvcrt = None
except ImportError:  # Windows: no fcntl; lock one byte with msvcrt instead
    fcntl = None
    import msvcrt

_HERE = os.path.dirname(os.path.abspath(__file__))
if (os.name == "nt" and not sys.flags.utf8_mode and sys.executable and sys.argv and str(sys.argv[0]).endswith(".py")
        and os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0]))) == os.path.dirname(_HERE)
        and os.path.basename(sys.argv[0]) not in ("test_hooks.py", "gen_matrix.py")):
    # Safety net only: hooks and commands run through scripts/py, which already passes `-X utf8`. Started any other way on
    # Windows, Python defaults to cp1252 for open(), read_text() and stdout and the memo's emoji and Arabic text crash.
    # Re-run this plugin's own entry point (hooks/ or scripts/) once in UTF-8 mode; stdin/stdout are inherited.
    try:
        sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
    except OSError:
        for _s in (sys.stdin, sys.stdout, sys.stderr):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


LOCK_WAIT = 10.0  # seconds a lock is waited for before LockBusy: a writer that hangs never stalls every hook and memo.py behind it


class LockBusy(TimeoutError):
    """Another process held the lock for LOCK_WAIT seconds."""


def lock_file(fh, wait=None):
    """Exclusive lock on an open file: flock on Unix, a one-byte msvcrt lock on Windows; retried up to `wait` (LOCK_WAIT) seconds, then LockBusy."""
    deadline, pause = time.time() + (LOCK_WAIT if wait is None else wait), 0.005
    while True:
        try:
            if fcntl:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except (BlockingIOError, OSError) as e:
            if fcntl and not isinstance(e, BlockingIOError) and getattr(e, "errno", None) not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                raise  # not a held lock (a bad handle, a file system with no locks): no use waiting
            if time.time() > deadline:
                raise LockBusy(f"busy — another writer held the lock over {LOCK_WAIT if wait is None else wait:g} s")
            time.sleep(pause)
            pause = min(pause * 2, 0.05)


def unlock_file(fh):
    if fcntl:
        fcntl.flock(fh, fcntl.LOCK_UN)
        return
    fh.seek(0)
    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


def replace_file(tmp, dest):
    """os.replace, retried for ~1 s: on Windows it raises PermissionError while another process has the target open."""
    for i in range(20):
        try:
            os.replace(tmp, dest)
            return
        except PermissionError:
            if i == 19:
                try:
                    os.unlink(tmp)  # do not leave the pid-named temp file behind
                except OSError:
                    pass
                raise
            time.sleep(0.05)


def atomic_write(path, text):
    """Write `text` to `path` whole or not at all: a pid-named temp file in the same folder, flushed and fsynced, then os.replace (replace_file).
    A crash or a reader at the wrong moment sees the old file or the new one, never an empty or half-written one. Raises on error."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        replace_file(tmp, path)
    except BaseException:
        try:
            tmp.unlink()  # never leave a half-written temp file behind
        except OSError:
            pass
        raise


def posix(path):
    """A path as a string with forward slashes, for substring checks that must work on Windows too."""
    return str(path).replace("\\", "/")

MODELS = {"haiku", "sonnet", "opus", "fable"}
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
REVIEW_SIDES = {"security": "Security", "finance": "Finance", "compliance": "Compliance", "tester": "Tester", "qa": "QA", "uiux": "UIUX", "cleancoder": "Clean",
                "dba": "DBA", "ops": "Ops", "perf": "Perf", "data": "Data", "design": "Design", "marketing": "Marketing"}  # kind -> route tag; the Verify side split by what each reviewer checks
NO_FABLE = ("abofles-reader", "abofles-worker", "abofles-git", "abofles-scrum", "abofles-verifier", "abofles-judge", "abofles-explainer", "abofles-close") + tuple(f"abofles-{k}" for k in REVIEW_SIDES)  # fable: Analyse and Plan only
SIDE_FULL = {"R": "Read", "A": "Analyse", "P": "Plan", "W": "Work", "V": "Verify", "J": "Judge", "E": "Explain"}
WORKFLOW_JSON = Path(__file__).resolve().parent / "workflow.json"  # generated by scripts/gen_matrix.py: reviewers per topic and tier, workflows; its topics in workflow-topics-N.json


def workflow_table():
    """workflow.json with its topics: the index lists the topic chunks (`topic_files`, workflow-topics-N.json next to it) and their
    topics are merged back in file order; an old one-file workflow.json (topics inline, no `topic_files`) loads as it is. Any error
    (a missing or broken chunk) returns {}."""
    try:
        wf = json.loads(WORKFLOW_JSON.read_text())
        files = wf.pop("topic_files", None)
        if files is not None:
            topics = dict(wf.get("topics") or {})
            for name in files:
                topics.update(json.loads((WORKFLOW_JSON.parent / Path(name).name).read_text())["topics"])
            wf["topics"] = topics
        return wf
    except Exception:
        return {}


STOP_WORDS = {"the", "a", "an", "in", "on", "for", "to", "of", "and", "or", "is", "are", "be", "how", "what", "where", "which", "do", "does", "did",
              "i", "we", "my", "our", "you", "your", "with", "this", "that", "these", "those", "it", "its", "from", "as", "at", "by", "into", "up", "out",
              "need", "want", "please", "me", "make", "add", "fix", "check", "review", "find", "look", "see", "get", "set", "use", "using", "new", "can",
              "should", "would", "about", "all", "any", "some", "when", "then", "than", "not", "no", "yes", "also", "there", "here", "have", "has", "had",
              "if", "so", "but", "more", "less", "very", "just", "only", "like", "one", "two", "per", "via", "vs", "etc", "code", "app", "work", "task",
              "change", "update", "implement", "write", "create", "build", "help", "issue", "problem", "bug", "error", "feature", "something", "thing"}


def topic_words(text):
    """Lower-case content words of an ask, a topic name or a signal list: plural `s` dropped, stop words out."""
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9+#./_-]*", (text or "").lower()):
        w = w.strip("./-_")
        if len(w) > 1 and w not in STOP_WORDS:
            out.append(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def topic_matches(query, wf=None, limit=3):
    """The topics of workflow.json that fit an ask, best first: [(score, name, info)]. Name words weigh 3, signal words 2,
    a whole signal phrase in the ask 3, area words 1, domain words 0.5; a 4+ letter prefix match gives half. Score 0 = no match."""
    wf = wf or workflow_table()
    topics = wf.get("topics") or {}
    groups = wf.get("groups") or {}
    q = (query or "").lower()
    qw = topic_words(q)
    if not qw or not topics:
        return []
    qset = set(qw)
    out = []
    for name, info in topics.items():
        nw = set(topic_words(name))
        sig = info.get("signals") or ""
        sw = set(topic_words(sig))
        aw = set(topic_words(info.get("area") or ""))
        gw = set(topic_words((groups.get(info.get("group")) or {}).get("name", "")))
        score = 0.0
        for w in qset:
            if w in nw:
                score += 3
            elif w in sw:
                score += 2
            elif w in aw:
                score += 1
            elif w in gw:
                score += 0.5
            elif len(w) >= 4:
                if any(x.startswith(w) or w.startswith(x) for x in nw if len(x) >= 4):
                    score += 1.5
                elif any(x.startswith(w) or w.startswith(x) for x in sw if len(x) >= 4):
                    score += 1
        for phrase in (x.strip().lower() for x in sig.split(",")):
            if " " in phrase and re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", q):
                # a phrase of small words only (`where is`, `how does`) names the kind of ask; its words score nothing alone
                score += 5 if not topic_words(phrase) else 3  # 5 = the weight these phrases had before (3 + one small word that scored 2)
        nl = name.lower()
        if nl in q or (len(qw) > 1 and " ".join(qw) in nl):
            score += 4
        if score > 0:
            out.append((score, name, info))
    out.sort(key=lambda x: (-x[0], x[2].get("n", 0)))
    return out[:limit]


def matrix_mode(cwd):
    """`- Matrix = quality | economy` (default quality): which tier base the topic cells come from."""
    return select_of("Matrix", override_value(cwd, "Matrix")) or "quality" if cwd else "quality"


QUALITY_SIDES = ("Analyse", "Plan", "Work")  # under Matrix = quality a topic override never puts these below Opus


def topic_cells(info, tier, wf=None, cwd=None, economy=None):
    """{side: (model·effort, cap, source)} of a topic at a tier: project override > topic override > tier base. The tier base is
    the `Matrix` override's (quality: workflow.json `tiers`; economy: `tiers_economy`); under quality a topic override that puts
    Analyse, Plan or Work below Opus is an economy cell and is skipped. `economy=True` forces the economy cells: the Git agent's
    cell is the economy Work cell in both matrices (commits, merges and PRs follow up the work, they do not write it)."""
    wf = wf or workflow_table()
    economy = matrix_mode(cwd) == "economy" if economy is None else economy
    base = (wf.get("tiers_economy" if economy else "tiers") or wf.get("tiers") or {}).get(str(tier)) or {}
    caps = (wf.get("caps") or {}).get(str(tier)) or {}
    floor = () if economy else tuple(wf.get("quality_sides") or QUALITY_SIDES)
    out = {}
    for side in ("Read", "Analyse", "Plan", "Work", "Verify"):
        cell, cap, src = base.get(side, "?"), caps.get(side), "base"
        ov = (info.get("ov") or {}).get(side)
        below_opus = bool(ov) and side in floor and ov.split("·")[0] in ("haiku", "sonnet")
        if ov and not below_opus:
            cell, src = ov, "topic"
        if side in (info.get("caps") or {}):
            cap = info["caps"][side]
        out[side] = (cell, cap, src)
    return out
LEDGER_DIR = Path(os.environ.get("ABOFLES_LEDGER_DIR") or Path.home() / ".abofles" / "ledgers")
STATE_DIR = Path(os.environ.get("ABOFLES_STATE_DIR") or Path.home() / ".abofles" / "state")
PRICE = {"haiku": 1, "sonnet": 20, "opus": 40, "fable": 80}
EFFORT = {"low": 0.5, "medium": 1, "high": 1.5, "xhigh": 2.5, "max": 4}


# How the Claude app names them — use in every line shown to the user. Agent call params stay lowercase.
MODEL_LABEL = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.6", "opus": "Opus 5.6", "fable": "Fable 5.2"}
EFFORT_LABEL = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra", "max": "Max"}
# older ids the app can still run (2.1.345 switches a flagged message from Opus 5.5 to Opus 5, Fable 5.2 to 5.1), by their PRICE_USD key (price_id):
# a dated id keeps its own name (`claude-opus-5-5-20261101` is Opus 5.5, `claude-opus-5-20260101` is Opus 5); Sonnet 5.5 and Opus 5.5 (before 2026-12-21)
# stay named in ledgers and transcripts
OLD_MODEL_LABEL = {"claude-opus-5": "Opus 5", "claude-fable-5": "Fable 5", "claude-sonnet-5": "Sonnet 5", "claude-fable-5-1": "Fable 5.1",
                   "claude-sonnet-5-5": "Sonnet 5.5", "claude-opus-5-5": "Opus 5.5", "claude-opus-4-8": "Opus 4.8", "claude-opus-4-7": "Opus 4.7",
                   "claude-opus-4-6": "Opus 4.6", "claude-opus-4-5": "Opus 4.5", "claude-sonnet-4-6": "Sonnet 4.6", "claude-haiku-4-5": "Haiku 4.5"}
OLD_ID_TAIL = re.compile(r"(-\d{8})?(\[[^\]]*\])?")  # what may follow an OLD_MODEL_LABEL id: a date, `[1m]`; `claude-opus-5-6` is no Opus 5 or 5.5


def old_label(k):
    """The OLD_MODEL_LABEL name of an older id (dated, or with `[1m]`), else None."""
    pid = price_id(k) or ""
    return OLD_MODEL_LABEL.get(pid) if pid in OLD_MODEL_LABEL and OLD_ID_TAIL.fullmatch(k[len(pid):]) else None


def label(model, effort=None):
    """`opus`, `xhigh` -> `Opus 5.6 · Extra`; unknown names are capitalised as they are."""
    k = (model or "").lower()
    # a full model id (`claude-opus-5-6`) names its alias; an older id (OLD_MODEL_LABEL) keeps its own version in the name
    m = (MODEL_LABEL.get(k) or old_label(k) or ("Fable 5.1" if "fable-5-1" in k else MODEL_LABEL.get(alias_of(k) or ""))
         or (model or "?").capitalize())
    return f"{m} · {EFFORT_LABEL.get((effort or '').lower(), effort.capitalize())}" if effort else m


# what an alias meant before a release: (epoch it changed, {alias: the id until then}), oldest first; a model change adds a line
ALIAS_BEFORE = ((1797811200, {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}),)  # 2026-12-21T00:00Z: 5.6


def row_label(r, effort=None):
    """The name of the model a ledger row's agent really ran on: its `resolved_model` (the transcript's id: an old row stays `Opus 5.5`), else what
    its alias meant when the row was stamped (ALIAS_BEFORE), else the alias's current name."""
    m, ts = r.get("model") or "?", r.get("ts")
    then = next((ids for until, ids in ALIAS_BEFORE if isinstance(ts, (int, float)) and ts < until), {})
    return label(r.get("resolved_model") or then.get(m.lower()) or m, effort)


# List price per million tokens (Claude API, 2026-11), per model id: input, cache write 5 m (1.25x input), cache write 1 h (2x input),
# cache read, output. An id not listed is priced by its alias (alias_of -> PRICE_ALIAS: `fable` = Fable 5.2); Fable 5.1 stays listed for old
# ledgers. The cost units (PRICE: haiku 1, sonnet 20, opus 40, fable 80) are the output prices / $0.50.
PRICE_USD = {"claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50), "claude-sonnet-5-6": (2.0, 2.5, 4.0, 0.10, 10.0),
             "claude-opus-5-6": (4.0, 5.0, 8.0, 0.20, 20.0), "claude-fable-5-2": (8.0, 10.0, 16.0, 0.20, 40.0),
             "claude-fable-5-1": (10.0, 12.5, 20.0, 0.25, 50.0),
             "claude-sonnet-5-5": (2.0, 2.5, 4.0, 0.10, 10.0), "claude-opus-5-5": (4.0, 5.0, 8.0, 0.20, 20.0),  # 5.5, before 2026-12-21: same prices as 5.6
             # older ids still in ledgers and transcripts, at the app's own prices (Claude Code's additionalModelCostsCache, 2026-11-23): an alias's
             # default id would misprice them (Opus 5 is $5 / $25, not Opus 5.6's $4 / $20; Fable 5 reads its cache at $1)
             "claude-fable-5": (10.0, 12.5, 20.0, 1.0, 50.0), "claude-opus-5": (5.0, 6.25, 10.0, 0.50, 25.0), "claude-sonnet-5": (2.0, 2.5, 4.0, 0.20, 10.0),
             "claude-opus-4-8": (5.0, 6.25, 10.0, 0.50, 25.0), "claude-opus-4-7": (5.0, 6.25, 10.0, 0.50, 25.0), "claude-opus-4-6": (5.0, 6.25, 10.0, 0.50, 25.0),
             "claude-opus-4-5": (5.0, 6.25, 10.0, 0.50, 25.0), "claude-sonnet-4-6": (3.0, 3.75, 6.0, 0.30, 15.0), "claude-haiku-4-5": (1.0, 1.25, 2.0, 0.10, 5.0)}
GATE_IDS = ("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2", "claude-fable-5-1")  # the ids that name an alias at the session gate (gate_model): the older priced ones do not
NEXT_VERSION = re.compile(r"-\d{1,3}(?!\d)")  # after a listed id: one more version number (`claude-opus-5` + `-7`), so another model; a date has 8 digits
PRICE_ALIAS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-6", "opus": "claude-opus-5-6", "fable": "claude-fable-5-2"}
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
CACHE_1H = "cache_creation_1h_tokens"  # the 1 h share of cache_creation_input_tokens (usage.cache_creation.ephemeral_1h_input_tokens); absent = all 5 m
LONG_PROMPT_TOKENS = 100_000  # a call whose prompt (input + cache write + cache read) passes this is a long-prompt call
LONG_PROMPT_FACTOR = {"claude-haiku-5-5": 5.0}  # per PRICE_USD id: Haiku 5.5 bills a long-prompt call at 5x ($0.50 / $2.50); Haiku 4.5 has no such rate


EXPLAIN_MARK = "📖"  # heads a markdown explanation printed above a question
TIER_NAME = {1: "🟢 Minor", 2: "🟡 Normal", 3: "🟠 Sensitive", 4: "🔴 Critical"}


def tier_name(t):
    return TIER_NAME.get(t or 2, f"T{t}")


def alias_of(model_id):
    """`claude-opus-5-6` -> `opus`; an alias passes through; unknown (`<synthetic>`, an API error) -> None."""
    m = (model_id or "").lower()
    return next((a for a in PRICE_ALIAS if a in m), None)


def price_of(model):
    """The PRICE_USD tuple of a model id (a dated id `claude-opus-5-6-20261221` too), else of its alias's default id; None when unknown."""
    k = price_id(model)
    return PRICE_USD[k] if k else None


def price_id(model):
    """The PRICE_USD key a model id is priced by: the id itself, else the longest listed id it starts with (`claude-opus-5-5-20261101` is Opus 5.5,
    never Opus 5; `claude-opus-5-6` never Opus 5 or 5.5), else its alias's default id (a version not listed, `claude-opus-5-7`, too); None when unknown."""
    m = (model or "").lower()
    if m in PRICE_USD:
        return m
    k = max((k for k in PRICE_USD if (m.startswith(k + "-") or m.startswith(k + "[")) and not NEXT_VERSION.match(m[len(k):])), key=len, default=None)
    return k or (PRICE_ALIAS.get(alias_of(m) or "") if alias_of(m) else None)


def usd(model, usage):
    """Dollar cost of a usage dict at `model`'s list prices (0 when the model is unknown). The 1 h share of the cache writes (CACHE_1H) is
    billed at the 1 h rate; `usage["long"]` (the long-prompt calls' share, from transcript_usage) at the model's LONG_PROMPT_FACTOR."""
    pr, a = price_of(model), price_id(model) or ""
    if not pr or not usage:
        return 0.0

    def part(u):
        return (sum(u.get(k, 0) * pr[i] for k, i in zip(USAGE_KEYS, (0, 1, 3, 4))) + u.get(CACHE_1H, 0) * (pr[2] - pr[1]))
    cost = part(usage)
    long = usage.get("long") or {}
    if a in LONG_PROMPT_FACTOR and long:
        cost += part(long) * (LONG_PROMPT_FACTOR[a] - 1)
    return cost / 1_000_000


def real_usd(u, model=None):
    """Dollar cost of a transcript_usage result, each message at its own model (`by_model`); `model` prices the messages that name none."""
    if not u:
        return 0.0
    if not u.get("by_model"):
        return usd(u.get("model") or model, u)
    return sum(usd(m or model, part) for m, part in u["by_model"].items())


def usage_vals(u):
    """(sums, long) of one message's `usage`: USAGE_KEYS and the 1 h share (CACHE_1H), and whether its prompt passed LONG_PROMPT_TOKENS."""
    cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
    vals = {k: int(u.get(k) or 0) for k in USAGE_KEYS}
    vals[CACHE_1H] = min(int(cc.get("ephemeral_1h_input_tokens") or 0), vals["cache_creation_input_tokens"])
    return vals, sum(vals[k] for k in USAGE_KEYS[:3]) > LONG_PROMPT_TOKENS


def usage_scan(path, start=0, seen=(), main_only=False, since=0):
    """transcript_usage's loop, from byte `start` up to the last complete line (a last line with no newline counts when it is whole JSON, else waits):
    (usage, end_offset, ids, last_ts). `ids` = the message ids in `seen` plus the ones read here, in order (a message seen in an earlier read,
    the rest of its lines included, is skipped); `last_ts` = the newest timestamp read (epoch seconds), else None. One API message is written as
    several lines that repeat the same usage (checked on real transcripts: the first line already holds the final usage), so it counts once.
    `main_only` (the main session's own spend): sidechain lines, `<synthetic>` messages and messages stamped at or before `since` are skipped
    (a resumed or moved transcript copies the old messages with their old stamps; no stamp = counted, except on a read from 0 past a `since`), and a model with no price adds its tokens
    to `unpriced_tokens`, never to the dollars. usage = None when nothing was counted."""
    tot = dict.fromkeys(USAGE_KEYS + (CACHE_1H,), 0)
    long = dict.fromkeys(USAGE_KEYS + (CACHE_1H,), 0)
    by_model = {}
    calls, model, unpriced, last_ts = 0, None, 0, None
    ids = list(seen)
    known = set(ids)
    end = start
    try:
        with open(path, "rb") as f:
            f.seek(start)
            for raw in f:
                r = None
                if not raw.endswith(b"\n"):  # the last line: counted when it is whole JSON, else still being written (read again from here next time)
                    try:
                        r = json.loads(raw)
                    except Exception:
                        break
                end += len(raw)
                if b'"usage"' not in raw:
                    continue
                if r is None:
                    try:
                        r = json.loads(raw)
                    except Exception:
                        continue
                if r.get("type") != "assistant" or (main_only and r.get("isSidechain")):
                    continue
                u = (r.get("message") or {}).get("usage") or {}
                if not u:
                    continue
                mm = (r.get("message") or {}).get("model")
                if main_only:
                    ts = entry_ts(r)
                    if ts is None and since and not start:
                        continue  # a re-read from 0 past `since` (a resume, a new path, a shorter file): an unstamped message may be one counted before
                    if ts is not None:
                        last_ts = ts if last_ts is None else max(last_ts, ts)
                        if ts <= since:
                            continue
                    if mm == "<synthetic>":
                        continue
                mid = (r.get("message") or {}).get("id")
                if mid is not None:
                    if mid in known:
                        continue
                    known.add(mid)
                    ids.append(mid)
                if mm and not price_of(mm):
                    if main_only:
                        unpriced += sum(int(u.get(k) or 0) for k in USAGE_KEYS)
                    continue  # `<synthetic>` or an unknown id: no price, and no model to name the agent by
                calls += 1
                model = mm or model
                vals, big = usage_vals(u)
                bm = by_model.setdefault(mm, {**dict.fromkeys(USAGE_KEYS + (CACHE_1H,), 0), "long": dict.fromkeys(USAGE_KEYS + (CACHE_1H,), 0)})
                for k, v in vals.items():
                    tot[k] += v
                    bm[k] += v
                    if big:
                        long[k] += v
                        bm["long"][k] += v
    except Exception:
        return None, start, list(seen), None
    if not calls and not unpriced:
        return None, end, ids, last_ts
    if not tot[CACHE_1H]:
        tot.pop(CACHE_1H)
    tot["total"] = sum(tot[k] for k in USAGE_KEYS)
    tot["calls"] = calls
    tot["model"] = model
    if any(long.values()):
        tot["long"] = long
    tot["by_model"] = by_model
    if main_only:
        tot["unpriced_tokens"] = unpriced
    return tot, end, ids, last_ts


def transcript_usage(path):
    """Sum the usage of every assistant message in a (sub)agent transcript, and under `long` the share of the calls whose prompt passed
    LONG_PROMPT_TOKENS (priced higher on some models, see usd); `by_model` splits the same sums per message model (real_usd prices each).
    A message whose model cannot be priced (`<synthetic>`, an API error) is skipped; `model` = the last priceable one. None when the
    file is missing/empty or has no priceable message. One code path with the main session's spend: usage_scan."""
    return usage_scan(path)[0]


MAIN_SEEN_KEEP = 64  # message ids main_spend keeps: a message whose lines straddle two reads counts once


def main_spend_read(st, path):
    """The main session's own spend after reading its transcript `path` on from where the last read stopped (st["main_spend"]): a dict
    {path, offset, seen, last_ts, since, tokens, calls, usd, unpriced_tokens, by_model: {model id: {tokens, usd}}}. Pure: writes nothing.
    The same path reads on from `offset` (a file now shorter than it: from 0, skipping what is stamped at or before `last_ts`); another path
    (the session moved to a new transcript) from 0 the same way, the sums kept; no main_spend yet from 0 (a resume set `since`: the copied
    history before it is skipped). A missing or unreadable file returns the old dict unchanged."""
    old = st.get("main_spend") if isinstance(st.get("main_spend"), dict) else {}
    if not path:
        return old
    path = str(path)
    try:
        size = os.path.getsize(path)
    except OSError:
        return old
    since, offset = old.get("since") or 0, int(old.get("offset") or 0)
    if not old.get("path"):
        start = 0
    elif old["path"] == path and size >= offset:
        start = offset
    else:
        start, since = 0, old.get("last_ts") or since
    u, end, ids, last = usage_scan(path, start, old.get("seen") or (), True, since)
    if u is None and end == start and start != size:
        return old  # unreadable
    by_model = {m: dict(v) for m, v in (old.get("by_model") or {}).items()}
    add = 0.0
    for m, part in ((u or {}).get("by_model") or {}).items():
        c = usd(m, part)
        add += c
        e = by_model.setdefault(m or "?", {"tokens": 0, "usd": 0.0})
        e["tokens"] += sum(part.get(k, 0) for k in USAGE_KEYS)
        e["usd"] = round(e["usd"] + c, 6)
    lt = [t for t in (old.get("last_ts"), last) if t is not None]
    return {"path": path, "offset": end, "seen": ids[-MAIN_SEEN_KEEP:], "last_ts": max(lt) if lt else None, "since": since,
            "tokens": int(old.get("tokens") or 0) + (u["total"] if u else 0), "calls": int(old.get("calls") or 0) + (u["calls"] if u else 0),
            "usd": round(float(old.get("usd") or 0) + add, 6), "unpriced_tokens": int(old.get("unpriced_tokens") or 0) + ((u or {}).get("unpriced_tokens") or 0),
            "by_model": by_model}


def agent_transcript(st, session_id, agent_id):
    """`<transcript dir>/<session_id>/subagents/agent-<id>.jsonl` — where Claude Code keeps a subagent's transcript."""
    known = (st.get("agent_transcripts") or {}).get(agent_id)
    if known:
        return Path(known)
    main = st.get("transcript_path") or ""
    if not main or not agent_id:
        return None
    return Path(main).parent / session_id / "subagents" / f"agent-{agent_id}.jsonl"


def main_model(transcript_path):
    """Alias of the model of the newest main-thread assistant message, or None."""
    for line in reversed(transcript_tail(transcript_path)):
        if '"model"' not in line or '"assistant"' not in line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") == "assistant" and not r.get("isSidechain"):
            a = alias_of((r.get("message") or {}).get("model"))
            if a:
                return a
    return None


def spend_of(st, session_id, agent_id, model, base_model=None):
    """(usage, cost, base cost, transcript size) of a subagent from its transcript, or None: no transcript or no priceable message.
    The base is priced at `base_model` — the main session's model when the agent started (the row's `base_model`) — else at its model now."""
    path = agent_transcript(st, session_id, agent_id)
    u = transcript_usage(path) if path else None
    if not u:
        return None
    return u, real_usd(u, model), usd(base_model or st.get("main_model") or "opus", u), transcript_size(path)


def spend_fields(sp):
    u, cost, base, size = sp
    return {"tokens": u["total"], "calls": u["calls"], "usd": round(cost, 4), "base_usd": round(base, 4), "resolved_model": u.get("model"), "priced_size": size}


def add_spend(st, session_id, agent_id, model, side="", effort=None, base_model=None):
    """Read the subagent's transcript and add its real tokens and cost to the task (`side` and `effort` name it in the header, with the model
    that ran). Returns the usage fields for the ledger."""
    sp = spend_of(st, session_id, agent_id, model, base_model)
    if not sp:
        st["task_unpriced"] = st.get("task_unpriced", 0) + 1  # no transcript: this spawn is missing from the $ figures
        return {}
    u, cost, base, _ = sp
    st["task_tokens"] = st.get("task_tokens", 0) + u["total"]
    st["task_usd"] = st.get("task_usd", 0.0) + cost
    st["task_base_usd"] = st.get("task_base_usd", 0.0) + base
    bm = base_model or st.get("main_model") or "opus"
    st["task_base_models"] = sorted(set(st.get("task_base_models") or []) | {bm})  # what the base was priced at: the header names it
    if cost > (st.get("task_top") or {}).get("usd", 0.0):
        st["task_top"] = {"usd": cost, "what": f"{side} {label(u.get('model') or model, effort)}".strip()}  # the costliest spawn of the task, named in the header when it dominates
    return spend_fields(sp)


def spend_apart(st, session_id, agent_id, model, base_model=None):
    """The usage fields of a subagent that belongs to no task (the close agent): read from its transcript like add_spend, the task's totals left alone."""
    sp = spend_of(st, session_id, agent_id, model, base_model)
    return spend_fields(sp) if sp else {}


def reprice_row(row, st, sid):
    """Price a closed ledger row again from its transcript, which may have grown since (SubagentStop can fire before the last message is
    written). Updates the row; returns (Δtokens, Δusd, Δbase_usd, was_unpriced) or None when nothing changed. A row whose transcript size
    is the one it was priced at is not read again."""
    if row.get("status") == "pending" or row.get("side") == "Session" or not row.get("agent_id"):
        return None
    if row.get("priced_size") is not None:
        tp = agent_transcript(st, sid, row["agent_id"])
        if not tp or transcript_size(tp) == row["priced_size"]:
            return None
    sp = spend_of(st, sid, row["agent_id"], row.get("model"), row.get("base_model"))
    if not sp:
        return None
    new = spend_fields(sp)
    was = row.get("tokens") is None
    old = (row.get("tokens") or 0, row.get("usd") or 0.0, row.get("base_usd") or 0.0)
    if not was and (new["tokens"], new["usd"], new["base_usd"]) == old:
        row["priced_size"] = new["priced_size"]
        return None
    row.update(new)
    return new["tokens"] - old[0], new["usd"] - old[1], new["base_usd"] - old[2], was


def reprice_due(row, st):
    """The one rule of which rows are priced again (the hook's reprice_closed, bill.py and status.py): a row of the open task, or one priced
    before (a cheap size check). A row of an earlier task that was never priced (no transcript then) is not read again."""
    return (row.get("ts") or 0) >= (st.get("task_started") or 0) or row.get("priced_size") is not None


def reprice_rows(rows, st, sid):
    """Re-price the rows reprice_due names, in place, for a reader (bill.py, status.py): nothing is written back. Errors are skipped."""
    for r in rows:
        try:
            if isinstance(r, dict) and reprice_due(r, st):
                reprice_row(r, st, sid)
        except Exception:
            pass
    return rows


def reprice_closed(st, sid):
    """Stop / receipt time: re-price this task's closed rows whose transcript grew after they were priced, and add the difference to the task
    (a row priced as unpriced leaves that count). Rows of earlier tasks are re-priced in the ledger only when they were priced before (a
    cheap size check). Caller holds the state lock."""
    path = ledger_path(sid)
    try:
        rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    except Exception:
        return 0
    started, changed = st.get("task_started") or 0, 0
    for row in rows:
        mine = (row.get("ts") or 0) >= started and not row.get("close")  # the close agent's cost is logged in its row, never in the task's totals
        if not reprice_due(row, st):
            continue
        d = reprice_row(row, st, sid)
        if not d:
            continue
        changed += 1
        if mine:
            st["task_tokens"] = max(0, st.get("task_tokens", 0) + d[0])
            st["task_usd"] = max(0.0, st.get("task_usd", 0.0) + d[1])
            st["task_base_usd"] = max(0.0, st.get("task_base_usd", 0.0) + d[2])
            if d[3]:
                st["task_unpriced"] = max(0, st.get("task_unpriced", 0) - 1)
    if changed:
        write_rows(path, rows)
    return changed


def fmt_tokens(n):
    if n >= 999.95e6:  # 1,596M reads as 1.60B
        return f"{n / 1e9:.2f}B"
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1000 else str(n)


def fmt_usd(x):
    return "<$0.01" if 0 < x < 0.005 else f"${x:,.2f}"


def saving_text(cost, base, header=False, money=True, pct=None):
    """The one wording of a saving against the base model, for the receipt, bill.py, status.py and the pane. Under the base:
    `saved $1.20 (35%)` (`header`: the receipt's `Saved 35% ($1.20)`); over it: `81% over cost ($15.17)` (`header`: `Cost +81% ($15.17)`,
    which the pane reads as `81% over cost`) — never a negative saving. `money=False` drops the dollars (a unit estimate); `pct` alone
    (no cost/base) words a saved % computed elsewhere."""
    if pct is None:
        pct = round(100 * (1 - cost / base)) if base else 0
        diff = base - cost
    else:
        diff = pct
    if diff >= 0:
        m = f" ({fmt_usd(diff)})" if money else ""
        return f"Saved {pct}%{m}" if header else (f"saved {fmt_usd(diff)} ({pct}%)" if money else f"saved {pct}%")
    over, m = max(1, -pct), f" ({fmt_usd(-diff)})" if money else ""
    return f"Cost +{over}%{m}" if header else f"{over}% over cost{m}"


def main_spend_text(ms, head="Main session"):
    """`Main session: 1.2M tokens · $3.10` (+ ` + 40K tokens at an unknown price`) of a main_spend dict, for bill.py, status.py and the pane;
    None when it counted nothing. `head` names it (bill.py --all: `Main sessions (2 of 3 recorded)`)."""
    ms = ms if isinstance(ms, dict) else {}
    tok, unp = int(ms.get("tokens") or 0), int(ms.get("unpriced_tokens") or 0)
    if not tok and not unp:
        return None
    return f"{head}: {fmt_tokens(tok)} tokens · {fmt_usd(float(ms.get('usd') or 0))}" + (f" + {fmt_tokens(unp)} tokens at an unknown price" if unp else "")


def main_spend_partial(ms):
    """` · 2 of 3 main sessions recorded` when a sum of several sessions (bill.py --all: `recorded` of `sessions`) misses some, else ""."""
    n, m = (ms or {}).get("recorded"), (ms or {}).get("sessions")
    return f" · {n} of {m} main sessions recorded" if m and n is not None and n < m else ""


def session_total_text(agent_usd, ms):
    """`Session total: $3.51 (agents $0.41 + main $3.10)`; `at least $3.51` when some main tokens had no price, or when a sum of several
    sessions misses the main spend of some (`· 2 of 3 main sessions recorded` in the brackets). None with no main spend."""
    if not main_spend_text(ms):
        return None
    mu, part = float(ms.get("usd") or 0), main_spend_partial(ms)
    return (f"Session total: {'at least ' if ms.get('unpriced_tokens') or part else ''}{fmt_usd((agent_usd or 0) + mu)} "
            f"(agents {fmt_usd(agent_usd or 0)} + main {fmt_usd(mu)}{part})")


def base_label_of(rows, fallback="opus"):
    """What the rows' `base_usd` was priced at, for the "same tokens on …" line: the one `base_model` they carry, `each session's main
    model` when they carry several (bill.py --all), else `fallback` (rows written before base_model was stored)."""
    ms = {r.get("base_model") for r in rows if r.get("tokens")}
    known = {m for m in ms if m}
    if len(known) == 1 and None not in ms:
        return label(next(iter(known)))
    if len(known) > 1 or (known and None in ms):
        return "each session's main model"
    return label(fallback)


def units(model, effort):
    return PRICE.get(model or "", 40) * EFFORT.get(effort or "", 1.5)


def claude_config():
    """Claude Code's own folder: CLAUDE_CONFIG_DIR, else ~/.claude."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


USER_CLAUDE_MD = Path(os.environ.get("ABOFLES_USER_CLAUDE_MD") or claude_config() / "CLAUDE.md")
HOME_CLAUDE_MD = Path.home() / ".claude" / "CLAUDE.md"  # read after USER_CLAUDE_MD: with a CLAUDE_CONFIG_DIR, overrides already kept here still count
if os.environ.get("ABOFLES_USER_CLAUDE_MD") or os.path.realpath(HOME_CLAUDE_MD) == os.path.realpath(USER_CLAUDE_MD):
    HOME_CLAUDE_MD = None  # one file, whatever path leads to it: read once


def override_spans(lines):
    """[(first, end)] index ranges of `lines` under every `#+ abofles overrides` heading (any level, any case), up to the next heading of
    the same or a higher level; the heading line itself is outside. A `#` line inside a code fence is not a heading."""
    spans, level, fence, start = [], 0, False, 0
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        h = None if fence else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if h:
            if level and len(h.group(1)) <= level:
                spans.append((start, i))
                level = 0
            if not level and h.group(2).strip().lower() == "abofles overrides":
                level, start = len(h.group(1)), i + 1
    if level:
        spans.append((start, len(lines)))
    return spans


def override_indexes(lines):
    """Indexes of the lines that can set an override: under an override heading (override_spans), outside a code fence (``` or ~~~) and
    an HTML comment — an example in the block is not a setting."""
    out = []
    for a, b in override_spans(lines):
        fence = comment = False
        for i in range(a, b):
            s = lines[i].strip()
            if comment:
                comment = "-->" not in s
                continue
            if s.startswith(("```", "~~~")):
                fence = not fence
                continue
            if fence:
                continue
            if s.startswith("<!--"):
                comment = "-->" not in s[4:]
                continue
            out.append(i)
    return out


def override_block(txt):
    """The lines that can set an override (override_indexes), joined."""
    lines = (txt or "").splitlines()
    return "\n".join(lines[i] for i in override_indexes(lines))


_BLOCKS = {}  # cwd -> (the files' signature, the blocks): a hook reads a dozen keys, the files once


def override_blocks(cwd):
    """[(source, path, block text)] of every CLAUDE.md that can hold overrides, first file wins: project CLAUDE.md, project .claude/CLAUDE.md, user's.
    Read again whenever a file's inode, size or mtime changed (the editor writes, then refreshes the pane, in one process)."""
    files = (("project", Path(cwd) / "CLAUDE.md"), ("project", Path(cwd) / ".claude" / "CLAUDE.md"), ("user", USER_CLAUDE_MD))
    if HOME_CLAUDE_MD:
        files += (("user", HOME_CLAUDE_MD),)
    sig = []
    for _, path in files:
        try:
            s = path.stat()
            sig.append((str(path), s.st_ino, s.st_size, s.st_mtime_ns))
        except Exception:
            sig.append((str(path), None))
    sig = tuple(sig)
    hit = _BLOCKS.get(str(cwd))
    if hit and hit[0] == sig:
        return list(hit[1])
    out = []
    for src, path in files:
        try:
            out.append((src, path, override_block(path.read_text())))
        except Exception:
            continue
    _BLOCKS[str(cwd)] = (sig, out)
    return list(out)


OLD_KEY_NAMES = {"Agents place": "Spawns place"}  # a block written before the rename keeps working


def block_value(blocks, key):
    """(value, source, path) of `- <key> = <value>` in the first block that has it, else (None, "default", None)."""
    for src, path, txt in blocks:
        for name in (key, OLD_KEY_NAMES.get(key)):
            m = re.search(r"^\s*(?:-\s*|[*+]\s+)" + re.escape(name) + r"\s*=\s*(.+?)\s*$", txt, re.M | re.I) if name else None
            if m:
                return m.group(1), src, str(path)
    return None, "default", None


def override_source(cwd, key):
    """(value, "project" | "user" | "default", path) for one override key: the same file order as override_value; (None, "default", None) when no file sets it."""
    return block_value(override_blocks(cwd), key)


def override_value(cwd, key):
    """`- <key> = <value>` inside the `## abofles overrides` block of the project's CLAUDE.md, else of the user's ~/.claude/CLAUDE.md, or None.
    A `- Key = value` line elsewhere in the file is prose, not an override."""
    return override_source(cwd, key)[0]


# The simple override keys the pane edits: kind select (options), number, text or list; `default` is what the hooks assume when no file sets the key.
OVERRIDE_KEYS = {
    "Main session": {"kind": "text", "options": [], "default": ""},  # model·effort a session should run on; set: the `main:` line compares with it, not with the tier table
    "Sub session": {"kind": "text", "options": [], "default": ""},  # the same for a session another session started (the desktop app's side sessions); unset: Main session applies
    "Session cap": {"kind": "number", "options": [], "default": ""},
    "Context marks": {"kind": "list", "options": [], "default": ", ".join(str(m) for m in (500, 600, 700, 750, 800, 850, 900, 950))},
    "Context stop": {"kind": "number", "options": [], "default": "500"},  # K tokens where the context watch stops the work, once (a mark of its own); the Context marks only warn and the work goes on; off = never stops
    "Context warn": {"kind": "select", "options": ["pane", "chat"], "default": "pane"},  # where a warn-only context mark shows: pane = a line in the Abo Fles pane, the turn ends as usual; chat = a block Claude prints (it costs a turn); without the pane always chat
    "Receipt": {"kind": "select", "options": ["full", "short", "savings", "off"], "default": "full"},  # `savings` takes a threshold: `savings 30`
    "Break": {"kind": "number", "options": [], "default": "10"},  # minutes; `off` = never
    "Agents": {"kind": "select", "options": ["ask", "auto", "off"], "default": "ask"},  # or a fixed number N
    "Matrix": {"kind": "select", "options": ["quality", "economy"], "default": "quality"},  # quality: Opus writes, plans and analyses, Haiku/Sonnet read and verify; economy: the cells before 2.6 (Sonnet writes most code)
    "Fable by request": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: any agent but the memo agent may run on Fable after the user names it in their own message, until their first message after a receipt; off: Fable only analyses and plans (and no Fable workflow)
    "Fable workflow": {"kind": "select", "options": ["suggest", "on", "off"], "default": "suggest"},  # the user names Fable: suggest asks once (one box) whether the task runs the Fable workflow (Read Sonnet, Analyse/Plan Fable, Work/Verify/tests Opus, Approve Fable); on: always, no question; off: never (Fable by request as before)
    "Fable takeover": {"kind": "number", "options": [], "default": "2"},  # in the Fable workflow: the Nth Approve FAIL on one topic hands the fix to a Fable Work agent (advice, never a block); a PASS or the task's end resets the count; off = never
    "Parallel": {"kind": "number", "options": [], "default": "3"},
    "Sub sessions": {"kind": "number", "options": [], "default": "3"},  # open (not archived) sub sessions one session may have started; at the cap start_session is refused; off = no cap
    "Session routing": {"kind": "select", "options": ["on", "warn", "off"], "default": "on"},  # the start_session gate: on refuses a fresh start off its Session cell, warn only notes it, off says nothing
    "Budget raise": {"kind": "select", "options": ["auto", "ask"], "default": "auto"},  # auto: an over-budget spawn under an auto budget raises it (twice a task); ask: it is denied
    "Loop guard": {"kind": "number", "options": [], "default": "3"},  # rounds with no word from the user: the Nth FAIL of one check on one topic, or N Judges/Explainers with no question asked, stops the loop and opens the question gate; off = never
    "Git guard": {"kind": "select", "options": ["warn", "deny", "off"], "default": "warn"},  # a risky git command outside abofles-git: warn is a note, deny blocks it
    "Poll guard": {"kind": "select", "options": ["warn", "deny", "off"], "default": "deny"},  # a wait loop that can never end (pgrep -f matching its own loop; an unbounded background poll): deny (default) blocks the self-matching one, warn is a note
    "Prompt checkup": {"kind": "select", "options": ["warn", "deny", "off"], "default": "warn"},  # lint of each agent prompt (header, Line cap, files, done): warn is a note, deny blocks it
    "User prompt checkup": {"kind": "select", "options": ["warn", "off"], "default": "warn"},  # a risky change ask of the user's with no file or no end state: warn is a note to Claude (no deny: a block erases the user's message)
    "Agent budgets": {"kind": "list", "options": [], "default": "2, 3, 7, 12"},
    "Questions": {"kind": "select", "options": ["judge", "off"], "default": "judge"},
    "Language": {"kind": "text", "options": [], "default": ""},
    "Guide": {"kind": "select", "options": ["on", "off"], "default": "on"},
    "Review gate": {"kind": "select", "options": ["auto", "on", "warn", "off"], "default": "auto"},
    "Review memory": {"kind": "number", "options": [], "default": "2"},  # hours a reviewer's pass on a topic still counts for a later change of that topic (the same ticket key counts for the whole session); 0: only the same ticket
    "Judge notes": {"kind": "select", "options": ["critical", "sensitive", "off"], "default": "critical"},  # which Judge answers also go to Needs you: critical = 🔴 only, sensitive = 🟠 too, off = none; all stay in the Decisions
    "Resume": {"kind": "select", "options": ["session", "project", "all", "off"], "default": "project"},
    "Pace": {"kind": "select", "options": ["normal", "fast"], "default": "normal"},
    "Resume context": {"kind": "select", "options": ["changes", "always"], "default": "changes"},  # after a break: changes = the resume block goes to Claude only when its work or open items changed since this session last saw them; always = whenever the block's text differs from the last one sent
    "Guide place": {"kind": "select", "options": ["pane", "band"], "default": "pane"},
    "Resume place": {"kind": "select", "options": ["pane", "output"], "default": "pane"},
    "Agents place": {"kind": "select", "options": ["pane", "output"], "default": "pane"},
    "Running place": {"kind": "select", "options": ["pane", "off"], "default": "pane"},  # the Running page and Home's Running card; off: neither
    "Tasks place": {"kind": "select", "options": ["pane", "off"], "default": "pane"},  # Home's Tasks card: the session's task list, kept after the turn ends; off: none
    "Tasks nudge": {"kind": "number", "options": [], "default": "12"},  # while a task list is open: a new ask gets a note to add it as a step, and every N tool calls with no list update a note to tick it; off = no notes
    "Update check": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: the pane asks GitHub for the newest release (once per 6 hours) and offers Update; off: no network call, the pane still says when a newer installed version waits for a reload
    "Pane notice": {"kind": "select", "options": ["always", "daily", "weekly", "once", "off"], "default": "always"},  # how often the first message of a session tells the user that the pane (abofles-guide) is not installed; turned off by the user: said once per machine, off = never
    "Pane notice by": {"kind": "select", "options": ["auto", "reply", "hook", "both"], "default": "auto"},  # who shows that line: reply = Claude gets it as context and ends its first reply with it; hook = a hook message only the user sees; both; auto = reply in the desktop app (it folds hook messages away), hook in the terminal
    "Tasks hide": {"kind": "select", "options": ["manual", "auto", "next"], "default": "manual"},  # a finished task list: manual = stays until its Hide button; auto = hidden when the turn that finished it ends; next = hidden when the next message starts a turn
    "Receipt place": {"kind": "select", "options": ["pane", "output"], "default": "pane"},  # pane: the receipt is recorded by a command, not printed
    "Memo agent": {"kind": "select", "options": ["auto", "manual", "off"], "default": "auto"},  # the memo-keeping agent: auto offers it in the background when a by-meaning check is due, manual only /abofles:memo, off never
    "Memo agent every": {"kind": "number", "options": [], "default": "6"},  # hours between two runs of the memo agent per project
    "Memo on compact": {"kind": "select", "options": ["auto", "off"], "default": "auto"},  # auto: PreCompact/PostCompact save the Now section by themselves; off: only /abofles:memo does
    "Continue after compact": {"kind": "select", "options": ["auto", "off"], "default": "auto"},  # auto: after the person's /compact the abofles-guide mod sends one turn that picks the work up, or says nothing is left; off: the session waits
    "Archive items": {"kind": "number", "options": [], "default": "7"},  # days a resolved Needs-you item stays in the main memo before memo_health moves it to archive.md
    "Recheck after": {"kind": "number", "options": [], "default": "7"},  # days an open Needs-you item stays a decision to ask about; older: the guide asks for a re-check instead (it may be done); 0 = off
    "Archive sessions": {"kind": "number", "options": [], "default": "3"},  # days a session file may sit idle (no open item of its own) before memo_health archives it
    "Other items": {"kind": "select", "options": ["hide", "show"], "default": "hide"},  # hide: the resume block and the pane leave out other sessions' and projects' items and count them; show: listed, flagged `other`
    "Memo repair": {"kind": "select", "options": ["manual", "auto"], "default": "manual"},  # auto: start() repairs the project's memo once (memo.py repair, backup first); manual: the owner runs it
    "Close check": {"kind": "select", "options": ["ask", "auto"], "default": "ask"},  # the close check before an archive: ask runs it only from the pane's button or /abofles:close; auto also runs the script at every Stop (no agent)
    "Close git": {"kind": "select", "options": ["pushed", "committed", "local"], "default": "pushed"},  # what git work may stay at an archive: pushed = clean and pushed; committed = unpushed commits are ⚠ by rule; local = uncommitted files too
    "Close agent": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: /abofles:close starts the close agent to judge the Close: rules and the chat's decisions; off: the script's lines only
    "Close PR check": {"kind": "select", "options": ["on", "off"], "default": "off"},  # on: the close check asks `gh pr list` per branch (2 s cap, read-only); an open pull request is ⚠; gh missing or slow: not checked
    "Close place": {"kind": "select", "options": ["pane", "chat", "off"], "default": "pane"},  # where the close check's Ready to archive? card shows: the pane's Home, the chat only (/abofles:close prints it), or nowhere
    "Rewind hint": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: a fix loop the loop guard stops names `/rewind` as one option to offer the user (back to before the failing change); off: the text as before
    "Side question hint": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: the context watch's warning and the guide's context item name `/btw` for side questions (they stay out of the context); off: not named
    "Plan mode hint": {"kind": "select", "options": ["critical", "sensitive", "off"], "default": "critical"},  # the first work agent of a task hands a note: show the plan in plan mode before any edit; critical = 🔴 tasks only, sensitive = 🟠 too
    "Batch hint": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: when a task runs past its agent budget the note names `/batch` for a mechanical change across many files (suggested in one line; the user starts it); off: not named
    "Ultra review hint": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: after a 🔴 change closes with its reviewers passed the guide offers `/code-review ultra` (the user runs it; billed); off: no item
    "Clear hint": {"kind": "select", "options": ["pane", "chat", "off"], "default": "pane"},  # a task closed with the context past `Clear hint at` and nothing of this session running or unsettled (what the memo saves never blocks it): pane = the guide's last item names /clear (the user runs it); chat = one line under the reply; without the pane always chat
    "Weekly share": {"kind": "select", "options": ["on", "off"], "default": "on"},  # on: the pane's spend card shows each model's and the session's share of the weekly limit (week.py); off: no share, week.py never runs
    "Clear hint at": {"kind": "number", "options": [], "default": "150"},  # K tokens (`150K` reads too): the context size from which a closed task gets the clear hint; 0 or unreadable = 150
}
_SIDES = r"(?:Read|Analy[sz]e|Plan|Work|Git|Scrum|Verify|Judge|Explain)"
# The forms with a free-form name in them: no row of their own in the pane, listed as raw lines. Matched against the line without its leading `- `.
COMPLEX_FORMS = [re.compile(p, re.I) for p in (
    r"^.+?\s/\s" + _SIDES + r"\s+cap\s*=\s*\d+",  # Topic / Side cap = N
    r"^.+?\s/\s" + _SIDES + r"\s*=\s*\S",  # Topic / Side = model·effort
    r"^.+?\s/\sSession\s*=\s*\S",  # Topic / Session = model·effort (a sub session's cell for this topic)
    r"^Topic:\s*.+?=\s*T[1-4]\b",  # Topic: Name = T#
    r"^Reviewers:\s*.+?=\s*\S",  # Reviewers: <Domain | Topic> = security, tester | none
    r"^Workflow:\s*.+?=\s*\S",  # Workflow: <Domain | Topic> = Read, Work, Verify
    r"^Review:\s*.+?/\s*T[1-4]\s*=\s*\S",  # Review: <Tag> / T<n> = model·effort
    r"^Close:\s*[^=]+?\s*=\s*\S",  # Close: <name> = <rule> (a project rule the close agent judges; never run)
)]
_OVERRIDE_LINE = re.compile(r"^\s*(?:-\s*|[*+]\s+)(.+?)\s*$")


def override_lines(blocks):
    """[(line, source)] of the bullet lines of every override block, first file first."""
    return [(m.group(1), src) for src, _, txt in blocks for l in txt.splitlines() for m in [_OVERRIDE_LINE.match(l)] if m]


def simple_key(line):
    """The OVERRIDE_KEYS name a bullet line sets (also under its old name), or None (a complex form, a typo, prose)."""
    m = re.match(r"^(.+?)\s*=", line)
    name = m.group(1).strip().lower() if m else None
    return next((k for k in OVERRIDE_KEYS if name and name in (k.lower(), (OLD_KEY_NAMES.get(k) or "").lower())), None)


OFF_WORDS = ("off", "none", "0")


def topic_norm(t):
    """A topic for comparing: case and spacing ignored (`billing  cap` is `Billing Cap`)."""
    return " ".join(str(t or "").split()).casefold()


def first_word(v):
    """A value's first word, lower case, without trailing punctuation: `deny  # team rule` and `deny (strict)` read as `deny`."""
    parts = (v or "").strip().lower().split()
    return parts[0].rstrip(",;:.") if parts else ""


def select_of(key, v):
    """The option of select key `key` that the value names — the whole value or its first word (a note after it is ignored); `none` and `0`
    are `off` where `off` is an option — else None."""
    opts = OVERRIDE_KEYS[key]["options"]
    v = (v or "").strip().lower()
    for w in (v, first_word(v)):
        if w in opts:
            return w
        if w in OFF_WORDS and "off" in opts:
            return "off"
    return None


def override_known(key, v):
    """False when a file sets `key` to a value the hooks cannot read, so they use the default (the pane's editor says so)."""
    spec, w = OVERRIDE_KEYS[key], first_word(v)
    if spec["kind"] == "select":
        return select_of(key, v) is not None or (key == "Agents" and w.isdigit())
    if spec["kind"] == "number":
        if key == "Context stop":
            return context_k(w) is not None or w in OFF_WORDS
        if key == "Clear hint at":
            return bool(context_k(w))  # 0 reads as the default
        if key in ("Loop guard", "Fable takeover"):
            return bool(re.fullmatch(r"[0-9]+", w)) or w in OFF_WORDS  # `5x` is no number here: the hook uses the default
        return bool(re.match(r"\d+", w)) or (key in ("Break", "Sub sessions", "Tasks nudge") and w in OFF_WORDS)
    if spec["kind"] == "list":
        return len(re.findall(r"\d+", v or "")) >= (4 if key == "Agent budgets" else 1) or (key == "Context marks" and w in OFF_WORDS)
    if key in ("Main session", "Sub session"):
        return pick_of(v) is not None
    return True


def claude_home():
    """Where the settings files and plugins are read from: ABOFLES_CLAUDE_HOME (the hooks' own setting), else claude_config."""
    return Path(os.environ.get("ABOFLES_CLAUDE_HOME") or claude_config())


_PANE_ON = {}
PLUGIN_ROOT = Path(__file__).resolve().parents[1]  # the abofles copy these hooks run from


STARTED = {}  # {the project a session's edits moved its memo to: the folder the session began in} (load_state fills it)


def start_dir(cwd=None):
    """The folder whose settings files Claude Code loaded for this session: CLAUDE_PROJECT_DIR (set for hooks), else the one the session of the moved
    project `cwd` began in (a script run from Bash has no such variable), else `cwd`."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or STARTED.get(str(cwd)) or cwd


def pane_enabled(cwd=None):
    """pane_enabled_uncached, read once per hook process for the same claude home, plugin dirs and project: place() asks it for three things per refresh."""
    cwd = start_dir(cwd)
    key = (str(claude_home()), os.environ.get("CLAUDE_CODE_PLUGIN_DIRS", ""), str(cwd or ""))
    if key not in _PANE_ON:
        _PANE_ON[key] = pane_enabled_uncached(cwd)
    return _PANE_ON[key]


def settings_files(cwd=None):
    """The settings files whose `enabledPlugins` count, in Claude Code's order: the user's settings.json, then the project's settings.json and settings.local.json."""
    return [claude_home() / "settings.json", *([Path(cwd) / ".claude" / n for n in ("settings.json", "settings.local.json")] if cwd else [])]


def guide_keys(cwd=None):
    """{key: on} of every `abofles-guide@…` key in `enabledPlugins`, merged as Claude Code does, key by key: the user's settings.json, then the
    project's settings.json, then its settings.local.json (the later file wins). A file that cannot be read adds nothing."""
    out = {}
    for f in settings_files(cwd):
        try:
            out.update({str(k): bool(v) for k, v in (json.loads(f.read_text(encoding="utf-8")).get("enabledPlugins") or {}).items() if str(k).startswith("abofles-guide@")})
        except Exception:
            pass
    return out


def plugin_name(d):
    """The `name` in a plugin folder's manifest, or None."""
    try:
        return json.loads((Path(d) / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("name")
    except Exception:
        return None


def account_kind():
    """How these hooks were loaded when they come from the user's claude.ai account, not from a marketplace installed here: `inline` (the desktop
    app's own folder, `…/rpm/plugin_…`, passed as --plugin-dir), `synced` (a terminal's `plugins/synced/<account>/…`), else None."""
    up = PLUGIN_ROOT.parent
    if up.name == "rpm" and (up / "manifest.json").is_file():
        return "inline"
    return "synced" if up.parent.name == "synced" and up.parent.parent.name == "plugins" else None


def guide_cached(market="*"):
    """Is a copy of abofles-guide that can load in the plugin cache (of one marketplace)? An uninstall leaves the version folder there for a while, marked
    `.orphaned_at`: that one loads nowhere."""
    for d in (claude_home() / "plugins" / "cache").glob(f"{market}/abofles-guide"):
        if d.is_dir():
            versions = [v for v in d.iterdir() if v.is_dir()]
            if not versions or any(not (v / ".orphaned_at").exists() for v in versions):
                return True
    return False


def guide_row(r):
    """Does a row of the account's plugin list name abofles-guide? A directory plugin's `name` is an id there, so its display name and description count too."""
    return isinstance(r, dict) and (bool({"abofles-guide", "Abo Fles Pane"} & {str(r.get("name")), str(r.get("displayName"))})
                                    or "Companion of the Abo Fles plugin" in str(r.get("description") or ""))


def guide_copy(up):
    """What an account's plugin folder `up` holds of abofles-guide: the folder of its copy; True when it is listed but not on disk yet (the app is still
    fetching it) or nobody can tell; None when it is neither. Both layouts list the account's plugins in manifest.json; a terminal's synced folder has a
    `<folder>.meta.json` beside each copy too."""
    try:
        for d in sorted(up.iterdir()):
            if d.is_dir() and plugin_name(d) == "abofles-guide":
                return d
        listed = json_object(up / "manifest.json")
        rows = (listed or {}).get("plugins")
        return True if listed is None or any(guide_row(r) for r in (rows if isinstance(rows, list) else [])) or any(up.glob("abofles-guide*.meta.json")) else None
    except Exception:
        return True


ACCOUNT_KIND_OF = {"claude-desktop": "inline", "cli": "synced"}  # CLAUDE_CODE_ENTRYPOINT -> the layout that surface loads the account's plugins from


def account_folders():
    """[(kind, folder, mine)] where plugins of the user's claude.ai account may be on this machine, wherever this abofles runs from:
    `inline` = the desktop app's `…/local-agent-mode-sessions/<account>/<organization>/rpm`, `synced` = the terminal's `plugins/synced/<organization>_<account>`.
    `mine`: True = the current account's (these hooks run from it, account_kind, or the app names the account in its variables; then it is the only one listed),
    False = the current account is known and this is not it, None = nobody can tell."""
    if account_kind():
        return [(account_kind(), PLUGIN_ROOT.parent, True)]
    out = []
    for base, kind, pat in [*((d.parent / "local-agent-mode-sessions", "inline", "*/*/rpm") for d in APP_SESSION_DIRS), (claude_home() / "plugins" / "synced", "synced", "*")]:
        try:
            out += [(kind, d) for d in sorted(base.glob(pat)) if d.is_dir() and (kind == "synced" or (d / "manifest.json").is_file())]
        except Exception:
            pass
    acct, org = (os.environ.get(f"CLAUDE_CODE_{k}_UUID") for k in ("ACCOUNT", "ORGANIZATION"))
    if not acct:
        return [(k, d, None) for k, d in out]
    here = ACCOUNT_KIND_OF.get(os.environ.get("CLAUDE_CODE_ENTRYPOINT"))
    mine = next(((k, d, True) for k, d in out if k == here and (d.name == f"{org}_{acct}" if k == "synced" else d.parts[-3:-1] == (acct, org))), None)
    return [mine] if mine else [(k, d, False) for k, d in out]


def guide_account(cwd=None):
    """The account's copy of abofles-guide: its folder when it loads here; "off" when it would, but its own key (`abofles-guide@inline`,
    `abofles-guide@synced`) is false; "maybe" when there is, or will be, one and nobody can tell that it loads here (still being fetched, another
    account's, the other surface's); None when no account has it. With the current account not known, it loads here only when every account's folder of this surface has it."""
    here = account_kind() or ACCOUNT_KIND_OF.get(os.environ.get("CLAUDE_CODE_ENTRYPOINT"))
    found = [(kind, mine, guide_copy(up)) for kind, up, mine in account_folders()]
    loads = [c for kind, mine, c in found if kind == here and mine is not False]
    if loads and all(isinstance(c, Path) for c in loads):
        return "off" if guide_keys(cwd).get(f"abofles-guide@{here}") is False else loads[0]
    return "maybe" if any(c for _, _, c in found) else None


def guide_folder(cwd=None):
    """The folder of an abofles-guide that loads with no marketplace key: the account's copy (guide_account), also when this abofles comes from a
    marketplace or a local folder, or one that CLAUDE_CODE_PLUGIN_DIRS names. None when there is none, or when its own key is false."""
    own = guide_account(cwd)
    if isinstance(own, Path):
        return own
    if guide_keys(cwd).get("abofles-guide@inline") is not False:
        for d in os.environ.get("CLAUDE_CODE_PLUGIN_DIRS", "").split(os.pathsep):
            for p in (Path(d), Path(d) / "abofles-guide") if d else ():
                try:
                    if "abofles-guide" in p.name and p.is_dir():
                        return p
                except OSError:  # a folder this user may not search
                    pass
    return None


def guide_installed(key):
    """Can the marketplace copy `key` (abofles-guide@<marketplace>) load here: an install record, its cache folder, or a marketplace added from a local
    folder (its plugins load with no install). A project's settings may enable a plugin nobody installed on this machine."""
    home, market = claude_home() / "plugins", key.partition("@")[2]
    def read(name):
        try:
            d = json.loads((home / name).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    rec, mk = read("installed_plugins.json").get("plugins"), read("known_marketplaces.json").get(market)
    src = mk.get("source") if isinstance(mk, dict) else None
    try:
        return bool(isinstance(rec, dict) and rec.get(key) or isinstance(src, dict) and src.get("source") == "directory" or guide_cached(market))
    except OSError:
        return False


def pane_enabled_uncached(cwd=None):
    """Is the abofles-guide mod (the Abo Fles pane) on, from any source? On when ANY copy loads: a marketplace key (`abofles-guide@…`, guide_keys) that is
    true (one that only the project's files set needs the plugin installed here: guide_installed), or a copy that needs no key (guide_folder). A false key
    turns off its own copy only. With no `abofles-guide@…` key in any settings file, a copy in the plugin cache (guide_cached) counts as on."""
    keys, user = guide_keys(cwd), guide_keys()
    if any(v and k.partition("@")[2] not in ("inline", "synced") and (user.get(k) or guide_installed(k)) for k, v in keys.items()) or guide_folder(cwd):
        return True
    try:
        return not keys and guide_cached()
    except Exception:
        return False


NOTICE_ENTRYPOINTS = ("claude-desktop", "cli")  # where the pane can be drawn: the desktop app's Code tab and the terminal


def notice_surface():
    """May the pane notice speak here? Only in the desktop app's Code tab and the terminal (CLAUDE_CODE_ENTRYPOINT), never in Cowork or a remote session.
    Anything unknown (the SDK, an editor, no variable at all) is a no: the pane could not show there."""
    on = lambda k: (os.environ.get(k) or "").strip().lower() not in ("", "0", "false")
    return os.environ.get("CLAUDE_CODE_ENTRYPOINT") in NOTICE_ENTRYPOINTS and not on("CLAUDE_CODE_IS_COWORK") and not on("CLAUDE_CODE_REMOTE")


def notice_by(root):
    """Who shows the pane notice, by `Pane notice by`: `reply` (Claude, at the end of its first reply), `hook` (a hook message) or `both`. `auto` is `reply` in
    the desktop app, which folds a hook message under "Claude Code notice", and `hook` everywhere else."""
    by = select_override(root, "Pane notice by")
    if by != "auto":
        return by
    return "reply" if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop" else "hook"


def json_object(f):
    """The JSON object in file `f`; {} when there is no such file; None when it is there and cannot be read as one."""
    try:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except Exception:
        return None


def settings_unread(cwd=None):
    """True when a file that says whether the pane is on (settings_files, installed_plugins.json) is there but holds no JSON object: a half-written save, a typo."""
    return any(json_object(f) is None for f in [*settings_files(cwd), claude_home() / "plugins" / "installed_plugins.json"])


def flag_guide(cwd=None):
    """May this terminal session have loaded the pane with `claude --plugin-dir` or `--plugin-url`? No settings file or variable says so, only the command
    line of the process that runs these hooks (CLAUDE_PID): a copy in a folder it names, a .zip, a URL or a path that cannot be followed is a yes. A command
    line that cannot be read is a no (on Windows nothing quick reads one, and the flag is rare). The desktop app starts its sessions itself, with no such flag.
    One `ps`: call it last."""
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "cli":
        return False
    try:
        pid = str(int(os.environ.get("CLAUDE_PID") or ""))
        raw = Path("/proc", pid, "cmdline")
        line = (raw.read_bytes().decode("utf-8", "replace").rstrip("\0").replace("\0", " ") if raw.exists() else
                subprocess.run(["ps", "-ww", "-o", "command=", "-p", pid], capture_output=True, text=True, timeout=2).stdout).strip()
    except Exception:
        return False
    if re.search(r"\s--plugin-url[\s=]", line):
        return True
    for v in re.findall(r"\s--plugin-dir[\s=]+(.+?)(?=\s+-|$)", line, re.S):  # `ps` does not quote: a value runs to the next flag
        d = Path(cwd or ".") / os.path.expanduser(v)
        d = d if d.exists() else Path(cwd or ".") / os.path.expanduser(v.split()[0])  # a prompt after the path
        try:
            if not d.is_dir() or "abofles-guide" in (d.resolve().name, plugin_name(d)) or any(plugin_name(x) == "abofles-guide" for x in d.iterdir() if x.is_dir()):
                return True
        except OSError:
            return True
    return False


def pane_state(cwd=None):
    """on | off | missing | unknown: `off` = the plugin is on this machine (an install record, a live cache copy, the account's copy) and a false
    `abofles-guide@…` key keeps it from loading; `missing` = no trace of it here, whatever a shared project's settings say. Whatever cannot be read, is still on
    its way, is another account's, came by a flag (flag_guide) or fits neither is `unknown`: the notice then says nothing."""
    cwd = start_dir(cwd)
    if pane_enabled_uncached(cwd):
        return "on"
    account = guide_account(cwd)
    if settings_unread(cwd) or account == "maybe":
        return "unknown"
    rec = (json_object(claude_home() / "plugins" / "installed_plugins.json") or {}).get("plugins")
    try:
        here = account == "off" or guide_cached() or any(v and str(k).startswith("abofles-guide@") for k, v in (rec.items() if isinstance(rec, dict) else ()))
    except Exception:
        return "unknown"
    if here and False not in guide_keys(cwd).values() or flag_guide(cwd):
        return "unknown"
    return "off" if here else "missing"


PLACE_KEYS = {"spawns": "Agents place"}  # the payload still says `spawns`: state files and the mod's older builds read that name
PLACE_VALUES = {"guide": ("pane", "band"), "running": ("pane", "off"), "tasks": ("pane", "off"), "close": ("pane", "chat", "off")}


def place(cwd, what):
    """Where a thing is shown: `guide` -> pane | band, `resume`, `agents` and `receipt` -> pane | output, `running` and `tasks` -> pane | off,
    `close` -> pane | chat | off (`- Guide place = …` in the override block; default and any unknown value: pane). Without the abofles-guide mod
    there is no pane: guide -> band, running and tasks -> off, close -> chat (off when the line says off), the rest -> output."""
    v = first_word(override_value(cwd, PLACE_KEYS.get(what) or f"{what.capitalize()} place")) or "pane"
    if not pane_enabled(cwd):
        if what == "close":
            return "off" if v == "off" else "chat"
        return "band" if what == "guide" else "off" if what in ("running", "tasks") else "output"
    return v if v in PLACE_VALUES.get(what, ("pane", "output")) else "pane"


def session_cap(cwd):
    """`- Session cap = N`, or None."""
    v = override_value(cwd, "Session cap")
    m = re.match(r"(\d+)", v or "")
    return int(m.group(1)) if m else None


def session_spent(session_id):
    """Units of this session's agents in its ledger (a sub session's row is no agent); 0 when it cannot be read."""
    try:
        rows = [json.loads(l) for l in ledger_path(session_id).read_text().splitlines() if l.strip()]
        return sum(units(r.get("model"), r.get("effort")) for r in rows if r.get("side") != "Session")
    except Exception:
        return 0


def session_cap_deny(cwd, st, sid):
    """The deny text once the session cap was passed and already warned (post) at this cap value, else None. A raised cap warns again first."""
    cap = session_cap(cwd)
    if not cap or st.get("session_cap_warned") != cap:
        return None
    spent = session_spent(sid)
    if spent <= cap:
        return None
    return (f"abofles: session cap {cap} units passed (now {spent:.0f}) and was already warned — ask the user before any more agents; "
            "they raise `- Session cap = N` in the overrides to go on.")


def pace(cwd):
    """`- Pace = fast | normal` (default normal). Fast trades some control for speed: the direct-read guard speaks at
    8/16/32/64 instead of 4/8/16/32, 🟢 Minor and 🟡 Normal questions skip the Judge, and the receipt is the one-line form
    unless `Receipt` says otherwise. Hooks themselves cost ~20–30 ms per tool call in either pace."""
    v = (override_value(cwd, "Pace") or os.environ.get("ABOFLES_PACE") or "normal").strip().lower()
    return "fast" if v.startswith("fast") else "normal"


GUARD_MARKS = {"normal": (4, 8, 16, 32), "fast": (8, 16, 32, 64)}


def receipt_mode(cwd):
    """`- Receipt = full | short | savings <N> | off` (project, then user CLAUDE.md, then $ABOFLES_RECEIPT; `Pace = fast`
    makes `short` the default). Returns (mode, threshold%). Unknown values fall back to full."""
    v = (override_value(cwd, "Receipt") or os.environ.get("ABOFLES_RECEIPT") or ("short" if pace(cwd) == "fast" else "full")).strip().lower()
    m = re.match(r"(full|short|savings|off)\b\s*(\d+)?", v)
    if not m:
        return "full", 0
    return m.group(1), (int(m.group(2) or 30) if m.group(1) == "savings" else 0)


def fmt_units(u):
    return f"{u:.1f}".rstrip("0").rstrip(".") if u < 10 else f"{u:,.0f}"


def task_saving(st):
    """Saving % of this task: real dollars when the transcripts gave usage, else the unit estimate."""
    if st.get("task_tokens"):
        u, b = st.get("task_usd", 0.0), st.get("task_base_usd", 0.0)
    else:
        u, b = st.get("task_units", 0.0), st.get("task_base", 0.0)
    return round(100 * (1 - u / b)) if b else 0


def receipt_header(st):
    """The receipt's first line, computed from this task's agents — the model copies it, never computes it.
    Real tokens and dollars from the subagent transcripts; the unit estimate only when no transcript was found."""
    pct = task_saving(st)
    bms = st.get("task_base_models") or []
    base_model = bms[0] if len(bms) == 1 else st.get("main_model") or "opus"  # the model this task's base was priced at
    if st.get("task_tokens"):
        cost, base = st.get("task_usd", 0.0), st.get("task_base_usd", 0.0)
        s = saving_text(cost, base, header=True)
        k = st.get("task_unpriced", 0)
        tail = f" · {k} unpriced" if k else ""
        r = st.get("running_bg", 0)
        tail += f" · {r} running" if r else ""
        top = st.get("task_top") or {}
        if cost and top.get("usd", 0) / cost >= 0.5 and st.get("spawns_since_receipt", 0) >= 2:
            tail += f" · largest: {top['what']} {fmt_usd(top['usd'])} ({round(100 * top['usd'] / cost)}%)"
        if not work_spawns(st):
            return f"🧾 **{spawn_word(st)} · {fmt_tokens(st['task_tokens'])} Tokens · {fmt_usd(cost)}** (gate runs only, no routing saving to show){tail}"
        vs = label(base_model) if len(bms) <= 1 else "each agent's main model"
        return f"🧾 **{spawn_word(st)} · {fmt_tokens(st['task_tokens'])} Tokens · {fmt_usd(cost)} · {s}** vs {vs}{tail}"
    s = saving_text(0, 0, header=True, money=False, pct=pct)
    return f"🧾 **{spawn_word(st)} · {fmt_units(st.get('task_units', 0.0))} u · {s}** vs {label(base_model, st.get('effort') or 'high')}"


def spawn_word(st):
    """`4 Agents` — work agents only; the question-gate's Judge/Explainer runs and the memo agent's runs are named apart: `4 Agents + 2 gate + 1 memo`."""
    n, g, mm = work_spawns(st), st.get("task_judges", 0), st.get("task_memo", 0)
    return f"{n} Agent{'' if n == 1 else 's'}" + (f" + {g} gate" if g else "") + (f" + {mm} memo" if mm else "")


def work_spawns(st):
    return max(0, st.get("spawns_since_receipt", 0) - st.get("task_judges", 0))


def budget_used(st):
    """Agents that count against the task budget: work agents since the user's last gate answer (a new answer restarts the count)."""
    return max(0, work_spawns(st) - st.get("budget_base", 0))


RECEIPT_FULL = ("Receipt at task end — plain markdown, no code block:\n"
                "{header}\n- `done` → <what changed, files>\n- `why` → <the reason or rule>\n"
                "- `check` → <command → decisive result>\n- `open` → <follow-ups: partial, low, ATTENTION, open FAIL, owner decisions — or none>{guide}\n"
                "A field with 2+ items: nothing after the arrow, one indented `  - <item>` sub-bullet per item, never a long `;` line.")
RECEIPT_SHORT = "Receipt at task end — one plain-markdown line: {header} · open: <follow-ups or none>{guide_short}"
# `Receipt place = pane` (the default with the abofles-guide mod): the receipt is recorded by one command, not printed — the chat keeps
# one collapsed command row, the pane (Resume › Last receipts) and the memo get it all. The Stop hook reads it back (receipt_saved).
RECEIPT_RECORD = ("Receipt at task end — record it, do NOT print it in the chat (Receipt place = pane: it shows in the Abo Fles pane). "
                  "Run this one command, then end the turn with one short plain sentence:\n"
                  "{cmd} <<'EOF'\n{body}\nEOF")

# the same on an agent's hand-back: the task may have steps left, so it never says to stop there
RECEIPT_RECORD_SOFT = ("Receipt at task end — when this task is done, record the receipt, do NOT print it in the chat (Receipt place = pane: it shows in the "
                       "Abo Fles pane): run this one command, then one short plain sentence. More to run: carry on, and record it at the end.\n"
                       "{cmd} <<'EOF'\n{body}\nEOF")


def receipt_decision(cwd, st, sid="", soft=False):
    """(kind, instruction) for this task: kind is full, short or skip. With `Receipt place = pane` the instruction asks for the same
    receipt recorded by `memo.py receipt` (stdin) instead of printed; `soft` (an agent's hand-back): once the task is done."""
    mode, thr = receipt_mode(cwd)
    header = receipt_header(st)
    if mode == "off" or (mode == "savings" and task_saving(st) < thr):
        why = "receipts are off" if mode == "off" else f"saving {task_saving(st)}% is under the {thr}% bar"
        return "skip", f"abofles: no receipt for this task ({why}). Still name any open follow-up (partial, low, ATTENTION, open FAIL) in prose."
    g = (st.get("guide") or {}).get("line") if guide_on(cwd) else ""
    if mode == "short":
        kind, text = "short", RECEIPT_SHORT.format(header=header, guide_short=f" · {g}" if g else "")
    else:
        kind, text = "full", RECEIPT_FULL.format(header=header, guide=f"\n- `next` → {g} (copy as given)" if g else "")
    if place(cwd, "receipt") == "pane":
        body = text.split("\n", 1)[1] if "\n" in text else text.split(": ", 1)[1]  # the receipt lines, without their print instruction
        body = "\n".join(l for l in body.splitlines() if not l.startswith("A field with 2+"))
        cmd = shell_cmd("memo.py", "receipt", *(["--session", sid] if sid else []))
        text = (RECEIPT_RECORD_SOFT if soft else RECEIPT_RECORD).format(cmd=cmd, body=body) + "\nA field with 2+ items: nothing after the arrow, one indented `  - <item>` sub-bullet per item."
    return kind, "abofles: " + text


def reset_task(st):
    st["task_started"] = int(time.time())
    st["task_seq"] = (st.get("task_seq") or 0) + 1  # tells two tasks of the same second apart (the review gate refuses once per task)
    st["spawns_since_receipt"] = 0
    st["task_units"] = 0.0
    st["task_base"] = 0.0
    st["task_tokens"] = 0
    st["task_usd"] = 0.0
    st["task_base_usd"] = 0.0
    st["task_base_models"] = []
    st["task_unpriced"] = 0
    st["task_top"] = None
    st["task_tier_max"] = 0
    st["task_judges"] = 0
    st["task_memo"] = 0  # memo-agent spawns of this task (named apart in the header; they take no budget and demand no receipt)
    st["main_hint"] = None  # the `main: suggest …` line of this task, for the guide band
    st["main_tier"] = None
    st["budget_base"] = 0
    st["budget_raise"] = {"extra": 0, "n": 0, "log": []}
    st["asked"] = []  # questions this task asked (a reworded re-ask needs no second judge)
    st["asked_full"] = []  # their whole boxes (qgate's re-ask check): a later task's question is no re-ask of this one's, and ~30 KB is not carried on
    st["inflight"] = 0
    st["inflight_bg"] = 0
    st["inflight_ids"] = {}
    st["judge_ok"] = 0  # an unlock not used by a question does not carry into the next task
    st["connector_free"] = 0  # fetch-by-key connector reads that were free in this task
    st["guard_task_warned"] = False  # the direct-read guard speaks once per task
    st.pop("budget_ask_ts", None)
    explain_clear(st)
    if st.get("gate") == "task":  # a per-task answer expires with the task; auto/off stay for the session
        st["gate"], st["task_budget"], st["task_parallel"] = None, None, None


def close_task(st, why):
    """End the task — only a printed receipt (or the next real prompt, when no receipt is wanted) calls this. A spent
    nudge, a question to the user or a compact leave the task open. `why`: receipt, prompt or session (a new session or /clear). A Judge's round with
    questions still to ask goes on into the next task (its Explainer may reply after the receipt), once: never a spent round, never over two tasks.
    A receipt keeps the user's Fable request until their next message (fable_hear: the next receipt may close one step of the job); any other end drops it."""
    left = why != "session" and not st.get("judged_carry") and gate_remaining(st)
    reset_task(st)
    st.pop("fable_take", None)  # the Fable takeover's counts are the task's
    if left:
        st["judged_ts"], st["judged_carry"] = st["task_started"], True
    st.pop("receipt_owed", None)
    st.pop("close_on_prompt", None)
    if why == "receipt":
        st["fable_end"] = time.time()
    else:
        st.pop("fable_user", None)
        st.pop("fable_end", None)
        st.pop("fable_wf", None)  # the Fable workflow lives as long as the request it was offered on


FABLE_WF_MODELS = {"Read": "sonnet", "Analyse": "fable", "Plan": "fable", "Work": "opus", "Verify": "opus", "Review": "opus", "Approve": "fable"}  # workflow.json's fable_workflow, when it has none


def fable_wf_model(side):
    """The model the Fable workflow gives a side (workflow.json `fable_workflow`, else FABLE_WF_MODELS): every reviewer tag, Tester included, is
    Review. None for a side the workflow does not name (Git, Scrum, Judge, Explain, Session)."""
    side = "Review" if side in REVIEW_SIDES.values() else side
    models = (workflow_table().get("fable_workflow") or {}).get("models")
    return (models if isinstance(models, dict) and models else FABLE_WF_MODELS).get(side) or FABLE_WF_MODELS.get(side)


CONTEXT_MARKS = (500, 600, 700, 750, 800, 850, 900, 950)  # thousands of tokens: each one warns
CONTEXT_STOP = 500  # thousands of tokens: where the watch stops the work (Context stop)


def context_marks(cwd):
    """`- Context marks = 100, 150, 180` (thousands of tokens; `500K` and `1M` read too) in the override block, else the defaults. 0 is no mark;
    `off` (or only `0`) is no warning mark at all. A `Context stop = N` is a mark too, so the watch speaks when N is passed even when no warning mark is there."""
    v = override_value(cwd, "Context marks")
    nums = {int(n) * (1000 if u.lower() == "m" else 1) for n, u in re.findall(r"(\d+)\s*([kKmM]?)", v or "")}
    off = first_word(v) in OFF_WORDS or (nums and not nums - {0})  # `off` or `0`: no warning marks at all (the Context stop still speaks)
    marks = set() if off else (nums - {0}) or set(CONTEXT_MARKS)
    stop = context_stop(cwd)
    return tuple(sorted(marks | ({stop} if stop else set())))


def context_stop(cwd):
    """`- Context stop = N | off`, the context size (K tokens; `1.5M` reads too, a bare number from 10000 up is tokens) where the watch stops the work, once: the block is the turn's
    last output and no new work starts. Every Context mark only warns and the work goes on, under N and above it. Unset or unreadable:
    CONTEXT_STOP. Returns N, or None for `off` (no stop at all)."""
    w = first_word(override_value(cwd, "Context stop"))
    if w in OFF_WORDS:
        return None
    k = context_k(w)
    return CONTEXT_STOP if k is None else k


def context_k(w):
    """A context size word in K tokens: `650` and `650K` = 650, `1.5M` = 1500, a bare number from 10000 up is tokens (`600000` = 600); else None."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([km]?)", (w or "").strip().lower())
    if not m or ("." in m.group(1) and not m.group(2)):
        return None  # a bare decimal (`1.5`) names no unit: unreadable, as the editor refuses it
    n = float(m.group(1))
    n = n * 1000 if m.group(2) == "m" else n / 1000 if not m.group(2) and n >= 10000 else n
    return int(round(n))


CLEAR_HINT_AT = 150  # K tokens: a task that closes at or past this context size gets the clear hint (Clear hint at)


def clear_hint_at(cwd):
    """`- Clear hint at = N` (K tokens; `150K` reads too, as context_k reads it): the context size from which a closed task gets the clear hint.
    Unset, 0 or unreadable: CLEAR_HINT_AT."""
    return context_k(first_word(override_value(cwd, "Clear hint at"))) or CLEAR_HINT_AT


def clear_hint_place(cwd):
    """Where the clear hint shows: `off`; `pane` (the guide's last item) when `Clear hint = pane` and the pane shows the guide; else `chat` (one line
    the Stop hook shows under the reply)."""
    v = select_override(cwd, "Clear hint")
    if v == "off":
        return "off"
    return "pane" if v == "pane" and pane_enabled(cwd) and guide_on(cwd) else "chat"


def context_stops(cwd, mark):
    """Whether passing `mark` (K tokens) stops the work — only the Context stop mark does — or only warns."""
    return mark == context_stop(cwd)


GUIDE_WARNED_FROM = (0, 19, 0)  # the first abofles-guide that shows a passed context mark (guide data ctx.warned)


def guide_mod_warns(st, cwd=None):
    """True when the abofles-guide mod this session loaded shows a passed context mark: Claude Code's install record names GUIDE_WARNED_FROM or newer,
    installed before this session's process started (st agents_at: a session open during an update keeps the older mod until a restart). A mod that
    loads with no marketplace (guide_folder) has no record: its own plugin.json says. Anything unknown is False: the chat warns, as before."""
    new = lambda v: bool(v) and tuple(int(n) for n in re.findall(r"\d+", str(v))[:3]) >= GUIDE_WARNED_FROM
    try:
        own = guide_folder(start_dir(cwd))
        if own and (own / ".claude-plugin" / "plugin.json").exists():
            return new(json.loads((own / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version"))
        rows = [r for k, v in (json.loads(INSTALLED_PLUGINS.read_text()).get("plugins") or {}).items() if k.startswith("abofles-guide@") for r in v]
        return bool(rows and st.get("agents_at")) and all(new(r.get("version")) and entry_ts({"timestamp": r.get("lastUpdated") or r.get("installedAt")}) <= st["agents_at"] for r in rows)
    except Exception:
        return False


def context_warn(cwd, st):
    """Where a warn-only context mark shows: `pane` (a line in the Abo Fles pane and its band, no Stop block) or `chat` (the block). `chat` too when
    nothing would show it: the abofles-guide mod is off, unknown or too old (guide_mod_warns), or `Guide = off` (the line is part of the guide's data)."""
    return select_override(cwd, "Context warn") if pane_enabled(cwd) and guide_on(cwd) and guide_mod_warns(st, cwd) else "chat"


def context_warned(cwd, st, tokens):
    """The warn-only mark (K) the pane's Context line names, or None: `Context warn = chat`, no mark passed, the stop mark (the chat said it), or a
    context that a compact made smaller than the mark."""
    w = st.get("context_warned_at") or 0
    return w if w and tokens >= w * 1000 and not context_stops(cwd, w) and context_warn(cwd, st) == "pane" else None


# ── Guide: what to do next, computed from the ledger, the memo, the state and the context size ───────────────
EFFORT_ORDER = ("low", "medium", "high", "xhigh", "max")
MODEL_ORDER = ("haiku", "sonnet", "opus", "fable")


def guide_on(cwd):
    return select_of("Guide", override_value(cwd, "Guide")) != "off"


def next_setting(model, effort, side, tier=None, fable=False):
    """Step 4, one step: +1 effort on the same model up to xhigh, then the next model at medium (fable only for Analyse/Plan).
    The top is opus·xhigh for Work/Verify/Read (opus·max only on T4) and fable·xhigh for Analyse/Plan (max only on T4);
    `fable`: the user asked for Fable (Fable by request), so every side goes on to fable like Analyse/Plan.
    (None, None) = no further step: stop and report."""
    m, e = (model or "opus"), (effort or "medium")
    deep = side in ("Analyse", "Plan") or fable
    if e in EFFORT_ORDER[:3]:
        return m, EFFORT_ORDER[EFFORT_ORDER.index(e) + 1]
    i = MODEL_ORDER.index(m) if m in MODEL_ORDER else 2
    if i < 3 and not (i == 2 and not deep):
        return MODEL_ORDER[i + 1], "medium"
    if tier == 4 and e == "xhigh" and m == ("fable" if deep else "opus"):
        return m, "max"
    return None, None


SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"


def script_cmd(script, *args):
    """The same command as shell_cmd, as a real argv list (the band runs it with process.run): bash, the scripts/py launcher, the script."""
    return ["bash", posix(SCRIPTS_DIR / "py"), posix(SCRIPTS_DIR / script), *[str(a) for a in args]]


def shell_cmd(script, *args):
    """The command the model runs in its Bash tool for a plugin script: through scripts/py, which picks python3, python
    or `py -3` (Windows often has no python3) and turns on UTF-8 mode. Forward slashes: Git Bash on Windows takes them.
    Any `args` are appended shell-quoted."""
    return " ".join([f'bash "{posix(SCRIPTS_DIR / "py")}" "{posix(SCRIPTS_DIR / script)}"', *[shlex.quote(str(a)) for a in args]])


def guide_item(p, text, fill, recheck=None, id=""):
    """One row of the guide: priority emoji, the text, the prompt the band's Use button fills, the prompt that re-checks it
    first (or None), and a stable `id` (`fail:<agent>`, `esc:<agent>`, `dec:<n>`, `old:<count>`, `ask`, `bg:<agent|count>`, `ctx:<mark>`,
    `memo-age`, `budget`, `next`, `clear:<100K step>`) the band keys its buttons and dismissals on. The recheck is the only way to settle an item:
    Claude verifies it, then resolves it with the evidence as the trace. `resolve` / `unresolve` stay in the dict as None so
    an older band draws no Resolve button."""
    return {"id": id, "p": p, "text": text, "fill": fill, "resolve": None, "recheck": recheck, "unresolve": None}


def plan_step_now(plan):
    """`step 2 of 4: <text>` of an open task list: the step in progress, else the first pending one; '' with no open list."""
    if not plan_live(plan):
        return ""
    its = [x for x in plan.get("items") or [] if isinstance(x, dict)]
    cur = next((i for w in ("in_progress", "pending") for i, x in enumerate(its) if x.get("status") == w), None)
    return f"step {cur + 1} of {len(its)}: {its[cur].get('content') or '?'}" if cur is not None else ""


def guide_items(root, st, sid, scope=None):
    """The ladder as [(emoji, text)] — the plain form for the CLI, the receipt and the resume block."""
    return [(i["p"], i["text"]) for i in guide_entries(root, st, sid, scope=scope)]


def context_state(root, st):
    """(tokens, next mark in K or None when past the last) of the session transcript, or (None, None) when unknown."""
    tp = st.get("transcript_path") or ""
    tk = context_tokens(tp) if tp else None
    if tk is None or tk == st.get("ctx_precompact"):  # unknown, or still the usage from before a compact whose boundary row is not written yet
        return None, None
    return tk, next((m for m in context_marks(root) if m * 1000 > tk), None)


def guide_entries(root, st, sid, ctx_state=None, scope=None, rows=None):
    """The ladder, first match highest: open FAIL/ATTENTION → unasked judged question → owner decisions and open items → unescalated
    partial/low → saved items older than `Recheck after` days → background running → context/memo hygiene → budget → the memo's Next. Returns guide_item dicts.
    `ctx_state` = a context_state() result the caller already has (one transcript tail read per refresh); `rows` = the ledger rows, likewise."""
    items = []
    if rows is None:
        rows = ledger_rows(sid)
    started = st.get("task_started", 0) or int(time.time()) - GUIDE_WINDOW  # no task start known: the last few hours
    # 1. a verifier FAIL or ATTENTION of this task not closed by a later PASS on the same topic (earlier tasks closed
    #    with their receipt; /abofles:status --resolve <id> closes one by hand)
    for i, r in enumerate(rows):
        if r.get("resolved") or r.get("ts", 0) < started:
            continue
        later_pass = any(x.get("verdict") == "PASS" and topic_norm(x.get("topic")) == topic_norm(r.get("topic")) for x in rows[i + 1:])
        topic, aid = r.get("topic") or r.get("side"), row_ref(r)
        resolve_cmd = shell_cmd("status.py", "--resolve", aid, "--session", sid)  # the exact command the fill and the recheck both name
        def recheck(what, task="run only the failed criterion's check", tk=0):  # no blind resolve for a FAIL/ATTENTION: re-check first, resolve with the evidence as the trace
            if not aid:
                return None
            return (f"abofles: re-check the {what} on {topic} (agent {aid}): {task} (main session when ≤ 3 calls, else a {'fresh Approve agent' if tk else 'Verify agent at −1 effort'}). "
                    f"If it passes, resolve it: `{resolve_cmd} --trace \"re-checked: <evidence>\"`; if it fails, {'a Work agent on fable fixes it (Fable takeover)' if tk else 'fix it first'}.")
        if r.get("verdict") == "FAIL" and not later_pass:
            tk = takeover_n(st, root, r.get("topic"))  # Fable takeover: Fable does this fix, not the main session
            items.append(guide_item("🔴", f"open FAIL · {topic}: Fable takeover — fix with a Work agent on fable, then a fresh Approve" if tk else
                                    f"open FAIL · {topic}: fix it (main session when ≤ 3 calls), re-verify only the failed criterion",
                                    (f"abofles: open FAIL on {topic} (agent {aid or '?'}) — Fable takeover: a Work agent on fable fixes it and runs the tests, no Verify round, then a fresh Approve agent. " if tk else
                                     f"abofles: open FAIL on {topic} (agent {aid or '?'}) — fix it in the main session when ≤ 3 calls, then re-verify only the failed criterion. ") +
                                    f"If it is already fixed, re-check it first and resolve it only with `{resolve_cmd} --trace \"re-checked: <evidence>\"`.", recheck=recheck("open FAIL", tk=tk), id=f"fail:{aid or topic}"))
        elif r.get("attention"):  # a PASS settles a FAIL, never an ATTENTION: it waits for its resolve (open_problem_rows)
            items.append(guide_item("🔴", f"ATTENTION · {topic}: show it to the user before closing the task",
                                    f"abofles: open ATTENTION on {topic} (agent {aid or '?'}) — show it to the user before closing the task and say how it is handled. "
                                    f"If it is already handled, re-check it first and resolve it only with `{resolve_cmd} --trace \"re-checked: <evidence>\"`.", recheck=recheck("ATTENTION", "confirm it is handled"), id=f"fail:{aid or topic}"))
    # 1b. FAILs and ATTENTIONs of earlier tasks nobody settled: a receipt closes its task, not them (the pane's Open FAIL counts them)
    older = [r for r in open_problem_rows(rows, session_since(st)) if (r.get("ts") or 0) < started]
    if older:
        n_f = sum(1 for r in older if r.get("verdict") == "FAIL")
        what = " and ".join(x for x in (f"{n_f} open FAIL{'s' if n_f > 1 else ''}" if n_f else "", f"{len(older) - n_f} open ATTENTION" if len(older) > n_f else "") if x)
        cmd = lambda r: shell_cmd("status.py", "--resolve", row_ref(r), "--session", sid)  # a row with no agent id: by its stamp
        fills = [f"{'FAIL' if r.get('verdict') == 'FAIL' else 'ATTENTION'} on {r.get('topic') or r.get('side') or '?'} (agent {row_ref(r)}): `{cmd(r)} --trace \"re-checked: <evidence>\"`" for r in older[:NEEDS_FILL_MAX]]
        items.append(guide_item("🟠", f"{what} from earlier tasks — re-check {'them' if len(older) > 1 else 'it'}",
                                f"abofles: {what} from earlier tasks of this session {'are' if len(older) > 1 else 'is'} not settled. Re-check each (only the failed criterion): when it passes now, resolve it with the evidence; when it still fails, fix it first. "
                                + " ".join(f"{i}) {x}." for i, x in enumerate(fills, 1)) + (f" +{len(older) - NEEDS_FILL_MAX} more — run this again after these" if len(older) > NEEDS_FILL_MAX else ""),
                                id=f"oldfail:{len(older)}"))
    # 2. a judged question nobody asked
    if unlock_live(st, rows, time.time()) and (time.time() - st.get("gate_wait_ts", 0)) > GATE_WAIT:
        items.append(guide_item("🟠", "a judged question is unasked — AskUserQuestion now (QUESTION + WHY in the box, options as cards)",
                                "abofles: the judged question is still unasked — ask it now with AskUserQuestion.", id="ask"))
    # 3. owner decisions open in the memo (by scope: session = this session's items, all = other projects counted too)
    scope = scope if scope in SCOPES else resume_scope(root)[0]
    try:
        all_need = memo_read(root)["Needs you"].splitlines()
        need, other_need = need_split([l for l in all_need if need_open(l)], sid, root, scope)  # no needs_shown here: a guide refresh is no list the model saw
    except Exception:
        need, other_need = [], []
    days = number_override(root, "Recheck after", zero=True)
    old = [l for l in need + other_need if need_old(l, days) and (l in need or not need_tag_of(l)[0])]  # it may be done by now: never a decision to ask about, an item of its own (4c); an untagged one is nobody's, so it is checked here too
    need, other_need = ([l for l in ls if l not in old] for ls in (need, other_need))
    if need:  # only this session's items (and the project's untagged ones) become instructions; another session's are counted, never filled
        first = NEED_TAIL_RE.sub("", re.sub(r"^(\d+)\. \[ \] \S+ \S+ · ", r"\1) ", need[0]))
        mnum = re.match(r"\d+", need[0].strip())
        num = mnum.group(0) if mnum else ""
        body = clip(need_text(need[0]), 140).rstrip(".!?")
        org = need_origin(need[0])
        kind = need_kind(need[0])
        n_dec = sum(1 for l in need if need_kind(l) == "owner decision")
        plural = "s" if len(need) > 1 else ""
        what = (f"{len(need)} owner decision{plural} open — ask (judge first)" if n_dec == len(need) else
                f"{len(need)} open item{plural}" + (f", {n_dec} of them owner decision{'s' if n_dec > 1 else ''}" if n_dec else "") + " — check first, ask only what is still open")
        dec_cmd = shell_cmd("memo.py", "resolve", "#" + need_id(need[0]), "--session", sid) if num else ""  # by its stable id: the number can change before the command runs
        head = f"abofles: {kind} {num} is open: {body}" + (f" (from {org})" if org else "") + ". "
        check = (f"Re-check it first: look at code, docs, git, PRs and tests for whether it is already settled; if it is, resolve it with `{dec_cmd} --trace \"re-checked: <evidence>\"`. "
                 "If only the user can settle it (their decision, or a manual action such as pressing buttons in the app), "
                 f"judge it first, then ask with AskUserQuestion and resolve it with their answer as the trace: `{dec_cmd} --trace \"user answered: <answer>\"`.") if num else None
        items.append(guide_item("🟠", f"{what}: {clip(first, 90)}" + (f" (+{len(other_need)} of other sessions, not yours)" if other_need else ""),
                                head + ("Judge it first, then ask me with AskUserQuestion." if kind == "owner decision" or not check else check),
                                recheck=head + check if check else None, id=f"dec:{num or '?'}"))
    if scope == "all":
        elsewhere = [(n, o) for n, _, _, o, _ in other_projects(root, st=st, need_open=True)[0] if o]
        if elsewhere:
            tot = sum(o for _, o in elsewhere)
            items.append(guide_item("🟠", f"{tot} item{'s' if tot > 1 else ''} open in other project{'s' if len(elsewhere) > 1 else ''}: " + ", ".join(f"{n} ({o})" for n, o in elsewhere),
                                    "abofles: items are open in other projects — open those sessions to settle them.", id="dec:elsewhere"))
    # 3b. a 🟠/🔴 change closed without its specialist reviewers (the T4 refusal was spent, or T3 only warns)
    rm = st.get("review_missing") or {}
    if rm.get("names"):
        names = ", ".join(REVIEW_SIDES.get(n, n) for n in rm["names"])
        items.append(guide_item("🟠", f"review missing · {tier_name(rm.get('tier'))} {rm.get('topic') or ''}: {names} — start them, or say why they were skipped",
                                f"abofles: the last change on {rm.get('topic') or '?'} closed without its reviewer(s): {names}. Start them now (parallel, Review cell) and report, or say in one line why they are skipped and settle it: `{shell_cmd('status.py', '--resolve', 'review', '--session', sid)} --trace \"<why>\"`.",
                                id="review"))
    # 4. a reply of this task that needs Step 4 and got nothing
    for i, r in enumerate(rows):
        if r.get("ts", 0) <= started or r.get("resolved") or rerun_ok(rows, i) or row_gate(r) or r.get("memo") or r.get("skip") or r.get("close"):
            continue
        if r.get("owner_input") or r.get("status") == "pending" or r.get("how") in ("no_reply", "lost"):  # no reply text / lost: nothing to escalate
            continue
        if r.get("status") in ("partial", "blocked") or r.get("confidence") == "low":
            nm, ne = next_setting(r.get("model"), r.get("effort"), r.get("side"), r.get("tier") or st.get("task_tier_max") or None, fable=fable_grant_live(st, root))
            who = (r.get("agent_id") or "")[:8] or r.get("topic") or "?"  # two same-side/model/status agents must read differently
            cur = f"{r.get('side')} {row_label(r, r.get('effort'))} came back {r.get('status')}/{r.get('confidence')}"
            step = f"re-run that subtask at {label(nm, ne)} (Step 4), or say why not" if nm else \
                "no higher setting for this tier — stop and report what is still missing to the user, do not re-run"
            esc_cmd = shell_cmd("status.py", "--resolve", r["agent_id"], "--session", sid) if r.get("agent_id") else ""
            head = f"abofles: the {r.get('side')} agent on {r.get('topic') or '?'} (agent {r.get('agent_id') or '?'}) came back {r.get('status')}/{r.get('confidence')} — "
            items.append(guide_item("🟡", f"escalate · {cur} — {step} · agent {who}",
                                    f"{head}{step}; or re-check its reply first and, if it is sound, resolve it only with `{esc_cmd or 'status.py --resolve <id>'} --trace \"re-checked: <evidence>\"`.",
                                    recheck=f"{head}{step}. If you show evidence instead that the reply is sound, resolve it with `{esc_cmd} --trace \"re-checked: <evidence>\"`." if esc_cmd else None,
                                    id=f"esc:{r.get('agent_id') or who}"))
            break
    # 4b. the one nudge is spent (or the last turn ended on a question) and the receipt of this task is still not printed
    if st.get("receipt_owed"):
        items.append(guide_item("🟡", "receipt owed for this task — print it", "abofles: the receipt of this task is still owed — print it now.", id="receipt"))
    # 4c. saved items older than `Recheck after` days: work that was done since may never have settled them, so Claude checks before anyone is asked
    if old:
        items.append(guide_item("🟡", f"{len(old)} saved item{'s' if len(old) > 1 else ''} older than {days} day{'s' if days > 1 else ''} — re-check {'them, they' if len(old) > 1 else 'it, it'} may be done",
                                old_items_fill(old, sid), id=f"old:{len(old)}"))
    # 5. background agents still running
    pend = [r for r in rows if row_pending(r) and r.get("ts", 0) >= started]  # a row of an earlier task is not "running" for this one; the memo agent's, the close agent's and a skip agent's belong to no task
    running = len(pend)
    if running:
        items.append(guide_item("⏳", f"{running} background agent{'s' if running > 1 else ''} running — collect them (and their receipt) before the next ticket",
                                "abofles: collect the background agents and print their receipt.",
                                id=f"bg:{pend[0].get('agent_id') or running}" if running == 1 else f"bg:{running}"))
    # 6. context and memo hygiene
    tk, nxt = ctx_state if ctx_state is not None else context_state(root, st)
    if tk is not None:
        auto_memo = memo_on_compact(root) == "auto"
        ctx_advice = "run /compact at a task boundary — the memo saves itself" if auto_memo else "run /abofles:memo, then /compact"
        ctx_fill = "/compact" if auto_memo else "/abofles:memo"
        if hint_on(root, "Side question hint"):
            ctx_advice += " · side questions: /btw"
        if nxt is None:
            items.append(guide_item("🧠", f"context {tk // 1000}K is past the last mark — {ctx_advice}", ctx_fill, id="ctx:past"))
        elif nxt * 1000 - tk <= 50_000:
            items.append(guide_item("🧠", f"context {tk // 1000}K, mark {nxt}K is {(nxt * 1000 - tk) // 1000}K away — {ctx_advice}", ctx_fill, id=f"ctx:{nxt}"))
    try:
        ss = sess_read(root, sid)
        wm = re.search(r"^Written\s+(\S+ \S+)", ss["Now"], re.M)
        if wm:
            age_min = int((time.time() - time.mktime(time.strptime(wm.group(1), "%Y-%m-%d %H:%M"))) // 60)
            since = sum(1 for l in ss["Journal"].splitlines() if not TRACE_RE.search(l) and re.match(r"- (\d\d-\d\d \d\d:\d\d)", l) and stamp_newer(re.match(r"- (\d\d-\d\d \d\d:\d\d)", l).group(1), wm.group(1)))
            if age_min >= 120 and since and memo_on_compact(root) != "auto":  # with auto a compact saves it by itself: no nag to run a command
                items.append(guide_item("🧠", f"memo Now is {span(age_min)} old with {since} receipt{'s' if since > 1 else ''} since — run /abofles:memo before the next break", "/abofles:memo", id="memo-age"))
    except Exception:
        pass
    # 7. budget nearly out on an open chain
    budget, src = task_budget(root, st, st.get("task_tier_max") or None)
    if budget is not None and work_spawns(st) and budget - budget_used(st) <= 1:
        left = max(0, budget - budget_used(st))
        raised = (st.get("budget_raise") or {}).get("n", 0)
        items.append(guide_item("💰", f"agent budget: {left} of {budget} left ({src})" + (f", raised {raised}× automatically" if raised else "") + " — finish in the main session, or `/abofles:agents N`", "/abofles:agents", id="budget"))
    # 8. nothing open: what comes next, in the one order the guide, Home and the resume block share: the open task list's step, the memo's Next, its Left
    if not items:
        nxt_line = left_line = ""
        try:
            block = sess_read(root, sid)["Now"]
            mine = now_fields(block)  # `Next: x` / `Next → x` read as well as `Next      x`
            nm = (mine.get("Next") or [""])[0]
            nxt_line = nm.strip()
            lm = (left_shown(block) or [""])[0]  # as the resume block and Home show it: a wrapped line whole
            left_line = lm.strip() if lm else ""  # work is left: named when there is no Next (never "pick the next ticket")
        except Exception:
            pass
        if re.match(r"none\b", nxt_line, re.I):
            nxt_line = ""  # `none in receipt`: nothing to carry over
        cl = st.get("close") if isinstance(st.get("close"), dict) else {}
        step = plan_step_now(st.get("plan"))
        if cl.get("verdict") in ("⛔", "⚠") and not cl.get("stale"):  # the guide is clear, the stored close check is not: never "nothing open". A stale one says nothing about now: the pane's Close card alone keeps it
            n = sum(1 for l in cl.get("lines") or [] if isinstance(l, dict) and l.get("state") == cl["verdict"] and not l.get("waived"))
            items.append(guide_item("🟡", f"guide clear, close check {cl['verdict']} {n} — open /abofles:close",
                                    "/abofles:close", id="close"))
        elif step:
            items.append(guide_item("✅", f"no decision open — in work: {clip(step, 110)}", f"abofles: go on with {step}", id="next"))
        elif left_line and not nxt_line and not re.match(r"none\b", left_line, re.I):
            items.append(guide_item("✅", f"no decision open — left from the memo: {clip(left_line, 110)}", left_line, id="next"))
        else:
            items.append(guide_item("✅", f"nothing open — next from the memo: {clip(nxt_line, 110)}" if nxt_line else "nothing open — pick the next ticket and route it with abofles first",
                                    nxt_line or "Pick the next ticket and route it with abofles first.", id="next"))
    # 9. an offer, never a duty: the last 🔴 change closed with its reviewers passed (it comes last and never replaces "nothing open")
    uh = st.get("ultra_hint") or {}
    if uh.get("topic") and hint_on(root, "Ultra review hint"):
        items.append(guide_item("🟢", f"optional · {tier_name(4)} change on {uh['topic']} closed — a deep cloud review: you run /code-review ultra (billed)", "/code-review ultra", id="ultra"))
    # 10. an offer, never a duty: the task closed past `Clear hint at` with nothing a /clear would lose (clear_hint_stop); the user runs /clear.
    #     Its id moves every 100K, so a Hide holds until the context grew that much more
    ch = st.get("clear_hint") if isinstance(st.get("clear_hint"), dict) else {}
    if ch.get("tokens") and not running and clear_hint_place(root) == "pane":
        n = int(ch["tokens"])
        items.append(guide_item("🧹", f"context {n // 1000}K · next task unrelated? you run /clear · {saved_open_text(ch.get('open')) or 'the memo brings this work back'}", "/clear", id=f"clear:{n // 100000 * 100}"))
    return items


def saved_open_text(n):
    """`3 open items are saved in the memo` for the clear hint, '' for 0 or a hint stored without the count."""
    n = n if isinstance(n, int) and n > 0 else 0
    return f"{n} open item{'s are' if n != 1 else ' is'} saved in the memo" if n else ""


def old_item_fill(line, n):
    """One old Needs-you item inside old_items_fill and the pane's Check all: what to look at before anybody is asked."""
    org = need_origin(line)
    return (f"saved item {n} (#{need_id(line)}" + (f", from {org}" if org else "") + f") is old and may be done: {clip(need_text(line), 140).rstrip('.!?')}. "
            "Re-check it in code, docs, git and tests; resolve it when the evidence shows it is done")


def old_items_fill(old, sid=""):
    """The Use text of the guide's old-items item: check_all_text over them, NEEDS_FILL_MAX at once; the user is asked only about what is truly open."""
    num = lambda l: re.match(r"\s*(\d+)", l).group(1)
    return (check_all_text("saved item", [old_item_fill(l, num(l)) for l in old[:NEEDS_FILL_MAX]], sid)
            + " Look at code, docs, git and tests first; ask me only about what is still truly open. One that is still open stays: "
            f"`{shell_cmd('memo.py')} recheck \"<#id>\"{' --session ' + shlex.quote(sid) if sid else ''} --trace \"<what you checked>\"` counts its age from today."
            + (f" +{len(old) - NEEDS_FILL_MAX} more — run this again after these" if len(old) > NEEDS_FILL_MAX else ""))


def check_all_text(what, fills, sid=""):
    """One instruction that works through every open item, numbered, each with its own Use text (`fills`); the evidence rule for
    Needs-you / owner-decision items is part of it, with the resolve command of the single-item recheck (--session, --trace)."""
    parts = []
    for i, f in enumerate(fills, 1):
        f = re.sub(r"^abofles:\s*", "", (f or "").strip())
        parts.append(f"{i}) {f}" + ("" if f.endswith((".", "!", "?", "`", '"')) else "."))
    return (f"abofles: work through every open {what} below, in this order, one at a time; say what is left when you are done. " + " ".join(parts)
            + f" Resolve a Needs-you or owner-decision item only with evidence: `{shell_cmd('memo.py')} resolve <#id>{' --session ' + shlex.quote(sid) if sid else ''} --trace \"<note>\"` (the note names what you checked, or `user answered: …`). "
            "An owner decision is asked with AskUserQuestion (judge it first), never guessed.")


CTX_WORDS_OFF = "save the work memo with /abofles:memo, then run /compact at a task boundary."  # Memo on compact = off
CHECK_ALL_WORDS = {  # items whose Use fill is a bare slash command: inside the numbered Check all text they get an instruction in words
    "ctx": "run /compact at a task boundary — the memo saves itself (/abofles:memo first is optional: a sharper Now).",
    "memo-age": "save the work memo now: run /abofles:memo.",
    "budget": "agent budget nearly out — finish the rest in the main session, or ask me whether to raise it (/abofles:agents).",
    "ultra": "optional: tell me in one line that I can run /code-review ultra on the last Critical change myself (a cloud review, billed) — never start it.",
    "clear": "optional: tell me in one line that I can run /clear myself before an unrelated next task (the memo brings this work back) — never run it, never say it ran.",
}


def guide_check_all(items, sid=""):
    """The pane's Check all: {"n": items, "fill": one instruction for all of them}, or None below 2 items."""
    if len(items) < 2:
        return None
    fills = [(CTX_WORDS_OFF if i["id"].startswith("ctx") and i["fill"] == "/abofles:memo" else CHECK_ALL_WORDS.get(i["id"].split(":")[0], i["fill"])) if i["fill"].startswith("/") else i["fill"] for i in items]
    return {"n": len(items), "fill": check_all_text("item", fills, sid)}


_PICK_RE = re.compile(r"^\s*(haiku|sonnet|opus|fable)(?:\s*\d+(?:\.\d+)?)?\s*(?:·|\.|\s)\s*(low|medium|high|xhigh|extra|max)\s*$", re.I)  # `opus.medium`, `opus·xhigh`, `Opus 5.6 · Extra` as the app writes it
# Where the desktop app keeps a record per session: its own private format, so any surprise reads as "not known" and the session counts as a main one.
APP_SESSION_DIRS = [Path.home() / "Library" / "Application Support" / "Claude" / "claude-code-sessions", Path.home() / ".config" / "Claude" / "claude-code-sessions"]
if os.environ.get("APPDATA"):
    APP_SESSION_DIRS.append(Path(os.environ["APPDATA"]) / "Claude" / "claude-code-sessions")
APP_RECORDS_READ = 40  # the running session's record is among the newest
ROLE_RETRY = 120  # seconds before asking again when no record was found: a new session's may not be written yet


def app_session_record(sid):
    """The desktop app's record of this session, or None (not the desktop app, not written yet, another format). Newest first, stops at the match."""
    if not sid:
        return None
    needle = sid.encode()
    for base in APP_SESSION_DIRS:
        try:
            files = sorted(Path(base).glob("*/*/local_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:APP_RECORDS_READ]
        except OSError:
            continue
        for f in files:
            try:
                raw = f.read_bytes()
                if needle not in raw:
                    continue
                d = json.loads(raw)
            except (OSError, ValueError):
                continue
            if isinstance(d, dict) and (d.get("cliSessionId") == sid or sid in (d.get("priorCliSessionIds") or [])):
                return d
    return None


def is_sub_session(st, sid):
    """True for a session another session started: `spawnedFrom.sideSession` in the app's record. The answer is kept in the state once a record was found."""
    if st.get("session_role"):
        return st["session_role"] == "sub"
    now = int(time.time())
    if now - st.get("session_role_at", 0) < ROLE_RETRY:
        return False
    st["session_role_at"] = now
    d = app_session_record(sid)
    if d is None:
        return False
    parent = d.get("spawnedFrom")
    st["session_role"] = "sub" if isinstance(parent, dict) and parent.get("sideSession") else "main"
    return st["session_role"] == "sub"


def pick_of(v):
    """(model, effort) of a `Main session` / `Sub session` value, or None when it names no model and effort."""
    m = _PICK_RE.match(v or "")
    return (m.group(1).lower(), "xhigh" if m.group(2).lower() == "extra" else m.group(2).lower()) if m else None


def session_pick(cwd, st, sid):
    """(model, effort) the owner fixed for this kind of session, or None: `Sub session` for a sub session, else `Main session`. The app's record is read only when `Sub session` is set."""
    if not cwd:
        return None
    sub_v = override_value(cwd, "Sub session")
    v = sub_v if sub_v and (st.get("sub_route") or is_sub_session(st, sid)) else override_value(cwd, "Main session")
    return pick_of(v)


def sub_route_pick(cwd, st):
    """(model, effort, tier) a sub session was routed to by its brief's header (kept at its first prompt), or None: no header. The routed
    pick is returned as it is: session_cell already put `User:` > `Topic / Session` > `Sub session` > the cell."""
    r = st.get("sub_route")
    if not isinstance(r, dict) or not r.get("model"):
        return None
    return r["model"], r.get("effort"), r.get("tier") or 2


def main_hint_short(st, root=None, sid=""):
    """`suggest Opus 5.6 · Medium (now Fable 5.2 · Medium)` for the band's meter, from the session's current model and
    effort — None when they fit the owner's setting (Main session, Sub session), else the open task's tier, or the model is unknown."""
    sub = sub_route_pick(root, st)
    pick = sub[:2] if sub else session_pick(root, st, sid)
    t = st.get("main_tier") or st.get("task_tier_max") or 2
    sm, se = pick or MAIN_SUGGEST.get(t, ("opus", "medium"))
    cm, ce = st.get("main_model"), st.get("effort")
    if not cm or (cm == sm and (not ce or ce == se)):
        return None
    return f"suggest {label(sm, se)}{', your setting' if pick and not sub else ''} (now {label(cm, ce) if ce else label(cm)})"


def guide_line_of(items):
    return "🧭 " + " · ".join(f"{i['p']} {i['text']}" for i in items[:3]) + (f" · +{len(items) - 3} more" if len(items) > 3 else "")


def guide_line(root, st, sid, scope=None):
    """The one-line guide for a given scope, computed now (not the stored one): what `memo.py show --scope` prints."""
    if not guide_on(root):
        return None
    return guide_line_of(guide_entries(root, st, sid, scope=scope))


def refresh_guide(root, st, sid):
    """Compute the guide, keep it in the state (the band mod reads it there), return its one-line form. The pane payload
    (`st["pane"]`) is refreshed with it — also when `Guide = off`, which only empties the guide. `compact_continue` tells the mod whether a
    /compact is followed by a turn that picks the work up (`Continue after compact`)."""
    st["compact_continue"] = select_override(root, "Continue after compact") != "off"
    rows = ledger_rows(sid)  # one ledger read for the ladder and the pane
    if not guide_on(root):
        st["guide"] = None
        refresh_pane(root, st, sid, rows)
        return None
    cs = context_state(root, st)  # one transcript tail read for both the ladder and the band's meter
    items = guide_entries(root, st, sid, cs, rows=rows)
    line = guide_line_of(items)
    tk, nxt = cs
    task = None
    if work_spawns(st):
        budget, _ = task_budget(root, st, st.get("task_tier_max") or None)
        task = {"spawns": work_spawns(st), "usd": float(st.get("task_usd", 0.0)), "budget": budget,
                "left": max(0, budget - budget_used(st)) if budget is not None else None, "raised": (st.get("budget_raise") or {}).get("n", 0)}
    auto = memo_on_compact(root) == "auto"
    st["guide"] = {"line": line, "ts": int(time.time()), "root": root, "items": items,
                   "ctx": {"tokens": tk, "mark": nxt, "auto": auto, "warned": context_warned(root, st, tk)} if tk is not None else None,
                   # a compact ran and the transcript has no size yet: the engine writes the boundary row after SessionStart and PostCompact. The mod fills in the engine's own figure.
                   "ctx_wait": {"marks": list(context_marks(root)), "auto": auto} if tk is None and st.get("ctx_precompact") is not None else None,
                   "task": task, "main": main_hint_short(st, root, sid) if work_spawns(st) else None, "all": guide_check_all(items, sid),
                   "last_resolved": st.get("last_resolved")}  # {"text", "unresolve": argv, "ts"}: Claude's last resolve, the band's Undo
    refresh_pane(root, st, sid, rows)
    return line


PANE_ROWS = 30  # ledger rows in the pane payload
PANE_TEXT = 600  # characters per text in the pane payload: the pane wraps, this only bounds the state file
PANE_RECEIPT = 3000  # a receipt line: every field of it, for its Full details page


def history_totals(rows, base_model="opus", base_effort="high"):
    """The sums `bill.py` prints, for the pane and `bill.py --history`: agents, tokens, usd, base_usd (rows that carry them), saved_pct (real dollars
    when the transcripts gave usage, else the unit estimate against base_model·base_effort) and open_fail (FAIL verdicts no later PASS on the topic closed)."""
    sessions = sum(1 for r in rows if r.get("side") == "Session")  # the pane's History lists them: its Show all counts every row
    rows = [r for r in rows if r.get("side") != "Session"]  # a sub session's row is no agent: no spawn, no unit estimate (its cost is phase 2)
    real = [r for r in rows if r.get("tokens")]
    cost, base = sum(r.get("usd") or 0 for r in real), sum(r.get("base_usd") or 0 for r in real)
    u = sum(units(r.get("model"), r.get("effort")) for r in rows)
    ub = len(rows) * units(base_model, base_effort)
    open_fail = sum(1 for r in open_problem_rows(rows) if r.get("verdict") == "FAIL")
    models = {}
    for r in rows:  # spend per model version that ran, cheapest first: the pane's swatch table (`model` = the alias: two versions of one share it)
        m, name = alias_of(r.get("resolved_model")) or (r.get("model") or "?").lower(), row_label(r)
        e = models.setdefault((m, name), {"model": m, "label": name, "spawns": 0, "tokens": 0, "usd": 0.0})
        e["spawns"] += 1
        e["tokens"] += r.get("tokens") or 0
        e["usd"] += r.get("usd") or 0.0
    order = list(MODEL_LABEL)
    by_model = sorted(models.values(), key=lambda e: (order.index(e["model"]) if e["model"] in order else len(order), e["model"],
                                                      e["label"] == label(e["model"]), e["label"]))  # the current version after the older ones
    for e in by_model:
        e["usd"] = round(e["usd"], 4)
        e["pct"] = round(100 * e["usd"] / cost) if cost else round(100 * e["spawns"] / len(rows)) if rows else 0
    return {"spawns": len(rows), "tokens": sum(r["tokens"] for r in real), "usd": round(cost, 4), "base_usd": round(base, 4),
            "saved_pct": round(100 * (1 - cost / base)) if base else round(100 * (1 - u / ub)) if ub else 0, "open_fail": open_fail,
            "base_label": base_label_of(real, base_model), "by_model": by_model, "sessions": sessions}


def pane_row(r):
    c = lambda x: clip(x, PANE_TEXT) if isinstance(x, str) else x
    return {"ts": r.get("ts"), "side": r.get("side"), "model": r.get("model"), "label": row_label(r), "effort": r.get("effort"), "topic": c(r.get("topic")), "tier": r.get("tier"),
            "status": r.get("status"), "confidence": r.get("confidence"), "tokens": r.get("tokens"), "usd": r.get("usd"), "base_usd": r.get("base_usd"),
            "description": c(r.get("description")), "verdict": c(r.get("verdict")), "task": c(r.get("task")), "resolved": bool(r.get("resolved"))}


NEEDS_FILL_MAX = 8  # items one Needs-you Check all works through; the rest wait for the next run


def pane_other_items(lines):
    """The Needs-you items `Other items = hide` left out, as rows the pane draws only after Show others: information, never part of a fill."""
    out = []
    for l in lines[:20]:
        m = re.match(r"\s*(\d+)\.", l)
        out.append({"n": int(m.group(1)) if m else None, "text": clip(need_other_text(l), PANE_TEXT)})
    return out


def pane_resume(root, sid):
    """The resume block as data for the pane (each text clipped), or None when the project has no memo."""
    d = resume_data(root, sid, resume_scope(root)[0], elsewhere=False, width=PANE_RECEIPT)
    if d is None:
        return None
    c = lambda xs: [clip(x, PANE_TEXT) for x in xs]
    needs, fills = [], []  # another session's item is a row of information (`other: True`, prefixed) and never part of a fill
    days = number_override(root, "Recheck after", zero=True)
    for l in d["open"][:20]:
        m = re.match(r"\s*(\d+)\.", l)
        n = int(m.group(1)) if m else None
        if l not in d["open_own"]:
            needs.append({"n": n, "text": clip(need_other_text(l), PANE_TEXT), "other": True})
            continue
        x = {"n": n, "text": clip(need_text(l), PANE_TEXT)}
        needs.append(x)
        org = need_origin(l)
        if x["n"] is None:
            fills.append(clip(x["text"], 140))
        elif need_old(l, days):  # as in the guide: it may be done, nobody is asked before a re-check
            fills.append(old_item_fill(l, x["n"]))
        else:
            kind = need_kind(l)
            fills.append(f"{kind} {x['n']} is open: {clip(x['text'], 140).rstrip('.!?')}" + (f" (from {org})" if org else "")
                         + (". Judge it first, then ask me with AskUserQuestion." if kind == "owner decision" else ". Re-check it first, then ask me only if it is still truly open."))
    n_own = len(d["open_own"])
    needs_fill = check_all_text("Needs-you item", fills[:NEEDS_FILL_MAX], sid) if n_own >= 2 else None  # Check all for the Needs-you card: 2+ of this session's open
    if needs_fill and n_own > NEEDS_FILL_MAX:
        needs_fill += f" +{n_own - NEEDS_FILL_MAX} more — run Check all again after these"
    # the pane draws plain text: no markdown marks in the head
    return {"head": clip(d["head"].replace("**", "").replace("`", ""), PANE_TEXT), "now": c(d["now"]), "left": c(d["left"]), "next": c(d["next"]), "needs": needs, "needs_open": n_own, "needs_fill": needs_fill, "others": d["others"], "others_items": pane_other_items(d.get("others_lines") or []), "last": d["journal"]}


PANE_DECISIONS = 50  # decisions per group (you / judge) in the pane payload


def pane_decisions(root, sid=""):
    """Every logged decision of the project as data for the pane, grouped by who decided: the main memo's notes plus every session file under
    abofles-memo.d/, newest first, PANE_DECISIONS per group (`n_you` / `n_judge` count all of them). The time has no year: a month above the
    current month is last year's; equal times fall back to the file's mtime. Given the calling session `sid`: with `Other items = hide` the decisions
    of other sessions' files and the notes tagged with another project are left out and counted in `others` ({sessions, projects}); with `show` they are listed
    with `other: True`. (A note of another session in this project is project-wide and stays.)"""
    now = time.localtime()
    me = sid8(sid)
    show = other_items_shown(root)
    files = [(memo_path(root), "")] + [(f, f.stem) for f in session_files(root)]
    found, hidden = [], []
    others = {"sessions": 0, "projects": 0}
    for f, f_sid in files:
        try:
            txt, mt = f.read_text(), f.stat().st_mtime
        except Exception:
            continue
        for i, l in enumerate(_sections(txt, KNOWN_SECTIONS)["Decisions"].splitlines()):  # every known header ends Decisions (a `## Sessions` index is not a note)
            d = parse_decision(l)
            if not d:
                continue
            tp = need_tag_of(l)[1] if not f_sid else None
            foreign = "projects" if tp and not proj_same(tp, root) else "sessions" if f_sid and f_sid != me else None
            mo, dd = int(d["ts"][:2]), int(d["ts"][3:5])
            key = (now.tm_year - (1 if mo > now.tm_mon else 0), mo, dd, d["ts"][6:], mt, i)
            row = {"ts": d["ts"], "q": clip(d["q"], PANE_TEXT), "a": clip(d["a"], PANE_TEXT), "sid": f_sid}
            if me and foreign and not show:
                others[foreign] += 1
                hidden.append((key, row))  # drawn only after Show others
                continue
            found.append((key, {**row, **({"other": True} if me and foreign else {})}, d["by"]))
    found.sort(key=lambda x: x[0], reverse=True)
    hidden.sort(key=lambda x: x[0], reverse=True)
    groups = {"you": [], "judge": []}
    for _, item, by in found:
        groups["judge" if by == "judge" else "you"].append(item)
    return {"you": groups["you"][:PANE_DECISIONS], "judge": groups["judge"][:PANE_DECISIONS], "n_you": len(groups["you"]), "n_judge": len(groups["judge"]),
            "others": None if show or not me else others, "others_rows": [r for _, r in hidden[:20]]}


def override_target(scope, root):
    """The CLAUDE.md the pane's editor writes: `user` -> the user's; `project` -> whichever of <root>/CLAUDE.md and <root>/.claude/CLAUDE.md
    already holds an override block, else <root>/CLAUDE.md."""
    if scope == "user":
        return USER_CLAUDE_MD
    for cand in (Path(root) / "CLAUDE.md", Path(root) / ".claude" / "CLAUDE.md"):
        try:
            if override_spans(cand.read_text().splitlines()):
                return cand
        except Exception:
            continue
    return Path(root) / "CLAUDE.md"


def pane_overrides(root, sid):
    """Every simple override key with its effective value, where it comes from and each file's own value, plus the lines the table cannot show (complex forms, typos)."""
    blocks = override_blocks(root)
    project_blocks = [b for b in blocks if b[0] == "project"]
    user_blocks = [b for b in blocks if b[0] == "user"]
    keys = []
    for k, spec in OVERRIDE_KEYS.items():
        v, src, _ = block_value(blocks, k)
        keys.append({"key": k, "kind": spec["kind"], "options": list(spec["options"]), "value": v if v is not None else spec["default"], "source": src, "default": spec["default"],
                     "project": block_value(project_blocks, k)[0], "user": block_value(user_blocks, k)[0],  # each file's own value: the editor's toggle and Reset act on one file
                     **({"invalid": True} if v is not None and not override_known(k, v) else {})})  # the hooks use the default instead
    return {"files": {"project": str(override_target("project", root)), "user": str(USER_CLAUDE_MD)}, "keys": keys,
            "raw": [{"line": m.group(1), "source": s, "path": str(f)} for s, f, txt in blocks for l in txt.splitlines() for m in [_OVERRIDE_LINE.match(l)]
                    if m and simple_key(m.group(1)) is None]}  # never clipped: Save writes them back; path: project scope has two files


INSTALLED_PLUGINS = claude_config() / "plugins" / "installed_plugins.json"


def plugin_versions(root):
    """The versions the pane compares: `running` — the abofles code these hooks run from (its own plugin.json: a session keeps the plugin
    folder it started with until a reload); `installed` — what Claude Code installed for abofles and abofles-guide (installed_plugins.json, user
    scope first), with the marketplace name; `check` — the Update check override. A copy from the claude.ai account (account_kind) has no install
    record, and the app updates it itself: `installed` is then its own folders' versions and `check` is off (the Update button's commands are a
    marketplace's). Never raises: an unknown value is None."""
    def ver(p):
        try:
            return str(json.loads(Path(p).read_text()).get("version") or "") or None
        except Exception:
            return None
    out = {"running": {"abofles": ver(Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json")}, "installed": {}, "market": None,
           "check": select_override(root, "Update check")}
    if account_kind():
        guide = guide_folder(start_dir(root))
        vs = {"abofles": out["running"]["abofles"], "abofles-guide": ver(guide / ".claude-plugin" / "plugin.json") if guide else None}
        return {**out, "installed": {k: v for k, v in vs.items() if v}, "check": "off"}
    try:
        plugins = json.loads(INSTALLED_PLUGINS.read_text()).get("plugins") or {}
    except Exception:
        plugins = {}
    for key, rows in plugins.items():
        name, _, market = key.partition("@")
        if name not in ("abofles", "abofles-guide") or not isinstance(rows, list):
            continue
        rows = sorted((r for r in rows if isinstance(r, dict)), key=lambda r: r.get("scope") != "user")
        if rows and rows[0].get("version"):
            out["installed"][name] = str(rows[0]["version"])
            out["market"] = out["market"] or market or None
    return out


def tasks_hide(root):
    """When the pane's finished task list hides itself: manual (its Hide button only), auto (the turn that finished it ends) or next (the next turn starts)."""
    v = first_word(override_value(root, "Tasks hide")) or "manual"
    return v if v in OVERRIDE_KEYS["Tasks hide"]["options"] else "manual"


def refresh_pane(root, st, sid, rows=None):
    """Compute the Abo Fles pane's payload and keep it in the state (`st["pane"]`, the abofles-guide mod reads it there): the resume
    data, the agents (live, the last PANE_ROWS ledger rows, the session totals) and the override table. Never raises; call under the state lock."""
    try:
        rows = ledger_rows(sid) if rows is None else rows
        live = [{"side": r.get("side"), "model": r.get("model"), "effort": r.get("effort"), "description": clip(r.get("description"), PANE_TEXT), "ts": r.get("ts"),
                 "agent_id": r.get("agent_id")}  # the Running card matches its agents by id
                for r in rows if r.get("status") == "pending"]
        totals = history_totals(rows, st.get("main_model") or "opus", st.get("effort") or "high")
        ms = st.get("main_spend") if isinstance(st.get("main_spend"), dict) else {}
        # the main session's own spend (main_spend_read at Stop) beside the agents': None until a Stop read it; the saved % stays agents only
        totals["main"] = ({"tokens": int(ms.get("tokens") or 0), "usd": round(float(ms.get("usd") or 0), 4), "unpriced_tokens": int(ms.get("unpriced_tokens") or 0)}
                          if main_spend_text(ms) else None)
        totals["session_usd"] = round(totals["usd"] + (totals["main"] or {}).get("usd", 0), 4)
        st["pane"] = {"v": 1, "ts": int(time.time()), "root": root, "sid": sid,
                      "places": {w: place(root, w) for w in ("guide", "resume", "spawns", "running", "tasks", "close")},
                      "resume": pane_resume(root, sid),
                      "spawns": {"live": live, "rows": [pane_row(r) for r in rows[-PANE_ROWS:]],
                                 "totals": totals},
                      "overrides": pane_overrides(root, sid),
                      "decisions": pane_decisions(root, sid),
                      "memo_health": health_info(root),
                      "tasks_hide": tasks_hide(root),
                      "version": plugin_versions(root),
                      "checkup": pane_checkup(st),  # the Prompt checkup counts (agent prompts, user prompts, denied) and the last hit
                      "plan": st.get("plan"),  # the hook's mirror of the task list: the mod's card starts from it when it saw no list call itself
                      "cmd": {"overrides": script_cmd("overrides.py", "--session", sid),
                              **({"week": script_cmd("week.py")} if select_override(root, "Weekly share") == "on" else {})}}  # the mod adds --resets, --session, --json
    except Exception:
        pass


def last_resolved_note(root, sid, text="", unresolve=None):
    """Remember Claude's resolve of a guide item for the band's Undo (`unresolve` = the argv that reopens it), or clear it
    (no `unresolve`: a reopen). The Stop hook drops it once the turn after the resolve has ended. No session state: nothing written."""
    with state_lock(sid):
        st = load_state(sid)
        if not st:
            return
        if unresolve:
            st["last_resolved"] = {"text": clip(text, 90), "unresolve": [str(a) for a in unresolve], "ts": time.time()}
        else:
            st.pop("last_resolved", None)
        refresh_guide(root, st, sid)
        save_state(sid, st)


# ── Memo: the work journal the hooks keep for the user ───────────────────────────────────────────────
MEMO_SECTIONS = ("Needs you", "Decisions", "Sessions")  # the main memo: what must not be missed, project-wide notes, the session index
SESSION_SECTIONS = ("Now", "Journal", "Decisions", "Close")  # one file per session under abofles-memo.d/; Close: the stored close-check verdict
SESSION_OPTIONAL = ("Close",)  # written only when it holds text: a session file from before it reads and writes back unchanged
KNOWN_SECTIONS = tuple(dict.fromkeys(MEMO_SECTIONS + SESSION_SECTIONS))  # every `## ` header a memo file has: one section stops at the next
MEMO_DIR_NAME = "abofles-memo.d"  # covered by the `.claude/abofles-memo.*` git exclude
JOURNAL_KEEP = 40  # receipts per session file
INDEX_KEEP = 40  # safety bound on the Sessions index; memo_health rebuilds it from the live session files and archives the idle ones (no more orphan files)
DECISIONS_KEEP = 60
# a Needs-you item asks the user for something: a tag (ATTENTION:, a leading or open/unresolved FAIL, VERDICT FAIL), an owner
# phrase (owner decision, needs your OK, your call), a verb aimed at the user (`you decide`, `please approve`, `user to choose`, `decide whether …`,
# `waiting for your approval`) or a question at the end; a word merely mentioned in a note ("I resolved the FAIL", "now that Confirm is gone",
# "auto-approve hook fixed", "the hook chooses the model") is not one
NEEDS_RE = re.compile(r"^\W*ATTENTION\b|\bATTENTION\s*[:·—-]|VERDICT:? ?FAIL|^\W*FAIL\b|\b(?:open|unresolved)\s+FAIL\b"
                      r"|\bowner(?:'s)?\s+(?:decision|call|input|ok|approval)|\bneeds?\s+(?:your|you\b|the user|an owner)"
                      r"|\byour\s+(?:ok|okay|approval|call|decision|answer|input|choice)\b"
                      r"|\b(?:you|user|owner|please)\s+(?:(?:must|should|need\s+to|needs\s+to|has\s+to|have\s+to|to)\s+)?(?:decide|approve|choose)\b"
                      r"|\b(?:decide|choose)\s+(?:whether|which|between|if|on)\b|^\W*(?:decide|approve|choose)\s*[:—–-]|\b(?:awaiting|waiting\s+(?:for|on))\s+(?:\w+\s+)?(?:approval|decision|choice)\b|\?\W*$", re.I)


def project_root(data=None, st=None):
    """The project the memo, overrides and resume use: the work root when the session's edits moved it (`project`), else
    the directory the session started in (`root`). A `cd` into a worktree or a nested repo never moves it (the memo would
    land as an untracked file in a team repository); only edits that land in another repository do (see `edit`)."""
    st = st or {}
    root = st.get("project") or st.get("root")
    if root:
        return root
    return (data or {}).get("cwd") or os.getcwd()


# ── Work root: the repository the session's edits land in ────────────────────────────────────────────
WORK_MOVE_MIN = 3  # edits an other repository must lead the memo's project by before the memo follows them there
WORK_MOVE_PCT = 60  # ... and the percentage of all the session's edits it must hold (so a 51/49 split never moves the memo)
NEEDS_CACHE_TTL = 600  # seconds other_projects() is cached in the session state
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SCOPES = ("session", "project", "all")
CONFIG_PATH = Path(os.environ.get("ABOFLES_CONFIG") or Path.home() / ".abofles" / "config.json")


def repo_top(path):
    """The main repository root that holds `path` (realpath), or None outside git. A worktree (`.git` file with
    `gitdir: <main>/.git/worktrees/<name>`) maps to its main repository, so a worktree never counts as another project."""
    try:
        d = Path(os.path.realpath(path))
        if not d.is_dir():
            d = d.parent
        for cand in (d, *d.parents):
            git = cand / ".git"
            if git.is_dir():
                return str(cand)
            if git.is_file():
                target = git.read_text().split("gitdir:", 1)[1].strip()
                tp = Path(target) if os.path.isabs(target) else cand / target
                tp = os.path.realpath(tp)
                if "/.git/worktrees/" in posix(tp):
                    main = Path(posix(tp).split("/.git/worktrees/")[0])
                    back = Path(tp) / "gitdir"  # git writes the worktree's own `.git` path here: it must point back at this folder
                    try:
                        points_back = back.is_file() and os.path.realpath(back.read_text().strip()) == os.path.realpath(git)
                    except OSError:
                        points_back = False
                    if (main / ".git").is_dir() and (main / ".git" / "HEAD").is_file() and points_back:
                        return str(main)  # a real worktree of a real main repository; a planted `gitdir:` counts as this folder
                return str(cand)
    except Exception:
        pass
    return None


def work_key(st, path):
    """Which project an edited path counts for: the launch root for anything under it (nested repos and worktrees
    included), else the repository the path lives in; None when it is in no repository. A launch root that is itself in no
    git repository (a plain folder holding several projects) has no say over what is under it: a nested repository counts as itself."""
    root = os.path.realpath(st.get("root") or "")
    if not root or not path:
        return None
    p = os.path.realpath(path)
    if p == root or posix(p).startswith(posix(root).rstrip("/") + "/"):
        return (repo_top(p) or root) if repo_top(root) is None else memo_home(root)  # a worktree launch root counts as its main repository, where its memo is
    return repo_top(p)


def memo_home(cwd):
    """Where the memo of a session launched in `cwd` lives: the main repository's top (repo_top: the git common dir's parent) when `cwd` is in a
    linked git worktree — the worktree is removed when its work is merged, and the memo must outlive it — else `cwd` itself (a folder inside a
    normal repository keeps its own memo, as before)."""
    try:
        d = Path(os.path.realpath(cwd))
        for cand in (d, *d.parents):
            g = cand / ".git"
            if g.is_dir():
                return cwd
            if g.is_file():
                top = repo_top(str(cand))
                return top if top and os.path.realpath(top) != str(cand) else cwd
    except Exception:
        pass
    return cwd


def work_project(st):
    """The project the edits say. The memo stays where it is (the work root, else the launch root) unless one other repository
    leads it by WORK_MOVE_MIN+ edits AND holds WORK_MOVE_PCT % of all the session's edits — the same margin moves it back, so a near
    split never flip-flops. A launch root in no git repository has no project of its own: the first repository edited claims the memo."""
    root = os.path.realpath(st.get("root") or "") or None
    if not root:
        return None
    w = st.get("work") or {}
    cur = os.path.realpath(st.get("project") or root)
    total = sum(w.values())
    if not total:
        return cur
    if cur == root and not st.get("work_claimed") and repo_top(root) is None:
        first = next((k for k in w if k != root), None)  # the state keeps the keys in the order they were first edited
        if first:
            return first
    best = max((k for k in w if k != cur), key=lambda k: w[k], default=None)
    if best and w[best] - w.get(cur, 0) >= WORK_MOVE_MIN and w[best] * 100 >= WORK_MOVE_PCT * total:
        return best
    return cur


