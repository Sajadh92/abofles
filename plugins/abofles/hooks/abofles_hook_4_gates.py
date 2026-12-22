# ── Agent gate: how many agents a task may start, asked once, then enforced ───────────────────────────
AGENT_BUDGETS = {"orchestrator": (2, 3, 7, 12), "worker": (1, 2, 5, 8)}  # per tier T1..T4 (T3/T4 hold the specialist reviewers)
GATE_MARK = "Abo Fles agent gate"
BUDGET_MARK = "Abo Fles agent budget"  # the words the budget deny tells the model to put in its "raise the budget?" question
BUDGET_WORDS = {"abo", "fles", "agent", "agents", "budget", "raise", "raised", "increase", "more", "spawn", "spawns", "limit", "set", "allow", "keep",
                "stop", "finish", "continue", "main", "session", "task", "this", "here", "now", "yes", "current", "recommended", "myself", "done",
                "okay", "cancel", "skip", "instead", "hit", "reached", "used", "ran", "run", "running", "already", "left", "need", "needed", "want",
                "extra", "add", "another", "cap", "give", "let", "higher", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "it", "to", "by",
                "ارفع", "رفع", "زيادة", "الميزانية", "ميزانية", "الوكلاء", "وكلاء", "وكيل", "أكمل", "اكمل", "الجلسة", "الرئيسية", "نعم", "توقف"}  # all a budget question needs
BUDGET_Q_MAX = 120  # characters of a budget question's text after its mark


def budget_question(questions):
    """True for the one "raise the agent budget?" question: a single question carrying BUDGET_MARK whose text (after the mark, short) and
    option labels hold only budget words and numbers — never a budget question that carries any other ask."""
    if len(questions or []) != 1:
        return False
    q = questions[0] or {}
    t = q.get("question") or ""
    if BUDGET_MARK.lower() not in t.lower():
        return False
    rest = re.sub(re.escape(BUDGET_MARK), " ", t, flags=re.I)
    opts = [o if isinstance(o, dict) else {"label": str(o or "")} for o in q.get("options") or []]
    parts = [rest, str(q.get("header") or "")] + [str(o.get("label") or "") for o in opts] + [str(o.get("description") or "") for o in opts]  # the header and descriptions are shown too
    return len(rest.strip()) <= BUDGET_Q_MAX and all(not ({w for w in words_of(x) if not w.isdigit()} - BUDGET_WORDS) for x in parts)


GATE_LABELS = ("auto", "this task", "main session only", "max", "switch main")  # the agent gate's option labels (SKILL.md Step 0)


def is_gate_question(questions):
    """The agent gate question itself: one question carrying GATE_MARK, its options the gate's own, and no second ask in it (one `?`
    at most in its text, none in a header or option) — never the gate mark carrying another question."""
    if len(questions or []) != 1:
        return False
    q = questions[0] or {}
    t = str(q.get("question") or "")
    opts = [o if isinstance(o, dict) else {"label": str(o or "")} for o in q.get("options") or []]
    if GATE_MARK.lower() not in t.lower() or not opts or len(re.findall(r"[?؟]", t)) > 1:
        return False
    if any(not str(o.get("label") or "").strip().lower().startswith(GATE_LABELS) for o in opts):
        return False
    return not any(re.search(r"[?؟]", x) for x in [str(q.get("header") or "")] + [f"{o.get('label') or ''} {o.get('description') or ''}" for o in opts])


FWF_MARK = "Abo Fles Fable workflow"  # the words the Fable workflow offer carries (FWF_OFFER_NOTE)
FWF_LABELS = ("Fable workflow", "Everything on Fable", "Fable only where I asked")  # its options, in this order; the answer -> fable_wf state on / all / no
FWF_STATES = ("on", "all", "no")


def is_fwf_question(questions):
    """The Fable workflow offer itself: one question carrying FWF_MARK, its options only FWF_LABELS, no second ask in it (one `?` at most in its
    text, none in a header or option) — never the mark carrying another question."""
    if len(questions or []) != 1:
        return False
    q = questions[0] or {}
    t = str(q.get("question") or "")
    opts = [o if isinstance(o, dict) else {"label": str(o or "")} for o in q.get("options") or []]
    if FWF_MARK.lower() not in t.lower() or not opts or len(re.findall(r"[?؟]", t)) > 1:
        return False
    labels = [l.lower() for l in FWF_LABELS]
    if any(str(o.get("label") or "").strip().lower().rstrip(".") not in labels for o in opts):
        return False
    return not any(re.search(r"[?؟]", x) for x in [str(q.get("header") or "")] + [f"{o.get('label') or ''} {o.get('description') or ''}" for o in opts])


def fwf_answer(answer):
    """The fable_wf state an answer to the offer records: on, all, or no (any other answer: the user did not take the workflow)."""
    a = str(answer or "").strip().lower()
    return next((v for l, v in zip(FWF_LABELS, FWF_STATES) if a.startswith(l.lower())), "no")


def mode_of(st):
    return "orchestrator" if (st.get("main_model") or "opus") in ("opus", "fable") else "worker"


def gate_setting(cwd):
    """`- Agents = ask | auto | N | off` (default ask)."""
    v = first_word(override_value(cwd, "Agents") or os.environ.get("ABOFLES_AGENTS")) or "ask"
    if v.isdigit():
        return "fixed", int(v)
    return (v if v in ("ask", "auto", "off") else "ask"), None


def parallel_cap(cwd):
    """`- Parallel = M` (background agents running at once, default 3; 0 = no cap)."""
    m = re.match(r"(\d+)", override_value(cwd, "Parallel") or "3")
    return int(m.group(1)) if m else 3


def tier_budget(cwd, st, tier):
    """Agents a task of this tier may start under `auto`: per-mode table, `- Agent budgets = a, b, c, d` override."""
    v = override_value(cwd, "Agent budgets")
    table = tuple(int(x) for x in re.findall(r"\d+", v or ""))[:4] if v else ()
    if len(table) != 4:
        table = AGENT_BUDGETS[mode_of(st)]
    return table[(tier or 2) - 1]


def task_budget(cwd, st, tier):
    """(budget or None for unlimited, source) for the current task."""
    setting, n = gate_setting(cwd)
    if setting == "off":
        return None, "Agents = off"
    if setting == "fixed":
        return n, f"Agents = {n}"
    gate = st.get("gate")
    if gate == "off":
        return None, "gate: off this session"
    if gate == "task" and st.get("task_budget") is not None:
        return st["task_budget"], "your answer for this task"
    if gate == "auto" or setting == "auto":
        t = max(tier or 2, st.get("task_tier_max") or 0)
        extra = (st.get("budget_raise") or {}).get("extra", 0)  # auto raises of this task
        return tier_budget(cwd, st, t) + extra, f"auto · {tier_name(t)} · {mode_of(st)}" + (f" · +{extra} raised" if extra else "")
    return None, "unset"


BUDGET_RAISES = 2  # auto raises per task


def budget_raise_mode(cwd):
    """`- Budget raise = auto | ask` (default auto): auto lets an over-budget agent raise an auto budget, ask denies it."""
    return select_override(cwd, "Budget raise")


def budget_raise_step(cwd, st, tier, budget, src, used):
    """Agents an auto raise adds for an agent that finds `used` of `budget` taken, or 0 when it must be denied: Budget raise = ask, a budget
    that is not auto (Agents = N, a "This task: N" answer), the second raise spent, or a step that would not make room. The step is half the
    task's tier budget (at least 2)."""
    if budget_raise_mode(cwd) != "auto" or not src.startswith("auto") or (st.get("budget_raise") or {}).get("n", 0) >= BUDGET_RAISES:
        return 0
    step = max(2, (tier_budget(cwd, st, max(tier or 2, st.get("task_tier_max") or 0)) + 1) // 2)
    return step if used < budget + step else 0


def budget_low(root, st):
    """True when the open task's agent budget has at most one agent left: the guide then says "ask me whether to raise it",
    so a gate or budget question asked now is the plugin's own and goes to the user with no Judge."""
    try:
        budget, _src = task_budget(root, st, st.get("task_tier_max") or None)
        return budget is not None and bool(work_spawns(st)) and budget - budget_used(st) <= 1
    except Exception:
        return False


def gate_needed(cwd, st):
    """True when the session must ask the gate question before this agent."""
    setting, _ = gate_setting(cwd)
    return setting == "ask" and not st.get("gate")


def gate_question(st):
    """The question the skill asks, in the shape the decision hook parses back."""
    m = mode_of(st)
    return (f"{GATE_MARK}: ask with AskUserQuestion, one question containing the words `{GATE_MARK}`, options in this order — "
            "1) `Auto (recommended)` — sized per task by topic, side, tier (Minor {0} · Normal {1} · Sensitive {2} · Critical {3} agents), no more questions this session; "
            "2) `This task: N agents` — N from your route plan, with units and $ estimate; "
            "3) `Main session only` — 0 agents this task" + (" (costly)" if m == "orchestrator" else "") + "; "
            "4) " + ("`Max: N agents · M parallel` for a Large task" if m == "orchestrator" else "`Switch main to Opus 5.6 and orchestrate` — tell the user in one line to pick Opus in the model picker and send \"go\"") +
            ". The user may type a number or `off` in Other. The hook records the answer.").format(*AGENT_BUDGETS[m])


def apply_gate_answer(st, answer):
    """Parse the gate answer into the state. Returns a short note."""
    a = (answer or "").strip()
    low = a.lower()
    st["task_parallel"] = None
    st["budget_base"] = work_spawns(st)  # a fresh answer starts a fresh count: a stuck budget is released by answering again
    st["budget_raise"] = {"extra": 0, "n": 0, "log": []}
    if low.startswith("auto"):
        st["gate"], st["task_budget"] = "auto", None
        return "agents: auto"
    if low.startswith(("off", "unlimited")) or "no limit" in low:
        st["gate"], st["task_budget"] = "off", None
        return "agents: off this session"
    if low.startswith("main"):
        st["gate"], st["task_budget"] = "task", 0
        return "agents: 0 this task"
    if low.startswith("switch"):
        st["gate"], st["task_budget"] = "task", 0
        return "agents: switch main to opus"
    m = re.search(r"(\d+)\s*agents?", low) or re.match(r"^\s*(\d+)\s*$", low)
    if m:
        st["gate"], st["task_budget"] = "task", int(m.group(1))
        pm = re.search(r"(\d+)\s*parallel", low)
        if pm:
            st["task_parallel"] = int(pm.group(1))
        return f"agents: {m.group(1)} this task"
    st["gate"], st["task_budget"] = "auto", None
    return "agents: auto (answer not understood)"


# ── Question gate: no AskUserQuestion before a Judge (and, on T3–T4, an Explainer) has seen it ───────────────────
QUESTION_ROUTE = {1: ("sonnet", "low", None, None), 2: ("sonnet", "medium", None, None), 3: ("sonnet", "medium", "opus", "medium"), 4: ("opus", "medium", "opus", "high")}


def questions_setting(cwd):
    return select_override(cwd, "Questions")


def question_language(cwd):
    """`- Language = Arabic` (the language owner questions are written in), or None."""
    v = override_value(cwd, "Language") or override_value(cwd, "Questions language")
    return v.strip() if v else None


def question_gate_text(st, lang=None):
    """The 2-line question-gate denial: what to do, and the Judge's start (routes, header, Language, cap). The VERDICT rules
    (ANSWERED / ASK / HANDOFF, the plain-text box, the 📖 explanation) live in references/question-gate.md and the after-Judge notes."""
    rows = " · ".join(f"{tier_name(t)} {label(j, je)}" + (f" → {label(e, ee)}" if e else " (judges and explains)") for t, (j, je, e, ee) in QUESTION_ROUTE.items())
    return ("Abo Fles (ابو فليس): question gate — a Judge sees this question first; follow its VERDICT (references/question-gate.md; a reworded re-ask needs no second judge).\n"
            f"Start `abofles:abofles-judge` ({rows}): first line `abofles: <Topic> / Judge · T<tier>`, then the question, options, context, files, the user's decisions, "
            f"`Language: {lang or '<the language the user writes in>'}`, last line `Line cap: 40`.")



ASK_PLAIN = ("question judged — AskUserQuestion now: question text = QUESTION, a blank line, WHY; add EXPLAIN only if it carries a fact the options lack, as plain lines "
             "(no table, `|`, `**`). Options = OPTIONS (label + `then:` as description), RECOMMEND first with `(Recommended)`; never restate them in the text.")
ASK_MD = (f"question judged — its EXPLAIN needs markdown (table / diagram / example). In ONE message: (1) `{EXPLAIN_MARK} **Explanation for the question below**` + the EXPLAIN as markdown; "
          f"(2) the AskUserQuestion call, text = QUESTION, a blank line, WHY, ending with `{EXPLAIN_MARK} the full table/diagram is printed above this question`. "
          "No tool call between the text and the question; never \"reply in chat\" instead of the box.")


EXPLAIN_KEYS = ("explain_md", "explain_text", "explain_offset", "explain_denied", "explain_wait", "explain_wait_ts", "explain_wait_told", "explain_prev")


def explain_cut(ex, limit=6000):
    """EXPLAIN text cut at the last blank line before `limit` chars (never mid-table); an open ``` fence the cut leaves is closed."""
    if len(ex) <= limit:
        return ex
    cut = ex[:limit]
    blanks = list(re.finditer(r"\n[ \t]*\n", cut))
    if blanks:
        cut = cut[: blanks[-1].start()]
    cut = cut.rstrip()
    if len(re.findall(r"^\s*```", cut, re.M)) % 2:
        cut += "\n```"
    return cut


def explain_arm(st, md, text="", offset=None):
    """The one place the explanation gate is armed (md: the question's EXPLAIN must be printed as markdown first, `text` is the
    block to hand back, `offset` the transcript size after which a print counts) or disarmed (md False). `explain_prev` stays."""
    st["explain_md"] = bool(md)
    st["explain_text"] = explain_cut(text) if md else ""
    st["explain_offset"] = offset if md or offset is not None else None


def explain_clear(st):
    """Forget the whole explanation state, the previous round's copy included (a task ends, a session starts)."""
    for k in EXPLAIN_KEYS:
        st.pop(k, None)


def explain_print_block(ex):
    return f"{EXPLAIN_MARK} **Explanation for the question below**\n\n{ex}"


def ask_md_text(ex):
    """ASK_MD with the Explainer's own block handed over to print word for word: a model told to "print the EXPLAIN"
    has announced the table in its thinking and then sent the question alone (DCMP, 2026-10-14)."""
    if not ex:
        return ASK_MD
    return (ASK_MD + " Print this block **verbatim, as reply text** (not in your thinking), then the AskUserQuestion call — "
            "if the block is missing, the question is refused once and handed back with the explanation in its text as plain lines:\n\n" + explain_print_block(ex))


def explain_printed(transcript_path, offset, tries=4, wait=0.15):
    """True when assistant text written after `offset` carries the explanation: the 📖 heading, a markdown table,
    a code fence or a box diagram. The text of the message holding the question can reach the transcript a moment after
    the hook starts (DRP 2026-11-05: printed in the same message, still refused), so a miss is read again a few times."""
    for i in range(max(1, tries)):
        for t in assistant_texts_after(transcript_path, offset):
            if EXPLAIN_MARK in t or re.search(r"^\s*\|.*\|\s*$", t, re.M) or "```" in t or re.search(r"[┌┐└┘│─├┤]", t):
                return True
        if i + 1 < tries:
            time.sleep(wait)
    return False


EXPLAIN_ABOVE_RE = re.compile(r"[ \t]*" + EXPLAIN_MARK + r"[^\n]*\b(printed|table|diagram)\b[^\n]*", re.M)  # the `📖 the full table/diagram is printed above this question` line
EXPLAIN_REFUSED = ("abofles: the question's explanation was not printed above it. Ask again now with AskUserQuestion: same headers and options, the question text "
                   "exactly as below (the explanation is in it as plain lines), no new Judge. Refused once only: the next ask goes through.")


def explain_flat(ex, limit=2500):
    """The explanation as plain lines for the question box: table rows become `a · b · c` (separator rows dropped), fences,
    bold and inline code marks go, the 📖 heading goes. The box renders no markdown, so this is what stays readable."""
    out = []
    for line in (ex or "").splitlines():
        t = line.strip()
        if not t or t.startswith("```") or (EXPLAIN_MARK in t and "Explanation for the question" in t):
            continue
        if set(t) <= set("|:- ") and "-" in t:
            continue  # a table separator row
        if t.startswith("|") or t.endswith("|"):
            t = " · ".join(c.strip() for c in t.strip("|").split("|") if c.strip())
        t = re.sub(r"\*\*|`", "", t)
        out.append(t)
    return explain_cut("\n".join(out), limit)


def explain_carried(qitems, ex):
    """True when the question texts already say what the explanation says (most of its words): nothing is missing from the box."""
    want = words_of(explain_flat(ex))
    return bool(want) and len(want & words_of(" ".join(q["question"] for q in qitems))) >= 0.8 * len(want)


def explain_refusal(old, new):
    """EXPLAIN_REFUSED and the exact text of every question that must change (`old`: as asked, `new`: explain_inline's)."""
    out = [EXPLAIN_REFUSED]
    for i, (a, b) in enumerate(zip(old, new)):
        if a["question"] != b["question"]:
            out.append((f"Question {i + 1} text:\n" if len(new) > 1 else "Question text:\n") + b["question"])
    return "\n\n".join(out)


def explain_inline(qitems, ex):
    """The questions (question_items) with the explanation inside the first one's text and the `📖 … printed above` line
    removed from every one: the text the model is told to ask when it printed no block above."""
    qs = [dict(q) for q in qitems]
    for i, q in enumerate(qs):
        t = EXPLAIN_ABOVE_RE.sub("", q.get("question") or "").rstrip()
        if i == 0 and ex:
            t += f"\n\n{EXPLAIN_MARK} Explanation:\n{explain_flat(ex)}"
        q["question"] = t
    return qs


REASK_WINDOW = 900  # seconds after an allowed question in which the same round may be asked again (reworded, translated) with no judge
GUIDE_WINDOW = 4 * 3600  # seconds back the guide looks for open FAIL/escalation rows when no task start is known
BUDGET_ASK_WINDOW = 600  # seconds after an agent-budget deny in which one AskUserQuestion (raise the budget?) needs no Judge
GATE_UNLOCK_MAX = 4  # unlocks one Judge / Explainer reply can give (one per judged question, never more) — 4 = the most one AskUserQuestion box holds
GATE_WAIT = 900  # seconds after a SendMessage to a gate agent during which the Stop hook does not demand the question (its reply is still coming)
GATE_TYPES = {"abofles:abofles-judge": "judge", "abofles-judge": "judge", "abofles:abofles-explainer": "explain", "abofles-explainer": "explain"}


def is_gate_agent(stype, prompt=""):
    """"judge" / "explain" for a question-gate agent, else None: the exact abofles Judge/Explainer types, or any other
    agent type whose prompt header says `/ Judge` or `/ Explain`. A project agent merely named `decision-judge` is not one."""
    k = GATE_TYPES.get((stype or "").strip())
    if k:
        return k
    return {"Judge": "judge", "Explain": "explain"}.get(parse_header(prompt or "")[1] or "")


def gate_claim(stype, prompt, st):
    """is_gate_agent for a new agent of this session: the abofles Judge and Explainer types always; a `/ Judge` or `/ Explain` header on any other
    type only while the question gate holds a question of this task (qgate refused it, no ask has spent the unlock yet). Else that agent is work like
    any other and counts for the budget: a header alone frees no agent from it."""
    k = is_gate_agent(stype, prompt)
    if not k or GATE_TYPES.get((stype or "").strip()):
        return k
    waiting = st.get("denied_ts") or 0
    return k if waiting and waiting >= (st.get("task_started") or 0) else None


MEMO_AGENT_TYPES = ("abofles:abofles-memo", "abofles-memo")  # the memo agent: exempt like the gate agents (no budget, no agent gate, no receipt, no main line)


def is_memo_agent(stype):
    return (stype or "").strip() in MEMO_AGENT_TYPES


CLOSE_AGENT_EFFORTS = ("low", "medium")  # the close agent's effort: Sonnet at medium or below (it reads and judges, it writes nothing)
CLOSE_AGENT_TYPES = ("abofles:abofles-close", "abofles-close")  # the close agent: read-only, returns lines; exempt like the memo agent (no budget, no receipt, no gate rows, no loop counts)


def is_close_agent(stype):
    return (stype or "").strip() in CLOSE_AGENT_TYPES


def row_gate(r):
    """is_gate_agent for a ledger row (post() stores `gate` on it; older rows fall back to the agent type)."""
    return r.get("gate") or is_gate_agent(r.get("agent") or "", "")


def row_kind(r):
    """The side of a ledger row as post() graded it: a gate agent's judge/explainer, else the side word stored on the row, else the type's."""
    g = {"judge": "judge", "explain": "explainer"}.get(row_gate(r))
    if g:
        return g
    k = next((k for k, w in SIDE_WORD.items() if w == r.get("side")), "")
    return "" if k in ("judge", "explainer") else k or side_of(r.get("agent") or "")[0]


def unlock_live(st, rows, now=None):
    """True when the session's unlock (judge_ok) still stands: it was made in the open task and either a gate agent
    is still running (its reply is coming), or it came from a reply already in hand (post/close_row), or it is a SendMessage
    unlock younger than GATE_WAIT (only that one waits for a reply that may never come)."""
    if st.get("judge_ok", 0) <= 0:
        return False
    ts = st.get("judge_ok_ts", 0) or 0
    if ts < st.get("task_started", 0):
        return False
    if any(r.get("status") == "pending" and row_gate(r) for r in rows):
        return True
    if ts > (st.get("gate_wait_ts", 0) or 0):
        return True  # a post()/close_row() unlock (a reply the model has in hand): it stays until asked or until the task ends
    return (now if now is not None else time.time()) - ts < GATE_WAIT  # a SendMessage unlock whose reply never came expires


LOOP_GUARD = 3  # rounds with no word from the user before the hook stops a loop (`- Loop guard = N | off`)
CHECK_WORDS = ("Verify", "Approve") + tuple(REVIEW_SIDES.values())  # the sides whose FAIL sends the work back for another round (Approve: the Fable workflow's)


def count_or_off(cwd, key, default):
    """A `- Key = N | off` override as a number: 0 for off / none / 0 (also `00`), the default for anything that is not a whole number."""
    w = first_word(override_value(cwd, key))
    if w in OFF_WORDS:
        return 0
    return int(w) if re.fullmatch(r"[0-9]+", w) else default


def loop_limit(cwd):
    """`- Loop guard = N | off` (default 3): the Nth FAIL of one check (Verify or a reviewer) on one topic, or the Nth Judge or
    Explainer, with no word from the user since, stops the loop. 0 / off / none = never."""
    return count_or_off(cwd, "Loop guard", LOOP_GUARD)


FABLE_TAKEOVER = 2  # Approve FAILs on one topic before Fable does the fix itself (`- Fable takeover = N | off`)


def takeover_limit(cwd):
    """`- Fable takeover = N | off` (default 2): in the Fable workflow, after the Nth Approve FAIL on one topic the Work on it runs on Fable.
    0 / off / none = never."""
    return count_or_off(cwd, "Fable takeover", FABLE_TAKEOVER)


def take_entry(st, topic):
    """(key, entry) of a topic in st fable_take, case and spacing ignored (`billing cap` is `Billing Cap`); (topic, None) when it has none or a broken one."""
    take = st.get("fable_take") if isinstance(st.get("fable_take"), dict) else {}
    key = next((k for k in take if topic_norm(k) == topic_norm(topic)), topic)
    e = take.get(key)
    ok = isinstance(e, dict) and all(isinstance(e.get(k), (int, float)) and not isinstance(e.get(k), bool) and math.isfinite(e[k]) for k in ("n", "ts"))
    return key, e if ok else None


def new_round(row, started, last):
    """True when a check's agent began after the last counted FAIL's reply (`last`, None = none yet): agents that ran side by side are one round.
    `started`: when it began, else the row's reopened_ts (a resumed agent) or ts. A `last` that is no time, or lies ahead (the clock went back), is none."""
    if not isinstance(last, (int, float)) or not last <= time.time() + 1:
        return True
    start = started or row.get("reopened_ts") or row.get("ts")
    return (start if isinstance(start, (int, float)) else 0) > last


def takeover_n(st, cwd, topic):
    """The topic's counted Approve FAILs once they reach the limit while the Fable workflow runs (Fable does the fix now), else 0. Any error: 0."""
    try:
        lim = takeover_limit(cwd)
        n = int((take_entry(st, topic)[1] or {}).get("n") or 0) if topic else 0
        return n if lim and n >= lim and fable_wf_on(st, cwd) else 0
    except Exception:
        return 0


def takeover_count(st, row, cwd, started=None):
    """An Approve reply of the Fable workflow: a FAIL adds one to st fable_take[topic] ({n, ts of the last counted FAIL's reply}), a PASS drops the topic.
    FAILs of one round count once: an agent that started (`started`, else the row's reopened_ts or ts) before the last counted FAIL adds nothing. A prompt
    of the user's does not reset it (the loop guard's count does); a PASS or the task's end does. Returns takeover_n. Caller holds the state lock."""
    try:
        topic = row.get("topic")
        if row.get("side") != "Approve" or row.get("memo") or row.get("skip") or row.get("close") or not topic or not takeover_limit(cwd) or not fable_wf_on(st, cwd):
            return 0
        v = str(row.get("verdict") or "").strip().upper()
        key, old = take_entry(st, topic)
        if v.startswith("PASS"):
            if isinstance(st.get("fable_take"), dict):
                st["fable_take"].pop(key, None)
        elif v.startswith("FAIL") and new_round(row, started, old["ts"] if old else None):
            if not isinstance(st.get("fable_take"), dict):
                st["fable_take"] = {}  # a broken store starts over
            st["fable_take"][key] = {"n": (old["n"] if old else 0) + 1, "ts": time.time()}
        return takeover_n(st, cwd, topic)
    except Exception:
        return 0


def takeover_fail_text(topic, n):
    return f"VERDICT: FAIL — Fable takeover on {topic} (Approve FAILed {n}×): fix with a Work agent on fable, it runs the tests, then a fresh Approve. Do not accept the work"


def takeover_message_text(row):
    return (f"abofles: Fable workflow — takeover on {row.get('topic')}: Work runs {label('fable')} now; the agent you messaged runs {row_label(row)}. "
            "Advice only: for the fix, start a new Work agent on fable at the cell's effort.")


def takeover_warnings(warnings, topic, n):
    """The reply's warnings with the takeover's text in place of the general `VERDICT: FAIL —` one."""
    return [takeover_fail_text(topic, n) if str(w).startswith("VERDICT: FAIL —") else w for w in warnings]


def loop_reset(st):
    """The user was reached (a prompt of theirs, or a question box shown to them): every loop count starts over."""
    st.pop("loop", None)
    st.pop("loop_stop", None)


def loop_count_verdict(st, row, started=None):
    """A Verify or reviewer reply on a topic: FAIL counts one more round of that check, PASS ends its loop. Approve agents that ran side by side
    are one round (new_round), as the Fable takeover counts them, so its fix always gets its turn first. Caller holds the state lock."""
    side = row.get("side") or ""
    if side not in CHECK_WORDS or row.get("memo") or row.get("skip") or row.get("close"):
        return
    v = str(row.get("verdict") or "").strip().upper()
    fails = st.setdefault("loop", {}).setdefault("fails", {})
    key = f"{side} on {row.get('topic') or 'its topic'}"
    key = next((k for k in fails if topic_norm(k) == topic_norm(key)), key)  # one topic in any case and spacing
    if v.startswith("FAIL"):
        if side == "Approve":
            if not isinstance(st["loop"].get("at"), dict):
                st["loop"]["at"] = {}
            at = st["loop"]["at"]
            if not new_round(row, started, at.get(key)):
                return
            at[key] = time.time()
        fails[key] = fails.get(key, 0) + 1
    elif v.startswith("PASS"):
        fails.pop(key, None)


def loop_tripped(st, lim, kind, gate):
    """Why the next agent must wait for the user, or None. `kind`: the new agent's side kind; `gate`: "judge" / "explain" / None.
    A check that FAILed `lim` times, or `lim` Judges (or Explainers) with no question asked, stop every agent but a reader."""
    lp = st.get("loop") or {}
    if not lim or lim < 1 or kind == "reader":
        return None
    worst = max((lp.get("fails") or {}).items(), key=lambda kv: kv[1], default=(None, 0))
    if worst[1] >= lim:
        return f"{worst[0]} FAILed {worst[1]} times"
    for g in ((gate,) if gate in ("judge", "explain") else ()) + ("judge", "explain"):
        if (lp.get(g) or 0) >= lim:
            return f"{lp[g]} {'Judges' if g == 'judge' else 'Explainers'} ran and no question reached the user"
    return None


REWIND_HINT = (" One option to offer for a fix that keeps failing: the user types `/rewind` and goes back to the point before the failing change "
               "(it restores the chat and the files changed with the edit tools; what a Bash command changed stays), then the work starts again from a new plan.")


def loop_text(why, lim, rewind=False):
    """The loop guard's refusal. `rewind` (`Rewind hint = on`): a fix loop — a check that keeps FAILing, not a Judge loop — also names `/rewind`."""
    return (f"abofles: loop guard — {why} since the user last answered (Loop guard = {lim}). Stop the loop and ask the user now with "
            "AskUserQuestion: what keeps failing or stays open, what was tried, and the options. The question gate lets this one question "
            "through with no Judge. Or end the turn with a short report. Read agents still run; any other agent waits for the user's answer."
            + (REWIND_HINT if rewind and "FAILed" in (why or "") else ""))


def hint_on(cwd, key):
    """True when an on/off hint key is on (the default)."""
    return select_override(cwd, key) == "on"


def question_hash(qlist):
    """A fingerprint of the question texts of one AskUserQuestion call (order, case and spacing ignored)."""
    return hashlib.sha1("\n".join(sorted(" ".join(q.split()).lower() for q in qlist)).encode("utf-8")).hexdigest()[:16]


def question_items(raw):
    """The questions of an AskUserQuestion input as [{question, …}]: a list of dicts as sent; a bare string, or a list item that is a string,
    as one question with that text; anything else as none. A malformed input is gated like a real one, never a crash that lets it through."""
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    out = []
    for q in raw:
        if isinstance(q, dict):
            out.append(dict(q, question=str(q.get("question") or "")))
        elif isinstance(q, str) and q.strip():
            out.append({"question": q})
    return out


def qgate(data):
    """PreToolUse on AskUserQuestion: refused until a judge (ASK) or an explainer reply unlocked it; then no decision, the box opens as usual."""
    if in_subagent(data):
        return
    ti = data.get("tool_input") or {}
    qitems = question_items(ti.get("questions"))
    qlist = [q["question"] for q in qitems]
    qs = " ".join(qlist)
    sid = data.get("session_id", "")
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st:
            return  # fail open on a missing state file (no SessionStart seen): the gate steers, it must never lock the user out of asking
        asked = st.get("asked") or []
        root = project_root(data, st)
        if close_stale_pending(st, sid, root):  # a Judge/Explainer hand-back that landed after its SubagentStop unlocks here
            save_state(sid, st)
        tier_now = max(st.get("task_tier_max") or 0, st.get("main_tier") or 0)  # before any spawn only the main-session tier is known; 0 = unknown -> judge
        fast_minor = pace(root) == "fast" and 1 <= tier_now <= 2  # Pace = fast: Minor/Normal questions go straight to the user
        # right after a budget deny: "raise it?" is a plugin question, not a code decision — but only a question that says so (BUDGET_MARK)
        low = budget_low(root, st)  # the guide invites "raise it?" here: the plugin's own question, not a code decision (DCMP 2026-11-05)
        budget_q = (low or time.time() - st.get("budget_ask_ts", 0) < BUDGET_ASK_WINDOW) and budget_question(qitems)
        gate_q = is_gate_question(qitems) and (gate_needed(root, st) or low)  # the agent gate question: only while the gate is unanswered this session (or reset by `/abofles:agents ask`), and only the gate's own question
        fwf_q = is_fwf_question(qitems) and (st.get("fable_wf") or {}).get("state") == "offered"  # the Fable workflow offer: only while it is open, and only its own question
        loop_q = bool(st.get("loop_stop")) or bool(loop_tripped(st, loop_limit(root), None, None))  # the loop guard stopped (or would stop) the work: this question goes to the user with no Judge
        if gate_q or fwf_q or questions_setting(root) == "off" or fast_minor or budget_q or loop_q:
            loop_reset(st)  # the user is reached: the loop counts start over
            if budget_q:
                st.pop("budget_ask_ts", None)  # one question per deny
            if not (gate_q or budget_q or fwf_q):  # the plugin's own questions are never a judged round a later re-ask could ride on
                st["asked"] = (asked + [question_line(q) for q in qlist])[-12:]
                st["asked_full"] = ((st.get("asked_full") or []) + [question_full(q) for q in qitems])[-12:]
            save_state(sid, st)
            return
        ok = st.get("judge_ok", 0) if unlock_live(st, ledger_rows(sid)) else 0  # a stale unlock (earlier task, unanswered SendMessage) lets nothing through
        held = ok  # the unlocks in hand
        if (st.get("gate_unlocked_ts") or 0) >= (st.get("judged_ts") or 0) > 0:  # judged and explained in this task, beyond the GATE_UNLOCK_MAX of one reply: the rest pass too
            ok = max(ok, min(GATE_UNLOCK_MAX, gate_remaining(st) or 0))
        short = 0 < ok < len(qlist)  # an unlock covers one question each: a box with more questions than unlocks is no judged round
        covers, ok = ok, 0 if short else ok
        asked_full = st.get("asked_full") or []
        reask = bool(qlist) and all(any(same_ask(question_full(q), a) for a in asked_full + (st.get("explain_wait") or [])) for q in qitems)  # the same round again, reworded: already judged (the whole box compared, nothing new in it)
        qh = question_hash(qlist)
        reask = reask or ((time.time() - st.get("last_ask_ts", 0)) < REASK_WINDOW and qh == st.get("denied_qhash")
                          and (st.get("judge_ok_ts", 0) or 0) > (st.get("denied_ts", 0) or 0))  # or, right after an ask, exactly the set that was denied and judged since (a denied set never passes unjudged)
        tp = data.get("transcript_path") or st.get("transcript_path") or ""
        # an explanation neither printed above the question nor in its text: refused once, with the exact text to ask (explain_refusal). One refusal
        # per explanation, whatever the next ask looks like (the app shows each as a red "Failed", DRP/DCMP 2026-11-05: 7 of 11 failed asks).
        # The hook never approves or rewrites the call itself: it denies with a reason or says nothing
        # a re-ask of a question whose explanation needed markdown (the user said "no table here, print it, then ask"):
        # it must carry the explanation again, printed after the previous ask (DCMP 2026-10-14, twice in a row)
        if ok > 0 and not st.get("explain_md") and st.get("explain_offset") is not None:
            st.pop("explain_prev", None)  # a new judged question with a plain EXPLAIN: the previous round's table is not owed again
        prev = st.get("explain_prev") or {}
        if ok > 0 or reask:
            ex, printed_from = "", 0  # the explanation this ask owes, and the transcript size after which a print of it counts
            if st.get("explain_md") and st.get("explain_text"):
                ex, printed_from = st["explain_text"], st.get("explain_offset", 0)
            elif reask and prev.get("text") and (time.time() - prev.get("ts", 0)) < REASK_WINDOW:
                ex, printed_from = prev["text"], prev.get("offset", 0)
            ex_id = hashlib.sha1(ex.encode("utf-8", "replace")).hexdigest()[:16] if ex else None
            if ex and st.get("explain_denied") != ex_id and not explain_carried(qitems, ex) and not explain_printed(tp, printed_from):
                st["explain_denied"] = ex_id  # before the deny: the unlock, the loop counts and the armed explanation all stay for the next ask
                fixed = explain_inline(qitems, ex)
                if ok <= 0:
                    st["explain_wait"] = [question_full(q) for q in fixed]  # a re-ask has no unlock in hand: its corrected text needs no Judge either
                    st["explain_wait_ts"] = time.time()  # receipt() demands that ask once when the turn ends without it
                    st.pop("explain_wait_told", None)
                save_state(sid, st)
                deny(explain_refusal(qitems, fixed))
            for k in ("explain_wait", "explain_wait_ts", "explain_wait_told"):
                st.pop(k, None)
            if ok > 0:
                st["judge_ok"] = max(0, held - max(1, len(qlist)))  # one unlock per question the box carries: two judged questions merged into one ask spend both
                st["round_asked"] = (st.get("round_asked") or 0) + max(1, len(qlist))  # gate_remaining: these are asked
                st.pop("denied_qhash", None)  # a Judge unlock spent: the denied set is judged or replaced, never exempt on its own
                st.pop("denied_ts", None)
            if st.get("explain_md") and st.get("explain_text"):  # kept for a re-ask of this round (see above)
                st["explain_prev"] = {"text": st["explain_text"], "ts": int(time.time()), "offset": transcript_size(tp)}
            elif st.get("explain_prev"):
                st["explain_prev"]["offset"] = transcript_size(tp)  # each re-ask needs the explanation again after it
            explain_arm(st, False)
            loop_reset(st)  # the user is reached: the loop counts start over
            st["last_ask_ts"] = int(time.time())
            st["asked"] = (asked + [question_line(q) for q in qlist])[-12:]
            st["asked_full"] = (asked_full + [question_full(q) for q in qitems])[-12:]
            save_state(sid, st)
            return
        st["denied_qhash"] = qh  # the text that was refused: asking exactly it again after the Judge is no new question
        st["denied_ts"] = int(time.time())
        gnote = st.pop("gate_note", None)  # a background Judge/Explainer reply that unlocked nothing: say why here
        if short:
            gnote = (gnote + " · " if gnote else "") + f"the unlock covers {covers} question(s), this box carries {len(qlist)} — ask them apart or judge the rest"
        save_state(sid, st)
    deny((f"abofles: {gnote}\n\n" if gnote else "") + question_gate_text(st, question_language(project_root(data, st))))


SENDMSG_TEXT = "abofles: gate agent messaged — one AskUserQuestion unlocked. Wait for its reply, then ask from its wording, not your own translation."
SENDMSG_JUDGE_TEXT = "abofles: Judge messaged — no question unlocked yet. Wait for its reply: a `VERDICT: ASK` unlocks the question (ask from its wording), ANSWERED or HANDOFF do not."


def resumed_target(resp, to):
    """The agent a SendMessage resumed: the tool_response's resumedAgentId, else `to` when the response reports success. An unknown
    response shape that is not an error counts as success; a failed or errored message resumes nothing (None)."""
    if isinstance(resp, dict):
        rid = resp.get("resumedAgentId")
        if isinstance(rid, str) and rid.strip():
            return rid.strip()
        if resp.get("success") is False or resp.get("is_error") or resp.get("error"):
            return None
        return to
    if isinstance(resp, str) and re.match(r"\s*(error|failed)", resp, re.I):
        return None
    return to


def sendmsg_reply(resp):
    """(resumed agent id, reply in hand) a SendMessage tool_response reports: the explicit resumedAgentId (its reply is coming), and
    whether the response itself carries the agent's reply text. A failed, errored or shapeless response reports neither."""
    if not isinstance(resp, dict) or resp.get("success") is False or resp.get("is_error") or resp.get("error"):
        return None, False
    rid = resp.get("resumedAgentId")
    rid = rid.strip() if isinstance(rid, str) and rid.strip() else None
    text = next((resp[k] for k in ("reply", "answer", "result", "content") if resp.get(k)), "")
    return rid, bool(response_text(text).strip())


def reopen_row(sid, keys):
    """A message to a finished background agent resumes it: its newest ledger row (agent_id or agent name in `keys`) goes back to
    `pending` in place (resumed += 1, reopened_ts = now, completed_ts / closed_by dropped), so background_running() and the receipt see
    it again. Not a new agent: agents, task_units and the bill counts stay. stop() closes it on the agent's next SubagentStop,
    close_stale_pending after STALE_AFTER of silence counted from reopened_ts. A pending row is left alone. Caller holds the state lock."""
    keys = {k for k in keys if k}
    path = ledger_path(sid)
    rows = ledger_rows(sid)
    idx = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].get("side") != "Session" and (rows[i].get("agent_id") in keys or (rows[i].get("name") and rows[i].get("name") in keys))), None)
    if idx is None or rows[idx].get("status") == "pending":
        return False
    row = rows[idx]
    row["status"] = "pending"
    row["resumed"] = (row.get("resumed") or 0) + 1
    row["reopened_ts"] = int(time.time())
    row.pop("completed_ts", None)
    row.pop("closed_by", None)
    row.pop("confidence", None)  # the old grade must not count for a running agent
    if row_gate(row) != "explain":
        row.pop("verdict", None)  # a resumed Judge unlocks only from its new reply (ASK unlocks, ANSWERED / HANDOFF do not); a resumed Verify or reviewer is graded again, so its loop count sees the new verdict
    # an Explainer's verdict stays: sendmsg unlocked its question already, and close_row uses it to skip a second unlock
    write_rows(path, rows)
    return True


def message_queued(sid, resp, to):
    """A SendMessage to an agent that still runs, held for its next tool round (`queued for delivery`): when the agent ends first it is resumed with it.
    Its pending row gets queued_ts (stop() reads it). Caller holds the state lock."""
    if not isinstance(resp, dict) or resp.get("success") is False or "queued for delivery" not in str(resp.get("message") or ""):
        return
    rows = ledger_rows(sid)
    row = next((r for r in reversed(rows) if r.get("status") == "pending" and r.get("side") != "Session" and to in (r.get("agent_id"), r.get("name"))), None)
    if row is not None:
        row["queued_ts"] = time.time()
        write_rows(ledger_path(sid), rows)


def message_delivered(path, queued_ts):
    """True when the agent's transcript shows that a message queued at `queued_ts` reached it while it ran: a `queued_command` attachment from the
    main session (origin coordinator) since then, or the main session's message as a user entry with the agent's own entries after it (a resume it
    already worked on). A resume's user entry with nothing after it is not yet worked on."""
    woke = False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"coordinator"' not in line and not (woke and '"assistant"' in line):
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if woke and r.get("type") == "assistant":
                    return True
                a = r.get("attachment") if isinstance(r.get("attachment"), dict) else {}
                origin, ts = a.get("origin") or r.get("origin"), entry_ts(r)
                if ts is None or not isinstance(origin, dict) or origin.get("kind") != "coordinator":
                    continue
                if a.get("type") == "queued_command" and ts >= queued_ts - 2:  # 2 s: the hook that stamped queued_ts may run after the delivery
                    return True
                woke = woke or r.get("type") == "user" and ts >= queued_ts
    except Exception:
        return False
    return False


def handed_forget(st, agent_id):
    """A resumed agent hands back again: its earlier hand-back no longer counts as seen."""
    if agent_id in (st.get("handed") or []):
        st["handed"] = [x for x in st["handed"] if x != agent_id]


def sendmsg(data):
    """PostToolUse on SendMessage: a message to a background agent resumes it, so its finished ledger row goes back to `pending`
    (reopen_row; the Stop hook must not nudge "no receipt" while it runs). A message to a Judge/Explainer agent (a cheap
    re-ask of the same round) also brings a reply that counts as a judged question — unlock one AskUserQuestion."""
    if in_subagent(data):
        return
    ti = data.get("tool_input") or {}
    to = str(ti.get("to") or ti.get("recipient") or "").strip()
    if not to:
        return
    sid = data.get("session_id", "")
    rid = resumed_target(data.get("tool_response"), to)
    with state_lock(sid):
        st = load_state(sid)
        if "started" not in st:
            return
        said_id, in_hand = sendmsg_reply(data.get("tool_response"))  # before the reopen: a reply in hand means the agent answered and is not running
        message_queued(sid, data.get("tool_response"), to)
        reopened = bool(rid) and not in_hand and reopen_row(sid, {rid, to})
        if reopened:
            for x in (rid, to):
                handed_forget(st, x)
            st["running_bg"] = pending_count(sid)
            save_state(sid, st)
            try:  # Fable takeover: a message to the topic's earlier worker sends the fix back to its model; advice only
                row = next((r for r in reversed(ledger_rows(sid)) if r.get("agent_id") in {rid, to} or r.get("name") == to), {})
                if row.get("side") == "Work" and row.get("model") != "fable" and takeover_n(st, project_root(data, st), row.get("topic")):
                    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": takeover_message_text(row)}}))
                    return
            except Exception:
                pass
        gate_ids = {r.get("agent_id") for r in ledger_rows(sid) if r.get("agent_id") and row_gate(r)} | set(st.get("gate_agents") or [])  # rows from before post() recorded gate_agents
        if not ((said_id and said_id in gate_ids and reopened) or (in_hand and (said_id or to) in gate_ids)):
            return  # no reply coming from a gate agent this session spawned: a failed message, a name that merely contains "judge", or an agent
            # whose reply is already owed (still running, or resumed by an earlier message) — at most one unlock per reply
        if in_hand and not reopened:  # the reply is here: graded like any Judge/Explainer reply (ANSWERED, a stub or chatter unlock nothing)
            row = next((r for r in reversed(ledger_rows(sid)) if r.get("agent_id") in {said_id, to} or r.get("name") == to), {})
            kind = "explainer" if row_gate(row) == "explain" else "judge"
            resp = data.get("tool_response") or {}
            text = response_text(next((resp[k] for k in ("reply", "answer", "result", "content") if resp.get(k)), ""))
            verdict_, warns, _ = apply_gate_reply(st, text, kind, sid, project_root(data, st), st.get("task_tier_max") or None, data.get("transcript_path") or st.get("transcript_path") or "", agent=said_id or to)
            rows_ = ledger_rows(sid)
            prow = next((r for r in reversed(rows_) if r.get("status") == "pending" and (r.get("agent_id") in {said_id, to} or r.get("name") == to)), None)
            if prow is not None and verdict_:
                prow["verdict"] = verdict_  # a resumed row still pending: its SubagentStop (close_row) must not grade this reply a second time
                write_rows(ledger_path(sid), rows_)
            if warns:
                st["gate_note"] = warns[-1]
            save_state(sid, st)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n".join(["abofles: " + w for w in warns] or [SENDMSG_TEXT])}}))
            return
        row = next((r for r in reversed(ledger_rows(sid)) if r.get("agent_id") in {said_id, to} or r.get("name") == to), {})
        if row_gate(row) == "judge":  # a resumed Judge: no unlock before its verdict — its reply is graded at its SubagentStop (close_row), ASK unlocks there
            save_state(sid, st)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": SENDMSG_JUDGE_TEXT}}))
            return
        st["judge_ok"] = st.get("judge_ok", 0) + 1
        st["judge_ok_ts"] = st["gate_wait_ts"] = int(time.time())
        prev = st.get("explain_prev") or {}
        if prev.get("text") and (time.time() - prev.get("ts", 0)) < REASK_WINDOW:  # the same round again: its table must be printed again, after this message
            explain_arm(st, True, prev["text"], transcript_size(data.get("transcript_path") or st.get("transcript_path") or ""))
        save_state(sid, st)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": SENDMSG_TEXT}}))


def explain_block(text):
    """The EXPLAIN section of a judge/explainer reply: to the next `VERDICT:` line (a judge may answer several questions) or the end.
    Only a single inline-code wrap of a one-line text is removed; a fenced block keeps its fence (it counts as markdown)."""
    m = re.search(r"^\s*EXPLAIN:\s*(.*)$", text, re.M | re.S)
    ex = m.group(1) if m else ""
    v = re.search(r"^\s*VERDICT:", ex, re.M)
    if v:
        ex = ex[: v.start()]
    ex = ex.strip()
    w = re.fullmatch(r"`([^`\n]+)`", ex)
    return w.group(1).strip() if w else ex


def explain_needs_markdown(text):
    """True when EXPLAIN holds a table, a code fence or a box/flow diagram — things the plain-text question box turns
    into soup; such a block is printed as markdown above the question."""
    ex = explain_block(text)
    if not ex:
        return False
    return bool(re.search(r"^\s*\|.*\|\s*$", ex, re.M) or "```" in ex or re.search(r"[┌┐└┘│─├┤┬┴┼╔╗╚╝║═]", ex) or len(re.findall(r"^\s*\S.*(→|->|=>).*$", ex, re.M)) >= 3)


QUESTION_RE = r"^\s*\**QUESTION(?:_[A-Za-z]{2,5})?(?:\s*#?\d+)?(?:\s*\[[^\]\n]*\])?\**\s*:\**\s*(.+)$"  # `QUESTION:`, numbered `QUESTION 2:`, tagged `QUESTION 1 [IDMS file]:`


def judge_fields(text):
    """VERDICT / QUESTION / ANSWER / first EVIDENCE line of a judge reply (its first block)."""
    g = lambda k: (re.search(r"^\s*" + k + r":\s*(.+)$", text, re.M) or [None, ""])[1].strip()
    qm = re.search(QUESTION_RE, text, re.M)
    ev = re.search(r"^\s*EVIDENCE:\s*\n\s*-\s*(.+)$", text, re.M)
    return g("VERDICT").upper(), (qm.group(1).strip() if qm else ""), g("ANSWER"), (ev.group(1).strip() if ev else "")


def explainer_blocks(text):
    """An explainer may write several numbered questions (`QUESTION 1: …`, `QUESTION 2: …`): one (verdict, question, answer, evidence)
    per QUESTION line, each with the text up to the next one. No QUESTION line: one per `"question": "…"` key of a JSON payload (the
    AskUserQuestion shape), else one empty block (a stub)."""
    found = list(re.finditer(QUESTION_RE, text, re.M))
    if not found:
        keys = [k.strip() for k in re.findall(r'"question"\s*:\s*"((?:[^"\\\n]|\\.)+)"', text) if k.strip()]
        if keys:
            return [("", k, "", "") for k in keys]
    plain_q = [m for m in found if "QUESTION_" not in m.group(0)[:20]]  # `QUESTION_AR:` beside `QUESTION:` is the same question in another language
    starts = [m.start() for m in (plain_q or found)]
    if len(starts) <= 1:
        return [judge_fields(text)]
    return [judge_fields(text[st_: starts[i + 1] if i + 1 < len(starts) else len(text)]) for i, st_ in enumerate(starts)]


def judge_blocks(text):
    """A judge may answer several questions in one reply: one (verdict, question, answer, evidence) per VERDICT line."""
    starts = [m.start() for m in re.finditer(r"^\s*VERDICT:", text, re.M)]
    if len(starts) <= 1:
        v, q, a, e = judge_fields(text)
        if not v:
            return []
        qs = [m for m in re.finditer(QUESTION_RE, text, re.M) if "QUESTION_" not in m.group(0)[:20]]
        if len(qs) > 1:  # one VERDICT for several judged questions (Q1..Q4, each with its own QUESTION line): one block per QUESTION, all under that verdict
            cuts = [m.start() for m in qs]
            return [(v,) + judge_fields(text[c: cuts[i + 1] if i + 1 < len(cuts) else len(text)])[1:] for i, c in enumerate(cuts)]
        return [(v, q, a, e)]
    out = []
    for i, st_ in enumerate(starts):
        chunk = text[st_: starts[i + 1] if i + 1 < len(starts) else len(text)]
        # the QUESTION of a block may be written before its VERDICT: look back to the previous block's end for it
        prev = text[starts[i - 1] if i else 0: st_]
        v, q, a, e = judge_fields(chunk)
        if not q:
            qm = re.findall(QUESTION_RE, prev, re.M)
            q = qm[-1].strip() if qm else ""
        out.append((v, q, a, e))
    return out


EXPLAIN_UNJUDGED_WARN = "explainer reply with no Judge in this task — the question gate stays locked; start `abofles:abofles-judge` with the question first"
EXPLAIN_STUB_WARN = "explainer reply has no QUESTION line (a stub, not the report) — the question gate stays locked; read the explainer's real reply or restart it"


JUDGE_FIELD_RE = re.compile(r"\s*\**(?:STATUS|CONFIDENCE|VERDICT|QUESTIONS|ANSWER(?:ED)?|EVIDENCE|WHY|OPTIONS|RECOMMEND|EXPLAIN)\b(?:\s*\([^)\n]*\))?\**\s*:")  # the Judge's own fields; QUESTION is QUESTION_RE
NUMBERED_RE = re.compile(r"\s*(?:[-*•]\s+)?\**\(?\d{1,2}\**[.)]\**\s+\S")  # `1. x`, `- 1. x`, `**1.** x`, `(1) x`


def judge_question_count(text):
    """The N (1–12) of a Judge's `QUESTIONS: N` line, at most the numbered lines (NUMBERED_RE) it wrote under its QUESTION; else 0."""
    m = re.search(r"^\s*\**QUESTIONS\**\s*:\**\s*(\d{1,2})\b", text, re.M)
    n = int(m.group(1)) if m else 0
    if not 1 <= n <= 12:
        return 0
    inside, numbered = False, 0
    for line in text.splitlines():
        q = re.match(QUESTION_RE, line)
        if q:
            inside = True
        elif JUDGE_FIELD_RE.match(line):
            inside = False  # the next field
        if inside and NUMBERED_RE.match(q.group(1) if q else line):
            numbered += 1
    return min(n, numbered)


def gate_remaining(st):
    """Questions this task's Judges passed on (ASK / HANDOFF) that no judged box has asked yet, or None when no Judge ran in this task.
    A reply never raises the open unlocks above it: an Explainer that answers a SendMessage with all its questions again, after some were
    asked, unlocked them a second time and the Stop hook then kept asking for questions already answered (DCMP 2026-11-09)."""
    if (st.get("judged_ts") or 0) < (st.get("task_started") or 0):
        return None
    total = sum((st.get("judged_by") or {}).values()) or (st.get("judged_n") or 0)
    return max(0, total - (st.get("round_asked") or 0))


def apply_gate_reply(st, text, kind, sid="", root="", tier=None, tpath="", agent=""):
    """What a Judge ("judge") / Explainer ("explainer") reply does to the question gate — one rule for a sync reply (post)
    and a background one (close_row). Every judge block counts: ANSWERED blocks go to the memo, a HANDOFF or an ASK among
    them decides the verdict. ASK (or any other verdict) and a filled EXPLAIN unlock one question; ANSWERED, HANDOFF, a judge
    reply with no VERDICT and an explainer reply with no QUESTION line (a stub) do not; an explainer's EXPLAIN is optional. Mutates st (the caller holds the state lock and
    saves). `agent`: the gate agent's id — a Judge that replies again (after a SendMessage) replaces its count of passed-on questions.
    Returns (verdict, warnings, instruction): the instruction (how to ask) is for the live model only."""
    warnings, instruction = [], ""
    blocks = judge_blocks(text) if kind == "judge" else explainer_blocks(text)
    verdicts = [b[0] for b in blocks]
    verdict = "HANDOFF" if "HANDOFF" in verdicts else "ASK" if "ASK" in verdicts else (verdicts[0] if verdicts else "")
    if kind == "judge":
        for v, q1, a1, e1 in blocks:
            if v == "ANSWERED" and q1:
                memo_decision(root, sid, f"judge: {q1}", f"{a1}" + (f" ({e1})" if e1 else ""), by="judge")
                if (tier or 3) >= judge_note_tier(root):  # a silent wrong answer on a critical decision must still reach the user's list
                    memo_needs(root, sid, f"judge decided ({tier_name(tier or 3)}): {q1} → {a1} — check", item_project(sid, root, st))  # about the repository the edits land in, not the memo's folder
        answered = [b for b in blocks if b[0] == "ANSWERED"]
        if answered and verdict != "ANSWERED":
            warnings.append("judge ANSWERED " + "; ".join(f"{b[1]} → {b[2]}" for b in answered) + " — state those in one line each, do not ask them; the remaining question(s) below")
    if kind == "judge":
        if st.pop("judged_carry", None) or (st.get("judged_ts") or 0) < (st.get("task_started") or 0):  # the first Judge of this task: a new count (a round carried over the last receipt ends here)
            st["judged_by"], st["round_asked"] = {}, 0
        passed = sum(1 for b in blocks if b[0] != "ANSWERED" and b[1])
        if not passed and any(b[0] and b[0] not in ("ANSWERED", "HANDOFF") for b in blocks):
            passed = 1  # a `VERDICT: ASK` with no QUESTION line is one question (the unlock below counts it as one): else it unlocked nothing yet said "ask now"
        if verdict in ("ASK", "HANDOFF"):
            passed = max(passed, judge_question_count(text) - len(answered))  # several questions under one QUESTION line, counted by a `QUESTIONS: N` line
        st["judged_n"] = passed or None  # the questions it passed on (ASK / HANDOFF): an explainer after it unlocks no more
        st.setdefault("judged_by", {})[agent or f"judge-{len(st.get('judged_by') or {})}"] = st["judged_n"] or 0
        st["judged_ts"] = int(time.time())
        st.pop("gate_unlocked_ts", None)  # a new Judge reply: its own Explainer (or its ASK) unlocks it
    if kind == "judge" and verdict == "ANSWERED":
        warnings.append("judge ANSWERED from evidence — state it in one line and continue, do not ask the user: " + "; ".join(f"{b[1]} → {b[2]}" + (f" ({b[3]})" if b[3] else "") for b in blocks))
    elif kind == "judge" and verdict == "HANDOFF":
        if (tier or 3) <= 2:
            warnings.append("judge returned HANDOFF on a Minor/Normal question — it must explain itself; restart it with the tier stated, or start the explainer")
        else:
            warnings.append(f"judge HANDOFF — start `abofles:abofles-explainer` ({label(*QUESTION_ROUTE[tier or 3][2:])}) with its QUESTION, EVIDENCE and WHY, then ask")
    elif kind == "judge" and not verdict:
        warnings.append("judge reply has no VERDICT line (a stub, not the report) — the question gate stays locked; read the judge's real reply or restart it")
    elif kind == "explainer" and not blocks[0][1]:
        warnings.append(EXPLAIN_STUB_WARN)
    elif kind == "explainer" and gate_remaining(st) is None:
        warnings.append(EXPLAIN_UNJUDGED_WARN)
    else:
        if kind == "explainer":  # the questions the Judge passed on in this task, at most GATE_UNLOCK_MAX, however many QUESTION lines word them
            n = min(st.get("judged_n") or 0, GATE_UNLOCK_MAX)
            st["gate_unlocked_ts"] = int(time.time())  # qgate: the judged questions this reply covers beyond one box need no second Judge
        else:  # a judge: one per ASK block (two judged questions may go in one box), at most GATE_UNLOCK_MAX
            n = min(GATE_UNLOCK_MAX, max(1, sum(1 for b in blocks if b[0] not in ("ANSWERED", "HANDOFF") and b[1])))
            lp = st.setdefault("loop", {})
            lp["judge"] = (lp.get("judge") or 0) + 1  # loop guard: a Judge counts only on an ASK (ANSWERED / HANDOFF settle it); the question asked resets it
        rem = gate_remaining(st)
        if rem is not None:
            n = min(n, max(0, rem - st.get("judge_ok", 0)))  # the questions already asked, or already unlocked, are not unlocked again
        st["judge_ok"] = st.get("judge_ok", 0) + n
        st["judge_ok_ts"] = int(time.time())
        md = explain_needs_markdown(text)
        ex = explain_cut(explain_block(text)) if md else ""
        instruction = ask_md_text(ex) if md else ASK_PLAIN
        explain_arm(st, md, ex, transcript_size(tpath))  # what the model prints after this point counts
    return verdict, warnings, instruction


def ledger_rows(session_id):
    try:
        return [json.loads(l) for l in ledger_path(session_id).read_text().splitlines() if l.strip()]
    except Exception:
        return []


def row_pending(r):
    """A background agent of the task that has not finished. The memo agent's row, the close agent's and an abofles:skip agent's are not: they belong to no task (no receipt waits for them)."""
    return r.get("status") == "pending" and not r.get("memo") and not r.get("skip") and not r.get("close")


def pending_count(session_id):
    try:
        return sum(1 for l in ledger_path(session_id).read_text().splitlines() if l.strip() and row_pending(json.loads(l)))
    except Exception:
        return 0


def transcript_tail(transcript_path, limit=1_000_000):
    try:
        size = os.path.getsize(transcript_path)
        with open(transcript_path, "rb") as f:
            f.seek(max(0, size - limit))
            return f.read().decode("utf-8", "replace").splitlines()
    except Exception:
        return []


def context_tokens(transcript_path, boundary=True):
    """Current context size in tokens: input + cache read + cache creation of the newest main-thread
    assistant message in the transcript (what the next request will carry). A compact since that message:
    the size the engine recorded after it (`compactMetadata.postTokens`, the conversation alone; the next
    reply's usage adds the system prompt and tools), None when it names none. `boundary=False`: the last
    usage, compact or not. None when unknown."""
    for line in reversed(transcript_tail(transcript_path)):
        at_boundary = boundary and '"compact_boundary"' in line
        if not at_boundary and '"usage"' not in line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("isSidechain"):
            continue
        if at_boundary and r.get("type") == "system" and r.get("subtype") == "compact_boundary":
            post = (r.get("compactMetadata") or {}).get("postTokens")
            return int(post) if isinstance(post, (int, float)) and post > 0 else None
        if r.get("type") != "assistant":
            continue
        u = (r.get("message") or {}).get("usage") or {}
        if not u:
            continue
        return int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
    return None


def assistant_texts_after(transcript_path, offset):
    """Assistant text parts written to the transcript after byte `offset` (main thread only)."""
    out = []
    try:
        with open(transcript_path, "rb") as f:
            f.seek(max(0, offset))
            chunk = f.read().decode("utf-8", "replace")
    except Exception:
        return out
    for line in chunk.splitlines():
        if '"assistant"' not in line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") != "assistant" or r.get("isSidechain"):
            continue
        parts = (r.get("message") or {}).get("content") or []
        text = "\n".join(p.get("text") or "" for p in parts if isinstance(p, dict) and p.get("type") == "text").strip()
        if text:  # tool-use-only responses are not visible output; they neither acknowledge nor count as a reply
            out.append(text)
    return out


def has_receipt(text):
    """A line that is the receipt header the hook computes (`🧾 **3 Agents …`; `Spawns` is how older receipts say it); a quoted 🧾 or the words `── receipt` are not one."""
    return bool(re.search(r"^\s*(?:\*\*)?🧾\s*(?:\*\*)?\s*\d+ (?:Agents?|Spawns?)\b", text or "", re.M))  # bold around the 🧾 or not


def looks_like_receipt(text):
    """A receipt the model wrote under its own header (`🧾 **Receipt**`): a line starting with 🧾 followed within a few lines by the `done`
    and `open` fields in receipt form (`- `done` → …`, or the old `done   …` columns). A quoted 🧾 or prose about a receipt is not one."""
    lines = (text or "").splitlines()
    for i, raw in enumerate(lines):
        if not RC_HEAD_RE.match(raw.strip()):
            continue
        found = set()
        for l in lines[i + 1:i + 12]:
            f = rc_field(l.strip())  # the same field forms parse_receipt reads (any case, `->`, `*` bullets, bold names)
            if f:
                found.add(f[0])
        if {"done", "open"} <= found:
            return True
    return False


def ends_with_question(text):
    """True when the last non-empty line of the reply ends with `?` or `؟` (closing marks after it skipped) — the task waits on the user."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    return bool(lines) and lines[-1].rstrip(" *_`~\"'”’»)]}\u200e\u200f").endswith(("?", "؟"))


BTW_LINE = "**A side question?** Ask it with `/btw`: the answer stays out of the context."  # the warning block's last line (`Side question hint = on`)


def context_block(tokens, mark, marks, in_task, auto=True, stops=True, stop=0, btw=False):
    """Both advice branches are always in the block; the model knows whether a task is really open, a hook does not
    (the agent count is stale inside a single long turn — run 17). `in_task` is kept for callers but unused. `auto` = Memo on compact is auto:
    the compact saves the memo by itself, /abofles:memo is optional (a sharper Now); with `off` the memo is saved by hand first.
    `stops` = this mark stops the work (Context stop); else the block only warns and the work goes on. `stop` = context_stop().
    `btw` (`Side question hint = on`): the warning block ends with the `/btw` line — the work goes on, so side questions are what still fills the context."""
    nxt = next((m for m in marks if m > mark), None)
    if not stops:
        memo = "Run `/compact` when the task ends — the memo saves itself." if auto else "Run `/abofles:memo`, then `/compact`, when the task ends."
        ahead = bool(stop) and stop > mark  # the stop is still to come
        nxt_line = (f"Next warning at {nxt}K." if nxt and not (ahead and nxt >= stop) else "") if nxt else "This is the last mark."
        stop_line = f"Work stops at {stop}K." if ahead else "" if stop else "The work never stops for the context (`Context stop = off`)."
        block = (f"# ⚠️ **CONTEXT {tokens // 1000}K — compact at the next task boundary**\n"
                 f"**Abo Fles (ابو فليس):** passed **{mark}K tokens**. {(nxt_line + ' ' + stop_line).strip()}\n"
                 f"**The work goes on:** this mark only warns. {memo}" + (f"\n{BTW_LINE}" if btw else ""))
        return (f"abofles CONTEXT WATCH: {tokens:,} tokens (mark {mark}K, a warning only). Print the block below **verbatim** (all {'four' if btw else 'three'} lines), "
                f"then carry on with the work as before — this mark stops nothing.\n\n{block}")
    nxt_line = f"Next warning at {nxt}K." if nxt else "This is the last mark — compact before the window is full."
    if auto:
        block = (f"# ⚠️ **CONTEXT {tokens // 1000}K — run /compact at a task boundary — the memo saves itself**\n"
                 f"**Abo Fles (ابو فليس):** passed **{mark}K tokens**. {nxt_line}\n"
                 f"**If no task is open:** run `/compact` — the memo saves itself (`/abofles:memo` first is optional: a sharper Now).\n"
                 f"**If a task is open:** finish the step, print the receipt, **then** `/compact`.")
    else:
        block = (f"# ⚠️ **CONTEXT {tokens // 1000}K — RUN /abofles:memo, THEN /compact**\n"
                 f"**Abo Fles (ابو فليس):** passed **{mark}K tokens**. {nxt_line}\n"
                 f"**If no task is open:** run `/abofles:memo`, **then** `/compact`.\n"
                 f"**If a task is open:** finish the step, print the receipt, **then** memo and `/compact`.")
    return (f"abofles CONTEXT WATCH: {tokens:,} tokens (mark {mark}K). Print the block below **verbatim** as your last output "
            f"(all four lines), add one line naming the branch that applies, start no new work.\n\n{block}")


def context_watch(data, st):
    """Call under the state lock, from the Stop hook only: the warning shows at the end of a turn, when the model
    paused or finished — never at the start of a turn or between tool calls.
    Returns the advice text when a mark was just passed, else None. One warning per mark, never re-sent
    (the highest crossed one when several are jumped at once); the marks re-arm after a compact. `Context warn = pane`: a mark that
    only warns returns None too, the pane's Context line says it (context_warned); the Context stop mark always returns its text."""
    if in_subagent(data):
        return None
    path = data.get("transcript_path") or ""
    remember_transcript(data, st)
    tokens = context_tokens(path)
    if tokens is None:
        return None
    marks = context_marks(project_root(data, st))
    crossed = [m for m in marks if tokens >= m * 1000]
    warned = st.get("context_warned_at", 0)
    # it closes no task: a receipt printed mid-turn is found and journaled by the Stop hook itself (receipt(): midturn_receipt), never dropped here
    in_task = st.get("spawns_since_receipt", 0)
    if warned and tokens < warned * 1000:  # compacted below the last warned mark: the marks above the new size warn again
        warned = st["context_warned_at"] = crossed[-1] if crossed else 0  # a mark the compacted context still passes stays quiet
    if not crossed:
        return None
    root = project_root(data, st)
    stop = context_stop(root)
    mark = stop if stop in crossed and warned < stop else crossed[-1]  # one jump past the stop and a mark above it: the stop speaks first, the mark at the next Stop
    if warned >= mark:
        return None
    st["context_warned_at"] = mark
    if not context_stops(root, mark) and context_warn(root, st) == "pane":
        return None
    return context_block(tokens, mark, marks, in_task, memo_on_compact(root) == "auto", stops=context_stops(root, mark), stop=context_stop(root), btw=hint_on(root, "Side question hint"))


def newest_transcript():
    """The transcript of the session that ran a hook most recently (its state file is the newest), else the
    newest transcript on disk. A command run from a session always fires the guard first, so this is that session."""
    try:
        states = sorted(STATE_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in states[:3]:
            tp = (json.loads(p.read_text()) or {}).get("transcript_path")
            if tp and os.path.exists(tp):
                return Path(tp)
    except Exception:
        pass
    try:
        files = [p for p in (Path.home() / ".claude" / "projects").glob("*/*.jsonl")]
        return max(files, key=lambda p: p.stat().st_mtime) if files else None
    except Exception:
        return None


def state_path(session_id):
    sid = re.sub(r"[^A-Za-z0-9_-]", "", session_id or "") or "unknown"
    return STATE_DIR / f"{sid}.json"


def load_state(session_id):
    try:
        st = json.loads(state_path(session_id).read_text())
    except Exception:
        return {}
    if isinstance(st, dict) and st.get("project") and st.get("root") and st["project"] != st["root"]:
        STARTED[str(st["project"])] = st["root"]  # start_dir: the settings that count are the ones of the folder the session began in
    return st


def private_dir(d):
    """Create `d` (the state or the ledgers: what the sessions did) readable by its owner only, and tighten an older one. Best effort:
    Windows keeps its own ACLs."""
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        if os.name != "nt" and d.stat().st_mode & 0o077:
            os.chmod(d, 0o700)
    except OSError:
        pass


_STATE_TLS = threading.local()  # the session ids whose state lock this thread could not take (state_lock.busy): their writes are skipped


def _state_skipped():
    s = getattr(_STATE_TLS, "busy", None)
    if s is None:
        s = _STATE_TLS.busy = {}
    return s


def state_busy(session_id):
    """True inside a state_lock of `session_id` that stayed busy: this hook call writes neither its state nor its ledger."""
    return _state_skipped().get(state_path(session_id).stem, 0) > 0


def save_state(session_id, st):
    if state_busy(session_id):
        return  # never written unlocked: another hook holds the lock, and the next hook call recomputes from the state it saved
    try:
        private_dir(STATE_DIR)
        atomic_write(state_path(session_id), json.dumps(st))  # never truncated in place: a crash or a parallel read would see empty state (gates off, memo root lost, pane empty)
    except Exception:
        pass


class state_lock:
    """Parallel tool calls run hooks concurrently; serialise read-modify-write of the state file. A lock still held after a second wait
    (`busy`) never fails open: save_state and write_rows of that session write nothing until the block ends; the next hook call starts
    again from the saved state, so no plan, gate or receipt change is half-saved. Any other failure (no locks on the file system) fails open."""
    def __init__(self, session_id):
        self.path = state_path(session_id).with_suffix(".lock")
        self.key = state_path(session_id).stem
        self.fh = None
        self.busy = False
    def __enter__(self):
        for attempt in (0, 1):  # retried once: a LockBusy after LOCK_WAIT s, then one more wait
            try:
                private_dir(STATE_DIR)
                self.fh = open(self.path, "w")
                lock_file(self.fh)
                return self
            except LockBusy:
                self._close()
                self.busy = attempt == 1
            except Exception:
                self._close()
                return self
        sk = _state_skipped()
        sk[self.key] = sk.get(self.key, 0) + 1
        return self
    def _close(self):
        if self.fh:
            try:
                self.fh.close()
            except Exception:
                pass
        self.fh = None
    def __exit__(self, *a):
        if self.busy:
            sk = _state_skipped()
            sk[self.key] = sk.get(self.key, 1) - 1
            if sk[self.key] <= 0:
                sk.pop(self.key, None)
        if self.fh:
            try:
                unlock_file(self.fh)
                self.fh.close()
            except Exception:
                pass


def read_input():
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    try:
        if (Path.home() / ".abofles" / "debug").exists():
            with open(Path.home() / ".abofles" / "debug.log", "a") as f:
                f.write(json.dumps({"mode": sys.argv[1] if len(sys.argv) > 1 else "", "ts": int(time.time()), "keys": sorted(data.keys()),
                                    "tool": data.get("tool_name"), "agent_id": data.get("agent_id"), "agent_type": data.get("agent_type"), "effort": data.get("effort"), "model": data.get("model"),
                                    "transcript": os.path.basename(data.get("transcript_path") or ""),
                                    **({"prompt": str(data.get("prompt") or "")[:120]} if sys.argv[1:2] == ["prompt"] else {})}) + "\n")
    except Exception:
        pass
    return data


def session_effort(data):
    """The session's effort level as Claude Code passes it to hooks (`effort: {"level": "high"}`), or None."""
    e = data.get("effort")
    if isinstance(e, dict):
        e = e.get("level")
    e = (e or "").strip().lower() if isinstance(e, str) else ""
    return e if e in EFFORTS else None


def in_subagent(data):
    """True when the hook fires inside a subagent: its output would reach the subagent, not the main session."""
    if data.get("agent_id") or data.get("agent_type"):
        return True
    return os.path.basename(data.get("transcript_path") or "").startswith("agent-")


def transcript_size(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return 0


def remember_transcript(data, st):
    """Keep this session's transcript path and effort in its state file, for `tokens`, bill.py and status.py (no stdin)."""
    if data.get("transcript_path"):
        st["transcript_path"] = data["transcript_path"]
    if data.get("cwd") and not in_subagent(data):
        st["cwd"] = data["cwd"]  # lets the CLIs find *this* project's session among several open ones
    e = session_effort(data)
    if e and not in_subagent(data):
        st["effort"] = e  # inside an agent the hook's effort is the agent's own (2.1.333), never the session's
    st["last_activity"] = int(time.time())


HOOK_MODEL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "PermissionDenied", "Stop", "SubagentStop")  # 2.1.345: tool, permission and Stop hooks


def hook_model(data):
    """The model id the hook input names (`model`, Claude Code 2.1.345+: a string, or an object with an `id`) on the events 2.1.345 gives it
    to (HOOK_MODEL_EVENTS), else None. Only a full id (`claude-…`) counts: a setting such as `opusplan` or `default` names no model that ran,
    the transcript's message model does (main_model)."""
    if data.get("hook_event_name") not in HOOK_MODEL_EVENTS:
        return None  # a SessionStart `model` of an older Claude Code is the setting, not the model of this turn
    m = data.get("model")
    if isinstance(m, dict):
        m = m.get("id")
    m = m.strip() if isinstance(m, str) else ""
    return m if m.lower().startswith("claude-") else None


def refresh_main_model(data, st):
    """The main session's model: the hook input's `model` (hook_model), else read from its transcript (1MB tail) — only at start, post and
    Stop, not on every read. Inside an agent neither is the session's."""
    if in_subagent(data):
        return
    mm = alias_of(hook_model(data))
    tp = data.get("transcript_path") or st.get("transcript_path")
    if not mm and tp:
        mm = main_model(tp)
    if mm:
        st["main_model"] = mm


def effort_note(data, st):
    """Once per session (and again when it changes): tell the model its own effort level — the skill's Step 0 needs it."""
    e = session_effort(data)
    if not e or st.get("effort_told") == e:
        return None
    st["effort_told"] = e
    return f"abofles: session effort is `{e}` (from settings). Use it in Step 0 and the `main:` line; no get_session call."


def deny(reason):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))
    sys.exit(0)


MAIN_SUGGEST = {1: ("sonnet", "medium"), 2: ("sonnet", "medium"), 3: ("opus", "medium"), 4: ("opus", "high")}  # Step 0 table by tier
TIERS_VERIFY = {1: ("haiku", "low"), 2: ("sonnet", "low"), 3: ("sonnet", "high"), 4: ("opus", "high")}  # the Review cell per tier (specialist reviewers): the fallback when workflow.json has none


def verify_cell(tier):
    """(model, effort) of the Review cell at `tier` (the specialist reviewers'), from workflow.json (gen_matrix.py REVIEW_TIERS) else the fallback."""
    v = (workflow_table().get("verify") or {}).get(str(tier)) or ""
    m = re.match(r"(haiku|sonnet|opus|fable)·(low|medium|high|xhigh|max)$", v)
    return (m.group(1), m.group(2)) if m else TIERS_VERIFY.get(tier, ("opus", "high"))


def main_line(st, tier, cwd=None, sid=""):
    """The Step 0 `main:` line for this task, computed by the hook so it is never skipped: `fits` when the session's
    model and effort match the tier's suggestion, else the suggestion with the current setting. A `Main session` or `Sub session`
    override takes the tier's place: the owner chose, so the tier table says nothing."""
    t = tier or st.get("task_tier_max") or 2
    cm, ce = st.get("main_model"), st.get("effort")
    if not cm:
        return None
    sub = sub_route_pick(cwd, st)
    if sub:
        pm, pe, rt = sub
        if cm == pm and (not ce or ce == pe):
            return f"main: {label(cm, ce) if ce else label(cm)} fits this {tier_name(rt)} sub-session task" + ("" if ce else f" (routed effort {EFFORT_LABEL.get(pe, pe)}, yours unknown)")
        return f"main: suggest {label(pm, pe)} for this {tier_name(rt)} sub-session task (now {label(cm, ce) if ce else label(cm) + ' · effort unknown'}). Switch in the model picker."
    pick = session_pick(cwd, st, sid)
    if pick:
        pm, pe = pick
        if cm == pm and (not ce or ce == pe):
            return f"main: {label(cm, ce) if ce else label(cm)} fits your setting" + ("" if ce else " (effort unknown)")
        return f"main: suggest {label(pm, pe)}, your setting (now {label(cm, ce) if ce else label(cm) + ' · effort unknown'}). Switch in the model picker."
    sm, se = MAIN_SUGGEST.get(t, ("opus", "medium"))
    tn = tier_name(t) + ("" if tier or st.get("task_tier_max") else " (tier unknown — no abofles header)")
    if cm == sm and (not ce or ce == se):
        return f"main: {label(cm, ce)} fits this {tn} task" + ("" if ce else f" (suggested effort {EFFORT_LABEL[se]}, yours unknown)")
    return f"main: suggest {label(sm, se)} for this {tn} task (now {label(cm, ce) if ce else label(cm) + ' · effort unknown'}). Switch in the model picker."


def midturn_receipt(data, st, want_text=False):
    """The newest receipt printed by the main thread since the last agent, parsed (`want_text`: its text) — or None. Lets a
    receipt printed mid-turn close its task (the Stop hook only sees the turn's last message)."""
    if not st.get("spawns_since_receipt") or st.get("inflight") or receipt_held(st):  # the refused receipt waits for its reviewers
        return None
    tp = data.get("transcript_path") or st.get("transcript_path") or ""
    for t in reversed(assistant_texts_after(tp, st.get("last_spawn_offset", 0))):
        if has_receipt(t):
            return t if want_text else parse_receipt(t)
    return None


def budget_deny(budget, src, no_tier, used):
    return (f"Abo Fles (ابو فليس): this task's agent budget is {budget} ({src}{' — no `abofles: <Topic> / <Side> · T<n>` first line, sized Normal' if no_tier else ''}); {used} already ran or are running. "
            f"Finish in the main session, or raise it: `/abofles:agents N` (chat `agents N` → `{shell_cmd('agents.py')} set N`). "
            f"To ask the user which, one AskUserQuestion that contains the words `{BUDGET_MARK}` goes straight through (no Judge) within 10 min.")


def cap_deny(cap):
    return f"Abo Fles (ابو فليس): {cap} background agent{'s are' if cap != 1 else ' is'} already running (Parallel = {cap}). Wait for one, or raise `Parallel`."


SIDE_EMOJI = {"Read": "🔍", "Analyse": "🧠", "Plan": "📐", "Work": "🛠️", "Git": "🌿", "Scrum": "📋", "Verify": "✅", "Approve": "🏁", "Judge": "⚖️", "Explain": "💬",
              "Security": "🛡️", "Finance": "💰", "Compliance": "📜", "Tester": "🧪", "QA": "🎯", "UIUX": "🎨", "Clean": "🧹", "DBA": "🗄️",
              "Ops": "⚙️", "Perf": "⚡", "Data": "📊", "Design": "🖌️", "Marketing": "📣"}  # SKILL.md rule 2


def route_side(ti):
    """The side word of an Agent call's route line: an abofles agent type's own side, else the header's; "?" when neither says."""
    prompt = str(ti.get("prompt") or "")
    hside = parse_header(prompt)[1]
    stype = str(ti.get("subagent_type") or "")
    side = side_of(stype, prompt)[1] if stype.split(":")[-1].startswith("abofles-") else hside
    return side if side and side != "?" else hside or "?"


def route_mods(ti):
    """The modifiers the prompt header carries after its tier (`Scope −1`, `User: …`, `Project Override`, …)."""
    first = str(ti.get("prompt") or "").splitlines()[0] if str(ti.get("prompt") or "").strip() else ""
    return [m.strip() for m in first.split("·")[1:] if m.strip() and not re.search(r"\bT[1-4]\b", m)]


def route_line(ti, tier=None, parallel=False, extra=()):
    """The SKILL rule 2 route line of an Agent call, built from what the call shows: the header's topic, side, tier and modifiers,
    the model, the effort, `Line cap: N`, background or another Agent call in the same message (`parallel`: `Parallel`), and the
    modifiers the hook knows besides (`extra`: `Project Override` when the project's cell set the model). None with no header topic."""
    prompt = str(ti.get("prompt") or "")
    topic, _, htier = parse_header(prompt)
    if not topic:
        return None
    side = route_side(ti)
    cap = re.search(r"Line cap:\s*(\d+)", prompt)
    mods = route_mods(ti)
    for m in extra:
        if m and m not in mods:
            mods.append(m)
    if (ti.get("run_in_background") is True or parallel) and "Parallel" not in mods:
        mods.append("Parallel")
    parts = [f"{SIDE_EMOJI.get(side, '▫️')} `{side}` → **{topic}**", label(str(ti.get("model") or "").lower(), str(ti.get("effort") or "").lower())]
    if cap:
        parts.append(f"Cap {cap.group(1)}")
    parts.append(tier_name(htier or tier))
    return " · ".join(parts + mods)


def route_user_mod(ti):
    """True when the prompt header carries a `User: <what the user asked>` modifier."""
    return any(re.match(r"User\s*:", m, re.I) for m in route_mods(ti))


ROUTE_WHY_MODS = ("User", "Scope", "Project Override", "Fallback", "User Cap")  # the modifiers that say why a call is off its cell


def route_mod_named(ti, *names):
    """True when the prompt header carries one of these modifiers (`Fallback: Opus Unavailable`, `Scope −1`)."""
    return any(m.split(":")[0].split(" −")[0].split(" -")[0].strip() in names for m in route_mods(ti))


def route_cell_note(ti, cwd, granted=False, wf_model=None):
    """(extra modifiers, note) for the route line hand-out from the topic's cell (route_cell): `Project Override` when the project's
    `Topic / Side` line set the cell and the call runs it; a note when the call runs off the cell and its header names no modifier that
    says why — the hook cannot know what the user asked, so the model adds it. `granted`: the user asked for Fable (fable_granted), so the modifier is
    known: `User: Fable 5.2`, unless the header names a `User:` already. `wf_model`: the model the Fable workflow gives this side; a call on it
    gets `Fable Workflow` and no model note — its effort is still the cell's. ((), None) when the cell is unknown."""
    model, effort = str(ti.get("model") or "").lower(), str(ti.get("effort") or "").lower()
    if wf_model and model == wf_model:
        rc = route_cell(ti, cwd)
        ce = ((rc[0].split("·") + [""])[1].strip().lower()) if rc else ""
        if not ce or effort == ce or route_mod_named(ti, *ROUTE_WHY_MODS):
            return ("Fable Workflow",), None
        return ("Fable Workflow",), (f"this call runs {label(model, effort)}; the Fable workflow changes the model only, the cell's effort is {EFFORT_LABEL.get(ce, ce)}: "
                                     "start it at that effort, or add the modifier that says why after the tier (`User: <what the user asked>`, `Scope −1`)")
    if granted:
        return (() if route_user_mod(ti) else (f"User: {label('fable')}",)), None
    rc = route_cell(ti, cwd)
    if not rc:
        return (), None
    cell, src = rc
    cm, ce = (cell.split("·") + [""])[:2]
    cm, ce = cm.strip().lower(), ce.strip().lower()
    on_cell = model == cm and (not ce or effort == ce)
    if on_cell:
        return (("Project Override",) if src == "project" else ()), None
    if route_mod_named(ti, *ROUTE_WHY_MODS):
        return (), None
    return (), (f"this call runs {label(model, effort)}, the cell is {label(cm, ce) if ce else label(cm)}: add the modifier that says why after the tier "
                "(`User: <what the user asked>`, `Scope −1`, `Project Override`, `Fallback: <Model> Unavailable`)")


def current_message(tp, tool_use_id=None, limit=400_000):
    """(texts, agent calls) of the main session's assistant message that holds this tool call: the text parts of every transcript entry of
    that message (one API message is written as several entries; the text before a tool call is one of them) and how many Agent calls it
    makes (more than one: a parallel group). The message is the entry with `tool_use_id`, else the newest assistant entry; with no message
    id, the run of assistant entries after the last user entry. ([], 0) when unread."""
    ents = []
    for line in reversed(transcript_tail(tp, limit) if tp else []):
        if '"assistant"' not in line and '"user"' not in line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") in ("assistant", "user") and not r.get("isSidechain"):
            ents.append(r)
            if len(ents) >= 400:
                break
    parts_of = lambda r: [p for p in ((r.get("message") or {}).get("content") or []) if isinstance(p, dict)] if isinstance((r.get("message") or {}).get("content"), list) else []
    target = None
    if tool_use_id:
        target = next((r for r in ents if r["type"] == "assistant" and any(p.get("type") == "tool_use" and p.get("id") == tool_use_id for p in parts_of(r))), None)
    target = target or next((r for r in ents if r["type"] == "assistant"), None)
    if target is None:
        return [], 0
    mid = (target.get("message") or {}).get("id")
    if mid:
        msg = [r for r in ents if r["type"] == "assistant" and (r.get("message") or {}).get("id") == mid]
    else:
        i, msg = ents.index(target), []
        for r in ents[i:]:
            if r["type"] != "assistant":
                break
            msg.append(r)
    texts = [p.get("text") or "" for r in reversed(msg) for p in parts_of(r) if p.get("type") == "text" and (p.get("text") or "").strip()]
    calls = sum(1 for r in msg for p in parts_of(r) if p.get("type") == "tool_use" and p.get("name") in ("Agent", "Task"))
    return texts, calls


def route_printed(texts, side, topic):
    """The route line for this side and topic a text already holds (lower case, no markdown), or "": a line with the side word, the topic and an
    arrow, markdown (bold, backticks) and case ignored — the model's own wording of the line counts, not only the hook's exact one."""
    if not topic or not side:
        return ""
    tl, sw = " ".join(topic.split()).lower(), re.compile(r"\b" + re.escape(side.lower()) + r"\b")
    for t in texts:
        for l in (t or "").splitlines():
            plain = " ".join(re.sub(r"[*`_]", "", l).split()).lower()
            if ("→" in plain or "->" in plain) and tl in plain and sw.search(plain):
                return plain
    return ""


def plan_mode_note(cwd, tier, side):
    """`Plan mode hint = critical | sensitive | off`: the note the first agent of a 🔴 (or 🟠) task hands back, or None. Only while the
    work is still ahead — the task opens with a Read, Analyse or Plan agent; a task that opens with Work, Git, Scrum or a check gets none."""
    mode = select_override(cwd, "Plan mode hint")
    if mode == "off" or side not in ("Read", "Analyse", "Plan") or (tier or 0) < (3 if mode == "sensitive" else 4):
        return None
    return (f"a {tier_name(tier)} task — if it is a change: before the first Work agent show the plan to the user in plan mode (EnterPlanMode; the user's own way in is "
            "`/plan`) and wait for their yes, so nothing is edited before it (`Plan mode hint`)")


BATCH_HINT = ("A mechanical change across many files (a rename, a migration, one pattern everywhere)? Suggest `/batch` to the user in one line and wait: "
              "it splits the change into parts that run at once in worktrees, the user starts it (`Batch hint`).")


def workflow_hint(tier, fable=False):
    """The SKILL Step 1½ workflow line with the tier and its `change` steps filled in; the model names the intent. `fable`: the Fable workflow is on —
    the steps of a change carry their workflow model and end with Approve (Fable)."""
    wf = workflow_table()
    steps = (wf.get("change") or {}).get(str(tier or 2)) or []
    if fable:
        fw = wf.get("fable_workflow") or {}
        ap = fw.get("approve_tiers") or [1, 2, 3, 4]
        steps = [f"{s} ({(fable_wf_model(s) or '?').capitalize()})" for s in steps] + ([f"Approve ({(fable_wf_model('Approve') or 'fable').capitalize()})"] if (tier or 2) in ap else [])
        return f"🧭 Workflow · <intent> · {tier_name(tier)} · Fable → " + " → ".join(steps)
    return f"🧭 Workflow · <intent> · {tier_name(tier)} → <steps>" + (f" (a change at this tier: {' → '.join(steps)})" if steps else "")


def texts_since_spawn(data, st, limit=200_000):
    """Main-thread text since the last agent (at most the transcript's last `limit` bytes): where a route or workflow line was printed. [] when unread."""
    tp = data.get("transcript_path") or st.get("transcript_path") or ""
    try:
        return assistant_texts_after(tp, max(st.get("last_spawn_offset", 0), os.path.getsize(tp) - limit)) if tp else []
    except Exception:
        return []


def pre(data):
    if data.get("tool_name") != "Agent":
        return
    ti = data.get("tool_input") or {}
    prompt = str(ti.get("prompt") or "")
    model = str(ti.get("model") or "").strip().lower()
    effort = str(ti.get("effort") or "").strip().lower()
    stype = str(ti.get("subagent_type") or "")
    memo_only = is_memo_agent(stype)
    if memo_only and (model != "haiku" or effort != "low"):  # before abofles:skip: the plugin's own memo agent keeps its cell whatever the prompt says
        deny("abofles: the memo agent runs at Haiku 5.5 · Low: model haiku, effort low.")
    if is_close_agent(stype):
        stc = load_state(data.get("session_id", ""))
        if close_agent_mode(project_root(data, stc)) == "off":
            deny("abofles: Close agent = off — the close check runs without the agent: skip it and show the stored verdict (memo.py close-check).")
        if not (model == "sonnet" or model == "fable" and fable_granted(data, stype, "Verify")) or effort not in CLOSE_AGENT_EFFORTS:  # before abofles:skip, like the memo agent: its cell is the plugin's, never the prompt's (the user's Fable request passes)
            deny(f"abofles: the close agent runs at {label('sonnet', 'medium')} (or Low): model sonnet, effort medium.")
        cl = stc.get("close") if isinstance(stc.get("close"), dict) else None
        if (parse_header(prompt)[0] or "").strip().lower() != "close check" or not cl or (cl.get("turn_ts") or 0) != (stc.get("turn_ts") or 0):
            deny("abofles: the close agent judges this turn's close check only — run memo.py close-check first, then start it with the header "
                 "`abofles: Close Check / Verify · T2`.")
    is_memo = memo_only or is_close_agent(stype)  # the memo agent and the close agent: no budget, no slot, no gate, no loop count, no main line, no receipt
    if prompt.lstrip().startswith("abofles:skip"):
        if not is_memo and not in_subagent(data):  # the loop guard holds under abofles:skip too: a stopped loop waits for the user
            try:
                st = load_state(data.get("session_id", ""))
                stop = st.get("loop_stop") if isinstance(st.get("loop_stop"), dict) else None
                lim = loop_limit(project_root(data, st)) if stop else 0
            except Exception:
                stop, lim = None, 0
            if stop and lim and side_of(stype, prompt)[0] != "reader":
                deny(loop_text(stop.get("why") or "the loop guard stopped the work", lim, rewind=hint_on(project_root(data, st), "Rewind hint")))
        return  # an agent outside coding, design and marketing work: the plugin leaves it alone, and post() logs it apart (no budget, no receipt)
    htopic, hside, tier = parse_header(prompt)
    problems = []
    if model not in MODELS:
        problems.append(f"model={model or 'missing'} (need one of {sorted(MODELS)})")
    if effort not in EFFORTS:
        problems.append(f"effort={effort or 'missing'} (need one of low|medium|high|xhigh|max)")
    own_type = stype.split(":")[-1].startswith("abofles-")  # an abofles agent type is its own side; any other type takes the side from its header
    side_w = (side_of(stype, prompt)[1] if own_type else hside) or ""
    side_w = "" if side_w == "?" else side_w
    wf = False if is_memo or is_gate_agent(stype, prompt) else fable_wf_now(data)  # the Fable workflow runs this task
    fable_off = model == "fable" and (any(s in stype for s in NO_FABLE) if own_type else hside not in ("Analyse", "Plan", "Approve"))  # rule 4: no header names no Fable side
    fable_user = fable_off and fable_granted(data, stype, hside)  # the user named Fable in their own message (Fable by request): every side their work uses
    if fable_off and not fable_user:
        what = stype if own_type else f"the {hside} side" if hside else (stype or "this agent") + " with no abofles header"
        problems.append(f"fable is only for the Analyse and Plan sides; {what} is not one"
                        + " (any agent of the work may run it once the user names Fable in their own message: `Fable by request`)"
                        + ("" if own_type or hside else " (name the side in the header `abofles: <Topic> / Analyse · T<n>`, or start the prompt with `abofles:skip`)"))
    approve_user = False
    if side_w == "Approve":  # the Fable workflow's final check: only in that workflow, or on the user's own Fable request
        approve_user = not wf and fable_granted(data, stype, "Approve")
        if not (wf or approve_user):
            problems.append("the Approve agent runs only in the Fable workflow (`Fable workflow`), or once the user asked for Fable in their own message")
    wf_model = fable_wf_model(side_w) if wf and side_w else None
    st0 = load_state(data.get("session_id", ""))
    take = takeover_n(st0, project_root(data, st0), htopic) if wf and side_w == "Work" and htopic else 0  # Fable takeover: enough Approve FAILs on this topic
    if take:
        wf_model = "fable"  # the workflow's model of this fix: Opus gets the advice, Fable none
    advice_model = wf_model or (fable_wf_model("Approve") if approve_user else None)  # a step off its workflow model, Approve too: advice, never a deny
    if problems:
        deny(
            "Abo Fles (ابو فليس) blocked this agent: " + "; ".join(problems)
            + ". Route it first with the abofles skill (topic -> tier -> side), then pass both "
            "`model` and `effort` on the Agent call. An agent outside this work: start its prompt with `abofles:skip` (it is exempt from this plugin's agent rules; permission prompts are unchanged)."
        )
    pc_note = None
    try:  # the prompt checkup is advice: any error in it is swallowed, never a blocked agent
        pc_mode = "off" if is_memo else select_override(project_root(data, load_state(data.get("session_id", ""))), "Prompt checkup")
        pc = prompt_checkup(prompt, hside) if pc_mode != "off" else []
    except Exception:
        pc_mode, pc = "off", []
    if pc and data.get("session_id"):
        try:  # the pane's counts; a subagent's agent prompt counts too (same session state)
            with state_lock(data["session_id"]):
                st_c = load_state(data["session_id"])
                checkup_count(st_c, "agent", pc, denied=pc_mode == "deny")
                save_state(data["session_id"], st_c)
        except Exception:
            pass
    if pc and pc_mode == "deny":
        deny("abofles: prompt checkup — " + "; ".join(pc) + ". Fix the prompt (SKILL Step 5) or set Prompt checkup = warn.")
    if pc:
        pc_note = "abofles: prompt checkup — " + "; ".join(pc)
    if in_subagent(data):
        if pc_note:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": pc_note}}))
        return
    sid = data.get("session_id", "")
    with state_lock(sid):
        st = load_state(sid)
        gkind = gate_claim(stype, prompt, st)
        is_q = bool(gkind) or is_memo  # neither takes budget, a slot, or the main-line hand-over
        cwd = project_root(data, st)
        remember_transcript(data, st)
        en = effort_note(data, st)
        if "started" in st and gate_needed(cwd, st) and not is_memo:
            save_state(sid, st)
            deny("Abo Fles (ابو فليس): agent gate first — " + gate_question(st))
        # a Judge or the memo agent still runs (asking the user needs the question gate), and so does a Verify: a re-check after a FAIL must not wait
        cap_no = None if is_q or side_of(stype, prompt)[0] == "verifier" else session_cap_deny(cwd, st, sid)
        if cap_no:
            save_state(sid, st)
            deny(cap_no)
        lim = loop_limit(cwd) if "started" in st and not is_memo else 0
        why = loop_tripped(st, lim, side_of(stype, prompt)[0], gkind) if lim else None
        if why:  # a fix loop or a gate loop with no word from the user: the user decides the next round
            st["loop_stop"] = {"why": why, "ts": int(time.time())}
            save_state(sid, st)
            deny(loop_text(why, lim, rewind=hint_on(cwd, "Rewind hint")))
        close_stale_pending(st, sid, cwd)
        mid_text = midturn_receipt(data, st, want_text=True)  # a receipt printed between spawns (long autonomous turns) ends that task here, not at Stop
        mid = parse_receipt(mid_text) if mid_text else None
        if mid:
            gap = review_gap(cwd, st, sid, mid_text)  # the gate cannot refuse here (this spawn already starts the next task): it warns in the guide
            close_task(st, "receipt")
            receipt_seen(st, mid)
            if gap and gap["missing"] and gap["mode"] != "off":
                st["review_missing"] = {"names": gap["missing"], "tier": gap["tier"], "topic": gap["topics"][0], "ts": int(time.time())}
        if not is_memo:
            st["task_tier_max"] = max(st.get("task_tier_max") or 0, tier or 0)
        budget, src = task_budget(cwd, st, tier)
        used = budget_used(st) + st.get("inflight", 0)
        no_tier = not tier and not st.get("task_tier_max") and src.startswith("auto")
        cap = st.get("task_parallel") or parallel_cap(cwd)
        aside = sum(1 for v in (st.get("inflight_ids") or {}).values() if isinstance(v, dict) and v.get("bg") and v.get("q"))
        running = sum(1 for r in ledger_rows(sid) if row_pending(r) and not row_gate(r)) + max(0, st.get("inflight_bg", 0) - aside)  # a gate agent takes no slot, running or starting
        over_budget = budget is not None and used >= budget and not is_q
        bg = bool(ti.get("run_in_background") or st.get("agents_async"))  # a session start, a resume or a sync reply clears agents_async
        over_cap = bool(cap and bg and running >= cap and not is_q)  # the gate agents (and the memo agent) take no Parallel slot: the question must not wait on work
        if gkind == "explain" and not over_budget and not over_cap:
            lp = st.setdefault("loop", {})
            lp[gkind] = (lp.get(gkind) or 0) + 1  # an Explainer round that starts; a question asked or a prompt of the user's resets it. A Judge counts at its ASK reply (apply_gate_reply)
        raise_note = None
        step = budget_raise_step(cwd, st, tier, budget, src, used) if over_budget else 0
        if step:  # Budget raise = auto on an auto budget: this spawn raises it instead of being denied (a spawn the Parallel cap refuses raises nothing)
            over_budget = False
            if not over_cap:
                br = st.setdefault("budget_raise", {"extra": 0, "n": 0, "log": []})
                br["extra"], br["n"] = br.get("extra", 0) + step, br.get("n", 0) + 1
                br.setdefault("log", []).append({"from": budget, "to": budget + step, "ts": int(time.time())})
                raise_note = f"abofles: budget raised {budget} → {budget + step} (auto, raise {br['n']}/{BUDGET_RAISES})" + (f". {BATCH_HINT}" if hint_on(cwd, "Batch hint") else "")
        if over_budget:
            st["budget_ask_ts"] = int(time.time())  # the one question "raise the budget?" may go to the user with no Judge
        ml = wl = pm = None
        said = [] if is_memo else texts_since_spawn(data, st)
        msg_texts, msg_agents = ([], 0) if is_memo else current_message(data.get("transcript_path") or st.get("transcript_path") or "", data.get("tool_use_id"))
        rl, rl_why = None, None
        printed = "" if is_memo else route_printed(msg_texts + said, route_side(ti), parse_header(prompt)[0])
        if not is_memo and not printed:  # printed already (this message, or since the last agent): no note
            try:
                extra, rl_why = route_cell_note(ti, cwd, granted=fable_user or approve_user and model == "fable", wf_model=wf_model)
            except Exception:
                extra, rl_why = (), None
            rl = route_line(ti, tier or st.get("task_tier_max"), parallel=msg_agents > 1, extra=extra)
        if not over_budget and not over_cap and not is_q and work_spawns(st) == 0 and not st.get("inflight"):
            if not any("🧭 Workflow" in t for t in said):
                wl = workflow_hint(tier or st.get("task_tier_max") or 2, fable=wf)  # the task's first work agent: the workflow line was missing on 143 of 160 tasks
            if not mid:
                st.pop("review_missing", None)  # a new task begins: the last task's missing reviewers are history (a mid-turn close just raised them: keep)
                st.pop("ultra_hint", None)  # and so is the last task's deep-review offer
            pm = plan_mode_note(cwd, tier or st.get("task_tier_max") or 2, hside)
            refresh_main_model(data, st)
            ml = main_line(st, tier, cwd, sid)  # the task's first work spawn: hand over the Step 0 line so it is printed every task
            st["main_hint"] = ml if ml and ml.startswith("main: suggest") else None
            if st["main_hint"]:  # handed over once per session; a changed suggestion is a new line
                if ml in (st.get("main_said") or []):
                    ml = None
                else:
                    st["main_said"] = ((st.get("main_said") or []) + [ml])[-20:]
            st["main_tier"] = tier or st.get("task_tier_max") or 2  # the tier that line was computed for: the band follows it
        if not over_budget and not over_cap:  # reserve the slot now: parallel Agent calls run their hooks at the same time
            if not is_q:
                st["inflight"] = st.get("inflight", 0) + 1
            if bg:
                st["inflight_bg"] = st.get("inflight_bg", 0) + 1
            if data.get("tool_use_id"):  # post() or release() gives exactly this reservation back
                st["inflight_ids"] = {**(st.get("inflight_ids") or {}), data["tool_use_id"]: {"q": is_q, "bg": bg, "gate": gkind, "ts": time.time()}}  # post() reads the gate claim back, never recomputes it; ts = the start, for takeover_count
            if memo_only:  # the throttle starts at the spawn, so it holds even if the agent never reports; the due flags are spent
                st.pop("memo_semantic_due", None)
                registry_set(cwd, memo_agent_at=int(time.time()), semantic_due=False)
        save_state(sid, st)
    journal_retry(sid)
    if mid:
        journal_keep(cwd, sid, mid)
    if over_budget:
        deny(budget_deny(budget, src, no_tier, used) + (f" {BATCH_HINT}" if hint_on(cwd, "Batch hint") else ""))
    if over_cap:
        deny(cap_deny(cap))
    show_ml = ml if ml and ml.startswith("main: suggest") else None  # a `main:` line only when it suggests a switch; a fitting setting says nothing
    lines = [x for x in (f"print the workflow line first, intent filled in, unless this message already shows it: {wl}" if wl else None, f"print this route line now, unless this message already shows it: {rl}" + (f" — {rl_why}" if rl_why else "") if rl else None,
                         f"new task — print this line next, exactly: `{show_ml}`" if show_ml else None, pm) if x]
    msgs = [m for m in (raise_note, en, ("abofles: " + "\n".join(lines)) if lines else None) if m]
    asked = fable_user or approve_user or bool(wf_model and model == wf_model) or route_user_mod(ti) or bool(re.search(r"·\s*user\s*:", printed))  # the user (or the Fable workflow) asked for this setting: no off-cell note
    tn = None if is_memo else topic_note(ti, cwd, sid, user=asked)  # "Memo Upkeep" is no routing topic
    if tn:
        msgs.append(tn)
    if advice_model and model != advice_model and not route_mod_named(ti, "Fallback", "Scope"):  # advice only: the user's request passes every block
        msgs.append(f"abofles: Fable workflow — takeover on {htopic}: Work runs {label('fable')} now; this call runs {label(model, effort)}. Advice only: start it on fable at the cell's effort."
                    if take else f"abofles: Fable workflow — {side_w} runs {label(advice_model)} in it; this call runs {label(model, effort)}. Advice only: keep it when the user asked for it "
                    f"(`User: …` modifier), else start it on {advice_model} at the cell's effort.")
    if pc_note:
        msgs.append(pc_note)
    if msgs:
        msg = "\n\n".join(msgs)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg}}))  # context only: the permission flow (the user's prompt) stays untouched


# A done criterion is a stated end state, not a stray word: "Done when …" / "Done: …", "until … passes", "the tests pass",
# "acceptance criteria". A bare "test" or "verify" (write a test, verify it) names work, not when it ends.
PROMPT_DONE_RE = re.compile(
    r"\bdone\s*(?:when|if|once|means|[:=])"
    r"|\buntil\b[^.\n]{0,60}\b(?:pass(?:es)?|green|succeeds?|works?|matches?)\b"
    r"|(?:\b(?:tests?|checks?|suite|build|lint|command|run)\b|`[^`\n]+`)[^.\n]{0,40}\b(?:pass(?:es)?|green|succeeds?|exits? 0)\b"
    r"|\bacceptance criteri(?:a|on)\b",
    re.I)


def prompt_checkup(prompt, side):
    """The Prompt checkup: short problems of an agent prompt (SKILL Step 5) — the header with a tier on line 1, `Line cap: <N>` as the last
    line, 15 words at least, a file path or command for a Work or Verify side, a done criterion for a Work side. [] when it is fine."""
    prompt = str(prompt or "")
    lines = [l for l in prompt.splitlines() if l.strip()]
    topic, _, tier = parse_header(prompt)
    out = []
    if not topic:
        out.append("no `abofles: <Topic> / <Side> · T<n>` header on line 1")
    elif tier is None:
        out.append("the header names no tier (`· T<n>`)")
    if not lines or not re.match(r"\s*Line cap:\s*\d+\s*$", lines[-1], re.I):
        out.append("the last line is not `Line cap: <N>`")
    if len(prompt.split()) < 15:
        out.append("under 15 words: not self-contained")
    body = "\n".join(prompt.splitlines()[1:] if topic else prompt.splitlines())  # the header's own ` / ` and topic words count for nothing
    if side in ("Work", "Verify") and not re.search(r"\S/\S|`[^`\n]+`|\b\w+\.[A-Za-z][A-Za-z0-9]{0,7}\b", body):
        out.append("names no file path or command")
    if side == "Work" and not PROMPT_DONE_RE.search(body):
        out.append("no done criterion (when is it done?)")
    return out


# The User prompt checkup: a change ask of the user's (a change verb) that touches something risky (a risk word) and names no file or
# no end state gets a note to Claude — find the missing part in the repo, else ask one question. Arabic words match inside a word
# (prefixes و/ف/ب/ال and suffixes are common), English ones as words.
USER_CHANGE_RE = re.compile(
    r"\b(?:fix(?:es|ed|ing)?|add(?:s|ed|ing)?|implement(?:s|ed|ing)?|chang(?:e|es|ed|ing)|refactor(?:s|ed|ing)?|build(?:s|ing)?|built"
    r"|mak(?:e|es|ing)|creat(?:e|es|ed|ing)|remov(?:e|es|ed|ing)|delet(?:e|es|ed|ing)|drop(?:s|ped|ping)?|migrat(?:e|es|ed|ing)"
    r"|updat(?:e|es|ed|ing)|renam(?:e|es|ed|ing)|deploy(?:s|ed|ing)?)\b"
    r"|صلح|سوي|ضيف|اضف|أضف|غير|عدل|احذف|امسح|ابني|ابدي|شيل|انقل",
    re.I)
USER_RISK_RE = re.compile(
    r"\b(?:money|payments?|pric(?:e|es|ing)|invoices?|billing|refunds?|auth\w*|log-?ins?|passwords?|tokens?|secrets?|keys?|permissions?"
    r"|roles?|migrations?|schemas?|databases?|prod|production|delet(?:e|es|ed|ing)|drop(?:s|ped|ping)?|pii)\b"
    r"|فلوس|دفع|سعر|فاتور|باسورد|صلاحي|حذف|قاعدة بيانات|قاعدة البيانات",
    re.I)
USER_NAMED_RE = re.compile(
    r"\S/\S|`[^`\n]+`|\b\w+\.[A-Za-z][A-Za-z0-9]{0,7}\b|\b[A-Za-z][a-z0-9]+[A-Z][A-Za-z0-9]*\b|\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b")
USER_DONE_AR_RE = re.compile(r"لما يخلص|يخلص لما|المفروض|النتيجة|لازم يرجع")

# `Fable by request`: naming Fable in the user's own message asks for it, unless a word rule below says no (or that it is only talk).
# Arabic words are written as fable_words() leaves them (no vowel marks, ا for أ إ آ, ه for ة, ي for ى).
_set = lambda s: frozenset(s.split())
FABLE_RE = re.compile(r"`?[وف]?(?:لل|[بلك]?(?:ال)?)(?:fable|ف[اي]{1,2}ب[يو]?ل)[\d.]*`?")  # a whole word, so no path and no model id; attached و ف ب ل ك ال
FABLE_OTHER_RE = re.compile(r"[وف]?(?:لل|[بلك]?(?:ال)?)(?:haiku|sonnet|opus|هايكو|سون[ي]?ت|[او]+ب[و]?س)[\d.]*")  # another model's name
FABLE_USE_EN = _set("use using run running try let make pick choose")  # the verbs that take a model
FABLE_USE_AR = re.compile(r"[وف]?[حتيان]?(?:ستخدم|ستعمل|خل|خلي|شغل|سوي|جرب)\w{0,3}")
FABLE_NO = _set("no not never don't dont doesn't won't without avoid stop drop skip remove quit disable off enough except instead-of "
                "لا ما مو مش بدون بلا بلاش ماكو ماريد مريد منريد مانريد مااريد ماحتاج مانحتاج منحتاج كافي وقف بطل اترك عوف شيل الغي بدل غير")
FABLE_NO_AR = re.compile(r"[لم]ت(?:ستخدم|ستعمل|خل|خلي|شغل)\w{0,3}")  # «متستخدم», «لتخلي»: the no and the verb in one word
FABLE_NO_AFTER = re.compile(r"(?:[,:] )?(?:no|off|stop|لا|كافي)$|(?:is |it's )?(?:not|isn't|no longer) (?:needed|necessary|wanted|allowed)"
                            r"|لا ت(?:ستخدم|ستعمل|خل)|(?:ما ?|م)(?:اريد|نريد|احتاج|نحتاج|ريد)ه?$")  # right after the name
FABLE_NEXT_ONLY = _set("غير بدل off")  # a no only for the very next word («غير الموديل الى فيبل» is "change the model")
FABLE_LINK = _set("the any more with to for on of it you me us i want need ever again please should going have agent "
                  "اريد نريد احتاج نحتاج ابي اريدك داعي حاجه لازم ضروري اي اكو بعد ابد استخدام استعمال")  # words a no reaches over
FABLE_CUT = _set(", : but and then so because if بس لكن ولكن")  # a new statement starts here
FABLE_WHY = _set("why ليش ليه")
FABLE_PAST = FABLE_WHY | _set("who did منو")  # a question or a complaint about what was done
FABLE_NEW_ASK = re.compile(r"(?:who|why|منو|ليش|ليه) (?:(?!(?:did|does|do|to|you|we|they)\b)\S+ )*?(?:use|have|let|[وف]?خلي?) ")  # ... that ends at an order: "who wrote this use fable"; not "who told you to use fable"
FABLE_SPAN = 8  # words read on each side of the name
FABLE_MENTIONS = 50  # mentions read per message at most (the last ones)
AR_MARKS_RE = re.compile(r"[\u0640\u064b-\u0652\u200e\u200f]")  # tatweel, vowel marks and direction marks: no letters
NOT_TYPED_RE = re.compile(  # text inside a prompt that is not the user's words; a tag left open runs to the end
    r'<pasted_content\b[^>]*?\bid="([^"\n]*)"[^>]*>.*?</pasted_content\s+id="\1"\s*>'  # the closing tag repeats the id: a closing tag in the pasted text ends nothing
    r"|<pasted_content\b[^>]*>.*?(?:</pasted_content\b[^>]*>|\Z)"
    r"|<(system-reminder|task-notification|agent-message|cross-session-message|user-prompt-submit-hook|local-command-stdout|local-command-stderr|bash-stdout|bash-stderr)\b[^>]*>.*?(?:</\2>|\Z)"
    r"|\[SYSTEM NOTIFICATION - NOT USER INPUT\].*\Z", re.S)


def fable_words(text):
    """The user's own words of a message as statements (lists of lower-case words; a comma and a colon are words): pasted text, harness text and
    code (a fence, a code span of several words) left out."""
    t = re.sub(r"```.*?(?:```|\Z)", "\n", NOT_TYPED_RE.sub("\n", str(text or "")), flags=re.S)
    t = re.sub(r"`[^`\n]*`", lambda m: " " if " " in m.group() else m.group(), t)
    t = AR_MARKS_RE.sub("", t).lower().translate(str.maketrans("أإآةى\u2018\u2019،", "اااهي'',"))
    t = re.sub(r"\binstead of\b|\brather than\b", "instead-of", re.sub(r"([,:])", r" \1 ", t))
    return [[w for w in (x.strip("\"'*«»“”[]{}") for x in s.split()) if w] for s in re.split(r"[!?؟;؛\n()—–]+|\.+(?!\w)", t)]


def fable_no(no, between):
    """Does a no (`no`, the word) reach the name over the words `between` them: True, False when another model or a second verb ends it first
    ("don't use opus use fable", «لا تخلي اوبس خلي فيبل»), None when an unknown word leaves it open."""
    used, unknown = bool(FABLE_NO_AR.fullmatch(no)), False
    for k, w in enumerate(between):
        arabic = bool(FABLE_USE_AR.fullmatch(w))
        if FABLE_OTHER_RE.fullmatch(w) or no in FABLE_NEXT_ONLY:
            return False
        if arabic or w in FABLE_USE_EN:
            if used or arabic and (unknown or not k and no in ("لا", "مو", "مش") and not w.startswith("ت")):  # «لا خلي فيبل»: no, let Fable do it
                return False
            used = True
        elif not used and w not in FABLE_LINK:
            unknown = True
    return None if unknown else True


def fable_said(s, i):
    """What statement `s` says with Fable named at word `i`: True asks for it (naming it is enough), False says no, None is only talk: the setting's
    name, a name in backticks, a fable, a question about what was done, or a no that may not reach the name."""
    before = [w[1:] if w[:1] in "وف" and w[1:] in FABLE_NO else w for w in s[max(0, i - FABLE_SPAN):i]]  # «وبدون», «ومو»
    after = [w for w in s[i + 1:i + 1 + FABLE_SPAN] if not re.fullmatch(r"[\d.]+", w)]
    story = before[-1:] == ["a"] and (not after or after[0] in FABLE_CUT or after[0] in ("about", "of", "story", "tale"))
    if story or after[:2] in (["by", "request"], ["is", "too"]):
        return None
    for j in range(len(before) - 1, -1, -1):
        w, between = before[j], before[j + 1:]
        if w in FABLE_CUT or w in FABLE_PAST and any(FABLE_OTHER_RE.fullmatch(x) for x in between):
            break
        if w in ("aren't", "isn't") and FABLE_WHY & set(before[max(0, j - 2):j]):
            break  # why aren't you using it: why not
        if w in FABLE_PAST:
            if FABLE_NEW_ASK.match(" ".join(before[j:]) + " "):
                break
            return None
        if (w in FABLE_NO or FABLE_NO_AR.fullmatch(w)) and not (w == "ما" and j and before[j - 1] in ("بعد", "قبل", "مثل", "كل", "ورا", "وره", "لحد")):  # «بعد ما تخلص»: after you finish
            no = False if FABLE_WHY & set(before[max(0, j - 2):j]) else fable_no(w, between)  # why not
            if no is not False:
                return False if no else None
            break
    if FABLE_NO_AFTER.match(" ".join(after[:1] + after[1:][:next((k for k, w in enumerate(after[1:]) if w in FABLE_CUT), FABLE_SPAN)])):
        return False
    return None if "`" in s[i] else True


def fable_asked(text):
    """Does the user's message ask for Fable: True, False (it says not to use it), None (not named, or only talk: nothing changes). The last
    clear statement wins."""
    named = ((s, i) for s in reversed(fable_words(text)) for i in range(len(s) - 1, -1, -1) if FABLE_RE.fullmatch(s[i]))
    said = (fable_said(s, i) for _, (s, i) in zip(range(FABLE_MENTIONS), named))
    return next((x for x in said if x is not None), None)


FABLE_WF = r"(?:work[- ]?flow|[وفب]?(?:ال)?ورك ?فلو)"  # the workflow's name, singular: workflow, work flow, وركفلو, ورك فلو (attached و ف ب); "workflows" is a remark
FABLE_WF_BEFORE = re.compile(r"(?:^| )" + FABLE_WF + r"$")  # right before the name («وركفلو فيبل», "workflow fable")
FABLE_WF_AFTER = re.compile(r"^" + FABLE_WF + r"(?= |$)")  # right after it ("Fable workflow")
FABLE_TALK = _set("what how explain about شنو شلون اشرح عن")  # a statement that asks about the workflow or talks about it turns nothing on
FABLE_WF_OFF = _set("off disable مو")  # next to the name and the workflow word ("Fable workflow off", «مو ورك فلو فيبل»): it says no to the workflow itself
FABLE_WF_NEAR = 3  # words on each side of the name a FABLE_WF_OFF word negates it from


def fable_wf_named(text):
    """Does the user's message name the Fable workflow itself ("use the Fable workflow", «فيبل وركفلو»): the last clear mention of Fable asks for
    it (fable_said True; it reads a no before the name), the singular workflow word is right before or after it, its statement has no talk word
    (what, how, about …) and no off / disable / مو within FABLE_WF_NEAR words of the name. "with no question box" is no no to the workflow.
    Naming it turns the workflow on with no box (fwf_prompt_note)."""
    named = ((s, i) for s in reversed(fable_words(text)) for i in range(len(s) - 1, -1, -1) if FABLE_RE.fullmatch(s[i]))
    for _, (s, i) in zip(range(FABLE_MENTIONS), named):
        said = fable_said(s, i)
        if said is None:
            continue
        near = FABLE_WF_BEFORE.search(" ".join(s[max(0, i - 2):i])) or FABLE_WF_AFTER.search(" ".join(s[i + 1:i + 3]))
        off = FABLE_WF_OFF & set(s[max(0, i - FABLE_WF_NEAR):i + 1 + FABLE_WF_NEAR])
        return bool(said) and bool(near) and not FABLE_TALK & set(s) and not off
    return False


def fable_hear(st, text, ts):
    """A message the user typed at `ts`: the first one after a receipt (st fable_end) ends the Fable grant, one that names Fable gives it (again),
    one that says not to use it takes it back. Call under the state lock."""
    g = st.get("fable_user")
    if isinstance(g, dict) and (g.get("ts") or 0) <= (st.get("fable_end") or 0) < ts:
        st.pop("fable_user", None)
        st.pop("fable_wf", None)  # the Fable workflow ends with the request it was offered on
    asked = fable_asked(text)
    if asked:
        st["fable_user"] = {"ts": ts, **({"wf": True} if fable_wf_named(text) else {})}  # wf: the user named the workflow (fwf_prompt_note turns it on)
    elif asked is False:
        st.pop("fable_user", None)
        st.pop("fable_wf", None)


FABLE_SCAN_MAX = 8_000_000  # bytes of the transcript one fable_sync reads at most (the newest)


def fable_sync(st, tp):
    """Hear the messages the user typed while a turn ran: they reach Claude as `queued_command` rows of the main transcript, with no prompt hook.
    Reads on from where it stopped (st fable_scan), at first from this turn's start. Call under the state lock; any failure hears nothing."""
    try:
        c = st.get("fable_scan") if isinstance(st.get("fable_scan"), dict) else {}
        at = c.get("at") if c.get("path") == tp else st.get("turn_offset")
        size = transcript_size(tp)
        at = size if at is None or at > size else max(int(at), size - FABLE_SCAN_MAX)
        with open(tp, "rb") as f:
            f.seek(at)
            chunk = f.read(size - at)
        chunk = chunk[:chunk.rfind(b"\n") + 1]  # a row still being written is read next time
        for line in chunk.splitlines():
            if b'"queued_command"' not in line:
                continue
            try:
                r = json.loads(line.decode("utf-8", "replace"))
            except Exception:
                continue
            a = r.get("attachment") if isinstance(r.get("attachment"), dict) else {}
            origin = a.get("origin") if isinstance(a.get("origin"), dict) else {}
            p = a.get("prompt")
            if isinstance(p, list):
                p = "\n".join(str(x.get("text") or "") for x in p if isinstance(x, dict) and x.get("type") == "text")
            if r.get("isSidechain") or a.get("type") != "queued_command" or origin.get("kind") != "human" or not isinstance(p, str):
                continue
            if prompt_kind(p) == "user":
                fable_hear(st, prompt_body(p), entry_ts(r) or entry_ts(a) or time.time())
        st["fable_scan"] = {"path": tp, "at": at + len(chunk)}
    except Exception:
        pass


# The agents the user may ask to run on Fable: every agent their work uses (the user's request passes every setting and block of the plugin).
# Only the background memo agent keeps its fixed cell (Haiku · Low); `Fable by request = off` is the owner's own switch.
FABLE_REQUEST_TYPES = NO_FABLE + ("abofles-analyst", "abofles-planner", "abofles-approver")
FABLE_REQUEST_SIDES = ("Read", "Analyse", "Plan", "Work", "Git", "Scrum", "Verify", "Approve", "Judge", "Explain", "Session") + tuple(REVIEW_SIDES.values())  # the same by the header's side, on any other agent type


def fable_live(data, st):
    """True when the user's Fable request stands in this state. What the user typed while a turn ran is heard first (not for an agent's own call); a
    request of the session's first prompt, made before the session's role was known, is dropped once the app's record says a session wrote that
    prompt. Call under the state lock; the caller saves."""
    sid = data.get("session_id", "")
    if not in_subagent(data):
        fable_sync(st, data.get("transcript_path") or st.get("transcript_path") or "")
    if isinstance(st.get("fable_user"), dict) and st["fable_user"].get("first"):  # asked in the first prompt, before the session's role was known
        st.pop("session_role_at", None)  # ask the app's record now, whenever it was last asked
        if is_sub_session(st, sid):
            st.pop("fable_user")  # the parent session wrote that prompt
            st.pop("fable_wf", None)
        elif st.get("session_role"):
            st["fable_user"].pop("first")
    return isinstance(st.get("fable_user"), dict)


def fable_wf_on(st, cwd):
    """True when the Fable workflow runs this task: `Fable workflow = off` never; it needs the user's Fable request; `on` then always; `suggest`
    once the user took the offer (st fable_wf state "on"; "all" = everything on Fable, no workflow). `Fable by request = off`: never."""
    mode = select_override(cwd, "Fable workflow")
    if mode == "off" or not isinstance(st.get("fable_user"), dict) or not hint_on(cwd, "Fable by request"):  # the owner's switch off: no workflow either
        return False
    if mode == "on":
        return True
    wf = st.get("fable_wf")
    return isinstance(wf, dict) and wf.get("state") == "on"


def fable_wf_now(data):
    """fable_live and fable_wf_on for an Agent call, under the state lock: True when the Fable workflow runs this call's task. Any error: False."""
    sid = data.get("session_id", "")
    try:
        cwd = project_root(data, load_state(sid))
        if select_override(cwd, "Fable workflow") == "off" or not hint_on(cwd, "Fable by request"):
            return False  # switched off: no transcript read, no state write
        with state_lock(sid):
            st = load_state(sid)
            on = fable_live(data, st) and fable_wf_on(st, project_root(data, st))
            if st:
                save_state(sid, st)
            return on
    except Exception:
        return False


def fable_granted(data, stype, hside):
    """True when the user asked for Fable in their own message (`Fable by request = on`) and this agent is one their work uses (any side; never the
    memo agent). The grant only permits Fable: the model and the effort stay the call's."""
    name = (stype or "").split(":")[-1]
    if is_memo_agent(stype) or not (name in FABLE_REQUEST_TYPES if name.startswith("abofles-") else not hside or hside in FABLE_REQUEST_SIDES):  # another type with no header: any agent of the work
        return False
    sid = data.get("session_id", "")
    try:
        with state_lock(sid):
            st = load_state(sid)
            if not hint_on(project_root(data, st), "Fable by request"):
                return False
            live = fable_live(data, st)
            if st:
                save_state(sid, st)
            return live
    except Exception:
        return False


def fable_grant_live(st, cwd):
    """The user's Fable request stands and `Fable by request` is on — for a gate that holds the state already (start_session, the guide)."""
    try:
        return isinstance(st.get("fable_user"), dict) and hint_on(cwd, "Fable by request")
    except Exception:
        return False


def user_prompt_checkup(prompt):
    """The User prompt checkup: short problems of a risky change ask of the user's (a change verb and a risk word) — it names no file
    or component, or says no end state. [] for any other prompt (a question, a slash command, a notification, under 6 words) or a full one."""
    try:
        text = str(prompt or "").strip()
        if not text or text.startswith(("<", "/")) or "task-notification" in text[:200] or len(text.split()) < 6:
            return []
        if not (USER_CHANGE_RE.search(text) and USER_RISK_RE.search(text)):
            return []
        out = []
        if not USER_NAMED_RE.search(text):
            out.append("names no file or component")
        if not (PROMPT_DONE_RE.search(text) or USER_DONE_AR_RE.search(text)):
            out.append("says no end state")
        return out
    except Exception:
        return []


def user_checkup_note(problems):
    return ("abofles: user prompt checkup — a risky change ask " + " and ".join(problems) + ". Find the missing part in the repo first "
            "(a Read agent); if the repo cannot answer, ask the user one question through the question gate. Do not refuse the task.")


def pane_checkup(st):
    """The Prompt checkup counts for the pane: {"agent", "user", "denied": int, "last": {"kind", "problems", "at"} or None}. Never raises."""
    try:
        c = st.get("checkup") if isinstance(st.get("checkup"), dict) else {}
        last = c.get("last") if isinstance(c.get("last"), dict) else None
        return {"agent": int(c.get("agent") or 0), "user": int(c.get("user") or 0), "denied": int(c.get("denied") or 0), "last": last}
    except Exception:
        return {"agent": 0, "user": 0, "denied": 0, "last": None}


def checkup_count(st, kind, problems, denied=False):
    """Count one checkup hit (`kind` = "agent" | "user") in the session state, and in the pane payload when there is one. Call under
    the state lock; the caller saves. Never raises."""
    try:
        c = pane_checkup(st)
        c[kind] = c.get(kind, 0) + 1
        if denied:
            c["denied"] += 1
        c["last"] = {"kind": kind, "problems": [str(p) for p in problems], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        st["checkup"] = c
        if isinstance(st.get("pane"), dict):
            st["pane"]["checkup"] = c
    except Exception:
        pass


def route_cell(ti, cwd, wf=None):
    """(cell `model·effort`, source) of an Agent call's topic and side at its tier — source `project` when the project's `Topic / Side` line
    set it, else topic_cells' (`topic` / `base`) — or None: no header topic in the index, or a side with no matrix cell (gate, reviewer)."""
    topic, side, tier = parse_header(ti.get("prompt") or "")
    if not topic or side not in ("Read", "Analyse", "Plan", "Work", "Git", "Scrum", "Verify", "Approve"):
        return None
    side = "Analyse" if side == "Approve" else side  # the Fable workflow's Approve takes the topic's Analyse cell (its effort)
    wf = wf or workflow_table()
    info = (wf.get("topics") or {}).get(topic)
    if not info:
        return None
    t = tier or info.get("tier") or 2
    follow = side in ("Git", "Scrum")  # the Git and Scrum agents follow the work up: the economy Work cell in both matrices
    ov = override_value(cwd, f"{topic} / {side}") or (override_value(cwd, f"{topic} / Work") if follow else None)
    if ov:
        return ov.replace("·", "·"), "project"
    cell, _, src = topic_cells(info, t, wf, cwd, economy=True if follow else None)["Work" if follow else side]
    return cell, src


def topic_note(ti, cwd, sid, user=False):
    """A one-line note when the prompt header names a topic that is not in the index (with the nearest ones), or starts a
    model above the topic's cell on the first agent of that topic and side in this task (an escalation re-runs a side: silent).
    Advice only — the cell may be above by a Scope or Project Override modifier the hook cannot see. `user`: the call carries a `User:` modifier, so
    the model above the cell is what the user asked for and gets no note."""
    topic, side, tier = parse_header(ti.get("prompt") or "")
    if not topic or side not in ("Read", "Analyse", "Plan", "Work", "Git", "Scrum", "Verify"):
        return None
    wf = workflow_table()
    topics = wf.get("topics") or {}
    if not topics:
        return None
    info = topics.get(topic)
    if not info:
        if similar(topic, "Unit Test", 0.99) or topic.lower().startswith("unit test"):
            return None  # the test suite's placeholder topic
        near = topic_matches(topic, wf, 3)
        names = "; ".join(f"{n} (T{i.get('tier')})" for _, n, i in near) or "none"
        return f"abofles: topic `{topic}` is not in the index — nearest: {names}. Use the index name in the header (`scripts/topic.py find \"<ask>\"`)."
    model = (ti.get("model") or "").lower()
    effort = (ti.get("effort") or "").lower()
    t = tier or info.get("tier") or 2
    cell = route_cell(ti, cwd, wf)[0]
    cm, ce = (cell.replace("·", "·").split("·") + [""])[:2]
    cm, ce = cm.strip().lower(), ce.strip().lower()
    if user or cm not in PRICE or model not in PRICE:
        return None
    if PRICE[model] <= PRICE[cm]:
        return None
    try:
        rows = [r for r in ledger_rows(sid) if topic_norm(r.get("topic")) == topic_norm(topic) and r.get("side") == side and (r.get("ts") or 0) >= (load_state(sid).get("task_started") or 0)]
    except Exception:
        rows = []
    if rows:
        return None  # a re-run of the same side: escalation, not a leak
    return (f"abofles: {topic} / {side} at T{t} is {cell}; this agent runs {model}·{effort} ({PRICE[model] * EFFORT.get(effort, 1) / (PRICE[cm] * EFFORT.get(ce, 1)):.0f}× the cell). "
            f"Fine with a modifier on the route line (`User:`, `Scope`, `Project Override`); otherwise restart at the cell.")


