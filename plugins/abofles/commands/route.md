---
description: "Dry run — print the Abo Fles route lines (model, effort, reply cap) for a task without starting anything"
argument-hint: "<task description>"
allowed-tools: Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/py" "${CLAUDE_PLUGIN_ROOT}/scripts/topic.py" find *)
---

Load the abofles skill if it is not already loaded. Run the topic lookup first — one Bash call, `bash "${CLAUDE_PLUGIN_ROOT}/scripts/py" "${CLAUDE_PLUGIN_ROOT}/scripts/topic.py" find "<the ask, 3–8 words>"` — and route from its best match (tier, cells, reviewers, workflow, `💡 suggest` lines), following the skill exactly, but **do not start any agent and do not change any file**:

$ARGUMENTS

Print only:

0. One line per `💡 suggest` the lookup printed (package or tool fit for the topic and stack), then the workflow line (Step 1½): `🧭 Workflow · <intent> · <Tier> → <steps>` — intent from the ask (`question`, `review`, `design`, `change`), steps from the tier; `Review` names the reviewers of the topic's group at that tier (`references/workflow.md`).
1. The `main:` line (Step 0), built by you from the Step 0 table — a dry run starts no agent, so no hook hands it out: only when your model or effort differs from the suggestion, `main: suggest <Model> · <Effort> for this <Tier> task (now <your Model> · <your Effort or 'effort unknown'>). Switch in the model picker.` (`suggest …, your setting` under a `Main session` override). A setting that fits gets no `main:` line. The session's effort is the one the abofles hook told you (`abofles: session effort is …`, sent at the first hook of the session); else what the user told you; else write `effort unknown`, and the model alone decides.
2. One route line per subagent you would start, in execution order, one bullet each, in the skill's format: `- <Side emoji> `<Side>` → **<Topic>** · <Model> · <Effort> · Cap <N> · <Tier>[ · <Modifier>]` — side tag a full word, topic in Title Case, tier as dot + word (🟢 Minor, 🟡 Normal, 🟠 Sensitive, 🔴 Critical). Mark parallel groups with ` · Parallel`. Reviewers are route lines too (🛡️ `Security`, 💰 `Finance`, 📜 `Compliance`, 🧪 `Tester`, 🎯 `QA`, 🎨 `UIUX`, 🧹 `Clean`, 🗄️ `DBA`, ⚙️ `Ops`, ⚡ `Perf`, 📊 `Data`, 🖌️ `Design`, 📣 `Marketing`), at the tier's Review cell, after Verify, ` · Parallel`.
3. One line: the total number of agents, how many run on each model, and the estimated cost: `Σ <n> agents · ~<units> u` where an agent's units = model price × effort factor (haiku 1, sonnet 20, opus 40, fable 80 × low 0.5, medium 1, high 1.5, xhigh 2.5, max 4). Add `· vs ~<units> u all <your Model> · <your Effort, or High when unknown>` for the same agents at your own model.

If the task is too small for subagents (1–3 tool calls), print `none — main session handles it` and say why in one line. If a project override block changed a cell, mark it ` · Project Override`. No other text.
