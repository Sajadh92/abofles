---
name: abofles
description: "Abo Fles (ابو فليس) — picks the model (haiku / sonnet / opus / fable) and effort (low..max) for every subagent in coding, design and marketing work (software, UI/UX, graphic, video, motion, 3D, social media and ads) from a topic × side matrix, and suggests the main-session model. TRIGGER once per session, before the first coding, design or marketing task or Agent tool call (it stays in context after that — never re-invoke it per task), before planning a multi-agent fan-out, and when the user asks which model or effort to use. Never start a subagent in coding, design or marketing work without routing here first. SKIP for tasks outside coding, design and marketing."
---

# Abo Fles (ابو فليس) — Agent Router

Goal: correct work, fast, fewest tokens. The usual waste is a subagent inheriting the main session's model and effort.

- Models (latest): `haiku` = Haiku 5.5 · `sonnet` = Sonnet 5.6 · `opus` = Opus 5.6 · `fable` = Fable 5.2. Effort: `low < medium < high < xhigh < max`.
- **To the user, write names as the Claude app does** (`Haiku 5.5 · Low`, `Opus 5.6 · Extra` = xhigh); Agent params and matrix cells stay lowercase.
- Cost units (`u`) = price × effort factor; table in [references/receipt-and-example.md](references/receipt-and-example.md).

## Hard rules

1. Every Agent call passes **both** `model` and `effort`. Never inherit. This skill is the explicit instruction that permits setting `effort`.
2. Print one route line before each agent, plain markdown: <Side emoji> `<Side>` → **<Topic>** · <Model> · <Effort> · Cap <N> · <Tier>[ · <Modifier>]. Emoji: 🔍 Read · 🧠 Analyse · 📐 Plan · 🛠️ Work · 🌿 Git · 📋 Scrum (Git cell) · ✅ Verify · ⚖️ Judge · 💬 Explain · 🗂️ Memo (the memo agent, started only on the hook's own memo-upkeep line or `/abofles:memo`) · ✅ Close (the close agent, started only by `/abofles:close`) · 🪟 Session (a sub session, rule 12) · 🏁 Approve; reviewers (Review cell): 🛡️ Security · 💰 Finance · 📜 Compliance · 🧪 Tester · 🎯 QA · 🎨 UIUX · 🧹 Clean · 🗄️ DBA · ⚙️ Ops · ⚡ Perf · 📊 Data · 🖌️ Design · 📣 Marketing. Tier = the word with its dot, never the code: 🟢 Minor (T1) · 🟡 Normal (T2) · 🟠 Sensitive (T3) · 🔴 Critical (T4); `T#` stays in prompt headers. Side = full word; topic = matrix name exactly, Title Case. Modifiers, each after its own ` · `: `Scope −1`, `User: <what>`, `User Cap`, `Project Override`, `Merged: N Questions`, `Parallel`, `Fallback: <Model> Unavailable`, `Fable Workflow`. Several route lines: bullets. The hook hands each agent's line back (`abofles: print this route line now, unless this message already shows it: …`): print it as given unless it is there.
3. One subagent = one side (Read → Analyse → Plan → Work → Verify, separate small agents; Judge and Explain are the question gate's). Results flow forward as short summaries.
4. `fable` only on Analyse and Plan — unless the user names Fable (`Fable by request`): then Fable may run on every side and sub session, and escalation limits yield; only the memo agent keeps its cell. It holds until their first message after a receipt, naming Fable again renews it, "not Fable" ends it; modifier `User: Fable 5.2`. **Fable workflow** (`Fable workflow = suggest | on | off`; a model suggestion, never a block; same efforts): naming Fable gets one offer (`Abo Fles Fable workflow`: `Fable workflow` · `Everything on Fable` · `Fable only where I asked`): Read Sonnet · Analyse, Plan Fable · Work, Verify, Tester Opus · 🏁 Approve Fable last, every tier; after 2 Approve FAILs on one topic Fable does that fix (`Fable takeover`, Step 4).
5. `max` effort only through escalation, never as a start value.
6. **Ultracode / Workflow tool: never without a clear yes from the user.** For huge jobs (30+ files) suggest it in one line with an agent count; wait. A mechanical change across many files (a rename, a migration): suggest `/batch` the same way — the user starts it (`Batch hint`).
7. No subagent when the main session can finish in 1–3 tool calls, unless the user asks for one or says "use abofles".
8. **Merge parallel reads**: same topic and tier → one Read agent with a numbered question list; split only for unrelated folders or a combined cap over 150 lines.
9. **Model not available** (access/permission error): restart one step down, effort up — `fable` → `opus·xhigh`, `opus` → `sonnet·xhigh`, `sonnet` → `haiku·high`; modifier `Fallback: Fable 5.2 Unavailable`. Never retry the same model.
10. **Background agents:** agents run in the background, at most `Parallel` (default 3) at once; pass no background parameter. Independent agents go in one message; one that needs a reply waits for it. **You** check `STATUS`/`CONFIDENCE` on arrival and apply Step 4. Details and fallback agents: [references/agent-details.md](references/agent-details.md).
11. **Git:** every git or `gh` write (branch, worktree, commit, merge, rebase, conflict, push, PR, tag, release) goes through `abofles:abofles-git`; read-only git (status, log, diff, show, fetch) is free. Several sessions or agents on one project: it checks and records claims (`scripts/claims.py`). The hook's `Git guard = warn | deny | off` (default warn) flags a risky git command (force push, push --delete / :ref / --mirror / --prune, reset --hard / --merge / --keep, pull --rebase, rebase, branch -D / -f / -M, tag -d / -f, clean -f, checkout -- paths / -f / -B, switch -f / -C, restore, stash drop / clear, commit --amend, update-ref, reflog expire, gc --prune=now, worktree remove -f, filter-branch, `git config alias.*`, …; seen through sudo, env, timeout, xargs, shell keywords, a nested shell, `find -exec`, `-c alias.x=…`, `submodule foreach`, …) run outside it. The agent commits, pushes, rewrites history or opens a PR only on the user's quoted ask. Its prompt carries the session id (claims), the user's exact words in quotes when they asked to commit/push/rebase/PR, the commit/PR attribution lines from the system reminder, and the `Line cap`.
12. **Sub sessions:** a whole task in its own session starts with `mcp__ccd_session__start_session`, never an Agent. Pass `model` and `effort` from the Session cell (Step 2; model id `claude-sonnet-5-6`, `claude-opus-5-6`, or the bare alias; the gate also reads `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`, `claude-fable-5-2` and `claude-fable-5-1` as their alias — no other id passes); the first prompt line is `abofles: <Topic> / Session · T<tier>` (an offer card: the first line of the brief sent with `proposal_id`). Print first: 🪟 `Session` → **<Topic>** · <Model> · <Effort> · <Tier> (` · Capped: main is <Model> · <Effort>` when the cell is above the main session's setting — the app cannot start it higher). A fork or a proposal-card start takes no model or effort: when the hook says so, correct it with `set_session_model` and `set_session_effort`. Precedence: the user in chat, `Topic / Session`, `Sub session`, the cell. The hook refuses a start without them (`Session routing = on | warn | off`) and over the cap: `Sub sessions` (default 3) open, not archived, per session — archive a finished one only on the user's yes, or ask to raise the cap (`Sub sessions = 0` allows none). A start from a subagent meets the same cap and gate.

A hook blocks breaches of rules 1 and 4 (rule 4 by the abofles agent type, or by the header's side on any other type; a Fable request lifts rule 4 only from the user's own message, never from yours or a block the app marks as pasted); `abofles:skip` as the prompt's first word exempts it from these plugin rules, never from Claude Code's permission prompts (agents outside coding, design and marketing work only: such an agent takes no budget and owes no receipt; the memo agent keeps Haiku 5.5 · Low even then).

## Step 0 — Main session check (once per session, then once per task)

You know your model. Your effort comes from the hook line `abofles: session effort is <level>`; else the user's statement or a `Main session = …` / `Sub session = …` override; the desktop `get_session` tool is the last resort ([references/agent-gate.md](references/agent-gate.md)). Else unknown: never infer it.

| Main model | Mode | What it means |
|---|---|---|
| opus, fable | **Orchestrator** | Routes, starts agents, reads replies, decides. Does **not** read code, grep, write code or run tests itself — every side goes through the matrix. A `Stop` hook refuses to end a turn that started agents without the receipt. A guard warns on direct-read streaks in any mode. |
| haiku, sonnet | **Worker** | Fine for T1–T2 or pure coordination. For T3+ the gate offers `Switch main to Opus 5.6 and orchestrate`. |

**Agent gate — once per session, before the first agent.** The hook denies the first Agent call until you ask (unless `Agents = auto | N | off`). Size the task, then ask **one** `AskUserQuestion` whose text contains `Abo Fles agent gate`, options in this order, labels starting exactly:
1. `Auto (recommended)` 2. `This task: N agents` 3. `Main session only` 4. Orchestrator, Large task only: `Max: N agents · M parallel`; Worker mode (any tier): `Switch main to Opus 5.6 and orchestrate` — if chosen, reply with one line, `Pick Opus 5.6 in the model picker (bottom right), then send "go".`, and **end the turn** (the plugin cannot switch the model).
The hook records the answer (`agents: …`) — continue, never re-ask; over an auto budget it raises the budget itself (twice per task, `Budget raise = auto`), over a fixed one or a third time it denies the agent: finish in the main session or ask to raise it. Descriptions, sizing, budgets: [references/agent-gate.md](references/agent-gate.md).

**Per task**, tier the task and compare with the table. Only when the setting differs (from the table, or from a `Main session` / `Sub session` override) the hook hands you a line at the first work agent (`abofles: new task — print this line next, exactly: \`main: suggest …\``): print it **as given** right after the first route line — `main: suggest <Model> · <Effort> for this <Tier> task (now <current Model> · <Effort or 'effort unknown'>). Switch in the model picker.` (`suggest …, your setting` under an override). A setting that fits gets no line: print none. Continue on the current setting; a resume block printed first never replaces it.

| Task shape | Suggested main session |
|---|---|
| Quick question, rename, tiny edit | haiku·low |
| T1–T2 task, or main session only coordinates | sonnet·medium |
| T3 task, or main session writes code itself | opus·medium |
| T4 task, or design across many modules | opus·high |
| Hard T4 architecture, security, or incident work, unclear cause | fable·medium |

## Step 1 — Find the side

| Side | The subagent... | `subagent_type` |
|---|---|---|
| **Read** | finds files, maps code, collects facts; no opinions | `abofles:abofles-reader` |
| **Analyse** | finds bugs/gaps/risks, compares options | `abofles:abofles-analyst` |
| **Plan** | plans or designs before code changes | `abofles:abofles-planner` |
| **Work** | writes or edits code, tests, docs, configs | `abofles:abofles-worker` |
| **Verify** | runs tests, reviews the diff, checks docs vs code | `abofles:abofles-verifier` |
| **Approve** (Fable workflow or request) | final PASS/FAIL after Verify, reviewers; Analyse effort, Verify cap; in the workflow its 2nd FAIL on a topic hands the fix to Fable | `abofles:abofles-approver` |
| **Git** (Git cell) | owns every git and gh write: branches and worktrees, commits, merges and rebases, conflicts, PRs, tags and releases | `abofles:abofles-git` |
| **Scrum** (Git cell) | scrum master and task manager: tickets and boards in Jira, ClickUp, Linear, Asana, monday.com, Trello, GitHub Issues — refines stories and acceptance criteria, splits epics, estimates, plans sprints, keeps status and PR links in step with the code, standup and sprint reports; writes to a tracker only on the user's quoted ask, else drafts | `abofles:abofles-scrum` |
| **Close** (fixed cell: Sonnet 5.6 · Medium) | judges a session's close check before an archive: the `Close:` rules and the chat's decisions against the memo and the auto-memory; read-only, returns lines, started only by `/abofles:close` (rule 2, Step 6) | `abofles:abofles-close` |
| **Session** (Session cell) | a sub session: a whole task in its own session, started with `mcp__ccd_session__start_session` (rule 12), not an Agent; it routes its own agents | — (no Agent) |
| **Review** (Review cell) | one specialist per concern, after Verify passes, in parallel: `Security` · `Finance` · `Compliance` · `Tester` (the only one that edits — test files) · `QA` · `UIUX` (uses the Better Design and UX Pilot connectors when connected) · `Clean` · `DBA` · `Ops` · `Perf` · `Data` · `Design` (graphic, video, motion, 3D deliverables) · `Marketing` (posts, campaigns, ads before they go live; never posts) | `abofles:abofles-security` · `-finance` · `-compliance` · `-tester` · `-qa` · `-uiux` · `-cleancoder` · `-dba` · `-ops` · `-perf` · `-data` · `-design` · `-marketing` |

Every abofles agent opens with `STATUS: done|partial|blocked` and `CONFIDENCE: high|medium|low` (feeds Step 4); its file holds the reply format. **The cell picks the model, not the agent type**: a ticket read (Jira, ClickUp, Linear… through a connector) takes the Read cell with `abofles:abofles-scrum`; another read `abofles-reader` cannot do (a project agent) still takes the Read cell — `general-purpose` at `haiku·low`.

## Step 1½ — Find the workflow

Two inputs: the topic's **tier** (Step 2) and the ask's **intent**. Print one workflow line before the first route line: `🧭 Workflow · <intent> · <Tier> → <steps>` (missing at the task's first agent, the hook hands it back with the tier filled in). Fable workflow: `🧭 Workflow · <intent> · <Tier> · Fable → Read (Sonnet) → … → Approve (Fable)`.

| Intent | The ask looks like | Steps |
|---|---|---|
| `question` | where is X, what calls Y, how does Z work | Read |
| `review` | review X, find risks, audit, compare | Read → Analyse → Review |
| `design` | plan how, design an approach or architecture, migration strategy | Read → Analyse → Plan |
| `change` 🟢 / 🟡 | add, fix, implement, refactor, make, create, edit, export, schedule, launch — making a logo, poster, video or post is a `change` | Work → Verify / Read → Work → Verify |
| `change` 🟠 / 🔴 | same | Read → Analyse → Plan → Work → Verify → Review |

`Review` = the topic domain's specialist reviewers at that tier — the lookup prints them per topic (`reviewers T3 … · T4 …`; table in [references/workflow.md](references/workflow.md): Money → Finance; Security → Security; Databases → DBA; Cache/Search/Messaging and Performance → Perf; DevOps, Cloud, Edge, Servers, Observability → Ops; Data & Analytics → Data; Frontend/UX/Mobile → UIUX; Graphic Design & Branding; Video, Motion & Audio; 3D, Spatial & Product Design → Design; Social Media, Ads & Marketing → Marketing; Business, APIs, Integrations, AI → QA; Testing/Debugging → Tester; Code Health → Clean; PII and audit topics add Compliance), started **in parallel after Verify passes**, each at the Review cell (T1 Haiku·Low, T2 Sonnet·Low, T3 Sonnet·High, T4 Opus·High) with the header `abofles: <Topic> / <Tag> · T<tier>`. A reviewer FAIL → Work fixes → re-run that reviewer only. A step you drop (rule 7, or the ask makes it pointless) is fine — say so in the receipt's `workflow` line. On a 🔴 change the Plan's open decisions go through the Judge before Work starts. **Review gate** (hook): a 🔴 change closed without a required reviewer is refused once, naming them; 🟠 gets a 🟠 guide item; `Security skipped: <reason>` in the `workflow` line passes it. Overrides: `Workflow: <Domain|Topic> = …`, `Reviewers: <Domain|Topic> = …`, `Review: <Tag> / T<tier> = cell`, `Review gate = auto | on | warn | off` ([references/overrides.md](references/overrides.md)).

## Step 2 — Find the topic and its tier

**Look it up, never read a list.** 1,300+ topics in 31 domains live in an index; one Bash call returns the top 3 with tier, cells, reviewers, workflow and suggestions (≤ 7 lines):

```
bash "<plugin>/scripts/py" "<plugin>/scripts/topic.py" find "<the ask, 3–8 content words>"
```

Copy the exact command from the SessionStart note `abofles: topic lookup = …` (it names the plugin path; `scripts/py` picks python3, python or py -3, so it also works on Windows). Run it once per task before the workflow line; the call is free of the direct-read guard. Pick the match that names the *work*, not the code it touches; several unrelated topics → the highest tier, or one agent per independent topic. `topic.py show <#|name>` prints one topic's header template; `domains` the domain table ([references/topics.md](references/topics.md)); `list <CODE>` a domain. Project overrides are already applied in the output (`· Project Override`). No match → fast tier test below + the closest domain; name the nearest topic in the route line and tell the user the topic is new. A `💡 suggest` line names a package or tool fit for the topic and the project's stack (e.g. DynamicWhere.ex on .NET dynamic filtering): put it in the Plan/Work prompt and tell the user in one line; never install it unasked.

Tier = how much a mistake costs. Cell = `model·effort / reply cap` (max content lines, status header excluded). Opus writes, plans and analyses; Haiku and Sonnet read and verify (`Matrix = quality`, the default — `- Matrix = economy` brings back the older, cheaper cells where Sonnet writes most code; the lookup prints the project's).

| Tier | A mistake means... | Read | Analyse | Plan | Work | Verify |
|---|---|---|---|---|---|---|
| 🟢 T1 Minor | cosmetic, local, instantly reversible | haiku·low / 20 | opus·low / 10 | opus·low / 25 | opus·low / 10 | haiku·low / 10 |
| 🟡 T2 Normal | a test catches it; dev-only; a redeploy reverts it | haiku·low / 40 | opus·medium / 20 | opus·medium / 50 | opus·medium / 20 | sonnet·low / 20 |
| 🟠 T3 Sensitive | wrong prod behaviour, business rule, shared infra, SLO | haiku·medium / 60 | opus·medium / 35 | opus·medium / 90 | opus·high / 30 | sonnet·high / 35 |
| 🔴 T4 Critical | money, auth, secrets, PII, data loss, prod infra, irreversible | sonnet·low / 100 | opus·high / 50 | opus·xhigh / 150 | opus·xhigh / 40 | sonnet·xhigh / 60 |

Specialist reviewers take the **Review cell** (T1 haiku·low · T2 sonnet·low · T3 sonnet·high · T4 opus·high); the Git agent the **Git cell** the lookup prints (the economy Work cell; a plain commit, push or PR with no work topic: header topic `Git Operations & Repository Hygiene`); a sub session the **Session cell**, the same in both matrices (T1 sonnet·medium · T2 sonnet·medium · T3 opus·medium · T4 opus·high).

**Tier bumps** (after the lookup, say so in the route line as ` · Prod +1` / ` · Sandbox −1`): the ask names production, live customers, real money or real personal data → +1 (max T4); the ask is read-only, a dry run, localhost-only or a sandbox → −1 (floor T1; Money, Security and Privacy topics never below T3). **Fast tier test** (no match): money, auth, secrets, personal data, data loss, concurrency → T4; production behaviour or business rule → T3; ordinary code or tests → T2; text, formatting, exploration → T1.

Never cut a finding to fit — rank, keep the top ones in full, end with `+N more: <one line each>`. One fact per line (`path:line — issue — fix`), ≤ 200 chars, no prose, code dumps or code fence.

**Reading is not the task.** A caller list, usage map, "where is X", "what calls Y" is **Codebase Exploration & Onboarding (T1, haiku·low)** whatever code it touches, even money or auth. The T4 Read cell (`sonnet·low`) is for reads whose misreading breaks the plan (exact rounding rules, token lifetime, state transitions before changing them).

## Step 3 — Apply modifiers (in precedence order)

1. **User in chat.** A named model, effort or cap wins; modifier `User: Sonnet 5.6 · High`, or `User Cap` for a cap alone.
2. **Project override block** (`## abofles overrides` in `CLAUDE.md`; check before routing; `Project Override`): [references/overrides.md](references/overrides.md).
3. **Scope.** Work/Verify where the exact edit is known (rename, one-line fix, config value, typo): −1 effort (floor `low`; T4 never below base); new code or tests is never "known". 20+ files, T1/T2: split by folder, don't raise effort.
4. **Matrix** cell.

## Step 4 — Escalation (only on failure)

Escalate on `STATUS: partial|blocked`, `CONFIDENCE: low`, or verifier `VERDICT: FAIL` (fix with a Work agent, re-verify; **Fable takeover**, `Fable takeover = 2`, Fable workflow only: after the 2nd Approve FAIL on one topic the fix is a Work agent on `fable` that runs the tests, never the main session, then a fresh Approve). Not escalation: a `partial` whose OPEN/LEFT is an owner decision (put it under `open`, ask the user); verifier `NOTE: ATTENTION:` (show it). One step at a time, re-running the same subtask:

1. +1 effort on the same model (up to `xhigh`).
2. Next model at `medium`: haiku → sonnet → opus → fable (fable only Analyse/Plan; other sides stop at `opus·xhigh`, unless the user named Fable: rule 4).
3. `max` only for T4 after `opus·xhigh` (or `fable·xhigh` on Analyse/Plan) failed — opus·max for T4 Work/Verify. No step left: stop and report (the 🟡 guide item says so).

Stop after 2 escalations per subtask; report what failed. Never re-run at the same setting. **Loop guard** (hook, `Loop guard = 3`): the 3rd FAIL of one check on one topic, or the 3rd Judge or Explainer with no question asked, since the user last answered, refuses the next agent (a reader still runs; an `abofles:skip` agent waits too): ask the user — the question gate lets that one through with no Judge — or end the turn with a short report; a Fable takeover does not reset it. A fix loop's refusal names `/rewind` as one option to offer (`Rewind hint`).

After a verifier FAIL, re-verify only the failed criterion: [references/agent-details.md](references/agent-details.md).

## Step 5 — Write the subagent prompt for low token use

- Self-contained (goal, exact files, constraints, "done"): the subagent has none of your context.
- First line: `abofles: <Topic> / <Side> · T<tier>` (side as a full word: `Read`, `Analyse`, `Plan`, `Work`, `Verify`, `Judge`, `Explain`). Last line: `Line cap: N`.
- Read: a precise question; working tree only, never `.worktrees/`, `.claude/worktrees/`, `node_modules/`, `bin/`, `obj/`, `vendor/` unless named. Plan: files in scope, not to touch, out of scope. Work: plan or findings as a short list. Verify: criteria and the command.
- **Prompt checkup** (hook, `Prompt checkup = warn`): notes (warn) or refuses (deny) an agent prompt missing the header with tier, `Line cap: N` as the last line, 15+ words, a file or command (Work/Verify), or an end state (Work: "Done when …", a test or command that passes, acceptance criteria).
- **User prompt checkup** (hook, `User prompt checkup = warn`): a user's risky change ask (money, auth, data, prod) with no file or no end state gets a note: find the missing part in the repo with a Read agent, else ask one question. Never refuse the task.
- Judge/Verifier needing a ticket (no Jira access): fetch it yourself (first two fetch-by-key reads per task are free) or via the Scrum agent at the Read cell, then paste summary, acceptance criteria and status. A tracker write (create, edit, move, assign, comment, link) goes through `abofles:abofles-scrum` with the user's exact words quoted; without them it returns DRAFTS for you to ask about.

## Step 6 — Progress line, receipt, gates, memo

Between agents print only the route line and, for 2+ agents, a progress line when it changes: `abofles [■■■□□] 3/5 · Plan ✓ · Work ✓ · Work ▶ · Verify · 142 u`

After every task that started agents print the receipt as **plain markdown, never in a code block**: the 🧾 header, then bullets `done`, `why`, `check`, `workflow` (🟠/🔴 changes: each step and reviewer with ✓, or `<Tag> skipped: <reason>`), `open`, `next` (2+ items → indented sub-bullets). **The hook computes the header** — copy the newest `abofles: Receipt at task end … 🧾 **…**` exactly; `next` is the 🧭 line it hands you. The form (`full | short | savings N | off`) follows its note. `open` lists every `partial`, `blocked`, `low`, `NOTE: ATTENTION` or unresolved FAIL reply, plus anything the user must decide; never close with an ATTENTION unmentioned. Shape and example: [references/receipt-and-example.md](references/receipt-and-example.md).

- **Question gate**: a hook denies every `AskUserQuestion` bar the agent gate until a Judge has seen it; route by the decision's tier, follow the VERDICT (`ANSWERED` → don't ask; `ASK` → ask; `HANDOFF` → Explainer first). Read [references/question-gate.md](references/question-gate.md) first.
- **Resume block** (`📍 **Resume**`) handed by a hook: print verbatim first, then the prompt; never rebuild it. After a break it comes only when something changed (`Resume context`). **Context watch** block from the `Stop` hook: print verbatim as the turn's last output plus one line for the branch that applies (no task open / task open — see memo-resume.md); a block marked `a warning only` (`Context warn = chat`, or no pane) is printed verbatim, then the work goes on; with the pane on, a warning shows there and you get no block. Memo, Needs-you, guide: [references/memo-resume.md](references/memo-resume.md).
- **Close check**: when the owner asks to archive ("update memo so I can archive", "ready to archive?", "جاهز للأركايف؟") run `/abofles:close`; the stored verdict decides, never a sentence of yours. Read [references/close-check.md](references/close-check.md) first.
- **Command hints** (hook notes, each its own override): `Plan mode hint` — a 🔴 task that opens with Read, Analyse or Plan: show the plan in plan mode and wait for the yes before the first Work agent; `Side question hint` — the context warning names `/btw`; `Ultra review hint` — a guide item offers `/code-review ultra` after a 🔴 change: say it in one line, the user runs it (billed), never start it; `Clear hint` — at task end, with a big context and nothing running or unsettled, the pane (or a chat line) offers `/clear` for an unrelated next task: the user runs it, never you.
- **Session cap** warning: stop starting agents, ask (warned once; the next agent is denied).

Commands and editing this skill: [references/maintenance.md](references/maintenance.md).

