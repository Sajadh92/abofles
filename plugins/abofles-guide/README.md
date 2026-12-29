# abofles-guide — the Abo Fles Pane

Powered by [Jamkhana LLC](https://jamkhana.com)

**See what your agents are doing, what they cost, and what to do next, beside your chat.**

The companion of the [Abo Fles](https://abofles.com) plugin (`abofles`), which picks the model and effort for every subagent. This one shows it all in a pane. It needs `abofles`: without it most of the pane has nothing to show.

It runs in the Claude desktop app's Code tab and in the terminal, not in Cowork or claude.ai chat. To add it, open [Abo Fles Pane](https://claude.com/marketplace/plugins/abo-fles-pane) on Claude Marketplace, add it to your Claude account and start a new session. With a GitHub install of `abofles`, run `/plugin install abofles-guide@sajadh92` instead.

![The pane's Home page: the next thing to do, the context meter, the task list and the agents' saving. A real session on version 2.13.0.](images/pane-home.webp)

## What you get

- **Next up.** The one thing to do now, with a button that puts it in your prompt box.
- **Running.** Every agent and background command, live, with a Stop button.
- **Resume.** What was done, what is left and what waits on you.
- **Agents.** What each model cost, what you saved, and your part of the weekly limit.
- **Overrides.** Every Abo Fles setting in an editor, with no file to open.

![The spend card: tokens, cost and part of the weekly limit per model. Sample numbers.](images/spend-card.webp)

![The Overrides page: every setting you changed, and an editor for the rest. A real session on version 2.13.0.](images/pane-overrides.webp)

Three to try:

- Type `/abofles-pane`: the pane opens beside the chat, or closes.
- Ask for a task that needs agents, such as `Review this branch for security problems`, then open Running to watch them and Agents to see what each cost.
- Open Overrides, press Edit, set `Parallel` to 5 and press Save: up to 5 agents can now run at once.

`/abofles-pane` opens or closes the pane. Website: [abofles.com/pane](https://abofles.com/pane/).

## What it runs, sends and changes

- **Network.** One request, to `https://api.github.com/repos/Sajadh92/abofles/releases`, at most every 6 hours per session, for the newest version number. It carries no project or conversation data, and no key or sign-in: the pane reads no credential of yours. `- Update check = off` stops it.
- **Programs.** It starts only scripts of the `abofles` plugin on your machine: `scripts/week.py` (reads local transcripts to add up the week's spend), `scripts/overrides.py` when you press Save (it writes only the `## abofles overrides` block, in the project's `CLAUDE.md` or your own), and the memo or status script when you press Undo.
- **Tools.** It calls one tool itself, `TaskStop`, when you press Stop and confirm.
- **Slash commands.** It runs one, `/reload-plugins`, when you press Reload now.
- **Prompts.** It submits one fixed prompt by itself: after your own `/compact`, "continue the work from the summary above". The text never changes and holds nothing from your files. `- Continue after compact = off` stops it. Other buttons (Use, Re-check, Update) only fill the prompt box; you send.
- **Hooks.** It watches turns, tool calls and the end of a compact to refresh the pane. It passes every event on unchanged: it adds no tool call, changes no reply, setting or instruction, and never answers a permission question. After each model step it notes the model, the effort and the token counts, for the live cost on the Running page; the reply itself passes through as it came. The one command it answers itself is its own `/abofles-pane` (and `/abofles:pane`).
- **What it reads.** The state file the `abofles` hooks keep on your machine, the size and, when you open one, the output of a background command, your weekly percent from Claude Code, and the draft in your prompt box, so a button never overwrites it.

## The band above the prompt box

A band above the prompt box with the Abo Fles **🧭 next** line: what to do now, by priority, computed by the
`abofles` plugin's hooks after every agent, receipt and prompt (open FAIL / ATTENTION · judged question unasked ·
owner decisions and open items · partial/low reply not escalated · old saved items to re-check · background agents running · context or memo hygiene ·
agent budget nearly out · the memo's Next). The same line is in every receipt (`- \`next\` → 🧭 …`) and resume block.

It draws a band with buttons and the pane below. It never starts agents or blocks, and it never settles an item on your word: it
runs no settle command. Its buttons run two commands, both published by the abofles hooks: `Undo` (Claude's own last resolve)
and the overrides editor's `Save` (`scripts/overrides.py`, which edits the `## abofles overrides` block).

- `Use` puts the top item's fill text in the prompt box as the next prompt (appended after a draft you already typed)
  and takes the band down. If the prompt box is not open it says so and keeps the band: use `Copy`.
- `Re-check` (a 🔴 / 🟠 / 🟡 top item that carries a re-check prompt) puts a verify-then-resolve prompt in the prompt
  box the same way: Claude checks the item, and resolves it only with evidence.
- After Claude resolves an item the band shrinks to `✓ resolved: …` with `Undo` and `Hide`. `Undo` reopens Claude's
  last resolve (it runs the argv from `guide.last_resolved` in the project root and toasts the first line of its
  output) and stays offered until the next turn ends; the row does not depend on anything but that field. While it
  runs (up to 30 s) `Undo` is gone, so a second press cannot start a second run. `Hide` takes that row down (keyed by
  its timestamp; a newer resolve draws again).
- Reopen by hand: `/abofles:resume --reopen <#id>` (an owner decision), `/abofles:status --unresolve <id>` (a FAIL or an
  escalation). Exit code 3 from `Undo` toasts `already open`; any other failure toasts `undo failed` with the first
  line of the error and keeps the row, so `Undo` can be pressed again. Exit 0 and exit 3 clear the row.
- `Compact` (when the context is within 50K of its next mark, or past the last one) puts `/compact` in the prompt box: the memo saves itself. With `Memo on compact = off`, or an older `abofles`, it is `Memo` and puts `/abofles:memo` there.
- `Copy` puts the Use text on the clipboard.
- `Hide` takes the band down. It is keyed on the ids of the items shown (plus the context mark when the memo is due),
  not on the emojis in the line: the band stays down while the same items are shown, even if their wording changes,
  and comes back when an item appears or goes, or when a newly crossed context mark makes the memo due again.

When nothing is open (every item ✅) the band is hidden, except when the memo is due: then it shows just the meter and
`Compact` (`Memo` with `Memo on compact = off`). A dim second line, the meter, shows
`ctx 412K / 500K · task 3 agents · $0.41 · budget 2 left · suggest Opus 5.6 · Medium` (parts without data omitted).
A toast fires once for each 🔴 item that was not toasted before (by item id), not on every refresh while the top stays
red. Fields of the state file with the wrong type are ignored (a bad item is dropped, a bad `task` or `ctx` left out)
rather than taking the band away. The ✅ suggestion in the band follows the memo's Now, which the abofles hook
rewrites after every receipt. It needs `abofles` installed; without it the band stays empty.

## Data and privacy

The pane and the band only draw what the abofles hooks keep on your machine (`~/.abofles/` and the project's `.claude/abofles-memo*`); for the weekly share it reads your weekly percent from Claude Code and runs the abofles plugin's `scripts/week.py`, which adds up this week's spend from the Claude transcripts on this machine (numbers only, nothing leaves it); the overrides editor writes only the `## abofles overrides` block of the project's `CLAUDE.md`, or of your own when you pick all projects. No telemetry, no server of ours.

One network call: **Update check** (`on` by default) asks GitHub's public releases API (`api.github.com/repos/Sajadh92/abofles/releases`) for the newest version, at most every 6 hours per session. It sends no project data, only the request and the `User-Agent: abofles-guide` header. `- Update check = off` stops it.

Full policy: https://abofles.com/privacy/

## The Abo Fles pane

A pane beside the transcript (the app docks it on the right) with one section per thing Abo Fles keeps for the session. The
hooks write its data into the session's state file (`pane`) and this mod only draws it. On the terminal it takes the look of the
app's own side panels (Context, Changes, Environment): flat sections split by thin rules. Each header is its title, a small grey caret (`▾` open,
`▸` folded; a click on the title or the caret folds it, and the folds are remembered across sessions) and a summary at the right,
grey, or coloured where it means something (amber when it needs you, red for an open FAIL, green for all clear). Inside, one row
system: a small captioned heading per group (with its icon and a count at the right), rows with a lead (a status dot, a number, a
bullet, a caret), the text and a value held at the right, a muted second line for details, and a light rule between the rows of a
list. Colour carries meaning only (a dot, a meter, a count that waits on you), never an emoji. Markdown marks are dropped; a
description that fits its rows is shown whole; a longer one fills its row and a small grey `Read more` link of its own sits at the
row's right end (`Show less` after the full text, remembered) — the text itself is never a button. A one-row text is cut by the
surface at the pane's real width, so it uses all the room at any width; a two-row text is cut at a word with `…`. A long list shows its
first rows and `Show all N` (`Show fewer` to fold it back).

- **On the desktop** a nav bar of icons at the top shows one page at a time: Home, Running, Guide, Resume, Decisions, Agents, Overrides,
  each the icon its section's header draws, on a 36 px tile in one row that never wraps (a narrow pane gets smaller tiles) (the page shown filled in its colour, the icon white; a section placed in
  the band or the chat has no page). A blank plain button lies over each icon, so the press lands on it and the desktop's ghost
  fill shows under the pointer (a Button holds text alone, and a picture takes no press). The pane has no fixed header or footer to pin a bar to, so pages replace the long scroll. A page's cards
  slide in for a moment when you move to it (a 0.26 s ease-out, one after another; none under reduced motion). **Home** sums up
  every section: the next step with `Check all` / `Use`, the numbers at a glance (Context, Needs you, Open FAIL, This
  task, and `Close: N blockers` while a stored close check has one, amber and "out of date" once the work changed since), the
  Tasks card (the session's task list, step by step, kept after the turn ends), the Agents page's spend card, where the work stands
  (Now, Next), and the latest decision and receipt. Its header says `N open`, or `guide clear` (amber while the close check has a
  blocker): the guide has nothing open, which is not the same as ready to archive.
- **Ready to archive?** (Home's last card, `Close place = pane`): the close check that `memo.py close-check` stored, drawn from state and never
  from a chat sentence. The head is the stored verdict in words (`2 blockers`, `1 to check`, `Not checked`, `Out of date`, `Not yet`,
  `Yes`); under it the check's time, a note while agents or commands still run, while task steps are open, or while the close agent
  has not judged the check. One row per line, blockers first: a dot, the line (two lines at most; whole on `Full details`), and under
  it the state in words, its source and its fix. Open task steps join as `Check` rows only, never as blockers, and a list the
  wrap-up hid does not count. `Run close check` fills `/abofles:close`; a `Fix …` button per open line fills a question about it,
  never an order: a git line asks for your own words and names the abofles-git agent, with no git command in it. The card shows
  after a check, or once the guide is clear in a session that worked. In the terminal it is a `Close check` card while a check is
  stored. `Close place = chat` or `off` keeps it off the pane.
- Every section is drawn in HTML and CSS (`hooks/html.ts`: XHTML in an SVG `<foreignObject>`, which the app
  draws as an image, unsanitized, in its own text colour; laid out at the pane's width and scaled to the slot keeping its ratio):
  a header strip (the section's icon on a tinted tile, the title, the summary as a pill where it carries meaning), then its
  cards, with the section's buttons right under the card they act on. Sections do not fold there and have no caret: everything
  is in view. Every action is a button whose label leads with one single-tone glyph (✓ Check all, ↵ Use, ↻ Re-check, ⧉ Copy,
  ⤓ Compact, ↓ Show all, ≡ Full details, ✎ Edit); one primary per page, the rest secondary; no Hide. Long texts
  are clamped to their estimated lines (measured SF Pro widths); `≡ Full details` (under each receipt, and under Home, the Guide,
  Resume, Agents and Decisions) opens a page of its own, like the overrides editor, with a `‹ <page>` button back to the page it came from: the page's own
  cards with nothing cut, and `Copy` for their text (text in a picture cannot be selected). The terminal
  keeps the native rows, carets and links described here.
- **Guide**: "Next up" with the top item's priority pill and its text (up to four lines, then `Full details`), "Also open" with up
  to two more items one line each (cut with `…` at the real width), then the numbers held between two edges — Context with a
  meter (amber once the memo is due), This task, Agent budget, the main model in use with what to switch to under it. Under the card the buttons: one primary
  (`Check all (N)` when two or more items are open, else `Use`; `Compact` when nothing else is open), the rest secondary
  (`Re-check`, `Copy`, `Full details`, `Show all`); `Undo` after Claude's resolve. A fill hides the card until the list changes,
  with `Show` to bring it back. Nothing open: what comes next and where it is from — "In work" (the open task list's step), "Next from the memo", or "Left from the memo" when the memo has no Next.
- **Resume**: Now and Next, Needs you (a bullet per item, the open count in amber, the first three, then `Show all`), Left, with `Full details` on the
  last card's button row; Last receipts: on the desktop a card each (the time and cost, what was done, the agents and the saving,
  then the check / open / next rows) with its own `Full details`; on the terminal one row each with a grey caret that opens its
  done / check / open; then Session, Memo saved and Away. Two or more open Needs-you items add `Check all (N)`, which fills the prompt box
  the same way. What `/abofles:resume` prints (`Resume place = pane`, the default).
- **Decisions**: two groups, `By you` and `By Judge`, newest first; each decision its time as a small muted headline, the question,
  and the answer under it after an arrow in semibold (a note is its text alone; the Judge's `judge:` lead is dropped), a light rule
  between decisions; five, then `Show all`; an empty group says so. Drawn after Resume whenever the hooks wrote decisions, with no
  `places` key of its own; older hooks write none and the card is absent.
- **Running**: what works now, from the engine's own events, with no model call: the main turn, each agent (its side, ask, last tool, model, tool count, tokens, elapsed), background commands and scheduled wake-ups. A command whose output has not grown for 30 minutes (a server, a watcher), or an
  agent with no tool returned for as long, turns grey with `quiet Nm`: it still shows, the Tasks card and the close check do not wait
  on it, and its time moves once a minute. An agent inside one long tool is never quiet. An agent has `Full details` (the tools it ran, newest first) and, when TaskStop can stop it (a background, named or teammate agent), `Stop`; a command has `Full details` (the end of its output) and `Stop`, and Stop asks first. In the terminal an agent has `Open` instead, which puts its transcript in the main view: a desktop has no main view a plugin can switch. The nav icon carries a dot while an agent or a command runs, and Home shows the first three of them. `Running place = off` hides the page and the card.
- **Agents**: the saving first (`32% saved`, `14.36$ of 21.26$ on Opus 5.6`; the agents against the main model), a meter split by model and a table with titled
  columns (Model, Tokens, Agents, Cost, Share of the agents' spend, and Week, its part of your weekly limit; a pane too narrow for them puts the agents and the share beside the name, and `52.6M · 30.08$ · ≈ 1.4%` under it), and Open FAIL in red when a FAIL is still open (one resolved by
  hand with evidence is not). Under the table the spend card shows `Main session` (the main session's own) and `Session total` (agents + main), each as tokens, amount and its part of the weekly limit (with older hooks one `Tokens` line instead), and `Weekly limit` (`37% used · resets Sat`). The part is an estimate: Claude Code gives the percent for the whole account, and it is split by this week's spend on this computer. What you use elsewhere (claude.ai, a phone, another computer) is in the percent but not in that spend, so a part can read high. The amounts cover the whole session, the part only this week. No part without a weekly limit (an API key), under 2% used, or with `Weekly share = off`. History (newest first, five rows, then `Show all`) holds activity rows: the status dot
  (green done/pass, red fail, amber partial/blocked, orange pending while a background agent still works; a sub session's row is
  `open`, grey with its word, until it is `done`, green; a status it does not know is grey with its word, never red), the side in
  semibold (a sub session the main session started reads `🪟 Session`, its title as the ask) and the ask (two rows, then Read more), the
  cost at the right, and a muted line under them (`14:24 · Sonnet 5.6 · Medium · 810K tokens · PASS`; the status word only when it
  means something). History is grouped by day under a small `Today` / `Yesterday` / `Nov 3` caption. What `/abofles:history` prints
  (`Agents place = pane`, the default).
- **Overrides**: `Edit` at the end of the title row, which turns the pane into the editor page below; a link to the other lines; then a card
  each for `This project` and `All projects`, every setting with its value and what it does. A long value
  goes under its name, so neither is cut. Always drawn.

`Guide place`, `Resume place` and `Agents place` (`pane` | `band` / `output`) put each card in the pane or keep today's
view; the cards that are not placed in the pane are not drawn.

Opening: the pane opens by itself once per session when the state has something placed in it, unless you closed it by
hand (that is remembered across sessions, as is being open). Unasked, the app places it from 144 terminal columns, and
from 110 once you have opened it yourself; on a narrower window it waits, and the band shows one row, `Abo Fles · <top
item>`, with an `Open pane` button that opens it at any width. `/abofles-pane` (the command this mod registers) opens the pane, or closes
it when it is up. `/abofles:pane` is the abofles plugin's entry that points to it (the mod answers it too when the app routes it here);
without this mod it prints the resume block and the agent history as text.

How the abofles hook knows this mod is on (it then places the cards in the pane, else in the band/chat): any copy that loads counts. A copy
installed from a marketplace is on when its `abofles-guide@…` key in `enabledPlugins` is `true` (your settings, then the project's `settings.json`
and `settings.local.json`; the later file wins); a key only the project's files set counts when the plugin is installed on your machine. A copy added
to your Claude account needs no key when abofles comes from your account too: add both plugins from the same place. Nor does one in a folder of
`CLAUDE_CODE_PLUGIN_DIRS` (env). A `false` key turns off only its own copy, so an old copy left disabled does not hide the pane of a newer one. With no `abofles-guide@…` key at all, an `abofles-guide` folder in
`~/.claude/plugins/cache/*/` turns it on.

### The overrides editor

`Edit` turns the pane into a page of its own, laid out as the app's settings (`‹ Overrides` returns to the cards; the
draft is kept). It edits the simple keys of the `## abofles overrides` block (the table is in the abofles README):

- Each setting has its own target, so a project value and an all-projects value can sit side by side. The project file wins
  over the user file when both set a key.
- The keys in folding groups: **Session** (Main session, Sub session, Session cap, Context marks, Context stop, Context warn, Break, Resume context, Pace, Continue after compact, Side question hint, Clear hint, Clear hint at), **Agents** (Agents, Weekly share,
  Matrix, Fable by request, Fable workflow, Fable takeover, Parallel, Sub sessions, Session routing, Budget raise, Loop guard, Git guard, Poll guard, Prompt checkup, Agent budgets, Questions, Review gate, Review memory, Rewind hint, Plan mode hint, Batch hint, Ultra review hint), **Memo** (Judge notes, Memo agent, Memo agent every, Memo on compact, Archive items, Recheck after, Archive sessions, Other items, Memo repair), **Output** (Receipt, Guide, Resume, Language), **Where it shows**
  (Guide place, Resume place, Agents place, Running place, Tasks place, Tasks nudge, Update check, Pane notice, Pane notice by, Tasks hide, Receipt place, Close place), **Close** (Close check, Close git, Close agent,
  Close PR check); a key the table adds later goes to **More**. `Close: <name> = <rule>` lines go in **Other overrides**. Each group's summary says
  `default`, how many keys a file sets, or how many are edited.
- The groups and their settings have a line between them. Each key reads one thing per line: its name (`· edited` beside it
  while unsaved) with a `Set` badge at the end of the line when a file sets it, the help, then the control — a list for the keys with a fixed set of values (its first entry,
  `default (<value>)`, removes the line), an input for numbers, texts and lists (the default as its placeholder). The name
  stands above the control, so the control carries no label of its own. `Agents` and `Receipt` also offer
  `custom value`, which opens an input for `N` agents or `savings N`.
- Under a key that has a value: the buttons `This project` | `All projects`, the chosen one marked ✓. A new value starts on `This
  project`. `All projects` moves the value to `~/.claude/CLAUDE.md` and takes it out of the project file (a project value
  would win); `This project` writes to the project's `CLAUDE.md` (or `.claude/CLAUDE.md` when that file holds the block) and
  leaves the all-projects line, so other projects keep it.
- `Reset` under an overridden key goes back one level: under a project value the all-projects value takes over, and the row
  says so (`On save: uses the all-projects value, …`); an all-projects value goes to the default in every project, and the
  row says that too. `Undo reset` takes it back. `Reset all`, at the foot of the page, asks first and names how many change
  every project. Nothing is written until Save.
- **Other overrides** (folded while the chosen file has none): its own `This project` | `All projects`, and a multi-line
  input for the other forms (cell, cap, tier, `Reviewers`, `Workflow`, `Review` lines) of the chosen file, one per line; lines
  of the other file are listed under it and edited there, and so are the lines of the project's other file (`CLAUDE.md` and
  `.claude/CLAUDE.md`: only the one Save writes to is edited here). A line taken out of the input is removed from the file on Save.
  Switching drops the typed lines (they belong to one file).
- Edits are kept as a draft; the page header and the main page's card say `N unsaved`.
- `Save N changes` runs the abofles plugin's `scripts/overrides.py` (the argv the hook publishes as `pane.cmd.overrides`)
  once per file, all projects first, with the changes on stdin: it edits the block in place, adds new keys, removes the ones
  set to the default (a project key from both project files), and keeps everything else in the file as it was. It toasts `Saved to <file>` (both when both changed), the fields show the new values and the draft is
  cleared. A refused value (exit 2) toasts the first line of the error and keeps the draft.
- `Ask Claude` puts `Apply in <file> \`## abofles overrides\`: - Key = value …` (only the changed keys) in the prompt box
  instead, so Claude makes the edit. `Discard` (a secondary button, shown while there are edits) clears the draft.
- If the file changed while you were editing (exit 3), Save toasts `CLAUDE.md changed while saving — reload the pane and
  save again` and keeps the draft.

Commands the pane runs (Undo, Save) come from the state file and run only in the shape the abofles hook writes them:
`bash`, the abofles plugin's `scripts/py` launcher, then `memo.py`, `status.py` or `overrides.py` from that same folder;
anything else is dropped. They need `bash` on PATH (Git Bash on Windows), as the abofles hooks do.

Install: add [Abo Fles Pane](https://claude.com/marketplace/plugins/abo-fles-pane) and [Abo Fles](https://claude.com/marketplace/plugins/abo-fles) from Claude Marketplace, or `/plugin install abofles-guide@sajadh92` (after `/plugin marketplace add <this repo>`), or
`claude --plugin-dir plugins/abofles-guide` (on Windows, abofles cannot see a pane loaded that way: set `- Pane notice = off`). Validate: `claude plugin validate plugins/abofles-guide`.
Turn the line off everywhere with `- Guide = off` in the project's `## abofles overrides`.
