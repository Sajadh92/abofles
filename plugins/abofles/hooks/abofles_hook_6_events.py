MEMO_AGENT_CMDS = ("list", "merge-decisions", "move-item", "drop-item", "drop-decision", "archive-session", "rewrite-now")  # the memo.py subcommands the memo agent may call (not show or path: `show --scope all` reads other projects)
MEMO_AGENT_BAD = re.compile(r"[;&|<>`\r\n]|\$[({]")  # a chained command, a pipe, a redirect, a substitution: none of them in the command line of the memo agent
MEMO_AGENT_HEREDOC = re.compile(r"\s<<-?\s*(['\"])([A-Za-z_]\w*)\1\s*$")  # the one allowed `<`: a quoted heredoc (rewrite-now's text), whose body the shell never expands


def memo_agent_cmd_problem(cmd, sid=""):
    """Why a Bash command of the memo agent is refused, or None when it is exactly one call of this plugin's scripts/memo.py (through scripts/py,
    python or directly) with one of MEMO_AGENT_CMDS and no chaining, redirect or substitution. A quoted heredoc may carry text on stdin. With `sid`
    (the session that started the agent) its `--session` must be that id: memo.py trusts a session id before the folder, so another session's id
    would open that session's project memo."""
    cmd = (cmd or "").strip()
    first, nl, rest = cmd.partition("\n")
    if nl:
        m = MEMO_AGENT_HEREDOC.search(first)
        if not m:
            return "a newline outside a quoted heredoc"
        body = rest.split("\n")
        end = next((i for i, l in enumerate(body) if l.strip() == m.group(2)), None)
        if end is None or any(l.strip() for l in body[end + 1:]):
            return "a heredoc that is not closed by its delimiter as the last line"
        first = first[:m.start()]
    if MEMO_AGENT_BAD.search(first):
        return "`;` `&` `|` `<` `>`, a backtick or `$(` in the command"
    try:
        words = shlex.split(first)
    except ValueError:
        return "a command that cannot be parsed"
    want = os.path.realpath(SCRIPTS_DIR / "memo.py")
    same = lambda w, f: os.path.realpath(w) == os.path.realpath(SCRIPTS_DIR / f) if w else False
    if len(words) >= 3 and words[0] in ("bash", "sh") and same(words[1], "py") and os.path.realpath(words[2]) == want:  # a bare word: any file named python3 or bash could be planted
        args = words[3:]
    elif len(words) >= 2 and words[0].lower() in ("python3", "python", "py", "python.exe", "py.exe") and os.path.realpath(words[1]) == want:
        args = words[2:]
    elif words and os.path.realpath(words[0]) == want:
        args = words[1:]
    else:
        return "not a call of this plugin's scripts/memo.py"
    if not args or args[0] not in MEMO_AGENT_CMDS:
        return "memo.py subcommand " + (args[0] if args else "(none)") + " (allowed: " + ", ".join(MEMO_AGENT_CMDS) + ")"
    if sid:
        given = [args[i + 1] if i + 1 < len(args) else "" for i, a in enumerate(args) if a == "--session"]
        if any(a.startswith("--session=") for a in args) or not given or any(g != sid for g in given):
            return f"--session must name the session that started the agent ({sid})"
    return None


def memo_agent_guard(data):
    """PreToolUse for the memo agent (`agent_type` abofles:abofles-memo): Bash only as one call of memo.py (memo_agent_cmd_problem) with the starting
    session's `--session`, Read only of this project's `.claude/abofles-memo*` files and its sessions' compact summaries, every other tool denied. The hard limit behind the agent's prompt: whatever a memo line says, it cannot
    run anything else. Denies (and exits) or returns."""
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") or {}
    if tool == "Bash":
        bad = memo_agent_cmd_problem(ti.get("command") or "", data.get("session_id") or "")
        if bad:
            deny(f"abofles: the memo agent runs memo.py and nothing else — refused: {bad}.")
    elif tool == "Read":
        sid = data.get("session_id", "")
        st = load_state(sid) if sid else {}
        root = os.path.realpath(project_root(data, st))
        path = ti.get("file_path") or ""
        rp = posix(os.path.realpath(path if os.path.isabs(path) else os.path.join(data.get("cwd") or root, path))) if path else ""
        base = posix(os.path.join(root, ".claude"))
        cdir = posix(os.path.realpath(COMPACT_DIR)) + "/"
        name = rp[len(cdir):] if rp.startswith(cdir) else ""
        mine = name.endswith(".md") and "/" not in name and name[:-3] in ({p.stem for p in session_files(root)} | archived_sids(root))  # a compact summary of this project's sessions
        if not (rp == base + "/abofles-memo.md" or rp.startswith(base + "/abofles-memo.d/") or mine):
            deny("abofles: the memo agent reads only this project's .claude/abofles-memo.md, abofles-memo.d/ files and its sessions' compact summaries.")
    else:
        deny(f"abofles: the memo agent has Read (memo files) and Bash (memo.py) only — {tool or 'this tool'} is refused.")


CLOSE_AGENT_READS = {"grep", "rg", "cat", "head", "tail", "wc", "ls", "tree", "jq", "sort", "uniq", "cut", "stat", "file", "basename", "dirname", "realpath",
                     "pwd", "echo", "printf", "diff", "cd", "test", "true", "date", "comm", "nl", "tr", "sed", "find", "git", "gh"}  # the close agent's Bash commands (read-only; gh: release list / view only)
CLOSE_AGENT_GIT = {"status", "log", "show", "diff", "blame", "grep", "rev-parse", "rev-list", "ls-files", "merge-base", "describe", "cat-file", "for-each-ref",
                   "show-ref", "shortlog", "name-rev", "branch", "stash", "worktree", "remote", "config"}
CLOSE_AGENT_MEMO = ("path", "list", "close-digest")  # memo.py subcommands that only read (no `show`: the digest holds what the agent judges with)
CLOSE_AGENT_FIND_BAD = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
CLOSE_AGENT_BRANCH_BAD = {"-d", "-D", "-m", "-M", "-c", "-C", "-f", "-u", "--delete", "--move", "--copy", "--force", "--set-upstream-to", "--unset-upstream",
                          "--edit-description", "--track", "--no-track"}


def close_agent_git_problem(args):
    """Why a git call of the close agent is not read-only, or None. `args`: the words after `git` (`-C <dir>`, `--no-pager`, `--no-optional-locks` taken off)."""
    while args and args[0] in ("-C", "--no-pager", "--no-optional-locks"):
        args = args[2:] if args[0] == "-C" else args[1:]
    if not args or args[0] not in CLOSE_AGENT_GIT:
        return f"git {args[0] if args else '(none)'}"
    sub, rest = args[0], args[1:]
    if any(a.startswith("--output") for a in rest):
        return f"git {sub} --output"
    if any(a == "--ext-diff" for a in rest):
        return f"git {sub} --ext-diff (runs a diff program)"
    # -O in a short-option cluster too (`-nO"sh -c …"`, `-inO`): the letters after one dash are options until a value starts
    if sub == "grep" and any(a.startswith("--open-files-in-pager") or re.match(r"-[A-Za-z]*O", a) for a in rest):
        return "git grep -O (opens a program)"
    if sub == "branch" and (set(rest) & CLOSE_AGENT_BRANCH_BAD or any(not a.startswith("-") for a in rest)
                            and not set(rest) & {"--list", "-l", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}):
        return "git branch that writes"
    if sub == "stash" and rest[:1] not in (["list"], ["show"]):
        return "git stash other than list or show"
    if sub == "worktree" and rest[:1] != ["list"]:
        return "git worktree other than list"
    if sub == "remote" and rest not in ([], ["-v"], ["--verbose"]) and rest[:1] != ["get-url"]:
        return "git remote other than bare, -v or get-url"
    if sub == "config" and not set(rest) & {"--get", "--get-all", "--get-regexp", "--list", "-l"}:
        return "git config that writes"
    return None


def shell_mask(cmd):
    """`cmd` with every quoted or backslash-escaped character (the quotes too) turned into `x`, same length: what is left is the shell's own
    syntax. Inside double quotes `$`, `(` and a backtick stay: the shell still runs `$(…)` and `` `…` `` there."""
    out, q, i = [], "", 0
    while i < len(cmd):
        ch = cmd[i]
        if q == "'":
            q = "" if ch == "'" else q
            out.append("x")
        elif ch == "\\" and i + 1 < len(cmd):
            out.append("xx")
            i += 2
            continue
        elif q == '"':
            q = "" if ch == '"' else q
            out.append(ch if ch in "$`(" else "x")
        elif ch in "'\"":
            q = ch
            out.append("x")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


CLOSE_AGENT_OK_REDIRECT = re.compile(r"(?<!\S)(?:[12]?>&[12]|[12&]?>\s*/dev/null)(?=\s|$|[;&|])")  # `2>&1`, `2>/dev/null`: no file is written


def sed_problem(args):
    """Why a sed call writes, or None: -i, a script file (-f), or a script with a `w` / `W` / `e` command or an s///w / s///e flag."""
    scripts, pos, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a.startswith(("-i", "--in-place")) or (a.startswith("-") and not a.startswith("--") and "i" in a[1:]):
            return "sed -i"
        if a in ("-f", "--file") or a.startswith("--file=") or (a.startswith("-") and not a.startswith("--") and "f" in a[1:]):
            return "sed -f (a script file)"
        if a in ("-e", "--expression") or (a.startswith("-") and not a.startswith("--") and a.endswith("e")):
            scripts.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
            continue
        if a.startswith("--expression="):
            scripts.append(a.split("=", 1)[1])
        elif not a.startswith("-"):
            pos.append(a)
        i += 1
    if not scripts and pos:
        scripts.append(pos[0])
    for sc in scripts:
        t = sc
        for m in re.finditer(r"s(.)((?:\\.|(?!\1).)*)\1((?:\\.|(?!\1).)*)\1([^;}\n]*)", sc):
            if re.search(r"[we]", re.sub(r"\s.*", "", m.group(4))):
                return "sed s///w or s///e (writes a file or runs a command)"
        t = re.sub(r"s(.)(?:\\.|(?!\1).)*\1(?:\\.|(?!\1).)*\1[gpiImM0-9]*", "", t)
        t = re.sub(r"y(.)(?:\\.|(?!\1).)*\1(?:\\.|(?!\1).)*\1", "", t)
        t = re.sub(r"\\?/(?:\\.|[^/\\])*/[IM]*", "", t)  # the /regex/ addresses
        if re.search(r"[wWe]", t):
            return "sed w / e (writes a file or runs a command)"
    return None


def close_agent_cmd_problem(cmd):
    """Why a Bash command of the close agent is refused, or None when every part (split at `&&` `||` `;` `|` and newlines) only reads: a read
    tool (CLOSE_AGENT_READS; sed with no -i / -f / w / e, find with no -delete / -exec, sort with no -o, uniq with no output file, tree with no -o,
    rg with no --pre), a read-only git call, or this plugin's memo.py show / path / list / close-digest (never `show --scope all`). No redirect into
    a file (`2>&1` and `2>/dev/null` are fine), heredoc, tee, backtick, `$(` or background `&` outside quotes (shell_mask: an escaped quote hides none)."""
    c = (cmd or "").replace("\n", " ; ")
    m = shell_mask(c)
    for r in reversed(list(CLOSE_AGENT_OK_REDIRECT.finditer(m))):
        c, m = (x[:r.start()] + " " * (r.end() - r.start()) + x[r.end():] for x in (c, m))
    if re.search(r"[<>`]|\$\(|\btee\b", m):
        return "a redirect, heredoc, tee, backtick or `$(`"
    try:
        lex = shlex.shlex(c, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        return "a command that cannot be parsed"
    if "&" in re.findall(r"&+", m) or re.search(r"(?<![&>])&(?![&>])", m):
        return "a background `&`"
    segs, cur = [], []
    for w in words + [";"]:
        if w in ("&&", "||", ";", "|", ";;"):
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(w)
    memo = os.path.realpath(SCRIPTS_DIR / "memo.py")
    for s in segs:
        head = s[0]
        if head in ("bash", "sh", "python3", "python") and memo in [os.path.realpath(w) for w in s[1:3]]:
            i = [os.path.realpath(w) for w in s].index(memo)
            sub = s[i + 1] if i + 1 < len(s) else "(none)"
            if sub == "show" and ("--scope=all" in s or any(a == "--scope" and s[j + 1:j + 2] == ["all"] for j, a in enumerate(s))):
                return "memo.py show --scope all (other projects' memos)"
            if sub in CLOSE_AGENT_MEMO:
                continue
            return "memo.py " + sub + " (allowed: " + ", ".join(CLOSE_AGENT_MEMO) + ")"
        if head not in CLOSE_AGENT_READS:
            return f"{head} (not a read)"
        a = s[1:]
        if head == "sed":
            bad = sed_problem(a)
            if bad:
                return bad
        if head == "find" and set(a) & CLOSE_AGENT_FIND_BAD:
            return "find that deletes or runs a command"
        if head == "sort" and any(x.startswith("--compress-program") for x in a):
            return "sort --compress-program (runs a program)"
        if head == "sort" and any(x in ("-o", "--output") or x.startswith("--output=") or (x.startswith("-") and not x.startswith("--") and "o" in x[1:]) for x in a):
            return "sort -o (writes a file)"
        if head == "uniq":
            n, j = 0, 0
            while j < len(a):
                if a[j] in ("-f", "-s", "-w"):
                    j += 2
                    continue
                n += not a[j].startswith("-")
                j += 1
            if n > 1:
                return "uniq with an output file"
        if head == "tree" and any(x.startswith("-o") or x.startswith("--output") for x in a):
            return "tree -o (writes a file)"
        if head == "rg" and any(x in ("--pre", "--hostname-bin") or x.startswith(("--pre=", "--hostname-bin=")) for x in a):
            return "rg --pre / --hostname-bin (runs a command)"
        if head == "git":
            bad = close_agent_git_problem(a)
            if bad:
                return bad
        if head == "gh":
            bad = close_agent_gh_problem(a)
            if bad:
                return bad
    return None


def close_agent_gh_problem(a):
    """Why a `gh` call of the close agent is refused, or None: only `gh release list` and `gh release view` (a ship's release and its notes,
    read-only), never with --web / -w (opens a browser)."""
    w, j = [], 0
    while j < len(a):
        if a[j] in ("-R", "--repo"):
            j += 2  # its value names the repository, not a subcommand
            continue
        if not a[j].startswith("-"):
            w.append(a[j])
        j += 1
    if w[:1] != ["release"] or len(w) < 2 or w[1] not in ("list", "view"):
        return "gh " + " ".join(w[:2]) + " (allowed: gh release list, gh release view)"
    if any(x in ("--web", "-w") or x.startswith("--web=") for x in a):
        return "gh release view --web (opens a browser)"
    return None


def close_agent_guard(data):
    """PreToolUse for the close agent (`agent_type` abofles:abofles-close): Read, Grep and Glob as they are; Bash only when it reads
    (close_agent_cmd_problem); every other tool (a connector) denied. The hard limit behind its prompt: it returns lines and never writes. Denies (and exits) or returns."""
    tool = data.get("tool_name") or ""
    if tool in ("Read", "Grep", "Glob"):
        return
    if tool == "Bash":
        bad = close_agent_cmd_problem((data.get("tool_input") or {}).get("command") or "")
        if bad:
            deny(f"abofles: the close agent only reads — refused: {bad}.")
        return
    deny(f"abofles: the close agent has Read, Grep, Glob and read-only Bash — {tool or 'this tool'} is refused.")


CLOSE_ACTIONS_MAX = 200  # st["actions"] keeps this many connector calls (the newest)
CLOSE_SKIP_TOOLS = re.compile(r"^mcp__ccd_")  # the app's own plan, wrap-up and session tools: no outside action whose outcome needs confirming


CLOSE_TIMEOUT = 2  # seconds per git call of the close check (memo.py close-check, the fingerprint): a call past it is `not checked`, never ✓
CLOSE_AUTO_CAP = 2  # seconds per repository for `Close check = auto` at Stop: the script only, every git call of one repository inside it
CLOSE_GIT_RULES = ("pushed", "committed", "local")  # `- Close git = …`: pushed asks for clean and pushed; committed lets commits stay unpushed; local lets work stay uncommitted


def close_check_mode(cwd):
    """`- Close check = ask | auto`: ask (default) runs the check only from the pane's button or /abofles:close; auto also runs
    the script at every Stop (no agent). A value the hooks cannot read is the default."""
    w = first_word(override_value(cwd, "Close check"))
    return w if w in ("ask", "auto") else "ask"


def close_agent_mode(cwd):
    """`- Close agent = on | off`: on (default) starts the close agent in /abofles:close; off skips it (the script's lines
    only, the `Close:` rule lines stay `not checked`). A value the hooks cannot read is on."""
    return "off" if first_word(override_value(cwd, "Close agent")) in OFF_WORDS else "on"


def close_git_rule(cwd):
    """`- Close git = pushed | committed | local`: pushed (default) keeps a dirty tree, no upstream and unpushed commits ⛔;
    committed turns no upstream and unpushed commits into ⚠ "by rule"; local turns the dirty tree too. A value the hooks cannot read is pushed."""
    w = first_word(override_value(cwd, "Close git"))
    return w if w in CLOSE_GIT_RULES else "pushed"


def close_pr_check(cwd):
    """`- Close PR check = on | off`: on asks `gh pr list` for each branch the close check looks at (read-only, CLOSE_TIMEOUT per call); off
    (default) asks nothing. A value the hooks cannot read is off."""
    return select_override(cwd, "Close PR check") == "on"


def close_judged(lines):
    """The ids of the script's `Close:` rule lines the close agent judged: an agent line (`by` agent, added by close-add) that names the rule in
    `judges` with ⛔, ⚠ or ✓. The rule line itself stays as the script wrote it."""
    return {l.get("judges") for l in lines or [] if l.get("by") == "agent" and l.get("judges") and l.get("state") in ("⛔", "⚠", "✓")}


def close_verdict(lines, agent=None):
    """The verdict of an inventory: ✅ only when no line is `not checked` and no ⛔ or ⚠ is left unwaived; else the worst open state (⛔, ⚠,
    then `not checked`). A waive (`waived`, the owner's words) settles the line it is on, a `not checked` one too (close-waive refuses a script
    `Close:` rule line the close agent still has to judge). A script `Close:` rule line the close agent judged (close_judged) counts through the
    agent's line, not as `not checked`. `agent` "no" (Close agent = on and no close agent ran since the check): a clean inventory is
    `not checked`, never ✅ — the agent's part of the check has not run."""
    judged = close_judged(lines)
    states = {l.get("state") for l in lines or [] if not (l.get("src") == "rule" and l.get("by") != "agent" and l.get("id") in judged) and not l.get("waived")}
    v = next((s for s in ("⛔", "⚠", "not checked") if s in states), "✅")
    return "not checked" if v == "✅" and agent == "no" else v


def close_verdict_of(rec):
    """close_verdict of a stored record (its lines and its `agent`)."""
    return close_verdict((rec or {}).get("lines") or [], (rec or {}).get("agent"))


def close_scratch():
    """The folders whose writes are scratch, never work: the system temp folders (ABOFLES_SCRATCH_DIRS, os.pathsep-separated, replaces them)."""
    env = os.environ.get("ABOFLES_SCRATCH_DIRS")
    dirs = env.split(os.pathsep) if env is not None else [tempfile.gettempdir(), "/tmp", "/private/tmp", "/var/folders", "/private/var/folders"]
    return [os.path.realpath(d) for d in dirs if d]


def close_work_keys(root, st):
    """The work keys the close check looks at: every key but one in a scratch folder (close_scratch: a test repository in a temp folder or a
    session's scratchpad, live or deleted since) outside the project root and the launch root. A project that itself lives in a temp folder
    keeps its keys."""
    homes = [os.path.realpath(x) for x in (root, st.get("root")) if x]
    scratch = close_scratch()
    def inside(p, top):
        return p == top or p.startswith(top.rstrip(os.sep) + os.sep)
    out = []
    for k in st.get("work") or {}:
        rk = os.path.realpath(k)
        if any(inside(rk, d) for d in scratch) and not any(inside(rk, h) or inside(h, rk) for h in homes):
            continue
        out.append(k)
    return out


def close_repos(root, st):
    """The repositories the fingerprint looks at: the top of every work key (close_work_keys), else the project root; and the launch root (st root) always."""
    tops = {os.path.realpath(repo_top(k) or k) for k in close_work_keys(root, st)} or {os.path.realpath(root or os.getcwd())}
    if st.get("root"):
        tops.add(os.path.realpath(repo_top(st["root"]) or st["root"]))
    return sorted(tops)


def close_fp(root, st, sid, timeout=CLOSE_TIMEOUT, cap=None):
    """The close check's fingerprint (sha1): per repository its refs (HEAD, branches, upstreams, the stash) and its tree (the porcelain status, with
    each listed file's size and mtime), then the ledger length and turn_ts. Read-only git, `timeout` per call; a call past it puts a one-off token in,
    so no stored verdict matches it (stale, never fresh by luck). `cap` (seconds): both calls of one repository end within it."""
    return close_fp_tail(close_fp_repos(root, st, timeout, cap), close_ledger_n(sid), st)


def close_ledger_n(sid):
    """The ledger length the fingerprint counts: the session's non-empty ledger rows but the close agent's own (`close`: it judges the check,
    it changes no work), 0 when there is no ledger."""
    try:
        lines = ledger_path(sid).read_text().splitlines()
    except Exception:
        return 0
    n = 0
    for l in lines:
        if not l.strip():
            continue
        try:
            n += not json.loads(l).get("close")
        except Exception:
            n += 1
    return n


def close_turn(st):
    """The turn the close check's fingerprint counts: st["close_turn"], moved at every turn start but an agent's or a background command's
    hand-back (its work is in the repositories and the ledger already); turn_ts in a state from older hooks."""
    return st["close_turn"] if "close_turn" in st else (st.get("turn_ts") or 0)


def handback_prompt(ptxt, awaited=()):
    """True for a hand-back of an agent or a background command (prompt_kind), not a slash command nor a typed prompt."""
    return prompt_kind(ptxt, awaited) == "handback"


def close_fp_tail(h, n, st):
    """The fingerprint from the repositories' hash `h` (close_fp_repos, left unchanged), a ledger length `n` and the state's turn_ts."""
    h = h.copy()
    h.update(f"\0ledger {n}\0turn {close_turn(st)!r}".encode())
    acts = [[a.get("tool"), a.get("ts")] for a in st.get("actions") or [] if isinstance(a, dict)]  # a connector call or an outside write since the check moves it too
    h.update(b"\0actions " + json.dumps(acts).encode() + b"\0outside " + json.dumps(list(st.get("outside") or [])).encode())
    return h.hexdigest()


def close_fp_repos(root, st, timeout=CLOSE_TIMEOUT, cap=None):
    """The repositories' part of close_fp: a sha1 object over every close_repos repository's close_repo_hash (its linked worktrees too)."""
    h = hashlib.sha1()
    for rp in close_repos(root, st):
        h.update(b"\0repo " + rp.encode())
        h.update(close_repo_hash(rp, timeout, time.monotonic() + cap if cap else None))
    return h


def close_repo_hash(rp, timeout=CLOSE_TIMEOUT, end=None, worktrees=True):
    """One repository's refs (HEAD, branches, upstreams, the stash) and tree (the porcelain status, each listed file's size and mtime) as sha1
    bytes; `worktrees`: each linked worktree's tree too. Read-only git, `timeout` per call, none past `end` (time.monotonic); a call past it puts
    a one-off token in, so no stored value matches it."""
    h = hashlib.sha1()
    def git(*a, cwd=rp):
        left = timeout if end is None else min(timeout, end - time.monotonic())
        if left <= 0:
            raise subprocess.TimeoutExpired(["git", *a], 0)
        return subprocess.run(["git", "--no-optional-locks", *a], cwd=cwd, capture_output=True, timeout=left)
    def tree(top, out):
        h.update(b"\0tree " + out)
        for e in out.split(b"\0"):
            if not e:
                continue  # the empty piece after the last NUL: never the top folder's own mtime (a memo write in it moves that)
            p = e[3:] if len(e) > 3 and e[2:3] == b" " else e
            try:
                f = os.stat(os.path.join(top, os.fsdecode(p)))
                h.update(f"\0{f.st_size}:{f.st_mtime_ns}".encode())
            except (OSError, ValueError):
                h.update(b"\0-")
    try:
        if not os.path.isdir(rp):
            return b"gone"
        s = git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        if s.returncode != 0:
            return b"nogit"
        h.update(git("show-ref", "--head").stdout)
        tree(rp, s.stdout)
        if worktrees:
            w = git("worktree", "list", "--porcelain").stdout.decode("utf-8", "replace")
            for path in [l[9:] for l in w.splitlines() if l.startswith("worktree ")][1:]:  # the first is the main worktree
                h.update(b"\0wt " + path.encode())
                if not os.path.isdir(path):
                    h.update(b"gone")
                    continue
                tree(path, git("status", "--porcelain=v1", "-z", "--untracked-files=all", cwd=path).stdout)
    except subprocess.TimeoutExpired:
        h.update(f"timeout {time.time()} {os.getpid()}".encode())
    except Exception as e:
        h.update(f"error {type(e).__name__} {time.time()}".encode())
    return h.digest()


def close_fresh(root, st, sid):
    """True when the stored close check (st["close"]) has a ✅ verdict that still holds: not marked stale and its fingerprint matches now."""
    c = st.get("close")
    return isinstance(c, dict) and c.get("verdict") == "✅" and not c.get("stale") and bool(c.get("fp")) and c.get("fp") == close_fp(root, st, sid, cap=CLOSE_AUTO_CAP)


def close_touch(data):
    """PostToolUse edit and Bash, SubagentStop (subagents' too): a stored close check whose fingerprint no longer matches is marked stale, and the
    session file's Close section says so. One fingerprint (CLOSE_AUTO_CAP per repository) per call while the verdict is fresh; none after it went
    stale or with no check stored."""
    sid = data.get("session_id", "")
    st = load_state(sid) if sid else {}
    c = st.get("close")
    if "started" not in st or not isinstance(c, dict) or c.get("stale"):
        return
    root = project_root(data, st)
    if close_fp(root, st, sid, cap=CLOSE_AUTO_CAP) == c.get("fp"):
        return
    marked = None
    with state_lock(sid):
        st = load_state(sid)
        c2 = st.get("close")
        if isinstance(c2, dict) and c2.get("ts") == c.get("ts") and not c2.get("stale"):
            c2["stale"] = True
            save_state(sid, st)
            marked = c2
    if marked:
        close_section_write(root, sid, marked)


def close_section_write(root, sid, rec):
    """The session file's Close section for `rec` (close_body), only in a project that has a memo: a hook never starts one for the close check."""
    try:
        if memo_path(root).exists():
            return memo_apply(root, "close", sid, body=close_body(rec))
    except Exception:
        pass
    return None


def post_bash(data):
    """PostToolUse on Bash (the command ran; a failed one goes to PostToolUseFailure): one that runs the Now's Verify line after the last edit
    stamps st["verify_ts"] (a command that exits non-zero or is interrupted stamps nothing); a stored close check whose fingerprint moved (a
    commit, a push, a file the command wrote) is marked stale (close_touch). A subagent's command counts: it is this session's work."""
    if data.get("tool_name") != "Bash":
        return
    resp = data.get("tool_response")
    failed = isinstance(resp, dict) and (bool(resp.get("interrupted")) or any(isinstance(resp.get(k), int) and not isinstance(resp.get(k), bool) and resp.get(k) != 0
                                                                            for k in ("exitCode", "exit_code", "returnCode", "code")))
    try:
        bash_edit_scan(data)  # a file the command wrote is an edit too: before the Verify stamp, so a Verify run after it still counts
    except Exception:
        pass
    try:
        if not failed:
            verify_stamp(data)
    except Exception:
        pass
    close_touch(data)


BASH_TREE_MAX = 200  # changed files kept per work root for bash_edit_scan


def bash_tree(rp, timeout):
    """The changed files of repository `rp` (its porcelain status) as {path: "size:mtime_ns"}; None when git cannot say."""
    r = subprocess.run(["git", "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=rp, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        return None
    d = {}
    for e in r.stdout.split(b"\0"):
        if not e:
            continue
        p = os.fsdecode(e[3:] if len(e) > 3 and e[2:3] == b" " else e)  # a rename's second piece (the old path) has no status: stat fails, skipped
        try:
            f = os.stat(os.path.join(rp, p))
        except (OSError, ValueError):
            continue
        d[p] = f"{f.st_size}:{f.st_mtime_ns}"
        if len(d) >= BASH_TREE_MAX:
            break
    return d


def bash_edit_scan(data):
    """PostToolUse Bash: a file written by a command (sed -i, a heredoc, a script) counts as an edit, the same as an Edit or Write call: per work
    root, a changed file listed by git status whose size or mtime differs from the last look stamps st["edit_ts"][root]. Files that leave the
    list (a commit, a checkout) stamp nothing. The first look of a root only records it. At most CLOSE_TIMEOUT per repository."""
    sid = data.get("session_id", "")
    if not sid:
        return
    st = load_state(sid)
    if "started" not in st or not st.get("root"):
        return
    roots = [k for k in close_work_keys(project_root(data, st), st) if isinstance(k, str) and os.path.isdir(k)][:5]
    if not roots:
        return
    seen, changed = {}, []
    old = st.get("bash_tree") or {}
    for rp in roots:
        try:
            d = bash_tree(rp, CLOSE_TIMEOUT)
        except Exception:
            d = None
        if d is None:
            continue
        o = old.get(rp)
        if isinstance(o, dict) and any(o.get(p) != v for p, v in d.items()):
            changed.append(rp)
        seen[rp] = d
    if not seen:
        return
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st:
            return
        bt = st.setdefault("bash_tree", {})
        bt.update(seen)
        for k in [k for k in bt if k not in (st.get("work") or {})]:
            del bt[k]
        if changed:
            now = int(time.time())
            et = st.setdefault("edit_ts", {})
            for rp in changed:
                et[rp] = now
        save_state(sid, st)


def close_body(close):
    """The session file's Close section for a stored check: `Verdict <state> · <stamp> · <counts>`, then one line per open finding (every ⛔ first,
    then ⚠ and `not checked`, CLOSE_BODY_MAX of those), a waived one ending `· accepted by you: "<words>"`. '' for none."""
    if not isinstance(close, dict) or not close.get("verdict"):
        return ""
    lines = close.get("lines") or []
    n = {s: sum(1 for l in lines if l.get("state") == s) for s in ("⛔", "⚠", "✓", "not checked")}
    w = sum(1 for l in lines if l.get("waived"))
    head = (f"Verdict {close['verdict']} · {time.strftime('%Y-%m-%d %H:%M', time.localtime(close.get('ts') or time.time()))} · "
            + " · ".join(f"{s} {n[s]}" for s in n) + (f" · accepted by you {w}" if w else "")
            + (" · stale: the work changed since — run close-check again" if close.get("stale") else ""))
    judged = close_judged(lines)
    def row(l):
        return (f"- {l.get('state')} {l.get('src')} · " + clip(l.get("text") or "", 160)
                + (f" · accepted by you: \"{clip(l['waived'].get('trace') or '', 120)}\"" if l.get("waived") else "")
                + (" · judged by the close agent" if l.get("src") == "rule" and l.get("by") != "agent" and l.get("id") in judged else "")
                + (" · by the close agent" if l.get("by") == "agent" else ""))
    block = [row(l) for l in lines if l.get("state") == "⛔"]
    rest = [row(l) for l in lines if l.get("state") in ("⚠", "not checked")]
    more = len(rest) - CLOSE_BODY_MAX
    return "\n".join([head] + block + rest[:CLOSE_BODY_MAX] + ([f"- … {more} more in `memo.py close-check`"] if more > 0 else []))


CLOSE_BODY_MAX = 20  # ⚠ and `not checked` lines in the Close section (every ⛔ is written)
CLOSE_BLOCK_RE = re.compile(r"^Verdict ⛔ ", re.M)


def close_blocked(body, days=None):
    """True when a session file's Close section holds a stored ⛔ verdict with a ⛔ line the owner did not accept (`accepted by you`): both archive
    paths refuse it. `days`: a verdict stamped longer ago than that blocks no more — the caller's git_risk check (run again now) decides instead,
    so an old ⛔ never keeps a session forever."""
    body = body or ""
    m = re.search(r"^Verdict ⛔ · (\d{4}-\d\d-\d\d \d\d:\d\d)", body, re.M)
    if not CLOSE_BLOCK_RE.search(body):
        return False
    if days and m:
        try:
            if time.time() - time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M")) > days * 86400:
                return False
        except ValueError:
            pass
    rows = [l for l in body.splitlines() if l.startswith("- ⛔ ")]
    return not rows or any("· accepted by you:" not in l for l in rows)


def _op_close(cwd, session_id, project, body):
    """The Close section of this session's file: the stored close-check verdict (close_body), '' to drop it."""
    s = sess_read(cwd, session_id)
    s["Close"] = body or ""
    memo_touch(cwd, session_id, s)


# A reply that calls the session ready to archive (English, Arabic; the owner's list and its common forms: جاهزة / جاهزه, the bare alef). Not when
# negated (`not`, `isn't`, `cannot`, `can't say`, `whether`, `never`, مو / مش / غير / ليس / ما / مب before it, up to three words away), quoted (a
# quote mark right before or after it: the phrase talked about; a backtick is no quote) or asked (a `?` later in its sentence — unless a yes
# answers it: "Is it ready to archive? Yes.").
CLOSE_READY_RE = re.compile(r"\b(?:(?:ready|safe|good)\s+(?:to\s+(?:be\s+)?archived?|for\s+(?:the\s+)?archiv(?:e|ing))|can\s+(?:now\s+)?be\s+archived|you\s+can\s+(?:now\s+)?archive)\b"
                            r"|\barchivable\b|جاهز[ةه]?\s+لل(?:[أا]ركايف|[أا]رشف[ةه]|[أا]رشيف)|ت[قك]در\s+(?:هسه\s+)?(?:ت[أا]رشف|تسوي\s+[أا]ركايف|تعمل\s+[أا]رشف[ةه])", re.I)
CLOSE_NOT_RE = re.compile(r"(?:\bnot|n[’']t|\bcannot|\bnever|\bno\s+longer|\bwhether)\s+(?:\S+\s+){0,3}$|(?:^|\s)(?:مو|مش|غير|ليس|ليست|ما|مب|مهو|مهي)\s+(?:\S+\s+){0,1}$", re.I)
CLOSE_YES_RE = re.compile(r"[?؟]\s*(?:\*\*)?(?:yes|yeah|yep|نعم|اي|إي|ايوه)\b", re.I)


def close_ready_phrase(text):
    """The first unnegated, unquoted, unasked ready-to-archive phrase of `text` (CLOSE_READY_RE), or ''."""
    text = text or ""
    for m in CLOSE_READY_RE.finditer(text):
        before, after = text[max(0, m.start() - 60):m.start()], text[m.end():m.end() + 3]
        if before.rstrip()[-1:] in ('"', "'", "“", "‘", "«") or after.lstrip()[:1] in ('"', "'", "”", "’", "»"):
            continue
        sentence = re.split(r"[.!\n]", text[m.end():m.end() + 160], maxsplit=1)[0]
        if ("?" in sentence or "؟" in sentence) and not CLOSE_YES_RE.search(text[m.end():m.end() + 160]):
            continue
        # the negation counts inside its own clause only: "cannot say; ready to archive after push" still calls it ready
        if CLOSE_NOT_RE.search(re.split(r"[.!?؟;:،]\s|,\s|\s[—–]\s", before.split("\n")[-1])[-1]):
            continue
        return m.group(0)
    return ""


def close_auto(root, st, sid):
    """`Close check = auto` at Stop: memo.py's close_inventory, script only, CLOSE_AUTO_CAP seconds per repository; the session file's Close section
    written, and the st["close"] record to store (lines, verdict, ts, fp, turn_ts, stale, git_rule), waives of unchanged lines kept. None when the
    script cannot be loaded or fails, and when the stored check still holds (not stale, its fingerprint matches): it is kept as it is, its
    agent lines and pull request lines too. gh is never asked at Stop (one `not checked` line says so under `Close PR check = on`); the agent
    lines of the stored check whose target is unchanged are kept (close_record_of). A project with no memo gets no memo file from it."""
    c = st.get("close")
    if isinstance(c, dict) and not c.get("stale") and c.get("fp") and c.get("fp") == close_fp(root, st, sid, cap=CLOSE_AUTO_CAP):
        return None
    try:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))  # memo.py imports claims.py (the live-claim line) from its own folder
        import importlib.util
        spec = importlib.util.spec_from_file_location("abofles_memo_close", str(SCRIPTS_DIR / "memo.py"))
        M = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(M)
        rec = M.close_record_of(M.close_inventory(root, st, sid, cap=CLOSE_AUTO_CAP, pr=False), root, st, sid, fp=False, cap=CLOSE_AUTO_CAP)
    except Exception:
        return None
    close_section_write(root, sid, rec)  # the archive gates read the Close section
    rec["fp"] = close_fp(root, st, sid, cap=CLOSE_AUTO_CAP)  # after that write
    return rec


def close_ready_text(st, sid, phrase):
    """The Stop refusal for a ready phrase no fresh ✅ verdict backs."""
    c = st.get("close") if isinstance(st.get("close"), dict) else {}
    why = ("no close check ran" if not c else f"the close check says {c.get('verdict') or 'nothing'}" + (" and is stale" if c.get("stale") else "")
           if c.get("verdict") != "✅" else "the close check is stale (something changed since it ran)")
    return (f"abofles: the reply says \"{phrase}\", but {why}. The chat sentence is never the verdict: run "
            f"`{shell_cmd('memo.py', 'close-check', '--session', sid)}` and give its Verdict line, "
            "or say what is still open instead of calling it ready.")


def now_verify(root, sid):
    """The commands of the Verify line(s) in this session's Now: each backtick span, else the item up to its first `→` / `—` / `;`. [] when there is none."""
    try:
        items = now_fields(sess_read(root, sid)["Now"]).get("Verify") or []
    except Exception:
        return []
    out = []
    for it in items:
        spans = re.findall(r"`([^`]+)`", it)
        out += spans or [re.split(r"\s+(?:→|->|—|–)\s+|;", it)[0]]
    return [c.strip() for c in out if c.strip()]


def verify_match(cmd, verify):
    """True when Bash command `cmd` runs one of the Verify commands: its words, a path reduced to its file name (`python3 /abs/scripts/t.py` runs
    `python3 scripts/t.py`), appear in order in the command."""
    norm = lambda s: " ".join(os.path.basename(w.rstrip("/")) if "/" in w else w for w in posix(s).replace('"', " ").replace("'", " ").split())
    c = " " + norm(cmd) + " "
    parts = {norm(p) for p in re.split(r"&&|\|\||[;|]", cmd or "")}  # a short Verify (`make`, `tox`) counts only as a whole command part
    return any(((" " + v + " ") in c) if len(v) >= 6 else (v and v in parts) for v in (norm(x) for x in verify or ()))


def close_record(data):
    """PreToolUse (guard), for the close check: a connector write or action (an `mcp__` call that is no read, the app's own tools left out) goes to
    st["actions"] as (tool, ts). A subagent's calls count. (Verify is stamped after the command ran: post_bash.)"""
    tool = data.get("tool_name") or ""
    sid = data.get("session_id", "")
    if not sid:
        return
    if tool.startswith("mcp__"):
        if MCP_READ.match(tool) or CLOSE_SKIP_TOOLS.match(tool):
            return
        with state_lock(sid):
            st = load_state(sid)
            if "started" not in st:
                return
            acts = st.setdefault("actions", [])
            acts.append({"tool": tool, "ts": int(time.time())})
            del acts[:-CLOSE_ACTIONS_MAX]
            save_state(sid, st)


def verify_stamp(data):
    """A Bash command (it ran and exited 0: post_bash) that runs the Now's Verify line after the last edit stamps st["verify_ts"]."""
    sid = data.get("session_id", "")
    if sid:
        st = load_state(sid)  # an unlocked read first: most Bash calls change nothing
        last = max([int(v or 0) for v in (st.get("edit_ts") or {}).values()] or [0])
        if "started" not in st or not last or last <= int(st.get("verify_ts") or 0):
            return
        if not verify_match((data.get("tool_input") or {}).get("command") or "", now_verify(project_root(data, st), sid)):
            return
        with state_lock(sid):
            st = load_state(sid)
            if "started" in st:
                st["verify_ts"] = int(time.time())
                save_state(sid, st)


def guard(data):
    """PreToolUse on Read/Grep/Glob and read-only Bash: more than 3 direct reads in a row means the main session
    is doing a Read agent's job. Warn via additionalContext only (no permissionDecision: the user's permission prompt stays), never block.
    The desktop Code tab has no Grep/Glob tools, so Bash `grep`/`find`/`cat` count too; any other Bash breaks the streak."""
    tool = data.get("tool_name") or ""
    if is_memo_agent(data.get("agent_type")):
        memo_agent_guard(data)
        return
    if is_close_agent(data.get("agent_type")):
        close_agent_guard(data)  # it only reads: no work root, no connector action, no direct-read streak, no receipt or budget of its own
        return
    try:
        bash_work(data)  # a git write into a named repository counts for the work root (subagents' too: they are this session's work)
    except Exception:
        pass
    if git_guard(data):
        return  # a risky git command: its note (or denial) is this call's output; it is no read either
    if poll_guard(data):
        return  # a wait loop that never ends: its note (or denial) is this call's output; it is no read either
    try:
        close_record(data)  # before any early return: a connector write returns below, and a subagent's calls are this session's work
    except Exception:
        pass
    if in_subagent(data):
        return
    if tool.startswith("mcp__"):
        if not MCP_READ.match(tool):
            return  # a connector write or action: not a read, not a streak breaker either
        is_read = True
    elif tool not in ("Read", "Grep", "Glob", "Bash"):
        return
    elif tool == "Bash":
        cmd = (data.get("tool_input") or {}).get("command", "")
        if "scripts/topic.py" in posix(cmd):
            return  # the topic lookup: part of routing, neither a direct read nor a streak breaker
        bare = re.sub(r"'[^']*'|\"[^\"]*\"|\d?>&\d", "", cmd)  # a `>` inside quotes or `2>&1` is not a redirect into a file
        is_read = bool(READ_CMD.match(cmd)) and not WRITE_CMD.search(bare)
    else:
        is_read = True
    sid = data.get("session_id", "")
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st:
            return  # plugin not active in this session (no SessionStart marker)
        remember_transcript(data, st)
        en = effort_note(data, st)
        if plan_seed(st):
            refresh_pane(project_root(data, st), st, sid)
        pn = plan_tick(st, project_root(data, st))
        threshold = None
        if MCP_FREE.match(tool) and st.get("connector_free", 0) < FREE_FETCHES:
            st["connector_free"] = st.get("connector_free", 0) + 1  # a ticket or page fetched by key: neither counts nor breaks the streak
        elif not is_read:
            st["direct_reads"] = 0
            st["guard_warned_at"] = 0
        else:
            st["direct_reads"] = st.get("direct_reads", 0) + 1
            n = st["direct_reads"]
            last = st.get("guard_warned_at", 0)
            if st.get("gate") == "task" and st.get("task_budget") == 0:  # "Main session only": the user chose direct reads — no nudge, no streak to catch up on later
                st["direct_reads"], st["guard_warned_at"] = 0, 0
            elif not st.get("guard_task_warned"):  # once per task: a later streak of the same task is not told again (ignored 124 of 135 times)
                threshold = next((t for t in GUARD_MARKS[pace(project_root(data, st))] if n >= t and last < t), None)
                if threshold:
                    st["guard_warned_at"] = threshold
                    st["guard_task_warned"] = True
        save_state(sid, st)
    msgs = []
    if en:
        msgs.append(en)
    if threshold:
        msgs.append(guard_text(n))
    if pn:
        msgs.append(pn)
    if msgs:  # context only: an `allow` here would skip the user's permission prompt for the read (a file outside the project, a Bash command)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "\n\n".join(msgs)}}))


# the envelopes the harness itself sends as a prompt (a background job's notification, a slash command, a `!` shell's output, a reminder): not words
# the user typed. Only these exact tags count — a message that merely starts with `<` (`<div> is broken`, `<3`) is the user's own.
PROMPT_ENVELOPE_RE = re.compile(r"<(?:task-notification|command-(?:name|message|args)|local-command-(?:stdout|stderr|caveat)|bash-(?:input|stdout|stderr)|system-reminder)>")


# a message the harness delivers for someone else: one `… sent a message:` line may come first, then the tag alone on its line; after the closing tag
# nothing, or the harness's one-line trailer. Words typed after a pasted one make it the user's.
SENT_BY = r"(?:(?:Another Claude session|The [\w.:-]+ plugin) sent a message:[ \t]*\r?\n\s*)?"
AGENT_MSG_RE = re.compile(SENT_BY + r'<agent-message from="([^"\n]+)"[^>\n]*>[ \t]*(?=\r?\n|\[Subagent hand-back\])')
PEER_MSG_RE = re.compile(SENT_BY + r'<cross-session-message from="[^"\n]+"[^>\n]*>[ \t]*(?=\r?\n)')
NOTE_TRAILER_RE = re.compile(r"Read the output file to retrieve the result: [^\n]+")  # the harness's line after some task-notifications
SENT_TRAILER_RE = re.compile(r'(?:That "other Claude session" is an agent|This came from another Claude session)\b[^\n]*')
HANDBACK_MARK_RE = re.compile(r"(?:^|>)[ \t]*\[Subagent hand-back\]", re.M)
SYSTEM_NOTE_RE = re.compile(r"(?:<system-reminder>\s*)?\[SYSTEM NOTIFICATION - NOT USER INPUT\][ \t]*\r?\nThis is an automated ")
AUTO_PROMPT_RE = re.compile(SENT_BY + r"abofles: the compact is done\. Continue the work from the summary above: [^\n]* and stop\."
                            r"(?:\s*This is how Claude Code surfaces a prompt a plugin submits\b[^\n]*)?")  # the abofles-guide mod's CONTINUE_PROMPT, its own turn after a compact
DELIVERY_NOTICE_RE = re.compile(r"\[Cross-session delivery notice\] Your message to (?:another session|\S+) was (?:held|not|denied|expired|approved|released|delivered)\b[^\n]*[^\n?؟]")


def prompt_body(ptxt):
    """A prompt without the plain reminders the harness puts before it (`<system-reminder>…</system-reminder>`): the words after them are the prompt.
    Only reminders: the last one."""
    t = (ptxt or "").strip()
    while t.startswith("<system-reminder>") and not SYSTEM_NOTE_RE.match(t):
        rest = t.partition("</system-reminder>")[2].strip()
        if not rest:
            break
        t = rest
    return t


def sent_whole(t, tag, trailer=SENT_TRAILER_RE):
    """True when the message `t` ends at its `</tag>`, or with the harness's one-line trailer after it: no word typed after."""
    _, close, tail = t.rpartition(f"</{tag}>")
    return bool(close) and (not tail.strip() or bool(trailer.fullmatch(tail.strip())))


def prompt_kind(ptxt, awaited=()):
    """Who a prompt is from: "user" (typed; also whenever in doubt), "handback" (an agent or a background command that ended: a `<task-notification>`,
    bare or inside the harness's system note, or an `<agent-message>` with the `[Subagent hand-back]` mark), "peer" (another session's or a running
    agent's message), "auto" (the abofles-guide mod's turn after a compact), "envelope" (any other harness envelope: a slash command, a `!` shell's
    output, a reminder, a delivery notice). The whole prompt must be it: a typed text that quotes one later, or opens with a pasted one, is the user's.
    `awaited` (handback_awaited): an agent-message hand-back from one of these agents is a hand-back whatever follows it (a trailer not known here)."""
    t = prompt_body(ptxt)
    note = SYSTEM_NOTE_RE.match(t)
    if note and t.startswith("<system-reminder>"):
        if not t.endswith("</system-reminder>"):
            return "user"
        t = t[len("<system-reminder>"):-len("</system-reminder>")].strip()
        if not re.search(r"^<task-notification>|<agent-message from=", t, re.M):
            return "envelope"
    if t.startswith("<task-notification>") or note and "<task-notification>" in t[:2000]:
        return "handback" if sent_whole(t, "task-notification", NOTE_TRAILER_RE) else "user"
    m = AGENT_MSG_RE.match(t) or (AGENT_MSG_RE.search(t[:2000]) if note else None)
    if m:
        back = bool(HANDBACK_MARK_RE.search(t[:2600] if note else t[:600]))
        return "user" if not sent_whole(t, "agent-message") and not (back and m.group(1) in awaited) else "handback" if back else "peer"
    if PEER_MSG_RE.match(t):
        return "peer" if sent_whole(t, "cross-session-message") else "user"
    if AUTO_PROMPT_RE.fullmatch(t):
        return "auto"
    if DELIVERY_NOTICE_RE.fullmatch(t) or t.startswith("<side-sessions-event>") and t.endswith("</side-sessions-event>"):
        return "envelope"
    return "envelope" if PROMPT_ENVELOPE_RE.match(t) else "user"


def handback_awaited(st, sid, now=None):
    """The agents whose hand-back has not reached the main session yet (st["handed"]): still running by the ledger, or ended under HANDBACK_WAIT seconds ago."""
    now = time.time() if now is None else now
    return {r["agent_id"] for r in ledger_rows(sid) if r.get("agent_id") and (r.get("status") == "pending" or 0 <= now - (r.get("completed_ts") or 0) < HANDBACK_WAIT)} - set(st.get("handed") or [])


def prompt_envelope(ptxt):
    """True when a prompt is not the user's own words (prompt_kind)."""
    return prompt_kind(ptxt) != "user"


HANDED_KEEP = 20  # agents whose hand-back reached the main session, kept in st["handed"] (the newest)


def handback_ids(ptxt):
    """The agent (or background command) ids a hand-back prompt names, each once, in order: the sender of an agent-message (its report may quote other
    ids), else every task-notification's task-id."""
    t = prompt_body(ptxt)[:2000]
    m = AGENT_MSG_RE.match(t)
    ids = [m.group(1)] if m else re.findall(r"<task-id>([\w-]+)</task-id>", t) or AGENT_MSG_RE.findall(t)
    return list(dict.fromkeys(ids))


def handback_gate_only(sid, ended):
    """True when every agent that just handed back is a Judge, an Explainer, the memo agent or the close agent: the work is not over with it
    (a question comes next, or the agent belongs to no task), so no receipt note rides on that hand-back."""
    if not ended:
        return False
    aside = {r.get("agent_id") for r in ledger_rows(sid) if row_gate(r) or r.get("memo") or r.get("close")}
    return all(x in aside for x in ended)


def prompt(data):
    """UserPromptSubmit: the session effort note. The context watch runs at Stop, not here."""
    if in_subagent(data):
        return
    sid = data.get("session_id", "")
    rn = bn = mn = fn = None
    try:
        st0 = load_state(sid)
        c0 = st0.get("close")
        if isinstance(c0, dict) and not c0.get("stale") and "started" in st0 and not handback_prompt(data.get("prompt"), handback_awaited(st0, sid)):
            close_section_write(project_root(data, st0), sid, dict(c0, stale=True))  # the new turn makes it stale below: the session file says so too
    except Exception:
        pass
    with state_lock(sid):
        st = load_state(sid)
        cwd = project_root(data, st)
        last = st.get("last_activity")
        remember_transcript(data, st)
        en = effort_note(data, st)
        close_stale_pending(st, sid, cwd)
        reprice_closed(st, sid)  # the chain's last row may have been priced before its transcript was complete
        mins = break_minutes(cwd)
        ptxt = prompt_body(data.get("prompt"))
        kind = prompt_kind(ptxt, handback_awaited(st, sid))
        first = "sub_route" not in st
        fable_sync(st, data.get("transcript_path") or st.get("transcript_path") or "")  # what the user typed while the last turn ran, before turn_offset moves on
        try:
            if "sub_route" not in st and kind == "user":
                st["sub_route"] = sub_route_of(ptxt, cwd, sid)  # a sub session's first prompt is its brief: its header holds the tier and the routed setting (None: no header)
            close_archived_sessions(sid, st)
        except Exception:
            pass
        notification = kind != "user"  # only the harness's own envelope: a typed prompt that mentions "hand-back" or "task-notification" is the user's
        handback = kind == "handback"  # an agent's (or a background command's) hand-back, not a slash command nor a typed prompt
        if "close_turn" not in st and handback:
            st["close_turn"] = st.get("turn_ts") or 0  # a state from older hooks: the turn the stored check counted stays its turn
        st["turn_ts"] = time.time()  # every turn start (a notification too): the Stop hook drops a last_resolved older than this
        st["turn_offset"] = transcript_size(data.get("transcript_path") or st.get("transcript_path") or "")  # where this turn's text starts (the close check's ready gate reads from here)
        cl = st.get("close")
        if not handback:
            # close_turn is in the close check's fingerprint: a verdict holds until the next turn the user (or a slash command) starts. A
            # hand-back turn leaves it: the close agent itself hands back in one (the app runs agents in the background), and any other
            # agent's work moves the repositories or the ledger, which the fingerprint counts.
            st["close_turn"] = st["turn_ts"]
            if isinstance(cl, dict) and not cl.get("stale"):
                cl["stale"] = True
        if not notification:
            st["last_prompt_ts"] = time.time()  # the session the user types in: scripts pick it among several of one project
            loop_reset(st)  # the user spoke: every loop count starts over
            st.pop("clear_hint", None)  # the user went on in this context: the clear hint is spent
            if st.get("close_on_prompt"):
                close_task(st, "prompt")  # no receipt was wanted: the task ended with the last answer
            try:
                if not (parse_session_header(ptxt) or first and (ptxt.startswith("abofles:") or fable_asked(ptxt) and is_sub_session(st, sid))):  # a sub session's brief is the parent session's text
                    fable_hear(st, ptxt, st["last_prompt_ts"])
                    if first and isinstance(st.get("fable_user"), dict) and not st.get("session_role"):
                        st["fable_user"]["first"] = True  # no app record yet (or never: a terminal): fable_granted asks again before it counts
            except Exception:
                pass
            if not st.get("spawns_since_receipt"):
                st["connector_free"] = 0  # a new ask with no open task: its first fetch-by-key reads are free again
                st["guard_task_warned"] = False  # ... and the direct-read guard may speak once in it
        try:  # a live Fable request with no offer yet (given by this prompt, or typed while the last turn ran): offer the workflow (suggest) or say it is on (on)
            fn = fwf_prompt_note(cwd, st, data=data, first=first)
        except Exception:
            fn = None
        un = None
        try:  # the User prompt checkup is advice: any error is swallowed; it never blocks (a block erases the user's message)
            if not notification and select_override(cwd, "User prompt checkup") != "off":
                up = user_prompt_checkup(ptxt)
                if up:
                    checkup_count(st, "user", up)
                    un = user_checkup_note(up)
        except Exception:
            un = None
        inote = install_note_once(st)
        if plan_seed(st):
            refresh_pane(cwd, st, sid)
        pa = PLAN_ASK_NOTE if not notification and st.get("plan_open") and tasks_nudge_every(cwd) else None  # a new ask while a list is open: a step of its own
        g = refresh_guide(cwd, st, sid)  # also a row resolved by a script since the last hook: the ladder drops it now
        if last and mins and not notification and (time.time() - last) >= mins * 60 and not resume_off(cwd):
            away = int((time.time() - last) // 60)
            seen = resume_seen_key(cwd, sid)
            by_seen = bool(seen) and isinstance(st.get("resume_seen"), dict) and select_override(cwd, "Resume context") == "changes"  # a state from older hooks has no resume_seen: the block's hash decides
            block = None if by_seen and not resume_news(st["resume_seen"], seen) else resume_block(cwd, away, session_id=sid, guide=g)
            if block and (by_seen or st.get("resume_hash") != resume_key(block)):  # unchanged since the last injection of this session: not sent again (123 sends, 35% of injected chars)
                st["resume_hash"] = resume_key(block)
                st["resume_seen"] = seen
                rn = f"{PANE_CONTEXT_NOTE}\n\n{block}" if place(cwd, "resume") == "pane" else resume_note(block, f"the user was away {span(away)}")  # place = pane: the pane shows it, Claude gets it as context and prints nothing (as at start)
        sn = None if notification else st.pop("settle_note", None)  # the last receipt was printed in the chat: what it left saved (settle_note)
        gn = st.pop("gate_note", None)  # a background Judge/Explainer reply that unlocked nothing (see close_row)
        gn = f"abofles: {gn}" if gn else None
        ended = handback_ids(ptxt) if handback else []  # the hand-back names its agent: done, even while its SubagentStop has not closed the row yet
        if ended:
            st["handed"] = ([x for x in st.get("handed") or [] if x not in ended] + ended)[-HANDED_KEEP:]  # seen by the main session: receipt() waits no more for it
        if (handback and st.get("spawns_since_receipt") and not st.get("inflight_bg") and not background_running(sid, ended)
                and not st.get("judge_ok", 0) > 0 and not handback_gate_only(sid, ended) and not main_background_open(data, st)):
            st["running_bg"] = 0  # the chain just ended: the receipt note rides on this hand-back, so it is written in this turn, not after a Stop refusal
            rkind, instruction = receipt_decision(cwd, st, sid, soft=True)  # soft: the task may have steps left
            if rkind != "skip":
                bn = instruction
        if not notification and memo_agent_due(cwd, st) and not memo_agent_running(sid):
            rows = ledger_rows(sid)
            open_q = st.get("judge_ok", 0) > 0 or st.get("explain_md") or st.get("explain_wait") or any(r.get("status") == "pending" and row_gate(r) for r in rows)  # a judged question is open
            if not open_q and not st.get("receipt_owed") and memo_offer_claim(cwd):  # nor a Stop-hook demand; the claim records the offer first:
                mn = memo_agent_note(cwd, sid)  # ignored or not, the line is printed once per window per project, however many sessions prompt at once
        save_state(sid, st)
    msg = "\n\n".join(m for m in (en, rn, inote, gn, bn, mn, sn, pa, un, fn) if m)
    if msg:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": msg}}))


FWF_ROLES = "Read on Sonnet · Analyse and Plan on Fable · Work, Verify and the reviewers (Tester too) on Opus · Approve on Fable before the receipt"
FWF_OFFER_NOTE = (f"abofles: the user asked for Fable. Before the next agent, ask them once with AskUserQuestion: one question that starts with `{FWF_MARK}` "
                  f"and names the workflow in one line ({FWF_ROLES}; every agent keeps its cell's effort), options in this order — `{FWF_LABELS[0]}`, "
                  f"`{FWF_LABELS[1]}`, `{FWF_LABELS[2]}`. The question gate lets it through with no Judge; the hook records the answer. Then go on with the task.")
FWF_ON_NOTE = (f"abofles: Fable workflow on for this task (`Fable workflow = on`): {FWF_ROLES}; every agent keeps its cell's effort, only the model changes. "
               "The last check before the receipt is the Approve agent: abofles:abofles-approver, header `abofles: <Topic> / Approve · T<n>`."
               " After `Fable takeover` Approve FAILs on one topic (default 2) Fable does that fix itself.")
FWF_NAMED_NOTE = (f"abofles: the user named the Fable workflow: on for this task, ask no box. {FWF_ROLES}; every agent keeps its cell's effort, only the model changes. "
                  "The last check before the receipt is the Approve agent: abofles:abofles-approver, header `abofles: <Topic> / Approve · T<n>`."
                  " After `Fable takeover` Approve FAILs on one topic (default 2) Fable does that fix itself.")


def fwf_prompt_note(cwd, st, data=None, first=False):
    """The Fable workflow note of a prompt hook while the user's Fable request stands and has no offer yet (st fable_wf missing; the request newer
    than the last receipt) — given by this prompt, or typed while the last turn ran (fable_sync): `Fable workflow = suggest` -> the offer (st fable_wf
    "offered"); on -> the workflow is on (no question); off, `Fable by request = off`, or a request already offered or answered -> None. A request of
    the session's first prompt (`first`) waits while the session's role is unknown (a sub session's brief is the parent's text); a later prompt resolves
    it (fable_live) and offers. A request that named the workflow itself (fable_user `wf`, fable_hear) turns it on with no box, also over an open offer or
    an earlier answer (FWF_NAMED_NOTE). Call under the state lock."""
    g = st.get("fable_user")
    if not isinstance(g, dict) or (g.get("ts") or 0) <= (st.get("fable_end") or 0):
        return None
    mode = select_override(cwd, "Fable workflow")
    if mode == "off" or not hint_on(cwd, "Fable by request"):  # the owner's switch off: no offer, no workflow
        g.pop("wf", None)
        return None
    if g.get("first"):
        if first or data is None or not fable_live(data, st):  # not the first prompt: ask the app's record now; a sub session's drops the request
            return None
    if g.pop("wf", None) and (st.get("fable_wf") or {}).get("state") != "on":
        st["fable_wf"] = {"state": "on", "ts": int(time.time())}
        return FWF_NAMED_NOTE
    if st.get("fable_wf"):
        return None
    st["fable_wf"] = {"state": "offered" if mode == "suggest" else "on", "ts": int(time.time())}
    return FWF_OFFER_NOTE if mode == "suggest" else FWF_ON_NOTE


def background_running(session_id, ended=()):
    """True when the ledger holds a background agent of this session that has not completed yet. `ended`: agent ids known to have
    ended (a task-notification just named them) though their row may still read pending."""
    try:
        return any(row_pending(r) and r.get("agent_id") not in ended for r in (json.loads(l) for l in ledger_path(session_id).read_text().splitlines() if l.strip()))
    except Exception:
        return False


HANDBACK_WAIT = 30  # seconds after an agent's row closed in which its hand-back may not have reached the main session yet


def handback_due(st, sid, now=None):
    """True while an agent of the task ended under HANDBACK_WAIT seconds ago and its hand-back has not reached the main session (st["handed"]): the
    hand-back starts a turn of its own, with the receipt note. A row closed as lost or by the stale fallback ended long before: none is on its way."""
    now = time.time() if now is None else now
    seen = set(st.get("handed") or [])
    return any(r.get("completed_ts") and 0 <= now - r["completed_ts"] < HANDBACK_WAIT and r.get("agent_id") not in seen and r.get("how") != "lost"
               and r.get("closed_by") != "stale" and r.get("side") != "Session" and not (r.get("memo") or r.get("skip") or r.get("close")) for r in ledger_rows(sid))


def main_background_open(data, st, now=None):
    """True while the main session runs background Bash (run_in_background, or moved to the background) started in the open task, with
    no notification or kill of it yet: running work like a background agent — no receipt is due while it runs. A run started more than
    LOST_MIN ago no longer counts (a dev server left running must not hold the receipt back forever). The answer is cached in
    st["bg_open_cache"], keyed by the transcript's path, size, mtime and the cutoff (floored to the minute), so a PostToolUse burst
    does not re-scan the whole transcript."""
    tp = data.get("transcript_path") or st.get("transcript_path") or ""
    if not tp or not os.path.isfile(tp):
        return False
    now = time.time() if now is None else now
    since = max(st.get("task_started") or 0, int((now - LOST_MIN * 60) // 60) * 60)
    try:
        fs = os.stat(tp)
        key = [tp, fs.st_size, fs.st_mtime_ns, since]
    except OSError:
        key = None
    c = st.get("bg_open_cache")
    if key and isinstance(c, dict) and c.get("key") == key:
        return bool(c.get("open"))
    res = bool(background_open(tp, since=since, agents=False))
    if key:
        st["bg_open_cache"] = {"key": key, "open": res}
    return res


def review_gate_mode(cwd):
    """`- Review gate = auto | on | warn | off` (default auto: 🔴 refuses the receipt once, 🟠 warns in the guide)."""
    return select_override(cwd, "Review gate")


def reviewers_override(cwd, letter, group, topic):
    """`- Reviewers: <letter | group name | topic> = security, tester` — the names, or None when no line applies (`none` -> [])."""
    for key in (topic, group, letter):
        v = override_value(cwd, f"Reviewers: {key}") if key else None
        if v is not None:
            return [x for x in re.split(r"[,\s]+", v.strip().lower()) if x and x != "none" and x in REVIEW_SIDES]
    return None


TICKET_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d+\b")


def reviewed_earlier(cwd, prior, work, topics, now=None, tier=3):
    """The reviewers that already passed this work, before the task's last receipt: a PASS that names one of the same tickets, or below 🔴 one on the same topic
    within `Review memory` hours, with no FAIL after it. A small fix after a review does not ask them again; a FAIL or a lost reviewer still does."""
    now = time.time() if now is None else now
    keys = {k for r in work for k in TICKET_RE.findall(r.get("description") or "")}
    window = number_override(cwd, "Review memory", zero=True) * 3600
    passed = set()
    for r in prior:
        name = r.get("review")
        if not name or r.get("status") == "pending":
            continue
        if keys & set(TICKET_RE.findall(r.get("description") or "")) or (tier < 4 and r.get("topic") in topics and now - (r.get("ts") or 0) <= window):
            if r.get("verdict") == "PASS":
                passed.add(name)
            elif r.get("verdict") == "FAIL":
                passed.discard(name)
    return passed


# `<Tag> skipped: <reason>` in the receipt: the tag, a few words of its own (never past a `·`, `,`, `;` or `|`, so `Finance ✓ · Security skipped`
# does not skip Finance), `skipped`, then the reason (`:`, a dash, a bracket, because / since / as) — a bare "skipped" names no reason
# A tag, up to 40 characters with no other reviewer tag and no colon (`Security review skipped`), then `skipped` and a reason:
# `Logo Design & Logomarks: Compliance skipped: x` skips Compliance only, not Design.
SKIP_TAIL = (r"\b(?:(?!\b(?:" + "|".join(REVIEW_SIDES.values()) + r")\b)[^\n·,;|:]){0,40}?\bskipped\b\s*(?::|—|–|-|\(|because\b|since\b|as\b)\s*\S")


def receipt_workflow(text):
    """The receipt's `workflow` line (its sub-bullets joined), where a reviewer is named skipped; '' when it has none."""
    rc = parse_receipt(text or "")
    if rc:
        return rc.get("workflow") or ""
    return "; ".join(f[1] for f in (rc_field(l.strip()) for l in (text or "").splitlines()) if f and f[0] == "workflow")


def review_gap(cwd, st, sid, text):
    """What the review gate sees at a receipt: the change's tier, the reviewers it required, the ones that ran, the ones the
    receipt says were skipped, and whether the receipt is refused. None when no Work agent of this task needs reviewers."""
    wf = workflow_table()
    if not wf:
        return None
    n = st.get("spawns_since_receipt", 0) or 0  # this task's rows are the last n of the ledger (timestamps have one-second grain: two tasks can share one)
    spawned = [r for r in ledger_rows(sid) if not r.get("memo") and not r.get("skip") and not r.get("close") and r.get("side") != "Session"]  # a memo-agent, close-agent, skip or sub-session row is no spawn of the task
    rows = [r for r in spawned[-n:] if not row_gate(r)] if n else []
    work = [r for r in rows if r.get("side") == "Work"]
    if not work:
        return None
    tier = max(r.get("tier") or topic_tier(cwd, r.get("topic") or "", wf) or 0 for r in work)  # no T# in the header: the topic's tier
    if tier < 3:
        return None
    required, topics = [], []
    for r in work:
        topic = r.get("topic") or ""
        info = wf.get("topics", {}).get(topic) or next((v for k, v in wf.get("topics", {}).items() if similar(k, topic, 0.85)), None)
        if not info:
            continue
        letter = info.get("group")
        gname = (wf.get("groups", {}).get(letter) or {}).get("name", "")
        names = reviewers_override(cwd, letter, gname, topic)
        if names is None:
            names = (info.get("reviewers") or {}).get(str(tier), [])
        topics.append(topic)
        required += [n for n in names if n not in required]
    if not required:
        return None
    latest = {r["review"]: r.get("verdict") for r in rows if r.get("review")}  # each reviewer's newest row of this task
    done = sorted(k for k, v in latest.items() if v == "PASS")  # a reviewer that FAILed (or never reported) has not passed
    wl = receipt_workflow(text)  # only the receipt's `workflow` line skips a reviewer: `done → data backfill skipped: later` does not
    skipped = [k for k, w in REVIEW_SIDES.items() if re.search(r"\b" + re.escape(w) + SKIP_TAIL, wl, re.I)]
    earlier = reviewed_earlier(cwd, spawned[:-n], work, topics, tier=tier) if n else set()
    missing = [x for x in required if x not in done and x not in skipped and x not in earlier]
    mode = review_gate_mode(cwd)
    block = bool(missing) and mode != "off" and (mode == "on" or (mode == "auto" and tier == 4))
    return {"tier": tier, "required": required, "done": done, "skipped": skipped, "missing": missing, "mode": mode, "block": block, "topics": topics}


def approve_gap(cwd, st, sid, text):
    """The Fable workflow's Approve step at a receipt: {"tier", "topic"} when the workflow runs this task (fable_wf_on), a Work agent ran in it,
    its newest Approve agent did not PASS (or none ran), and the receipt's `workflow` line names no `Approve skipped: <reason>`; else None."""
    try:
        if not fable_wf_on(st, cwd):
            return None
    except Exception:
        return None
    n = st.get("spawns_since_receipt", 0) or 0
    if not n:
        return None
    spawned = [r for r in ledger_rows(sid) if not r.get("memo") and not r.get("skip") and not r.get("close") and r.get("side") != "Session"]
    rows = [r for r in spawned[-n:] if not row_gate(r)]
    work = [r for r in rows if r.get("side") == "Work"]
    if not work:
        return None
    tier = max(r.get("tier") or topic_tier(cwd, r.get("topic") or "") or 0 for r in work) or 2
    tiers = (workflow_table().get("fable_workflow") or {}).get("approve_tiers") or [1, 2, 3, 4]
    approves = [r for r in rows if r.get("side") == "Approve"]
    if tier not in tiers or approves and approves[-1].get("verdict") == "PASS":
        return None
    if re.search(r"\bApprove" + SKIP_TAIL, receipt_workflow(text), re.I):
        return None
    return {"tier": tier, "topic": work[-1].get("topic") or "its topic"}


def approve_gate_text(cwd, gap):
    """The refusal of a Fable workflow receipt with no Approve PASS: the agent, its header, model and effort (the topic's Analyse cell), its cap (the
    Verify cap) and the skip form."""
    topic, tier = gap["topic"], gap["tier"]
    rc = route_cell({"prompt": f"abofles: {topic} / Approve · T{tier}"}, cwd)
    effort = (rc[0].split("·") + [""])[1].strip().lower() if rc else ""
    effort = effort if effort in EFFORT_LABEL else "medium"
    cap = ((workflow_table().get("caps") or {}).get(str(tier)) or {}).get("Verify") or 20
    return (f"abofles: Fable workflow — the change on {topic} is closing with no Approve PASS. Start the Approve agent now: agent abofles:abofles-approver, "
            f"model fable, effort {effort} (the topic's Analyse cell, {label('fable', effort)}), prompt header `abofles: {topic} / Approve · T{tier}`, `Line cap: {cap}`; "
            "give it the plan, the diff and the Verify and reviewer replies. Then give the receipt again with `Approve ✓` in its `workflow` line; "
            "or name the skip with a reason there (`Approve skipped: <reason>`).")


def review_gate_text(gap, tier_cell):
    names = ", ".join(REVIEW_SIDES[n] for n in gap["missing"])
    tags = " · ".join(f"`abofles: {gap['topics'][0]} / {REVIEW_SIDES[n]} · T{gap['tier']}`" for n in gap["missing"])
    return (f"abofles: review gate — a {tier_name(gap['tier'])} change on {gap['topics'][0]} is closing without its reviewer{'s' if len(gap['missing']) > 1 else ''}: {names}. "
            f"Start them in parallel once Verify has passed (now, if it has) at the Review cell ({tier_cell}), prompt headers {tags}, then give the receipt again with a `workflow` line "
            f"(`- `workflow` → … · {REVIEW_SIDES[gap['missing'][0]]} ✓`); or name each one you skip with a reason in that line (`{REVIEW_SIDES[gap['missing'][0]]} skipped: <reason>`).")


def unasked_text(md):
    return ("abofles: a judged question is still unasked. Ask it now with AskUserQuestion — "
            + (f"markdown explanation first in your reply under `{EXPLAIN_MARK} **Explanation for the question below**`, then the question: text = QUESTION, a blank line, WHY (no option summary). " if md else "QUESTION, WHY and plain EXPLAIN inside the question text. ")
            + "Never \"reply in chat\" instead of the box.")


EXPLAIN_WAIT_TEXT = ("abofles: the question you asked again was refused once because its explanation was missing, and it is still unasked. Ask it now with AskUserQuestion, "
                     "with the exact text that refusal gave (no new Judge). Never \"reply in chat\" instead of the box. Asked for once only.")


def receipt_key(rc):
    """What makes two receipts the same one: the sha1 (16 hex) of their done, check and open (the header's numbers and the guide line move; a missing `open` is a none)."""
    words = ["" if k == "open" and re.match(r"none\b", rc.get(k) or "", re.I) and not none_rest(rc[k]) else " ".join((rc.get(k) or "").split()) for k in ("done", "check", "open")]
    return hashlib.sha1("|".join(words).encode("utf-8", "replace")).hexdigest()[:16]


def receipt_seen(st, rc):
    """Remember the receipt just taken for the Journal: its key (receipt_close journals it once) and when (a wrap_up after it knows the task is told)."""
    if rc:
        st["receipt_key"], st["receipt_ts"] = receipt_key(rc), time.time()


def receipt_close(root, st, sid, text, rc, own, foreign, stop_active):
    """Close the task on a receipt — the Stop hook for a printed one, `memo.py receipt` for a recorded one (at once, so a second task in
    the same turn starts its own count). Returns (closed, rc to journal or None, the review gate's refusal or None). A task with no agents
    is not closed, its receipt is journaled (once: receipt_key); a 🔴 change missing a required reviewer is refused once (`stop_active`: already refused). Caller holds the state lock."""
    closing = bool(st.get("spawns_since_receipt", 0) and (own or foreign))
    gap = review_gap(root, st, sid, text) if closing else None
    agap = approve_gap(root, st, sid, text) if closing else None  # the Fable workflow's Approve step
    key = [st.get("task_started"), st.get("task_seq") or 0]
    block = bool(gap and gap["missing"] and gap["block"]) and (st.get("review_refused") or {}).get("task") != key  # once per task: a chain of receipts recorded one per background step was refused at every step, the task never closed (DCMP 2026-11-09: 3 refusals, one task)
    agap = agap if (st.get("approve_refused") or {}).get("task") != key else None  # the Approve step's own once per task: a review refusal before it does not spend it
    if (block or agap) and not stop_active:
        for name, on, topic in (("review_refused", block, gap["topics"][0] if block else ""), ("approve_refused", agap, (agap or {}).get("topic"))):
            if on:
                st[name] = {"task": key, "topic": topic, "ts": int(time.time()), "spawns": st.get("spawns_since_receipt", 0)}  # gate_refused_open: no context watch or mid-turn receipt closes it before the reviewers
        why = [review_gate_text(gap, label(*verify_cell(gap["tier"]))) if block else None, approve_gate_text(root, agap) if agap else None]
        return False, None, "\n\n".join(w for w in why if w)  # the task stays open for the reviewers; the receipt after them is journaled
    if not closing:  # no agent ran: no task to close, no count to reset, but the work is done all the same: the Journal and the Now get it, once
        if not rc or not (own or foreign) or receipt_key(rc) == st.get("receipt_key"):
            return False, None, None  # the copy of one already journaled (memo.py recorded it, or it was printed earlier in the turn)
        st.pop("ultra_hint", None)
        receipt_seen(st, rc)
        return False, rc, None
    receipt_seen(st, rc)
    if foreign and rc:
        rc["header"] = re.sub(r"\*\*", "", receipt_header(st)[1:]).strip()  # before close_task resets the task's numbers
    close_task(st, "receipt")  # the receipt closes the task — even while a background agent of it is still running
    st.pop("review_missing", None)
    st.pop("ultra_hint", None)
    if gap and gap["missing"] and gap["mode"] != "off":
        st["review_missing"] = {"names": gap["missing"], "tier": gap["tier"], "topic": gap["topics"][0], "ts": int(time.time())}  # the guide shows it until the next task starts
    elif gap and gap["tier"] == 4 and gap["done"]:
        st["ultra_hint"] = {"topic": gap["topics"][0], "ts": int(time.time())}  # a 🔴 change closed and a reviewer passed it: the guide offers the deep review until the next task starts
    return True, rc, None


def receipt_held(st):
    """True while a refusal of this open task's receipt stands (the review gate's, or the one refusal of an unreadable printed receipt) and no
    agent started since: the context watch and a mid-turn receipt must not close the task on the refused receipt."""
    if gate_refused_open(st):
        return True
    ur = st.get("receipt_unread") or {}
    n = st.get("spawns_since_receipt", 0) or 0
    return ur.get("task") == [st.get("task_started"), st.get("task_seq") or 0] and n <= (ur.get("spawns", n) or 0)


def gate_refused_open(st):
    """True while the review gate's refusal of this open task stands: no agent started since. The refused receipt is still in the
    transcript; the context watch and a mid-turn receipt must not close the task on it (only the receipt given after the reviewers does)."""
    n = st.get("spawns_since_receipt", 0) or 0
    return any((st.get(k) or {}).get("task") == [st.get("task_started"), st.get("task_seq") or 0] and n <= ((st.get(k) or {}).get("spawns", n) or 0)
               for k in ("review_refused", "approve_refused"))  # the Approve step's refusal (Fable workflow) holds it the same way


def receipt_unread_text(root, st, sid):
    """The Stop's one refusal of a printed receipt whose fields cannot be read, with the receipt form it should have."""
    _, instruction = receipt_decision(root, st, sid)
    return ("abofles: the receipt was not read — its fields are not in receipt form, so the memo and the Abo Fles pane would not get it. "
            "Give it again, the 🧾 header copied whole and every field as below.\n" + (instruction[len("abofles: "):] if instruction.startswith("abofles: ") else instruction))


def receipt_fallback(text):
    """A receipt that still cannot be read after the one refusal, kept as written: its 🧾 line is the header, the lines after it
    (bullets and backticks dropped) are `done`, so the Journal and the pane get it instead of nothing; its must-see lines (needs_items) are `open`,
    so they reach Needs you. None when there is no 🧾 line."""
    lines = (text or "").splitlines()
    i = next((n for n, l in enumerate(lines) if RC_HEAD_RE.match(l.strip())), None)
    if i is None:
        return None
    body = [re.sub(r"^[-*•]\s*|`", "", l.strip()) for l in lines[i + 1:i + 12] if l.strip()]
    done = "(receipt not read, kept as written) " + "; ".join(body) if body else "(receipt not read, kept as written)"
    lines_ = [re.sub(r"^[\w*]+\s*(?:→|->)\s*", "", b) for b in body]  # `open → FAIL: x` is checked as `FAIL: x`
    need = needs_items("; ".join(lines_), lines_)  # an ATTENTION, a FAIL or an owner decision in it still reaches Needs you
    rc = {"header": re.sub(r"\*\*", "", RC_HEAD_RE.sub("", lines[i].strip())).strip(), "done": done, "why": "", "workflow": "", "check": "", "open": "; ".join(need), "next": "",
          "items": {"done": [done], **({"open": need} if need else {})}, "inline": {"done"}}
    return rc


def stop_msg_hash(text):
    """The sha1 (16 hex) of a Stop's reply, white space folded: st stop_msg keeps it, not the text."""
    return hashlib.sha1(" ".join((text or "").split()).encode("utf-8", "replace")).hexdigest()[:16]


def stop_msg_stale(data, st, texts=None):
    """True when the Stop's last_assistant_message is an earlier turn's reply: before Claude Code 2.1.339 a turn with no text hands Stop the
    reply before it. Stale = the text the last Stop recorded (st stop_msg, its sha1), recorded in another turn, and not among this turn's
    transcript texts (`texts`, else read from turn_offset). With no transcript or no turn_offset it is this turn's. Never raises."""
    try:
        last = data.get("last_assistant_message") or ""
        sm = st.get("stop_msg")
        if not last or not isinstance(sm, dict) or sm.get("h") != stop_msg_hash(last):
            return False
        if (sm.get("turn") or 0) == (st.get("turn_ts") or 0):
            return False  # this turn's Stop again (after a refusal): its own reply
        tp = data.get("transcript_path") or st.get("transcript_path") or ""
        if not tp or st.get("turn_offset") is None or not os.path.isfile(tp):
            return False
        if int(st.get("turn_offset") or 0) > transcript_size(tp):
            return False  # the transcript was replaced since the prompt: this turn's text cannot be found
        if texts is None:
            texts = assistant_texts_after(tp, max(int(st.get("turn_offset") or 0), transcript_size(tp) - 400_000))
        norm = " ".join(last.split())
        return all(" ".join(t.split()) != norm for t in texts)  # written in this turn: a real reply equal to the last turn's
    except Exception:
        return False


def close_turn_texts(data, st):
    """What the main session said this turn: its assistant texts since the prompt (st turn_offset; the transcript's last 400 KB at most), the final
    reply, and a receipt `memo.py receipt` recorded this turn."""
    out = []
    tp = data.get("transcript_path") or st.get("transcript_path") or ""
    if tp and st.get("turn_offset") is not None:
        out += assistant_texts_after(tp, max(int(st.get("turn_offset") or 0), transcript_size(tp) - 400_000))
    last = data.get("last_assistant_message") or ""
    if last and last not in out and not stop_msg_stale(data, st, out):  # an earlier turn's reply (Claude Code < 2.1.339) is not this turn's
        out.append(last)
    saved = st.get("receipt_saved") or {}
    if saved.get("text") and (saved.get("ts") or 0) >= (st.get("turn_ts") or 0) - 5:
        out.append(str(saved["text"]))
    return out


def close_stop(data, sid):
    """The close check's part of a Stop, before the state lock: (record, phrase). `Close check = auto` runs the script (close_auto) and gives the
    st["close"] record to store; `phrase` is a ready-to-archive phrase of this turn (close_turn_texts: mid-turn text and a recorded receipt too)
    when no fresh ✅ verdict backs it. The Stop is refused once per turn: st close_refused holds the turn it refused, whatever refused the Stops
    before it (`stop_hook_active` is not asked). A failure gives (None, '')."""
    try:
        st = load_state(sid)
        if "started" not in st:
            return None, ""
        root = project_root(data, st)
        new = close_auto(root, st, sid) if close_check_mode(root) == "auto" else None
        refused = st.get("close_refused") is not None and st.get("close_refused") == (st.get("turn_ts") or 0)
        phrase = "" if refused else close_ready_phrase("\n\n".join(close_turn_texts(data, st)))
        if phrase and (new["verdict"] == "✅" if new else close_fresh(root, st, sid)):
            phrase = ""
        return new, phrase
    except Exception:
        return None, ""


def receipt(data):
    """Stop: (1) if this turn started abofles agents and the final message has no receipt block, refuse the stop
    once so the 5-line receipt gets printed (`stop_hook_active` means we already did); (2) the context watch —
    a passed mark refuses the stop once so the warning is the last thing the user sees in the turn. Each mark
    warns once, so the second stop always goes through. (3) the close check: a reply that calls the session ready to archive with no fresh ✅ verdict
    is refused once (close_stop); `Close check = auto` stores this Stop's inventory. (4) the clear hint (clear_hint_stop): a Stop that closed a task
    (here, or by `memo.py receipt` in this turn) and said nothing else may name /clear — a systemMessage or the guide's last item."""
    if in_subagent(data):
        return
    sid = data.get("session_id", "")
    st0 = load_state(sid)
    raw = data.get("last_assistant_message") or ""
    stale = stop_msg_stale(data, st0)  # Claude Code < 2.1.339: a turn with no text hands Stop the reply before it; its receipt is not this turn's
    text = "" if stale else raw
    reasons = []
    if not (has_receipt(text) or looks_like_receipt(text)):  # Receipt place = pane: the receipt was recorded this turn by `memo.py receipt`
        saved = st0.get("receipt_saved") or {}
        if saved.get("text") and not saved.get("closed") and (saved.get("ts") or 0) >= (st0.get("turn_ts") or 0) - 5:
            text = saved["text"]  # a recorded receipt that closed its task at once (`closed`) was journaled then
    own = has_receipt(text)
    foreign = not own and looks_like_receipt(text)  # the model's own header: it closes the task like the computed one, the journal gets the computed header
    rc = parse_receipt(text) if own or foreign else None
    saved0 = st0.get("receipt_saved") or {}
    closed_early = bool(saved0.get("closed")) and (saved0.get("ts") or 0) >= (st0.get("turn_ts") or 0) - 5  # `memo.py receipt` closed the task this turn
    close_new, ready = close_stop(data, sid)  # git calls (2 s caps) before the state lock
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st:
            return
        st["last_activity"] = int(time.time())
        if raw and not stale:
            st["stop_msg"] = {"h": stop_msg_hash(raw), "turn": st.get("turn_ts") or 0}  # stop_msg_stale: a stale one keeps the turn it came in
        if close_new:
            st["close"] = close_new  # Close check = auto: this Stop's inventory, stored like memo.py close-check stores it
        if ready:
            reasons.append(close_ready_text(st, sid, ready))  # refused once per turn: close_refused lets this turn's next Stop through
            st["close_refused"] = st.get("turn_ts") or 0
        launching = bool(st.get("inflight_bg"))  # a background launch whose post has not written its pending row yet: it runs
        st["inflight"], st["inflight_bg"], st["inflight_ids"] = 0, 0, {}  # no Agent call outlives the turn: a failed call never ran its post
        st.pop("receipt_saved", None)  # read above, used once
        if not (own or foreign):  # the turn's last message is no receipt: one printed earlier in the turn (before a last tool call, e.g. wrap_up) is the receipt
            mt = midturn_receipt(data, st, want_text=True)
            if mt:
                text, own, foreign = mt, True, False
                rc = parse_receipt(mt)
        refresh_main_model(data, st)
        ms = main_spend_read(st, data.get("transcript_path") or st.get("transcript_path"))  # the main session's own spend, read on from the last Stop
        if ms:
            st["main_spend"] = ms  # before refresh_guide below: the pane's totals carry it
        root = project_root(data, st)
        close_stale_pending(st, sid, root)
        reprice_closed(st, sid)  # a row priced at its SubagentStop before its last message was written: priced again now
        st["running_bg"] = pending_count(sid)  # the header's `· N running` says what the ledger says now (stop() does not lower it)
        chain = launching or background_running(sid) or handback_due(st, sid)  # a spawn of the task still pending/running, or its hand-back on the way: the receipt is due when it ends
        lr = st.get("last_resolved")
        if lr and (lr.get("ts") or 0) < (st.get("turn_ts") or st.get("last_prompt_ts") or 0):
            st.pop("last_resolved", None)  # resolved in an earlier turn: that turn has ended, the Undo is spent
        refresh_guide(root, st, sid)
        pending = st.get("spawns_since_receipt", 0)
        live = unlock_live(st, ledger_rows(sid), time.time())  # an unlock from an earlier task, or an old one nobody is replying to, is dropped below
        unasked = (live and not data.get("stop_hook_active") and not background_running(sid)
                   and (time.time() - st.get("gate_wait_ts", 0)) > GATE_WAIT)  # before reset_task clears the unlock; not while a gate agent is still replying
        spent = (live and bool(data.get("stop_hook_active")) and not background_running(sid)
                 and st.get("unasked_ts") is not None and st.get("unasked_ts") == st.get("judge_ok_ts")  # this unlock was demanded: a Stop refused for another reason (a receipt) spends no unlock made after it
                 and (time.time() - st.get("gate_wait_ts", 0)) > GATE_WAIT)  # this turn's first Stop demanded the question and the model ended the turn without asking (it answered instead): one demand per unlock, never a second turn
        ok_before = st.get("judge_ok", 0)  # reset_task below zeroes it
        unasked_md = bool(st.get("explain_md"))
        waiting = (bool(st.get("explain_wait")) and not unasked and not data.get("stop_hook_active") and not st.get("explain_wait_told") and not background_running(sid)
                   and (st.get("explain_wait_ts") or 0) >= (st.get("turn_ts") or 0))  # a re-ask qgate refused in this turn for its missing explanation: it holds no unlock, so `unasked` never sees it
        ex_keep = {k: st[k] for k in EXPLAIN_KEYS if k in st}  # reset_task clears the explain state; an unlock that survives it keeps its own
        unread = bool((own or foreign) and rc is None and pending)  # a printed receipt the memo cannot read: closing on it would drop it silently
        if unread and not data.get("stop_hook_active"):
            closing, refusal = False, receipt_unread_text(root, st, sid)  # refused once: the task stays open, the receipt is printed again
            st["receipt_unread"] = {"task": [st.get("task_started"), st.get("task_seq") or 0], "spawns": st.get("spawns_since_receipt", 0)}  # receipt_held: no context watch closes it meanwhile
        else:
            if unread:
                rc = receipt_fallback(text)  # the one refusal is spent: the Journal keeps the receipt as written, never nothing
            closing, rc, refusal = receipt_close(root, st, sid, text, rc, own, foreign, bool(data.get("stop_hook_active")))
        refused = refusal is not None
        if refused:
            reasons.append(refusal)
        if closing:
            pass  # closed by the receipt above
        elif pending and not refused and not chain and not main_background_open(data, st):  # a chain still running (a pending row, a launch in flight, the task's background Bash): the receipt is due when it ends
            kind, instruction = receipt_decision(root, st, sid)
            owed = bool(st.get("receipt_owed"))  # a nudge went unanswered, or the last turn ended on a question: this Stop asks again
            asks = ends_with_question(text) or (bool(st.get("turn_ts")) and st.get("turn_ask") == st["turn_ts"])  # the reply, or this turn's wrap_up `ask`
            if asks and not owed:
                if kind != "skip":
                    st["receipt_owed"] = True  # the task waits on the user's answer: no nudge now, the next turn's Stop asks; count, budget and gate answer stay open
            elif kind == "skip":
                st["close_on_prompt"] = True  # no receipt wanted: the task closes at the next real user prompt, not here
            elif data.get("stop_hook_active"):
                st["receipt_owed"] = True  # the one nudge is spent and no receipt came: the task stays open until one is printed
            else:
                reasons.append(f"abofles: {pending} agent(s) started, no receipt{' (still owed from the last turn)' if owed else ''}. Print it now.\n" + (instruction[len("abofles: "):] if instruction.startswith("abofles: ") else instruction))
        elif not pending and st.get("gate") == "task" and not st.get("task_budget"):
            st["gate"], st["task_budget"], st["task_parallel"] = None, None, None  # "Main session only" was for that turn's task
        if live and not unasked and not spent:
            keep_unlock = ok_before  # a gate agent is still replying: the unlock survives the task reset below
        else:
            keep_unlock = 0
            if not live or spent:
                st["judge_ok"] = 0  # stale: made before the task began, too old with no gate agent running, or demanded once and not asked
                if spent:
                    for k in EXPLAIN_KEYS:
                        st.pop(k, None)
        if unasked:
            st["judge_ok"] = max(st.get("judge_ok", 0), ok_before, 1)  # keep every unlock alive for the questions that must follow (reset_task zeroed it)
            st.update(ex_keep)
            st["explain_md"] = unasked_md
            reasons.append(unasked_text(unasked_md))
        elif waiting:
            st.update(ex_keep)
            st["explain_wait_told"] = True
            reasons.append(EXPLAIN_WAIT_TEXT)
        elif st.get("explain_wait") and not background_running(sid):  # demanded once and not asked, or left from an earlier turn: nothing waits on it any more
            for k in ("explain_wait", "explain_wait_ts", "explain_wait_told"):
                st.pop(k, None)
        if keep_unlock:
            st["judge_ok"] = max(st.get("judge_ok", 0), keep_unlock)
            st.update(ex_keep)
        if st.get("judge_ok", 0) > 0 and (keep_unlock or unasked):  # restored after close_task: dated into the new task, so the next Stop does not drop it
            sendmsg_unlock = bool(st.get("gate_wait_ts")) and (st.get("judge_ok_ts", 0) or 0) <= st["gate_wait_ts"]
            st["judge_ok_ts"] = max(st.get("judge_ok_ts", 0) or 0, st.get("task_started", 0) or int(time.time()))
            if sendmsg_unlock:
                st["gate_wait_ts"] = st["judge_ok_ts"]  # stays a SendMessage unlock: it still expires after GATE_WAIT
        if unasked:
            st["unasked_ts"] = st.get("judge_ok_ts")  # the unlock this Stop demanded: only its own unanswered demand spends it
        elif spent or not live:
            st.pop("unasked_ts", None)
        mark0 = st.get("context_warned_at", 0)
        cw = context_watch(data, st)
        if cw:
            reasons.append(cw)
        mark_moved = st.get("context_warned_at", 0) != mark0
        if st.get("receipt_owed") or spent or st.get("context_warned_at", 0) != mark0:
            refresh_guide(root, st, sid)  # the "receipt owed" item was just raised, the spent unlock's "ask" item must go, or a context mark was passed (the pane's Context line)
        save_state(sid, st)
    journal_retry(sid)  # a receipt a busy memo refused earlier goes in first, in its order
    if rc:
        had = open_need_ids(root, sid)
        jr = journal_keep(root, sid, rc)
        with state_lock(sid):  # the receipt's open items just reached Needs you: the guide (and the band) show them now
            st = load_state(sid)
            st["settle_note"] = settle_note(root, st, sid, rc, had, jr.value if jr else None)  # a printed receipt has no command output to carry the note: the next prompt hands it over
            refresh_guide(root, st, sid)
            save_state(sid, st)
    resume_seen_store(root, sid)  # after this Stop's own memo writes: the session's own receipt is no news to it
    line = clear_hint_stop(data, sid, root, closing or closed_early, not reasons and not cw and not mark_moved, "" if stale else raw)
    if reasons:
        if len(reasons) == 1 and not cw:
            reasons[0] += " Nothing after it."
        print(json.dumps({"decision": "block", "reason": "\n\n".join(reasons)}))
    elif line:
        print(json.dumps({"systemMessage": line}))  # shown to the user under the reply; Claude gets nothing, the turn ends as it would


CLEAR_LINE = "Abo Fles: task closed, context {n}K. {saved}Next task unrelated? Start clean:\n/clear\n{back}"  # the command alone on its line (an RTL chat keeps it whole)
CLEAR_STEP = 50  # K tokens the context must grow past the last hint before a later task end hints again


def clear_line(root, tokens, saved=0):
    """The chat's clear hint for a context of `tokens`, naming the `saved` open items the memo keeps (none named at 0): with `Resume = off` the memo
    comes back only by /abofles:resume, so the line says that."""
    s = saved_open_text(saved)
    return CLEAR_LINE.format(n=int(tokens) // 1000, saved=s + ". " if s else "", back="/abofles:resume brings it back." if resume_off(root) else "The memo brings this work back.")


def session_since(st):
    """Where this session's own ledger rows start for what is still open: its first start (a compact or a resume moves `started`, never this), 0 when not known."""
    return st.get("first_started") or 0


def open_problem_rows(rows, since=0):
    """The ledger rows since `since` with a FAIL no later PASS on its topic settled, or an ATTENTION (a PASS does not settle it), and not resolved by hand. The one rule of the guide, the
    pane's Open FAIL, status.py, bill.py, the receipt's note and the clear hint."""
    passed, out = set(), []
    for r in reversed(rows):
        if not r.get("resolved") and (r.get("ts") or 0) >= since and ((r.get("verdict") == "FAIL" and topic_norm(r.get("topic")) not in passed) or r.get("attention")):  # a PASS settles a FAIL; an ATTENTION waits for its resolve
            out.append(r)
        if r.get("verdict") == "PASS":
            passed.add(topic_norm(r.get("topic")))
    return out[::-1]


def row_ref(r):
    """What `status.py --resolve` settles a ledger row by: its agent id, or `ts<its stamp>` for a row that has none."""
    return r.get("agent_id") or f"ts{r.get('ts')}"


def rerun_ok(rows, i):
    """True when a later row of the same side and topic came back done and not low: the partial, blocked or low reply at `i` was escalated and is settled."""
    r = rows[i]
    return any(x.get("side") == r.get("side") and topic_norm(x.get("topic")) == topic_norm(r.get("topic")) and x.get("status") == "done" and x.get("confidence") != "low" for x in rows[i + 1:])


def memo_mine(line, sid, root=None):
    """True for an open Needs-you line of this session or with no session tag, or (with `root`) one whose session is gone for good (need_orphan).
    A closed session's other items go to the guide's `Recheck after` item."""
    return need_open(line) and (need_tag_of(line)[0] in (sid8(sid), None) or bool(root) and need_orphan(root, line))


def saved_open_count(root, sid, st=None):
    """How many open items the memo saves for this session: its Now's Left lines, the Next lines it owns and its own or untagged open Needs-you items; one in
    two of them counts once (now_items: a line under Left and Next is one, as in settle_rows)."""
    seen, steps = [], plan_strip(load_state(sid) if st is None else st)  # settle_rows' rule: a task-list step is the list's, never a saved item
    sess = sess_read(root, sid)
    proposed = next_proposals(load_state(sid) if st is None else st, sess["Now"], sess["Journal"])
    for text in [" ".join([x] + c) for k, x, c in now_items(sess["Now"]) if x not in steps and (k == "Left" or x not in proposed)] + [need_text(l) for l in memo_read(root)["Needs you"].splitlines() if memo_mine(l, sid, root)]:  # a wrapped Left line is one item
        if not any(item_same(text, x) for x in seen):
            seen.append(text)
    return len(seen)


def open_need_ids(root, sid):
    """The ids of this session's own and the untagged open Needs-you items."""
    return {need_id(l) for l in memo_read(root)["Needs you"].splitlines() if memo_mine(l, sid, root)}


SETTLE_EACH = 3  # older open items of each group the receipt's note lists; `memo.py saved` prints them all


def settle_rows(root, st, sid, rc=None, had=None, cut=(), looks=()):
    """What is saved and still open, as (group, text, left id or None) rows: the session's open FAIL / ATTENTION rows, the Left lines of its Now, its own and
    the untagged Needs-you items, each with the command that settles it. After a receipt `rc`: without its own `open` items (they are fresh), and only the
    Needs-you items that were open before it (`had` = their ids) or that hold an old Left line it moved there (`cut`, first in their group). Left lines the receipt's `done` seems to cover (`looks`)
    come first in theirs, marked, each with its own left-done command: they stay until settled with evidence. The steps of a task list are the list's, never Left lines here."""
    fresh = receipt_left(rc) + needs_items(rc.get("open"), receipt_items(rc, "open")) if rc else []
    steps = plan_strip(st)
    ev = ' --trace "<evidence>"'
    out = []
    for r in open_problem_rows(ledger_rows(sid), session_since(st)):
        out.append(("fail", f"{'FAIL' if r.get('verdict') == 'FAIL' else 'ATTENTION'} · {r.get('topic') or r.get('side') or '?'} → `{shell_cmd('status.py', '--resolve', row_ref(r), '--session', sid)}{ev}`", None))
    lefts, needs = [], []
    sess = sess_read(root, sid)
    proposed = next_proposals(st, sess["Now"], sess["Journal"])
    for k, x, c in [(k, x, c) for k, x, c in now_items(sess["Now"]) if k == "Left" or x not in proposed]:  # a Next line the memo owns is open work too; a wrapped Left line is one row, under its head line's id
        if x not in steps and not any(item_same(x, y) for y in fresh):
            i = "#" + left_id(x, sid)
            seem = x in looks
            lefts.append((not seem, ("left", f"{k} {i} · {clip(' '.join([x] + c), 120)}" + (f" — looks done by this receipt → `{shell_cmd('memo.py', 'left-done', i)}{ev} --session {sid}`" if seem else ""), None if seem else i)))
    for l in memo_read(root)["Needs you"].splitlines():
        moved = any(item_same(need_text(l), y) for y in cut)
        if memo_mine(l, sid, root) and (had is None or need_id(l) in had or moved) and not any(item_same(need_text(l), y) for y in fresh):
            needs.append((not moved, ("need", f"Needs you · {clip(need_text(l), 120)} → `{shell_cmd('memo.py', 'resolve', '#' + need_id(l), '--session', sid)}{ev}`", None)))
    return out + [r for _, r in sorted(lefts, key=lambda x: x[0])] + [r for _, r in sorted(needs, key=lambda x: x[0])]  # stable: this receipt's own first


def settle_text(rows, head, sid, each=None):
    """settle_rows as a numbered note under `head`: `each` of a group at most, then how many more and the command that lists them all; '' for no row."""
    if not rows:
        return ""
    shown = [r for g in ("fail", "left", "need") for r in [x for x in rows if x[0] == g][:each]]
    out = [head] + [f"{i}) {t}" for i, (_, t, _) in enumerate(shown, 1)]
    if len(rows) > len(shown):
        out.append(f"+{len(rows) - len(shown)} more: `{shell_cmd('memo.py', 'saved', '--session', sid)}` lists all")
    left = [i for _, _, i in shown if i]
    if left:
        out.append(f"Left lines that are done: `{shell_cmd('memo.py', 'left-done')} \"{left[0] if len(left) == 1 else '<#id>[,<#id>]'}\" --trace \"<evidence>\" --session {sid}`")
    if any(g == "need" for g, _, _ in shown):
        out.append(f"A Needs-you item you checked that is still open: `{shell_cmd('memo.py', 'recheck')} \"<#id>\" --trace \"<what you checked>\" --session {sid}`")
    return "\n".join(out)


def settle_note(root, st, sid, rc, had, moved=None):
    """The note after a receipt: what was saved before it and is still open (settle_rows, SETTLE_EACH of a group), and an open task list nobody ticked.
    Claude judges each; nothing is settled here. `moved` = the receipt's {cut, looks} (receipt_now_write). '' when there is nothing."""
    moved = moved if isinstance(moved, dict) else {}
    note = settle_text(settle_rows(root, st, sid, rc, had, moved.get("cut") or (), moved.get("looks") or ()), "abofles: still saved from before this receipt. Settle only what is proven done, with the evidence; leave the rest:", sid, SETTLE_EACH)
    n = sum(1 for x in (st.get("plan") or {}).get("items") or [] if isinstance(x, dict) and x.get("status") != "completed") if plan_live(st.get("plan")) else 0
    return "\n".join(x for x in (note, f"abofles: the task list has {n} open step{'s' if n != 1 else ''}: tick {'them' if n != 1 else 'it'} or wrap it up." if n else "") if x)


def clear_safe(root, st, sid, data, text):
    """True when a /clear loses nothing the memo does not bring back: no task, receipt or journal write pending; no agent, hand-back, background
    Bash or sub session running; no task list, judged question, unlock or question to the user open (`text` = the turn's reply); no FAIL or
    ATTENTION of the session without a later PASS; no guide item but an offer or one that only restates what the memo saves. The Now's Left lines
    and the Needs-you items are saved in the memo: they never block, the hint counts them (saved_open_count). Any failure is False."""
    try:
        if st.get("spawns_since_receipt") or st.get("receipt_owed") or st.get("close_on_prompt") or receipt_held(st) or st.get("journal_retry"):
            return False
        since = st.get("first_started") or st.get("started") or 0
        if background_running(sid) or handback_due(st, sid) or pending_count(sid) or main_background_open(data, dict(st, task_started=since)):
            return False  # the closed task's start is gone: background Bash is looked for over the whole session (LOST_MIN at most)
        subs = open_sub_sessions(sid, st)
        if (subs and subs[0]) or st.get("plan_open"):
            return False
        if st.get("judge_ok", 0) > 0 or gate_remaining(st) or st.get("explain_md") or st.get("explain_wait"):
            return False
        if ends_with_question(text) or (st.get("turn_ts") and st.get("turn_ask") == st["turn_ts"]):
            return False
        rows = ledger_rows(sid)
        if open_problem_rows(rows, session_since(st)):
            return False
        for g in guide_entries(root, st, sid, ctx_state=(None, None), rows=rows):
            gid = g.get("id") or ""
            if g.get("p") in ("✅", "🟢", "🧹") or gid.startswith(("dec:", "old:", "ctx")):
                continue  # an offer, the context itself (what /clear answers), and the Needs-you items the memo saves
            if gid == "close" and all(l.get("src") in ("left", "needs") for l in (st.get("close") or {}).get("lines") or []
                                      if isinstance(l, dict) and l.get("state") in ("⛔", "⚠") and not l.get("waived")):
                continue  # a stored close check whose open lines only repeat the memo's Left lines and Needs-you items
            return False
        return True
    except Exception:
        return False


def clear_now_fresh(root, sid):
    """True when this session's Now is not older than its last receipt in the Journal — written from that receipt first when it is, by the same
    memo operation PreCompact runs (_op_precompact: a /clear runs no PreCompact). `Memo on compact = off` writes no Now: an older one stays, False.
    False too when the write fails or anything goes wrong: /clear would lose what the Now lacks."""
    try:
        s = sess_read(root, sid)
        lr = last_receipt(s["Journal"])
        if not lr:
            return True
        we, _ = now_written(s["Now"])
        rt = stamp_epoch(lr[0])
        if we is not None and (rt is None or rt <= we):
            return True
        if memo_on_compact(root) != "auto":
            return False
        r = memo_apply(root, "precompact", sid)
        if r and isinstance(r.value, dict):
            next_proposed(sid, r.value.get("next"))
        return bool(r)
    except Exception:
        return False


def clear_hint_stop(data, sid, root, closed, quiet, text):
    """The clear hint of a main-session Stop: every Stop drops the last one (st clear_hint); a Stop that `closed` a task, said nothing else (`quiet`)
    and finds the context at `Clear hint at` or past it and CLEAR_STEP K past the last hint (st clear_hinted; a context smaller than that re-arms it)
    sets it again when clear_safe holds (read first: no Now is written for a hint that does not follow) and the Now is as new as the closing receipt
    (clear_now_fresh, outside the state lock: it takes the memo lock; a failed write sets no hint). `open` in it is
    saved_open_count, so the guide and status.py never read the memo for it. The state is saved only when the hint or clear_hinted changed. Returns the line for the chat (`Clear hint = chat`), else None."""
    try:
        with state_lock(sid):
            st = load_state(sid)
            if "started" not in st:
                return None
            had = st.pop("clear_hint", None)
            hinted0 = hinted = st.get("clear_hinted") or 0
            tokens = None
            where = clear_hint_place(root) if closed and quiet else "off"
            if where != "off" and not is_sub_session(st, sid) and not isinstance(st.get("sub_route"), dict):
                tokens = context_tokens(data.get("transcript_path") or st.get("transcript_path") or "")
                if tokens is not None and hinted and tokens < hinted * 1000:
                    st.pop("clear_hinted", None)  # a compact made it smaller: the hint is armed again
                    hinted = 0
                if tokens is not None and (tokens < clear_hint_at(root) * 1000 or (hinted and tokens < (hinted + CLEAR_STEP) * 1000)):
                    tokens = None
            if had or hinted != hinted0:
                if had:
                    refresh_guide(root, st, sid)
                save_state(sid, st)
        if tokens is None:
            return None
        with state_lock(sid):  # read only: nothing is saved here
            st = load_state(sid)
            if "started" not in st or not clear_safe(root, st, sid, data, text):
                return None  # no hint follows: the Now is not touched
        if not clear_now_fresh(root, sid):
            return None
        with state_lock(sid):
            st = load_state(sid)
            if "started" not in st or not clear_safe(root, st, sid, data, text):
                return None  # something opened since the first check
            saved = saved_open_count(root, sid, st)
            st["clear_hint"] = {"tokens": tokens, "ts": int(time.time()), "open": saved}
            st["clear_hinted"] = tokens // 1000
            refresh_guide(root, st, sid)
            save_state(sid, st)
            return clear_line(root, tokens, saved) if where == "chat" else None
    except Exception:
        return None


def close_row(row, text, st, sid, cwd, how="", note=""):
    """Fill a pending ledger row from the agent's final text (or close it without one). `how` = where the text came from
    (get_reply's code, or "lost"); `note` = a line for the row's warnings. Caller holds the state lock."""
    stype = row.get("agent") or ""
    if not text and how != "lost":
        how = "no_reply"
    if how:
        row["how"] = how
    if text:
        fields, warnings = analyze(text, stype, row.get("cap"), row.get("cwd") or cwd, row.get("dirs") or (), row_kind(row))
    else:  # no reply text (killed, timed out): close the row anyway so the chain can end
        fields, warnings = {"status": "blocked", "confidence": "low"}, ["background agent lost: no transcript after %d min" % LOST_MIN if how == "lost" else "background agent ended without a reply"]
    had_verdict = row.get("verdict")  # read before the update: analyze()'s fields carry verdict None
    row.update(fields)
    if had_verdict and not row.get("verdict"):
        row["verdict"] = had_verdict
    # a re-close (stale close, then the real report): the transcript usage is cumulative, so the earlier close's share is taken back AFTER
    # the full usage is added — the delta is right even when a receipt reset the task in between (taking it back first would clamp at 0)
    earlier = (row.get("tokens") or 0, row.get("usd") or 0.0, row.get("base_usd") or 0.0) if row.get("tokens") is not None and not row.get("close") else None
    spend = (spend_apart(st, sid, row.get("agent_id"), row.get("model"), row.get("base_model")) if row.get("close") else
             add_spend(st, sid, row.get("agent_id"), row.get("model"), row.get("side") or "?", row.get("effort"), row.get("base_model")))
    if earlier and spend:
        st["task_tokens"] = max(0, st.get("task_tokens", 0) - earlier[0])
        st["task_usd"] = max(0.0, st.get("task_usd", 0.0) - earlier[1])
        st["task_base_usd"] = max(0.0, st.get("task_base_usd", 0.0) - earlier[2])
    row.update(spend)
    kind = {"judge": "judge", "explain": "explainer"}.get(row_gate(row), "")
    if kind and text and not had_verdict:  # the same gate rule as a sync reply in post(): every judge block counts; a re-close never unlocks twice
        rkey = (row.get("agent_id") or "") + (f"#r{row['resumed']}" if row.get("resumed") and kind == "judge" else "")  # a resumed Judge's reply is a new round: its questions add to the count, not replace it
        verdict, gw, _ = apply_gate_reply(st, text, kind, sid, cwd, row.get("tier"), st.get("transcript_path") or "", agent=rkey)
        row["verdict"] = verdict or None
        warnings = list(warnings) + gw
        stub = next((w for w in gw if "(a stub, not the report)" in w), None)
        if stub:  # SubagentStop prints nothing: the next prompt hook (the task notification) or the refused question says it
            st["gate_note"] = f"background {row.get('side') or kind} {str(row.get('agent_id') or '')[:8]}: {stub}"
    row["completed_ts"] = int(time.time())
    if text and not had_verdict:
        loop_count_verdict(st, row)  # a background Verify or reviewer FAIL is one more round of that check (a re-close counts nothing twice)
        tk = takeover_count(st, row, cwd)
        if tk:  # Fable takes the fix over: the warning says so
            warnings = takeover_warnings(warnings, row.get("topic"), tk)
    if note:
        warnings = list(warnings) + [note]
    row["warnings"] = warnings or None


LIST_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s|^\s*`?[\w./\\-]+\.\w+:\d+")  # a bullet, a numbered step, or a `path:line — fact` line
OVERFLOW_LINE = re.compile(r"^\s*\+\d+ more:")


def write_rows(path, rows):
    if state_busy(Path(path).stem):
        return  # a ledger rewrite of a session whose state lock stayed busy: skipped, never written unlocked
    try:
        atomic_write(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    except Exception:
        pass


def last_assistant_text(path):
    text, _ = last_assistant_reply(path)
    return text


def entry_ts(r):
    """Epoch seconds of a transcript entry's ISO `timestamp`, or None when it has none (older or synthetic transcripts)."""
    t = r.get("timestamp") if isinstance(r, dict) else None
    if not isinstance(t, str) or not t:
        return None
    try:
        from datetime import datetime
        return datetime.fromisoformat(t.strip().replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def assistant_replies(path, limit=1_000_000, since=0):
    """(text, handed_back) of each assistant message of a transcript, newest first. handed_back is True for a SubagentHandback
    call — the background-agent equivalent of a final reply. `limit` = bytes read from the end of the file. `since` (epoch seconds):
    messages stamped before it are not read (a resumed agent's reply from before its reopened_ts is its old one), nor unstamped ones (no
    stamp proves it new)."""
    for line in reversed(transcript_tail(path, limit)):
        if '"assistant"' not in line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") != "assistant":
            continue
        ts = entry_ts(r) if since else None
        if since and ts is None:
            continue  # unstamped: cannot be shown newer than `since`, so read as old
        if ts is not None and ts < since:
            return  # newest first: every message after this one is older still
        parts = (r.get("message") or {}).get("content") or []
        for p in parts:  # a background agent hands its report back through a tool call, not a text block
            if isinstance(p, dict) and p.get("type") == "tool_use" and "handback" in (p.get("name") or "").lower():
                msg = (p.get("input") or {}).get("message") or (p.get("input") or {}).get("report") or ""
                if msg:
                    yield str(msg).strip(), True
                    break
        else:
            text = "\n".join(p.get("text") or "" for p in parts if isinstance(p, dict) and p.get("type") == "text").strip()
            if text:
                yield text, False


REPLY_WINDOW = 2  # newest assistant messages searched for the report: a stub written after it is skipped, an older task's report is not taken


def last_assistant_reply(path, limit=1_000_000, since=0):
    """(text, handed_back) of the agent's report: the newest of the last REPLY_WINDOW assistant messages with a STATUS/VERDICT/
    EXPLAIN header (a short stub written after the real report must not win), else the newest message. handed_back is the
    newest message's flag — a headerless hand-back after a headed report is still a hand-back."""
    first = None
    for text, handed_back in itertools.islice(assistant_replies(path, limit, since), REPLY_WINDOW):
        first = first or (text, handed_back)
        if has_header(text):
            return text, first[1]
    return first or ("", False)


def get_reply(st, sid, agent_id, hint, since=0):
    """(text, how) — the text to grade for a subagent's reply. `hint` (the tool result / last_assistant_message) when it has
    a header; else the newest of the last REPLY_WINDOW assistant texts of the agent's own transcript that has one ("transcript"); else the hint as
    it is ("stub"); else ("", "no_reply"). The transcript is read only when the hint has no header; `since` skips its replies from before
    that time (a resumed agent's old report, see assistant_replies)."""
    hint = hint or ""
    if has_header(hint):
        return hint, "hint"
    tp = agent_transcript(st, sid, agent_id) if agent_id else None
    if tp and tp.exists():
        for text, _ in itertools.islice(assistant_replies(tp, since=since), REPLY_WINDOW):
            if has_header(text):
                return text, "transcript"
    if hint.strip():
        return hint, "stub"
    return "", "no_reply"


RESUME_WAIT = 60  # seconds a row kept pending for a queued message (stop(), await_resume) waits for the agent to be resumed
STALE_AFTER = 90  # seconds without a transcript write AND a finished last turn (turn_finished): the background agent has finished. A thinking agent writes nothing for minutes
END_REASONS = ("end_turn", "stop_sequence", "max_tokens")  # stop_reason values of an assistant message that ends the agent's turn (tool_use does not)
LOST_MIN = 30  # minutes a pending row may have no agent id or no transcript before it is closed as lost


def turn_finished(path):
    """True when the agent transcript's last user/assistant entry is an assistant message that ended its turn: no tool_use part and
    a non-empty text part and stop_reason in END_REASONS (absent or null counts too: an older shape, and a real transcript ended so). A tool_use, a tool_result
    or a thinking-only entry (even with stop_reason "end_turn": real transcripts write one just before the final text entry) means
    the agent is mid-work; attachment/system/progress entries are skipped."""
    for line in reversed(transcript_tail(path, 200_000)):
        if '"user"' not in line and '"assistant"' not in line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") not in ("user", "assistant"):
            continue
        if r["type"] != "assistant":
            return False
        msg = r.get("message") or {}
        if not isinstance(msg, dict):
            return False
        parts = [p for p in (msg.get("content") or []) if isinstance(p, dict)]
        if any(p.get("type") == "tool_use" for p in parts):
            return False
        if not any(p.get("type") == "text" and (p.get("text") or "").strip() for p in parts):
            return False
        return msg.get("stop_reason") in END_REASONS + (None,)  # absent or null (seen in real transcripts) with a final text part: finished
    return False


def close_stale_pending(st, sid, cwd):
    """Fallback for a SubagentStop that never reached the hook: a pending row whose transcript stopped growing STALE_AFTER
    seconds ago AND whose last turn is finished (turn_finished) is closed from that transcript's report (get_reply), closed_by="stale";
    an unfinished turn (the agent is still thinking) stays pending until LOST_MIN minutes of silence, then closes the same way with a
    note. A hand-back closes at once. A row kept pending for a queued message (await_resume) that no resume followed in RESUME_WAIT seconds closes too. An agent waiting on its own background work (background_open) is not idle; a reopened row reads only
    the hand-back / report written after its reopened_ts. A row with no agent id or no transcript for LOST_MIN minutes is closed as lost (no
    escalation). stop() re-grades a stale/lost row when the real report arrives. Caller holds the state lock."""
    path = ledger_path(sid)
    try:
        rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    except Exception:
        return 0
    closed = 0
    for row in rows:
        if row.get("status") != "pending":
            continue
        tp = agent_transcript(st, sid, row.get("agent_id")) if row.get("agent_id") else None
        if not tp or not tp.exists():
            if row.get("ts") and time.time() - max(row["ts"], row.get("reopened_ts") or 0) > LOST_MIN * 60:  # a reopened row restarts this clock too
                close_row(row, "", st, sid, cwd, how="lost")
                closed += 1
            continue
        try:
            mtime = tp.stat().st_mtime
            age = time.time() - max(mtime, row.get("reopened_ts") or 0)  # a row re-opened by a message to the agent restarts the clock
        except Exception:
            continue
        aw = row.get("await_resume") or 0
        if aw and time.time() - aw > RESUME_WAIT and mtime <= aw + 5 and (mtime <= aw or turn_finished(tp)):  # its last lines may land just after its SubagentStop; a resume opens with a user line
            text, _ = last_assistant_reply(tp)
            how = "hint"
            if not has_header(text):
                text, how = get_reply(st, sid, row.get("agent_id"), text)
            for k in ("await_resume", "reopened_ts"):
                row.pop(k, None)  # it was never resumed: the reply it ended on is its report
            row["resumed"] = max(0, (row.get("resumed") or 0) - 1)
            close_row(row, text, st, sid, cwd, how=how, note="closed from its transcript (a message was queued, no resume came)")
            row["closed_by"] = "stale"  # a late resume may still report: stop() re-grades this row
            closed += 1
            continue
        since = row.get("reopened_ts") or 0  # a resumed agent: its hand-back and report from before the reopen are the old ones, never this run's
        quiet = age >= STALE_AFTER
        idle = quiet and (mtime > since) and turn_finished(tp)  # a reopened row: the finished turn must be written after the reopen, else it is the old one
        if idle and background_open(tp):
            idle = False  # it ended its turn to wait on its own background command: not finished (only LOST_MIN of silence closes it below)
        timeout = quiet and not idle and age > LOST_MIN * 60  # still mid-turn after LOST_MIN minutes of silence: dead
        text, handed_back = last_assistant_reply(tp, 1_000_000 if idle or timeout else 64_000, since)  # a live agent: only the end of the file, for a hand-back
        if not handed_back and not idle and not timeout:
            continue
        if has_header(text):
            how = "hint"  # the transcript was just read: this is the report
        else:
            text, how = get_reply(st, sid, row.get("agent_id"), text, since)
        note = "closed from its transcript (handed back; no SubagentStop)" if handed_back else f"closed from its transcript (idle {int(age / 60)}min, turn unfinished)" if timeout else f"closed from its transcript (no SubagentStop; idle {int(age)}s)"
        close_row(row, text, st, sid, cwd, how=how, note=note)
        if timeout and not handed_back and not row.get("status"):
            row["status"], row["confidence"] = "blocked", "low"  # unfinished turn, no graded status: say so rather than leave it empty
        if not handed_back:
            row["closed_by"] = "stale"  # the real SubagentStop report may still come: stop() re-grades this row
        closed += 1
    if closed:
        write_rows(path, rows)
    return closed


def reply_has_header(text):
    return bool(re.search(r"^\s*STATUS:\s*(done|partial|blocked)", text, re.M)) and bool(re.search(r"^\s*CONFIDENCE:\s*(high|medium|low)", text, re.M))


BG_STARTED = re.compile(r"^(?:Command running in background with ID: |Command .{0,120}?moved to the background \(ID: )([\w-]+)")  # a Bash tool result
BG_AGENT = re.compile(r"^Async agent launched successfully\.[\s\S]*?\bagentId: ([\w-]+)")  # an Agent tool result (run_in_background)
BG_KILLS = ("KillShell", "KillBash", "TaskStop")  # tools that end a background task (their input names its id)


def background_open(path, since=0, agents=True):
    """The ids of the background work an agent's transcript shows started — a Bash run in (or moved to) the background, an async Agent —
    with no `<task-notification>` for it yet and no KillShell / TaskStop of it. Only tool results and notifications count (text that
    quotes them does not). `since` (epoch seconds): work started before it is not counted (a dev server of an earlier task); `agents=False`:
    background Bash only (the main session's agents are in the ledger). [] on a read error."""
    started, done = [], set()
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not any(k in line for k in ("background", "Async agent", "task-notification") + BG_KILLS):
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("type") == "attachment":
                    p = (r.get("attachment") or {}).get("prompt")
                    if isinstance(p, str) and "<task-notification>" in p:
                        done.update(re.findall(r"<task-id>([\w-]+)</task-id>", p))
                    continue
                ts = entry_ts(r) if since else None
                old = ts is not None and ts < since  # started before `since`: not counted (its notification or kill is still read)
                tur = r.get("toolUseResult")
                if isinstance(tur, dict) and tur.get("backgroundTaskId") and not old:
                    started.append(str(tur["backgroundTaskId"]))
                msg = r.get("message")
                c = msg.get("content") if isinstance(msg, dict) else None
                for p in ([{"type": "text", "text": c}] if isinstance(c, str) else [p for p in (c or []) if isinstance(p, dict)]):
                    if r.get("type") == "user" and p.get("type") == "text" and "<task-notification>" in (p.get("text") or ""):
                        done.update(re.findall(r"<task-id>([\w-]+)</task-id>", p["text"]))
                    elif r.get("type") == "user" and p.get("type") == "tool_result":
                        tc = p.get("content")
                        tx = (tc if isinstance(tc, str) else "\n".join(b.get("text") or "" for b in (tc or []) if isinstance(b, dict))).lstrip()
                        m = BG_STARTED.match(tx) or (BG_AGENT.match(tx) if agents else None)
                        if m and not old:
                            started.append(m.group(1))
                    elif r.get("type") == "assistant" and p.get("type") == "tool_use" and p.get("name") in BG_KILLS:
                        done.update(str(v) for k, v in (p.get("input") or {}).items() if k in ("shell_id", "task_id", "bash_id", "id") and v)
    except Exception:
        return []
    return [t for t in dict.fromkeys(started) if t not in done]


def header_gate(data):
    """SubagentStop: an abofles agent whose last reply has no STATUS / CONFIDENCE header is sent back once for it, so escalation can read the reply. Never twice,
    never on a reply the API cut, never for another plugin's agent. True when it refused the stop — or, printing nothing, when the agent stopped while its own
    background work still runs (background_open): an interim stop ("Waiting for the completion notification."), not its report — stop() leaves the row
    pending and the next stop is graded as usual."""
    text = (data.get("last_assistant_message") or "").strip()
    if data.get("stop_hook_active") or not str(data.get("agent_type") or "").split(":")[-1].startswith("abofles-") or not text or text.startswith("API Error") or reply_has_header(text):
        return False
    tp = data.get("agent_transcript_path")
    if not tp and data.get("agent_id") and data.get("session_id"):
        try:
            tp = agent_transcript(load_state(data["session_id"]), data["session_id"], data["agent_id"])
        except Exception:
            tp = None
    if tp and background_open(tp):
        return True
    print(json.dumps({"decision": "block", "reason": "abofles: your reply has no header. Print the same report again with `STATUS: done|partial|blocked` and `CONFIDENCE: high|medium|low` as its first two lines. Run no more tools."}))
    return True


AGENT_TRANSCRIPTS_KEEP = 200  # transcript paths kept in a session's state for agents whose ledger row is closed (the newest); a pending row's path always stays


def agent_transcripts_prune(paths, rows):
    """{agent_id: transcript path} with only the newest AGENT_TRANSCRIPTS_KEEP of the agents that have no pending ledger row: the state never grows without bound."""
    pending = {r.get("agent_id") for r in rows or [] if isinstance(r, dict) and r.get("status") == "pending"}
    closed = [k for k in paths if k not in pending]
    drop = set(closed[:-AGENT_TRANSCRIPTS_KEEP]) if len(closed) > AGENT_TRANSCRIPTS_KEEP else set()
    return {k: v for k, v in paths.items() if k not in drop}


def stop(data):
    """SubagentStop: fill the `pending` entry written at async launch. Sync agents have no pending entry (PostToolUse logs them).
    With none pending it re-grades the agent's newest row closed as lost or by the stale fallback (closed_by="stale") from the real report."""
    agent_id = data.get("agent_id")
    hint = data.get("last_assistant_message") or ""
    if not agent_id or header_gate(data):
        return
    sid = data.get("session_id", "")
    path = ledger_path(sid)
    with state_lock(sid):  # read-update-write of the ledger and the state, serialised against post() and other stops
        try:
            rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
        except Exception:
            return
        idx = next((i for i, r in enumerate(rows) if r.get("agent_id") == agent_id and r.get("status") == "pending"), None)
        if idx is None:  # closed as lost / by the stale fallback and the real report arrives late: grade it (newest such row)
            idx = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].get("agent_id") == agent_id and (rows[i].get("how") == "lost" or rows[i].get("closed_by") == "stale")), None)
        if idx is None:
            return
        rows[idx].pop("closed_by", None)  # re-graded from the real reply below
        st = load_state(sid)
        cwd = project_root(data, st)
        if data.get("agent_transcript_path"):
            st["agent_transcripts"] = agent_transcripts_prune({**(st.get("agent_transcripts") or {}), agent_id: data["agent_transcript_path"]}, rows)
        text, how = get_reply(st, sid, agent_id, hint, rows[idx].get("reopened_ts") or 0)  # the last message can be a stub written after the real report (a resumed agent's old one is skipped)
        tp = agent_transcript(st, sid, agent_id)
        if how == "no_reply" and rows[idx].get("status") == "pending" and tp and tp.exists():
            # SubagentStop can fire before the hand-back line reaches the agent's transcript: keep the row pending, and
            # close_stale_pending() closes it from the transcript once the hand-back lands (or as lost after LOST_MIN)
            save_state(sid, st)
            return
        if rows[idx].get("status") == "pending" and tp and tp.exists() and background_open(tp, since=max(rows[idx].get("reopened_ts") or 0, int(time.time()) - LOST_MIN * 60)):
            # a headed interim stop while the agent's own background work still runs (its notification starts another turn): not its report.
            # The row stays pending; the next SubagentStop grades it, or close_stale_pending after LOST_MIN of silence (work older than LOST_MIN,
            # a dev server left running, holds nothing)
            save_state(sid, st)
            return
        queued = rows[idx].pop("queued_ts", None)
        if queued and rows[idx].get("status") == "pending" and tp and tp.exists() and not message_delivered(tp, queued):
            # a message queued for the agent did not reach it before it ended: it is resumed with it now and reports again. The row stays pending
            # this once; close_stale_pending closes it from this reply when no resume comes. A message that reached it in mid-turn holds nothing
            now = time.time()
            rows[idx].update(reopened_ts=int(now), await_resume=now, resumed=(rows[idx].get("resumed") or 0) + 1)
            handed_forget(st, agent_id)
            write_rows(path, rows)
            save_state(sid, st)
            return
        if rows[idx].pop("await_resume", None):
            handed_forget(st, agent_id)  # the hand-back seen was the one before the resume
        close_row(rows[idx], text, st, sid, cwd, how=how)
        write_rows(path, rows)
        refresh_pane(cwd, st, sid, rows)  # the closed row is in the ledger now: the pane's live list and totals follow
        save_state(sid, st)
    # Never print anything here: SubagentStop output goes to the *subagent*, which then takes
    # another turn and its "Understood…" reply replaces the real result. Warnings stay in the
    # ledger (`warnings`) and are shown by /abofles:bill.


RUN_ERROR = None  # set by main() when a hook failed inside (the failure is swallowed): run.py reads it


def main():
    """Dispatch on argv[1]. `hooks/run.py` imports this module and calls it, so Python caches the bytecode
    in `__pycache__` (a script run directly is recompiled on every call: ~13 ms of a ~38 ms hook)."""
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = read_input() if mode != "tokens" else {}
        if mode == "pre":
            pre(data)
        elif mode == "post":
            post(data)
        elif mode == "session_pre":
            session_pre(data)
        elif mode == "session_post":
            session_post(data)
        elif mode == "stop":
            stop(data)
            try:
                close_touch(data)  # a subagent that ended may have changed the work: a stored close check whose fingerprint moved is stale
            except Exception:
                pass
        elif mode == "release":
            release(data)
        elif mode == "guard":
            guard(data)
        elif mode == "start":
            start(data)
        elif mode == "notice":
            notice(data)
        elif mode == "receipt":
            receipt(data)
        elif mode == "prompt":
            prompt(data)
        elif mode == "decision":
            decision(data)
        elif mode == "qgate":
            qgate(data)
        elif mode == "sendmsg":
            sendmsg(data)
        elif mode == "edit":
            edit(data)
        elif mode == "post_bash":
            post_bash(data)
        elif mode == "plan":
            plan(data)
        elif mode == "precompact":
            precompact(data)
        elif mode == "postcompact":
            postcompact(data)
        elif mode == "tokens":
            p = newest_transcript()
            t = context_tokens(str(p)) if p else None
            e = newest_state().get("effort")
            print((f"context: {t:,} tokens ({t // 1000}K) · transcript {p.name}" if t is not None else "context: unknown (no transcript found)")
                  + (f" · session effort {e}" if e else ""))
    except SystemExit:
        raise
    except Exception as e:  # trust model: the hooks steer a cooperative model, they are no sandbox — a hook crash fails open so it never locks the user out
        global RUN_ERROR
        RUN_ERROR = f"{mode}: {type(e).__name__}: {e}"  # hooks/run.py names it on stderr
    sys.exit(0)


if __name__ == "__main__":
    main()
