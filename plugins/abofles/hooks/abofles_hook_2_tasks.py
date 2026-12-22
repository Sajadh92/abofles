# ── Task list: keep the session's list (the app's update_plan, TodoWrite, Task*) moving with the work ──────────────────
PLAN_TOOLS = ("mcp__ccd_turn__update_plan", "mcp__ccd_turn__wrap_up", "TodoWrite", "TaskCreate", "TaskUpdate")
PLAN_ASK_NOTE = ("abofles: a task list is open. If this message asks for anything new (a change, a fix, a check, a test), add it as its own step "
                 "now — `update_plan` with the whole list, the new step(s) in order, the one you start `in_progress` — before you work on it, and tick "
                 "each step the moment it ends. The person follows the work on that list, not in the messages.")


def tasks_nudge_every(cwd):
    """`- Tasks nudge = N | off` (default 12): tool calls with no list update before the tick note; None = no notes at all."""
    if first_word(override_value(cwd, "Tasks nudge")) in OFF_WORDS:
        return None
    return number_override(cwd, "Tasks nudge")


PLAN_STEP_MAX = 200  # steps kept in the mirror
PLAN_TEXT_MAX = 300  # characters per step


def plan_step(x, key="content"):
    """One step of a list call as {content, status}, or None."""
    if not isinstance(x, dict):
        return None
    t = re.sub(r"\s+", " ", str(x.get(key) or x.get("content") or "")).strip()
    return {"content": clip(t, PLAN_TEXT_MAX), "status": plan_status(x.get("status"))} if t else None


def plan_status(v):
    """A step status as the pane's statusOf reads it: `done` / `completed` -> completed, `in_progress`, anything else pending."""
    v = str(v or "")
    return "completed" if v in ("done", "completed") else v if v == "in_progress" else "pending"


def plan_int(v):
    """A step number of a list call: an int, or a string of digits ("3") the app reads the same; else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    return int(v.strip()) if isinstance(v, str) and re.fullmatch(r"[0-9]+", v.strip()) else None  # ASCII only: "²" is a digit to isdigit, not to int


def plan_true(v):
    """`advance` as the app reads it: boolean true, or the string "true"."""
    return v is True or isinstance(v, str) and v.strip().lower() == "true"


def plan_task_id(resp, s):
    """The id a TaskCreate gave its task: from the result (`{"task": {"id": …}}`, `{"id": …}` or the text `Task #N …`), else the next number
    after the Task* steps already in the list (Claude Code numbers them 1, 2, … per list)."""
    r = resp.get("task") if isinstance(resp, dict) and isinstance(resp.get("task"), dict) else resp
    if isinstance(r, dict) and r.get("id") not in (None, ""):
        return str(r["id"])
    m = re.search(r"\bTask #?(\d+)\b", resp if isinstance(resp, str) else json.dumps(resp) if resp else "")
    return m.group(1) if m else str(1 + sum(1 for x in s if "id" in x))


def plan_apply(prev, tool, ti, resp=None):
    """The list ({content, status} per step; a Task* step carries its `id` too) after one call, as far as the hook can tell. A TaskCreate
    adds an open step under the id its result names; a TaskUpdate sets the status of the step with its `taskId` (`deleted` takes it out) and
    its `subject` renames it. The app's wrap_up "also checks off the task list": the last step in work is done when nothing waits behind it, unless
    the call says `blocked`; with steps still pending it changes no status (it only hides the list: plan_wrapped says so), and a later advance, done or
    start applies to the same list again ("step 2 of 5 is in progress" after a wrap-up with 4 open); a start keeps any other step in progress
    ("steps 1, 3 of 4 are in progress"). Mirrors applyPlan in the pane's tasks.tsx."""
    s = [dict(x) for x in prev or []]
    closed = bool(s) and all(x["status"] == "completed" for x in s)
    if tool == "mcp__ccd_turn__wrap_up":
        if not plan_true(ti.get("blocked")) and not any(x["status"] == "pending" for x in s):
            for x in s:
                x["status"] = "completed"
        return s  # with a step still pending, every status is kept
    if tool == "TodoWrite":
        if not isinstance(ti.get("todos"), list):
            return s  # no list in the call: nothing to set (never a clear)
        return [y for y in (plan_step(x) for x in ti["todos"]) if y][:PLAN_STEP_MAX]
    if tool == "TaskCreate":
        y = plan_step({"content": ti.get("subject") or ti.get("description")})
        base = [] if closed else s  # a finished list makes room for the next one
        return (base + [{**y, "id": plan_task_id(resp, base)}])[:PLAN_STEP_MAX] if y else s
    if tool == "TaskUpdate":
        tid, st_ = str(ti.get("taskId") or ti.get("id") or ""), ti.get("status")
        if st_ == "deleted":
            return [x for x in s if x.get("id") != tid]
        sub = re.sub(r"\s+", " ", str(ti.get("subject") or "")).strip()
        for x in s:
            if tid and x.get("id") == tid:
                if st_ not in (None, ""):  # no status in the call (a subject change): the step keeps its own
                    x["status"] = plan_status(st_)
                if sub:
                    x["content"] = clip(sub, PLAN_TEXT_MAX)
        return s
    if isinstance(ti.get("items"), list):  # a whole list: the app takes it as it is and ignores any advance / done / start of the same call
        return [y for y in (plan_step(x) for x in ti["items"]) if y][:PLAN_STEP_MAX]
    done = ti.get("done")
    for n in done if isinstance(done, list) else [done] if done is not None else []:
        n = plan_int(n)
        if n is not None and 0 < n <= len(s):
            s[n - 1]["status"] = "completed"
    n = plan_int(ti.get("start"))
    if n is not None and 0 < n <= len(s):
        s[n - 1]["status"] = "in_progress"  # any other step in progress stays so: the app shows both
    if plan_true(ti.get("advance")):
        cur = next((i for i, x in enumerate(s) if x["status"] == "in_progress"), -1)
        if cur >= 0:
            s[cur]["status"] = "completed"
        nxt = next((i for i, x in enumerate(s) if i > cur and x["status"] == "pending"), None)
        nxt = nxt if nxt is not None else next((i for i, x in enumerate(s) if x["status"] == "pending"), None)
        if nxt is not None:
            s[nxt]["status"] = "in_progress"
    return s


def plan_wrapped(tool, items):
    """The display flag after one list call: the app's wrap_up hides a list (closed for display, its statuses kept); any other list call
    shows it again (an advance, done or start resumes it; a new list replaces it). An empty or finished list is never wrapped."""
    return tool == "mcp__ccd_turn__wrap_up" and any(x.get("status") != "completed" for x in items or [])


def plan_call(items, wrapped, tool, ti, resp=None):
    """(items, wrapped) after one list call. A second wrap_up on a wrapped list changes nothing: a step the first one left open (blocked, or pending)
    is ticked only by a list call that names it, never by the end of a later turn."""
    if wrapped and tool == "mcp__ccd_turn__wrap_up":
        return items, True
    if wrapped and tool == "TaskUpdate" and str(ti.get("taskId") or ti.get("id") or "") not in {x.get("id") for x in items or []}:
        return items, True  # it names no step of this list: nothing changed, so the list stays closed
    items = plan_apply(items, tool, ti, resp)
    return items, plan_wrapped(tool, items)


def plan_texts(st):
    """The step texts of the session's task list and of the one it replaced last (st plan_prev): Left lines that are the list's, never left work."""
    return [x.get("content") or "" for x in ((st or {}).get("plan") or {}).get("items") or [] if isinstance(x, dict)] + list((st or {}).get("plan_prev") or [])


def plan_strip(st):
    """The step texts a Left line may be dropped for as the list's own line: plan_texts, but never a line the memo had before a list took it in
    (st plan_absorbed) unless its step was completed, and never an unfinished step of a list that is no longer live (a wrapped one: its open
    steps are left work). Nothing leaves the Now without evidence."""
    pl = (st or {}).get("plan") or {}
    status = {x.get("content"): x.get("status") for x in pl.get("items") or [] if isinstance(x, dict)}
    own = now_own(st)
    live = plan_live(pl)
    return [t for t in plan_texts(st) if not (t in own and status.get(t) != "completed") and (live or status.get(t, "completed") == "completed")]


def now_own(st):
    """The Left / Next texts that are the memo's own although a task list names them: lines it had before a list took them in (st plan_absorbed)
    and the open steps a list left when it closed (st now_own). Only their step's completion or evidence takes them out (now_guard)."""
    return set((st or {}).get("plan_absorbed") or {}) | set((st or {}).get("now_own") or [])


def plan_absorb(st, before, prev_items, items, closing):
    """Remember the Now's own Left / Next lines a list takes in (`before` = [(label, text)] of the Now before this call; st plan_absorbed {text: label})
    and return [(label, text)] to put back: a taken-in line whose step left the list unfinished, or every unfinished one when the list closes."""
    prev_c = {x.get("content") for x in prev_items or [] if isinstance(x, dict)}
    status = {x.get("content"): x.get("status") for x in items or [] if isinstance(x, dict)}
    prev_s = {x.get("content"): x.get("status") for x in prev_items or [] if isinstance(x, dict)}
    absorbed = dict(st.get("plan_absorbed") or {})
    for lab, t in before:
        if t in status and t not in prev_c and t not in absorbed:
            absorbed[t] = lab
    back = [(lab, t) for t, lab in absorbed.items()
            if (t not in status and prev_s.get(t) != "completed") or (closing and status.get(t) not in (None, "completed"))]
    keep = {t: lab for t, lab in absorbed.items() if t in status and status[t] != "completed" and not closing}
    fin = [t for t in absorbed if status.get(t) == "completed"]
    if fin:  # the memo's own line whose step the list completed: it may leave the Now as done (now_guard), whenever that Now is next rewritten
        st["plan_done"] = [*[x for x in st.get("plan_done") or [] if x not in fin], *fin][-20:]
    if keep:
        st["plan_absorbed"] = keep
    else:
        st.pop("plan_absorbed", None)
    return back


def plan_live(plan):
    """True when a stored list (st["plan"]) is open for the nudges and the memo: an unfinished step, and not hidden by a wrap_up."""
    plan = plan if isinstance(plan, dict) else {}
    return not plan.get("wrapped") and any(isinstance(x, dict) and x.get("status") != "completed" for x in plan.get("items") or [])


def plan_replay(path):
    """(items, wrapped) of the session's newest task list rebuilt from its transcript (the main session's own list calls, in order, each once), or
    None when it made none. A call the app refused (an error result) changed nothing and is left out. Other lines are skipped unparsed."""
    try:
        f = open(path, encoding="utf-8", errors="replace")
    except Exception:
        return None
    calls, refused = {}, set()
    with f:
        for l in f:
            if not any(t in l for t in PLAN_TOOLS) and not ("is_error" in l and "tool_result" in l):
                continue
            try:
                d = json.loads(l)
            except Exception:
                continue
            m = d.get("message") if isinstance(d, dict) and d.get("type") in ("assistant", "user") and not d.get("isSidechain") else None
            for c in (m.get("content") if isinstance(m, dict) else None) or []:
                if not isinstance(c, dict):
                    continue
                if d["type"] == "assistant" and c.get("type") == "tool_use" and c.get("name") in PLAN_TOOLS:
                    calls.setdefault(c.get("id"), (c["name"], c.get("input") or {}))
                elif c.get("type") == "tool_result" and c.get("is_error") is True:
                    refused.add(c.get("tool_use_id"))
    items, wrapped, any_ = [], False, False
    for i, (name, ti) in calls.items():
        if i not in refused:
            items, wrapped = plan_call(items, wrapped, name, ti)
            any_ = True
    return (items, wrapped) if any_ else None


def plan_from_transcript(path):
    """The items of plan_replay, or None."""
    r = plan_replay(path)
    return r[0] if r else None


def plan_seed(st):
    """Once per session state: a list the session made before this hook ran (a reload, an update, a restart) is rebuilt from the transcript.
    Caller holds the lock; True when it changed the state."""
    if st.get("plan_seeded") or not st.get("transcript_path"):
        return False
    st["plan_seeded"] = True
    if st.get("plan") is None:
        r = plan_replay(st["transcript_path"])
        if r and r[0]:
            plan_set(st, r[0], r[1])
    return True


def plan_set(st, items, wrapped=False):
    st["plan"] = {"items": items, "ts": int(time.time() * 1000), "wrapped": bool(wrapped)}
    st["plan_open"] = plan_live(st["plan"])  # a wrapped list asks for no ticks, whatever steps it left open


def plan(data):
    """PostToolUse on the task-list tools of the main session: mirror the list's statuses and start the tick count over."""
    if in_subagent(data) or data.get("tool_name") not in PLAN_TOOLS:
        return
    sid = data.get("session_id", "")
    tree = git_tree(project_root(data, load_state(sid)))  # before any lock: `git status` may take up to its timeout
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st:
            return
        remember_transcript(data, st)
        st["plan_seeded"] = True  # this call is newer than anything a seed would read: no rebuild after it
        prev = st.get("plan") or {}
        try:
            sess = sess_read(project_root(data, st), sid)
            nowf = now_fields(sess["Now"])
            before = [(k, t) for k in ("Left", "Next") for t in nowf.get(k, [])]
            if "next_proposed" not in st:  # a state from before the key: the list's write replaces the mark next_proposals reads them off
                st["next_proposed"] = [t for t in nowf.get("Next", []) if t in next_proposals(st, sess["Now"], sess["Journal"])][:20]
        except Exception:
            before, nowf = [], {}
        items, wrapped = plan_call(prev.get("items") or [], bool(prev.get("wrapped")), data.get("tool_name"), data.get("tool_input") or {}, data.get("tool_response"))
        plan_set(st, items, wrapped)
        prev_c = {x.get("content") for x in prev.get("items") or [] if isinstance(x, dict)}
        status = {x.get("content"): x.get("status") for x in items if isinstance(x, dict)}
        own = now_own(st) | {t for _, t in before if t in status and t not in prev_c}  # before plan_absorb: a closing list drops its record
        restore = plan_absorb(st, before, prev.get("items"), items, not plan_live(st["plan"]))
        released = [c for c, s_ in status.items() if s_ != "completed"] if not plan_live(st["plan"]) else []
        if released and st.get("next_proposed"):  # an open step a closed list leaves is the memo's own line, also one a receipt had proposed before the list took it in
            st["next_proposed"] = [p for p in st["next_proposed"] if p not in released]
        fin = [t for t in (st.get("now_own") or []) if status.get(t) == "completed"]
        if fin:  # an open step a closed list left that a later list completed: done, as above
            st["plan_done"] = [*[x for x in st.get("plan_done") or [] if x not in fin], *fin][-20:]  # a list that closes with open steps leaves them as Left lines: the memo's now
        texts = {t for _, t in before} | {m.group(1).strip() for x in nowf.get("Task", []) for m in [re.match(r"step \d+ of \d+ — (.+)$", x)] if m} if before or nowf else set()  # the step in work is in Task
        mine = [t for t in dict.fromkeys([*(st.get("now_own") or []), *released]) if status.get(t) != "completed" and (t in texts or t in released)]
        if mine:
            st["now_own"] = mine[:PLAN_STEP_MAX * 2]
        else:
            st.pop("now_own", None)
        gone = [x.get("content") for x in prev.get("items") or [] if isinstance(x, dict) and x.get("content") not in {y.get("content") for y in items}
                and x.get("content") not in {b for _, b in restore}]  # a line put back is the memo's again, never the old list's
        if gone:
            st["plan_prev"] = gone[:PLAN_STEP_MAX]  # the steps this call reworded or dropped: Left lines with their words are the list's, never left work
        if data.get("tool_name") == "mcp__ccd_turn__wrap_up" and str((data.get("tool_input") or {}).get("ask") or "").strip():
            st["turn_ask"] = st.get("turn_ts")  # this turn ends on a question to the user: receipt() asks for no receipt now
        st["plan_calls"], st["plan_warned"] = 0, 0
        root = project_root(data, st)
        if st.get("plan"):  # open: the list is added to Now; done or wrapped: its lines are taken out again
            try:
                memo_apply(root, "plan_now", sid, items=st["plan"]["items"], wrapped=st["plan"]["wrapped"], prev=prev.get("items"),
                           settled=(st.get("receipt_ts") or 0) > (prev.get("ts") or 0) / 1000, tree=tree, restore=restore, own=sorted(own))  # the memo's Now follows the list: resume, guide and pane read it
            except Exception:
                pass
        refresh_pane(root, st, sid)
        save_state(sid, st)


def plan_tick(st, cwd):
    """One more main-session tool call while a list is open (caller holds the lock): the tick note once every `Tasks nudge` calls, else None."""
    if not st.get("plan_open"):
        return None
    every = tasks_nudge_every(cwd)
    if not every:
        return None
    st["plan_calls"] = st.get("plan_calls", 0) + 1
    n = st["plan_calls"]
    if n - st.get("plan_warned", 0) < every:
        return None
    st["plan_warned"] = n
    return (f"abofles: {n} tool calls since the task list last moved. If a step finished, or the work turned to something the list does not "
            "name, update it now: `advance`, or the whole list with the new step in place. The person reads the list to know where the work is.")


def ultra_drop(data):
    """An edit in a later turn than the 🔴 change's close is the next task's work: the deep-review offer of the last one goes (agents drop it themselves)."""
    sid = data.get("session_id", "")
    if not (load_state(sid).get("ultra_hint") or {}).get("topic"):
        return
    with state_lock(sid):
        st = load_state(sid)
        if (st.get("ultra_hint") or {}).get("ts", 0) < int(st.get("turn_ts") or 0):
            st.pop("ultra_hint")
            refresh_guide(project_root(data, st), st, sid)
            save_state(sid, st)


def edit(data):
    """PostToolUse on Edit/Write/MultiEdit/NotebookEdit: count where the session's edits land (subagent edits included —
    they are this session's work). When another repository holds most of them, the session's memo moves there."""
    if data.get("tool_name") not in EDIT_TOOLS:
        return
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    if path:
        work_count(data, [path], edit=True)
        close_touch(data)  # a stored close check whose fingerprint moved is stale now (a subagent's edit too)
        ultra_drop(data)
    if in_subagent(data):
        return
    sid = data.get("session_id", "")
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st or not st.get("plan_open"):
            return
        note = plan_tick(st, project_root(data, st))
        save_state(sid, st)
    if note:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))


GIT_WRITE_VERBS = {"add", "commit", "merge", "rebase", "cherry-pick", "revert", "am", "apply", "pull", "push", "rm", "mv", "reset", "restore",
                   "stash", "tag", "switch", "checkout"}  # git subcommands that change a repository: a Bash write the work root counts


def bash_write_targets(cmd, cwd):
    """The folders a Bash command clearly writes with git: `git -C <path> <write verb>`, or `cd <path> && git <write verb>` (a relative
    path from the hook's cwd). A git write with no path of its own, a path with `$` or a backtick in it, and `gh -R` count for nothing."""
    if "git" not in cmd or not cwd:
        return []
    plain = lambda w: "$" not in w and "`" not in w
    out, here = [], None
    for words in shell_segments(cmd):
        i = wrap_end(words)
        if i >= len(words):
            continue
        if words[i] in ("cd", "pushd"):
            arg = words[i + 1] if i + 1 < len(words) else ""
            here = os.path.join(here or cwd, os.path.expanduser(arg)) if arg and not arg.startswith("-") and plain(arg) else None
            continue
        if os.path.basename(words[i]).lower() not in ("git", "git.exe"):
            continue
        j, path = i + 1, here
        while j < len(words) and words[j].startswith("-"):
            if words[j] == "-C" and j + 1 < len(words):
                path = os.path.join(path or cwd, os.path.expanduser(words[j + 1])) if plain(words[j + 1]) else None
            j += 2 if words[j] in GIT_OPT_ARG else 1
        if j < len(words) and words[j] in GIT_WRITE_VERBS and path and os.path.isdir(path) and path not in out:
            out.append(path)
    return out


def bash_work(data):
    """PreToolUse on Bash: a git write into a named repository counts for the work root like an edit there (see bash_write_targets)."""
    if data.get("tool_name") != "Bash":
        return
    targets = bash_write_targets((data.get("tool_input") or {}).get("command") or "", data.get("cwd") or "")
    if targets:
        work_count(data, targets)


CLOSE_OUTSIDE_MAX = 50  # st["outside"] keeps this many paths (the newest)


def work_count(data, paths, edit=False):
    """One edit per path for the repository it lands in (the launch root for anything under it); the memo follows the work root,
    unless a hand move pinned it. `edit` (a file edit, not a git write): the close check's marks too — the last edit time per work root in
    st["edit_ts"], and a path in no repository (outside the work roots) in st["outside"]."""
    sid = data.get("session_id", "")
    if not sid:
        return
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st or not st.get("root"):
            return
        pairs = [(p, work_key(st, p)) for p in paths]
        keys = [k for _, k in pairs if k]
        if edit:
            now = int(time.time())
            et = st.setdefault("edit_ts", {})
            for key in keys:
                et[key] = now
            out = st.setdefault("outside", [])
            for p, k in pairs:
                rp = os.path.realpath(p) if p and not k else ""
                if rp:
                    if rp in out:
                        out.remove(rp)
                    out.append(rp)
            del out[:-CLOSE_OUTSIDE_MAX]
            if not keys:
                save_state(sid, st)
        if not keys:
            return
        w = st.setdefault("work", {})
        for key in keys:
            w[key] = w.get(key, 0) + 1
        old = project_root(data, st)
        new = None if st.get("project_pinned") else work_project(st)  # a hand move (`memo.py move`) pins the memo: edits never move it back
        if new and os.path.realpath(new) != os.path.realpath(old):
            if not memo_move_result(old, new, sid):
                save_state(sid, st)  # refused (busy, a failed read or write): the memo stays where it is, the next edit tries again
                return
            if os.path.realpath(old) == os.path.realpath(st.get("root") or "") and repo_top(old) is None:
                st["work_claimed"] = True  # the first repository claimed the memo of a non-git launch root: it is not claimed again
            if os.path.realpath(new) == os.path.realpath(st.get("root") or ""):
                st.pop("project", None)
            else:
                st["project"] = new
            refresh_guide(new, st, sid)
        save_state(sid, st)


def renumber(lines):
    return [re.sub(r"^\d+\.", f"{i}.", l) for i, l in enumerate([l for l in lines if l.strip()], 1)]


def memo_move(old, new, session_id, why="most edits of this session land in this repository"):
    """Move one session's memo from project `old` to project `new` (see _op_move). True when something moved."""
    r = memo_move_result(old, new, session_id, why)
    return bool(r.value) if r else False


def memo_move_result(old, new, session_id, why="most edits of this session land in this repository"):
    """memo_move as its MemoResult: falsy when the move was refused (busy lock, a read or write that failed) — the caller then keeps the
    session's project where it was."""
    return memo_apply(old, "move", session_id, new, why=why)


def _op_move(old, session_id, new, why=""):
    """Its session file, its open `(s:<id>)` Needs-you items and its index line go to `new`. The main memo of `old` keeps everything
    else (another session's items, untagged ones, resolved ones); a trace line in the session's Journal says it moved. The moved items
    keep their `s:` and `p:` tags — never retagged, a `p:` is added only to a line that has none. Caller holds the locks."""
    if os.path.realpath(old) == os.path.realpath(new):
        return False
    sid = sid8(session_id)
    f0 = memo_fails()
    s = sess_read(old, session_id)
    sec_old = memo_read(old) if memo_exists(old) else None
    if memo_fails() > f0:
        return False  # a file of the old project could not be read: nothing moves, nothing is deleted (memo_apply refuses the move)
    keep, moved_need = [], []
    if sec_old is not None:
        for l in sec_old["Needs you"].splitlines():
            (moved_need if need_tag_of(l)[0] == sid and need_open(l) else keep).append(l)  # the session's open items go with it; resolved ones stay as the old project's record
    has = any(s.values()) or bool(moved_need)
    if has:  # added there before it leaves here: a process killed between the two writes leaves a copy, never a gap
        compact_migrate(old)  # a raw summary an older hook left in the project goes to the state folder, not along with the session
        if session_memo_path(new, session_id).exists():  # the session wrote there before (moved back, or a second move): joined, never overwritten
            s = sess_merge(s, sess_read(new, session_id))
        if f"moved here from {Path(old).name}: {why}" not in s["Journal"]:  # a move finished again (moves_resume) adds no second trace
            journal_add(s, f"- {time.strftime('%m-%d %H:%M')} · moved here from {Path(old).name}: {why}", new, session_id)
        sec_new = memo_read(new)
        need = [l for l in sec_new["Needs you"].splitlines() if l.strip()]
        for l in moved_need:
            there = {need_id(x): x for x in need}
            if need_id(l) in there:
                if need_key(there[need_id(l)]) == need_key(l):
                    continue  # the same item is there already (a move finished again): once
                l = need_with_id(l, need_free_id(need_key(l), sid, there))  # another item holds its id there: it moves under a new one, never dropped
            need.append(need_with_project(l, proj_tag(new)))
        sec_new["Needs you"] = "\n".join(renumber(need))
        f1 = memo_fails()
        memo_touch(new, session_id, s, sec_new)
        if memo_fails() > f1:
            return False  # the destination was not written: the old project keeps everything (memo_apply refuses the move)
    if sec_old is not None:
        idx = [l for l in sec_old["Sessions"].splitlines() if l.strip() and not l.startswith(f"- [{sid}](")]
        if moved_need or len(idx) != len([l for l in sec_old["Sessions"].splitlines() if l.strip()]):
            sec_old["Needs you"] = "\n".join(renumber(keep))
            sec_old["Sessions"] = "\n".join(idx)
            memo_write(old, sec_old)
    try:
        session_memo_path(old, session_id).unlink()
    except Exception:
        pass
    return has


def sess_merge(a, b):
    """Two copies of one session's file as one: Journal and Decisions hold every line of both once (Journal newest first, Decisions oldest
    first, by their stamps); Now is the one written last (`a`'s on a tie or when neither says when)."""
    def stamp(l):
        m = re.match(r"-\s*(\d\d-\d\d \d\d:\d\d)", l.strip())
        return (stamp_epoch(m.group(1)) or 0) if m else 0
    out = {}
    for k, newest in (("Journal", True), ("Decisions", False)):
        ls = list(dict.fromkeys(l for l in ((a.get(k) or "") + "\n" + (b.get(k) or "")).splitlines() if l.strip()))
        out[k] = "\n".join(sorted(ls, key=stamp, reverse=newest))  # a stable sort: lines of one stamp keep their order
    wa, wb = now_written(a.get("Now")), now_written(b.get("Now"))
    out["Now"] = b["Now"] if (b.get("Now") or "").strip() and (not (a.get("Now") or "").strip() or (wb[0] or 0) > (wa[0] or 0)) else (a.get("Now") or "")
    out["Close"] = (a.get("Close") or "").strip() or (b.get("Close") or "")  # the stored verdict: `a`'s (the live copy), else the other's
    return out


def config_read():
    try:
        d = json.loads(CONFIG_PATH.read_text())
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def config_write(d):
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, indent=1))
        replace_file(tmp, CONFIG_PATH)
        return True
    except Exception:
        return False


def resume_scope(cwd, flag=None):
    """What the resume block and the guide show: `session` (this session only), `project` (every session of this
    project — the default), `all` (this project, then one line per other project). Returns (scope, source).
    `Resume = off` is not a scope: it only stops the automatic block (see resume_off), so it falls through here — the guide and `/abofles:resume` keep a real scope."""
    for v, src in ((flag, "flag"), (override_value(cwd, "Resume"), "override"), (config_read().get("resume_scope"), "default")):
        v = first_word(v)
        if v in SCOPES:
            return v, src
    return "project", "built-in"


def registry_path():
    return STATE_DIR / "memo-index.json"


def registry_read():
    try:
        d = json.loads(registry_path().read_text())
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def registry_touch(cwd):
    """`~/.abofles/state/memo-index.json`: every project that has a memo (root → name, memo path, last update), so the
    `all` scope finds them without a disk scan."""
    real = os.path.realpath(cwd or os.getcwd())
    registry_update(lambda reg: reg.__setitem__(real, {**(reg.get(real) or {}), "name": Path(real).name, "memo": str(memo_path(real)), "updated": time.strftime("%Y-%m-%d %H:%M")}))  # keeps last_health_at & co


def registry_update(fn):
    """Read-modify-write of memo-index.json under its own lock (`memo-index.lock` in the state folder: every session and memo_health's thread
    write it), written with atomic_write. `fn(reg)` changes the dict in place. Never raises."""
    try:
        with state_lock("memo-index") as lk:
            if lk.busy:
                return  # another writer held it past the wait: never written unlocked, the next touch adds this entry
            reg = registry_read()
            fn(reg)
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            atomic_write(registry_path(), json.dumps(reg, indent=1))
    except Exception:
        pass


def registry_set(cwd, **kw):
    """Merge `kw` into this project's registry entry (last_health_at, last_health, semantic_due). Never raises."""
    real = os.path.realpath(cwd or os.getcwd())
    registry_update(lambda reg: reg.__setitem__(real, {**(reg.get(real) or {"name": Path(real).name, "memo": str(memo_path(real)), "updated": time.strftime("%Y-%m-%d %H:%M")}), **kw}))


def other_projects(cwd, limit=5, st=None, need_open=False):
    """[(name, root, newest index line or '', open Needs-you count, first open item)] of every other registered project with a memo, newest first.
    Given the session state `st`, the result is kept in it for NEEDS_CACHE_TTL seconds (the caller saves the state): the guide asks on every
    Stop, and every call would read every state file and every other memo. `need_open`: only projects with an open item, picked before the limit
    (the guide's elsewhere item: a newer project with nothing open never pushes out one that has items)."""
    me = os.path.realpath(cwd or os.getcwd())
    c = (st or {}).get("other_projects") if st is not None else None
    if c and c.get("me") == me and c.get("limit") == limit and bool(c.get("need_open")) == need_open and time.time() - (c.get("ts") or 0) < NEEDS_CACHE_TTL:
        return [tuple(r) for r in c.get("rows") or []], c.get("more") or 0
    res = _other_projects(me, limit, need_open)
    if st is not None:
        st["other_projects"] = {"ts": time.time(), "me": me, "limit": limit, "need_open": need_open, "rows": [list(r) for r in res[0]], "more": res[1]}
    return res


def _other_projects(me, limit, need_open=False):
    reg = dict(registry_read())
    try:  # projects whose memo predates the registry: every session state names its root (and work root)
        for sp in STATE_DIR.glob("*.json"):
            st = json.loads(sp.read_text())
            for r in (st.get("root"), st.get("project")):
                if r and os.path.realpath(r) not in reg and memo_path(r).exists():
                    reg[os.path.realpath(r)] = {"name": Path(os.path.realpath(r)).name, "memo": str(memo_path(r)), "updated": memo_updated(r) or ""}
    except Exception:
        pass
    out = []
    for root, info in reg.items():
        if os.path.realpath(root) == me or not Path((info or {}).get("memo") or memo_path(root)).exists():
            continue
        sec = memo_read(root)
        ent = index_entries(sec)
        opens = [l for l in sec["Needs you"].splitlines() if NEED_OPEN_RE.match(l.strip())]  # need_open is this function's flag here
        first = need_text(opens[0]) if opens else ""
        try:
            mt = Path((info or {}).get("memo") or memo_path(root)).stat().st_mtime  # breaks a tie of the minute stamps: the newest file first
        except OSError:
            mt = 0
        out.append(((info or {}).get("updated") or memo_updated(root) or "", mt, (info or {}).get("name") or Path(root).name, root, ent[0][1] if ent else "", len(opens), first))
    out.sort(reverse=True)
    if need_open:
        out = [r for r in out if r[5]]
    return [(n, r, l, o, f) for _, _, n, r, l, o, f in out[:limit]], max(0, len(out) - limit)


def memo_path(cwd):
    return Path(cwd or os.getcwd()) / ".claude" / "abofles-memo.md"


def memo_dir(cwd):
    return memo_path(cwd).with_suffix(".d")


def session_memo_path(cwd, session_id):
    return memo_dir(cwd) / f"{sid8(session_id) or 'legacy'}.md"


COMPACT_DIR = STATE_DIR / "compact"  # raw compact summaries, one per session: never in the project, where a folder outside git (or a synced one) would carry the conversation
COMPACT_KEEP_DAYS = 30  # a summary not replaced for this long is removed (it is a copy of a conversation, not memo text)


def compact_path(session_id):
    """The raw compact summary of a session: ~/.abofles/state/compact/<sid8>.md (the latest only)."""
    return COMPACT_DIR / f"{sid8(session_id) or 'legacy'}.md"


def compact_migrate(root):
    """Raw compact summaries older hooks kept in the project (abofles-memo.d/<sid8>.compact.md, archive/ too) move to compact_path; where one is there
    already the newer is kept. Returns how many left the project."""
    n = 0
    for d in (memo_dir(root), memo_dir(root) / "archive"):
        try:
            files = list(d.glob("*.compact.md"))
        except Exception:
            continue
        for f in files:
            try:
                dest = compact_path(f.name[:-len(".compact.md")])
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists() and dest.stat().st_mtime >= f.stat().st_mtime:
                    f.unlink()
                else:
                    shutil.move(str(f), str(dest))
                n += 1
            except Exception:
                continue
    return n


def git_exclude_memo(cwd):
    """Keep the memo out of `git status` without touching the project's .gitignore: `.git/info/exclude` is local. The repository is repo_top()'s
    (a worktree shares its main repository's exclude file); a memo root below the folder that holds `.git` (a subfolder project) gets its own
    anchored line, `/<sub>/.claude/abofles-memo.*`, so its memo is excluded too."""
    try:
        main = repo_top(cwd)
        if not main:
            return
        git = Path(main) / ".git"
        if not git.is_dir():
            return
        d = Path(os.path.realpath(cwd))
        own = next((c for c in (d, *d.parents) if (c / ".git").exists()), None)  # the worktree's own top, or the main repository's
        rel = d.relative_to(own).as_posix() if own else "."
        want = ".claude/abofles-memo.*" if rel == "." else "/" + re.sub(r"([\\*?\[])", r"\\\1", rel) + "/.claude/abofles-memo.*"
        ex = git / "info" / "exclude"
        txt = ex.read_text() if ex.exists() else ""
        if want not in [l.strip() for l in txt.splitlines()]:
            ex.parent.mkdir(parents=True, exist_ok=True)
            ex.write_text(txt + ("" if not txt or txt.endswith("\n") else "\n") + want + "\n")
    except Exception:
        pass


def resume_off(cwd):
    """`- Resume = off` (also none / 0): no automatic resume block at session start, after a compact or after a break; `/abofles:resume` and the guide are unaffected."""
    return select_of("Resume", override_value(cwd, "Resume")) == "off"


def break_minutes(cwd):
    """`- Break = N` (minutes away before the resume block is shown) or `Break = off`; default 10."""
    v = first_word(override_value(cwd, "Break")) or "10"
    if v in OFF_WORDS:
        return 0
    m = re.match(r"(\d+)", v)
    return int(m.group(1)) if m else 10


_MEMO_TLS = threading.local()  # the lock paths this thread holds: memo_lock is re-entrant per thread. A flock belongs to one open file, so a lock another
                               # thread of this process holds (memo_health in its daemon thread) still excludes this one.


def _memo_held():
    h = getattr(_MEMO_TLS, "held", None)
    if h is None:
        h = _MEMO_TLS.held = set()
    return h


_LOCK_FAIL = {}  # the memo lock's last failure in this process: {root, at, why} (lock_failure)


def write_failed(path, e):
    """A memo file write that failed: kept for this thread (memo_apply turns it into a refusal, so memo.py never says `recorded` for it)."""
    _MEMO_TLS.fails = memo_fails() + 1
    getattr(_MEMO_TLS, "write_fail", None) is not None and _MEMO_TLS.write_fail.append(f"{Path(path).name}: {type(e).__name__}: {e}"[:200])


def memo_fails():
    """How many memo reads or writes failed in this thread so far: an operation compares it before and after a step (a move deletes nothing
    once its destination write failed)."""
    return getattr(_MEMO_TLS, "fails", 0)


def _read_bad():
    b = getattr(_MEMO_TLS, "read_bad", None)
    if b is None:
        b = _MEMO_TLS.read_bad = set()
    return b


def read_failed(path, e):
    """A memo file that exists but could not be read (no permission, a disk error): it is read as empty for the caller, but never written over
    until a later read of it succeeds (write_blocked), and the operation is refused like a failed write."""
    _read_bad().add(str(path))
    write_failed(path, e)


def read_ok(path):
    _read_bad().discard(str(path))


def write_blocked(path):
    """True (and counted as a failed write) when `path` failed its last read in this thread: an empty read is no reason to wipe the file."""
    if str(path) not in _read_bad():
        return False
    write_failed(path, OSError("the file could not be read, so it is not written over"))
    return True


def memo_read_failed(cwd):
    """True when the main memo of `cwd` failed its last read in this thread (its sections came back empty, not because it is empty)."""
    return str(memo_path(cwd)) in _read_bad()


class memo_lock:
    """The memo is shared by every session in a project; serialise read-modify-write. A lock that cannot be taken fails open (the hook never
    stalls) and says so: lock_failure gives the health line its note."""
    def __init__(self, cwd):
        self.root = os.path.realpath(cwd or os.getcwd())
        key = re.sub(r"[^A-Za-z0-9]", "_", os.path.realpath(cwd or os.getcwd()))[-120:]
        self.path = STATE_DIR / "memo-locks" / f"{key}.lock"  # never inside the project: a stray .lock there shows in git status
        self.fh = None
        self.busy = False  # LockBusy: another writer held it over LOCK_WAIT s; memo_apply then writes nothing and says `memo busy`
    def __enter__(self):
        if str(self.path) in _memo_held():  # already held by this thread (a migration inside a locked write): no second flock
            return self
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.fh = open(self.path, "w")
            lock_file(self.fh)
            _memo_held().add(str(self.path))
        except Exception as e:
            if self.fh:  # opened but not locked: close it, no handle is left open
                try:
                    self.fh.close()
                except Exception:
                    pass
            self.fh = None
            self.busy = isinstance(e, LockBusy)
            fail = {"at": int(time.time()), "why": f"{type(e).__name__}: {e}"[:160]}
            _LOCK_FAIL.clear()
            _LOCK_FAIL.update(root=self.root, **fail)
            registry_set(self.root, lock_failed=fail)
        return self
    def __exit__(self, *a):
        if self.fh:
            _memo_held().discard(str(self.path))
            try:
                unlock_file(self.fh)
                self.fh.close()
            except Exception:
                pass


def _sections(txt, names):
    """`## <name>` sections of a memo file as {name: body}. Only a header of `names` starts a section: any other `## …` line (a heading in a
    hand-written Now) is text of the section it is in; a line sess_escape escaped (`\\## Journal`) is read back without its backslash."""
    sec = {k: "" for k in names}
    cur = None
    for line in txt.splitlines():
        m = re.match(r"^## (.+?)\s*$", line)
        if m and m.group(1) in sec:
            cur = m.group(1)
            continue
        if cur:
            sec[cur] += (line[1:] if re.match(r"^\\## ", line) else line) + "\n"
    return {k: v.strip("\n") for k, v in sec.items()}


def memo_read(cwd):
    """Sections of the main memo as {name: body}: Needs you, Decisions (notes), Sessions (the index). Missing file -> empty.
    A one-file memo from before 1.5 (Now blocks and Journal inside) is split into the session files first. A file that exists but cannot be read
    is read as empty too, but read_failed blocks any write over it and the operation is refused (an empty read never wipes the file)."""
    p = memo_path(cwd)
    for attempt in (0, 1):
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            read_ok(p)
            return {k: "" for k in MEMO_SECTIONS}
        except Exception as e:
            read_failed(p, e)
            return {k: "" for k in MEMO_SECTIONS}
        read_ok(p)
        if attempt or not re.search(r"^## (Now|Journal)\s*$", txt, re.M):
            break
        memo_migrate(cwd, txt)
    return _sections(txt, MEMO_SECTIONS)


def _memo_text(cwd, sec, session_id=""):
    """The main memo file as it is written: header, Needs you, Decisions, Sessions."""
    stamp = time.strftime("%Y-%m-%d %H:%M")
    head = (f"# Abo Fles memo — {Path(cwd or os.getcwd()).name}\nUpdated: {stamp}" + (f" · session {session_id[:8]}" if session_id else "")
            + f" · one file per session in [{MEMO_DIR_NAME}/]({MEMO_DIR_NAME}/)\nProject: {os.path.realpath(cwd or os.getcwd())}\n")
    return head + "".join(f"\n## {k}\n{sec.get(k, '').strip()}\n" for k in MEMO_SECTIONS)


def memo_write(cwd, sec, session_id=""):
    """Write the main memo: header, Needs you, Decisions, Sessions. Atomic; the first write excludes `.claude/abofles-memo.*`
    (the file and the `.d` folder) from git."""
    path = memo_path(cwd)
    if write_blocked(path):
        return
    try:
        new = not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, _memo_text(cwd, sec, session_id))  # a pid-unique temp: two writers (one under a failed lock) never share one
    except Exception as e:
        write_failed(path, e)
        return
    try:
        if new:
            git_exclude_memo(cwd)
        registry_touch(cwd)
    except Exception:
        pass


def sess_read(cwd, session_id):
    """Sections of one session's memo file as {Now, Journal, Decisions}; missing file -> empty sections. A file only in archive/ (an archived
    session that is still open) is read there; its next write brings it back (session_restore). A file that exists but cannot be read is read as
    empty, and read_failed blocks the write over it (the operation is refused, the file stays)."""
    p = session_memo_path(cwd, session_id)
    try:
        txt = (p if p.exists() else archive_dir(cwd) / p.name).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        read_ok(p)
        return {k: "" for k in SESSION_SECTIONS}
    except Exception as e:
        read_failed(p, e)
        return {k: "" for k in SESSION_SECTIONS}
    read_ok(p)
    return _sections(txt, SESSION_SECTIONS)


ACTIVE_RE = re.compile(r"^Active: (\d{4}-\d\d-\d\d \d\d:\d\d)\s*$", re.M)  # a session file's last write by the session itself (session_closed's clock)


def sess_escape(body):
    """A section body as it is written: a line that reads as one of the file's own `## <section>` headers gets a leading backslash, so
    a hand-written Now holding `## Journal` never splits the file there (a `## anything-else` line is kept as it is: _sections only splits on its own names)."""
    names = set(MEMO_SECTIONS) | set(SESSION_SECTIONS)
    return "\n".join("\\" + l if re.match(r"^## (.+?)\s*$", l) and re.match(r"^## (.+?)\s*$", l).group(1) in names else l for l in (body or "").splitlines())


def _sess_text(cwd, session_id, sec, active=None):
    """One session's memo file as it is written: header (with `Active:` when `active` is a stamp), Now, Journal, Decisions, then Close only when it holds text."""
    head = (f"# Session {sid8(session_id) or 'legacy'} — {Path(cwd or os.getcwd()).name} · [memo](../abofles-memo.md)\n"
            f"Updated: {time.strftime('%Y-%m-%d %H:%M')}\n" + (f"Active: {active}\n" if active else "") + f"Project: {os.path.realpath(cwd or os.getcwd())}\n")
    return head + "".join(f"\n## {k}\n{sess_escape(sec.get(k, '')).strip()}\n" for k in SESSION_SECTIONS if k not in SESSION_OPTIONAL or (sec.get(k) or "").strip())


def sess_active(path):
    """The `Active:` stamp of a session file (its last write by the session itself), or None (an older file, or none written)."""
    try:
        with open(path, encoding="utf-8") as fh:
            m = ACTIVE_RE.search(fh.read(600))
        return m.group(1) if m else None
    except Exception:
        return None


def sess_mark_active(path):
    """Set a session file's `Active:` stamp to now in place (the first one; added after `Updated:` when it has none). Text otherwise unchanged."""
    try:
        txt = Path(path).read_text()
        stamp = f"Active: {time.strftime('%Y-%m-%d %H:%M')}"
        new = ACTIVE_RE.sub(stamp, txt, count=1) if ACTIVE_RE.search(txt[:600]) else re.sub(r"^(Updated: .*)$", lambda m: m.group(1) + "\n" + stamp, txt, count=1, flags=re.M)
        if new != txt:
            atomic_write(path, new)
    except Exception:
        pass


def sess_write(cwd, session_id, sec, active=False):
    """Write one session's memo file (atomic). The header links back to the main memo. `active`: the session itself writes (its own
    memo op), so `Active:` is set to now; any other writer (memo_health, the memo agent, a merge) keeps the stamp the file has."""
    path = session_memo_path(cwd, session_id)
    if write_blocked(path):
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp =time.strftime("%Y-%m-%d %H:%M") if active else sess_active(path)
        atomic_write(path, _sess_text(cwd, session_id, sec, stamp))
    except Exception as e:
        write_failed(path, e)


def index_line(session_id, sec, stamp=None):
    """One line of the main memo's Sessions index: link · updated · task · next · receipts — the headers of a session file."""
    now = now_raw(sec.get("Now", ""))
    first = lambda k: now_body((now.get(k) or [""])[0])
    jl = [l for l in sec.get("Journal", "").splitlines() if l.strip() and not TRACE_RE.search(l)]
    sid = sid8(session_id) or "legacy"
    bits = [f"- [{sid}]({MEMO_DIR_NAME}/{sid}.md)", stamp or time.strftime("%m-%d %H:%M")]
    if first("Task"):
        bits.append("task: " + clip(first("Task"), 70))
    if first("Next"):
        bits.append("next: " + clip(first("Next"), 70))
    bits.append(f"receipts: {len(jl)}")
    return " · ".join(bits)


def index_set(sec, session_id, line):
    """Put `line` first in sec["Sessions"], replacing that session's old line; INDEX_KEEP lines kept."""
    sid = sid8(session_id) or "legacy"
    others = [l for l in sec.get("Sessions", "").splitlines() if l.strip() and not l.startswith(f"- [{sid}](")]
    sec["Sessions"] = "\n".join([line] + others[:INDEX_KEEP - 1])


def index_entries(sec):
    """[(sid, line)] of the Sessions index, newest first."""
    out = []
    for l in sec.get("Sessions", "").splitlines():
        m = re.match(r"- \[([0-9A-Za-z_-]+)\]\(", l)
        if m:
            out.append((m.group(1), l))
    return out


def index_field(line, key):
    m = re.search(r" · " + key + r": (.+?)(?= · (?:task|next|receipts): |$)", line)
    return m.group(1).strip() if m else ""


def memo_touch(cwd, session_id, ssec, main=None, active=True):
    """Write a session file and refresh its line in the main index (main sections read when not given). Caller holds the lock.
    `active`: the session writes its own file (its `Active:` stamp moves); False for another session's write (the memo agent)."""
    sess_write(cwd, session_id, ssec, active)
    sec = main if main is not None else memo_read(cwd)
    index_set(sec, session_id, index_line(session_id, ssec))
    memo_write(cwd, sec, session_id)


def memo_migrate(cwd, txt):
    """Split a pre-1.5 one-file memo: each Now block and the journal lines tagged `s:<id>` go to that session's file,
    untagged ones to the session named in the header (else `legacy`); Decisions stay in the main memo; the index is built."""
    old = _sections(txt, ("Now", "Needs you", "Decisions", "Journal", "Sessions"))  # Sessions too: its lines never land in Decisions
    writer = re.search(r"· session (\w+)", txt[:300])
    default = writer.group(1)[:8] if writer else ""
    with memo_lock(cwd) as lk:
        if lk.busy:
            return  # another writer held the lock over LOCK_WAIT s: never split unlocked; the next read splits it
        files = {}
        for k, b in now_blocks(old["Now"]):
            sid = k or default
            files.setdefault(sid, {s: "" for s in SESSION_SECTIONS})["Now"] = b
        for l in old["Journal"].splitlines():
            if not l.strip():
                continue
            m = re.search(r" · s:([0-9a-z_-]{1,12}) ·", l)
            sid = m.group(1) if m else default
            s = files.setdefault(sid, {k: "" for k in SESSION_SECTIONS})
            s["Journal"] += re.sub(r" · s:[0-9a-z_-]{1,12} ·", " ·", l) + "\n"
        sec = {"Needs you": old["Needs you"], "Decisions": old["Decisions"], "Sessions": ""}
        for sid, s in files.items():
            s["Journal"] = "\n".join(trim_to_archive(cwd, [l for l in s["Journal"].splitlines() if l.strip()], JOURNAL_KEEP, f"journal · {sid or 'legacy'}", newest_first=True))
            sess_write(cwd, sid, s)
            wm = re.search(r"^Written\s+\d{4}-(\d\d-\d\d \d\d:\d\d)", s["Now"], re.M)
            jm = re.match(r"- (\d\d-\d\d \d\d:\d\d)", s["Journal"])
            stamp = max((x for x in (wm.group(1) if wm else "", jm.group(1) if jm else "") if x), key=lambda x: stamp_epoch(x) or 0, default="") or time.strftime("%m-%d %H:%M")
            index_set(sec, sid, index_line(sid, s, stamp))
        lstamp = lambda l: stamp_epoch((re.match(r"^- \[[^\]]+\]\([^)]+\) · (\d\d-\d\d \d\d:\d\d)", l) or [None, ""])[1]) or 0  # as dates, never as MM-DD text
        sec["Sessions"] = "\n".join(sorted(sec["Sessions"].splitlines(), key=lstamp, reverse=True)[:INDEX_KEEP])
        memo_write(cwd, sec, default)


def memo_updated(cwd):
    """The `Updated:` stamp of the main memo, or None."""
    try:
        m = re.search(r"^Updated: (\S+ \S+)", memo_path(cwd).read_text(), re.M)
        return m.group(1) if m else None
    except Exception:
        return None


def clip(t, n=160):
    t = " ".join((t or "").split())
    if len(t) <= n:
        return t
    cut = t[: n - 1]
    return (cut[: cut.rfind(" ")] if " " in cut[n // 2:] else cut) + "…"


RC_FIELDS = ("done", "why", "workflow", "check", "open", "next")
RC_HEAD_RE = re.compile(r"^\**\s*🧾")  # a receipt's 🧾 header line, bold around it or not
RC_FIELD_RE = re.compile(r"^[-*•]\s*[`*]*(done|why|workflow|check|open|next)[`*]*\s*(?:→|->)\s*(.*)$", re.I)  # `- `done` → x`, `* **Done** -> x`
RC_COLUMN_RE = re.compile(r"^(done|why|workflow|check|open|next)\s{2,}(\S.*)$", re.I)  # the old `done   x` columns
RC_SUB_RE = re.compile(r"^(?:[-*•]|\d+[.)])\s+(.+)$")  # an indented sub-bullet item: `  - x`, `  * x`, `  1. x`, `  1) x`


def rc_field(line):
    """(field, value) of a receipt field line in any case, `→` or `->`, `-` or `*` bullet, bold or backticks around the name; else None."""
    m = RC_FIELD_RE.match(line) or RC_COLUMN_RE.match(line)
    return (m.group(1).lower(), m.group(2).strip()) if m else None


def parse_receipt(text):
    """The receipt the model printed -> {header, done, why, workflow, check, open, next, items, inline}. Full form (one `- `label` → …` line per
    field), short form (`🧾 … · open: …`) and the old `done   x` columns all parse; missing fields are ''. `items` = {field: [one entry
    per indented sub-bullet]} (a one-line value is one entry, its field in `inline`); the field strings join sub-bullets with "; ".
    The receipt starts at its 🧾 line; a non-indented line after it that is not a field ends it."""
    out = {"header": "", "done": "", "why": "", "workflow": "", "check": "", "open": "", "next": "", "items": {}, "inline": set()}
    cur = None

    def guide(g):
        if not out["next"]:
            out["next"], out["items"]["next"] = g, [g]
            out["inline"].add("next")

    for raw in text.splitlines():
        line = raw.strip()
        if not out["header"]:
            if RC_HEAD_RE.match(line):
                h = re.sub(r"\*\*", "", RC_HEAD_RE.sub("", line)).strip()
                om = re.search(r" · open:", h, re.I)
                if om:
                    h, op = h[:om.start()], h[om.end():]
                    op, _, g = op.partition(" · 🧭")  # the short form's guide tail is its `next`, not an open item
                    if g.strip():
                        guide("🧭" + g.rstrip())
                    if op.strip():
                        out["open"], out["items"]["open"] = op.strip(), [op.strip()]
                        out["inline"].add("open")
                    else:
                        cur = "open"  # `· open:` with nothing after it: its items follow as sub-bullets, as the hook asks for 2+ items
                out["header"] = h.strip()
            continue
        if not line:
            continue
        f = rc_field(line)
        if raw[:1] in (" ", "\t") and not f:
            sm = RC_SUB_RE.match(line) if cur else None
            if sm:  # a sub-bullet item of the field above
                item = sm.group(1).strip()
                if cur == "open" and item.startswith("🧭"):
                    guide(item)  # the guide line under open is `next`, never an open item
                    continue
                out[cur] = (out[cur] + "; " if out[cur] else "") + item
                out["items"].setdefault(cur, []).append(item)
            continue
        g = re.match(r"^·\s*(🧭.*)$", line)  # the short form's guide on its own line, after the open sub-bullets
        if g:
            guide(g.group(1).strip())
            cur = None
            continue
        if not f:
            break  # a non-indented line that is no field ends the receipt: a bullet after `next` does not join it
        cur = None
        k, v = f
        if out[k]:
            continue
        out[k], cur = v, k
        if k == "open" and " · 🧭" in out["open"]:  # `- `open` → none · 🧭 …`: the guide tail is `next`, not part of open
            out["open"], _, g = out["open"].partition(" · 🧭")
            out["open"] = out["open"].strip()
            guide("🧭" + g.rstrip())
        if out[k]:
            out["items"][k] = [out[k]]
            out["inline"].add(k)
    short = " · " in out["header"] or re.match(r"\d+ (?:Agents?|Spawns?)\b", out["header"])  # a short form's header: the computed one, or one cut to its agent count
    real = out["header"] and (out["done"] and (out["check"] or out["why"]) or out["open"] and short)
    return out if real else None


def needs_items(open_line, cands=None):
    """Follow-ups the user must look at: ATTENTION, FAIL, owner decisions, questions. Not `none`, not routine chain state.
    `cands` = the candidate items (receipt_items); without it the line is split on `;`."""
    if not open_line:
        return []
    cands = re.split(r";\s*", open_line) if cands is None else cands
    cands = [re.split(r"\s·\s🧭|^\s*🧭", x)[0].strip() for x in cands]  # the 🧭 guide line is advice, never an item: a tail of it is cut, an item of it dropped
    cands = [c for x in cands for c in none_rest(x)]  # `none blocking; owner decision: …?`: only the `none` clause is dropped
    return [clip(x) for x in cands if x and NEEDS_RE.search(x)]


def none_rest(item):
    """An item that starts with `none`, cut up to its first `;` outside brackets: the clauses after it, each on its own (`none (no owner
    decision open)` -> []). Any other item -> [item]."""
    if not re.match(r"none\b", item.strip(), re.I):
        return [item]
    depth = 0
    for i, ch in enumerate(item):
        depth += 1 if ch in "([{" else -1 if ch in ")]}" else 0
        if ch == ";" and depth <= 0:
            return [x.strip() for x in re.split(r";\s*", item[i + 1:]) if x.strip() and not re.match(r"none\b", x.strip(), re.I)]
    return []


TRACE_RE = re.compile(r"· ((resolved|reopened|left done|left restored|re-checked) by hand|moved here from \S+):")  # a hand-trace journal line is not a receipt: receipt counters skip it


def journal_add(sec, entry, cwd=None, session_id=""):
    """Prepend one line to a session's Journal, JOURNAL_KEEP kept; with `cwd` the older lines go to archive.md first (nothing is lost)."""
    lines = [entry] + [l for l in sec.get("Journal", "").splitlines() if l.strip()]
    if cwd:
        lines = trim_to_archive(cwd, lines, JOURNAL_KEEP, f"journal · {sid8(session_id) or 'legacy'}", newest_first=True)
    else:
        lines = lines[:JOURNAL_KEEP]
    sec["Journal"] = "\n".join(lines)


def trim_to_archive(cwd, lines, keep, heading, newest_first=False):
    """`lines` cut to `keep`, the newest kept (the first ones when `newest_first`, else the last); what is cut goes to archive.md under
    `<date> · heading` first. When the archive cannot be written nothing is cut: no text is lost."""
    if len(lines) <= keep:
        return lines
    kept, cut = (lines[:keep], lines[keep:]) if newest_first else (lines[-keep:], lines[:-keep])
    try:
        archive_append(cwd, {f"{time.strftime('%Y-%m-%d')} · {heading}": cut})
    except Exception:
        return lines
    return kept


MEMO_OPS = ("now", "needs", "journal", "trace", "decision", "match", "resolve", "reopen", "move", "precompact", "postcompact",
            "list", "merge", "move_item", "drop_item", "drop_decision", "archive_session", "rewrite_now", "plan_now", "close", "left_done", "left_restore", "recheck")  # recheck: an open item checked and still open; left_done: done Left lines leave the Now; plan_now: the task list writes Now; the seven before it are the memo agent's (see "Memo curator ops"); close: the stored close-check verdict


class MemoResult:
    """What memo_apply returns: truthy when the change was made. `value` is the operation's result (the item line, the count, ...);
    a refusal has `code` (empty-sid · other-session · no-item · already · bad-op) and a one-line `reason` for the user."""
    def __init__(self, ok=True, value=None, code="", reason=""):
        self.ok, self.value, self.code, self.reason = ok, value, code, reason

    def __bool__(self):
        return self.ok


def memo_refuse(code, reason):
    return MemoResult(False, None, code, reason)


def item_project(session_id, cwd, st=None):
    """The repository a session's Needs-you items are about: the repository (repo_top) of the work key with most edits, else the
    work root (the memo's project, else where it started), else `cwd`. Never just the folder the memo happens to live in."""
    st = st if st is not None else load_state(session_id)
    w = st.get("work") or {}
    if w:
        top = repo_top(max(w, key=lambda k: w[k]))
        if top:
            return top
    return st.get("project") or st.get("root") or cwd


def memo_apply(cwd, op, sid, project=None, **kw):
    """The one locked entry point for every change to the memo of project `cwd` (read-modify-write under memo_lock, written atomically):
    now · needs · journal · trace · decision · match · resolve · reopen · move, and the memo agent's list · merge · move_item · drop_item · drop_decision · archive_session ·
    rewrite_now (`curator=True` lets those touch another session's item of this project). `sid` says who writes — an empty one is refused (nothing
    is written for nobody, so no item can be shown as another session's or no session's). `project` is the repository the change is
    about (the `p:` tag of a new item; for `move` the destination); it defaults to the work project of the session's edits for
    needs/journal, else to `cwd`. Returns a MemoResult."""
    if not (sid or "").strip():
        return memo_refuse("empty-sid", "no session — name it with --session (a write with no session would belong to nobody)")
    fn = globals().get(f"_op_{op}") if op in MEMO_OPS else None
    if not fn:
        return memo_refuse("bad-op", f"unknown memo operation {op!r}")
    if project is None:
        project = item_project(sid, cwd) if op in ("needs", "journal") else cwd
    first, second = sorted((cwd, project if op in ("move", "move_item") else cwd), key=lambda p: os.path.realpath(p or os.getcwd()))
    with memo_lock(first) as l1, memo_lock(second) as l2:  # a move holds both memos; any other change one (same path: re-entrant)
        if l1.busy or l2.busy:
            return memo_refuse("busy", f"memo busy — another writer held its lock over {LOCK_WAIT:g} s; nothing written, try again")
        outer, _MEMO_TLS.write_fail = getattr(_MEMO_TLS, "write_fail", None), []
        try:
            session_restore(cwd, sid)  # the session writing is not closed, whatever the tidy-up assumed
            r = fn(cwd, sid, project, **kw)
            failed = _MEMO_TLS.write_fail
        finally:
            _MEMO_TLS.write_fail = outer
        if outer is not None:
            outer += failed
    if failed:
        return memo_refuse("write-failed", "memo not written — " + "; ".join(failed[:2]))
    if op in ("now", "rewrite_now") and getattr(r, "next_own", None) is not None:  # after the memo's lock: the session state has its own (plan() holds that one first)
        next_owned(sid, *r.next_own)
    elif op == "postcompact" and isinstance(r, dict):
        next_proposed(sid, r.get("next"))
    return r if isinstance(r, MemoResult) else MemoResult(True, r)


def memo_trace(cwd, session_id, text):
    """One non-receipt line in this session's Journal: `- MM-DD HH:MM · resolved by hand: …`."""
    memo_apply(cwd, "trace", session_id, text=text)


def _op_trace(cwd, session_id, project, text):
    s = sess_read(cwd, session_id)
    journal_add(s, f"- {time.strftime('%m-%d %H:%M')} · " + clip(text, 200), cwd, session_id)
    memo_touch(cwd, session_id, s)


def memo_journal(cwd, session_id, rc, project=None):
    if rc:  # an unread receipt writes nothing (memo.py receipt refuses one before it closes the task)
        return memo_apply(cwd, "journal", session_id, project, rc=rc)
    return MemoResult(True)


JOURNAL_RETRY_MAX = 5  # receipts a session keeps for a retry at most (the newest)


def next_proposed(session_id, nexts):
    """The Next lines a receipt (or the Now PreCompact writes from it, or PostCompact from the summary) just wrote: proposals, not the memo's own lines. The next receipt's `next` replaces
    them (now_guard); a Next line the memo owns — written by `memo.py now`, the user, or taken in by a list — is never replaced, only moved to Left."""
    if nexts is None:
        return
    try:
        with state_lock(session_id):
            st = load_state(session_id)
            if "started" in st or st:
                st["next_proposed"] = list(nexts)[:20]
                save_state(session_id, st)
    except Exception:
        pass


def next_owned(session_id, texts=(), seed=None):
    """After a Now write that is no receipt's: `texts` (the Left / Next lines `memo.py now` wrote) are the memo's own from now on, never a proposal,
    whatever a receipt proposed in the same words. `seed`: the proposals a state with no next_proposed yet had (next_proposals read them off the
    Now's mark, which this write replaced); the key is set from here on."""
    try:
        with state_lock(session_id):
            st = load_state(session_id)
            if st:
                old = st.get("next_proposed")
                new = [p for p in (list(seed or []) if old is None else old) if p not in set(texts)][:20]
                if new != old:
                    st["next_proposed"] = new
                    save_state(session_id, st)
    except Exception:
        pass


def journal_keep(cwd, session_id, rc):
    """memo_journal from a hook: a receipt the memo refused for a busy lock or a failed read or write is kept in the session state, and
    journal_retry writes it at the next Stop or spawn — a busy memo never drops a receipt."""
    r = memo_journal(cwd, session_id, rc)
    if r and isinstance(r.value, dict):
        next_proposed(session_id, r.value.get("next"))
    if not r and r.code in ("busy", "write-failed"):
        try:
            with state_lock(session_id):
                st = load_state(session_id)
                keep = {**rc, "inline": sorted(rc.get("inline") or ())}  # a set is no JSON
                st["journal_retry"] = ((st.get("journal_retry") or []) + [{"root": cwd, "rc": keep}])[-JOURNAL_RETRY_MAX:]
                save_state(session_id, st)
        except Exception:
            pass
    return r


def journal_retry(session_id):
    """Write the receipts journal_keep kept for this session (oldest first); one refused again is kept again."""
    try:
        with state_lock(session_id) as lk:
            if lk.busy:
                return  # the state cannot be saved: taking the receipts out now would write them twice later
            st = load_state(session_id)
            todo = st.pop("journal_retry", None)
            if todo:
                save_state(session_id, st)
    except Exception:
        return
    for e in todo or []:
        if isinstance(e, dict) and isinstance(e.get("rc"), dict) and e.get("root"):
            journal_keep(e["root"], session_id, {**e["rc"], "inline": set(e["rc"].get("inline") or ())})


JOURNAL_FIELDS = {"done": 400, "why": 300, "workflow": 400, "check": 400, "open": 600, "next": 300}  # characters each keeps of a receipt: the pane's Full details shows them whole


def journal_bits(rc):
    """The parts of a receipt's Journal line: its header, then every field it has, in the receipt's order. The session file's cap trims the oldest lines."""
    if not rc:
        return []
    return [clip(rc.get("header") or "", 200)] + [f"{k}: {clip(rc[k], n)}" for k, n in JOURNAL_FIELDS.items() if rc.get(k)]


def _op_journal(cwd, session_id, project, rc):
    """A receipt: one Journal line in the session file (newest first), this session's Now rewritten from it, its must-see
    items added to the main memo's Needs you (tagged with the repository they are about), and the session's index line refreshed.
    Returns receipt_now_write's {cut, looks}: the old Left lines it moved to Needs you and the ones that look done by it (the receipt's note lists both first)."""
    stamp = time.strftime("%m-%d %H:%M")
    s = sess_read(cwd, session_id)
    before = s["Journal"]
    journal_add(s, f"- {stamp} · " + " · ".join(journal_bits(rc)), cwd, session_id)
    try:
        st = load_state(session_id)
    except Exception:
        st = {}
    plan = st.get("plan") or {}
    sec = memo_read(cwd)
    moved = receipt_now_write(cwd, session_id, project, s, sec, rc, " · from receipt", plan_strip(st), st, before)  # the band's "next from the memo" must follow the receipt, not the last /abofles:memo
    pl = plan.get("items") or []
    if plan_live(plan):  # a receipt mid-list is a step's, not the task's end: Now stays on the list (a wrapped list is no list in work)
        body = plan_now_text(pl, s["Now"])
        s["Now"] = now_text(now_guard(cwd, session_id, s["Now"], body, st=st), PLAN_NOW_MARK) if body else s["Now"]
    need = [l for l in sec["Needs you"].splitlines() if l.strip()]
    for item in needs_items(rc.get("open"), receipt_items(rc, "open")):
        if not need_dup(need, need_key(item), session_id):
            need.append(need_line(need, stamp, item, session_id, project))
    sec["Needs you"] = "\n".join(need)
    memo_touch(cwd, session_id, s, sec)
    return moved


def memo_needs(cwd, session_id, item, project=None):
    """Add one item to the main memo's Needs you (deduplicated), tagged with its session and the repository it is about."""
    memo_apply(cwd, "needs", session_id, project, item=item)


def sid8(session_id):
    return (session_id or "")[:8]


NEED_TAG = r"(?:#([0-9a-f]{4})\s+)?\(s:([0-9A-Za-z_-]{1,12})(?: p:([^()]*))?\)"  # a Needs-you item's origin: `#<id> (s:<session8> p:<project>)`; older lines carry `(s:<session8>)` only (no id), hand-written ones nothing; the id is 4 hex of the text and the session
NEED_TAIL_RE = re.compile(r"\s*" + NEED_TAG + r"\s*$")  # the origin tag is the line's last part: a tag-like text inside the item (a quoted report) is not it
NEED_HEAD_RE = re.compile(r"^\d+\. \[.\] \S+ \S+ · ")


def proj_tag(root):
    """The project name a Needs-you item is tagged with: the folder name, no spaces or parentheses."""
    name = re.split(r"[\\/]+", str(root).rstrip("\\/"))[-1] if root else ""
    return re.sub(r"[()\s]+", "-", name or str(root)).strip("-")


def proj_path_key(p):
    """A path as a comparable key: backslashes read as slashes, realpath, case folded where the platform does (Windows)."""
    return os.path.normcase(os.path.realpath(str(p or "").replace("\\", "/")))


def proj_same(tag, root):
    """True when a `p:` tag names the project `root`: by its folder name, or — when the tag is a path (Windows `C:\\x\\DRP` included) — by the same folder."""
    t = (tag or "").strip()
    if not t:
        return True
    if re.search(r"[\\/]", t) or re.match(r"[A-Za-z]:", t):
        return proj_path_key(t) == proj_path_key(root)
    return t == proj_tag(root)


def item_id(key, session8):
    """The stable id of a Needs-you item: 4 hex of its normalised text and its session — the same after a renumber, a move or a resolve."""
    return hashlib.sha1(f"{key}|{session8}".encode("utf-8")).hexdigest()[:4]


def need_tag_str(session_id, root, idv=None):
    return (f" #{idv}" if idv else "") + f" (s:{sid8(session_id)} p:{proj_tag(root)})" if session_id else ""


def need_tag_of(line):
    """(session8, project) a Needs-you line is tagged with — its tail tag only (before a resolve note); either is None when the line does not say."""
    m = NEED_TAIL_RE.search((line or "").split(" → resolved")[0])
    return (m.group(2), (m.group(3) or "").strip() or None) if m else (None, None)


def need_id(line):
    """The id of a Needs-you line: the one in its tail tag, else computed from its text and session (an older line is not rewritten for it)."""
    m = NEED_TAIL_RE.search((line or "").split(" → resolved")[0])
    return m.group(1) if m and m.group(1) else item_id(need_key(line), m.group(2) if m else "")


def need_with_project(line, project_tag):
    """A Needs-you line with its `p:` set when it has none — a tag already there is kept, an untagged line stays untagged."""
    m = NEED_TAIL_RE.search(line.split(" → resolved")[0])
    if not m or m.group(3) is not None:
        return line
    return line[:m.start()] + (f" #{m.group(1)}" if m.group(1) else "") + f" (s:{m.group(2)} p:{project_tag})" + line[m.end():]


def need_free_id(key, session8, taken):
    """The id of an item with text `key` of session `session8` that is not in `taken` (salted until free)."""
    idv, salt = item_id(key, session8), 0
    while idv in taken:
        salt += 1
        idv = item_id(f"{key}#{salt}", session8)
    return idv


def need_line(need, stamp, item, session_id, project, width=160):
    """A new open Needs-you line: number, stamp, text (`width` characters at most), `(s:<session> p:<project>) #<id>`. The id never repeats one already in `need`."""
    item = clip(item, width)
    idv = need_free_id(need_key(item), sid8(session_id), {need_id(l) for l in need})
    return f"{len(need) + 1}. [ ] {stamp} · {item}" + need_tag_str(session_id, project, idv)


def need_with_id(line, idv):
    """A tagged Needs-you line with its `#id` set to `idv` (added when it has none); an untagged line as it is."""
    head, sep, note = line.partition(" → resolved")
    m = NEED_TAIL_RE.search(head)
    if not m:
        return line
    return head[:m.start()] + f" #{idv} (s:{m.group(2)}" + (f" p:{m.group(3)}" if m.group(3) is not None else "") + ")" + head[m.end():] + sep + note


NEED_OPEN_RE = re.compile(r"^\d+\. \[ \] ")


def need_open(line):
    """True for an open Needs-you item line (`3. [ ] …`): never a `[ ]` that only sits inside an item's text."""
    return bool(NEED_OPEN_RE.match((line or "").strip()))


def need_find(lines, ref):
    """Indexes of the Needs-you lines a reference names: `#a1b2` (or 4 hex with a letter) = the item id, digits = the number n. Numbers stay
    an alias of the id; a bare digits-only id needs its `#`."""
    r = str(ref).strip()
    by_id = r.startswith("#") or (re.fullmatch(r"[0-9a-fA-F]{4}", r) and not r.isdigit())
    out = []
    for i, l in enumerate(lines):
        m = re.match(r"(\d+)\. \[(.)\] ", l)
        if not m:
            continue
        if (by_id and need_id(l) == r.lstrip("#").lower()) or (not by_id and r.isdigit() and int(m.group(1)) == int(r)):
            out.append(i)
    return out


def left_to_needs(need, cut, session_id, project):
    """Left lines past OLD_LEFT_KEEP leave the Now as one open Needs-you item each (added to `need`): every one has its own #id and is settled alone."""
    for item in cut:
        if not need_dup(need, need_key(item), session_id):
            need.append(need_line(need, time.strftime("%m-%d %H:%M"), item, session_id, project, 1200))


def item_same(a, b):
    """True when two texts are the same open item: the same need_key, or one the clipped start of the other (a Needs-you line is clipped shorter than its Left line)."""
    a, b = (str(x or "").split(FREE_TEXT_NOTE)[0].strip() for x in (a, b))
    ka, kb = need_key(a), need_key(b)
    pre = lambda x, k, k2: x.endswith("…") and len(k) >= ITEM_PREFIX_MIN and k2.startswith(k)  # a short clipped text is no proof
    return bool(ka and kb) and (ka == kb or pre(a, ka, kb) or pre(b, kb, ka))


ITEM_PREFIX_MIN = 40  # characters of a clipped item's words before its start may stand for a longer text


def need_old(line, days, now=None):
    """True when an open Needs-you item's stamp (`MM-DD HH:MM`, no year: stamp_epoch) is more than `days` days old (`Recheck after`): it may be done by
    now. 0 days = never; an item with no readable stamp counts as fresh."""
    m = re.match(r"\d+\. \[.\] (\d\d-\d\d \d\d:\d\d) · ", (line or "").strip())
    now = time.time() if now is None else now
    e = stamp_epoch(m.group(1), now) if m and days > 0 else None
    if e is None and m and days > 0 and m.group(1).startswith("02-29"):  # a leap day: the latest leap year's
        y = time.localtime(now).tm_year
        while not calendar.isleap(y) or time.mktime(time.strptime(f"{y} {m.group(1)}", "%Y %m-%d %H:%M")) > now + 86400:
            y -= 1
        e = time.mktime(time.strptime(f"{y} {m.group(1)}", "%Y %m-%d %H:%M"))
    return e is not None and now - e > days * 86400


OWNER_DECISION_RE = re.compile(r"\b(?:owner|user)(?:['’]s)?\s+(?:decision|approval)\b|\byour\s+(?:decision|approval)\b", re.I)  # decision words only: "the user call site" is code


def need_kind(line):
    """What a Needs-you item is called: `owner decision` when its text says it is one (a decision, an approval), else `open item` (a backlog note, a question, an ATTENTION)."""
    return "owner decision" if OWNER_DECISION_RE.search(need_text((line or "").split(" → resolved")[0])) else "open item"


def need_text(line):
    """A Needs-you line without its number, box, stamp and origin tag."""
    return NEED_TAIL_RE.sub("", NEED_HEAD_RE.sub("", line.strip()))


_CLOSED_NOW_RE = re.compile(r"^(?:Task\s+)?(?:none\s*[—–-]\s*)?session (?:is )?(?:closed|archived|ended)\b", re.I)
CLOSED_IDLE_DAYS = 14  # a session can sit for days and come back (a long weekend): only this long counts as gone


def need_orphan(root, line, now=None):
    """True for a Needs-you line tagged with a session that has no file here, live or archived, whose stamp is older than CLOSED_IDLE_DAYS: nobody comes back for it."""
    ts = need_tag_of(line)[0]
    if not ts or (memo_dir(root) / f"{ts}.md").exists() or (archive_dir(root) / f"{ts}.md").exists():
        return False
    m = re.match(r"\d+\. \[.\] (\d\d-\d\d \d\d:\d\d) · ", (line or "").strip())
    now = time.time() if now is None else now
    e = stamp_epoch(m.group(1), now) if m else None
    return e is not None and now - e > CLOSED_IDLE_DAYS * 86400


def session_closed(root, k):
    """True when session `k` of this project will not come back for its items: its file is in the archive, its Task says it closed, or it was idle for CLOSED_IDLE_DAYS.
    Idle counts from the session's own last write (the file's `Active:` stamp): a tidy-up or the memo agent rewriting the file moves its mtime, never that clock.
    A file with no stamp yet (written before it existed) counts from its mtime."""
    try:
        if (archive_dir(root) / f"{k}.md").exists():
            return True
        p = memo_dir(root) / f"{k}.md"
        if not p.exists():
            return False  # a live session may have written an item before its first Now
        last = p.stat().st_mtime
        a = sess_active(p)
        if a:
            try:
                last = min(last, time.mktime(time.strptime(a, "%Y-%m-%d %H:%M")))
            except Exception:
                pass
        return time.time() - last > CLOSED_IDLE_DAYS * 86400 or bool(_CLOSED_NOW_RE.match("Task " + now_body((now_raw(sess_read(root, k)["Now"]).get("Task") or [""])[0])))
    except Exception:
        return False


def need_split(lines, session_id, root, scope="project"):
    """(own, other) of open Needs-you lines. Own = this session's tagged items, whatever project the tag names (the session itself wrote them, and a moved
    session keeps its old tags), and the items in this memo of a closed session of it, whatever its `p:` says: the item sits in this project's memo and its
    session will not come back, so this project's sessions own it (resolve it here, or the memo agent's move-item takes it to the project it names). Anything
    else (a live session's, one with no tag at all) is information: shown as such, never turned into an instruction. scope `session` keeps only this session's own tagged items."""
    me = sid8(session_id)
    own, other = [], []
    closed = {}
    for l in lines:
        ts, tp = need_tag_of(l)
        if scope != "session" and me and ts and ts != me:
            if ts not in closed:
                closed[ts] = session_closed(root, ts)  # once per session: it reads that session's file
            if closed[ts] or need_orphan(root, l):
                own.append(l)
                continue
        (own if me and ts == me else other).append(l)
    return own, ([] if scope == "session" else other)


def need_origin(line):
    """Where an own item came from, for its instruction: `session 1a2b3c4d · project`, or '' for an untagged line."""
    ts, tp = need_tag_of(line)
    return (f"session {ts}" + (f" · {tp}" if tp else "")) if ts else ""


def need_other_text(line):
    """An item that is not this session's as information: `other session 1a2b3c4d · project · text`, `untagged · text` when no session wrote it."""
    ts, tp = need_tag_of(line)
    return ("other session " + ts if ts else "untagged") + (f" · {tp}" if tp else "") + " · " + need_text(line)


def need_key(line):
    """The item text of a Needs-you line without number, box, stamp, session tag and resolution note — for deduplication."""
    t = re.sub(r"^\d+\. \[.\] \S+ \S+ · ", "", line.strip()).split(" → resolved")[0]
    t = NEED_TAIL_RE.sub("", t).split(FREE_TEXT_NOTE)[0]
    return " ".join(re.findall(r"[\w؀-ۿ]+", t.lower()))[:120]


PROBLEM_RE = re.compile(r"^\W*ATTENTION\b|\bATTENTION\s*[:·—-]|VERDICT:? ?FAIL|^\W*FAIL\b|\b(?:open|unresolved)\s+FAIL\b")  # a problem report (NEEDS_RE's first part): it can come back after a fix


def need_dup(lines, key, session_id):
    """True when Needs you already holds what `key` says, word for word (the same key): this session's own open item, or a settled decision or question
    of any session (a later receipt that still lists it is stale). Only the exact key: a reworded or near item ("ship 2.15 now?" after a resolved
    "ship 2.14 now?", a second open decision 80% alike) is a new item. A fixed problem report (ATTENTION, FAIL) never hides the same problem when it
    comes back, and another session's open item never hides this session's own: that session acts on its own, and this one would never see the item as its own."""
    me = sid8(session_id)
    for l in lines:
        m = re.match(r"\d+\. \[(.)\] ", l.strip())
        if not m or need_key(l) != key:
            continue
        if m.group(1) == " " and need_tag_of(l)[0] == me:
            return True
        if m.group(1) != " " and not PROBLEM_RE.search(need_text(l.split(" → resolved")[0])):
            return True
    return False


def _op_needs(cwd, session_id, project, item):
    sec = memo_read(cwd)
    need = [l for l in sec["Needs you"].splitlines() if l.strip()]
    if not need_dup(need, need_key(clip(item)), session_id):
        need.append(need_line(need, time.strftime("%m-%d %H:%M"), item, session_id, project))
    sec["Needs you"] = "\n".join(need)
    memo_write(cwd, sec, session_id)


FREE_TEXT_NOTE = " · answered (free text): "  # an open Needs-you item whose question got a typed answer, not one of its options


def picked_option(answer, options):
    """True when the answer is one of the offered option labels, whole — or a label followed by a separator (`, — : . (`: a multi-select
    answer, a label with a note). A free text that merely starts with a label's letters ("Nothing yet" for "No") is not one."""
    a = " ".join(str(answer or "").split()).lower()
    labels = [" ".join(str((o or {}).get("label") if isinstance(o, dict) else o or "").split()).lower() for o in options or []]
    return any(lb and (a == lb or re.match(re.escape(lb) + r"\s*(?:[,—–:.(]|$)", a)) for lb in labels)


def memo_resolve_matching(cwd, question, answer="", options=None, session_id=""):
    """Settle the open Needs-you items of this session (need_split's own at session scope: only the items tagged with its id) the answered
    question covers (word overlap) — another session's item, an untagged one or another project's is never settled by this session's
    question. An answer that is an offered option resolves them; a free-text answer (a refusal, "ask me later", a counter-question)
    leaves them open with `answered (free text): <text>` noted before the origin tag. Returns the count resolved."""
    r = memo_apply(cwd, "match", session_id, question=question, answer=answer, options=options)
    return (r.value or 0) if r else 0


def match_settles(line, question):
    """True when an answered question is about this open Needs-you item. A question item: the same question reworded (similar, 0.8 of each side:
    a question that shares a few words with an item, or holds it plus another ask, settles nothing). A problem report
    (ATTENTION, FAIL) is a check that failed, not a question: only a question that names its `#id`, or holds every content word of it (the
    ATTENTION / VERDICT / FAIL tag aside: the check's own words), settles it."""
    if not PROBLEM_RE.search(need_text(line.split(" → resolved")[0])):
        return similar(re.sub(r"^(?:owner )?(?:decision|question) ", "", need_key(line)), question, 0.8, both=True)  # the `owner decision:` tag is no word of the question
    if re.search(r"#" + re.escape(need_id(line)) + r"\b", question or "", re.I):
        return True
    w = words_of(need_key(line)) - {"attention", "verdict", "fail", "open", "unresolved"}
    return len(w) >= 3 and w <= words_of(question)


def _op_match(cwd, session_id, project, question, answer, options):
    sec = memo_read(cwd)
    lines = sec["Needs you"].splitlines()
    n, changed = 0, False
    pick = picked_option(answer, options)
    own = set(need_split([l for l in lines if need_open(l)], session_id, cwd, "session")[0])
    for i, l in enumerate(lines):
        if need_open(l) and l in own and match_settles(l, question):
            if pick:
                lines[i] = l.replace("[ ]", "[x]", 1) + f" → resolved {time.strftime('%m-%d %H:%M')}: answered"
                left_twins_drop(cwd, sec, session_id, l, "answered: " + str(answer or ""))
                n += 1
            else:
                tag = NEED_TAIL_RE.search(l)
                body, tail = (l[:tag.start()], l[tag.start():]) if tag else (l, "")
                note = re.sub(r"[()\s]+", " ", str(answer or "")).strip()[:80]
                lines[i] = body.split(FREE_TEXT_NOTE)[0] + FREE_TEXT_NOTE + note + tail
            changed = True
    if changed:
        sec["Needs you"] = "\n".join(lines)
        memo_write(cwd, sec)
    return n


def memo_decision(cwd, session_id, question, answer, by="you"):
    memo_apply(cwd, "decision", session_id, question=question, answer=answer, by=by)


def _op_decision(cwd, session_id, project, question, answer, by="you"):
    """A question with its answer, marked with who decided it: `by:you` (the user's answer or note) or `by:judge` (a Judge's ANSWERED).
    A session's own questions go to its file; a `note` (settled in chat, project-wide) goes to the main memo, where every session sees
    it, tagged `(s:<session> p:<project>)` like a Needs-you item."""
    entry = f"- {time.strftime('%m-%d %H:%M')} · by:{by} · {clip(question, 140)} → {clip(answer, 140)}"
    if question != "note":
        s = sess_read(cwd, session_id)
        lines = [l for l in s["Decisions"].splitlines() if l.strip()] + [entry]
        s["Decisions"] = "\n".join(trim_to_archive(cwd, lines, DECISIONS_KEEP, f"decisions · {sid8(session_id)}"))
        memo_touch(cwd, session_id, s)  # the main memo (and its index line) exists from the first decision on
        return
    sec = memo_read(cwd)
    lines = [l for l in sec["Decisions"].splitlines() if l.strip()] + [entry + need_tag_str(session_id, project)]
    cut = [l for l in lines if not owner_note(l)][:max(0, len(lines) - DECISIONS_KEEP)]  # the cap cuts the oldest Judge / agent notes only: the owner's own are never cut
    try:
        cut and archive_append(cwd, {f"{time.strftime('%Y-%m-%d')} · notes": cut})
    except Exception:
        cut = []  # the archive cannot be written: nothing is cut, no text is lost
    sec["Decisions"] = "\n".join(l for l in lines if l not in set(cut))
    memo_write(cwd, sec, session_id)


DECISION_TS_RE = re.compile(r"^\d\d-\d\d \d\d:\d\d$")


def parse_decision(line):
    """One `## Decisions` line -> {ts, q, a, by}, or None when it is not one. `- MM-DD HH:MM · [by:x · ]<question> → <answer>`: the time
    ends at the first ` · `, the answer starts after the LAST ` → ` (a question may hold both). A line from before the marker: by = judge
    when the question starts with `judge: `, else you."""
    t = re.sub(r"^\s*-\s*", "", line or "").strip()
    ts, sep, rest = t.partition(" · ")
    if not sep or not DECISION_TS_RE.match(ts):
        return None
    by = None
    m = re.match(r"by:(\w+) · ", rest)
    if m:
        by, rest = m.group(1), rest[m.end():]
    q, arrow, a = rest.rpartition(" → ")
    if not arrow:
        return None
    a = NEED_TAIL_RE.sub("", a)  # a note's `(s:… p:…)` origin is bookkeeping, not part of the answer
    if by is None:
        by = "judge" if q.startswith("judge: ") else "you"
    return {"ts": ts, "q": q.strip(), "a": a.strip(), "by": by}


def memo_resolve(cwd, n, note="", session_id="", force=False):
    """Tick item `n` (its number, or its `#id`) of Needs you. Returns the item text, or None: no such open item, an empty session, or an
    item of another session (`force=True` settles it anyway). memo_apply says why."""
    r = memo_apply(cwd, "resolve", session_id, ref=n, note=note, force=force)
    return r.value if r else None


def memo_reopen(cwd, n, session_id="", force=False):
    """Turn a resolved item `n` (number or `#id`) of Needs you back to open, dropping the resolve note. Returns the item text or None."""
    r = memo_apply(cwd, "reopen", session_id, ref=n, force=force)
    return r.value if r else None


def needs_shown_path(cwd, session_id):
    key = hashlib.sha1(os.path.realpath(cwd or os.getcwd()).encode("utf-8")).hexdigest()[:10]
    return STATE_DIR / "needs-shown" / f"{re.sub(r'[^A-Za-z0-9_-]', '', sid8(session_id))}-{key}.json"


def needs_shown(cwd, session_id, lines):
    """Remember the numbers Needs you had when it was last shown to this session (number → id): `resolve <n>` takes a bare number only
    while it still names the item shown with it. Written only when the numbering changed. Never raises."""
    if not sid8(session_id):
        return
    try:
        m = {}
        for l in lines:
            mm = re.match(r"(\d+)\. \[.\] ", l.strip())
            if mm:
                m[str(int(mm.group(1)))] = need_id(l)
        p = needs_shown_path(cwd, session_id)
        if p.exists() and json.loads(p.read_text()) == m:
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(p, json.dumps(m))
    except Exception:
        pass


def needs_shown_map(cwd, session_id):
    """The number → id map needs_shown kept for this session and project, or None when nothing was shown to it."""
    try:
        d = json.loads(needs_shown_path(cwd, session_id).read_text())
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _need_target(cwd, session_id, ref, box, force):
    """(sec, lines, i) of the Needs-you line `ref` names in box `box` ([ ] / [x]), or a MemoResult refusal: no such item, already in the
    other state, another session's item (without force), or a bare number that no longer names the item shown with it (a renumber since)."""
    sec = memo_read(cwd)
    lines = sec["Needs you"].splitlines()
    r = str(ref).strip()
    if r.isdigit():
        shown = (needs_shown_map(cwd, session_id) or {}).get(str(int(r)))
        cur = next((l for l in lines if re.match(rf"{int(r)}\. \[.\] ", l.strip())), None)
        if shown and cur is not None and need_id(cur) != shown:
            still = any(need_id(l) == shown for l in lines if re.match(r"\d+\. \[.\] ", l.strip()))
            return memo_refuse("renumbered", f"item {r} is no longer the item shown as {r} (#{shown}): Needs you was renumbered since — "
                               + (f"resolve that one with #{shown}" if still else f"#{shown} is no longer in Needs you") + f"; item {r} is now #{need_id(cur)}. Name the item by its #id")
    hits = need_find(lines, ref)
    open_ = [i for i in hits if re.match(r"\d+\. \[(.)\]", lines[i]).group(1) == box[1]]
    if not open_:
        if hits:
            return memo_refuse("already", f"item {ref} is already {'open' if box == '[x]' else 'resolved'} ({memo_path(cwd)})")
        return memo_refuse("no-item", f"no {'resolved' if box == '[x]' else 'open'} item {ref} in Needs you ({memo_path(cwd)})")
    if len(open_) > 1:
        return memo_refuse("no-item", f"item {ref} is ambiguous ({len(open_)} items) — use its number")
    i = open_[0]
    ts, tp = need_tag_of(lines[i])
    if ts and ts != sid8(session_id) and not force and not session_closed(cwd, ts) and not need_orphan(cwd, lines[i]):
        return memo_refuse("other-session", f"item {ref} belongs to session {ts}" + (f" ({tp})" if tp else "") + " — not yours; pass --force to settle it from this session")
    return sec, lines, i


def _op_resolve(cwd, session_id, project, ref, note="", force=False):
    t = _need_target(cwd, session_id, ref, "[ ]", force)
    if isinstance(t, MemoResult):
        return t
    sec, lines, i = t
    l = lines[i]
    lines[i] = l.replace("[ ]", "[x]", 1) + f" → resolved {time.strftime('%m-%d %H:%M')}" + (f": {clip(note, 120)}" if note else "")
    sec["Needs you"] = "\n".join(lines)
    left_twins_drop(cwd, sec, session_id, l, note)
    memo_write(cwd, sec, session_id)
    return l


def _op_recheck(cwd, session_id, project, ref, note="", force=False):
    """An open item checked and still open: its stamp becomes now, so `Recheck after` counts from this check. The evidence and the old stamp go to the Journal."""
    if not str(note or "").strip():
        return memo_refuse("bad-arg", "recheck needs the evidence")
    t = _need_target(cwd, session_id, ref, "[ ]", force)
    if isinstance(t, MemoResult):
        return t
    sec, lines, i = t
    m = re.match(r"(\s*\d+\. \[ \] )(\d\d-\d\d \d\d:\d\d)( · )", lines[i])
    if not m:
        return memo_refuse("no-item", f"item {ref} has no stamp to move")
    idv, was = need_id(lines[i]), m.group(2)
    lines[i] = m.group(1) + time.strftime("%m-%d %H:%M") + lines[i][m.end(2):]
    sec["Needs you"] = "\n".join(lines)
    s = sess_read(cwd, session_id)
    journal_add(s, f"- {time.strftime('%m-%d %H:%M')} · re-checked by hand: still open #{idv} (since {was}): {clip(need_text(lines[i]), 70)} · {clip(note, 200)}", cwd, session_id)
    memo_touch(cwd, session_id, s, main=sec)
    return lines[i]


def _op_reopen(cwd, session_id, project, ref, force=False):
    t = _need_target(cwd, session_id, ref, "[x]", force)
    if isinstance(t, MemoResult):
        return t
    sec, lines, i = t
    lines[i] = lines[i].replace("[x]", "[ ]", 1).split(" → resolved")[0]
    sec["Needs you"] = "\n".join(lines)
    left_twins_restore(cwd, sec, session_id, lines[i])
    memo_write(cwd, sec, session_id)
    return lines[i]


