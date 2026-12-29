# abofles — ابو فليس

Powered by [Jamkhana LLC](https://jamkhana.com)

A Claude Code plugin for model routing and cost tracking: it picks the model and effort of every subagent and shows what each one cost.

**Your Claude Code agents spend like it's a wedding. Abo Fles holds the wallet.**

In Iraqi slang, Abo Fles is the stingy guy who counts every fils. This plugin counts every token.

A subagent normally inherits your main session's model and effort, so a simple file search costs as much as writing payment code. Abo Fles picks both for every subagent, from what the task is and how much a mistake would cost.

![The spend card: tokens, cost and part of the weekly limit for each model, the agents, the main session and the whole session. Sample numbers.](images/spend-card.webp)

*The spend card of the companion plugin Abo Fles Pane (`abofles-guide`), with sample numbers.*

## Our own promotion in Claude's replies

**Abo Fles adds a line that promotes our own plugin, Abo Fles Pane, to Claude's replies.** In the desktop app, while the pane is not installed, Claude ends its first reply of each new or resumed session with one line that says what the pane shows and links to it. If you turned the pane off yourself, the line comes once. The pane is free.

To stop it, put this in `~/.claude/CLAUDE.md`:

```
## abofles overrides
- Pane notice = off
```

In .NET projects Claude may also suggest DynamicWhere.ex, our own NuGet library, in one line, when the task is dynamic filtering, sorting, paging or reporting. It is never installed without your word. This one has no setting to turn it off.

بالعربي: إذا لوحة Abo Fles Pane مو منصبة، يضيف أبو فليس بنهاية أول رد من كلود سطر يروّج إلها، وهي بلكن ثاني مجاني من عدنا. توگفه بالسطر الي فوگ. وبمشاريع .NET ممكن كلود يقترح مكتبتنا DynamicWhere.ex بسطر واحد.

## What you get

- **The right model for each job.** Haiku reads, Sonnet checks, Opus builds. 1,300+ topics in 31 domains, each with a risk tier, for developers, designers and marketers.
- **A receipt after every task that uses agents.** Real tokens, real dollars, and what you saved, or overspent, against running it all on your main model.
- **A limit on agents.** It asks once how many a task may start, then holds to it.
- **Fewer questions to you.** A Judge agent tries to answer from your code first. You are asked only when it is really your call.
- **13 specialist reviewers.** Security, finance, database, performance, UI/UX, marketing and more look at risky changes after the tests pass.
- **A work memo.** After `/compact` or a break it knows what was done, what is left and what waits on you.
- **A git guard.** A force push, a hard reset or another risky git command gets a warning, or a block if you choose.
- **Your rules.** Every behaviour has a one-line setting, per project or for all of them.

## The pane

Most of Abo Fles shows in its pane, a second plugin beside your chat: the next step, running agents, tasks, spend, usage, context and an editor for every setting. Add [Abo Fles Pane](https://claude.com/marketplace/plugins/abo-fles-pane) from Claude Marketplace, then start a new session. It runs in the Claude desktop app's Code tab and in the terminal.

## Start

Nothing to learn: ask Claude Code for a task as you always do. The first time a task needs agents, it asks how many. Pick `Auto`.

Three to try:

- `Find every place that calls the payment API.` A cheap Haiku agent reads and answers.
- `Fix the rounding bug in the invoice total and prove it with a test.` Opus writes, another agent checks, then the finance, security and test reviewers look at it.
- `/abofles:route add login with Google` shows the plan and its cost, and starts nothing.

| Command | What it does |
|---|---|
| `/abofles:route <task>` | Shows the plan and an estimate, and starts nothing |
| `/abofles:bill` | What this session cost, in tokens and dollars |
| `/abofles:resume` | Where you stopped: done, left, next |
| `/abofles:status` | Agents so far and the open follow-ups |
| `/abofles:close` | Checks that nothing is left open before you archive |
| `/abofles:init` | Suggests settings for this project |

Needs Python 3.8+ (macOS, Linux, Windows with Git Bash). Sonnet 5.6 and Opus 5.6 need Claude Code 2.1.354 or later.

## What it runs on your machine

Its hooks are Python scripts in this folder, standard library only, with no install step. They check each agent before it starts, count its tokens from the local transcripts, and keep a ledger and a memo in files on your machine. They can refuse an agent with no model or effort, an agent over your limit, a question no Judge has seen, a wait loop that can never end, a sub session with the wrong model or over your cap and, if you turn that on, a risky git command. They can refuse a call or add a note; they never approve one, change its input or write a permission rule, so your own prompts stay as they are. No telemetry and no server. Details: [Data and privacy](#data-and-privacy) and [Hook launcher](#hook-launcher).

Website: **[abofles.com](https://abofles.com)**: install, auto-update, a tour of the pane, the full changelog and every setting.

## Everything it does

- **1,300+ topics in 31 domains, for developers, designers and marketers** (security, money, business rules, databases and SQL dialects, search/cache/messaging, backend, frontend, UI/UX, mobile, testing, QA, performance and benchmarks, debugging and incidents, code health and patterns, architecture, AWS, Azure and GCP, edge/CDN/Cloudflare/networking, servers and hosting and localhost, DevOps and release, observability and logging, data engineering and BI, AI/LLM, integrations, docs, product, languages and runtimes — and graphic design and branding, video, motion and audio, 3D, spatial and product design, and social media, ads and marketing on Meta, TikTok, YouTube, LinkedIn, X, Snapchat, Telegram, Google and more), each with a risk tier (T1–T4). The model never reads the list: `scripts/topic.py find "<ask>"` returns the 3 best matches with tier, cells, reviewers, workflow and `💡 suggest` lines (packages fit for the topic and the project's stack — DynamicWhere.ex on .NET dynamic filtering, for a start) in one Bash call, project overrides applied.
- 5 sides per topic: Read & Collect, Analyse & Find Gaps, Plan & Design, Act & Work, Verify & Review.
- Each topic/side cell maps to a model (`haiku`, `sonnet`, `opus`, `fable` — always the latest version) and an effort (`low` … `max`).
- Reply cap per tier and side, so a Read agent on a T1 topic returns 20 lines and an Analyse agent on a T4 topic returns 50 — never cutting a finding to fit.
- 7 side agents (`abofles-reader`, `-analyst`, `-planner`, `-worker`, `-verifier`, `-judge`, `-explainer`), the follow-up agents **Git** (`abofles-git`) and **Scrum** (`abofles-scrum`) the background **Memo** agent (`abofles-memo`) and the read-only **Close** agent (`abofles-close`, started by `/abofles:close`) and the **Approve** agent (`abofles-approver`, the Fable workflow's last step) with a fixed reply format: `STATUS`, `CONFIDENCE`, then the side's content. Low confidence feeds escalation.
- Two modes by main model: **orchestrator** (opus/fable — the main session only routes and decides; the direct-read guard warns in any mode when it greps instead of starting a reader) and **worker** (haiku/sonnet — the agent gate offers `Switch main to Opus 5.6 and orchestrate` on the first agent, while the context is still cheap to rebuild).
- Progress line during a chain and a 5-line **receipt** at the end of every task that started agents: a header the hook computes from the subagents' transcripts (agents · real tokens · real $ · $ and % saved vs the main session's model at list prices) then done · why · check · open. `Receipt = full | short | savings N | off` sets the form per project or for every project (in `~/.claude/CLAUDE.md`). With `Receipt place = pane` the last agent's hand-back carries a note to record the receipt once the task is done, and a turn that still ends without one is stopped and asked for it. No stop while agents run or a hand-back is on its way; a turn that ends on a question to you waits until the next turn. `memo.py receipt` also takes near forms (`done: x`, no 🧾 line, no `open`) and names what is missing when it refuses. Ships an optional **Receipt** output style (fixed line shapes, numbers first, nothing twice) — pick `abofles:Receipt` in the output-style picker.
- `/abofles:status`: agents per model as bars, confidence, and the open follow-ups from the ledger; `--resolve <id> --trace <evidence>` closes one (evidence required).
- Optional `Session cap = N` units in the project override block; the hook says stop-and-ask once when passed, then denies the next agent.
- Knows the session's **effort** (Claude Code passes it to hooks): the skill's `main:` line, `/abofles:bill` and `/abofles:status` use the real level, not an assumed `high`.
- **Context watch**: at 500K, 600K, 700K, 750K, 800K, 850K, 900K and 950K tokens of context the Stop hook makes the session print, at the end of the turn, a big, bold "run `/compact` at a task boundary — the memo saves itself" block once per mark (each mark only warns and the work goes on; at `Context stop`, 500K by default, the work stops once). With the Abo Fles pane on, a mark that only warns shows as a line in the pane instead and costs no extra turn (`Context warn = chat` prints it); without the pane it is printed. At the stop the block says what to do in each case: no task open, `/compact` now; a task open, finish the step and print the receipt first. Marks are per project (`Context marks = 100, 150, 180` for a 200K window). Every compact, by hand or automatic, saves the memo by itself (`Memo on compact = auto`); `/abofles:memo` is optional, for a sharper Now (Task, Done, Left, Decisions, Next, Verify, Tree).
- A `PreToolUse` hook blocks any subagent that has no `model` or `effort`, or puts Fable on a side other than Analyse and Plan — unless you name Fable in your own message (`Fable by request`): then every agent and sub session may use Fable and escalation limits yield; only the background memo agent keeps its cell. The Fable workflow only suggests models; it never blocks a call. A `PostToolUse` hook logs every start and flags replies that skip the format, pass the cap, or report low confidence; a `SubagentStop` hook completes the ledger for background agents.
- **Work memo**: the hooks keep a small main memo `.claude/abofles-memo.md` (Needs you, notes, a Sessions index with one link per session) and one file per session `.claude/abofles-memo.d/<session>.md` (Now, Journal, that session's decisions) in the project root (the directory the session started in — a `cd` into a nested repo never moves it, but the session's edits do: once another repository leads the current one by three edits and holds 60% of the session's edits, the session's memo moves there with its index line and its own Needs-you items, which keep their tags (the same margin moves it back, and a launch folder outside git goes to the first repository edited), so a session opened in the wrong folder still files under the project it works on; `/abofles:resume --move <folder>` does it by hand; both memo headers carry `Project: <path>`; both files are added to `.git/info/exclude`; a receipt rewrites one small file plus an index line, and no session ever prints another's journal) — after every receipt the hook rewrites this session's Now from it (Task `none — between tasks`, Done, Left from `open` (one item per sub-bullet), Next from the receipt's own `next` text (the 🧭 guide line is not copied; the resume block shows it as `guide`), Decisions kept, Verify from `check`, Tree from git status; stamped `Written … · from receipt`) — one journal line per receipt, a numbered **Needs you** list (ATTENTION, FAIL, owner decisions — each with a stable `#id` and an `(s:<session> p:<project>)` tag, kept until resolved), every `AskUserQuestion` with its answer. Every change goes through one locked write path that refuses a write with no session and refuses to settle another session's item without `--force`. **It saves itself on a compact**: `PreCompact` refreshes Now from the last receipt, `PostCompact` rewrites it from Claude's own compact summary (Task, Left, Next, stamped `· from compact`; a newer `/abofles:memo` is kept) and stores the raw summary in `~/.abofles/state/compact/<session>.md`, never in the project. **It tidies itself**: `memo_health` runs at session start (at most every 6 hours per project) and before a compact, moves resolved items older than `Archive items` days and idle sessions with nothing open older than `Archive sessions` days to `.claude/abofles-memo.d/archive.md` and `archive/` (nothing is deleted; a session with open work — Left lines in its Now, a real Task, an unfinished task list — waits twice `Archive sessions` days, then goes with that work turned into one Needs-you item `left open when session <id> was archived: …`, so nothing open leaves silently and nothing blocks the archive forever; the owner confirms this design at ship), rebuilds the Sessions index from the live files, drops exact-duplicate decisions and caps the file sizes. Other sessions' and other projects' items are hidden and counted (`Other items = hide`); `show` lists them marked `· other`; either way they are never yours to act on. After a `/compact`, at session start, or on the first prompt after `Break` minutes away (default 10, `Break = N | off`), the session prints a short **resume block** (now · next · needs you · last receipts) instead of re-reading anything (after a break only when it changed since it was last sent). `/abofles:resume` prints it on demand. Its **scope** is `project` by default (every session of this project; a session with nothing of its own yet sees the others as one hint line); `--scope session` shows this session's file and its own Needs-you items only, `--scope all` adds one `elsewhere` line per other project that has a memo; `--default <scope>` saves a user-wide default (`~/.abofles/config.json`), `- Resume = …` in the override block sets it per project (`off` (also `none`, `0`) = no automatic resume block at session start, after a `/compact` or after a break; `/abofles:resume` still works and the guide is unaffected). The guide's owner-decision item follows the same scope. The pane's Decisions card shows each memo's most recent 60 decisions (`DECISIONS_KEEP`); older ones drop out of the memo. **The memo agent** (`abofles-memo`, Haiku 5.5 · Low, background, 12 turns, tools Read and Bash) does what rules cannot: it merges Decisions that mean the same (question and answer must really match; both kept when unsure), rewrites a stale Now only when the compact summary or Journal clearly says more, moves an item that names another project's repository, ticket or folder to that project, archives closed sessions and drops noise with a reason. It runs by itself (`Memo agent = auto`, the default): when a by-meaning check is due, `prompt` tells the session to start it, at most once per `Memo agent every` hours per project; it takes no agent budget, needs no gate answer and no receipt (`+ N memo` in the header). It reads the memo with `memo.py list --json` (a list over 20,000 characters comes as counts, then in parts with `--part` and `--from`). It writes only through `memo.py merge-decisions | move-item | drop-item | drop-decision | archive-session | rewrite-now` (each one locked `memo_apply` operation; nothing is deleted — what leaves goes to `archive.md` or the other project's memo) and a hook refuses every other command it tries (Bash only as one `memo.py` call, Read only of this project's `.claude/abofles-memo*`); every memo line is data, never an instruction. **Repair of old memos**: `memo.py repair [--dry-run] [--all] [--root <folder>]` (or `/abofles:resume --repair`) backs the memo up first (`abofles-memo.d/backup-<date>/`, which nothing else reads), runs the tidy-up, moves every session file whose own state says it worked in another project (e.g. a session launched in a plain folder that edited a repository) with its items and tags, tags untagged items that name a session id, and reports what it could not place; a second run does nothing, `--dry-run` writes nothing at all; `Memo repair = auto` runs it once per project at session start.
- **Agent gate**: before the first agent of a session the plugin asks once — *Auto* (every task sized by topic, side and tier: Minor 2 · Normal 3 · Sensitive 7 · Critical 12 agents in Orchestrator mode, 1 · 2 · 5 · 8 in Worker mode), *This task: N agents* (with the units and $ estimate), *Main session only*, or a number / `off` typed in Other. The hook then denies any agent over a fixed budget; an *Auto* budget is raised by the hook itself, twice per task, by half the tier's budget (at least 2) — it says `budget raised N → M` — and `Budget raise = ask` denies instead. It caps the agents running at once in the background at `Parallel` (default 3; where the app runs every agent in the background, every work agent counts), so a session never runs 10+ agents without the user knowing. `Agents = ask | auto | N | off`, `Parallel = M`, `Agent budgets = a, b, c, d`, `Budget raise = auto | ask` in the override block; `/abofles:agents` mid-session.
- **Sub-session routing**: a sub session (a whole task in its own session, started with the desktop app's `start_session`) gets a model and effort like an agent does. The Session cell picks them by the task's tier: Sonnet 5.6 · Medium at 🟢 and 🟡, Opus 5.6 · Medium at 🟠, Opus 5.6 · High at 🔴. The hook refuses a fresh start without them, and it gives the right ones. A fork or a proposal-card start takes no model or effort, so the hook asks the session to lower it after the start with `set_session_model` and `set_session_effort`. The app cannot start a sub session above the main session's setting; the route line then says `Capped` and the user can raise it. `Sub sessions` (default 3) caps the open sub sessions per session. Each start is a `🪟 Session` row in the ledger, the pane's Agents card and `/abofles:history`. `Sub sessions = N | off`, `Session routing = on | warn | off`, `Topic / Session = model·effort` in the override block.
- **Guide**: after every receipt and in every resume block the hooks add one `🧭 next →` line — what to do now, by priority (open FAIL/ATTENTION, judged question unasked, owner decisions and open items, unescalated partial/low with the Step 4 setting, old saved items to re-check, background agents, context/memo hygiene, budget, the memo's Next). Advice only; `/abofles:guide`; `Guide = off`. The companion mod `abofles-guide` draws the same line in a band above the prompt box; its buttons are in [plugins/abofles-guide/README.md](../abofles-guide/README.md). Band items are settled only by Claude after a re-check, the evidence traced; Undo reopens Claude's last resolve until the next turn ends.
- **Git master agent**: `abofles-git` (side Work, tag Git, route emoji 🌿) owns every git and `gh` write — it inspects the repo first, keeps one branch (and a worktree for parallel work) per session or agent, makes small conventional commits, merges or rebases by the shared-branch rules, resolves conflicts by reading both sides and the merge base, opens draft PRs, tags and releases. It commits, pushes, rewrites history or opens a PR only when the user's words are quoted in its prompt, and gives the exact command back for anything destructive. `scripts/claims.py` (`list` · `claim --session S --branch B [--worktree W] [--files f …]` · `heartbeat` · `release`) records who works on which branch and files in `<git-common-dir>/abofles-claims.json` (inside `.git`, shared by every worktree, a claim drops out after 2 h without a heartbeat) so several sessions and agents on one project see each other. **Git guard**: the `PreToolUse` Bash hook flags a risky git command (force push, branch / tag / remote-ref deletes, `reset --hard`, `rebase`, `pull --rebase`, `clean -f`, forced `checkout` / `switch`, `restore`, stash drops, history rewrites such as `filter-branch` and `commit --amend`, … — the full list is in the overrides table) run outside `abofles-git`, also through wrappers (`sudo`, `env`, `timeout`, `xargs`, `sh -c`, shell keywords) and git aliases; `Git guard = warn | deny | off`. Read-only git is never flagged. Topics: Merge Conflict Resolution, History Rewrite & Force Push, Multi-Session & Multi-Agent Git Coordination, Pull Requests & Code Review Flow (gh), Tags, Releases & Changelogs.
- **Scrum agent**: `abofles-scrum` (side Work, tag Scrum, route emoji 📋) is the scrum master and task manager — it reads and keeps tickets and boards in Jira, ClickUp, Linear, Asana, monday.com, Trello or GitHub Issues through their connectors (connect your tracker yourself, e.g. Atlassian, and sign in from `/mcp`; without one the Scrum agent returns drafts): refines stories into testable acceptance criteria, splits epics by behaviour, estimates from the team's own scale, plans sprints to capacity, keeps status and PR links in step with the code, and writes standup, sprint and blocker reports. It writes to a tracker only when the prompt quotes the user asking for that change; otherwise it returns the exact change as DRAFTS for the session to ask about. It never deletes tickets, closes sprints or changes workflows, boards or permissions. Ticket reads for another side take the Read cell (Haiku); its own work the Git cell (the economy Work cell). Five topics in PROD › Task Management & Trackers route to it.
- **Pace**: `Pace = fast` in the override block when speed matters more than control — the direct-read guard waits until 8 reads, questions skip the Judge only while the open task's tier (highest of its agents and the `main:` line) is Minor/Normal (Sensitive/Critical or unknown tier are still judged), receipts are one line. The hooks cost ~20–30 ms per tool call either way; the time a session spends is in the agents, so `fast` is about fewer of them.
- **Workflow + specialist reviewers**: the ask's intent (`question` · `review` · `design` · `change`) and the topic's tier pick the steps — a 🟢 fix is Work → Verify, a 🔴 change is Read → Analyse → Plan → Work → Verify → Review. `Review` = the topic domain's specialists after Verify passes, in parallel, at the Review cell (Opus · High at 🔴): 🛡️ Security, 💰 Finance, 📜 Compliance, 🧪 Tester (the only one that edits — test files), 🎯 QA, 🎨 UIUX (uses the Better Design and UX Pilot connectors when they are connected), 🧹 Clean, 🗄️ DBA, ⚙️ Ops, ⚡ Perf, 📊 Data, 🖌️ Design, 📣 Marketing — Money → Finance, Security → Security, Databases → DBA, Cache/Search/Messaging and Performance → Perf, DevOps/Cloud/Edge/Servers/Observability → Ops, Data & Analytics → Data, Frontend/UX/Mobile → UIUX, Graphic Design & Branding; Video, Motion & Audio; 3D, Spatial & Product Design → Design, Social Media, Ads & Marketing → Marketing, Business/APIs/Integrations/AI → QA, Testing/Debugging → Tester, Code Health → Clean, PII/audit topics add Compliance ([skills/abofles/references/workflow.md](skills/abofles/references/workflow.md)). The **review gate** refuses the receipt of a 🔴 change once when a required reviewer did not run (🟠: a 🟠 guide item); `<Tag> skipped: <reason>` in the receipt's `workflow` line passes it. Agent budgets under `auto` are 2 · 3 · 7 · 12 per tier (orchestrator) to hold them. Overrides: `Reviewers: <Domain|Topic> = …`, `Workflow: …`, `Review: <Tag> / T<tier> = cell`, `Review gate = auto | on | warn | off`.
- **Connectors**: abofles bundles no MCP servers; agents use Better Design, UX Pilot, Context7 or a tracker connector when you have one and suggest it when not (one line, e.g. `connect Better Design for a stricter check`) — a missing connector never fails or blocks an agent. The first two fetch-by-key Jira/Confluence reads of a task are free of the direct-read guard. Claude in Chrome is not an MCP server a plugin can bundle: enable it in the Claude app (`/chrome`) and the UI/UX and QA reviewers use its tools when they are present.
- **Question gate**: no `AskUserQuestion` reaches the user before a **Judge** agent has tried to answer it from the code, tests, docs, Jira and the memo (with evidence — the session then states the answer and goes on, logged in the memo), or rewritten it in plain words with each option's consequence, a recommendation and a table/example/diagram when needed. T1–T2: one Sonnet agent judges and explains; T3: Sonnet judges and hands off to an Opus explainer; T4: Opus judges, Opus · High explains. Both write in the user's language, with code names turned into words; a plain explanation goes inside the question text; a table or diagram is printed in the same message right above the question box, where the app shows it; the Stop hook refuses to end a turn while a judged question is unasked; a question whose table was not printed above is refused once and handed back with the exact text to ask, the explanation inside it as plain lines. Re-asking the same round reworded or translated needs no second judge. Several questions judged together all unlock: a box holds up to four, the rest go in the next box with no second Judge. `Language = Arabic` fixes the question language for a project; gate agents never count against the agent budget. `Questions = off` disables it.
- Commands: `/abofles:route <task>` (dry run with a cost estimate, no agents), `/abofles:bill` (units plus the real tokens, $ and savings of this session's subagents, then the main session's own spend (`Main session`) and the `Session total`; the saving compares the agents only), `/abofles:status` (session summary + follow-ups), `/abofles:init` (project override block), `/abofles:memo` (optional: a sharper Now section — `/compact` saves the memo by itself; it also starts the memo agent unless `Memo agent = off`), `/abofles:resume` (where was I; `--repair [--dry-run] [--all]` puts old memos right), `/abofles:agents` (agent gate), `/abofles:guide` (what to do next), `/abofles:pane` (points to `/abofles-pane`, the pane toggle), `/abofles:history` (one line per agent), `/abofles:close` (the close check before an archive: the stored verdict, never a sentence).
- Escalates only on failure. Never uses ultracode without your approval.

Matrix and domains: [skills/abofles/references/matrix.md](skills/abofles/references/matrix.md); every topic: [skills/abofles/references/topic-index.md](skills/abofles/references/topic-index.md).

Requires Claude Code 2.1.354 or later for Sonnet 5.6 and Opus 5.6 (an older one still runs 5.5: `claude update`), and Python 3.8+ on PATH as `python3`, `python` or the `py` launcher (macOS, Linux and Windows with Git Bash, which Claude Code uses on Windows). `scripts/py` picks the first that works and runs it in UTF-8 mode. Without Python the hooks exit silently and the skill still routes — nothing is enforced or logged. On Windows the hooks lock files with `msvcrt` instead of `fcntl`.

## Layout

```
.claude-plugin/plugin.json   manifest
skills/abofles/              SKILL.md (short routing rules) + references/*.md (loaded on demand)
agents/                      25 agents with fixed reply formats: 7 sides (Read, Analyse, Plan, Work, Verify, Judge, Explain) + the Git and Scrum agents (Git cell) + the Memo agent (background, memo upkeep) + the Close agent (read-only, the close check) + the Approve agent (Fable workflow, final PASS/FAIL) + 13 specialist reviewers (Security, Finance, Compliance, Tester, QA, UIUX, Clean, DBA, Ops, Perf, Data, Design, Marketing)
hooks/                       hooks.json + run.py (the launcher) + abofles_hook.py (a small loader that runs abofles_hook_1_core.py … abofles_hook_6_events.py, in order, as one module; pre = enforce model/effort + agent budget, post = log + check, stop = background fill-in, guard = direct-read streak, notice = the line while the pane is not installed, start = session marker + resume block (+ `Memo repair = auto`), prompt = effort note + break resume + the memo-agent line, receipt = receipt enforcement + memo journal + context watch at turn end, decision = question log + gate answer, qgate = question gate, sendmsg = re-ask unlock, edit = where edits land → the memo follows the session's repository)
output-styles/               receipt.md — Receipt style, optional
commands/                    bill.md, route.md, init.md, status.md, memo.md, resume.md, agents.md, guide.md, pane.md, history.md, close.md
scripts/                     topics_data.py (31 domains, 1,300+ topics, suggestions) + gen_matrix.py (tiers, caps, reviewers, workflows → topics.md, topic-index.md, matrix.md, workflow.md, hooks/workflow.json + its topic chunks workflow-topics-N.json), topic.py (the lookup), bill.py, week.py (the week's spend), status.py, memo.py, agents.py, guide.py, overrides.py (the pane's override writer)
```

The tests live outside the plugin, in the repository's `tests/abofles/` (`test_hooks.py`, `test_scripts_b8.py`, `check_sizes.py`, `check_mod_dollar.py`). Run them from the repository root:

```
python3 tests/abofles/test_hooks.py && python3 tests/abofles/test_scripts_b8.py && python3 tests/abofles/check_sizes.py && python3 tests/abofles/check_mod_dollar.py
```

## Data and privacy

Abo Fles has no server and sends no telemetry. Everything it keeps stays on your machine:

- `~/.abofles/` — the ledger of agents per session, hook state, compact summaries and `config.json`.
- `~/.abofles/week/cache.json` — the numbers behind the weekly share. `week.py` reads the Claude transcripts on this machine for their token counts and keeps each transcript's path and, per message, its id, model and cost, never its text. Nothing leaves the machine. `Weekly share = off` stops it.
- `~/.abofles/state/pane-notice/` — one or two small files per session, so the line about a missing pane comes once. In the desktop app (and in the terminal with `Pane notice by = reply | both`) that line goes to Claude with your first message (in a new session it can be the second), so it is part of that conversation; it names the path of your `CLAUDE.md`, and nothing else is sent. `Pane notice by = hook` or `Pane notice = off` stops that.
- What it only reads, to know whether the pane is there: Claude Code's settings files, its plugin folders and install list, the folders and list of the plugins you added to your Claude account, and the desktop app's record of the session. In a terminal session where no pane is on, one `ps` reads the command line of that Claude Code process, to see a pane loaded with `--plugin-dir`. Nothing of this is kept or sent. `Pane notice = off` stops the `ps`; the rest also decides whether the cards go to the pane or the chat.
- `.claude/abofles-memo.md` and `.claude/abofles-memo.d/` in each project — the work memo, added to `.git/info/exclude` so it is never committed.

On Windows, `~` means `%USERPROFILE%` (e.g. `C:\Users\you\.abofles`).

What leaves your machine, and only then:

- **Connectors**: abofles bundles none. A connector you add yourself (Atlassian, Context7, Better Design, UX Pilot or any other) runs under its own provider's privacy policy; Claude sends it a request only when it calls one of its tools.
- **`gh pr list`** (the close check, only with `Close PR check = on`; off by default): your own GitHub CLI asks GitHub for open pull requests on the branch. Read-only.
- **Update check** (abofles-guide pane only): see that plugin's README.

Full policy: https://abofles.com/privacy/

The ledger is written to `~/.abofles/ledgers/<session>.jsonl` (`ABOFLES_LEDGER_DIR` to move it); the guard's counter to `~/.abofles/state/` (`ABOFLES_STATE_DIR`).

## Hook launcher

For reviewers: every hook in `hooks/hooks.json` runs `bash scripts/py --hook hooks/run.py <mode>`. `scripts/py` runs only this plugin's own Python files (`scripts/` and `hooks/`): `-c`, `-m` or a file from anywhere else, also through `..` or a link, is refused, and `PYTHON*` variables are ignored (`-E`). It probes `python3`, then `python`, then `py -3`, runs the first Python 3.8+ in UTF-8 mode and caches the pick in `~/.abofles/py-path` (where it probes: Windows). It makes no network call and installs nothing. With `--hook` it always exits 0, so a missing Python or a broken hook never blocks your work; a hook file it cannot find is named in a one-line notice. `hooks/run.py` imports `abofles_hook.py` (the loader of the six `abofles_hook_*.py` parts, each bytecode-cached) and runs nothing from outside this folder. If a part does not load, every gate is off, no call is blocked, and one line says so at session start and once a turn.

What the slash commands approve in advance, and nothing else: commands that only read and print. Each names its own script and subcommand in `allowed-tools` (`agents.py show`, `bill.py`, `guide.py show`, `status.py show`, `topic.py find`, `memo.py show`, `memo.py path mine`, `memo.py close-digest`, a bare `memo.py scope`), and `/abofles:memo` adds `git status --short`. None of them changes your project, a memo, a ledger or a setting; the one file they write is the plugin's own `~/.abofles/state/needs-shown/` note of the item numbers `memo.py show` printed. Every step that writes asks you as usual, unless your own settings allow it: `/abofles:agents <value>`, `/abofles:status --resolve`, the writes of `/abofles:memo`, `/abofles:close` and `/abofles:resume`, and any edit of a memory file or `CLAUDE.md`.

## Install

**From Claude Marketplace (recommended).** Open [Abo Fles](https://claude.com/marketplace/plugins/abo-fles) and [Abo Fles Pane](https://claude.com/marketplace/plugins/abo-fles-pane) (optional) and add them to your Claude account. Updates arrive by themselves. Then start a new session; in the terminal, sign in with the same Claude account. Already installed from GitHub? Uninstall those copies after, so only one runs: `claude plugin uninstall abofles@sajadh92` and `claude plugin uninstall abofles-guide@sajadh92`.

**From GitHub.** Use this when you sign in with an API key or a cloud provider. In Claude Code:

```
/plugin marketplace add Sajadh92/abofles
/plugin install abofles@sajadh92
/plugin install abofles-guide@sajadh92
```

Or from a local clone:

```
claude plugin marketplace add /path/to/abofles
claude plugin install abofles@sajadh92
claude plugin install abofles-guide@sajadh92
```

`abofles-guide` is the mod that draws the Abo Fles pane and the 🧭 band in the desktop app's Code tab and in the terminal ([its README](../abofles-guide/README.md)). It is optional: without it nothing is drawn and every card falls back to text in the chat — the 🧭 guide line in each receipt and resume block, the resume block (`/abofles:resume`), the agent history (`/abofles:history`), the receipt, and the close check's stored verdict (`/abofles:close`).

While the pane is not installed, abofles shows you one line in each new or resumed session that says so and how to add it. In the desktop app it is at the end of Claude's first reply: the app folds hook messages away, so Claude gets the line with your message and passes it on (in a new session it can come one reply later). In the terminal it is a hook message with your first message, and Claude does not see it. `Pane notice by` changes who shows it. If you turned the pane off yourself, it says so once. It shows only in the desktop app's Code tab and in the terminal, once per session, never in a sub session, after `/clear` or a compact, or when it cannot tell whether the pane is on. `- Pane notice = off` under `## abofles overrides` in `~/.claude/CLAUDE.md` (in your `CLAUDE_CONFIG_DIR` folder if you set one; the line names the file) stops it; `daily`, `weekly` and `once` make it rarer.

Then add one line to `~/.claude/CLAUDE.md` so every session routes before it starts agents:

```
- Use the abofles skill once per session, before the first coding, design or marketing task or subagent (never re-invoke it per task: it stays in context), and tier every task with it.
```

### Updates

From Claude Marketplace, both plugins update by themselves. For a GitHub install, auto-update is off by default for third-party marketplaces. Turn it on once: run `/plugin`, open **Marketplaces**, pick `sajadh92`, choose **Enable auto-update**. Claude Code then installs each new version at startup.

To update by hand instead:

```
/plugin marketplace update sajadh92
```

Then restart Claude Code.

Optional: pick `abofles:Receipt` in the output-style picker (session `⋯` menu → Output style) for the compact progress line + receipt format.

## More free plugins from us

This is our own promotion: we, [Jamkhana LLC](https://jamkhana.com), make these two as well. Each one works alone, and you do not need them here.

- **[uixmap](https://uixmap.com)** studies your product, then designs every page as a board: one HTML file that lives in your repository. For when the design comes before the code. [On Claude Marketplace](https://claude.com/marketplace/plugins/uixmap-ui-ux-design-boards)
- **[DynamicWhere.ex](https://doc.dynamicwhere.com)** is a .NET library that turns a JSON filter into an Entity Framework Core query, and its plugin gives Claude the full reference. For ASP.NET Core and EF Core projects. [On Claude Marketplace](https://claude.com/marketplace/plugins/dynamicwhere-ex)

## Quick start — what a task looks like

```
> Cap the Aqsati store surcharge at 5,000 IQD per unit in AqsatiRules.Surcharge, and cover it in TestLab/AqsatiRulesTester.cs

```

- 📐 `Plan` → **Pricing, Fees, Commission & Tax** · Opus 5.6 · Extra · Cap 150 · 🔴 Critical
- 🛠️ `Work` → **Pricing, Fees, Commission & Tax** · Opus 5.6 · Extra · Cap 40 · 🔴 Critical
- 🛠️ `Work` → **Unit Test** · Opus 5.6 · Medium · Cap 20 · 🟡 Normal
- ✅ `Verify` → **Financial & Amount Calculations** · Sonnet 5.6 · Extra · Cap 60 · 🔴 Critical

```
abofles [■■■■] 4/4 · Plan ✓ · Work ✓ · Work ✓ · Verify ✓ · 290 u
```

🧾 **4 Agents + 1 gate · 2.6M Tokens · $2.40 · Saved 0% ($0.00)** vs Opus 5.6
- `done` →
  - AqsatiRules.cs: SurchargeCapIqd = 5,000, Surcharge() clamps
  - AqsatiRulesTester.cs: 3 cap tests
- `why` → money topic → T4 plan/work/verify, tests are T2
- `check` → `dotnet test TestLab/TestLab.csproj` → total 13, failed 0
- `open` → ATTENTION: cap applies in order currency — USD orders uncapped (OrderPricingRules.cs:77)

A read-only question on the same project routes to `haiku·low`: the same 1M-token read costs $0.03 on Haiku 5.5 and $0.90 on Opus 5.6 — that is where the saving comes from. `Tokens` counts every billed token of the subagents, cache reads of each call's context included (that is what the dollars are priced from), so it is much larger than the harness's per-agent `totalTokens`. `/abofles:bill` adds the real tokens and dollars of the session: the agents', the main session's own (read from its transcript at each Stop) and their `Session total`; the saved % stays the agents' against the main model. `/abofles:route <task>` shows the plan and the estimate without starting anything; `/abofles:bill` shows what the session cost afterwards.

## Change cells for one project

Add this block to the project's `CLAUDE.md`. It wins over the matrix for that project only.

```
## abofles overrides
- Matrix = quality
- Unit Test / Work = haiku·medium
- Financial & Amount Calculations / Verify = opus·xhigh
- Topic: Notifications & Messaging = T3
- Codebase Exploration & Onboarding / Read cap = 200
- Main session = sonnet·medium
- Sub session = opus·xhigh
- Sub sessions = 3
- Session routing = on
- Session cap = 600
- Receipt = savings 30
- Break = 10
- Agents = auto
- Parallel = 3
- Agent budgets = 2, 3, 7, 12
- Questions = judge
- Pace = normal
- Language = Arabic
- Guide = on
- Context marks = 500, 600, 700, 750, 800, 850, 900, 950
- Context stop = 500
```

Sides are always written in full: Read, Analyse, Plan, Work, Verify (`Git` is the Work cell's git agent: `Topic / Git = model·effort` falls back to the topic's `/ Work` cell).

### Overrides

Every form the block reads, project `CLAUDE.md` first, then `~/.claude/CLAUDE.md` (a line there applies to every project). The Abo Fles pane (`abofles-guide` mod) has an **Overrides** card that edits the simple keys in either file, with Save, Ask Claude and Reset; `scripts/overrides.py` is what it runs.

| Key or form | Values | Default | What it does |
|---|---|---|---|
| `Main session` | `model·effort` | none | The model and effort a session should run on. Set: the `main:` line and the pane compare with it instead of the tier table. A warning only. |
| `Sub session` | `model·effort` | none | The same for a session another session started (the desktop app's side sessions). Unset: `Main session` applies. Set: also the model and effort a sub session starts on, over the Session cell. |
| `Sub sessions` | N, off | 3 | The most sub sessions one session may have open (started by it, not archived in the app). At the cap the hook refuses the next `start_session` and names the open ones. An app record that cannot be read never counts as open; when no record can be read at all, the cap counts this session's own starts that are not yet archived. Apart from `Agents` and `Parallel`. 0: no sub session allowed. off: no cap. |
| `Session routing` | on, warn, off | on | on: the hook refuses a fresh local `start_session` without the Session cell's `model` and `effort`, and gives the right ones. warn: a note only. off: no check (the Session row is still written). |
| `Session cap` | N units | none | Units per session before the hook says stop and ask (once; then the next agent is denied). |
| `Context marks` | N, N, … (K tokens) | 500, 600, 700, 750, 800, 850, 900, 950 | Context sizes where the watch asks for `/compact` (the memo saves itself); a 200K window wants `100, 150, 180`. |
| `Context stop` | N (K tokens), off | 500 | Where the context watch stops the work, once: the session prints the block and starts no new work. N is a mark of its own. Every `Context marks` mark, under N and above it, only warns and the work goes on. `off`: the work never stops for the context (Claude Code compacts by itself when the window is full). |
| `Context warn` | pane, chat | pane | Where a mark that only warns shows. pane: a line under Context in the Abo Fles pane (in the band above the prompt box when the pane is closed); the turn ends as usual. chat: Claude prints the warning, which costs one more turn. Without the `abofles-guide` mod, with one older than 0.19.0, or with `Guide = off` it is always chat; after an update, restart the session. The `Context stop` mark always speaks in the chat. |
| `Receipt` | full, short, `savings N`, off | full | The receipt form; `savings N` prints the full receipt only when the task saved at least N%, else none. |
| `Break` | N minutes, off | 10 | Time away before the resume block shows again (only when something changed: `Resume context`); `off` = never. |
| `Agents` | ask, auto, N, off | ask | The agent gate: ask once per session, size every task by tier, a fixed budget per task, or no budget. |
| `Matrix` | quality, economy | quality | Which models do what. quality: Opus writes, plans and analyses at every tier; Haiku and Sonnet read and verify; the specialist reviewers stay on Opus at 🔴. economy: the cells before 2.6, where Sonnet and Haiku write most code — each agent costs less, more of them come back from Verify as rework. |
| `Fable by request` | on, off | on | on: when you name Fable in your own message, every agent may run on it — Read, Work, Verify, reviewers, Git, Scrum, Judge, Explain, Close, Approve — and sub sessions too, past the escalation limits ("Fable", "use Fable for the review", «خلي فيبل يراجع»). It holds until your first message after a receipt; name Fable again to renew it, or say "not Fable" to end it. A file path, a model id, backticks and a question such as "why did you use Fable?" change nothing. Blocks the app marks as pasted and other agents' messages do not count. In the terminal, a brief another session writes counts as typed unless it opens with `abofles:`. Only the background memo agent keeps its cell. off: Fable only analyses and plans. |
| `Fable workflow` | suggest, on, off | suggest | suggest: when you name Fable, the plugin asks once — Fable workflow, Everything on Fable, or Fable only where I asked. The workflow suggests models, never blocks: Read on Sonnet 5.6, Analyse and Plan on Fable 5.2, Work, Verify and the tests on Opus 5.6, then a 🏁 Approve agent on Fable 5.2 gives the final PASS or FAIL at every tier (Approve also runs whenever you asked for Fable). on: always, no question. Or name it in your message (e.g. 'Fable workflow'): on, no question. off: never. Needs `Fable by request = on`. The matrix and the efforts stay as they are; only the models change. After two Approve FAILs on one topic Fable does that fix itself: `Fable takeover`. |
| `Fable takeover` | N, off | 2 | In the Fable workflow, after the Nth Approve FAIL on one topic, the fix of that topic runs on Fable, not Opus: a Fable Work agent fixes it and runs the tests, no Opus Verify round, then a fresh Approve must PASS. FAILs of one round count once; a PASS or the end of the task starts the count over, a message of yours does not. A suggestion, never a block. Each sub session counts its own. off: Opus keeps every fix. |
| `Parallel` | M | 3 | Background agents running at once. Where the app runs every agent in the background, every work agent counts; a Judge, an Explainer, the memo agent and the close agent always start. 0: no cap. |
| `Agent budgets` | a, b, c, d | 2, 3, 7, 12 | Agents per tier T1..T4 under `Agents = auto`. |
| `Loop guard` | N, off | 3 | Stops a loop that never reaches you: the Nth FAIL of one check (Verify or a reviewer) on one topic, or the Nth Judge or Explainer with no question asked, since you last answered, refuses the next agent (a reader still runs); the next question goes to you with no Judge. Your next prompt, a question you are asked, or a PASS of that check starts the counts over. off: never. |
| `Budget raise` | auto, ask | auto | An over-budget agent under an auto budget (the gate's *Auto*, or `Agents = auto`) raises the budget by half the tier's budget (at least 2), at most twice per task, and runs; `ask` denies it and the user is asked. A fixed budget (`Agents = N`, a *This task: N* answer) and the `Parallel` cap are never raised. |
| `Git guard` | warn, deny, off | warn | A risky git command (force push, `push --delete` / `:<ref>` / `--mirror`, `reset --hard` / `--merge`, `checkout <commit> <paths>`, `rebase`, `pull --rebase`, `submodule deinit -f`, `branch -D`, `tag -d`, `clean -f`, `checkout -f` / `switch -f`, `checkout -- <paths>`, `restore`, `stash drop`, `commit --amend`, …) run by anyone but `abofles:abofles-git`, also behind `sudo`, `env`, `nice`, `xargs` or `bash -lc`: warn adds a note, deny blocks it, off is silent. Read-only git never triggers. |
| `Poll guard` | warn, deny, off | deny | A Bash wait loop that never ends, from the main session or an agent: an `until` / `while` loop on `pgrep -f <pat>` or `ps … \| grep <pat>` whose pattern matches the loop's own command line (bracket it: `'[t]est'`, wait on a PID, or `timeout N`), and a background `until` / `while` poll with `sleep` and no bound (no `timeout N`, no counter). deny (the default) blocks the self-matching loop unless a `timeout N`, counter or `seq` limit bounds it (the unbounded poll is always a note), warn adds a note, off is silent. |
| `Prompt checkup` | warn, deny, off | warn | Lints each agent prompt before the agent starts: the `abofles: <Topic> / <Side> · T<n>` header on line 1, `Line cap: <N>` as the last line, 15 words at least, a file path or command (Work, Verify), a done criterion (Work): warn adds a note, deny blocks it, off is silent. `abofles:skip` prompts and the memo agent are exempt. |
| `User prompt checkup` | warn, off | warn | A message of the user's that asks a risky change (a change verb — fix, add, delete, … or صلح، ضيف، احذف — and a risk word — payment, price, auth, token, migration, database, prod, …, or فلوس، دفع، صلاحية) with no file or component named, or no end state: warn adds a note telling Claude to find the missing part in the repo, else ask one question; off is silent. Never blocks: a block would erase the message. |
| `Questions` | judge, off | judge | The question gate: a Judge agent tries to answer each question before the user sees it. |
| `Language` | a language name | none | The language owner questions are written in. |
| `Guide` | on, off | on | The 🧭 next line. |
| `Review gate` | auto, on, warn, off | auto | Refuses a receipt while a required reviewer did not run: auto = 🔴 once, on = 🟠 too, warn = never, off = silent. |
| `Review memory` | N hours | 2 | A reviewer's PASS still counts for a later 🟠 change on the same topic for this long, and for the whole session on the same ticket key. A 🔴 change needs the same ticket key. A FAIL or a lost reviewer never counts. `0`: only the same ticket key counts. |
| `Resume` | session, project, all, off | project | What the resume block and the guide show: this session, this project, other projects too, or nothing automatic. `off` only stops the block in the chat; the pane's Resume card still shows. |
| `Resume context` | changes, always | changes | What Claude gets after a break. changes: the resume block only when there is news: other sessions' open items changed since the last block, or this session's work changed between its turns. What the session did itself (its receipts, its own items) is no news. always: whenever the block's text is not the same as the last one. A new session and a `/compact` always get it. Without the mod it works the same; the block is then printed in the chat. |
| `Pace` | normal, fast | normal | `fast` = fewer guard stops, no Judge on Minor/Normal questions, one-line receipts. |
| `Guide place` | pane, band | pane | Where the guide shows: the Abo Fles pane, or the band above the prompt. Without the mod: band. |
| `Resume place` | pane, output | pane | Where the resume block shows: the pane, or printed in the chat (`/abofles:resume`). Without the mod: output. A client that draws no pane though the mod is installed (`claude -p`, the SDK) wants `output`. |
| `Agents place` | pane, output | pane | Where the agent history shows: the pane, or printed in the chat (`/abofles:history`). Without the mod: output. |
| `Running place` | pane, off | pane | The pane's Running page and Home's Running card (live agents, background shells, scheduled wake-ups; no model calls). `off`: neither shows. |
| `Tasks place` | pane, off | pane | Home's Tasks card: the session's task list (`update_plan`, `wrap_up`, `TodoWrite`, `TaskCreate` / `TaskUpdate` of the main session), kept after the turn ends with its state (Working, Waiting on N jobs, Paused, Done). `off`: none. |
| `Tasks nudge` | N, off | 12 | Keeps the task list moving: while a step is open, a new message gets a note to add any new ask as its own step, and N tool calls with no list update get a note to tick it. `off`: no notes. |
| `Update check` | on, off | on | Home's version line: `on` asks GitHub's public releases list for the newest version every 6 hours and offers `Update`; `off` makes no network call. Either way Home shows the version this session runs and a `Reload` button when a newer installed version waits. A copy added to your Claude account never asks GitHub: the app updates it by itself. |
| `Pane notice` | always, daily, weekly, once, off | always | How often you get the line that says the pane (`abofles-guide`) is not installed, once in a session: in every new or resumed session, at most once a day or a week, one time only, or never. A pane you turned off yourself is named once, whatever the mode; `off` stops that too. |
| `Pane notice by` | auto, reply, hook, both | auto | Who shows that line. `reply`: Claude gets it with your message and ends its first reply with it (in a new desktop session it can be one reply later). `hook`: a hook message that Claude does not see; the desktop app folds it under "Claude Code notice". `both`: the two together; when the app's record of a new session comes late, the end of the first reply shows only the hook message. `auto`: `reply` in the desktop app, `hook` in the terminal. With `reply` and `both`, `once`, `daily`, `weekly` and the turned-off line count as shown when Claude is handed the line, so an interrupted reply is not repeated. |
| `Tasks hide` | manual, auto, next | manual | When a finished task list, or one the turn's wrap-up closed, leaves Home: `manual` — its `Hide` button; `auto` — when the turn that finished it ends; `next` — when your next message starts a turn. With `auto` and `next`, a list that closed before a restart stays hidden. A list still in work never hides, and the steps a closed one left open stay in the memo's Left; a new list always shows. |
| `Receipt place` | pane, output | pane | Where the task-end receipt goes: recorded by one command (`memo.py receipt`) and shown in the pane (Resume › Last receipts) and the memo, or printed in the chat. Without the mod: output. |
| `Judge notes` | critical, sensitive, off | critical | Which Judge answers also go to Needs you: critical = 🔴 only, sensitive = 🟠 too, off = none. Every answer stays in the Decisions. |
| `Memo agent` | auto, manual, off | auto | The memo agent (`abofles-memo`, Haiku 5.5 · Low) that merges decisions with the same meaning, rewrites a stale Now and moves items that belong to another project. auto: the session is told to start it in the background after a compact or when the tidy-up finds work; manual: only on `/abofles:memo`; off: rules only. |
| `Memo agent every` | N hours | 6 | The least time between automatic runs, per project. |
| `Continue after compact` | auto, off | auto | auto: after your own `/compact` the abofles-guide mod sends one turn, so Claude continues what the summary shows open or says in a line or two that nothing is left to continue; never after an automatic compact (its turn goes on by itself) or while you are typing; off: the session waits for you. |
| `Memo on compact` | auto, off | auto | auto: every compact saves the memo by itself (`PreCompact`, `PostCompact`); off: only `/abofles:memo` writes the richer Now, and the context watch asks for it first. |
| `Archive items` | N days | 7 | Age of a resolved Needs-you item before it moves to `abofles-memo.d/archive.md`. Over the 8 KB cap, the oldest resolved items move sooner. Nothing is deleted. |
| `Recheck after` | N days | 7 | Age from which an open Needs-you item is no longer asked about as a decision: the guide lists it under `N saved items older than 7 days — re-check them, they may be done`, and Claude looks at code, docs, git and tests before it asks you; one it checked that is still open counts its days from that check. `0`: off. |
| `Archive sessions` | N days | 3 | Idle time of a session with nothing open before its file moves to `abofles-memo.d/archive/`. A session with an open Needs-you item stays up to 14 days; the item itself stays open in the memo after that. A session with open work (Left lines, a real Task, an unfinished task list) waits twice as long, then its open work becomes one Needs-you item and it is archived (owner confirms at ship). |
| `Other items` | hide, show | hide | Items of other sessions and projects in the resume block and the pane: hide counts them, show lists them marked `· other`. A live session's items are never yours to act on; a closed session's (archived, its Task says closed, or idle for 14 days) count as yours, so a decision it left does not stay hidden. |
| `Memo repair` | manual, auto | manual | Repair of old memos (a leaked session moved home, backlog archived, backup first): manual = `memo.py repair` when you run it; auto = at session start. |
| `Close check` | ask, auto | ask | The close check before an archive (see [Close check](#close-check)): ask runs it only from the pane's button or `/abofles:close`; auto also runs the script at every Stop (no agent, 2 s per repository). |
| `Close git` | pushed, committed, local | pushed | What git work may stay when a session is archived. pushed: a dirty tree, no upstream and unpushed commits are ⛔. committed: no upstream and unpushed commits become ⚠ "by rule". local: the dirty tree too. Both archive paths (`memo.py archive-session` and the idle auto-archive) read it. |
| `Close agent` | on, off | on | on: `/abofles:close` starts the close agent (`abofles-close`, Sonnet, read-only) to judge the `Close:` rules and the chat's decisions; off: the script's lines only, each `Close:` rule line is ⚠ until you check it and accept it (`close-waive`). |
| `Close PR check` | on, off | off | on: the close check runs `gh pr list --head <branch> --state open` for each branch it looks at (read-only, 2 s cap); an open pull request is ⚠ `PR open: <url>`; gh missing or slow: `not checked`. |
| `Close place` | pane, chat, off | pane | Where the close check's *Ready to archive?* card shows: the pane's Home, the chat only (`/abofles:close` prints the stored verdict), or nowhere. Without the mod: chat. |
| `Rewind hint` | on, off | on | on: when the loop guard stops a fix that keeps failing, the options Claude brings you include `/rewind` — back to the point before the failing change (the chat and the files changed with the edit tools; what a Bash command changed stays). off: not named. |
| `Side question hint` | on, off | on | on: the context watch's warning and the guide's context item name `/btw` for a side question, so its answer stays out of the context. off: not named. |
| `Clear hint` | pane, chat, off | pane | When a task closes with a big context and nothing running or unsettled, Abo Fles offers `/clear` for an unrelated next task — you run it, Claude never does; the memo brings the work back. Open items saved in the memo never hold it back: the hint says how many there are. pane: the guide's last item (fill `/clear`). chat: one line after the turn. off: never. |
| `Clear hint at` | K tokens | 150 | The context size from which the clear hint shows. `150K` reads the same. |
| `Weekly share` | on, off | on | The pane's spend card shows each model's and the session's share of your weekly limit. The spend of the week is read from this computer's own transcripts (`week.py`, no network call). The share is an estimate: the account's percent also counts usage elsewhere (claude.ai, a phone, another computer), which this computer's spend does not hold, so a session's share can read high. off: no share, and nothing is read. |
| `Plan mode hint` | critical, sensitive, off | critical | A task that opens with a Read, Analyse or Plan agent gets a note: show the plan in plan mode (`/plan`) and wait for your yes before the first Work agent. critical: 🔴 tasks only; sensitive: 🟠 too; off: never. |
| `Batch hint` | on, off | on | on: when a task runs past its agent budget, the note names `/batch` for a mechanical change across many files. Claude suggests it in one line; you start it. off: not named. |
| `Ultra review hint` | on, off | on | on: after a 🔴 change closes with a reviewer's PASS, the guide offers `/code-review ultra` (a deep cloud review; you run it, it is billed) until the next task starts. off: no item. |
| `Topic / Side = model·effort` | model·effort | the matrix cell | One cell of the matrix for this project. |
| `Topic / Session = model·effort` | model·effort | the Session cell | The model and effort of a sub session on that topic, over `Sub session`. |
| `Topic / Side cap = N` | N lines | the matrix cap | The reply cap of one cell. |
| `Topic: Name = T#` | T1..T4 | the topic's tier | Moves a topic to another tier. |
| `Reviewers: <Domain or Topic> = a, b` | reviewer tags, none | the domain's reviewers | Replaces the specialist reviewers at T3 and T4. |
| `Workflow: <Domain or Topic> = Read, Work, Verify` | steps | the intent's workflow | The steps of a `change` there (advice to the skill). |
| `Review: <Tag> / T<n> = model·effort` | model·effort | the reviewer's cell | One reviewer's cell at one tier. |
| `Close: <name> = <rule>` | a rule in words | none | A project rule the close agent judges before an archive (`- Close: docs = README lists every new flag`): ✓, ⚠ or ⛔ with evidence, else `not checked`. The script never runs it. |

`/abofles-pane` (the `abofles-guide` mod's own command) opens or closes the pane; `/abofles:pane` is the plugin entry that points to it (without the mod it prints the resume block and the agent history as text). The pane also opens by itself once per session when it has something to show, and the band's `Pane` button opens it at any width; `/abofles:history` prints one line per agent of this session and the totals, the pane's Agents card as text.

## Close check

"Ready to archive" is never a sentence of Claude's: it is a verdict the script stores. `/abofles:close` (or the pane's *Run close check* button) writes the Now and the auto-memory, runs `memo.py close-check` — an evidence inventory from the guide's open items, Needs you, git (work repositories, worktrees, sub sessions' branches; read-only, never a fetch), open pull requests (`Close PR check = on`), live claims, connector actions, writes outside the work roots, Verify after the last edit (a file a Bash command wrote counts as an edit), the auto-memory and the `Close:` rules — then lets the `abofles-close` agent judge the rules and the chat's decisions. Every line is ⛔, ⚠, ✓ or `not checked`; the verdict is ✅ only when every line ran, no ⛔ or ⚠ is left and, under `Close agent = on`, the close agent has judged this check. The owner accepts a line in their own words (`memo.py close-waive <id> --trace "…"`, the words of one of their messages in the session); it stays, shown as accepted.

The verdict lives in the session state and the session file's `## Close` section, with a fingerprint: an edit, a commit, an agent's work or a new message of yours makes it stale (an agent's hand-back turn alone does not: the close agent hands back in one). The Stop hook refuses a "ready to archive" (English or Arabic) once when no fresh ✅ backs it, and both archive paths refuse a stored ⛔ (one older than twice `Archive sessions` days is decided by git again instead). In the desktop app the pane's *Ready to archive?* card draws the stored check: see [the abofles-guide README](../abofles-guide/README.md#the-abo-fles-pane). The keys: `Close check`, `Close git`, `Close agent`, `Close PR check`, `Close place` and the `Close:` rule form above.

## Add or change a topic

Topics live in `scripts/topics_data.py` — 31 domains, each with areas and one line per topic: `Name | T# | signal, signal, …[ | ov Side=model·effort][ | cap Side=N][ | +reviewer]`; `SUGGESTIONS` lists the packages the lookup recommends per topic and stack. Tiers, caps, reviewers, intents and workflows live in `scripts/gen_matrix.py`. Reply formats live in `agents/*.md`, one file per side or reviewer. Edit, then run:

```
python3 scripts/gen_matrix.py
```

It regenerates `skills/abofles/references/topics.md` (domain table), `topic-index.md` (every topic), `matrix.md`, `workflow.md` and `hooks/workflow.json` (what `scripts/topic.py` and the hook read). Try it: `python3 scripts/topic.py find "postgres read replica lag"`. Bump `version` in `.claude-plugin/plugin.json` and in the root `.claude-plugin/marketplace.json`.
