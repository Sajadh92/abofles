import type { PaneOverrideKey, PaneOverrides } from '../types'
import { heavyRule, type Look } from './shared'
import type { IconName, Ui } from './shared'

// The overrides of the Abo Fles pane, in two places. On the pane's main page, a short card: the values a file sets, each with what
// it does and which file sets it, the other lines, and Edit. Edit turns the pane into the editor page, laid out as the app's settings:
// the keys in folding groups, one settings block each — the name with its badge at the end of the line, the help, the control
// (a Select for the keys with a fixed set of values, an Input for numbers, texts and lists), and under them, once it has a value,
// its own This project / All projects toggle and Reset — the other forms as lines of one multi-line Input with a target of their own, and
// Save / Ask Claude / Discard. Edits live in the paneDraft atom ('' = reset) until Save runs the abofles plugin's overrides.py once per
// file, All projects first, which edits the `## abofles overrides` block of that file and prints the new table. Nothing is written by
// this mod itself.

export type Draft = Record<string, string>
export type Scope = 'project' | 'user'

export const SCOPE = '@scope' // the file the other forms' lines are edited in
export const WHERE_TO = '@where:' // + key: the file a key's value goes to, when the toggle was pressed
export const ASK_RESET = '@resetall' // Reset all waits for its confirmation
export const RAW = '@raw'
export const CUSTOM = '@custom:'
export const DEFAULT_PICK = '@default' // the Select entries that are not a value of the key
export const CUSTOM_PICK = '@custom'

// The keys that also take a value of their own: the Input a "custom value" pick opens, what it starts with and what it asks for.
export const CUSTOM_KEYS: Record<string, { start: string; hint: string }> = {
  Agents: { start: '3', hint: 'N agents per task' },
  Receipt: { start: 'savings 30', hint: 'savings N (percent)' },
}

// The editor's groups, in order, and each key's group and help line. A key the table adds later lands in "More", without help.
export const GROUPS = ['Session', 'Agents', 'Memo', 'Close', 'Output', 'Where it shows', 'More'] as const
export const GROUP_ICON: Record<(typeof GROUPS)[number], IconName> = { Session: 'clock', Agents: 'fork', Memo: 'bookmark', Close: 'check', Output: 'list', 'Where it shows': 'compass', More: 'sliders' }
export const KEY_INFO: Record<string, { group: (typeof GROUPS)[number]; help: string }> = {
  'Main session': { group: 'Session', help: 'Model and effort of a main session' },
  'Sub session': { group: 'Session', help: 'Same, for a session started by another' },
  'Session cap': { group: 'Session', help: 'Units before it stops to ask' },
  'Context marks': { group: 'Session', help: 'K tokens that suggest /compact' },
  'Context stop': { group: 'Session', help: 'K tokens where the work stops, once; the marks only warn; off = never stops' },
  'Context warn': { group: 'Session', help: 'Marks that only warn: a line in the pane, or a chat message that takes a turn' },
  'Clear hint': { group: 'Session', help: 'At task end with a big context and nothing running: offers /clear for an unrelated next task; you run it' },
  'Clear hint at': { group: 'Session', help: 'K tokens of context before the clear hint shows' },
  'Side question hint': { group: 'Session', help: 'The context warning names /btw: a side question that stays out of the context' },
  'Continue after compact': { group: 'Session', help: 'After /compact, picks the work up or says nothing is left' },
  Break: { group: 'Session', help: 'Minutes away before the resume' },
  'Resume context': { group: 'Session', help: 'After a break, Claude gets the resume again only when it changed, or always' },
  Pace: { group: 'Session', help: 'fast: fewer stops, short receipts' },
  Agents: { group: 'Agents', help: 'Agents per task: ask, auto, N, off' },
  Matrix: { group: 'Agents', help: 'quality: Opus writes the code; economy: Sonnet writes most, cheaper, more rework' },
  'Fable by request': { group: 'Agents', help: 'on: any agent may run on Fable when you name it in your message' },
  'Fable workflow': { group: 'Agents', help: 'suggest: asks once when you name Fable · on: always · off: never' },
  'Fable takeover': { group: 'Agents', help: 'Approve FAILs on one topic before Fable does the fix itself; off = never' },
  'Weekly share': { group: 'Agents', help: 'The spend card shows what part of your weekly limit this session took (an estimate)' },
  Parallel: { group: 'Agents', help: 'Background agents at once' },
  'Agent budgets': { group: 'Agents', help: 'Per tier T1 to T4, under auto' },
  'Review gate': { group: 'Agents', help: 'Holds the receipt for reviewers' },
  'Ultra review hint': { group: 'Agents', help: 'After a Critical change, the guide offers /code-review ultra: you run it, billed' },
  'Review memory': { group: 'Agents', help: 'Hours a reviewer PASS counts for a Sensitive change on the same topic' },
  Questions: { group: 'Agents', help: 'A Judge answers first' },
  'Budget raise': { group: 'Agents', help: 'auto: +half the start budget, twice at most, then asks; ask: always asks' },
  'Batch hint': { group: 'Agents', help: 'Past the agent budget, names /batch for one change across many files; you start it' },
  'Git guard': { group: 'Agents', help: 'Warn or deny git writes outside the git agent, or off' },
  'Poll guard': { group: 'Agents', help: 'Warn or deny a wait loop that never ends (pgrep -f matching itself, no timeout), or off' },
  'Prompt checkup': { group: 'Agents', help: 'Check each agent prompt: header, Line cap, files, done — warn, deny or off' },
  'Loop guard': { group: 'Agents', help: 'Rounds with no word from you before a fix or Judge loop stops and asks you; off = never' },
  'Rewind hint': { group: 'Agents', help: 'A stopped fix loop offers /rewind: back to before the failing change' },
  'Plan mode hint': { group: 'Agents', help: 'Plan shown in plan mode before any edit: Critical tasks, Sensitive too, or off' },
  'Sub sessions': { group: 'Agents', help: 'Open sub sessions one session may start; 0 = none allowed; off = no cap' },
  'Session routing': { group: 'Agents', help: 'on: a sub session must carry the routed model and effort; warn: note only; off' },
  'Judge notes': { group: 'Memo', help: 'Judge answers that also go to Needs you' },
  'Memo agent': { group: 'Memo', help: 'auto: tidies after a compact; manual: /abofles:memo only; off: rules only' },
  'Memo agent every': { group: 'Memo', help: 'Hours between auto runs, per project' },
  'Memo on compact': { group: 'Memo', help: 'Saves the memo by itself at /compact' },
  'Archive items': { group: 'Memo', help: 'Days before resolved items are archived' },
  'Recheck after': { group: 'Memo', help: 'Days before an open item is re-checked instead of asked about; 0 = off' },
  'Archive sessions': { group: 'Memo', help: 'Days idle, nothing open, before a session is archived' },
  'Other items': { group: 'Memo', help: 'Items of other sessions and projects: hide or show marked' },
  'Memo repair': { group: 'Memo', help: 'auto: repairs old memos at session start, backup first' },
  Receipt: { group: 'Output', help: 'Receipt form; savings N = only past N%' },
  Guide: { group: 'Output', help: 'The next-step line' },
  Resume: { group: 'Output', help: 'What it covers; off = not in chat' },
  Language: { group: 'Output', help: 'Language of owner questions' },
  'Close check': { group: 'Close', help: 'ask: runs from the Run close check button or /abofles:close; auto: also at each Stop (script only)' },
  'Close git': { group: 'Close', help: 'What counts as done: pushed, committed, or local (git lines become checks, not blockers)' },
  'Close agent': { group: 'Close', help: 'The close agent judges your Close: rules and chat decisions; off = script lines only' },
  'Close PR check': { group: 'Close', help: 'on: an open pull request on a work branch is a line to check (needs gh)' },
  'Close place': { group: 'Where it shows', help: 'Ready to archive? card: Home in the pane, printed in the chat, or off' },
  'Guide place': { group: 'Where it shows', help: 'Pane, or the band over the prompt' },
  'Resume place': { group: 'Where it shows', help: 'Pane, or printed in the chat' },
  'Agents place': { group: 'Where it shows', help: 'Pane, or printed in the chat' },
  'Running place': { group: 'Where it shows', help: 'Running page and Home card, or off' },
  'Tasks place': { group: 'Where it shows', help: "Home's task list, kept after the turn ends, or off" },
  'Tasks nudge': { group: 'Where it shows', help: 'Notes that keep the task list moving: every N tool calls with no update, or off' },
  'Update check': { group: 'Where it shows', help: 'Ask GitHub for a newer release every 6 hours (on), or never (off)' },
  'Pane notice': { group: 'Where it shows', help: 'The line that says this pane is not installed, once in a session: how often, or off' },
  'Pane notice by': { group: 'Where it shows', help: "Who shows that line: Claude's first reply (or the next one), a hook message, or both; auto = reply in the desktop app, hook in the terminal" },
  'Tasks hide': { group: 'Where it shows', help: 'A finished list: Hide button only, gone when its turn ends, or at your next message' },
  'Receipt place': { group: 'Where it shows', help: 'Recorded to the pane, or printed' },
}

// An input with no default says what it takes.
export const PLACEHOLDER: Record<string, string> = { 'Main session': 'e.g. opus.medium', 'Sub session': 'e.g. opus.xhigh' }

// Which file a value comes from, as the badge says it.
export const WHERE: Record<string, string> = { project: 'this project', user: 'all projects' }

export const scopeOf = (d: Draft): Scope => (d[SCOPE] === 'user' ? 'user' : 'project')

// The value as it would stand in the file: '' = no line (the default). A default value typed over a default is no line either.
export const written = (k: PaneOverrideKey, v: string): string => {
  const t = v.trim()
  return t === '' || (k.source === 'default' && t === k.value) ? '' : t
}

const baseline = (k: PaneOverrideKey): string => written(k, k.value)

export const isSet = (k: PaneOverrideKey): boolean => k.source === 'project' || k.source === 'user'
export const valueOf = (k: PaneOverrideKey, d: Draft): string => written(k, d[k.key] ?? k.value)

// The file this key's value goes to: the toggle's choice, else where it is set now, else this project, so a new value cannot reach every project by accident.
export const whereOf = (k: PaneOverrideKey, d: Draft): Scope => {
  const w = d[`${WHERE_TO}${k.key}`]
  return w === 'user' || w === 'project' ? w : k.source === 'user' ? 'user' : 'project'
}
const moved = (k: PaneOverrideKey, d: Draft): boolean => isSet(k) && valueOf(k, d) !== '' && whereOf(k, d) !== k.source

export const isChanged = (k: PaneOverrideKey, d: Draft): boolean => (d[k.key] !== undefined && written(k, d[k.key]!) !== baseline(k)) || moved(k, d)

// What Save writes, per file. A reset takes the key out of the file it comes from, one level at a time: under a project value an all-projects value takes over, and
// other projects change only when the row says All projects. All projects also takes the key out of this project, since a project value would win; This project
// leaves the all-projects line, so other projects keep it.
export function plansOf(ov: PaneOverrides, d: Draft): Record<Scope, Record<string, string>> {
  const plan: Record<Scope, Record<string, string>> = { project: {}, user: {} }
  for (const k of ov.keys.filter(x => isChanged(x, d))) {
    const v = valueOf(k, d)
    if (v === '') {
      plan[k.source === 'user' ? 'user' : 'project'][k.key] = ''
      continue
    }
    const to = whereOf(k, d)
    plan[to][k.key] = v
    if (to === 'user' && k.project !== null) plan.project[k.key] = ''
  }
  return plan
}

export const changedKeys = (ov: PaneOverrides, d: Draft): PaneOverrideKey[] => ov.keys.filter(k => isChanged(k, d))

const linesOf = (text: string): string[] => text.split('\n').map(l => l.replace(/^\s*-\s*/, '').trim()).filter(Boolean)
// A raw line of the payload; `path`: the file it is in (newer hooks). Project scope has two files (CLAUDE.md, .claude/CLAUDE.md): the lines edited are
// only those of the file Save writes to, so another file's lines are never copied into it.
export type RawLine = PaneOverrides['raw'][number] & { path?: string }
export const inTarget = (ov: PaneOverrides, r: RawLine, scope: Scope): boolean => r.source === scope && (r.path === undefined || r.path === ov.files[scope])
export const rawBase = (ov: PaneOverrides, scope: Scope): string[] => ov.raw.filter(r => inTarget(ov, r, scope)).map(r => r.line)
export const rawLines = (ov: PaneOverrides, d: Draft, scope: Scope): string[] => (d[RAW] === undefined ? rawBase(ov, scope) : linesOf(d[RAW]))
export const rawChanged = (ov: PaneOverrides, d: Draft, scope: Scope): boolean => d[RAW] !== undefined && rawLines(ov, d, scope).join('\n') !== rawBase(ov, scope).join('\n')

export const dirtyCount = (ov: PaneOverrides, d: Draft): number => changedKeys(ov, d).length + (rawChanged(ov, d, scopeOf(d)) ? 1 : 0)

// The prompt "Ask Claude to apply" fills: only what changed, in the block's own `- Key = value` shape, per file.
export function askText(files: Record<Scope, string>, ov: PaneOverrides, d: Draft): string {
  const plan = plansOf(ov, d)
  const parts: Record<Scope, string[]> = { project: [], user: [] }
  for (const to of ['user', 'project'] as const) {
    parts[to] = Object.entries(plan[to]).map(([key, v]) => (v === '' ? `- ${key} removed` : `- ${key} = ${v}`))
  }
  const scope = scopeOf(d)
  if (rawChanged(ov, d, scope)) {
    const base = rawBase(ov, scope)
    const now = rawLines(ov, d, scope)
    parts[scope].push(...now.filter(l => !base.includes(l)).map(l => `- ${l}`), ...base.filter(l => !now.includes(l)).map(l => `- remove: ${l}`))
  }
  return (['user', 'project'] as const)
    .filter(to => parts[to].length > 0)
    .map(to => `Apply in ${files[to]} \`## abofles overrides\`: ${parts[to].join(' ')}`)
    .join(' ')
}

// A path as the card shows it: relative to the project, or with ~ for the home folder. Windows paths (C:\… or \\server\…)
// read with / and compare without case; POSIX paths keep every character, a \ in a file name too.
export function shortPath(path: string, root: string, home: string): string {
  const win = (s: string) => /^[A-Za-z]:[\\/]/.test(s) || /^\\\\/.test(s)
  const slash = (s: string) => (win(s) ? s.replace(/\\/g, '/') : s).replace(/\/+$/, '')
  const p = slash(path)
  const under = (base: string) => {
    const b = slash(base)
    if (!b) return null
    const fold = win(base)
    const head = p.slice(0, b.length + 1)
    return (fold ? head.toLowerCase() === `${b}/`.toLowerCase() : head === `${b}/`) ? p.slice(b.length) : null
  }
  const inRoot = under(root)
  if (inRoot !== null) return inRoot.slice(1)
  const inHome = under(home)
  if (inHome !== null) return `~${inHome}`
  return path
}

export const firstLine = (text: string): string => text.split('\n').find(l => l.trim()) ?? ''

// A clean draft: only the other forms' target stays.
export const emptied = (cur: Draft): Draft => (cur[SCOPE] ? { [SCOPE]: cur[SCOPE] } : {})

// ---- the editor page

// What Save will do to a key whose value was taken out. An all-projects value is named before it reaches every project.
export function resetNote(k: PaneOverrideKey): string {
  if (k.source === 'project' && k.user !== null) return `On save: uses the all-projects value, ${k.user}`
  return k.source === 'user' ? 'On save: back to default in every project' : 'On save: back to default'
}

// A value in the file the hooks cannot read: what they do instead, and the way out.
export function invalidNote(k: PaneOverrideKey): string {
  return `The hooks cannot read "${k.value}" and use ${k.default ? k.default : 'nothing'} instead. Pick a value or Reset.`
}

export const unreadable = 'Pane data unreadable — update both abofles and abofles-guide'

// The groups of the editor page, one list with a line between them: a settings list reads closer together than the cards of the other pages.
export function ruledGroups(ui: Ui, look: Look, items: JSX.Element[]) {
  const { Box } = ui
  return <Box flexDirection="column">{items.flatMap((x, i) => (i === 0 ? [x] : [heavyRule(ui, look), x]))}</Box>
}
