---
description: "Agent gate — show or set how many agents a task may start: auto (sized by tier), N (this task), off, or ask again"
argument-hint: "[auto | N | off | ask]"
allowed-tools: Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/py" "${CLAUDE_PLUGIN_ROOT}/scripts/agents.py" show *)
---

Arguments: $ARGUMENTS

- No argument: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/py" "${CLAUDE_PLUGIN_ROOT}/scripts/agents.py" show --session "${CLAUDE_SESSION_ID}"` and print its three lines verbatim.
- `auto`, a number, `off` or `ask`: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/py" "${CLAUDE_PLUGIN_ROOT}/scripts/agents.py" set <value> --session "${CLAUDE_SESSION_ID}"` and print the one-line result. This one changes the setting, so it asks the user as usual. Nothing else.

The hook enforces the budget on every Agent call: the next agent after the budget is denied until the user raises it. `auto` sizes each task from its tier (Orchestrator mode: Minor 2 · Normal 3 · Sensitive 7 · Critical 12; Worker mode: 1 · 2 · 5 · 8; `- Agent budgets = a, b, c, d` in the override block changes the table). Judge and Explainer agents (question gate) are never counted; answering the gate again restarts the count. The gate question is asked once per session when `Agents = ask` (the default), unless the answer was per task (`This task: N` / `Main session only`) — then it is asked again at the next task; `Agents = auto | N | off` in the override block skips it.
