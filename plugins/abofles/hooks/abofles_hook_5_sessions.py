# ── Sub-session routing (docs/sub-session-routing.md): the desktop app's start_session gets a Session cell, a gate and a cap ──
SESSION_TOOL = "mcp__ccd_session__start_session"
SESSION_CELL = {1: ("sonnet", "medium"), 2: ("sonnet", "medium"), 3: ("opus", "medium"), 4: ("opus", "high")}  # a sub session orchestrates its own agents: routed by its task's tier, the same column under both matrices; never Fable
MODEL_ID = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-6", "opus": "claude-opus-5-6", "fable": "claude-fable-5-2"}  # the ids start_session and set_session_model take
MODEL_RANK = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}
EFFORT_RANK = {"low": 1, "medium": 2, "high": 3, "xhigh": 4, "max": 5}
SESSION_ROW = "open"  # a Session ledger row's status while the sub session is not archived (it may be idle): no reader of `pending` (background_running, pending_count, Parallel, the Stop hook, the guide) sees it; `done` once archived
SESSION_ROW_OLD = ("open", "running")  # `running`: the word rows written before 2.9.0's release carry
SUB_SESSIONS_KEPT = 50  # starts kept in the state: the cap's fallback count when the app's records cannot be read
SUB_SESSION_TTL = 24 * 3600  # a recorded start with no readable app record leaves the fallback count after this


def parse_session_header(prompt):
    """(topic, tier, rest of the line) of a start_session brief's first line `abofles: <Topic> / Session · T<tier>[ · modifiers]`, else None."""
    first = (prompt or "").lstrip().splitlines()[0] if (prompt or "").strip() else ""
    m = re.match(r"\s*abofles:\s*(.+?)\s*/\s*Session\b(.*)$", first, re.I)
    if not m:
        return None
    t = re.search(r"\bT([1-4])\b", m.group(2))
    return m.group(1).strip(), (int(t.group(1)) if t else None), m.group(2)


def session_effort_word(e):
    e = str(e or "").strip().lower()
    return "xhigh" if e == "extra" else e


def session_cell(cwd, topic, tier, header=""):
    """(model, effort, source) a sub session of this topic and tier runs on: `User: <Model> · <Effort>` on the brief's header line >
    `<Topic> / Session = model·effort` > `Sub session = model·effort` > the Session cell of the tier (5.1)."""
    um = re.search(r"\bUser:\s*(.+)$", header or "", re.I)
    if um:
        parts = [x.strip() for x in um.group(1).split("·")]
        pk = pick_of(" · ".join(parts[:2])) or pick_of(parts[0])
        if pk:
            return pk[0], pk[1], "User"
    if cwd and topic:
        pk = pick_of(override_value(cwd, f"{topic} / Session"))
        if pk:
            return pk[0], pk[1], f"{topic} / Session"
    pk = pick_of(override_value(cwd, "Sub session")) if cwd else None
    if pk:
        return pk[0], pk[1], "Sub session"
    m, e = SESSION_CELL.get(tier or 2, SESSION_CELL[2])
    return m, e, "Session cell"


def caller_setting(st, sid=""):
    """(model, effort) of the session calling start_session: the state's, a part unknown there from its own app record (None when unknown)."""
    mm, me = st.get("main_model"), st.get("effort")
    if sid and (mm not in MODEL_RANK or me not in EFFORT_RANK):
        try:
            rec = app_session_record(sid) or own_app_record(sid) or {}
        except Exception:
            rec = {}
        mm = mm if mm in MODEL_RANK else alias_of(str(rec.get("model") or ""))
        me = me if me in EFFORT_RANK else session_effort_word(rec.get("effort"))
    return mm, me


def session_ceiling(cell, st, sid="", main=None):
    """(model, effort, capped) a start can get: the app ignores a model or effort above the caller's, so a cell above the caller's
    own setting is held at it (per part). `main`: the caller's (model, effort), else caller_setting (the state, then its app record).
    The caller's setting unknown: the cell as it is."""
    m, e = cell
    mm, me = main if main else caller_setting(st, sid)
    capped = False
    if mm in MODEL_RANK and MODEL_RANK.get(m, 0) > MODEL_RANK[mm]:
        m, capped = mm, True
    if me in EFFORT_RANK and EFFORT_RANK.get(e, 0) > EFFORT_RANK[me]:
        e, capped = me, True
    return m, e, capped


def session_route(cwd, st, ti, sid=""):
    """Everything the gate and the after-start step need from a start_session call: header, topic, tier, cell, the setting it may run on."""
    prompt = str(ti.get("prompt") or "")
    h = parse_session_header(prompt)
    if not h:
        return None
    topic, tier, rest = h
    if not tier:
        info = (workflow_table().get("topics") or {}).get(topic) or {}
        tier = info.get("tier") or 2
    cm, ce, src = session_cell(cwd, topic, tier, rest)
    main = caller_setting(st, sid)
    rm, re_, capped = session_ceiling((cm, ce), st, main=main)
    return {"topic": topic, "tier": tier, "cell": (cm, ce), "src": src, "need": (rm, re_), "capped": capped, "main": main}


def sub_session_cap(cwd):
    """`- Sub sessions = N | off` (default 3): open sub sessions one session may have; None = no cap (off, none); 0 = no sub session allowed."""
    w = first_word(override_value(cwd, "Sub sessions") if cwd else None)
    if w == "0" or re.fullmatch(r"0+", w or ""):
        return 0
    if w in OFF_WORDS:
        return None
    m = re.match(r"\d+", w)
    return int(m.group(0)) if m else int(OVERRIDE_KEYS["Sub sessions"]["default"])


def session_routing(cwd):
    return select_override(cwd, "Session routing") if cwd else "on"


def gate_model(v):
    """The alias a start_session `model` names at the gate: a bare alias, a MODEL_ID value or another priced id of that alias
    (`claude-fable-5-1` and `claude-fable-5-2` both name `fable`), else None (`claude-opus-4-1` is no opus)."""
    m = str(v or "").strip().lower()
    if m in MODEL_ID:
        return m
    return next((a for a, i in MODEL_ID.items() if i == m), None) or (alias_of(m) if m in GATE_IDS else None)


def app_records(needle=None):
    """[record] of every app session record (all APP_SESSION_DIRS) whose bytes hold `needle`, or None when no records folder can be read."""
    out, seen = [], False
    nb = needle.encode() if needle else None
    for base in APP_SESSION_DIRS:
        try:
            if not Path(base).is_dir():
                continue
            files = list(Path(base).glob("*/*/local_*.json"))
        except OSError:
            continue
        seen = True
        for f in files:
            try:
                raw = f.read_bytes()
                if nb and nb not in raw:
                    continue
                d = json.loads(raw)
            except (OSError, ValueError):
                continue
            if isinstance(d, dict):
                out.append(d)
    return out if seen else None


def app_record_of(local_id):
    """The app record named `<local_id>.json` (a session another one started), or None."""
    if not re.fullmatch(r"local_[A-Za-z0-9_-]+", local_id or ""):
        return None
    for base in APP_SESSION_DIRS:
        try:
            for f in Path(base).glob(f"*/*/{local_id}.json"):
                d = json.loads(f.read_bytes())
                if isinstance(d, dict):
                    return d
        except (OSError, ValueError):
            continue
    return None


def own_app_record(sid):
    """This session's app record searched in every record (no APP_RECORDS_READ limit): the limited newest-first search missed it. None when not found."""
    for d in app_records(sid) or ():
        if d.get("cliSessionId") == sid or sid in (d.get("priorCliSessionIds") or []):
            return d
    return None


def live_sub_starts(st, now=None):
    """[name] of the starts this session recorded that may still be open: the cap's fallback count when the records cannot be read. Each start
    with a readable app record leaves once that record says archived; one with no readable record leaves after SUB_SESSION_TTL (fail open).
    The state's list shrinks with it."""
    now = int(now or time.time())
    keep = []
    for x in st.get("sub_sessions") or []:
        if not isinstance(x, dict) or x.get("closed"):
            continue
        rec = app_record_of(x.get("id"))
        if rec is not None:
            if rec.get("isArchived"):
                continue
        elif now - int(x.get("ts") or 0) > SUB_SESSION_TTL:
            continue
        keep.append(x)
    st["sub_sessions"] = keep
    return [x.get("name") or x.get("id") for x in keep]


def open_sub_sessions(sid, st, detail=False):
    """([name], [archived local id]) of the sub sessions this session started, from the app's records: `spawnedFrom.sessionId` = this
    session's own `local_…` id (its record: cliSessionId = sid). None when the records cannot be read or this session has none.
    `detail` (the close check): each open one as {name, id, cwd, branch} instead of its name — its folder and branch from its record."""
    me = st.get("local_id")
    if not me:
        rec = app_session_record(sid) or own_app_record(sid)
        me = (rec or {}).get("sessionId") if isinstance((rec or {}).get("sessionId"), str) else None
        if not me:
            return None
        st["local_id"] = me
    recs = app_records(me)
    if recs is None:
        return None
    names, gone = [], []
    for d in recs:
        sf = d.get("spawnedFrom")
        if not isinstance(sf, dict) or sf.get("sessionId") != me:
            continue
        if d.get("isArchived"):
            gone.append(d.get("sessionId"))
        else:
            name = str(sf.get("name") or d.get("title") or sf.get("title") or d.get("sessionId") or "?")
            if detail:
                wb = [b for b in (d.get("writtenBranches") or []) if isinstance(b, str) and b]
                br = d.get("branch") if isinstance(d.get("branch"), str) and d.get("branch") else (wb[-1] if wb else "")
                names.append({"name": name, "id": d.get("sessionId") or "", "cwd": d.get("cwd") if isinstance(d.get("cwd"), str) else "", "branch": br})
            else:
                names.append(name)
    return names, gone


def close_session_rows(sid, done_ids):
    """Session ledger rows of archived sub sessions go `done` (closed_by archived). Best effort; caller holds the state lock."""
    done_ids = {x for x in done_ids or () if x}
    if not done_ids:
        return False
    rows = ledger_rows(sid)
    hit = False
    for r in rows:
        if r.get("side") == "Session" and r.get("status") in SESSION_ROW_OLD and r.get("agent_id") in done_ids:
            r["status"], r["closed_by"], r["completed_ts"] = "done", "archived", int(time.time())
            hit = True
    if hit:
        write_rows(ledger_path(sid), rows)
    return hit


def close_archived_sessions(sid, st, every=60):
    """At a prompt: the open Session rows whose app record now says archived are closed (at most once a minute)."""
    now = int(time.time())
    if now - (st.get("sub_check_at") or 0) < every:
        return
    st["sub_check_at"] = now
    ids = [r.get("agent_id") for r in ledger_rows(sid) if r.get("side") == "Session" and r.get("status") in SESSION_ROW_OLD]
    if ids:
        close_session_rows(sid, [i for i in ids if (app_record_of(i) or {}).get("isArchived")])


def session_note(text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}, ensure_ascii=False))
    sys.exit(0)


def session_pre(data):
    """PreToolUse on start_session: the cap (`Sub sessions`, open = not archived, also under abofles:skip), then the routing gate
    (`Session routing`): a fresh local start must carry the Session cell's model and effort, held at the main session's own setting
    (the app's ceiling). No header or abofles:skip: one note. A card (offer, own_initiative) starts nothing: no count, header only.
    Fork, proposal_id and cloud take no model: allowed (cloud: a note). From a subagent: the same cap and refusal, none of the notes
    (they are the main session's). Any failure allows the start and says nothing."""
    if data.get("tool_name") != SESSION_TOOL:
        return
    sub = in_subagent(data)
    say = (lambda text: None) if sub else session_note  # a note would reach the subagent, not the main session
    ti = data.get("tool_input") or {}
    sid = data.get("session_id", "")
    prompt = str(ti.get("prompt") or "")
    card = str(ti.get("initiation") or "").lower() in ("offer", "own_initiative") and not ti.get("proposal_id")
    skip = prompt.lstrip().startswith("abofles:skip")
    with state_lock(sid):
        st = load_state(sid)
        cwd = project_root(data, st)
        if not sub:
            remember_transcript(data, st)
        refresh_main_model(data, st)
        mode = session_routing(cwd)
        route = None if skip else session_route(cwd, st, ti, sid)
        cap = None if card else sub_session_cap(cwd)
        live = None
        if cap:
            try:
                found = open_sub_sessions(sid, st)
            except Exception:
                found = None
            if found is not None:
                live = found[0]
                close_session_rows(sid, found[1])
                gone = set(found[1])
                st["sub_sessions"] = [x for x in st.get("sub_sessions") or [] if isinstance(x, dict) and x.get("id") not in gone]
            else:
                try:
                    live = live_sub_starts(st)  # unreadable records: the starts this session recorded, shrinking
                except Exception:
                    live = None
        save_state(sid, st)
    if cap == 0:
        deny("abofles: `Sub sessions = 0` allows none — this project starts no sub session. Set `- Sub sessions = N` (open at once) or `off` (no cap) to allow them.")
    if cap and live is not None and len(live) >= cap:
        deny(f"abofles: {len(live)} sub session{'s' if len(live) != 1 else ''} open ({', '.join(live)}) — the cap is {cap} (Sub sessions). "
             "Archive one that is done (only on the user's yes), or raise the cap (`- Sub sessions = N | off`).")
    if mode == "off":
        return
    if (card or ti.get("proposal_id")) and not prompt.strip():
        return  # a card starts nothing; a card's proposal_id start carries no brief (its header was kept with the card)
    if skip or not route:
        if skip:
            return say("abofles: abofles:skip start_session — no routing and no ledger row; the Sub sessions cap still applies.")
        return say("abofles: this start_session brief has no `abofles: <Topic> / Session · T<n>` first line — the sub session is not routed "
                            "(it inherits this session's model and effort) and gets no ledger row. For coding, design or marketing work, put the header first; "
                            "for this one, the after-start step cannot route it either, so name the task's topic and tier to the user, or ask to restart it with the header.")
    need_m, need_e = route["need"]
    tn = f"{route['src']}, {tier_name(route['tier'])}"
    cap_txt = f" · Capped: main is {label(*route['main'])}" if route["capped"] else ""
    line = f"🪟 `Session` → **{route['topic']}** · {label(need_m, need_e)} · {tier_name(route['tier'])}{cap_txt}"
    if card:
        return
    if str(ti.get("target") or "").lower() == "cloud":
        return say("abofles: a cloud sub session takes no model or effort — the routing cannot apply to it (its Session cell would be "
                            f"{label(*route['cell'])}). Route line: `{line}`")
    if ti.get("proposal_id") or str(ti.get("context") or "fresh").lower() == "fork":
        return  # no model on these: the after-start step brings the session down to its cell
    got_m, got_e = gate_model(ti.get("model")), session_effort_word(ti.get("effort"))  # exact ids or bare aliases only
    if got_m == need_m and got_e == need_e:
        return say(f"abofles: print this route line now, exactly: `{line}`") if route["capped"] else None
    if got_m == "fable" and got_e == need_e and fable_grant_live(st, cwd):  # the user asked for Fable in their own message: it passes the Session cell
        return say(f"abofles: print this route line now: `{line.replace(label(need_m, need_e), label('fable', need_e), 1)} · User: {label('fable')}`")
    reason = (f"abofles: start_session needs model {MODEL_ID.get(need_m, need_m)} and effort {need_e} ({tn}){cap_txt}; "
              f"this call has model={ti.get('model') or 'missing'}, effort={ti.get('effort') or 'missing'}. "
              f"Print the route line `{line}` and start it again with both. To leave a start unrouted, begin the prompt with `abofles:skip`.")
    if mode == "warn":
        return say(reason.replace("abofles: start_session needs", "abofles: (Session routing = warn) start_session should carry", 1))
    deny(reason)


def session_setting(ti, new_id, st):
    """(model, effort, source) the started sub session runs on: the call's model and effort, else its app record's, else the main session's own."""
    m, e = alias_of(str(ti.get("model") or "")), session_effort_word(ti.get("effort"))
    if m and e in EFFORT_RANK:
        return m, e, "call"
    rec = app_record_of(new_id) or {}
    rm, rx = alias_of(str(rec.get("model") or "")), session_effort_word(rec.get("effort"))
    m, e = m or rm, e if e in EFFORT_RANK else rx if rx in EFFORT_RANK else ""
    if m and e:
        return m, e, "record"
    return m or st.get("main_model"), e or st.get("effort"), "inherited"


def session_post(data):
    """PostToolUse on start_session: a started session (`session_id: local_…` in the result) gets one ledger row, side `Session`, status
    `open` until it is archived, then `done` (no agent: no budget, slot, Parallel or receipt), and is kept in the state for the cap's fallback count. A setting above its
    cell: hand the model the set_session_model / set_session_effort line; held below by the app's ceiling: a line for the user. A card's
    header is kept by its task id, so a later proposal_id start is routed. The row is written in every `Session routing` mode (off: no line);
    a start from a subagent gets its row and no line; a cloud start gets no line (it takes no model). Fails open, silent."""
    if data.get("tool_name") != SESSION_TOOL:
        return
    sub = in_subagent(data)
    ti = data.get("tool_input") or {}
    sid = data.get("session_id", "")
    resp = data.get("tool_response")
    text = response_text(resp)
    new_id = (resp.get("session_id") or resp.get("sessionId")) if isinstance(resp, dict) else None
    if not new_id:
        m = re.search(r"session_id[\"']?\s*[:=]\s*[\"']?(local_[A-Za-z0-9_-]+)", text)
        new_id = m.group(1) if m else None
    nm = re.search(r"\bname[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9_.-]+)", text)
    name = str(ti.get("name") or "").strip() or (nm.group(1) if nm else "") or str(ti.get("title") or "")[:40]
    msg = None
    with state_lock(sid):
        st = load_state(sid)
        cwd = project_root(data, st)
        refresh_main_model(data, st)
        mode = session_routing(cwd)
        route = session_route(cwd, st, ti, sid) if not str(ti.get("prompt") or "").lstrip().startswith("abofles:skip") else None
        cards = st.get("session_cards") or {}
        if not new_id:
            tk = re.search(r"task_id[\"']?\s*[:=]\s*[\"']?(task_[A-Za-z0-9_-]+)", text)
            if tk and route:  # a proposal card: nothing started; its route waits for the proposal_id start
                cards[tk.group(1)] = {"prompt": (str(ti.get("prompt") or "").lstrip().splitlines() or [""])[0][:300], "title": str(ti.get("title") or "")[:80],
                                      "name": str(ti.get("name") or ""), "ts": int(time.time())}
                st["session_cards"] = dict(list(cards.items())[-20:])
                save_state(sid, st)
            return
        card = cards.pop(str(ti.get("proposal_id") or ""), None) if ti.get("proposal_id") else None
        if card and not route:  # the brief sent with proposal_id has no header: the one kept with the card
            route = session_route(cwd, st, {"prompt": card.get("prompt") or ""}, sid)
        if card:
            name = name if ti.get("name") else (card.get("name") or name or card.get("title", "")[:40])
            st["session_cards"] = cards
        title = str(ti.get("title") or (card or {}).get("title") or "")
        subs = [x for x in st.get("sub_sessions") or [] if isinstance(x, dict) and x.get("id") != new_id]
        st["sub_sessions"] = (subs + [{"id": new_id, "name": name or new_id, "ts": int(time.time())}])[-SUB_SESSIONS_KEPT:]
        if route:
            sm, se, how = session_setting({} if (ti.get("proposal_id") or str(ti.get("context") or "").lower() == "fork") else ti, new_id, st)
            prompt = str(ti.get("prompt") or "")
            task_line = next((l.strip() for l in prompt.splitlines()[1:] if l.strip()), "")
            row = {"ts": int(time.time()), "session": sid, "cwd": data.get("cwd", ""), "agent_id": new_id, "topic": route["topic"], "side": "Session",
                   "tier": route["tier"], "model": sm, "effort": se, "agent": "session", "description": title[:80], "name": name or None,
                   "status": SESSION_ROW, "confidence": None, "setting": how}
            if task_line:
                row["task"] = clip(task_line, 140)
            try:
                private_dir(LEDGER_DIR)
                with open(ledger_path(sid), "a") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            except Exception:
                pass
            nm_, ne_ = route["need"]
            above = sm in MODEL_RANK and se in EFFORT_RANK and (MODEL_RANK[sm] > MODEL_RANK.get(nm_, 9) and not (sm == "fable" and fable_grant_live(st, cwd)) or EFFORT_RANK[se] > EFFORT_RANK.get(ne_, 9))  # the user's Fable request passes the cell's model
            if mode == "off" or sub or str(ti.get("target") or "").lower() == "cloud":
                pass  # the row only: routing off, a subagent's start (the line is the main session's), a cloud start (no model to set)
            elif above:
                msg = (f"abofles: the sub session {name or new_id} runs on {label(sm, se)}; its cell is {label(nm_, ne_)}. "
                       f"Call set_session_model ({MODEL_ID.get(nm_, nm_)}) and set_session_effort ({ne_}) on {new_id} now.")
            elif route["capped"] and (sm, se) == (nm_, ne_) and route["need"] != route["cell"]:
                msg = (f"abofles: tell the user in one line: the sub session {name or new_id} runs on {label(sm, se)}; its cell is {label(*route['cell'])} "
                       f"(this session's own setting is the app's ceiling) — say \"raise it\" to ask the app (set_session_model / set_session_effort ask the user).")
            if mode == "warn" and msg and above:
                msg = msg.replace(" now.", " (Session routing = warn: advice).")
        refresh_pane(cwd, st, sid)
        save_state(sid, st)
    if msg:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}, ensure_ascii=False))


def sub_route_of(prompt, cwd, sid=""):
    """Inside a sub session, at its first prompt: {topic, tier, model, effort, src, cell, capped} from the brief's header, or None. model and
    effort are the setting it may run on: the cell held at the parent session's own setting (its app record; the app's ceiling)."""
    h = parse_session_header(prompt)
    if not h:
        return None
    topic, tier, rest = h
    tier = tier or ((workflow_table().get("topics") or {}).get(topic) or {}).get("tier") or 2
    m, e, src = session_cell(cwd, topic, tier, rest)
    rm, re_, capped = m, e, False
    try:
        parent = (app_session_record(sid) or {}).get("spawnedFrom") if sid else None
        prec = app_record_of(parent.get("sessionId")) if isinstance(parent, dict) else None
        if prec:
            rm, re_, capped = session_ceiling((m, e), {}, main=(alias_of(str(prec.get("model") or "")), session_effort_word(prec.get("effort"))))
    except Exception:
        rm, re_, capped = m, e, False
    return {"topic": topic, "tier": tier, "model": rm, "effort": re_, "src": src, "cell": [m, e], "capped": capped}


def parse_header(prompt):
    """First line `abofles: <Topic> / <Side> · T<tier>` written by the skill. Side is a full word (Read, Analyse, Plan, Work, Verify); old one-letter codes still parse."""
    sides = "|".join(["Read", "Analyse", "Analyze", "Plan", "Work", "Git", "Scrum", "Verify", "Approve", "Judge", "Explain", *REVIEW_SIDES.values()])  # every reviewer tag parses
    m = re.match(r"\s*abofles:\s*(.+?)\s*/\s*(" + sides + r"|[RAPWVJE])\b(.*)$", prompt.splitlines()[0] if prompt else "", re.I)
    if not m:
        return None, None, None
    side = m.group(2)
    canon = {w.lower(): w for w in list(SIDE_FULL.values()) + list(REVIEW_SIDES.values()) + ["Git", "Scrum", "Approve"]}
    side = SIDE_FULL.get(side.upper()) if len(side) == 1 else canon.get(side.lower().replace("analyze", "analyse"), side.capitalize())
    t = re.search(r"\bT([1-4])\b", m.group(3), re.I)  # a T# anywhere after the side: `· T4`, `· Critical (T4)`, `· T3 · Scope …`
    return m.group(1).strip(), side, (int(t.group(1)) if t else None)


def topic_tier(cwd, topic, wf=None):
    """The tier of an index topic (a near name matches too), the project's `Topic: Name = T#` applied as the topic lookup does; None
    for a topic not in the index. The review gate's tier when an agent's header names no T#."""
    topics = (wf or workflow_table()).get("topics") or {}
    name = topic if topic in topics else next((k for k in topics if topic and similar(k, topic, 0.85)), None)
    if not name:
        return None
    v = override_value(cwd, f"Topic: {name}") if cwd else None
    m = re.match(r"\s*T?([1-4])\s*$", v or "", re.I)
    return int(m.group(1)) if m else (topics[name].get("tier") or None)


def response_text(resp):
    if resp is None:
        return ""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        for k in ("content", "result", "output", "text"):
            if k in resp:
                return response_text(resp[k])
        return json.dumps(resp)
    if isinstance(resp, list):
        return "\n".join(response_text(x) for x in resp)
    return str(resp)


def reply_text(resp):
    """response_text for an Agent tool_response: a dict with a `content` list drops its first `harnessNoteCount` blocks,
    its last `harnessTailCount` blocks and any block starting `[harness:` — the harness's own notes are not the agent's reply."""
    if isinstance(resp, dict) and isinstance(resp.get("content"), list):
        blocks = list(resp["content"])
        try:
            head, tail = int(resp.get("harnessNoteCount") or 0), int(resp.get("harnessTailCount") or 0)
        except (TypeError, ValueError):
            head = tail = 0
        blocks = blocks[max(0, head):]
        if tail > 0:
            blocks = blocks[:-tail] if tail < len(blocks) else []
        blocks = [b for b in blocks if not response_text(b).lstrip().startswith("[harness:")]
        return response_text(blocks)
    return response_text(resp)


HEADER_RE = re.compile(r"^[ \t]*(STATUS|VERDICT|EXPLAIN):", re.M)


def has_header(text):
    """True when a line of the text starts with STATUS:, VERDICT: or EXPLAIN: — the mark of an agent's real report (a stub like "Understood" has none)."""
    return bool(HEADER_RE.search(text or ""))


def tail_section(text, names):
    """Text from the first of the named sections (GAPS:, LEFT:, ...) to the end."""
    m = re.search(r"^\s*(" + "|".join(names) + r"):", text, re.M)
    return text[m.start():] if m else ""


SIDES = ("reader", "analyst", "planner", "worker", "git", "scrum", "verifier", "approver", "judge", "explainer")  # approver: the Fable workflow's Approve
LAST_SECTION = {"reader": "GAPS", "analyst": "RECOMMENDATION", "planner": "OPEN", "worker": "LEFT", "git": "LEFT", "scrum": "LEFT", "verifier": "NOTE", "approver": "NOTE", "judge": "EXPLAIN", "explainer": "EXPLAIN"}
LAST_SECTION.update({k: "NOTE" for k in REVIEW_SIDES})  # a reviewer replies in the verifier's format


SIDE_WORD = {"reader": "Read", "analyst": "Analyse", "planner": "Plan", "worker": "Work", "git": "Git", "scrum": "Scrum", "verifier": "Verify", "approver": "Approve", "judge": "Judge", "explainer": "Explain", **REVIEW_SIDES}


def side_of(stype, prompt=""):
    """(kind, word) of an agent. An abofles-* type names its side; any other type (project agent, general-purpose) has only the prompt header's side."""
    s = stype or ""
    if s.startswith(("abofles:", "abofles-")):
        k = next((k for k in REVIEW_SIDES if s.endswith("-" + k)), "") or next((k for k in SIDES if k in s), "")
    else:
        word = parse_header(prompt or "")[1]
        k = next((k for k, w in SIDE_WORD.items() if w == word), "")
    return k, SIDE_WORD.get(k, "?")


# An absolute folder's start: POSIX `/`, a Windows drive (`C:\` or `C:/`) or a UNC share (`\\server\share` or `//server/share`).
ABS_DIR = r"(?:[A-Za-z]:[\\/]|[\\/]{2}[^\\/\s\"'`]+[\\/]|/)"


def dir_depth(d):
    """Folders below the root: `/a/b/c`, `C:\\a\\b\\c` and `\\\\srv\\share\\a\\b\\c` are all 3 (a UNC share is a root, like a drive)."""
    n = d.replace("\\", "/")
    return n.count("/") - (3 if n.startswith("//") else 0)


def prompt_dirs(prompt):
    """Absolute folders the agent prompt names (`Working tree: /…/worktree`): a reader working there cites paths
    relative to them, not to the session's project root. Found bare, in quotes or backticks, and across spaces
    (`/…/my proj/wt`: an unquoted match grows one word at a time while the longer path is a folder)."""
    text = prompt or ""
    found = []  # (position, dir)
    for m in re.finditer(r"""["'`](""" + ABS_DIR + r"""[^"'`\n]+)["'`]""", text):
        found.append((m.start(1), m.group(1).strip().rstrip("/\\.")))
    # Not inside a word, nor the `/x` of a drive path `C:/x` (matched whole from its letter); `Working tree:/a/b/c` counts.
    for m in re.finditer(r"(?<![\w.])(?<!(?<![\w/])[A-Za-z]:)(" + ABS_DIR + r"(?:[\w.~\-]+[\\/])*[\w.~\-]+)", text):
        cur, end, best = m.group(1), m.end(), m.group(1).rstrip(".")
        for _ in range(6):
            nxt = re.match(r" ([\w.~\-()]+(?:[\\/][\w.~\-()]+)*)", text[end:])  # `C:\Program Files (x86)\a` grows through the parentheses
            if not nxt:
                break
            cur, end = cur + " " + nxt.group(1), end + nxt.end()
            if os.path.isdir(cur.rstrip(".")):
                best = cur.rstrip(".")
        found.append((m.start(1), best))
    out = []
    for _, d in sorted(found):
        if d not in out and dir_depth(d) >= 3 and os.path.isdir(d):
            out.append(d)
        if len(out) >= 5:
            break
    return out


def resolve_cited(cwd, rel, extra=()):
    """A cited repo-relative path, looked up from cwd, then its parents (3 levels) and its first-level folders — a
    workspace holds several repos and the agent may cite paths from another one's root. Returns the file or None."""
    if not rel:
        return None
    if os.path.isabs(rel):
        return rel if os.path.exists(rel) else None
    if "..." in rel or "…" in rel:
        return "abbreviated"  # `.../Handler.cs` — a shortened repeat of a path cited in full above, not a claim
    bases = [*extra, cwd or os.getcwd()]
    here = Path(cwd or os.getcwd())
    bases += [str(x) for x in list(here.parents)[:3]]
    try:
        subs = [d for d in here.iterdir() if d.is_dir() and not d.name.startswith(".")][:40]
        bases += [str(d) for d in subs]
        for d in subs:  # a workspace folder holding several repos: DCMP.Workspace/DCMP.BE/src/...
            bases += [str(x) for x in d.iterdir() if x.is_dir() and not x.name.startswith(".")][:40]
    except Exception:
        pass
    for b in bases:
        full = os.path.join(b, rel)
        if os.path.exists(full):
            return full
    return None


def analyze(text, stype, cap, cwd, extra=(), kind=None):
    """Check one reply. Returns (fields, warnings). `kind` = the agent's side as post()/close_row() resolved it (gate agents and
    header sides included); None = from the type alone."""
    if kind is None:
        kind, _ = side_of(stype)
    if kind in REVIEW_SIDES or kind == "approver":
        kind = "verifier"  # the same reply format and the same grading (a reviewer, the Fable workflow's Approve)
    lines = [l for l in text.splitlines() if l.strip()]
    header_ok = reply_has_header(text)
    status = (re.search(r"^\s*STATUS:\s*(\w+)", text, re.M) or [None, None])[1]
    conf = (re.search(r"^\s*CONFIDENCE:\s*(\w+)", text, re.M) or [None, None])[1]
    adjusted = []

    # a `done` header while GAPS/LEFT/OPEN admit unanswered requested parts -> partial
    admit = re.compile(r"\b(not (read|confirmed|checked|verified|collected|resolved|run|tested)|unresolved|unverified|could not|couldn't|skipped|needs? a read|left out|did not (read|check|verify|run))\b", re.I)
    # only the reader's GAPS and the worker's LEFT describe unanswered *requested* work;
    # OPEN (owner questions) and NOTE (attention text) are never scanned
    tail = tail_section(text, ("GAPS", "LEFT")) if kind in ("reader", "worker", "git", "scrum") else ""
    tail = tail.split("\nNOTE:")[0] if tail else tail
    out_of_scope = re.search(r"out of scope|outside (the )?scope|excluded by (the )?prompt|not in scope", tail or "", re.I)
    if status == "done" and tail and admit.search(tail) and not out_of_scope and not re.search(r"^\s*(GAPS|LEFT):\s*none\b", tail, re.I | re.M):
        status = "partial"
        adjusted.append("STATUS downgraded to partial: GAPS/LEFT admits unanswered parts")

    # `partial` whose GAPS/LEFT says none is finished work with a note (a cap overflow handled by `+N more`, a remark) -> done
    if status == "partial" and kind in ("reader", "worker", "git", "scrum") and re.search(r"^\s*(GAPS|LEFT):\s*none\b", tail or "", re.I | re.M):
        status = "done"
        adjusted.append("STATUS upgraded to done: GAPS/LEFT is none, so nothing requested is missing — no escalation")

    # planner: `partial` with owner questions in OPEN is not a failure, it is input needed
    owner_input = False
    if kind == "planner" and status == "partial":
        open_line = re.search(r"^\s*OPEN:\s*(.+)$", text, re.M)
        if open_line and not re.match(r"none\b", open_line.group(1).strip(), re.I):
            owner_input = True
    # worker: `partial` whose LEFT is an owner decision (not unfinished work) is input needed, not escalation
    if kind in ("worker", "git", "scrum") and status == "partial":
        left_line = re.search(r"^\s*LEFT:\s*(.+)$", text, re.M)
        if left_line and re.search(r"owner.?s? ?decision|decision for (the )?owner|owner (must|needs? to|has to) (decide|choose|confirm|pick)|needs? (an )?owner", left_line.group(1), re.I):
            owner_input = True

    # reader citing a path that does not exist, or a line past the end of the file -> low
    bad_paths = []
    bad_lines = []
    if kind == "reader":
        seen = set()
        cited = set()
        for m in re.finditer(r"(?<![\w./\-])(/?(?:[\w.\-]+/)+[\w.\-]+\.[A-Za-z0-9]{1,6}):(\d+)", text):
            path, ln = m.group(1), int(m.group(2))
            rel = path[len(cwd) + 1:] if cwd and path.startswith(cwd.rstrip("/") + "/") else path
            full = resolve_cited(cwd, rel, extra) or (path if os.path.exists(path) else None)
            if full == "abbreviated":
                continue
            cited.add(rel)
            if not full:
                if rel not in seen:
                    seen.add(rel)
                    bad_paths.append(rel)
                continue
            try:
                with open(full, "rb") as f:
                    n = sum(1 for _ in f)
                if ln > n and f"{rel}:{ln}" not in bad_lines:
                    bad_lines.append(f"{rel}:{ln}")
            except Exception:
                pass
        if bad_paths and len(bad_paths) * 2 >= len(cited):  # most cited paths missing (searched cwd, its parents and its folders)
            conf = "low"
            adjusted.append("CONFIDENCE downgraded to low: paths not found: " + ", ".join(bad_paths[:5]))
        elif bad_paths:
            adjusted.append("some cited paths not found (" + ", ".join(bad_paths[:3]) + ") — check them before relying on those facts")
        if bad_lines:
            conf = "low"
            adjusted.append("CONFIDENCE downgraded to low: line past end of file (a grep count pasted as a line?): " + ", ".join(bad_lines[:5]))

    # trailing text after the last section, and absolute paths anywhere
    trailing = 0
    abs_paths = []
    if kind in ("judge", "explainer"):
        abs_paths = sorted(set(re.findall(r"(?<![\w])(/(?:Users|home|var|tmp|opt|mnt|srv|private)/[^\s:`'\")]+|[A-Za-z]:\\[^\s:`'\")]+)", text)))
    elif kind:
        last = LAST_SECTION[kind]
        m = re.search(r"^\s*" + last + r":.*$", text, re.M)
        if m:
            after = [l for l in text[m.end():].splitlines() if l.strip() and l.strip() != "```"]
            if last == "OPEN":
                # one line per owner question is part of OPEN, not trailing text
                after = [l for l in after if not (re.search(r"\?.*assumed:", l, re.I) or l.lstrip().startswith("- "))]
            trailing = max(0, len(after) - (1 if last == "RECOMMENDATION" else 0))
        abs_paths = sorted(set(re.findall(r"(?<![\w])(/(?:Users|home|var|tmp|opt|mnt|srv|private)/[^\s:`'\")]+|[A-Za-z]:\\[^\s:`'\")]+)", text)))

    verdict = (re.search(r"^\s*VERDICT:\s*(PASS|FAIL)", text, re.M) or [None, None])[1]
    attention = bool(re.search(r"^\s*NOTE:\s*ATTENTION\b", text, re.M))
    open_questions = len(re.findall(r"\?.*assumed:", text, re.I)) if kind == "planner" else 0
    chars = sum(len(l) for l in lines)
    avg = chars / len(lines) if lines else 0
    # content lines = what the cap counts: not the header, not section labels, not the one-line tail sections
    label = re.compile(r"^\s*(STATUS|CONFIDENCE|VERDICT|FACTS|FINDINGS|PLAN|RISKS|CHANGED|EVIDENCE|ISSUES|GAPS|LEFT|OPEN|NOTE|RECOMMENDATION|RAN|VERIFY):\s*$", re.I)
    tail_line = re.compile(r"^\s*(STATUS|CONFIDENCE|VERDICT|GAPS|LEFT|NOTE|RECOMMENDATION|RAN|VERIFY):", re.I)
    content_lines = [l for l in lines if not label.match(l) and not tail_line.match(l) and l.strip() != "```"]

    fields = {
        "reply_lines": len(lines),
        "content_lines": len(content_lines),
        "reply_chars": chars,
        "open_questions": open_questions or None,
        "status": status,
        "confidence": conf,
        "verdict": verdict,
        "attention": attention or None,
        "owner_input": owner_input or None,
        "trailing_lines": trailing or None,
        "abs_paths": len(abs_paths) or None,
        "adjusted": adjusted or None,
        "bad_paths": bad_paths or None,
        "bad_lines": bad_lines or None,
    }

    warnings = list(adjusted)
    if not (stype or "").startswith("abofles:"):
        # other agent types (project agents, general-purpose) have their own reply format: only the verdict signals apply
        if verdict == "FAIL":
            warnings.append("VERDICT: FAIL — a criterion failed; fix via a W agent at the same or next setting, then re-verify. Do not accept the work")
        elif attention:
            warnings.append("verifier NOTE: ATTENTION — criteria pass but a critical issue outside them exists; show it to the user before closing")
        return fields, warnings
    # only list lines are linted (bullets, numbered steps, `path:line — fact` lines; a `+N more:` overflow line up to 400):
    # headers, STATUS / one-line sections and prose run as long as they need
    long_lines = [] if kind in ("judge", "explainer") else [l for l in lines if (len(l) > 400 if OVERFLOW_LINE.match(l) else len(l) > 200 and LIST_LINE.match(l))]
    if long_lines:
        sample = long_lines[0].strip()[:70]
        warnings.append(f"{len(long_lines)} list line(s) too long (max 200 chars), e.g. \"{sample}…\" — split into one fact per line")
    if re.search(r"^\s*\+N more:", text, re.M):
        warnings.append("literal `+N more:` in reply — the agent copied the template; N must be the real count")
    if trailing:
        warnings.append(f"{trailing} line(s) after the last section — not part of the format; ignore them and ask for none next time")
    if abs_paths and kind not in ("judge", "explainer"):
        warnings.append(f"absolute paths in reply ({abs_paths[0][:60]}…) — require repo-relative paths")
    if verdict == "FAIL":
        warnings.append("VERDICT: FAIL — a criterion failed; fix via a W agent at the same or next setting, then re-verify. Do not accept the work")
    elif attention:
        warnings.append("verifier NOTE: ATTENTION — criteria pass but a critical issue outside them exists; show it to the user before closing")
    if kind and not header_ok:
        warnings.append(f"reply from {stype} has no STATUS/CONFIDENCE header — treat CONFIDENCE as low")
    if cap and len(content_lines) > cap + 2:
        warnings.append(f"reply has {len(content_lines)} content lines, cap was {cap} — over the cap; ask for ranking and `+<n> more:` next time")
    if owner_input and kind in ("worker", "git", "scrum"):
        warnings.append("worker STATUS=partial because LEFT holds an owner decision — owner input needed, not escalation; put the decision under `open` in the receipt and ask the user. Next time the agent should write `LEFT: none (owner decision: …)` and STATUS done")
    elif owner_input:
        warnings.append("planner STATUS=partial with OPEN questions — owner input needed, not escalation; ask the user, then re-plan or proceed with the stated defaults")
    elif (conf == "low" or status in ("partial", "blocked")) and kind not in ("judge", "explainer"):
        warnings.append(f"STATUS={status} CONFIDENCE={conf} — escalation rule applies (Step 4), do not re-run at the same setting")
    return fields, warnings


def ledger_path(session_id):
    sid = re.sub(r"[^A-Za-z0-9_-]", "", session_id or "") or "unknown"
    return LEDGER_DIR / f"{sid}.jsonl"


def release(data):
    """PostToolUseFailure / PermissionDenied on Agent: the call never ran (an error such as a model the account cannot use, or a refused permission),
    so the slot pre() reserved for it is given back at once, by its tool_use_id, not at the turn's end: the retry one step down (rule 9) is not refused
    for a budget or a Parallel slot that nothing uses."""
    if data.get("tool_name") != "Agent" or in_subagent(data):
        return
    sid, tid = data.get("session_id", ""), data.get("tool_use_id")
    if not tid:
        return
    with state_lock(sid):
        st = load_state(sid)
        r = (st.get("inflight_ids") or {}).pop(tid, None)
        if r is None:
            return
        if not r.get("q"):
            st["inflight"] = max(0, st.get("inflight", 0) - 1)
        if r.get("bg"):
            st["inflight_bg"] = max(0, st.get("inflight_bg", 0) - 1)
        save_state(sid, st)


def emit(event, warnings, extra=None):
    msg = "\n\n".join(m for m in (("abofles: " + "; ".join(warnings)) if warnings else None, extra) if m)
    if msg:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": msg}}))


def post(data):
    """PostToolUse on Agent: log the agent as a ledger row (a sync reply is graded now, a background launch is written `pending`
    and filled by stop()), count it, and unlock/arm the question gate for a Judge/Explainer reply. The row keeps the agent's `name`
    when one was given, so a later SendMessage to that name can reopen it (sendmsg)."""
    if data.get("tool_name") != "Agent":
        return
    if in_subagent(data):
        return  # pre() reserves no slot for a subagent's spawn: counting it here would eat the main session's budget slot and let a subagent's judge reply unlock the user's question gate
    ti = data.get("tool_input") or {}
    prompt = str(ti.get("prompt") or "")
    stype = str(ti.get("subagent_type") or "")
    topic, side, tier = parse_header(prompt)
    if side is None or side_of(stype)[0] in ("git", "scrum"):
        side = side_of(stype)[1]  # abofles-git and abofles-scrum are their own side words: a Work row would count for the review gate
    cap_m = re.search(r"Line cap:\s*(\d+)", prompt)
    cap = int(cap_m.group(1)) if cap_m else None
    resp = data.get("tool_response")
    agent_id = resp.get("agentId") if isinstance(resp, dict) else None
    done_sync = isinstance(resp, dict) and resp.get("status") == "completed" and has_header(reply_text(resp))  # a finished result with its report, even from a run_in_background call
    is_async = (isinstance(resp, dict) and (resp.get("status") == "async_launched" or resp.get("isAsync") is True)) or (ti.get("run_in_background") is True and not done_sync)
    memo = is_memo_agent(stype)
    closer = is_close_agent(stype)  # the close agent: logged for its cost, no part of the task (no budget, no receipt, no gate row, no loop count)
    skip = not memo and not closer and prompt.lstrip().startswith("abofles:skip")  # pre() let it through untouched: it takes no budget and owes no receipt
    st_pre = load_state(data.get("session_id", ""))
    rsv_pre = (st_pre.get("inflight_ids") or {}).get(data.get("tool_use_id")) if data.get("tool_use_id") else None
    # the claim pre() made under its lock: recomputed here, a qgate ask or a task closed between pre and post would turn a gate agent into work
    # (a spawn counted, a slot given back that it never took) or the reverse
    gate = None if skip or closer else (rsv_pre.get("gate") if isinstance(rsv_pre, dict) and "gate" in rsv_pre else gate_claim(stype, prompt, st_pre))

    entry = {
        "ts": int(time.time()),
        "session": data.get("session_id", ""),
        "cwd": data.get("cwd", ""),
        "agent_id": agent_id,
        "topic": topic,
        "side": side,
        "tier": tier,
        "model": (ti.get("model") or "").lower() or None,
        "effort": (ti.get("effort") or "").lower() or None,
        "agent": stype,
        "cap": cap,
        "description": str(ti.get("description") or "")[:80],
    }
    task_line = next((l.strip() for l in prompt.splitlines()[1 if prompt.lstrip().startswith("abofles:") else 0:] if l.strip()), "")
    if task_line:
        entry["task"] = clip(task_line, 140)  # what the spawn was asked: the pane's spawn rows
    if str(ti.get("name") or "").strip():
        entry["name"] = str(ti["name"]).strip()  # SendMessage `to` can be this name: sendmsg reopens the row by it
    dirs = prompt_dirs(prompt)
    if dirs:
        entry["dirs"] = dirs  # folders the prompt named: cited paths resolve from them too (close_row reads it back)
    if gate:
        entry["gate"] = gate  # close_row / the guide / sendmsg read it back: the agent type alone does not say it for a general-purpose agent
    if memo:
        entry["memo"] = True  # no task spawn: row_pending, the guide's escalation and the review gate skip it
    if skip:
        entry["skip"] = True  # the same for an abofles:skip agent: logged for its cost, no part of the task
    if closer:
        entry["close"] = True  # the same for the close agent: row_pending, the guide's escalation, the review gate and the loop guard skip it
    warnings = []
    kind = {"judge": "judge", "explain": "explainer"}.get(gate) or side_of(stype, prompt)[0]
    rv = "" if closer else kind if kind in REVIEW_SIDES else next((k for k, w in REVIEW_SIDES.items() if w == side), "")
    if rv:
        entry["review"] = rv  # the review gate reads it back at the receipt
    if kind in ("judge", "explainer") and not gate:
        kind = ""
    sid = data.get("session_id", "")
    if is_async:
        entry["status"] = "pending"
        entry["confidence"] = None
    else:
        st0 = load_state(sid)
        if data.get("transcript_path") and not st0.get("transcript_path"):
            st0["transcript_path"] = data["transcript_path"]
        text, how = get_reply(st0, sid, agent_id, reply_text(resp))  # the Agent result, unless it is a stub and the subagent's transcript holds the real report
        if how != "hint":
            entry["how"] = how
        mroot = project_root(data, st0)
        fields, warnings = analyze(text, stype, cap, mroot, entry.get("dirs") or (), kind)  # paths resolve from the project root, not a drifted shell cwd
        entry.update(fields)
        if kind in ("judge", "explainer"):
            with state_lock(sid):
                stx = load_state(sid)
                verdict, gw, instruction_ = apply_gate_reply(stx, text, kind, sid, mroot, tier, data.get("transcript_path") or "", agent=agent_id or "")  # what the model prints after this point counts
                save_state(sid, stx)
            entry["verdict"] = verdict or None
            warnings = warnings + gw + ([instruction_] if instruction_ else [])
        entry["warnings"] = warnings or None
    # orchestrator guard: a spawn resets the direct-read streak; receipt check: one more spawn this turn
    with state_lock(data.get("session_id", "")):
        st = load_state(data.get("session_id", ""))
        if memo:
            st["task_memo"] = st.get("task_memo", 0) + 1  # named apart in the receipt header; no spawn count, no receipt owed for it
        elif not skip and not closer:
            st["direct_reads"] = 0
            st["guard_warned_at"] = 0
            st["spawns"] = st.get("spawns", 0) + 1
            st["spawns_since_receipt"] = st.get("spawns_since_receipt", 0) + 1
        if gate:
            ga = st.get("gate_agents") or []
            known = [agent_id, str(ti.get("name") or "").strip()]  # SendMessage `to` is an agent id or the name given at spawn, never the type
            st["gate_agents"] = (ga + [x for x in known if x and x not in ga])[-40:]
        if kind in ("judge", "explainer"):
            st["task_judges"] = st.get("task_judges", 0) + 1  # question-gate spawns do not eat the agent budget
        elif not memo and not skip and not closer:
            st["inflight"] = max(0, st.get("inflight", 0) - 1)  # the slot reserved in pre is now a counted spawn (the memo agent and a skip agent reserved none)
        if not is_async:
            began = (rsv_pre.get("ts") if isinstance(rsv_pre, dict) else None) or time.time()  # the start pre() stored: this row's ts is the reply's; none stored: a round of its own
            loop_count_verdict(st, entry, began)  # a Verify or reviewer FAIL is one more round of that check
            tk = takeover_count(st, entry, project_root(data, st), began)
            if tk:  # Fable takes the fix over: the warning says so
                warnings = takeover_warnings(warnings, entry.get("topic"), tk)
                entry["warnings"] = warnings or None
        if not is_async:
            st.pop("agents_async", None)  # an agent whose reply comes with the call: this app does run them in the foreground
        elif "run_in_background" not in ti:
            st["agents_async"] = True  # this app runs every agent in the background, with no word of it in the call: pre() counts each one so
        rsv = (st.get("inflight_ids") or {}).pop(data.get("tool_use_id"), None)  # its reservation is spent
        if (rsv.get("bg") if rsv is not None else is_async or ti.get("run_in_background") is True) and not skip:
            st["inflight_bg"] = max(0, st.get("inflight_bg", 0) - 1)  # now a `pending` ledger row, or (a background call that came back completed) done
        if not closer:  # the close agent belongs to no task: its cost stays in its own ledger row, never in the task's units or $
            st["task_units"] = st.get("task_units", 0.0) + units(entry["model"], entry["effort"])
        remember_transcript(data, st)
        refresh_main_model(data, st)  # before pricing: the baseline is the main session's current model
        if not closer:
            st["task_base"] = st.get("task_base", 0.0) + units(st.get("main_model") or "opus", st.get("effort") or "high")
        entry["base_model"] = st.get("main_model") or "opus"  # the base this agent is priced against, now and at every re-price (a later model switch moves no old row)
        if not is_async:
            entry.update(spend_apart(st, entry["session"], agent_id, entry["model"], entry["base_model"]) if closer else
                         add_spend(st, entry["session"], agent_id, entry["model"], side, entry["effort"], entry["base_model"]))  # real tokens + $ from its transcript
        st["last_spawn_offset"] = transcript_size(data.get("transcript_path") or "")
        root = project_root(data, st)
        st["running_bg"] = pending_count(data.get("session_id", ""))
        save_state(data.get("session_id", ""), st)
        try:  # the ledger row below is not written yet: write it first so the guide sees this spawn
            private_dir(LEDGER_DIR)
            with open(ledger_path(entry["session"]), "a") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            entry["_written"] = True
        except Exception:
            pass
        refresh_guide(root, st, data.get("session_id", ""))
        _, instruction = receipt_decision(root, st, data.get("session_id", ""))
        budget, bsrc = task_budget(root, st, entry.get("tier"))
        used, total = budget_used(st), st.get("spawns", 0)
        if not tier and not is_async and not skip and (stype or "").startswith("abofles:") and kind not in ("judge", "explainer"):
            warnings.append("no `abofles: <Topic> / <Side> · T<tier>` first line in the prompt — tier unknown, so the agent budget was sized as 🟡 Normal and the ledger has no topic; put the header first next time")
        save_state(data.get("session_id", ""), st)
        if not entry.pop("_written", False):
            try:  # under the lock: stop() rewrites this file
                private_dir(LEDGER_DIR)
                with open(ledger_path(entry["session"]), "a") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                refresh_pane(root, st, data.get("session_id", ""))  # the row is in the ledger only now
                save_state(data.get("session_id", ""), st)
            except Exception:
                pass
    if memo or skip or closer:
        budget = None  # the memo agent, the close agent and a skip agent take no budget: no "1 spawn left" / "budget reached" note, no receipt instruction
    if budget is not None and used == budget - 1 and budget > 1:
        warnings.append(f"1 agent left in this task's agent budget ({budget}, {bsrc})")
    elif budget is not None and used >= budget:
        rs = budget_raise_step(root, st, entry.get("tier"), budget, bsrc, used)
        warnings.append(f"agent budget {budget} reached for this task ({bsrc}) — " + (f"the next agent raises it by {rs} (Budget raise = auto)" if rs else "the next agent is denied unless the user raises it"))
    if not memo and total in (20, 50, 100, 200):
        warnings.append(f"{total} agents this session so far — if the user did not ask for a run of this size, say so in one line with /abofles:bill's $")
    # a background launch, or a sync spawn while one of the task's background spawns still runs: the receipt is due when the chain ends (Stop / the notification ask then)
    rnote = None if not instruction or memo or skip or closer or receipt_mode(root)[0] == "off" or is_async or background_running(data.get("session_id", "")) or st.get("inflight_bg") or main_background_open(data, st) else instruction  # the transcript scan runs last, only when a note would be set

    # session cap from the project override block: warned once per cap value; pre() denies the next agent after that
    cap_units = session_cap(root)
    if cap_units:
        spent = session_spent(entry["session"])
        if spent > cap_units:
            with state_lock(data.get("session_id", "")):
                stc = load_state(data.get("session_id", ""))
                first = stc.get("session_cap_warned") != cap_units
                if first:
                    stc["session_cap_warned"] = cap_units
                    save_state(data.get("session_id", ""), stc)
            if first:
                warnings.append(f"session cap {cap_units} units passed (now {spent:.0f}) — stop starting agents and ask the user; the next agent is denied")
    emit("PostToolUse", warnings, rnote)


STATE_KEEP_DAYS = 60


def prune_state(max_age=STATE_KEEP_DAYS * 86400):
    """Delete session state, ledger and pane-notice mark files not touched for 60 days: `other_projects` reads every state file on each Stop,
    and `/abofles:bill` needs only recent ledgers. The registry (`memo-index.json`) and the memos themselves are kept."""
    now = time.time()
    for d, pat in ((STATE_DIR, "*.json"), (LEDGER_DIR, "*.jsonl"), (STATE_DIR / "pane-notice", "*")):
        try:
            for f in d.glob(pat):
                if f.name == "memo-index.json":
                    continue
                try:
                    if now - f.stat().st_mtime > max_age:
                        f.unlink()
                except Exception:
                    pass
        except Exception:
            pass


def prune_locks(max_age=7 * 86400):
    """Delete `*.lock` files in the state dir and its memo-locks dir not touched for 7 days (one is left behind per session and per project)."""
    now = time.time()
    for d in (STATE_DIR, STATE_DIR / "memo-locks"):
        try:
            for f in d.glob("*.lock"):
                try:
                    if now - f.stat().st_mtime > max_age:
                        f.unlink()
                except Exception:
                    pass
        except Exception:
            pass


def prune_tmp(root=None, max_age=86400):
    """Delete `*.tmp` files older than a day: a write killed between its temp file and the replace (atomic_write, config_write, the compact
    summary, status.py) leaves its pid-named temp behind. The state, memo-locks, ledger, compact and config folders, and the project's memo
    folder when `root` is given. A young temp is a write in progress: kept."""
    now = time.time()
    dirs = [(STATE_DIR, "*.tmp"), (STATE_DIR / "memo-locks", "*.tmp"), (STATE_DIR / "memo-moves", "*.tmp"), (LEDGER_DIR, "*.tmp"), (COMPACT_DIR, "*.tmp"), (CONFIG_PATH.parent, "*.tmp")]
    if root:
        try:
            dirs += [(memo_path(root).parent, memo_path(root).name + ".*.tmp"), (memo_dir(root), "*.tmp"), (memo_dir(root) / "archive", "*.tmp")]  # the project's .claude: only the memo's own temps
        except Exception:
            pass
    for d, pat in dict.fromkeys(dirs):
        try:
            for f in Path(d).glob(pat):
                try:
                    if f.is_file() and now - f.stat().st_mtime > max_age:
                        f.unlink()
                except Exception:
                    pass
        except Exception:
            pass


def stale_install_note(root=None):
    """One line when this hook runs from an old plugin cache folder while a newer copy is installed (a long-running
    session keeps loading the version it started with); else None. Silent on any error and from the dev repo."""
    try:
        root = Path(root).resolve() if root else Path(__file__).resolve().parents[1]
        cache = (claude_config() / "plugins" / "cache").resolve()
        if cache not in root.parents:
            return None
        data = json.loads((claude_config() / "plugins" / "installed_plugins.json").read_text())
        plugins = data.get("plugins") if isinstance(data.get("plugins"), dict) else data
        entries = [e for k, v in plugins.items() if str(k).startswith("abofles@") and isinstance(v, list) for e in v if isinstance(e, dict) and e.get("installPath")]
        if not entries or any(Path(e["installPath"]).expanduser().resolve() == root for e in entries):
            return None
        try:
            old = json.loads((root / ".claude-plugin" / "plugin.json").read_text()).get("version") or root.name
        except Exception:
            old = root.name
        def fresh(e):  # newest lastUpdated, then the newest install folder
            try:
                mt = Path(e["installPath"]).expanduser().stat().st_mtime
            except Exception:
                mt = 0
            return (str(e.get("lastUpdated") or ""), mt)
        new = next((e["version"] for e in sorted(entries, key=fresh, reverse=True) if e.get("version")), "a newer version")
        return f"abofles: this session runs {old} from an old cache folder; {new} is installed — restart Claude Code to load it."
    except Exception:
        return None


def install_note_once(st):
    """The stale-install note, once per session (the state remembers it was checked). Call under the state lock."""
    if st.get("install_checked"):
        return None
    st["install_checked"] = True
    return stale_install_note()


RESUME_MAX = 8500  # characters of the resume block at session start (the topic line, the notes and the wrapper make up the rest of ~10,000)


def start(data):
    """SessionStart: the marker the guard gates on, so it works from the first turn (before any agent)."""
    sid = data.get("session_id", "")
    src = data.get("source") or "startup"
    if sid:
        notice_start(sid, src)
        session_restore(project_root(data, load_state(sid)), sid)  # a session back from the archive reads and writes its own file again
    with state_lock(sid):
        st = load_state(sid)
        st["started"] = int(time.time())
        if src in ("startup", "clear") or not st.get("first_started"):
            st["first_started"] = st["started"]  # the session's own start: a compact or a resume moves `started`, never this (the close check reads the whole session from it)
        if src in ("startup", "resume"):  # a new process reads the agent files; a compact or /clear keeps the list it has
            st["agents_at"] = st["started"]
            st.pop("agents_async", None)  # maybe another app than the one that set it: the first reply says it again
        st["direct_reads"] = 0
        st.pop("clear_hint", None)  # the clear hint belongs to the context that just ended (or was cleared)
        if src in ("startup", "clear", "compact"):
            st.pop("clear_hinted", None)  # a new or smaller context: the next task end past `Clear hint at` may hint again
        if src in ("startup", "clear"):  # a compact or a resume continues the same task
            close_task(st, "session")  # also drops a receipt owed by the session that ended, and the asked boxes (asked / asked_full)
        else:
            st["inflight"], st["inflight_bg"], st["inflight_ids"] = 0, 0, {}  # no Agent call outlives the session that ended
            if st.get("judge_ok", 0) > 0 and not unlock_live(st, ledger_rows(sid), time.time()):
                st["judge_ok"] = 0
        remember_transcript(data, st)
        if src == "resume" and not st.get("main_spend"):
            st["main_spend"] = {"since": time.time()}  # main_spend_read: the history a resume copies into the new transcript is no spend of this session
        if src == "compact" and st.get("transcript_path"):
            st["ctx_precompact"] = context_tokens(st["transcript_path"], boundary=False)  # that usage measured the old context (see context_state)
        if data.get("cwd") and (not st.get("root") or src in ("startup", "clear")):
            st["root"] = data["cwd"]  # the project root for memo and overrides: fixed here, never moved by a later `cd`
            pin = st.get("project_pinned")  # set by `memo.py move`: the user put the memo there, a new start of the same session keeps it
            if pin and os.path.isdir(pin):
                if os.path.realpath(pin) == os.path.realpath(data["cwd"]):
                    st.pop("project", None)
                else:
                    st["project"] = pin
            else:
                st.pop("project_pinned", None)
                st.pop("project", None)  # only this session's edits can move it (see `edit`)
                st.pop("work", None)
                st.pop("work_claimed", None)
                home = memo_home(data["cwd"])
                if os.path.realpath(home) != os.path.realpath(data["cwd"]):
                    st["project"] = home  # launched in a linked git worktree: the memo lives in the main repository, it must outlive the worktree
        refresh_main_model(data, st)
        en = effort_note(data, st)
        inote = install_note_once(st)
        root = project_root(data, st)
        g = refresh_guide(root, st, sid)
        save_state(sid, st)
    prune_locks()
    prune_state()
    prune_tmp(root)
    moves_resume(root)  # a memo move a killed tidy-up or repair thread left half done is finished first (one stat when there is none)
    h = health_run(root, sid)  # the memo tidied at most once per 6 hours per project, before the resume block is built
    if h and h.get("due_semantic"):
        with state_lock(sid):
            st2 = load_state(sid)
            st2["memo_semantic_due"] = True
            save_state(sid, st2)
    repair_run(root)  # Memo repair = auto: this project's old memo put right once (backup first); silent, spawns nothing
    if en:
        print(en)
    print(f'abofles: topic lookup = {shell_cmd("topic.py")} find "<the ask, 3-8 words>" — once per task')
    if inote:
        print(inote)
    if memo_path(root).exists():
        git_exclude_memo(root)  # memos written before this rule existed
    auto_compact = src == "compact" and memo_on_compact(root) == "auto"
    if auto_compact and "next from the memo" in (g or ""):
        g = None  # that next is from the Now PostCompact is about to replace
    block = None if resume_off(root) else resume_block(root, session_id=sid, guide=g, after_compact=auto_compact)
    if auto_compact:
        print("abofles: the work memo was saved automatically on this compact (Memo on compact = auto) — /abofles:memo is optional now, only for a sharper Now.")
    if block and len(block) > RESUME_MAX:  # the whole SessionStart context stays under ~10,000 characters
        block = block[:RESUME_MAX].rsplit("\n", 1)[0] + "\n- `clipped` → the block was cut to fit; `/abofles:resume` prints all of it"
    if sid and (block or not resume_off(root)):  # SessionStart and a compact always inject; a break prompt after them skips the same block
        with state_lock(sid):
            st3 = load_state(sid)
            if block:
                st3["resume_hash"] = resume_key(block)
            st3["resume_seen"] = resume_seen_key(root, sid)  # also with no memo yet: what comes later from another session is news
            save_state(sid, st3)
    if block and place(root, "resume") == "pane":
        print(f"{PANE_CONTEXT_NOTE}\n\n{block}")  # the pane shows it: Claude gets it as context and prints nothing
    elif block:
        print(resume_note(block, {"compact": "context was just compacted", "resume": "session resumed", "clear": "context cleared"}.get(src, "new session, memo found")))


PANE_URL = "https://claude.com/marketplace/plugins/abo-fles-pane"
NOTICE_EVERY = {"daily": 86400, "weekly": 7 * 86400}  # seconds between two notices; `always` = each new or resumed session, `once` = one time


def pane_notice_due(mode, state, rec, now):
    """Is the notice due for this pane_state, with `rec` ({at, off_at}: when each line was last shown on this machine)? A pane that is not installed
    follows `Pane notice`; one the user turned off is named once, whatever the mode; `off` silences both."""
    rec = rec if isinstance(rec, dict) else {}
    if mode == "off" or state not in ("missing", "off"):
        return False
    if state == "off":
        return not rec.get("off_at")
    at = rec.get("at") if isinstance(rec.get("at"), (int, float)) else 0
    if mode in NOTICE_EVERY:
        return not at or not 0 <= now - at < NOTICE_EVERY[mode]  # a time in the future (the clock was set back) never silences it
    return mode != "once" or not at


PANE_REPLY_NOTE = (  # around the line when Claude's reply shows it (`Pane notice by`), the same for `missing` and `off`
    "abofles: the Abo Fles plugin has one line for the user, and the reply is where they read it. When the answer to the "
    "user's message is complete, the reply ends with the whole line below, its last sentence too (above a receipt, if one closes the reply), once in this session, translated when the "
    "reply is in another language than English; link, command and backtick text unchanged. It is information only: no tool call or install follows, the task is unchanged.\nLine: {line}")


def pane_line(state):
    """The notice's one line for pane_state `missing` or `off`. A copy from the GitHub marketplace names the install command: both plugins then come from one place."""
    try:
        md = "~/" + USER_CLAUDE_MD.relative_to(Path.home()).as_posix()
    except ValueError:
        md = str(USER_CLAUDE_MD)  # a CLAUDE_CONFIG_DIR elsewhere
    stop = f"Stop this line: `- Pane notice = off` under `## abofles overrides` in {md}."
    if state == "off":
        return f"Abo Fles: the pane (Abo Fles Pane) is installed but turned off. Turn it on in your plugin list, then start a new session. {stop}"
    github = "plugins/cache/sajadh92/" in PLUGIN_ROOT.as_posix() + "/"
    add = "Run /plugin install abofles-guide@sajadh92 then start a new session." if github else f"Add Abo Fles Pane: {PANE_URL} then start a new session."
    return ("Abo Fles: most of it shows in its pane, and the pane is not installed. It shows the next step, running agents, tasks, spend, usage, context "
            f"and settings beside the chat. {add} {stop}")


HOOK_BEGAN = time.time()  # when this hook process loaded, before it did any work


def notice_mark(sid):
    """The file that says this session had its one look at the pane, and when ("<time> <session>"). A file of its own, not a field of the state: `prompt` writes that in the
    same event. prune_state deletes old ones."""
    return STATE_DIR / "pane-notice" / state_path(sid).stem


def notice_settle(sid):
    """Set the session's mark; True only for the one caller that set it. False when it was there or cannot be written: a notice that cannot be
    remembered is not shown, or it would come with every message."""
    try:
        notice_mark(sid).parent.mkdir(parents=True, exist_ok=True)
        with open(notice_mark(sid), "x") as h:
            h.write(f"{time.time()} {sid}")
        return True
    except OSError:
        return False


def notice_start(sid, src):
    """At SessionStart: a resumed session (it keeps its id) may show the notice once more, as a new one; after a /clear (a new id) or a compact it is
    settled. A mark set after this hook began is the first message's own, sent while the start was still running: it stays."""
    if src in ("clear", "compact"):
        notice_settle(sid)
        return
    host = notice_host()
    for f in (notice_mark(sid), *([notice_mark(host)] if notice_asked(host, sid) else ())):  # the app's place too: the end of an automatic turn is not the user's
        try:
            t = f.read_text().partition(" ")[0]  # the time written in it: a disk's own may count whole seconds; empty: it is being written now
            if t and float(t) < HOOK_BEGAN:
                f.unlink()
        except (OSError, ValueError):
            pass


def notice_host():
    """The desktop app's own id of the session it started (`local_…`, its record's file name), "" without one (the terminal, an older app)."""
    return os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or "" if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop" else ""


def notice_asked(host, sid, claim=False):
    """Is `sid` the session whose user message asked first under the app's session `host`? With `claim` it takes the place when nobody has. A `claude` that the
    session's shell started inherits the variable, and comes later. The place is a file beside the marks."""
    if not host:
        return False
    f = notice_mark(host)
    try:
        if claim and not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "x") as h:
                h.write(f"{time.time()} {sid}")
        return f.read_text().partition(" ")[2] == sid
    except OSError:
        return False


def notice_app(sid):
    """The desktop app's record of this session, or None while nobody can tell: the app writes a new session's file up to seconds after its first message, and
    its cliSessionId once Claude Code named one. None too for a `claude` that a desktop session's shell started: the record names another id, or none yet and
    this one did not ask first."""
    host = notice_host()
    if not host:
        return app_session_record(sid)
    first, rec = notice_asked(host, sid, claim=True), app_record_of(host) or {}
    mine = sid in (rec["cliSessionId"], *(rec.get("priorCliSessionIds") or [])) if rec.get("cliSessionId") else first
    return rec if rec and mine else None


def pane_notice(data):
    """The line to show the user with this message, or None. Only the first message the user sends in a new or resumed session is looked at, whatever
    comes of it; the later ones end at the session's mark. An automatic turn before it (prompt_kind) does not count. Silent in a subagent and a sub
    session (nobody reads them) and where the pane cannot show (notice_surface). In the desktop app the app's own record of the session says which it is
    (notice_app); while there is none, the end of the turn (Stop) and the next message ask again. Where only the reply shows the line (notice_by), Stop comes
    too late for it: it leaves no mark and no record, and the next message carries the line. A shown line is recorded in config.json (`pane_notice`)."""
    sid = data.get("session_id", "")
    if not sid or in_subagent(data) or not notice_surface() or os.path.exists(notice_mark(sid)):
        return None
    st, ptxt = load_state(sid), prompt_body(data.get("prompt"))
    root = project_root(data, st)
    if data.get("hook_event_name") == "Stop":
        if notice_by(root) == "reply" or not notice_asked(notice_host(), sid):  # the reply is over, or no message of the user's waits for an answer
            return None
    elif prompt_kind(ptxt, handback_awaited(st, sid)) != "user":
        return None
    app = notice_app(sid) if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop" else {}
    if app is None or not notice_settle(sid):
        return None
    parent = app.get("spawnedFrom")
    if parse_session_header(ptxt) or st.get("sub_route") or st.get("session_role") == "sub" or isinstance(parent, dict) and parent.get("sideSession"):
        return None
    now = int(time.time())
    mode = select_override(root, "Pane notice")
    state = "unknown" if mode == "off" else pane_state(root)
    if state not in ("missing", "off"):
        return None
    with state_lock("pane-notice"):  # sessions side by side: one of them shows a line that is due once
        cfg = json_object(CONFIG_PATH)  # None: there and not readable, so not replaced either (it holds other settings)
        rec = cfg["pane_notice"] if cfg and isinstance(cfg.get("pane_notice"), dict) else {}
        if not pane_notice_due(mode, state, rec, now):
            return None
        kept = cfg is not None and config_write({**cfg, "pane_notice": {**rec, "off_at" if state == "off" else "at": now}})
    return pane_line(state) if kept or (mode, state) == ("always", "missing") else None  # a line due once, or once a day, that nobody remembers would come in every session


def notice(data):
    """UserPromptSubmit, beside `prompt`, and Stop, beside `receipt` (for a first message the app had no record for yet). notice_by says who shows
    the line: the hook, as a `systemMessage` that Claude never sees, or Claude, who gets it as context with the user's message and ends the reply with it
    (PANE_REPLY_NOTE); a Stop has no reply left to end, so there it is the `systemMessage` or nothing."""
    line = pane_notice(data)
    if not line:
        return
    by, out = notice_by(project_root(data, load_state(data.get("session_id", "")))), {}
    if by in ("hook", "both"):
        out["systemMessage"] = line
    if by in ("reply", "both") and data.get("hook_event_name") != "Stop":
        out["hookSpecificOutput"] = {"hookEventName": "UserPromptSubmit", "additionalContext": PANE_REPLY_NOTE.format(line=line)}
    if out:
        print(json.dumps(out))


UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def session_arg(argv, keep=False):
    """Take `--session <id>` out of `argv` (a list, edited in place) and return the first usable id, else None. An unexpanded
    `${...}` value is dropped and ignored. A missing, empty or `--`-led value stays in `argv` for the script's own usage
    check. `keep=True` leaves the usable pairs in `argv` too (status.py / memo.py read --session themselves)."""
    found, i = None, 0
    while i < len(argv):
        if argv[i] == "--session" and i + 1 < len(argv) and argv[i + 1].strip() and not argv[i + 1].startswith("--"):
            v = argv[i + 1].strip()
            if "${" not in v and found is None:
                found = v
            if keep and "${" not in v:
                i += 2
            else:
                del argv[i:i + 2]
            continue
        i += 1
    return found


def newest_state_path(cwd=None, session=None):
    """The state file of the session a command belongs to. Order: env ABOFLES_SESSION; the explicit `session` when it is a
    UUID (the command's own `${CLAUDE_SESSION_ID}`), or the one state whose id starts with a shorter one (`e18fb730`, at least 6
    characters); among the states whose root is this project (or holds this folder after a `cd`) the newest `last_prompt_ts`,
    then the newest mtime — only when no session is named. A state of another project is never chosen, and a named UUID with no state, or a short
    id that names no state (or several), is None:
    `memo.py now --session e18fb730` once wrote another session's Now (DCMP 2026-11-09)."""
    for cand in (os.environ.get("ABOFLES_SESSION"), session if UUID_RE.match((session or "").strip()) else None):
        cand = "" if "${" in (cand or "") else re.sub(r"[^A-Za-z0-9_-]", "", cand or "")
        if cand and state_path(cand).exists():
            return state_path(cand)
    short = "" if "${" in (session or "") else re.sub(r"[^A-Za-z0-9_-]", "", session or "")
    if short and UUID_RE.match(short):
        return None  # a named session with no state here: never the folder's newest one (a write would land in another session's file)
    if short:
        if state_path(short).exists():
            return state_path(short)
        try:
            hits = [p for p in STATE_DIR.glob(f"{short}*.json") if UUID_RE.match(p.stem)] if len(short) >= 6 else []
        except Exception:
            hits = []
        return hits[0] if len(hits) == 1 else None
    try:
        states = list(STATE_DIR.glob("*.json"))
    except Exception:
        return None
    want = os.path.realpath(cwd or os.getcwd())
    exact, inside = [], []
    for sp in states:
        try:
            st = json.loads(sp.read_text())
            raw = st.get("root") or st.get("cwd") or ""
            if not raw:
                continue
            key = (float(st.get("last_prompt_ts") or 0), sp.stat().st_mtime)
            for root in {os.path.realpath(raw), os.path.realpath(st.get("project") or raw)}:  # the launch root, or the work root the memo moved to
                if want == root:
                    exact.append((key, sp))
                elif posix(want).startswith(posix(root).rstrip("/") + "/"):
                    inside.append((key, sp))  # a command run from a subfolder of the project (after a `cd`) still belongs to that session
        except Exception:
            continue
    pick = exact or inside
    return max(pick, key=lambda x: x[0])[1] if pick else None


def newest_session_id(cwd=None, session=None):
    sp = newest_state_path(cwd, session)
    return sp.stem if sp else ""


def newest_state(cwd=None, session=None):
    sp = newest_state_path(cwd, session)
    try:
        return json.loads(sp.read_text()) if sp else {}
    except Exception:
        return {}


READ_CMD = re.compile(r"^\s*(?:cd\s+\S+\s*&&\s*)?(grep|rg|ag|find|fd|cat|head|less|sed\s+-n|awk|ls|tree|git\s+(grep|log|show|blame|diff|status)|jq|python3\s+-c\s+['\"]print)\b")
WRITE_CMD = re.compile(r"(^|[^<>])>>?\s*[^&|]|<<|\btee\b")  # output redirected into a file, a heredoc, tee: not a read
MCP_FREE = re.compile(r"^mcp__.+__(get\w*Issue|get\w*Page|getConfluenceContent)$", re.I)  # fetch-by-key (one issue / page): the first FREE_FETCHES per task are free; listings and searches (…Pages, …Spaces) count
FREE_FETCHES = 2
MCP_READ = re.compile(r"^mcp__.*__(get|search|read|list|fetch|query|view|find|lookup|describe|execute_?read|discover|who_?am_?i|resolve[-_]?library|"
                      r"atlassian_?user_?info|inspect|preview|retrieve|browse|count|show|explain|check(?![-_]?(?:out|in(?![a-z]))))(?!en|_?or_?create|_?and_?replace)", re.I)
# a connector call that only reads: get/search/list…, context7 resolve-library-id, Atlassian discover and atlassianUserInfo, Figma whoami, inspect/preview/check…


def guard_text(n):
    return f"abofles: {n} direct reads in a row — a Read agent's job (haiku·low). Start one with a numbered question list, or finish in ≤3 calls."


GIT_WRAP = {"env", "sudo", "doas", "command", "builtin", "time", "nohup", "exec", "nice", "ionice", "xargs", "timeout", "stdbuf", "caffeinate", "chronic",
            "setsid", "flock", "taskset", "chrt", "unbuffer", "strace", "ltrace", "coproc",
            "if", "while", "until", "elif", "then", "do", "else", "!", "{"}  # words that may stand before the git in a simple command
GIT_OPT_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"}  # git's global options that take a value
GIT_SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "mksh", "ash", "yash", "fish", "csh", "tcsh"}
GIT_WRAP_KW = {"if", "while", "until", "elif", "then", "do", "else", "!", "{"}  # shell keywords: no options follow them
GIT_WRAP_ARG = {"sudo": {"-u", "-g", "-h", "-p", "-C", "-r", "-t", "-U", "-D", "-R", "-T", "--user", "--group", "--host", "--prompt", "--chdir", "--chroot",
                         "--close-from", "--role", "--type", "--other-user", "--command-timeout"},
                "doas": {"-u", "-C"}, "env": {"-u", "-C", "-S", "--unset", "--chdir", "--split-string"}, "nice": {"-n", "--adjustment"},
                "ionice": {"-c", "-n", "-p", "-P", "-u", "--class", "--classdata", "--pid", "--pgid", "--uid"},
                "xargs": {"-n", "-I", "-L", "-P", "-d", "-E", "-s", "-a", "-J", "-R", "--max-args", "--max-lines", "--max-procs", "--delimiter", "--arg-file", "--max-chars"},
                "time": {"-f", "-o", "--format", "--output"}, "timeout": {"-s", "-k", "--signal", "--kill-after"}, "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
                "caffeinate": {"-t", "-w"}, "exec": {"-a"}, "flock": {"-w", "-E", "--wait", "--timeout", "--conflict-exit-code"},
                "chrt": {"-T", "-P", "-D", "--sched-runtime", "--sched-period", "--sched-deadline"},
                "strace": {"-e", "-o", "-p", "-s", "-u", "-a", "-b", "-E", "-I", "-O", "-P", "-S", "-X"},
                "ltrace": {"-e", "-o", "-p", "-s", "-u", "-a", "-A", "-D", "-F", "-l", "-n", "-x"}}  # a wrapper's options that take a value
GIT_WRAP_POS = {"timeout": 1, "flock": 1, "taskset": 1, "chrt": 1}  # operands a wrapper takes before the command (`timeout 5 git …`, `flock f git …`)
# commands that only print, search or compare text: a `git …` among their words is data, not a command the backstop flags
TEXT_CMDS = {"echo", "printf", "print", "cat", "grep", "egrep", "fgrep", "rg", "ag", "ack", "sed", "awk", "head", "tail", "less", "more", "wc", "sort",
             "uniq", "tr", "cut", "man", "help", "tldr", "which", "type", "whatis", "apropos", "jq", "yq", "test", "[", "[[", "true", "false", "read",
             "export", "alias", "unalias", "history", "diff", "cmp", "column", "fold", "fmt", "nl", "tee", "printenv", "basename", "dirname",
             "gh", "hub", "glab", "curl", "wget", "http", "claude"}  # and tools that send text (a PR title, a request body), never run it
GIT_RUNNERS = {"eval": set(), "watch": {"-n", "--interval"}}  # commands that run the rest of their words as one command line (with their options that take a value)
SHELL_OPT_ARG = {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}  # a shell's options that take a value (before -c's command string)
SHELL_DEPTH = 6  # how deep a command line inside a command line (`bash -c "eval '…'"`) is read
TOO_DEEP = "\x00too-deep"  # the segment shell_segments adds for a git word it did not read at that depth


def wrap_scan(words):
    """(index of the first word after leading VAR=x assignments and wrappers with their options and operands — sudo [-u user],
    env [-i] [-u NAME] [K=V], nice [-n N], timeout [-s SIG] N, xargs [-n N] [-I X], if/then/do/!, … —, the `env -S '<line>'` strings met)."""
    i, split = 0, []
    while i < len(words):
        b = os.path.basename(words[i])
        if re.match(r"^[A-Za-z_]\w*=", words[i]):
            i += 1
        elif b in GIT_WRAP:
            i += 1
            while b not in GIT_WRAP_KW and i < len(words) and words[i].startswith("-") and len(words[i]) > 1:
                w = words[i]
                if b == "env" and (w in ("-S", "--split-string") or w.startswith(("-S", "--split-string="))):
                    v = words[i + 1] if w in ("-S", "--split-string") and i + 1 < len(words) else w.split("=", 1)[1] if "=" in w else w[2:]
                    split.append(" ".join([v] + words[i + (2 if w in ("-S", "--split-string") else 1):]))  # env -S splits the string into the command
                i += 2 if w in GIT_WRAP_ARG.get(b, ()) else 1
            for _ in range(GIT_WRAP_POS.get(b, 0)):
                i += 1 if i < len(words) else 0
        else:
            break
    return i, split


def wrap_end(words):
    """Index of the first word after leading VAR=x assignments and wrappers (see wrap_scan)."""
    return wrap_scan(words)[0]


def _tokenize(cmd):
    """(segments, separators, heredocs) of a command line: one word list per simple command, split on && || ; | & ( ) ` $( and newlines,
    quotes removed; separators[k] is what stood before segment k (`|` for a pipe); heredocs = [(owner words, body, the segment after on its line)]."""
    out, seps, docs, words, cur, i, n = [], [], [], [], None, 0, len(cmd)
    sep = [""]
    def end_word():
        nonlocal cur
        if cur is not None:
            words.append(cur)
            cur = None
    def end_cmd():
        nonlocal words
        end_word()
        if words:
            out.append(words)
            seps.append(sep[0])
            sep[0] = ""
        words = []
    while i < n:
        c = cmd[i]
        if c == "\\" and i + 1 < n:
            cur = (cur or "") + cmd[i + 1]
            i += 2
        elif c == "$" and cmd.startswith("$'", i):
            i += 1  # $'…' (ANSI-C quoting): read as '…'
        elif c in "'\"":
            j = i + 1
            buf = ""
            while j < n and cmd[j] != c:
                if c == '"' and cmd[j] == "\\" and j + 1 < n and cmd[j + 1] in '$`"\\\n':
                    j += 1  # inside "…" a backslash escapes only $ ` " \ and a newline; before anything else it stays (as the shell keeps it)
                buf += cmd[j]
                j += 1
            cur = (cur or "") + buf
            i = j + 1
        elif c in " \t":
            end_word()
            i += 1
        elif cmd.startswith("<<<", i):
            end_word()
            words.append("<<<")  # a here-string: the next word is the command's stdin
            i += 3
        elif cmd.startswith("<<", i):
            m = re.match(r"<<-?\s*(['\"]?)([A-Za-z_][\w]*)\1", cmd[i:])
            end_word()
            if not m:
                i += 2
                continue
            i += m.end()
            nl = cmd.find("\n", i)  # the rest of this line still holds commands; the body starts on the next one
            rest_end = n if nl < 0 else nl
            t_out, t_seps, t_docs = _tokenize(cmd[i:rest_end]) if rest_end > i else ([], [], [])
            body = cmd[rest_end + 1:] if nl >= 0 else ""
            em = re.search(r"^[ \t]*" + re.escape(m.group(2)) + r"[ \t]*$", body, re.M)
            owner = list(words)
            end_cmd()
            docs.append((owner, body[:em.start()] if em else body, t_out[0] if t_out and t_seps[0] in ("|", "|&") else None))
            out.extend(t_out)
            seps.extend(t_seps)
            docs.extend(t_docs)
            i = n if not em else rest_end + 1 + em.end()
        elif c in "\n;&|()`" or (c == "$" and cmd.startswith("$(", i)):
            end_cmd()
            j = i + 1
            while j < n and cmd[j] in "&|":
                j += 1
            sep[0] = cmd[i:j]
            i = j
        else:
            cur = (cur or "") + c
            i += 1
    end_cmd()
    return out, seps, docs


def echo_text(words):
    """The text an `echo …` / `printf …` segment writes (a shell that reads it takes it as a command line), else ''."""
    if not words or os.path.basename(words[0]) not in ("echo", "printf"):
        return ""
    rest = words[1:]
    while rest and re.fullmatch(r"-[neE]+", rest[0]):
        rest = rest[1:]
    return " ".join(rest).replace("\\n", "\n")


def shell_input(seg, j):
    """What the shell at seg[j] runs: ('c', line) for `-c '<line>'` (any flag group carrying c, `--` allowed before the string),
    ('here', line) for `<<< '<line>'`, ('stdin', None) when it reads its commands from stdin (no script file), ('file', None) otherwise."""
    k, has_c, here = j + 1, False, None
    while k < len(seg):
        w = seg[k]
        if w == "<<<":
            here = seg[k + 1] if k + 1 < len(seg) else ""
            k += 2
        elif w == "--":
            k += 1
            break
        elif w in SHELL_OPT_ARG:
            k += 2
        elif re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", w) or w == "--command":
            has_c = True
            k += 1
        elif (w.startswith("-") or w.startswith("+")) and len(w) > 1:
            k += 1
        else:
            break
    while k < len(seg) and seg[k] == "<<<":
        here = seg[k + 1] if k + 1 < len(seg) else ""
        k += 2
    if has_c:
        return ("c", seg[k]) if k < len(seg) else ("file", None)
    if here is not None:
        return "here", here
    return ("stdin", None) if k >= len(seg) else ("file", None)


def shell_segments(cmd, depth=0):
    r"""A shell command as [[word, …], …], one list per simple command: split on && || ; | & and newlines, quotes removed (a quoted
    string is one word, so text inside a commit message is never a command), heredoc bodies skipped. A command line run by another
    command is read through too: `bash -c "…"`, a string, an echo or a heredoc that a shell reads as its input, `eval "…"`,
    `watch "…"`, `env -S "…"`, `find … -exec <cmd> \;`."""
    segs, seps, docs = _tokenize(cmd)
    out = list(segs)
    if depth >= SHELL_DEPTH:
        if "git" in re.sub(r"[\\'\"]", "", cmd).lower():
            out.append([TOO_DEEP])  # a git word below the depth read: never passed unread (risky_git flags it)
        return out
    inner = lambda line: out.extend(shell_segments(line, depth + 1)) if line and line.strip() else None
    for owner, body, piped_to in docs:  # a heredoc a shell reads: the body is a script
        j = wrap_end(owner)
        if (j < len(owner) and os.path.basename(owner[j]) in GIT_SHELLS and shell_input(owner, j)[0] == "stdin") or \
                (piped_to and wrap_end(piped_to) < len(piped_to) and os.path.basename(piped_to[wrap_end(piped_to)]) in GIT_SHELLS and shell_input(piped_to, wrap_end(piped_to))[0] == "stdin"):
            inner(body)
    for k, seg in enumerate(segs):
        j, split = wrap_scan(seg)
        for line in split:
            inner(line)
        if j >= len(seg):
            continue
        b = os.path.basename(seg[j])
        if b in GIT_SHELLS:
            kind, line = shell_input(seg, j)
            if kind in ("c", "here"):
                inner(line)
            elif kind == "stdin" and k and seps[k] in ("|", "|&"):
                inner(echo_text(segs[k - 1]))  # an echo the shell reads
            elif seg[-1] == "<" and k + 1 < len(segs) and seps[k + 1] == "(":
                inner(echo_text(segs[k + 1]) or " ".join(segs[k + 1]))  # an echo handed over as a file
        elif b in GIT_RUNNERS:
            x = j + 1
            while x < len(seg) and seg[x].startswith("-") and len(seg[x]) > 1:
                x += 2 if seg[x] in GIT_RUNNERS[b] else 1
            inner(" ".join(seg[x:]))
        elif b == "find":
            x = j + 1
            while x < len(seg):
                if seg[x] in ("-exec", "-execdir", "-ok", "-okdir"):
                    e = next((y for y in range(x + 1, len(seg)) if seg[y] in (";", "+")), len(seg))
                    if e > x + 1:
                        inner(" ".join(shlex.quote(w) for w in seg[x + 1:e]))  # the command find runs, its words as given
                    x = e
                x += 1
    return out


def git_args(words):
    """(subcommand, args, config) of a simple command that runs git — leading VAR=x, env, sudo and git's global options (-C dir, -c k=v, …)
    skipped; config = the `-c key=value` pairs (keys lower-cased) — else None."""
    i = wrap_end(words)
    if i >= len(words) or os.path.basename(words[i]).lower().lstrip("$") not in ("git", "git.exe"):  # `$"git"` (locale quoting) is git too
        return None
    i += 1
    conf = {}
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-c" and i + 1 < len(words) and "=" in words[i + 1]:
            k, v = words[i + 1].split("=", 1)
            conf[k.strip().lower()] = v
        i += 2 if words[i] in GIT_OPT_ARG else 1
    return (words[i], words[i + 1:], conf) if i < len(words) else None


def risky_git_op(sub, args):
    """The risky operation a git subcommand with these arguments is (`push --force`, `reset --hard`, …), or None. Read-only git is never one."""
    flags = [a for a in args if a.startswith("-")]
    short = lambda ch: any(re.match(r"^-[A-Za-z]*" + ch + r"[A-Za-z]*$", a) for a in args)
    verb = lambda takes=(): next((a for x, a in enumerate(args) if not a.startswith("-") and not (x and args[x - 1] in takes)), None)  # the first word that is no option (or an option's value)
    if sub == "push":
        f = next((a for a in args if a == "-f" or a.startswith("--force") or (a.startswith("+") and len(a) > 1)), None) or ("-f" if short("f") else None)
        if f:
            return f"push {f}"
        if "--delete" in args or short("d"):
            return "push --delete"
        if "--mirror" in args:
            return "push --mirror"
        if "--prune" in args:
            return "push --prune"
        return "push :<ref>" if any(a.startswith(":") and len(a) > 1 for a in args) else None  # `git push origin :branch` deletes the remote branch
    if sub == "reset":
        return next((f"reset {a}" for a in ("--hard", "--merge", "--keep") if a in args), None)  # a --soft / --mixed reset keeps every change: silent
    if sub == "tag":
        return "tag -d" if "--delete" in args or short("d") else "tag -f" if "--force" in args or short("f") else None
    if sub == "switch":
        if "--force-create" in args or short("C"):
            return "switch -C"
        return "switch -f" if "--force" in args or "--discard-changes" in args or short("f") else None
    if sub == "rebase":
        return None if {"--abort", "--continue", "--skip", "--quit", "--edit-todo", "--show-current-patch"} & set(args) else "rebase"
    if sub == "branch":
        force = "--force" in args or short("f")
        if short("D") or (("--delete" in args or short("d")) and force):
            return "branch -D"  # -d with -f (`-df`, `-d -f`, `--delete --force`) is -D
        if short("M") or short("C") or (("--move" in args or "--copy" in args or short("m") or short("c")) and force):
            return "branch -M" if short("M") or "--move" in args or short("m") else "branch -C"
        return "branch -f" if force else None
    if sub == "rm" and ("--force" in args or short("f")) and not ("--cached" in args or "--dry-run" in args or short("n")):
        return "rm -f"  # a forced `git rm` drops uncommitted edits, as `checkout -- .` does
    if sub == "clean":
        dry = "--dry-run" in args or short("n")
        return None if dry or not ("--force" in args or short("f")) else "clean -f"
    if sub == "checkout":
        if "--force" in args or short("f"):
            return "checkout -f"
        if short("B"):
            return "checkout -B"
        if "--" in args and args.index("--") + 1 < len(args):
            return "checkout -- <paths>"
        if "." in args:
            return "checkout ."
        pos = [a for x, a in enumerate(args) if not a.startswith("-") and not (x and args[x - 1] in ("-b", "-B", "--orphan"))]
        return "checkout <commit> <paths>" if len(pos) >= 2 else None  # files taken from a commit: their uncommitted edits are gone
    if sub == "restore":
        staged = "--staged" in args or short("S")
        return "restore" if not staged or "--worktree" in args or short("W") else None
    if sub == "stash":
        v = verb(("-m", "--message"))
        return f"stash {v}" if v in ("drop", "clear") else None
    if sub in ("filter-branch", "filter-repo"):
        return sub
    if sub == "pull":
        return "pull --rebase" if any(a in ("-r", "--rebase") or (a.startswith("--rebase=") and a != "--rebase=false") for a in args) else None
    if sub == "submodule":
        return "submodule deinit -f" if verb() == "deinit" and ("--force" in args or short("f")) else None
    if sub == "commit":
        return "commit --amend" if "--amend" in flags else None
    if sub == "update-ref":
        if "-d" in args:
            return "update-ref -d"
        if "--stdin" in args:
            return "update-ref --stdin"
        pos = [a for x, a in enumerate(args) if not a.startswith("-") and not (x and args[x - 1] == "-m")]
        return "update-ref <ref> <new>" if len(pos) >= 2 else None  # sets a ref (a branch moved anywhere)
    if sub == "gc":
        return next((f"gc {a}" for a in ("--prune=now", "--prune=all") if a in args), None)
    if sub == "reflog":
        v = verb()
        if v == "delete":
            return "reflog delete"
        return "reflog expire" if v == "expire" and any(re.fullmatch(r"--expire(-unreachable)?=(now|all)", a) for a in args) else None
    if sub == "worktree":
        return "worktree remove --force" if verb() == "remove" and ("--force" in args or short("f")) else None
    if sub == "config":
        k = next((x for x, a in enumerate(args) if a.lower().startswith("alias.")), None)
        reads = {"--get", "--get-all", "--get-regexp", "--unset", "--unset-all", "-l", "--list", "get", "unset", "list", "--remove-section", "--rename-section"}
        return "config alias.*" if k is not None and k + 1 < len(args) and not (reads & set(args[:k])) else None  # an alias can hide any of the above
    return None


def risky_words(words, depth=0):
    """The risky git operation one simple command is, or None: a `-c alias.x=…` alias is read through (`!…` as a shell line), and
    `git submodule foreach <cmd>` reads <cmd>."""
    ga = git_args(words)
    if not ga:
        return None
    sub, args, conf = ga
    al = conf.get("alias." + sub.lower())
    if al is not None and depth < SHELL_DEPTH:
        if al.lstrip().startswith("!"):
            return risky_git(al.lstrip()[1:], depth + 1)
        rest = [w for s in _tokenize(al)[0][:1] for w in s]
        more = [x for k, v in conf.items() if k != "alias." + sub.lower() for x in ("-c", f"{k}={v}")]  # this alias is spent: no loop
        return risky_words(["git"] + more + rest + args, depth + 1)
    if sub == "submodule" and "foreach" in args and depth < SHELL_DEPTH:
        rest = args[args.index("foreach") + 1:]
        while rest and rest[0].startswith("-"):
            rest = rest[1:]
        return risky_git(" ".join(rest), depth + 1)
    return risky_git_op(sub, args)


def git_env_alias(words):
    """`GIT_CONFIG_PARAMETERS=…alias.x=…` / `GIT_CONFIG_KEY_n=alias.x` before the command: an alias defined from the environment."""
    pre = words[:wrap_end(words)]
    return any(re.match(r"^GIT_CONFIG_(PARAMETERS|KEY_\d+)=.*\balias\.", w, re.I) for w in pre)


# commands that run a quoted string as a command line (`su -c '…'`, `ssh host '…'`, `docker exec c sh -c …`): the backstop reads git in their quoted words
# commands whose quoted strings are data, never run as a command line: a `for`/`select`/`case` word list, and a script language's
# program unless the program itself runs a command (BACKSTOP_EXEC). Any other command keeps its quoted strings read: an unknown
# runner (`bash.exe -c`, `busybox sh -c`, `doas`, `powershell -Command`, …) may run them.
BACKSTOP_DATA = {"for", "select", "case", "python", "python3", "python2", "py", "node", "deno", "bun", "ruby", "perl", "php", "lua", "rscript", "julia"}
# a quoted string that runs a command itself (a script language's `subprocess`, `os.system`, `exec(`, backticks, …): its git words are read too
BACKSTOP_EXEC = re.compile(r"subprocess|\bos\.(system|popen|exec|spawn)|popen|\bsystem\b|\bexec\w*\s*\(|spawn|child_process|shell_exec|passthru|proc_open|"
                           r"do shell script|\bqx\s*[({\[/|]|%x[({\[]|`|getruntime|processbuilder|start-process|invoke-expression|\biex\b|command::new", re.I)


def backstop(words):
    """A git command the parser did not read: a simple command whose own word is not git (an unknown runner, `su -c '…'`, a script
    language's `-c`, …) and not a text command (TEXT_CMDS), with a `git` word among its words — the words after that `git` are read
    as a git command line, and a risky one is reported "not fully parsed". A quoted string (a word with a space in it) is data — a `for`
    list, a script language's program — only for the commands in BACKSTOP_DATA, and not when the string runs a command itself
    (BACKSTOP_EXEC); any other command's quoted strings are read, since it may run them."""
    i = wrap_end(words)
    if i >= len(words):
        return None
    head = os.path.basename(words[i]).lower()
    if head in ("git", "git.exe") or head in TEXT_CMDS or head in GIT_SHELLS or head in GIT_RUNNERS or head == "find":
        return None  # git itself was read; text is data; shells, runners and find -exec are read through by shell_segments
    data = head in BACKSTOP_DATA or bool(re.fullmatch(r"python\d+(\.\d+)?", head))
    parts = []
    for w in words[i + 1:]:
        t = re.sub(r"[\\'\"`]", "", w).lower()
        if data and re.search(r"\s", w) and not BACKSTOP_EXEC.search(w):
            t = t.replace("git", "g_t")  # a quoted string the command does not run: its git words are text
        parts.append(t)
    text = " ".join(parts)
    for m in re.finditer(r"(?:^|[\s(\[{,;|&=])git(?:\.exe)?(?=[\s,\])}]|$)", text):
        rest = re.split(r"[;|&\n]", text[m.end():], maxsplit=1)[0]
        toks = [t for t in re.split(r"[\s,\[\](){}]+", rest) if t]
        try:
            op = risky_words(["git"] + toks, SHELL_DEPTH)  # at the depth cap: no further nesting from here
        except Exception:
            op = "git command"
        if op:
            return f"{op}, not fully parsed"
    return None


def var_not_git(cmd, word):
    """True when the command word `$VAR` / `${VAR}` is set on this same line, before its first use, to a plain value that is not git
    (`D=/usr/local/share/dotnet/dotnet; $D restore`): every mention of VAR is a use or such a stand-alone assignment (ended by ; && or a
    newline). A value from a substitution, `read VAR`, `for VAR in`, an unset VAR or a `$"git"` stays unknown (False)."""
    m = re.fullmatch(r"\$(?:([A-Za-z_]\w*)|\{([A-Za-z_]\w*)\})", word)
    name = m and (m.group(1) or m.group(2))
    if not name or "git" in name.lower():
        return False
    first_set = first_use = None
    for v in re.finditer(r"(?<![\w])" + name + r"(?![\w])", cmd):
        s, e = v.start(), v.end()
        if cmd[max(0, s - 1):s] == "$" or (cmd[max(0, s - 2):s] == "${" and cmd[e:e + 1] == "}"):
            first_use = s if first_use is None else first_use
            continue
        a = re.match(r"=(?:'([^'$`\\]*)'|\"([^\"$`\\]*)\"|([^\s;&|()<>'\"$`\\]*))[ \t]*(?:;|&&|\n)", cmd[e:])
        val = a and next((g for g in a.groups() if g is not None), "")
        if not val or os.path.basename(val).lower() in ("git", "git.exe") or re.search(r"(?<![a-z0-9])git(?![a-z0-9])", val.lower()):
            return False  # not a plain assignment, or one that names git
        first_set = s if first_set is None else first_set
    return first_set is not None and first_use is not None and first_set < first_use


def risky_git(cmd, depth=0):
    """The first risky git operation in a Bash command line, or None. Fails closed: a line the parser cannot read (too deep, or an
    error inside it) that holds a git word is reported, never passed."""
    if not depth and "git" not in re.sub(r"[\\'\"]", "", cmd).lower():  # cheap pre-filter, after de-quoting and lower-casing (g\it, gi""t, GIT still reach the parser)
        return None
    try:
        segments = shell_segments(cmd, depth)
        segs, seps, _ = _tokenize(cmd)
    except Exception:  # RecursionError on a pathological line included
        return "git command not fully parsed"
    for k, words in enumerate(segs):  # a command whose name the shell reads from a variable (`$G push -f`) or a substitution (`$(echo git) push -f`)
        j = wrap_end(words)
        if j >= len(words):
            continue
        if words[j].startswith("$") and j + 1 < len(words):
            op = None if var_not_git(cmd, words[j]) else risky_git_op(words[j + 1], words[j + 2:])
        elif k and seps[k] in (")", "`") and any("git" in w.lower() for w in segs[k - 1]):
            op = risky_git_op(words[j], words[j + 1:])
        else:
            continue
        if op:
            return f"{op}, its command from a variable or substitution, not fully parsed"
    for words in segments:
        if words == [TOO_DEEP]:
            return f"git nested more than {SHELL_DEPTH} shells deep, not read"
        if git_env_alias(words):
            return "config alias.* via the environment"
        try:
            op = risky_words(words, depth) or backstop(words)
        except Exception:
            return "git command not fully parsed"
        if op:
            return op
    return None


def git_guard_mode(cwd):
    """`- Git guard = warn | deny | off` (default warn)."""
    return select_override(cwd, "Git guard")


def git_guard(data):
    """PreToolUse on Bash: a risky git command (risky_git_op: force push, reset --hard, rebase, branch -D, clean -f, checkout -- paths, restore,
    stash drop, filter-branch, commit --amend, update-ref, gc --prune=now, push --delete / :ref / --mirror, tag -d, checkout|switch -f, …) from
    anyone but abofles:abofles-git. Prints the note (or the denial) and returns True when it did. A payload with no agent_type is the main session."""
    if data.get("tool_name") != "Bash":
        return False
    cmd = (data.get("tool_input") or {}).get("command") or ""
    op = risky_git(cmd)
    if not op:
        return False
    if (data.get("agent_type") or "") == "abofles:abofles-git":  # only this plugin's agent: another plugin's `x:abofles-git` is not it
        return False
    sid = data.get("session_id", "")
    try:
        st = load_state(sid) if sid else {}
    except Exception:
        st = {}
    mode = git_guard_mode(project_root(data, st))
    if mode == "off":
        return False
    msg = f"abofles: risky git ({op}) outside abofles-git — route git work to abofles:abofles-git, or confirm the user asked for it"
    if mode == "deny":
        deny(msg)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg}}))  # context only: the permission flow (the user's prompt) stays untouched
    return True


POLL_LOOP = re.compile(r"(?:^|[\s;&|(!{])(until|while)\s")  # an `until` / `while` loop keyword at a word start (of the code text: poll_code)
POLL_ARG = r"""(?:'([^']*)'|"([^"]*)"|([^\s'"|;&)`<>]+))"""  # the pattern word: single-quoted, double-quoted or bare (a `\x00n\x00` token of poll_code)
POLL_PGREP = re.compile(r"\bp(?:grep|kill)((?:\s+-[-\w]*)*)\s+" + POLL_ARG)  # pgrep / pkill, their options, the pattern
POLL_PSGREP = re.compile(r"\bps\b[^|\n]*\|\s*grep((?:\s+-[-\w]*)*)\s+" + POLL_ARG)  # ps … | grep [opts] pattern
POLL_COUNTER = re.compile(r"\$\(\(\s*\w+\s*[-+]|\(\(\s*\w+\s*(?:\+\+|--|[-+]=)|\(\([^)]*\w(?:\+\+|--)|\blet\s|\bseq\b|\bSECONDS\b"
                          r"|(?:^|[;&|({\n]|\b(?:do|then|else))\s*for\s+(?:\w+\s+in\b|\(\()")  # `i++` only inside `(( ))`; `for` only as the loop keyword (`for x in`, `for ((`)
POLL_CMP = re.compile(r"\$\{?(\w+)\}?\s+-(?:lt|le|gt|ge|eq)\s+\$?\w")  # `$n -lt 5`: a counter unless n holds a probe's count (poll_counter)
POLL_SHELL_C = re.compile(r"\b(?:ba|z|k|da)?sh\s+(?:-\w+\s+)*-\w*c\s*$")  # `bash -c` / `sh -lc` right before a quoted string: that string is code
POLL_TOKEN = re.compile(r"\x00(\d+)\x00")


def poll_counter(code):
    """True when a code text (poll_code) bounds its loop with a counter or limit: POLL_COUNTER, or a `$n -lt N` comparison whose `n` is not
    assigned from a probe (`n=$(pgrep -fc x)` counts processes, it bounds nothing: such a loop still never ends)."""
    if POLL_COUNTER.search(code):
        return True
    for m in POLL_CMP.finditer(code):
        v = re.escape(m.group(1))
        if not re.search(r"(?:^|[\s;&|(])" + v + r"=(?:\$\(|`)[^)`]*\b(?:pgrep|pkill|pidof|ps)\b", code):
            return True
    return False


def poll_close(cmd, i):
    """The index after the `)` that closes the `$(` whose `(` is at cmd[i] (quotes inside skipped), or len(cmd)."""
    depth, q = 0, ""
    while i < len(cmd):
        c = cmd[i]
        if q:
            if c == "\\" and q == '"':
                i += 1
            elif c == q:
                q = ""
        elif c in "'\"":
            q = c
        elif c == "\\":
            i += 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(cmd)


def poll_code(cmd, words, depth=0):
    """The code text of a command line: every quoted string is a `\x00n\x00` token (its text in `words[n]`), heredoc bodies and `#` comments are
    dropped, while a `$(…)` inside double quotes and the string after `bash -c` stay code. So `echo "until pgrep -f x"`, a commit message or a
    heredoc that writes a loop to a file holds no loop."""
    out, i, n, heredocs = [], 0, len(cmd), []
    while i < n:
        c = cmd[i]
        if c == "\\":
            out.append(cmd[i:i + 2])
            i += 2
        elif c in "'\"":
            j, buf = i + 1, []
            while j < n and cmd[j] != c:
                if c == '"' and cmd[j] == "\\" and j + 1 < n:
                    buf.append(cmd[j:j + 2])
                    j += 2
                    continue
                buf.append(cmd[j])
                j += 1
            text = "".join(buf)
            if depth < SHELL_DEPTH and POLL_SHELL_C.search("".join(out)):
                out.append(" " + poll_code(text, words, depth + 1) + " ")
            else:
                words.append(text)
                out.append("\x00%d\x00" % (len(words) - 1))
                if c == '"':
                    k = 0
                    while depth < SHELL_DEPTH and k < len(text):
                        k = text.find("$(", k)
                        if k < 0:
                            break
                        e = poll_close(text, k + 1)
                        out.append(" " + poll_code(text[k:e], words, depth + 1) + " ")
                        k = e
            i = j + 1
        elif c == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            while i < n and cmd[i] != "\n":
                i += 1
        elif cmd.startswith("<<", i) and not cmd.startswith("<<<", i):
            m = re.match(r"<<-?\s*(['\"]?)(\w+)\1", cmd[i:])
            if m:
                heredocs.append(m.group(2))
                out.append(" ")
                i += m.end()
            else:
                out.append(c)
                i += 1
        elif c == "\n" and heredocs:
            out.append("\n")
            rest = cmd[i + 1:].split("\n")
            skip = 0
            while heredocs and skip < len(rest):
                if rest[skip].strip() == heredocs[0]:
                    heredocs.pop(0)
                skip += 1
            i += 1 + sum(len(l) + 1 for l in rest[:skip])
            heredocs = []
        else:
            out.append(c)
            i += 1
    return "".join(out)


def poll_word(g, words):
    """The pattern word of a POLL_PGREP / POLL_PSGREP match, its quote token resolved."""
    pat = next((x for x in g.groups()[1:] if x is not None), "")
    t = POLL_TOKEN.fullmatch(pat)
    return words[int(t.group(1))] if t else pat


def poll_loops(code):
    """(condition, body) of every `until` / `while` loop of a code text: the text between the keyword and its `do`, and from `do` to the next `done`."""
    loops = []
    for m in POLL_LOOP.finditer(code):
        d = re.search(r"(?:^|[\s;&|)])do(?=\s|$)", code[m.end():])
        if not d:
            continue
        cond_end = m.end() + d.start()
        rest = code[m.end() + d.end():]
        e = re.search(r"(?:^|[\s;&|)])done(?=[\s;&|)]|$)", rest)
        loops.append((code[m.end():cond_end], rest[:e.start()] if e else rest))
    return loops


def poll_timed(code):
    """True when a `timeout [opts] N` (or `gtimeout`) of a code text (poll_code) wraps a loop: an `until` / `while` keyword follows it in the same
    simple command (no `;`, `&`, `|` or newline in between), as in `timeout 60 bash -c 'until …'`. A timeout on an earlier or later command, or
    inside the loop body, bounds no loop."""
    for m in re.finditer(r"\bg?timeout\s+(?:-[sk]\s+[^\s;&|]+\s+|-\S+\s+)*(?:\d[\w.]*|\$\{?\w+\}?)", code):  # `-s KILL` / `-k 5` take an argument; `$T` is a duration
        if POLL_LOOP.search(re.split(r"[;&|\n]", code[m.end():], maxsplit=1)[0] + " "):
            return True
    return False


def poll_self_match(cmd):
    """The `pgrep -f` / `ps | grep` pattern of a wait loop that matches the loop's own command line (so the count is never 0 and the loop never ends):
    (tool, pattern) or None. Read on the code text (poll_code: quoted text, heredoc bodies and comments are no loop); the probe must sit in an `until` /
    `while` condition, or in the body of a loop that sleeps. No `timeout N` wrapper, no counter or limit (POLL_COUNTER: `i=$((i+1))`, `-lt N`,
    `seq`) and no `grep -v grep`; the pattern is tried as a regex against the command line itself (what `pgrep -f` sees), so a bracketed `[t]est`
    (which does not match its own text) passes."""
    words = []
    code = poll_code(cmd, words)
    loops = poll_loops(code)
    if not loops or poll_timed(code) or poll_counter(code):
        return None
    for g in re.finditer(r"\bgrep\s+(?:-\w+\s+)*-\w*v\w*\s+([^\s;&|)]+)", code):
        t = POLL_TOKEN.fullmatch(g.group(1))
        if (words[int(t.group(1))] if t else g.group(1)) == "grep":
            return None
    for cond, body in loops:
        for part in (cond, body) if re.search(r"\bsleep\b", body) else (cond,):
            found = [("pgrep -f" if g.group(0).startswith("pgrep") else "pkill -f", g) for g in POLL_PGREP.finditer(part)
                     if re.search(r"(?:^|\s)(?:-[a-zA-Z0-9]*f[a-zA-Z0-9]*|--full)(?=\s|$)", g.group(1))]
            found += [("ps | grep", g) for g in POLL_PSGREP.finditer(part)]
            for tool, g in found:
                pat = poll_word(g, words)
                if not pat or "$" in pat or "\x00" in pat:
                    continue  # a variable: its value is not in the text
                try:
                    hit = re.search(pat, cmd) is not None
                except re.error:
                    hit = pat in cmd
                if hit:
                    return tool, pat
    return None


def poll_unbounded(data):
    """A background Bash call whose command (its code text: poll_code) is an `until` / `while` loop with `sleep` and no bound (no `timeout N`, no
    counter, no `seq` / `for` limit, no `kill -0` / `wait` on a PID): it runs until killed when its condition never turns."""
    ti = data.get("tool_input") or {}
    if ti.get("run_in_background") is not True:
        return False
    code = poll_code(ti.get("command") or "", [])
    return bool(any(re.search(r"\bsleep\b", body) for _, body in poll_loops(code))
                and not poll_timed(code) and not re.search(r"\bkill\s+-0\s|\bwait\b", code) and not poll_counter(code))


def poll_guard_mode(cwd):
    """`- Poll guard = warn | deny | off` (default deny: the self-matching loop never ends, so it is blocked)."""
    return select_override(cwd, "Poll guard")


def poll_guard(data):
    """PreToolUse on Bash, the main session and agents: a wait loop that never ends. A self-matching wait (poll_self_match: `pgrep -f x` in a
    loop that has `x` in its own command line) is denied, or only warned under `Poll guard = warn`; an unbounded background poll (poll_unbounded) is
    a note only. Prints the note (or the denial) and returns True when it did. Fails open: a parse error says nothing."""
    if data.get("tool_name") != "Bash":
        return False
    try:
        cmd = (data.get("tool_input") or {}).get("command") or ""
        hit = poll_self_match(cmd)
        loose = not hit and poll_unbounded(data)
        if not hit and not loose:
            return False
        sid = data.get("session_id", "")
        try:
            st = load_state(sid) if sid else {}
        except Exception:
            st = {}
        mode = poll_guard_mode(project_root(data, st))
    except Exception:
        return False
    if mode == "off":
        return False
    if hit:
        tool, pat = hit
        fix = ("[" + pat[0] + "]" + pat[1:]) if pat[0].isalnum() else "[x]" + pat
        msg = (f"abofles: self-matching wait — `{tool} {pat}` matches this loop's own command line, so the count never reaches 0 and the loop never ends. "
               f"Bracket the first character (`{'ps aux | grep' if tool == 'ps | grep' else tool} '{fix}'`), wait on a PID (`wait $PID`, `while kill -0 $PID`), or wrap it in `timeout N`")
        if mode == "deny":
            deny(msg)
    else:
        msg = ("abofles: unbounded background poll — this `until` / `while` loop with `sleep` has no bound, so it runs until killed if its condition never turns. "
               "Wrap it in `timeout <N> bash -c '…'` or count the rounds (`i=$((i+1)); [ $i -ge N ] && break`)")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg}}))  # context only: the permission flow (the user's prompt) stays untouched
    return True


