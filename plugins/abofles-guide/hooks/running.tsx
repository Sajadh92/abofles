import type { PaneLive, Work, WorkLoop, WorkTask } from '../types'
import type { Block, IconName, SpawnRow, Tone } from './html'
import { fmtTokens, isNum, isStr, modelName, versionName, plain, plural } from './shared'
import type { RenderEvent } from './shared'

// The Running page and Home's Running card: what works right now, from the engine's own events, with no model call. An agent's row reads
// `$.agent.list()` for its status and the notes register.tsx keeps for the rest: its last tool, tool count, tokens, model and start. A background
// command comes from the Bash result and from the `background_tasks` every Stop and SubagentStop carry. The engine's own progress summaries
// (one model call per agent every 30 s) are left off: a mod cannot read them, and the last tool says what an agent does for free.

// bg: the agents the last Stop named as background tasks, which TaskStop takes
export type WorkNow = Work & { bg?: string[] }
export const EMPTY: WorkNow = { main: null, agents: {}, tasks: [], crons: [] }

export const TICK_MS = 5000
export const ACTIVE = new Set(['pending', 'running', 'waiting'])
const NOW_MAX = 90
export const HOME_ROWS = 3
export const RECENT_MAX = 15
export const OUTPUT_LINES = 30

export const fresh = (at: number): WorkLoop => ({ startedAt: at, now: null, uses: 0, tokens: 0, model: null, effort: null, doneAt: at }) // doneAt from the start: a first tool that never returns is seen as in flight

export function withLoop(w: Work, agentId: string | undefined, at: number, f: (l: WorkLoop) => WorkLoop): Work {
  if (agentId) return { ...w, agents: { ...w.agents, [agentId]: f(w.agents[agentId] ?? fresh(at)) } }
  return { ...w, main: f(w.main ?? fresh(at)) }
}

const baseName = (p: string): string => p.split(/[\\/]/).filter(Boolean).pop() ?? p
export const firstLine = (t: string): string => t.trim().split('\n')[0]!

// What a tool call says the loop is doing, from its own arguments: `Read html.ts`, `Bash: run the tests`, `Grep agent.spawn`.
export function toolLabel(tool: string, a: Record<string, unknown>): string {
  const s = (k: string): string => (isStr(a[k]) ? (a[k] as string).trim() : '')
  const one = (name: string, arg: string): string => (arg ? `${name} ${arg}` : name)
  let text: string
  switch (tool) {
    case 'Read':
    case 'Edit':
    case 'Write':
    case 'NotebookEdit':
      text = one(tool, baseName(s('file_path') || s('notebook_path')))
      break
    case 'Bash':
    case 'PowerShell':
      text = `${tool}: ${s('description') || firstLine(s('command'))}`.replace(/: $/, '')
      break
    case 'Grep':
    case 'Glob':
      text = one(tool, s('pattern'))
      break
    case 'Agent':
    case 'Task':
      text = `Agent: ${s('description')}`.replace(/: $/, '')
      break
    case 'WebSearch':
      text = one(tool, s('query'))
      break
    case 'WebFetch':
      text = one(tool, s('url').replace(/^https?:\/\//, '').split('/')[0]!)
      break
    default: {
      const m = /^mcp__.+?__(.+)$/.exec(tool)
      text = m ? m[1]! : tool
    }
  }
  const clean = plain(text)
  return clean.length > NOW_MAX ? `${clean.slice(0, NOW_MAX - 1)}…` : clean
}

// `45s`, `2m 05s`, `1h 12m`: tabular, so a row's figure holds its place as it counts.
export function fmtElapsed(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return `${s}s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, '0')}s`
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`
}

// A background command with nothing new for this long is quiet: a server, a watcher or a loop that never ends. It still shows on
// Running, but grey with its quiet time, and the Tasks card does not wait on it.
export const QUIET_MS = 30 * 60 * 1000
// Quiet is time since the output last grew (its file's size, looked at each tick), else since the start: a long job that still writes is not quiet.
// A command whose output file was never seen (a row the Stop list seeded after a reload) has no known output: it is never called quiet.
export const quietSince = (t: { startedAt: number; outAt?: number }) => t.outAt ?? t.startedAt
export const isQuiet = (t: { startedAt: number; outAt?: number; size?: number }, now: number) => t.size !== undefined && now - quietSince(t) >= QUIET_MS

// An agent's loop is quiet when its last tool call is that old (or, with none, its start): a hung agent no longer reads as busy.
// Since when a loop has been quiet: its last tool's start, or its end when the tool returned. A tool that started and has not returned
// (one long build) is not quiet: the loop is at work, so the time is the far future.
export const loopQuietSince = (l: { startedAt: number; recent?: { at: number }[]; doneAt?: number }) => {
  const last = l.recent?.[l.recent.length - 1]?.at ?? 0
  // a loop from before this was tracked (no doneAt) keeps the old reading: quiet from its last tool's start
  if (last > 0 && l.doneAt !== undefined && l.doneAt < last) return Number.MAX_SAFE_INTEGER
  return Math.max(l.startedAt, last, l.doneAt ?? 0)
}

export const grewOf = (t: WorkTask, sizes: Map<string, number>) => sizes.has(t.id) && sizes.get(t.id) !== t.size

// The tasks after one look at their output sizes: a file that grew moves `outAt` to now (the first look only records the size).
export function withSizes(tasks: WorkTask[], sizes: Map<string, number>, now: number): WorkTask[] {
  return tasks.map(t => (grewOf(t, sizes) ? { ...t, size: sizes.get(t.id), outAt: t.size === undefined ? t.startedAt : now } : t))
}

export const num = (v: unknown): number => (isNum(v) ? v : 0)

// ---- the rows

// stop: what the row is, for its Stop and its Full details; stoppable: Stop is drawn (TaskStop takes background work and named agents only).
export type RunRow = SpawnRow & { id: string; stop: 'agent' | 'command' | null; open: boolean; stoppable?: boolean }
export type Running = { main: RunRow | null; agents: RunRow[]; tasks: RunRow[]; crons: RunRow[]; n: number; confirm: string | null; alt: string[] }

const ALIAS = /(haiku|sonnet|opus|fable)/
export const loopModel = (l: WorkLoop | undefined, labels: Record<string, string>, fallback?: { model: string; effort: string }): string => {
  const raw = l?.model ?? fallback?.model
  if (!raw) return ''
  return modelName(versionName(raw) ? raw : ALIAS.exec(raw)?.[1] ?? raw, l?.effort ?? fallback?.effort ?? '', labels)
}
export const loopMeta = (l: WorkLoop | undefined, model: string): string =>
  [model, l && l.uses > 0 ? plural(l.uses, 'tool') : '', l && l.tokens > 0 ? `${fmtTokens(l.tokens)} tokens` : ''].filter(Boolean).join(' · ')

// `abofles:abofles-worker` -> `Worker`, `general-purpose` -> `General-purpose`.
export function typeName(type: string): string {
  const t = type.split(':').pop()?.replace(/^abofles-/, '') ?? type
  return t ? t[0]!.toUpperCase() + t.slice(1) : 'Agent'
}

type Live = Omit<PaneLive, 'agent_id'> & { agent_id?: string | null }

// Each agent's ledger row (side, model): the row with its agent id; else, as a fallback, the first row with its ask that no other agent took
// and that names no other agent — two agents with one ask each get their own.
export function liveOf(agents: { id: string; description: string }[], live: Live[]): Map<string, Live> {
  const out = new Map<string, Live>()
  const ids = new Set(agents.map(a => a.id))
  const taken = new Set<Live>()
  for (const a of agents) {
    const row = live.find(x => x.agent_id === a.id)
    if (row) {
      out.set(a.id, row)
      taken.add(row)
    }
  }
  for (const a of agents) {
    if (out.has(a.id)) continue
    const desc = plain(a.description)
    const row = live.find(x => !taken.has(x) && !(x.agent_id && ids.has(x.agent_id)) && plain(x.description) === desc)
    if (row) {
      out.set(a.id, row)
      taken.add(row)
    }
  }
  return out
}

// TaskStop takes a background task, a teammate or a named background agent, not a foreground agent: one the engine names (`name`, its own for a
// background agent), a teammate, a plugin's spawn (always background), one the last Stop listed as a background task, or one whose ledger row
// (by its id) is still pending, which only a background agent's is.
export function canStop(a: { id: string; name?: string; teammateId?: string; spawnedBy?: string }, bg: string[], row: Live | undefined): boolean {
  return !!a.name || !!a.teammateId || !!a.spawnedBy || bg.includes(a.id) || (!!row && row.agent_id === a.id)
}

export const word = (status: string): { word: string; wordTone: 'amber' | 'blue' | null; tone: 'amber' | 'blue' } =>
  status === 'waiting' ? { word: 'waiting', wordTone: 'amber', tone: 'amber' } : status === 'pending' ? { word: 'starting', wordTone: 'blue', tone: 'blue' } : { word: '', wordTone: null, tone: 'blue' }

// A `waiting` agent whose turn ended: it replied, and what it still waits for is a background command of its own (a CI wait).
export function repliedOf(owned: WorkTask[]): Pick<RunRow, 'word' | 'wordTone' | 'tone' | 'now'> {
  const first = owned[0]?.desc
  const now = owned.length > 1 ? `Waits for its ${owned.length} background commands` : first ? `Waits for its command: ${first}` : 'Waits for its background work'
  return { word: 'replied', wordTone: 'green', tone: 'green', now: now.length > NOW_MAX ? `${now.slice(0, NOW_MAX - 1)}…` : now }
}

export const rowAlt = (r: RunRow) => [r.side, r.desc, r.now, r.meta, r.word, r.cost]

// ---- the page and the card

// The agent whose transcript is in the main view, as this site reads it.
export const viewingOf = (e: RenderEvent): string | null => {
  const props = (e as unknown as { props?: { view?: { agentId?: unknown } } }).props
  return isStr(props?.view?.agentId) ? props.view.agentId : null
}

export const EMPTY_TEXT = 'Nothing running. Agents and commands show here.'

export type RunDetail = { icon: IconName; tone: Tone; title: string; sub: string | null; cards: Block[]; alt: (string | null | undefined)[] }

export const clock = (ms: number): string => new Date(ms).toTimeString().slice(0, 8)
export const plainLines = (text: string): string[] => text.split('\n').map(l => plain(l).trimEnd()).filter(Boolean)
