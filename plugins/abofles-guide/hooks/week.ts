import { atom, read, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'

import type { WeekShare, WeekTry } from '../types'
import { getPane, isNum, isObj, isStr } from './shared'

// How much of the account's weekly limit this session's spend took, for the spend card. The engine gives the percent for the whole account
// only, so it is split by cost: this week's local spend (the abofles plugin's week.py, every session on this computer) stands for the percent
// used, and a part of that spend for the same part of the percent. An estimate: what ran elsewhere (claude.ai, a phone, another computer) is
// in the percent but not in the local spend. No request leaves the computer.

const EVERY_MS = 2 * 60_000 // at most one run in this time, unless the percent moved
export const WEEK_MIN = 2 // % used from which the split says something: under it one rounding step moves a session's share too much
const week = atom({ plugin: 'abofles-guide', key: 'week' } as const, null as WeekShare | null)
const tried = atom({ plugin: 'abofles-guide', key: 'weekTry' } as const, null as WeekTry | null)
let busy = false

export function getWeek($: EngineInterface) {
  return read($, week)
}

// week.py's line, or null when it is not one.
export function weekOf(text: string, percent: number, resetsAt: string, at: number): WeekShare | null {
  let v: unknown
  try {
    v = JSON.parse(text.trim())
  } catch {
    return null
  }
  if (!isObj(v) || !isNum(v.usd) || !isObj(v.session)) return null
  const s = v.session
  const by: Record<string, number> = {}
  if (isObj(s.by_model)) for (const [k, x] of Object.entries(s.by_model)) if (isNum(x)) by[k] = x
  return { percent, resetsAt, usd: v.usd, main: isNum(s.main) ? s.main : 0, agents: isNum(s.agents) ? s.agents : 0, by_model: by, at }
}

// The reset to the minute: its seconds move a little from one reading to the next
const minuteOf = (iso: string): number => Math.round(Date.parse(iso) / 60_000) * 60_000

// The part to draw now: none once the week it was read in is over
export const liveWeek = (w: WeekShare | null, now: number): WeekShare | null => (w && Date.parse(w.resetsAt) > now ? w : null)

// Reads the weekly percent and the week's spend again. Nothing without a subscription, with `Weekly share = off` or with older hooks. Never throws.
export async function checkWeek($: EngineInterface) {
  if (busy) return
  busy = true
  try {
    const argv = (await getPane($))?.cmd.week
    const w = argv ? (await $.session.usage()).rateLimits.find(r => r.kind === 'seven_day') : undefined
    const now = await $.clock.now()
    const cur = await read($, week)
    const reset = w && isStr(w.resetsAt) ? minuteOf(w.resetsAt) : 0
    if (!argv || !w || !isStr(w.resetsAt) || !(reset > now)) {
      if (cur) await update($, week, () => null)
      return
    }
    if (cur && minuteOf(cur.resetsAt) !== reset) await update($, week, () => null) // a new week: last week's part says nothing about it
    const last = await read($, tried)
    if (last && last.percent === w.percentUsed && last.reset === reset && now - last.at < EVERY_MS) return // a failed run counts too
    await update($, tried, () => ({ percent: w.percentUsed, reset, at: now }))
    const r = await $.process.run([...argv, '--resets', w.resetsAt, '--session', await $.session.id(), '--json'])
    const next = r.exitCode === 0 ? weekOf(r.stdout, w.percentUsed, w.resetsAt, now) : null
    if (next) await update($, week, () => next)
  } catch {
    // an older engine, or no process: the card shows no share
  } finally {
    busy = false
  }
}

// `≈ 4.9%` of the weekly limit for `usd` of this week's spend; '' when there is nothing sound to say.
export function shareText(w: WeekShare | undefined, usd: number | undefined): string {
  if (!w || w.percent < WEEK_MIN || !(w.usd > 0) || usd === undefined) return ''
  const p = (Math.min(usd, w.usd) / w.usd) * w.percent
  return p <= 0 ? '0%' : p < 0.1 ? '<0.1%' : `≈ ${p.toFixed(1)}%`
}

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
// `37% used · resets Sat`
export const weekText = (w: WeekShare): string => `${Math.round(w.percent)}% used · resets ${DAYS[new Date(w.resetsAt).getDay()]}`
