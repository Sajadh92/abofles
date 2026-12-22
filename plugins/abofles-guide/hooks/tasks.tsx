import type { Plan, PlanItem, PlanStatus } from '../types'
import { WHOLE, pctOf, tasksCard } from './html'
import type { Block, TaskRow, Tone } from './html'
import { isNum, isObj, isStr, plain } from './shared'

// The session's task list, kept by the mod from the main session's own tool calls: the app's `update_plan` (and `wrap_up`, which
// checks it off), Claude Code's `TodoWrite`, `TaskCreate` and `TaskUpdate`. The app's own list under the message goes away when a
// turn ends; this one stays in the pane until a new list replaces it. No hook and no model call feeds it.

// the calls that change the list
export const PLAN_TOOLS = new Set(['mcp__ccd_turn__update_plan', 'mcp__ccd_turn__wrap_up', 'TodoWrite', 'TaskCreate', 'TaskUpdate'])

const HOME_ROWS = 6
const TEXT_MAX = 300

const statusOf = (s: unknown): PlanStatus => (s === 'completed' || s === 'done' ? 'completed' : s === 'in_progress' ? 'in_progress' : 'pending')
const textOf = (s: unknown): string => {
  const t = plain(isStr(s) ? s : '').replace(/\s+/g, ' ').trim()
  return t.length > TEXT_MAX ? `${t.slice(0, TEXT_MAX - 1)}…` : t
}
const itemsOf = (list: unknown, key: string): PlanItem[] =>
  (Array.isArray(list) ? list : []).filter(isObj).map(x => ({ content: textOf(x[key] ?? x.content), status: statusOf(x.status) })).filter(x => x.content)

// The id a TaskCreate result gives the new task: `Task #3 created`, or an `id` / `taskId` field.
function createdId(ran: unknown): string | null {
  const r = isObj(ran) && isObj(ran.result) ? ran.result : null
  const direct = r ? [r.taskId, r.id, isObj(r.task) ? r.task.id : undefined].find(v => isStr(v) || isNum(v)) : undefined
  if (direct !== undefined) return String(direct)
  return /Task #(\d+)/.exec(JSON.stringify(ran) ?? '')?.[1] ?? null
}

// The list after one tool call (null: the call does not touch it). Pure: the tests drive it directly.
export function applyPlan(p: Plan | null, tool: string, a: Record<string, unknown>, ran: unknown, at: number): Plan | null {
  const items = p ? p.items.map(x => ({ ...x })) : []
  switch (tool) {
    case 'mcp__ccd_turn__update_plan': {
      if (!Array.isArray(a.items) && !p) return null
      // a call with `items` sets the whole list: the app ignores any advance/done/start sent beside it
      if (Array.isArray(a.items)) {
        const next = itemsOf(a.items, 'content')
        return { items: next, ts: at, closed: next.length > 0 && next.every(x => x.status === 'completed') }
      }
      // a list the wrap-up hid comes back: the app kept its statuses, and its advance goes on from them ("step 2 of 5 is in progress")
      if (p?.closed && !p.wrapped) return null
      const next = items
      const nums = (v: unknown): number[] => (Array.isArray(v) ? v : [v]).map(n => (isStr(n) && /^\d+$/.test(n.trim()) ? Number(n) : n)).filter(isNum)
      for (const n of nums(a.done)) if (next[n - 1]) next[n - 1]!.status = 'completed'
      const start = nums(a.start)[0]
      // the app keeps a step already in progress when another starts ("steps 1, 3 of 4 are in progress")
      if (start !== undefined && next[start - 1]) next[start - 1]!.status = 'in_progress'
      if (a.advance === true || a.advance === 'true') {
        const cur = next.findIndex(x => x.status === 'in_progress')
        if (cur >= 0) next[cur]!.status = 'completed'
        const nx = next.findIndex((x, i) => i > cur && x.status === 'pending')
        const pick = nx >= 0 ? nx : next.findIndex(x => x.status === 'pending')
        if (pick >= 0) next[pick]!.status = 'in_progress'
      }
      return { items: next, ts: at, closed: next.length > 0 && next.every(x => x.status === 'completed') }
    }
    case 'mcp__ccd_turn__wrap_up':
      // The app's wrap-up ends the turn and hides its list; its own words: "it also checks off the task list; no closing update_plan is
      // needed". So the last step in work is done when nothing waits behind it, unless the call says the work is `blocked`. With steps
      // still pending nothing is ticked: they stay open, a later advance resumes the list, and the card shows it wrapped.
      if (!p || items.length === 0 || p.closed) return null
      if (String(a.blocked).trim().toLowerCase() !== 'true' && !items.some(x => x.status === 'pending')) for (const x of items) x.status = 'completed'
      if (items.every(x => x.status === 'completed')) return { items, ts: at, closed: true }
      return { items, ts: at, closed: true, wrapped: true }
    case 'TodoWrite': {
      if (!Array.isArray(a.todos)) return null
      const next = itemsOf(a.todos, 'content')
      return { items: next, ts: at, closed: next.length > 0 && next.every(x => x.status === 'completed') }
    }
    case 'TaskCreate': {
      const content = textOf(a.subject ?? a.content ?? a.description)
      if (!content) return null
      const base = p && (!p.closed || p.wrapped) ? items : [] // a finished list makes room for the next one; a wrapped one still has its open steps
      return { items: [...base, { content, status: 'pending', id: createdId(ran) ?? String(base.length + 1) }], ts: at, closed: false }
    }
    case 'TaskUpdate': {
      const id = isStr(a.taskId) || isNum(a.taskId) ? String(a.taskId) : null
      let i = id ? items.findIndex(x => x.id === id) : -1
      // a list seeded from an older hook copy has no ids: TaskCreate numbers its tasks from 1, so the number names the step
      if (i < 0 && id && /^\d+$/.test(id) && !items.some(x => x.id) && items[Number(id) - 1]) i = Number(id) - 1
      if (i < 0) return null
      if (a.status === 'deleted') items.splice(i, 1)
      else {
        if (isStr(a.status)) items[i]!.status = statusOf(a.status)
        if (isStr(a.subject) && a.subject.trim()) items[i]!.content = textOf(a.subject)
      }
      return { items, ts: at, closed: items.length > 0 && items.every(x => x.status === 'completed') }
    }
    default:
      return null
  }
}

export function adoptMirror(cur: Plan, from: Plan): boolean {
  if (!isNum(from.ts) || !isNum(cur.ts) || from.ts - cur.ts < 2000) return false
  const key = (p: Plan) => p.items.map(x => `${x.status}:${x.content}`).join('\n') + (p.closed ? '#closed' : '') + (p.wrapped ? '#wrapped' : '')
  return key(cur) !== key(from)
}

// Where the list stands: its word and tone, and the line beside it. `running`: the main turn is on; `busy`: agents and commands at work.
export function planState(p: Plan, running: boolean, busy: number): { word: string; tone: Tone; line: string; done: number; cur: number } {
  const n = p.items.length
  const done = p.items.filter(x => x.status === 'completed').length
  const now = nowIndex(p)
  const cur = now >= 0 ? now : p.items.findIndex(x => x.status === 'pending')
  if (done === n) return { word: 'Done', tone: 'green', line: `All ${n} ${n === 1 ? 'step' : 'steps'} done`, done, cur: -1 }
  // wrapped with steps open: the app hid its list; the card says what was left, and the next advance picks it up
  if (p.wrapped) return { word: 'Wrapped up', tone: 'grey', line: `${n - done} ${n - done === 1 ? 'step' : 'steps'} left open`, done, cur: -1 }
  const line = `Step ${cur + 1} of ${n}`
  if (running) return { word: 'Working', tone: 'blue', line, done, cur }
  if (busy > 0) return { word: busy === 1 ? 'Waiting on 1 job' : `Waiting on ${busy} jobs`, tone: 'blue', line, done, cur }
  return { word: 'Paused', tone: 'amber', line: `${line} · send a message to go on`, done, cur }
}

// Two steps in progress (a TodoWrite list, or a start with no done): the one further down is the newer one, so the header follows it.
export function nowIndex(p: Plan): number {
  for (let i = p.items.length - 1; i >= 0; i--) if (p.items[i]!.status === 'in_progress') return i
  return -1
}

const rowOf = (x: PlanItem): TaskRow => ({ text: x.content, state: x.status === 'completed' ? 'done' : x.status === 'in_progress' ? 'now' : 'todo' })
const altOf = (r: TaskRow): string => `${r.state === 'done' ? 'Done' : r.state === 'now' ? 'Now' : 'To do'}: ${r.text}`

// The card's block: on Home a window from the step before the current one, one line per step (a line's height is exact, so no guessed
// room shows as a gap); every step and its whole text on the detail page (`whole`).
export function planBlock(p: Plan, running: boolean, busy: number, w: number, whole: boolean): { block: Block; alt: string[]; cut: boolean } {
  const s = planState(p, running, busy)
  const rows = p.items.map(rowOf)
  let from = 0
  let to = rows.length
  if (!whole) {
    if (s.cur < 0) to = 0 // all done: the header says so, the rows are on the detail page
    else {
      from = Math.max(0, Math.min(s.cur - 1, rows.length - HOME_ROWS))
      to = Math.min(rows.length, from + HOME_ROWS)
    }
  }
  const shown = rows.slice(from, to)
  const doneAbove = rows.slice(0, from).filter(r => r.state === 'done').length
  const block = tasksCard({ paneW: w, rows: shown, done: s.done, total: rows.length, word: s.word, tone: s.tone, line: s.line, before: whole || to === 0 ? 0 : doneAbove, after: whole || to === 0 ? 0 : rows.length - to + (from - doneAbove), max: whole ? WHOLE : 1, steps: rows.map(r => r.state) })
  return { block, alt: ['Tasks', `${s.done} / ${rows.length}`, s.word, s.line, `${pctOf({ done: s.done, total: rows.length })}%`, ...shown.map(altOf)], cut: shown.length < rows.length }
}
