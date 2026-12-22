#!/usr/bin/env python3
"""Batch 8C checks: bill.py, status.py, overrides.py, topic.py, claims.py, gen_matrix.py and hooks/run.py; memo.py receipt and list (E4, E18).

    python3 tests/abofles/test_scripts_b8.py      prints one line per failed check, then ALL PASS (exit 0) or N FAILED (exit 1)

Temp folders only: HOME, the ledgers, the states and the last-good copy all point into a fresh temp dir, never the real ~/.abofles.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "abofles"
SCRIPTS = PLUGIN / "scripts"
HERE = SCRIPTS  # the scripts under test
HOOKS = PLUGIN / "hooks"
TMP = tempfile.mkdtemp(prefix="abofles-b8-")
ENV = {k: v for k, v in os.environ.items() if k != "ABOFLES_SESSION"}  # a ghost session of the shell must not pick the ledger
ENV.update(HOME=TMP, USERPROFILE=TMP, ABOFLES_LEDGER_DIR=str(Path(TMP, "led")), ABOFLES_STATE_DIR=str(Path(TMP, "st")),
           ABOFLES_LAST_GOOD=str(Path(TMP, "lg")))
os.environ.clear()
os.environ.update(ENV)  # the in-process imports below (claims, gen_matrix, abofles_hook) read the temp dirs too
Path(TMP, "led").mkdir()
Path(TMP, "st").mkdir()
PROJ = Path(TMP, "proj")
PROJ.mkdir()

FAILS = []


def check(name, ok):
    if not ok:
        FAILS.append(name)
        print(f"FAIL: {name}")


def run(script, *args, stdin=None, cwd=PROJ):
    return subprocess.run([sys.executable, "-X", "utf8", str(HERE / script), *args], cwd=str(cwd), input=stdin, capture_output=True, text=True, env=ENV)


def ledger(sid, rows):
    Path(TMP, "led", f"{sid}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def rows_of(sid):
    return [json.loads(l) for l in Path(TMP, "led", f"{sid}.jsonl").read_text().splitlines() if l.strip()]


def line_with(text, word):
    return next((l for l in text.splitlines() if word in l), "")


# 1. bill.py: an open FAIL row's cost counts, so bill and status word the same saving on the same rows
ledger("b8bill", [
    {"agent_id": "f1aaaaaa", "side": "V", "model": "opus", "effort": "high", "topic": "Pay", "verdict": "FAIL", "status": "done", "confidence": "high"},
    {"agent_id": "w1aaaaaa", "side": "W", "model": "sonnet", "effort": "low", "topic": "Pay", "status": "done", "confidence": "high"},
    {"agent_id": "r1aaaaaa", "side": "R", "model": "haiku", "effort": "low", "topic": "Pay", "status": "done", "confidence": "high"},
])
b = run("bill.py", "--session", "b8bill")
s = run("status.py", "--session", "b8bill")
# opus·high 60 + sonnet·low 10 + haiku·low 0.5 = 70.5 units vs 3 x 60 = 180: saved 61% (the FAIL row skipped gave 10.5 vs 180: 94%)
check("1 bill: the open FAIL row's cost is counted (saved 61%, not 94%)", b.returncode == 0 and "saved 61%" in line_with(b.stdout, "Versus"))
check("1 bill: the open FAIL is still listed as open", "FAIL (open, Pay) 1" in b.stdout)
check("1 status: the same 3 rows word the same saving as the bill", s.returncode == 0 and "saved 61%" in s.stdout.splitlines()[0])

# 4. --baseline: a dot (opus.medium) prices Opus·Medium; a flag as the last arg is usage + exit 2, never an IndexError
b = run("bill.py", "--session", "b8bill", "--baseline", "opus.medium")
same = line_with(b.stdout, "Same agents all at")
check("4 bill --baseline opus.medium prices Opus·Medium (3 x 40 = 120 units, saved 41%)",
      b.returncode == 0 and "· Medium" in same and same.rstrip().endswith(": 120 units") and "saved 41%" in line_with(b.stdout, "Versus"))
b = run("bill.py", "--session", "b8bill", "--baseline", "Opus-Low")
check("4 bill --baseline Opus-Low prices Opus·Low (3 x 20 = 60 units)", "· Low" in line_with(b.stdout, "Same agents all at") and line_with(b.stdout, "Same agents all at").rstrip().endswith(": 60 units"))
s = run("status.py", "--session", "b8bill", "--baseline", "opus.medium")
check("4 status --baseline opus.medium prices Opus·Medium (saved 41%)", s.returncode == 0 and "saved 41%" in s.stdout.splitlines()[0] and "· Medium" in s.stdout.splitlines()[0])
for name, args in (("bill.py", ["--baseline"]), ("bill.py", ["--baseline", "--all"]), ("status.py", ["--baseline"]), ("status.py", ["--baseline", ""]),
                   ("topic.py", ["find", "invoice", "--limit"]), ("topic.py", ["find", "invoice", "--cwd"]), ("topic.py", ["--limit", "abc", "find", "x"]),
                   ("topic.py", ["--cwd", "--limit", "2", "find", "x"])):
    r = run(name, *args)
    check(f"4 {name} {' '.join(args) or '(empty)'}: usage + exit 2, no traceback", r.returncode == 2 and "Traceback" not in r.stderr and "usage" in (r.stdout + r.stderr).lower())
r = run("topic.py", "find", "invoice", "--limit", "1")
check("4 topic.py --limit 1 after the query still finds one topic", r.returncode == 0 and "1 match" in r.stdout)

# 2. status.py --resolve: 6+ characters (or the whole id), follow-up rows only, one agent id
ledger("b8res", [
    {"agent_id": "abcdef111", "side": "R", "model": "haiku", "effort": "low", "topic": "T", "status": "partial", "confidence": "medium"},
    {"agent_id": "abcdef222", "side": "R", "model": "haiku", "effort": "low", "topic": "T", "status": "blocked", "confidence": "medium"},
    {"agent_id": "done12345", "side": "W", "model": "opus", "effort": "high", "topic": "T", "status": "done", "confidence": "high"},
    {"agent_id": "zz1", "side": "R", "model": "haiku", "effort": "low", "topic": "T", "status": "partial", "confidence": "medium"},
])
res = lambda *a: run("status.py", *a, "--session", "b8res", "--trace", "re-checked: test")
r = res("--resolve", "abc")
check("2 resolve: a 3-character prefix is refused (exit 2), nothing settled", r.returncode == 2 and "too short" in r.stdout and not any(x.get("resolved") for x in rows_of("b8res")))
r = res("--resolve", "abcdef")
check("2 resolve: a prefix of two agent ids is refused (exit 2), nothing settled", r.returncode == 2 and "2 agent ids" in r.stdout and not any(x.get("resolved") for x in rows_of("b8res")))
r = res("--resolve", "done12")
check("2 resolve: a done/high row is no follow-up (exit 3), not marked", r.returncode == 3 and "no open follow-up" in r.stdout and not any(x.get("resolved") for x in rows_of("b8res")))
r = res("--resolve", "zz1")
check("2 resolve: a whole id shorter than 6 settles its own row", r.returncode == 0 and [x["agent_id"] for x in rows_of("b8res") if x.get("resolved")] == ["zz1"])
r = res("--resolve", "abcdef1")
check("2 resolve: a 7-character prefix of one agent settles that agent only",
      r.returncode == 0 and "resolved 1 entry" in r.stdout and sorted(x["agent_id"] for x in rows_of("b8res") if x.get("resolved")) == ["abcdef111", "zz1"])
r = run("status.py", "--unresolve", "abcdef1", "--session", "b8res")
check("2 unresolve: the same prefix reopens that agent only", r.returncode == 0 and [x["agent_id"] for x in rows_of("b8res") if x.get("resolved")] == ["zz1"])
r = run("status.py", "--unresolve", "abcdef", "--session", "b8res")
check("2 unresolve: a prefix of two agent ids is refused too (exit 2)", r.returncode == 2)

# 2. status.py header: the $ and the saving name how many agents were priced
ledger("b8price", [
    {"agent_id": "p1aaaaaa", "side": "R", "model": "haiku", "effort": "low", "status": "done", "confidence": "high", "tokens": 10000, "usd": 0.01, "base_usd": 0.2, "base_model": "opus"},
    {"agent_id": "p2aaaaaa", "side": "W", "model": "opus", "effort": "high", "status": "done", "confidence": "high"},
])
s = run("status.py", "--session", "b8price")
check("2 status header: 2 agents, 1 priced — the header says so", s.returncode == 0 and "2 agents" in s.stdout.splitlines()[0] and "(1 of 2 priced" in s.stdout.splitlines()[0])
s = run("status.py", "--session", "b8bill")
check("2 status header: all priced or none priced has no priced note", "priced" not in s.stdout.splitlines()[0])

# 2. status.py Context: from the --session state's transcript, not the newest state's
t1, t2 = Path(TMP, "t1.jsonl"), Path(TMP, "t2.jsonl")
t1.write_text(json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": 123000}}}) + "\n")
t2.write_text(json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": 456000}}}) + "\n")
Path(TMP, "st", "b8ctx.json").write_text(json.dumps({"root": str(PROJ), "transcript_path": str(t1), "last_prompt_ts": 1}))
ledger("b8ctx", [{"agent_id": "c1aaaaaa", "side": "R", "model": "haiku", "effort": "low", "status": "done", "confidence": "high"}])
time.sleep(0.05)
Path(TMP, "st", "b8other.json").write_text(json.dumps({"root": str(PROJ), "transcript_path": str(t2), "last_prompt_ts": time.time()}))
s = run("status.py", "--session", "b8ctx")
check("2 status Context: the named session's transcript (123K), not the newest state's (456K)", "Context:    123K tokens" in s.stdout and "456K" not in s.stdout)

# 3. overrides.py: a Close rule edit lands in the file where it lives; a key edit keeps its `# comment`
op = Path(TMP, "ovproj")
(op / ".claude").mkdir(parents=True)
(op / "CLAUDE.md").write_text("# P\n\n## abofles overrides\n- Break = 15  # team rule\n- Parallel = 3\n")
(op / ".claude" / "CLAUDE.md").write_text("## abofles overrides\n- Close: deploy = old rule\n")
ov = lambda req: run("overrides.py", "set", "--scope", "project", "--cwd", str(op), stdin=json.dumps(req), cwd=op)
r = ov({"close": {"Deploy": "new rule"}})
a, c = (op / "CLAUDE.md").read_text(), (op / ".claude" / "CLAUDE.md").read_text()
check("3 overrides: a Close rule living in .claude/CLAUDE.md is edited there", r.returncode == 0 and "- Close: deploy = new rule" in c and "old rule" not in c)
check("3 overrides: no second copy of the rule in the target CLAUDE.md", "Close:" not in a)
(op / "CLAUDE.md").write_text("# P\n\n## abofles overrides\n- Break = 15  # team rule\n- Close: deploy = target copy\n")
r = ov({"close": {"deploy": "one rule"}})
a, c = (op / "CLAUDE.md").read_text(), (op / ".claude" / "CLAUDE.md").read_text()
check("3 overrides: a rule in both files is edited in the target, the other copy removed", r.returncode == 0 and "- Close: deploy = one rule" in a and "Close:" not in c)
r = ov({"close": {"smoke": "run the smoke test"}})
check("3 overrides: a new rule is appended to the target", r.returncode == 0 and "- Close: smoke = run the smoke test" in (op / "CLAUDE.md").read_text() and "smoke" not in (op / ".claude" / "CLAUDE.md").read_text())
r = ov({"set": {"Break": "20"}})
a = (op / "CLAUDE.md").read_text()
check("3 overrides: a key edit keeps the trailing # comment", r.returncode == 0 and "- Break = 20  # team rule\n" in a)
r = ov({"set": {"Break": "25"}, "close": {"deploy": ""}})
a = (op / "CLAUDE.md").read_text()
check("3 overrides: a removal still reaches every project file", r.returncode == 0 and "deploy" not in a and "- Break = 25  # team rule" in a)

# 5. claims.py: a beat in the future is clamped to now, so it expires TTL later
sys.path.insert(0, str(HERE))
import claims as CL  # noqa: E402
now = time.time()
cs = [{"session": "A", "beat": now + 10 ** 7}, {"session": "B", "beat": now - 60}, {"session": "C", "beat": now - CL.TTL - 5}]
lv = CL.live(cs, now)
check("5 claims: a future beat is live now and clamped to now", [c["session"] for c in lv] == ["A", "B"] and cs[0]["beat"] <= now)
check("5 claims: the clamped beat drops out after TTL", CL.live(cs, now + CL.TTL + 5) == [])
if shutil.which("git"):
    repo = Path(TMP, "repo")
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], capture_output=True)
    store = repo / ".git" / "abofles-claims.json"
    store.write_text(json.dumps({"claims": [{"session": "A", "branch": "a", "files": [], "since": 1, "beat": int(now) + 10 ** 7}]}))
    r = run("claims.py", "claim", "--session", "B", "--branch", "b", cwd=repo)
    st_ = json.loads(store.read_text())["claims"]
    check("5 claims: the next locked write stores the clamped beat", r.returncode == 0 and next(c for c in st_ if c["session"] == "A")["beat"] <= time.time())

# 5. gen_matrix.py: an `ov` cell must be model·effort of the hook's tables
import gen_matrix as GM  # noqa: E402
for bad in ("opsu·high", "opus-high", "opus·hihg", "opus", "·high"):
    try:
        GM.parse_line(f"Some Topic | T2 | sig | ov Work={bad}")
        check(f"5 gen_matrix: ov Work={bad} is refused", False)
    except ValueError as e:
        check(f"5 gen_matrix: ov Work={bad} is refused with the cell named", "bad cell" in str(e))
check("5 gen_matrix: a good cell parses", GM.parse_line("Some Topic | T2 | sig | ov Work=fable·medium, Read=haiku·low")[2] == {"Work": "fable·medium", "Read": "haiku·low"})

# 5. hooks/run.py: keep_good never copies a save that is broken (a save landing during the run)
hd = Path(TMP, "hooks")
hd.mkdir()
shutil.copy2(HOOKS / "run.py", hd / "run.py")
lg = Path(TMP, "lg", "abofles_hook.py")
GOOD_SRC = "def main():\n    pass\n"
(hd / "abofles_hook.py").write_text(GOOD_SRC)
r = subprocess.run([sys.executable, str(hd / "run.py")], capture_output=True, text=True, env=ENV)
check("5 run.py: a whole run keeps the last-good copy", r.returncode == 0 and lg.exists() and lg.read_text() == GOOD_SRC
      and int(lg.stat().st_mtime) == int((hd / "abofles_hook.py").stat().st_mtime))
BROKEN_SAVE = ("import os\n\ndef main():\n    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'abofles_hook.py')\n"
               "    open(p, 'w').write('def main(:\\n    pass\\n')  # a half-written save lands while the hook runs\n")
(hd / "abofles_hook.py").write_text(BROKEN_SAVE)
r = subprocess.run([sys.executable, str(hd / "run.py")], capture_output=True, text=True, env=ENV)
check("5 run.py: a broken save during the run is never copied (last-good unchanged)", r.returncode == 0 and lg.read_text() == GOOD_SRC)
r = subprocess.run([sys.executable, str(hd / "run.py")], capture_output=True, text=True, env=ENV)
check("5 run.py: the next run loads the last-good copy, which still works", r.returncode == 0 and "running the last good copy" in r.stderr and lg.read_text() == GOOD_SRC)
shutil.rmtree(Path(TMP, "lg"))
(hd / "abofles_hook.py").write_text(BROKEN_SAVE)
subprocess.run([sys.executable, str(hd / "run.py")], capture_output=True, text=True, env=ENV)
check("5 run.py: with no last-good yet, a broken save during the run creates none", not lg.exists())

# E4. memo.py receipt: a receipt in a near form is put in the arrow form and recorded; prose is refused, the missing fields named
sys.path.insert(0, str(HOOKS))
import abofles_hook as H  # noqa: E402
RP = Path(TMP, "rproj")
RP.mkdir()


def rsession(n):
    sid = f"{n:08x}-0000-4000-8000-000000000000"
    Path(TMP, "st", f"{sid}.json").write_text(json.dumps({"root": str(RP), "started": int(time.time()), "task_started": int(time.time()), "spawns_since_receipt": 1, "last_prompt_ts": 1}))
    return sid


def receipt(n, text):
    """(the run, the stored receipt's text, the session's Journal) of `memo.py receipt` in a fresh session with one agent started."""
    sid = rsession(n)
    r = run("memo.py", "receipt", "--session", sid, stdin=text, cwd=RP)
    return r, (H.load_state(sid).get("receipt_saved") or {}).get("text") or "", H.sess_read(str(RP), sid)["Journal"]


# the four inputs that were refused in real sessions (line for line; the projects' own words replaced)
REFUSED = {
    "no 🧾 line, `done: x` lines": """done: step 6 built (16 routes list/edit/check/publish, snapshot), 1132 tests pass, docs 04 v0.9 + 03 notes + README, PDFs rebuilt; not committed
why: step 6 per plan step6-plan.md
check: verifier PASS 1124→1132 after fixes; QA code flows PASS; re-check: direct case PASS, cross case h4/h5 + h7/h8 FAIL (owner call)
workflow: Plan ✓ · Work A,B,C,D ✓ · Verify ✓ · QA ✓ · Security ✗ (cross case open) · fix ✓ · docs ✓
open: owner choice on cross case (drop vs generic+limit vs accept); low: list counts locked, Changed() echoes locked cells; 6 «اقتراح» rows review
next: fix cross case per owner choice, then commit/push on ask""",
    "own header, `- done: x` lines": """🧾 **Receipt** · step 6
- done: step 6 built (16 routes list/edit/check/publish, snapshot), 1132 tests pass, docs 04 v0.9 + 03 notes + README, PDFs rebuilt; not committed
- why: step 6 per plan step6-plan.md
- check: verifier PASS; QA code flows PASS; re-check direct case PASS, cross case h4/h5 + h7/h8 FAIL (owner call)
- workflow: Plan ✓ · Work A,B,C,D ✓ · Verify ✓ · QA ✓ · Security ✗ cross case open · fix ✓ · docs ✓
- open: owner choice on cross case; low: list counts locked, Changed() echoes locked cells; 6 «اقتراح» rows review
- next: fix cross case per owner choice, then commit/push on ask""",
    "own header, `- `done`: x` lines": """🧾 **Abo Fles** · 1 Agent (Plan Fable 5.2 · Medium)
- `done`: icon round 6: study and three icons in design/v6
- `why`: user rejected round 5 and asked for another idea
- `check`: preview.png viewed by the main session
- `open`: owner picks an icon
- `next`: owner's choice""",
    "own header, arrows, no `open`": """🧾 **Abo Fles** · 1 Agent
- `done` → Boards 4 v77 + 5 v16, tag «قبل» is now «بعد» (owner picked); republished (v51, v27); commit on origin/main
- `workflow` → change · Normal → Work
- `check` → tag rendered uncut on Board 4 in the browser
- `next` → owner review""",
}
for n, (name, text) in enumerate(REFUSED.items(), 1):
    r, stored, journal = receipt(0xE4000000 + n, text + "\n")
    check(f"E4 receipt ({name}): recorded, exit 0", r.returncode == 0 and "receipt recorded" in r.stdout)
    src = [l for l in text.splitlines() if not l.startswith("🧾")]
    want = [f"- `{f}` → " for f in H.RC_FIELDS if any(l.lstrip("- `").startswith(f) for l in src)]
    check(f"E4 receipt ({name}): stored in the arrow form under a 🧾 line", stored.startswith("🧾 ") and len(want) >= 4 and all(sum(l.startswith(w) for l in stored.splitlines()) == 1 for w in want))
    rc = H.parse_receipt(stored) or {}
    value = {m.group(1): m.group(2) for m in (re.match(r"[- `]*(\w+)`?(?::| →) (.+)$", l) for l in src)}
    check(f"E4 receipt ({name}): every field keeps its words", len(value) >= 4 and all(rc.get(k) == v for k, v in value.items()))
    check(f"E4 receipt ({name}): the memo's Journal has it", journal.count("done: " + rc.get("done", "?")[:15]) == 1)
    check(f"E4 receipt ({name}): `open` is the given one, else none", rc.get("open") == ("none" if n == 4 else value.get("open")))
    if n == 1:
        check("E4 receipt: with no 🧾 line the task's computed header comes first", stored.startswith("🧾 **1 Agent ·") and len(stored.splitlines()) == 7)
    if n == 4:
        check("E4 receipt: the added `open` stands before `next`", [l.split("`")[1] for l in stored.splitlines()[1:]] == ["done", "workflow", "check", "open", "next"])

for n, (name, text, code, names) in enumerate((
        ("plain prose", "I fixed the cap and all the tests pass now. Nothing is open.", 2, ["`done`", "`check` or `why`", "`open`"]),
        ("prose with one field word", "I ran it all.\nNext: deploy on Monday.", 2, ["`done`", "`check` or `why`", "`open`"]),
        ("`done:` alone", "Done: I fixed the cap.", 2, ["`check` or `why`", "`open`"]),
        ("empty", "", 2, ["`done`"]),
        ("own header, `done` and `open` only", "🧾 **Receipt**\n- `done` → x\n- `open` → none", 3, ["`check` or `why`"]),
        ("open items under another name are never replaced by none", "🧾 **Abo Fles** · x\n- `done` → x\n- `check` → y\n- `open items` → owner decision: cap?", 2, ["`open`"]),
), 1):
    r, stored, journal = receipt(0xE4100000 + n, text)
    first = r.stdout.split("Record it again")[0]
    miss = first.partition("missing: ")[2].rstrip(". ")
    check(f"E4 receipt ({name}): refused, exit {code}, nothing stored", r.returncode == code and not stored and not journal)
    check(f"E4 receipt ({name}): names exactly what is missing", miss.startswith(names[0]) if name == "empty" else miss.split(", ") == names)
    check(f"E4 receipt ({name}): prints the form with the task's 🧾 line", any(l.startswith("🧾 **1 Agent ·") for l in r.stdout.splitlines()) and "\n- `done` → <" in r.stdout and "\n- `open` → <" in r.stdout)

GOOD = "🧾 **1 Agent · 1 u · Saved 1%** vs Opus 5.5\n- `done` →\n  - check: the cap\n  - open: a file\n- `check` → ok\n- `open` → none"
r, stored, _ = receipt(0xE4200001, GOOD)
check("E4 receipt: a right receipt is stored as given (sub-bullets that look like fields too)", r.returncode == 0 and stored == GOOD)
LONG = "🧾 **Receipt**\n- **Done:**\n" + "\n".join(f"  - file {i}" for i in range(14)) + "\n- **Check:** ok\n- **Open:** none"
r, stored, _ = receipt(0xE4200002, LONG)
check("E4 receipt: the model's own header over a long `done` list is recorded too", r.returncode == 0 and len((H.parse_receipt(stored) or {"items": {}})["items"].get("done", [])) == 14)
NO_OPEN = GOOD.rsplit("\n", 1)[0]
r, stored, _ = receipt(0xE4200003, NO_OPEN + "\n- `next` →\n  - owner review")
check("E4 receipt: `open` → none is added inside the receipt, before `next` and its sub-bullets", r.returncode == 0 and (H.parse_receipt(stored) or {}).get("open") == "none" and stored.endswith("- `open` → none\n- `next` →\n  - owner review"))
r, stored, _ = receipt(0xE4200004, GOOD + "\n\nAll tests pass.")
check("E4 receipt: prose after a receipt that has its `open` changes nothing", r.returncode == 0 and (H.parse_receipt(stored) or {}).get("open") == "none")
# an open item under another word is never recorded as `open` → none
for n, (name, text) in enumerate(((f"{'own' if own else 'computed' if own is False else 'no'} header, {what}", head + "- `done` → x\n- `check` → y\n" + line)
                                  for own, head in ((True, "🧾 **Abo Fles** · x\n"), (False, "🧾 **1 Agent · 1 u · Saved 1%** vs Opus 5.5\n"), (None, ""))
                                  for what, line in (("`todo`", "- `todo` → migrate prod DB by hand"), ("`blocked`", "- `blocked` → waiting on owner: delete data?"), ("`follow-ups`", "- `follow-ups` → rotate the leaked key"),
                                                     ("Still open:", "Still open: the owner must pick the cap before go-live"), ("prose", "\nI have NOT fixed it yet."))), 1):
    r, stored, journal = receipt(0xE4300000 + n, text)
    check(f"E4 receipt ({name}): refused, exit 2, names `open`, nothing stored", r.returncode == 2 and "missing: `open`." in r.stdout and not stored and not journal)

# E18. memo.py list: at most 20,000 characters; a longer memo is read part by part
LP = Path(TMP, "lproj")
LP.mkdir()
LSID = "e1800000-0000-4000-8000-000000000000"
Path(TMP, "st", f"{LSID}.json").write_text(json.dumps({"root": str(LP), "started": int(time.time()), "last_prompt_ts": 1}))


def decisions(n):
    sec = H.memo_read(str(LP))
    sec["Decisions"] = "\n".join(f"- 12-0{1 + i // 1000} {i // 60 % 24:02d}:{i % 60:02d} · by:you · question {i} about the «اقتراح» cap? → answer {i} " + "word " * 40 for i in range(n))
    H.memo_write(str(LP), sec)
    H.sess_write(str(LP), LSID, {"Now": "", "Journal": "", "Decisions": ""})


lst = lambda *a: run("memo.py", "list", "--json", *a, "--session", LSID, cwd=LP)
decisions(3)
r = lst()
small = json.loads(r.stdout) if r.returncode == 0 else {}
check("E18: a small memo lists whole, every part a list, in compact JSON", all(isinstance(small.get(p), list) for p in ("items", "decisions", "sessions", "projects"))
      and len(small["decisions"]) == 3 and r.stdout.count("\n") == 1 and '": ' not in r.stdout)
decisions(140)
whole = H.memo_apply(str(LP), "list", LSID, curator=True).value
check("E18: (fixture) the memo is over 40 KB", len(json.dumps(whole, ensure_ascii=False)) > 40_000 and len(whole["decisions"]) == 140)
r = lst()
big = json.loads(r.stdout) if r.returncode == 0 else {}
check("E18: a 40 KB memo lists in ≤ 20,000 chars and names the parts", 0 < len(r.stdout) <= 20_000 and big.get("counts") == {p: len(whole[p]) for p in ("items", "decisions", "sessions", "projects")}
      and all(f"--part {p}" in big.get("hint", "") for p in big["counts"]))
got, start, pages = [], 0, 0
while start is not None and pages < 20:
    r = lst("--part", "decisions", *(["--from", str(start)] if start else []))
    page = json.loads(r.stdout) if r.returncode == 0 else {}
    pages += 1
    check(f"E18: page {pages} is ≤ 20,000 chars", 0 < len(r.stdout) <= 20_000)
    got += page.get("decisions") or []
    start = page.get("more_from")
check("E18: --part decisions --from pages to the end, no row lost or repeated", 1 < pages < 20 and got == whole["decisions"])
r = lst("--part", "sessions")
page = json.loads(r.stdout) if r.returncode == 0 else {}
check("E18: a part that fits has all its rows and no more_from", page.get("sessions") and len(page["sessions"]) == len(whole["sessions"]) and "more_from" not in page and "decisions" not in page)
r = lst("--part", "decisions", "--from", "999")
check("E18: --from past the end gives no rows and no more_from", r.returncode == 0 and json.loads(r.stdout).get("decisions") == [] and "more_from" not in r.stdout)
for a in (["--part"], ["--part", "notes"], ["--from", "3"], ["--part", "items", "--from"], ["--part", "items", "--from", "x"], ["--part", "items", "--from", "-1"], ["--part=decisions"], ["--part", "items", "--from=3"], ["--part=items", "--from=3"], ["--part", "items", "--part", "sessions"]):
    r = lst(*a)
    check(f"E18: list {' '.join(a)}: usage + exit 2, no traceback", r.returncode == 2 and "usage" in r.stdout and "Traceback" not in r.stderr)

# MS. the main session's own spend: bill.py and status.py add it beside the agents (read from the state's transcript, never written back); the saving stays the agents'
def ms_line(mid, **u):
    usage = {"input_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 0, **u}
    return json.dumps({"type": "assistant", "message": {"id": mid, "role": "assistant", "model": "claude-opus-5-5", "content": [{"type": "text", "text": "x"}], "usage": usage}}) + "\n"


MTR = Path(TMP, "main.jsonl")
MTR.write_text(ms_line("m1", output_tokens=1000) + ms_line("m2", input_tokens=1_000_000))  # $0.02 + $4.00 at Opus 5.5
mnow = int(time.time())
for sid_ in ("b8main", "b8mainna", "b8mainsess"):
    Path(TMP, "st", f"{sid_}.json").write_text(json.dumps({"root": str(PROJ), "cwd": str(PROJ), "started": mnow - 600, "transcript_path": str(MTR)}))
AGENT_ROW = {"ts": mnow - 100, "agent_id": "w1mainaa", "side": "W", "model": "opus", "effort": "medium", "status": "done", "confidence": "high", "topic": "Pay",
             "tokens": 1000, "usd": 0.5, "base_usd": 0.6, "base_model": "opus"}
ledger("b8main", [AGENT_ROW])
ledger("b8mainsess", [{"ts": mnow - 100, "agent_id": "s1mainaa", "side": "Session", "model": "opus", "status": "done"}])
b = run("bill.py", "--session", "b8main")
check("MS bill: a Main session line and a Session total line after the agents' real spend; the agents' saving unchanged",
      b.returncode == 0 and "Main session: 1.0M tokens · $4.02" in b.stdout and "Session total: $4.52 (agents $0.50 + main $4.02)" in b.stdout
      and "saved $0.10 (17%)" in line_with(b.stdout, "Same tokens on") and b.stdout.index("Same tokens on") < b.stdout.index("Main session:")
      and "main_spend" not in json.loads(Path(TMP, "st", "b8main.json").read_text()))
b = run("bill.py", "--session", "b8main", "--history")
check("MS bill --history: the totals line ends with the main and the session total", b.returncode == 0 and line_with(b.stdout, "Total:").rstrip().endswith(" · main $4.02 · session total $4.52"))
b = run("bill.py", "--session", "b8mainna")
b2 = run("bill.py", "--session", "b8mainsess")
check("MS bill: no ledger, and no agents (a sub session only): the Main session line still prints",
      "no ledger for this session yet" in b.stdout and "Main session: 1.0M tokens · $4.02" in b.stdout
      and "no agents in this session yet" in b2.stdout and "Main session: 1.0M tokens · $4.02" in b2.stdout)
s = run("status.py", "--session", "b8main")
check("MS status: the headline appends the main and the total", s.returncode == 0 and s.stdout.splitlines()[0].endswith(" · main $4.02 · total $4.52")
      and "saved $0.10 (17%)" in s.stdout.splitlines()[0])
b, s = run("bill.py", "--session", "b8bill"), run("status.py", "--session", "b8bill")
check("MS old state (no transcript, no main_spend): bill and status print as before",
      b.returncode == 0 and "Main session" not in b.stdout and "Session total" not in b.stdout and " · main " not in s.stdout.splitlines()[0])
LED2 = Path(TMP, "led_all")
LED2.mkdir()
for sid_, ms_ in (("b8allA", {"tokens": 1000, "usd": 1.0, "unpriced_tokens": 0}), ("b8allB", {"tokens": 2000, "usd": 2.0, "unpriced_tokens": 0}), ("b8allC", None)):
    (LED2 / f"{sid_}.jsonl").write_text(json.dumps(dict(AGENT_ROW, agent_id=f"w{sid_}")) + "\n")
    Path(TMP, "st", f"{sid_}.json").write_text(json.dumps({"root": str(PROJ), "cwd": str(PROJ), "started": mnow - 600, **({"main_spend": ms_} if ms_ else {})}))
b = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "bill.py"), "--all"], cwd=str(PROJ), capture_output=True, text=True, env=dict(ENV, ABOFLES_LEDGER_DIR=str(LED2)))
check("MS bill --all: the stored main spend of each ledger's session summed, N of M recorded; the session total says `at least` while some are missing",
      b.returncode == 0 and "Main sessions (2 of 3 recorded): 3K tokens · $3.00" in b.stdout
      and "Session total: at least $4.50 (agents $1.50 + main $3.00 · 2 of 3 main sessions recorded)" in b.stdout)
b = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "bill.py"), "--all", "--history"], cwd=str(PROJ), capture_output=True, text=True, env=dict(ENV, ABOFLES_LEDGER_DIR=str(LED2)))
check("MS bill --all --history: the totals line's session total says `at least` and names N of M",
      b.returncode == 0 and line_with(b.stdout, "Total:").rstrip().endswith(" · main $3.00 · session total at least $4.50 (2 of 3 main sessions recorded)"))

# CH13. the clear hint after a recorded receipt: `memo.py receipt` closes the task, the same turn's Stop hints (no pane: a systemMessage), status.py prints the line
CP = Path(TMP, "clearproj")
CP.mkdir()
CSID = "c1300000-0000-4000-8000-000000000000"
CTR = Path(TMP, "clear.jsonl")
CTR.write_text(json.dumps({"type": "assistant", "message": {"id": "m1", "role": "assistant", "model": "claude-opus-5-5", "content": [{"type": "text", "text": "Recorded."}],
                                                            "usage": {"input_tokens": 210_000, "output_tokens": 1}}}) + "\n")
cnow = int(time.time())
Path(TMP, "st", f"{CSID}.json").write_text(json.dumps({"root": str(CP), "cwd": str(CP), "started": cnow - 600, "first_started": cnow - 600, "agents_at": cnow, "task_started": cnow - 300,
                                                       "turn_ts": cnow - 60, "spawns_since_receipt": 1, "last_prompt_ts": cnow - 60, "session_role": "main", "sub_route": None,
                                                       "gate": "auto", "transcript_path": str(CTR)}))
ledger(CSID, [{"ts": cnow - 200, "agent_id": "w13aaaaa", "side": "Work", "topic": "Unit Test", "tier": 2, "model": "opus", "effort": "medium", "status": "done", "confidence": "high"}])
r = run("memo.py", "receipt", "--session", CSID, stdin="🧾 **1 Agent · 1K Tokens · $0.10** vs Opus 5.5\n- `done` → the cap is in\n- `open` → none\n- `next` → run the tests\n", cwd=CP)
closed13 = r.returncode == 0 and not H.load_state(CSID).get("spawns_since_receipt") and (H.load_state(CSID).get("receipt_saved") or {}).get("closed") is True
r = subprocess.run([sys.executable, str(HOOKS / "abofles_hook.py"), "receipt"], input=json.dumps({"session_id": CSID, "cwd": str(CP), "transcript_path": str(CTR), "last_assistant_message": "Recorded."}),
                   capture_output=True, text=True, env=ENV)
out13 = json.loads(r.stdout) if r.stdout.strip() else {}
check("CH13: memo.py receipt closes the task; the same turn's Stop prints the clear hint (systemMessage, /clear alone on its line, no decision)",
      closed13 and r.returncode == 0 and "\n/clear\n" in out13.get("systemMessage", "") and "context 210K" in out13.get("systemMessage", "") and "decision" not in out13
      and (H.load_state(CSID).get("clear_hint") or {}).get("tokens") == 210_000)
r = run("status.py", "--session", CSID, cwd=CP)
check("CH13: status.py prints the clear line under the Context line", r.returncode == 0 and "Context:" in r.stdout and "Next task unrelated? Start clean:\n/clear\n" in r.stdout
      and r.stdout.index("Context:") < r.stdout.index("/clear"))
for n13, want13 in ((2, "context 210K. 2 open items are saved in the memo. Next task"), (None, "context 210K. Next task")):  # None: a state from before the count
    st13 = H.load_state(CSID)
    st13["clear_hint"] = {"tokens": 210_000, **({"open": n13} if n13 is not None else {})}
    H.save_state(CSID, st13)
    r = run("status.py", "--session", CSID, cwd=CP)
    check(f"CH22: status.py's clear line with {n13} saved items", r.returncode == 0 and want13 in r.stdout)

# 5.5 and 5.6 rows of one alias: bill, history and status name the version that ran
ledger("b8ver", [{"ts": 1_797_900_000 + i, "side": "Work", "model": "opus", "effort": "high", "topic": "T", "tier": 3, "status": "done", "confidence": "high", "agent_id": f"v{i}",
                  "tokens": 1000, "usd": 0.1, "base_usd": 0.1, **({"resolved_model": m} if m else {})} for i, m in enumerate(("claude-opus-5-5", "claude-opus-5-6", None))])
r = run("bill.py", "--session", "b8ver")
check("bill: a bar per version (Opus 5.5 · High 1, Opus 5.6 · High 2)", re.search(r"Opus 5\.5 · High\s+1 ", r.stdout) and re.search(r"Opus 5\.6 · High\s+2 ", r.stdout))
r = run("bill.py", "--history", "--session", "b8ver")
check("bill --history: each line names its version", [("Opus 5.5" in l, "Opus 5.6" in l) for l in r.stdout.splitlines()[:3]] == [(True, False), (False, True), (False, True)])
r = run("status.py", "--session", "b8ver")
check("status: agents per version, the current one last", re.search(r"Opus 5\.5\s.* 1\n  Opus 5\.6\s.* 2\n", r.stdout))

# week.py: this week's spend from the transcripts
WH = Path(TMP, "wk")
WP = WH / "projects" / "-p"
WCACHE = Path(TMP, ".abofles", "week", "cache.json")
RESETS = "2026-12-26T14:00:00Z"
W1, W2 = "11111111-aaaa", "22222222-bbbb"
M1 = 1_000_000


def wl(mid, model="claude-opus-5-6", ts="2026-12-20T10:00:00.000Z", sid=None, **usage):
    return json.dumps({"type": "assistant", "timestamp": ts, "sessionId": sid, "message": {"id": mid, "role": "assistant", "model": model, "usage": usage}}) + "\n"


def wput(rel, text, mode="w", mtime=None):
    p = WP / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, mode) as fh:
        fh.write(text)
    t = mtime or 1_797_800_000  # 2026-12-20: inside the window whatever today's date is
    os.utime(p, (t, t))
    return p


def week(*args, env=None):
    e = {k: v for k, v in ENV.items() if k not in ("ABOFLES_CLAUDE_HOME", "CLAUDE_CONFIG_DIR")}
    r = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "week.py"), *args], capture_output=True, text=True, env={**e, **(env or {"ABOFLES_CLAUDE_HOME": str(WH)})})
    return json.loads(r.stdout) if r.returncode == 0 else r


wk = lambda sid=W1, resets=RESETS, **k: week("--resets", resets, "--session", sid, "--json", **k)
wput(f"{W1}.jsonl", wl("m1", output_tokens=1) + wl("m1", output_tokens=M1) + wl("old", ts="2026-12-19T13:59:59Z", output_tokens=M1) + wl("late", ts=RESETS, output_tokens=M1)
     + wl("s1", model="<synthetic>", output_tokens=5) + "not json \"usage\" \"assistant\"\n")  # $20: the last usage line, inside the window
wput(f"{W1}/subagents/agent-a.jsonl", wl("a1", model="claude-opus-5-5", output_tokens=M1) + wl("a2", model="claude-haiku-5-5", input_tokens=M1)  # $20 + $0.50 (a long prompt: 5x)
     + wl("a3", model="claude-sonnet-5-6", cache_creation_input_tokens=M1, cache_creation={"ephemeral_1h_input_tokens": M1}, cache_read_input_tokens=M1))  # $4 + $0.10
wput(f"{W1}/subagents/workflows/w1/agent-b.jsonl", wl("b1", output_tokens=M1))  # $20
wput(f"{W2}.jsonl", wl("x1", model="gpt-9", input_tokens=7) + wl("x2", model="claude-fable-5-2", output_tokens=M1))  # $40, 7 unpriced tokens
wput("33333333.jsonl", wl("z1", output_tokens=M1), mtime=1_797_000_000)  # not written since the window started
want = {"v": 1, "start": "2026-12-19T14:00:00Z", "usd": 104.6, "unpriced_tokens": 7,
        "session": {"main": 20.0, "agents": 44.6, "by_model": {"Haiku 5.5": 0.5, "Opus 5.5": 20.0, "Opus 5.6": 20.0, "Sonnet 5.6": 4.1}}}
check("week: window, last usage line, own price with cache and long-prompt rates, main and agents by version, unpriced tokens", wk() == want)
check("week: the same from the cache; another session's own numbers; an unknown one is 0",
      wk() == want and wk(W2)["session"] == {"main": 40.0, "agents": 0, "by_model": {}} and wk("nope")["session"] == {"main": 0.0, "agents": 0, "by_model": {}} and wk("nope")["usd"] == 104.6)
c = json.loads(WCACHE.read_text())
c["files"][f"-p/{W2}.jsonl"]["msgs"]["x2"][1] = 1.0
WCACHE.write_text(json.dumps(c))
half = wl("m2", output_tokens=M1)
wput(f"{W1}.jsonl", half[:40], "a")
check("week: an unchanged file is not read again; a half-written line waits", wk()["usd"] == 65.6)
wput(f"{W1}.jsonl", half[40:] + wl("m2", input_tokens=M1, output_tokens=M1), "a")
check("week: only what a file grew by is read; a repeated id replaces its cost", wk()["usd"] == 89.6 and wk()["session"]["main"] == 44.0)
wput(f"{W2}.jsonl", wl("x2", model="claude-fable-5-2", output_tokens=M1))
check("week: a shorter file is read from 0", wk()["usd"] == 128.6 and wk()["unpriced_tokens"] == 0)
wput("44444444.jsonl", wl("m1", output_tokens=M1) + wl("n1", output_tokens=M1), mtime=1_797_900_000)
check("week: a message a resumed session copied counts once, for the session that sent it", wk()["usd"] == 148.6 and wk("44444444")["session"]["main"] == 20.0 and wk()["session"]["main"] == 44.0)
for bad in ("", "{", "[]", json.dumps({**json.loads(WCACHE.read_text()), "files": {"x": {"size": "1"}}}),
            *(re.sub(r'("-p/11111111-aaaa\.jsonl":.*?"m1":\["claude-opus-5-6",)20\.0', r"\g<1>" + v, WCACHE.read_text(), count=1) for v in ("Infinity", "NaN", "-1.0"))):
    WCACHE.write_text(bad)
    check(f"week: a damaged cache ({bad[:12]!r}, {[v for v in ('Infinity', 'NaN', '-1.0') if v in bad]}) is a full read", wk()["usd"] == 148.6 and json.loads(WCACHE.read_text())["head"]["start"] == want["start"])
# a fork: the original goes on after it (written last), both files start at the same time, the copied lines keep the original's session id
WF = Path(TMP, "wf") / "projects" / "-p"
WP, keep_wp = WF, WP
O1, F1, O2, F2 = "99999999-orig", "00000000-fork", "88888888-orig", "00000001-fork"  # the forks' names sort first
wput(f"{F1}.jsonl", wl("p1", sid=O1, output_tokens=M1) + wl("p2", sid=F1, output_tokens=M1), mtime=1_797_800_000)
wput(f"{O1}.jsonl", wl("p1", sid=O1, output_tokens=M1) + wl("p3", sid=O1, output_tokens=M1), mtime=1_797_900_000)
# a copy whose lines were given the new session's id: the file that started first has them (its first line is no message and before the window)
wput(f"{F2}.jsonl", wl("q1", sid=F2, output_tokens=M1) + wl("q2", sid=F2, output_tokens=M1), mtime=1_797_800_000)
wput(f"{O2}.jsonl", json.dumps({"type": "queue-operation", "timestamp": "2026-12-01T00:00:00Z"}) + "\n" + wl("q1", sid=O2, output_tokens=M1), mtime=1_797_900_000)
WP, we = keep_wp, {"ABOFLES_CLAUDE_HOME": str(WF.parent.parent)}
for when in ("full read", "from the cache"):
    check(f"week: a copied message is the original session's, though that file was written last ({when})",
          [wk(s, env=we)["session"]["main"] for s in (O1, F1, O2, F2)] == [40.0, 20.0, 20.0, 20.0] and wk(env=we)["usd"] == 100.0)
if hasattr(os.stat(TMP), "st_birthtime"):
    # a copy given the new session's id and the same first message: the file made first has it, though the fork's name sorts first
    WB = Path(TMP, "wb") / "projects" / "-p"
    WP, keep_wp = WB, WP
    wput("99999999-made.jsonl", wl("r1", sid="99999999-made", output_tokens=M1), mtime=1_797_800_000)
    wput("00000000-copy.jsonl", wl("r1", sid="00000000-copy", output_tokens=M1), mtime=1_797_900_000)
    WP, wb = keep_wp, {"ABOFLES_CLAUDE_HOME": str(WB.parent.parent)}
    check("week: a tie on the first message goes to the file made first", [wk(s, env=wb)["session"]["main"] for s in ("99999999-made", "00000000-copy")] == [20.0, 0.0])
check("week: a jitter of seconds, an offset and a long fraction keep the window", all(wk(resets=v)["start"] == want["start"] for v in ("2026-12-26T13:59:59.912345678Z", "2026-12-26T17:00:00+03:00", "2026-12-26T14:00:01+0000")))
check("week: a new window drops the cache", wk(resets="2026-12-27T14:00:00Z")["usd"] == 20.0 and json.loads(WCACHE.read_text())["head"]["start"] == "2026-12-20T14:00:00Z")
check("week: CLAUDE_CONFIG_DIR is followed; no Claude folder is $0", wk(env={"CLAUDE_CONFIG_DIR": str(WH)})["usd"] == 148.6 and wk(env={"CLAUDE_CONFIG_DIR": str(WH / "none")})["usd"] == 0)
WCACHE.unlink()
ps = [subprocess.Popen([sys.executable, "-X", "utf8", str(HERE / "week.py"), "--resets", RESETS, "--session", W1], stdout=subprocess.PIPE, text=True,
                       env={**ENV, "ABOFLES_CLAUDE_HOME": str(WH)}) for _ in range(6)]
check("week: six at once agree and leave a whole cache and no temp file", len({p.communicate()[0] for p in ps}) == 1 and wk()["usd"] == 148.6 and sorted(p.name for p in WCACHE.parent.iterdir()) == ["cache.json", "lock"])
for a in (["--resets", "soon"], ["--resets", "2026-13-40T00:00:00Z"], ["--resets", "0001-01-02T00:00:00Z"], ["--resets"], [], ["--resets", RESETS, "--x"]):
    r = week(*a)
    check(f"week: {a} -> exit 2, one line on stderr", isinstance(r, subprocess.CompletedProcess) and r.returncode == 2 and not r.stdout and len(r.stderr.strip().splitlines()) == 1)

shutil.rmtree(TMP, ignore_errors=True)
if FAILS:
    print(f"{len(FAILS)} FAILED")
    sys.exit(1)
print("ALL PASS")
