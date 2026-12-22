import type { Guide, Pane, PaneDecision, PaneCheckup, PaneRow, PaneModel, PaneSpawns, PaneTotals, WeekShare } from '../types'
import { BRAND_AR, BRAND_EN, WHOLE, brandFooter, checkupBlock, decisionCards, guideDetail, receiptDetail, resumeDetail, spawnsDetail, toneOf } from './html'
import type { Block, DecisionRow, Fact, SpawnRow, Tone } from './html'
import { shareText, weekText } from './week'
import { versionFoot } from './version'
import type { VersionView } from './version'
import {
  fmtTokens,
  modelName,
  plural,
  GREY,
  bar,
  dotIcon,
  hasSvg,
  paneW,
  passedLine,
  pic,
  kv,
  plain,
  themeOf,
  viewOf,
} from './shared'
import type { GuideView, IconName, Look, Ui } from './shared'

// The "Abo Fles" pane. On the desktop: a nav bar of icon tiles and one page at a time — Home (the one thing to do next and each
// section's most important line), then Guide, Resume, Decisions, Spawns as the abofles hooks placed them (`pane.places`), and
// always Overrides, whose Edit turns the pane into the overrides editor (editor.tsx). Each page is HTML cards (html.ts) with
// native buttons under them; a long text is clamped in its card and whole on the section's Full details page (detailOf).
// On the terminal: flat sections with a rule between them, each folding from its header; rows with a lead (a status dot, a
// number, a bullet, a caret), the text, and a value held at the right; long text cut at a word with a grey "Read more" link.

export { fmtTokens, modelName }
// The spend card's amounts: the number first, `30.08$`
export const fmtCost = (x: number): string => (x > 0 && x < 0.005 ? '<0.01$' : x >= 9999.995 ? `${Math.round(x)}$` : `${x.toFixed(2)}$`) // no cents from 10,000$: the Cost column holds it
export const fmtUsd = (x: number): string => (x > 0 && x < 0.005 ? '<$0.01' : `$${x.toFixed(2)}`)

const pad2 = (n: number): string => String(n).padStart(2, '0')

// `14:05`: a spawn's start (`ts`, epoch seconds, local time), or `running` when the hook gave no start.
export function fmtStart(ts: number | null): string {
  if (ts === null) return 'running'
  const d = new Date(ts > 1e11 ? ts : ts * 1000)
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

// `10-22 07:19` or `2026-10-24 10:32` -> `Oct 22 07:19` / `Oct 24, 10:32`; anything else as it is.
export function fmtWhen(text: string, comma = false): string {
  const m = /^(?:\d{4}-)?(\d\d)-(\d\d) (\d\d:\d\d)$/.exec(text.trim())
  if (!m) return text
  const month = MONTHS[Number(m[1]) - 1]
  return month ? `${month} ${Number(m[2])}${comma ? ',' : ''} ${m[3]}` : text
}

// The colours the app's own meters use; theme keys for meaning (error, warning, success).
const BLUE = '#4a8cf0'
const ORANGE = '#e0763a'
const MODEL_COLOR: Record<string, string> = { haiku: BLUE, sonnet: ORANGE, opus: '#4fae8e', fable: '#8b6cf0' } // fable = the violet tone: a colour outside TONE draws grey

// ---- the rows

// A list row: the lead (a dot, a number, a bullet) in a column of its own, the body beside it, wrapping by itself (a right-to-left
// line too), and an optional value held at the right.
export function row(ui: Ui, lead: JSX.Element | null, body: JSX.Element | (JSX.Element | null)[], value?: JSX.Element | null) {
  const { Box } = ui
  return (
    <Box flexDirection="row" alignItems="flex-start" columnGap={1}>
      {lead ? <Box flexShrink={0}>{lead}</Box> : null}
      <Box flexDirection="column" flexGrow={1} flexShrink={1} minWidth={0}>
        {body}
      </Box>
      {value ? <Box flexShrink={0}>{value}</Box> : null}
    </Box>
  )
}

// A status dot: the desktop draws it (its word as the alt), the terminal a ● in the nearest theme colour.
export function dot(ui: Ui, look: Look, tone: string, word: string) {
  const { Text } = ui
  const theme = themeOf(tone)
  return dotIcon(ui, look, tone, word) ?? (theme ? <Text color={theme}>●</Text> : <Text dimColor>●</Text>)
}

// The dot of a guide priority and its word: red 🔴 urgent, orange 🟠 high, amber 🟡 medium / 💰 budget, green 🟢 / ✅ ok; grey for
// the rest. The colour never carries the meaning alone: the desktop's dot has the word as its alt, the terminal a muted word line.
export function priority(p: string | undefined): { word: string; tone: string } {
  if (p === '🔴') return { word: 'urgent', tone: 'error' }
  if (p === '🟠') return { word: 'high', tone: ORANGE }
  if (p === '🟡') return { word: 'medium', tone: 'warning' }
  if (p === '💰') return { word: 'budget', tone: 'warning' }
  if (p === '🟢' || p === '✅') return { word: 'ok', tone: 'success' }
  return { word: 'note', tone: GREY }
}

// ---- Guide

// A compact ran and no size is known yet: the row stays, so the card does not change shape.
const COMPACT_WAIT = 'The size shows after the next reply.'

// The guide's numbers: Context with its meter (amber once the memo is due), this task's spawns and cost, the budget, the suggestion.
export function guideNumbers(ui: Ui, g: Guide, v: GuideView, look: Look): JSX.Element[] {
  const { Text } = ui
  const rows: JSX.Element[] = []
  if (g.ctx) {
    const k = Math.round(g.ctx.tokens / 1000)
    rows.push(kv(ui, 'Context', g.ctx.mark == null ? `${k}K` : `${k}K / ${g.ctx.mark}K`))
    if (g.ctx.mark) rows.push(bar(ui, look, [{ pct: (100 * k) / g.ctx.mark, color: v.memo ? 'warning' : BLUE }], `Context ${Math.round((100 * k) / g.ctx.mark)}% of the next mark`))
    const passed = passedLine(g)
    if (v.memo && v.done) rows.push(<Text size="caption" dimColor>{dueLine(v)}</Text>)
    else if (passed) rows.push(<Text size="caption" color="warning">{passed}</Text>)
  } else if (g.ctx_wait) {
    rows.push(kv(ui, 'Context', 'Compacted'), <Text size="caption" dimColor>{COMPACT_WAIT}</Text>)
  }
  if (g.task) {
    rows.push(kv(ui, 'This task', `${plural(g.task.spawns, 'agent')} · $${g.task.usd.toFixed(2)}`))
    if (g.task.left != null) rows.push(kv(ui, 'Agent budget', g.task.budget != null ? `${g.task.left} of ${g.task.budget} left` : `${g.task.left} left`))
  }
  const mm = mainFact(g.main)
  if (mm) {
    rows.push(kv(ui, mm.label, mm.value))
    if (mm.sub) rows.push(<Text size="caption" dimColor>{mm.sub}</Text>)
  }
  return rows
}

// Near a context mark with nothing else open: the next step, in the words of the button under it.
const dueLine = (v: GuideView) => (v.memoAuto ? 'Near the next mark: run /compact. The memo saves itself.' : 'Near the next mark: save the memo, then /compact.')

// Nothing open, by the guide's own line: the open task list's step, the memo's Next, or its Left line when it has no Next; else all is clear.
export function clearTitle(text: string): { title: string; text: string } {
  const m = /\b(?:(next|left) from the memo|(in work)):\s*(.+)$/i.exec(text)
  if (!m) return { title: 'All clear', text }
  return { title: m[2] ? 'In work' : m[1]!.toLowerCase() === 'left' ? 'Left from the memo' : 'Next from the memo', text: m[3]! }
}

// The guide's numbers for the HTML card, as two-edge facts, and the same facts as label/value lines for its alt text.
// The main-session line as a two-row fact: the model in use as the value, like the other facts, what to do about it under it.
// "main: suggest Opus 5.6 · High for this 🔴 Critical task (now Opus 5.6 · Extra). Switch …" → Main model · Opus 5.6 · Extra,
// "Use Opus 5.6 · High for this task. Switch in the model picker."; "main: Opus 5.6 · Medium fits this 🟠 Sensitive task" → … · "Fits this Sensitive task".
function mainFact(line: string | null | undefined): Fact | null {
  const raw = (line ?? '').replace(/^\s*main:\s*/i, '').replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]\uFE0F?\s*/gu, '').trim()
  if (!raw) return null
  const fits = /^(.+?)\s+fits this (.+?) task/i.exec(raw)
  if (fits) return { label: 'Main model', value: fits[1]!, sub: `Fits this ${fits[2]} task` }
  const yours = /^(.+?)\s+fits your setting/i.exec(raw)
  if (yours) return { label: 'Main model', value: yours[1]!, sub: 'Fits your setting' }
  const set = /^suggest\s+(.+?),\s+your setting\s*\(now ([^)]+)\)/i.exec(raw)
  if (set) return { label: 'Main model', value: set[2]!, sub: `Your setting is ${set[1]}. Switch in the model picker.`, subMark: set[1] }
  const sug = /^suggest\s+(.+?)(?:\s+for this (.+?) task)?\s*\(now ([^)]+)\)/i.exec(raw)
  if (sug) return { label: 'Main model', value: sug[3]!, sub: `Use ${sug[1]} for this task. Switch in the model picker.`, subMark: sug[1] }
  return { label: 'Suggested model', value: raw.replace(/^suggest\s+/i, '').split(/\s+for this |\s*\(/)[0]! }
}

export function guideFacts(g: Guide, v: GuideView): { facts: Fact[]; alt: string[] } {
  const facts: Fact[] = []
  const alt: string[] = []
  const due = v.memo && v.done ? dueLine(v) : undefined
  if (g.ctx) {
    const k = Math.round(g.ctx.tokens / 1000)
    const value = g.ctx.mark == null ? `${k}K` : `${k}K / ${g.ctx.mark}K`
    const meter = g.ctx.mark ? { pct: (100 * k) / g.ctx.mark, tone: (v.memo ? 'amber' : 'blue') as Tone } : undefined
    const passed = passedLine(g)
    const sub = due ? (v.memoAuto ? 'Run /compact. The memo saves itself.' : 'Save the memo, then /compact.') : passed
    facts.push({ label: 'Context', value, tone: v.memo || passed ? 'amber' : undefined, meter, sub })
    alt.push('Context', value, ...(meter ? [`Context ${Math.round(meter.pct)}% of the next mark`] : []), ...(due ? [due] : passed ? [passed] : []))
  } else if (g.ctx_wait) {
    facts.push({ label: 'Context', value: 'Compacted', sub: COMPACT_WAIT })
    alt.push('Context', 'Compacted', COMPACT_WAIT)
  }
  if (g.task) {
    const value = `${plural(g.task.spawns, 'agent')} · $${g.task.usd.toFixed(2)}`
    facts.push({ label: 'This task', value })
    alt.push('This task', value)
    if (g.task.left != null) {
      const left = g.task.budget != null ? `${g.task.left} of ${g.task.budget} left` : `${g.task.left} left`
      facts.push({ label: 'Agent budget', value: left, tone: g.task.left === 0 ? 'red' : undefined })
      alt.push('Agent budget', left)
    }
  }
  const mm = mainFact(g.main)
  if (mm) {
    facts.push(mm)
    alt.push(mm.label, mm.value, mm.sub ?? '')
  }
  return { facts, alt }
}

// ---- Resume

// The head line's parts the card shows as rows: `📍 Resume · memo 2026-10-21 17:40 · away 2 days · session 3f7416dd · now written …`.
export function headParts(head: string): { memo: string | null; away: string | null; session: string | null } {
  const parts = plain(head).split(' · ')
  const find = (word: string) => parts.find(x => x.startsWith(`${word} `))?.slice(word.length + 1).trim() ?? null
  return { memo: find('memo'), away: find('away'), session: find('session') }
}

// A receipt line of the journal as a table row: `10-22 07:19 · 1 Spawn · 319K Tokens · $0.28 · Saved 46% ($0.24) vs Opus 5.6 · done: …`
// gives the time, `1 spawn`, `$0.28`, `46%`; `done`, `check` and `open` are its details. A line without the numbers keeps its text.
const RECEIPT_FIELD = /^(done|why|workflow|check|open|next|largest):\s/i

export function receiptOf(line: string): { time: string | null; spawns: string | null; usd: string | null; saved: string | null; over?: string | null; tokens: string | null; money: string | null; text: string; details: string[] } {
  const parts = plain(line).split(' · ')
  const time = /^\d\d-\d\d \d\d:\d\d$/.test(parts[0] ?? '') ? (parts.shift() as string) : null
  const at = parts.findIndex(x => /^[a-z]+:\s/i.test(x))
  const stats = at < 0 ? parts : parts.slice(0, at)
  // a value may hold ` · ` itself: a part with no field of its own goes on the one before
  const details: string[] = []
  for (const x of at < 0 ? [] : parts.slice(at)) {
    if (details.length === 0 || RECEIPT_FIELD.test(x) || /^[a-z]+:\s/.test(x)) details.push(x)
    else details[details.length - 1] += ` · ${x}`
  }
  const n = stats.map(x => /^(\d+) (?:Agents?|Spawns?)(?: \+ (.+))?$/i.exec(x)).find(Boolean)
  const usd = stats.map(x => /^(\$[\d.,]+)$/.exec(x)).find(Boolean)
  const saved = stats.map(x => /^Saved (\d+%)/i.exec(x)).find(Boolean)
  const over = stats.map(x => /^Cost \+(\d+%)/i.exec(x)).find(Boolean) // the agents cost more than the base model
  const tokens = stats.map(x => /^([\d.,]+[KMB]?) Tokens$/i.exec(x)).find(Boolean)
  const money = stats.find(x => /^(Saved|Cost) /i.test(x))
  if (!n) return { time, spawns: null, usd: null, saved: null, tokens: null, money: null, text: stats.join(' · ') || details.shift() || '', details }
  return {
    time,
    spawns: `${plural(Number(n[1]), 'agent')}${n[2] ? ` + ${n[2]}` : ''}`,
    usd: usd ? usd[1]! : null,
    saved: saved ? saved[1]! : null,
    over: over ? over[1]! : null,
    tokens: tokens ? `${tokens[1]} tokens` : null,
    money: money ? money.replace(/^Saved (\d+%)/i, '$1 saved').replace(/^Cost \+(\d+%)/i, '$1 over cost') : null,
    text: '',
    details,
  }
}

// A group of a card: its captioned heading (with an icon and a count or note at the right) and its rows.
export function group(ui: Ui, head: JSX.Element, rows: (JSX.Element | null)[]) {
  const { Box } = ui
  return (
    <Box flexDirection="column" rowGap={1}>
      {head}
      {rows}
    </Box>
  )
}

// Resume on the desktop: where the work stands (Now, Next), what needs the owner with its Check all and Show all right under it,
// what is left (Full details joins the last card's row), and the last receipts, each with its own Full details, with the memo's facts.
export const NO_MEMO = 'No memo yet — it starts at the first receipt'

// What the memo's last tidy-up moved, as one fact; nothing moved lately: no fact.
export function healthFact(health: Pane['memo_health']): Fact | null {
  if (!health) return null
  const moved = health.archived_items + health.archived_sessions + health.trimmed
  const parts = [moved ? `${moved} archived` : '', health.deduped ? `${health.deduped} duplicate${health.deduped === 1 ? '' : 's'} removed` : ''].filter(Boolean)
  return parts.length > 0 ? { label: 'Tidied', value: parts.join(' · ') } : null
}

// ---- Spawns

// What a history row says of its outcome: the dot's tone and the status word, which only a status with meaning carries
// (PASS, FAIL, PARTIAL, BLOCKED, PENDING, `FAIL · resolved`); a plain DONE has a green dot and no word. A status the pane does not
// know (a sub session's `open`, a newer hook's word) is grey with its word: neutral, never a failure, never a running agent.
const DONE = new Set(['done', 'completed', 'complete', 'ok', 'success'])
export function rowStatus(r: PaneRow): { tone: string; alt: string; word: string } {
  const v = (r.verdict ?? '').toUpperCase()
  const st = (r.status ?? 'done').toLowerCase()
  if (/FAIL/.test(v) || /fail/.test(st)) return { tone: 'error', alt: 'fail', word: r.resolved ? 'FAIL · resolved' : 'FAIL' }
  if (/PASS/.test(v)) return { tone: 'success', alt: 'pass', word: 'PASS' }
  if (st === 'pending') return { tone: ORANGE, alt: 'pending', word: 'PENDING' }
  if (st === 'partial' || st === 'blocked' || st === 'low') return { tone: 'warning', alt: st, word: st.toUpperCase() }
  if (DONE.has(st)) return { tone: 'success', alt: st, word: '' }
  return { tone: GREY, alt: st, word: st.toUpperCase() }
}

// A side as a row shows it: a sub session (side `Session`) carries its 🪟, as the route line does; the others their name alone.
// The alt text keeps the plain name.
const SIDE_EMOJI: Record<string, string> = { Session: '🪟' }
export const sideLabel = (side: string): string => (SIDE_EMOJI[side] ? `${SIDE_EMOJI[side]} ${side}` : side)
// cells a label takes in the terminal: an emoji is two
export const cellsOf = (s: string): number => Array.from(s).reduce((n, c) => n + (/\p{Extended_Pictographic}/u.test(c) ? 2 : 1), 0)

// `Sonnet 5.6 · Medium`, as the app names its models: the label the totals give, else the app's name for the id (else the id
// capitalised), and `Extra` for xhigh.
// `Today`, `Yesterday`, else `Nov 3`: the caption over a day's rows (local time); '' for a row without a start.
export function dayLabel(ts: number | null, now: number = Date.now()): string {
  if (ts === null) return ''
  const d = new Date(ts > 1e11 ? ts : ts * 1000)
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((day(new Date(now)) - day(d)) / 86400000)
  return diff === 0 ? 'Today' : diff === 1 ? 'Yesterday' : `${MONTHS[d.getMonth()]} ${d.getDate()}`
}

// The muted line under a spawn: `14:24 · Sonnet 5.6 · Medium · 810K tokens · PASS`.
export function rowMeta(parts: { time: string; model: string; tokens: number | null; word: string }): string {
  return [parts.time, parts.model, parts.tokens ? `${fmtTokens(parts.tokens)} tokens` : '', parts.word].filter(Boolean).join(' · ')
}

// The card's summary: `43 spawns · $4.10`.
export function spawnsSummary(s: PaneSpawns): string {
  return s.totals.usd > 0 ? `${plural(s.totals.spawns, 'agent')} · ${fmtUsd(s.totals.usd)}` : plural(s.totals.spawns, 'agent')
}

// The newest history rows the card shows before its "Show all".
export const HISTORY_ROWS = 5

export const askOf = (side: string, description: string): string => [side || '?', plain(description)].filter(Boolean).join(' · ')

// The saving first, as the app's "15% used": the % saved, the spend against the baseline at the right, the split by model.
export function spendBlock(ui: Ui, s: PaneSpawns, look: Look) {
  const { Box, Text } = ui
  const t = s.totals
  const versus = (t.base_usd > 0 ? `${fmtCost(t.usd)} of ${fmtCost(t.base_usd)}${t.base_label ? ` on ${t.base_label}` : ''}` : fmtCost(t.usd)) + (t.main ? ' · agents only' : '')
  const models = t.by_model.filter(m => m.spawns > 0)
  const week = t.week && shareText(t.week, 0) ? weekText(t.week) : ''
  return (
    <Box flexDirection="column" rowGap={0}>
      <Box flexDirection="row" justifyContent="space-between" columnGap={1}>
        <Text weight="semibold">{`${t.saved_pct}% saved`}</Text>
        <Text dimColor tabular>{versus}</Text>
      </Box>
      {models.length > 0 ? bar(ui, look, models.map(m => ({ pct: m.pct, color: MODEL_COLOR[m.model] ?? GREY })), `Spend by model: ${models.map(m => `${m.label} ${m.pct}%`).join(', ')}`) : null}
      {models.length > 0 ? (
        <Box flexDirection="row" columnGap={1}>
          <Text>{' '}</Text>
          <Box flexGrow={1} flexShrink={1}>
            <Text dimColor>Model</Text>
          </Box>
          <Box width={6} justifyContent="flex-end">
            <Text dimColor>Tokens</Text>
          </Box>
          <Box width={6} justifyContent="flex-end">
            <Text dimColor>Agents</Text>
          </Box>
          <Box width={8} justifyContent="flex-end">
            <Text dimColor>Cost</Text>
          </Box>
          <Box width={5} justifyContent="flex-end">
            <Text dimColor>Share</Text>
          </Box>
          {week ? (
            <Box width={7} justifyContent="flex-end">
              <Text dimColor>Week</Text>
            </Box>
          ) : null}
        </Box>
      ) : null}
      {models.map(m => (
        <Box flexDirection="row" columnGap={1}>
          <Text color={themeOf(MODEL_COLOR[m.model] ?? GREY)}>■</Text>
          <Box flexGrow={1} flexShrink={1}>
            <Text>{m.label}</Text>
          </Box>
          <Box width={6} justifyContent="flex-end">
            <Text dimColor tabular>{m.tokens > 0 ? fmtTokens(m.tokens) : '—'}</Text>
          </Box>
          <Box width={6} justifyContent="flex-end">
            <Text dimColor tabular>{String(m.spawns)}</Text>
          </Box>
          <Box width={8} justifyContent="flex-end">
            <Text dimColor tabular>{fmtCost(m.usd)}</Text>
          </Box>
          <Box width={5} justifyContent="flex-end">
            <Text tabular>{`${m.pct}%`}</Text>
          </Box>
          {week ? (
            <Box width={7} justifyContent="flex-end">
              <Text tabular>{weekShare(t, m)}</Text>
            </Box>
          ) : null}
        </Box>
      ))}
      {mainLines(t) ? kv(ui, 'Agents', mainLines(t)!.agents) : t.tokens > 0 ? kv(ui, 'Tokens', fmtTokens(t.tokens)) : null}
      {mainLines(t) ? kv(ui, 'Main session', mainLines(t)!.main) : null}
      {mainLines(t) ? kv(ui, 'Session total', mainLines(t)!.total) : null}
      {week ? kv(ui, 'Weekly limit', week) : null}
      {t.open_fail > 0 ? kv(ui, 'Open FAIL', String(t.open_fail), 'error') : null}
    </Box>
  )
}

// The rows of the Agents page and of its detail page: the given rows by day, and their alt text. What runs now has its own page (running.tsx).
export function spawnRowsOf(s: PaneSpawns, rows: PaneRow[], now: number) {
  const labels = Object.fromEntries(s.totals.by_model.map(m => [m.model, m.label]))
  const wordTone = (tone: string): Tone | null => (tone === 'success' ? 'green' : tone === 'error' ? 'red' : tone === 'warning' ? 'amber' : tone === ORANGE ? 'orange' : null)
  const days: { label: string; rows: SpawnRow[] }[] = []
  const alt: string[] = []
  for (const r of rows) {
    const st = rowStatus(r)
    const row: SpawnRow = { tone: toneOf(st.tone), side: sideLabel(r.side), desc: plain(r.description), cost: r.usd !== null ? fmtUsd(r.usd) : '', meta: rowMeta({ time: r.ts === null ? '' : fmtStart(r.ts), model: modelName(r.model, r.effort, r.label ? { [r.model]: r.label } : labels), tokens: r.tokens, word: '' }), word: st.word, wordTone: wordTone(st.tone) }
    const label = dayLabel(r.ts, now)
    const last = days[days.length - 1]
    if (last && last.label === label) last.rows.push(row)
    else {
      days.push({ label, rows: [row] })
      if (label) alt.push(label)
    }
    alt.push(r.side, row.desc, row.cost, rowMeta({ time: r.ts === null ? '' : fmtStart(r.ts), model: modelName(r.model, r.effort, r.label ? { [r.model]: r.label } : labels), tokens: r.tokens, word: st.word }))
  }
  return { days, alt }
}

// The main session's own spend and the session total (agents + main), or null on older hooks or with no main tokens.
// A model with no known price keeps its tokens and makes the total a floor (`at least`), never a $0.
export function mainLines(t: PaneTotals): { agents: string; main: string; total: string } | null {
  const m = t.main
  if (!m) return null
  // short on purpose, so each fits the narrowest pane: tokens, amount, its part of the weekly limit
  const floor = m.unpriced_tokens > 0 ? '≥ ' : ''
  const w = t.week
  const line = (tokens: number, usd: string, share: string) => [fmtTokens(tokens), usd, share].filter(Boolean).join(' · ')
  return {
    agents: line(t.tokens, fmtCost(t.usd), shareText(w, w?.agents)),
    main: line(m.tokens + m.unpriced_tokens, `${floor}${fmtCost(m.usd)}`, shareText(w, w?.main)),
    total: line(t.tokens + m.tokens + m.unpriced_tokens, `${floor}${fmtCost(t.session_usd ?? t.usd + m.usd)}`, shareText(w, w ? w.agents + w.main : undefined)),
  }
}

// The spend card's content and alt text, for the Spawns page and Home. Home's At a glance already holds the open FAIL.
// A model's part of the weekly limit, by its agents' spend this week; '' when there is none to show.
const weekShare = (t: PaneTotals, m: PaneModel): string => shareText(t.week, t.week ? t.week.by_model[m.label] ?? 0 : undefined)

export function spendOf(t: PaneTotals, openFail: boolean) {
  const models = t.by_model.filter(m => m.spawns > 0)
  // agents that cost more than the same work on the base model: an over cost in red, never a negative saving
  const over = t.base_usd > 0 && t.usd > t.base_usd
  const pct = Math.abs(t.saved_pct)
  const saved = over ? `${pct}% over cost` : `${t.saved_pct}% saved`
  const on = t.base_label ? ` on ${t.base_label}` : ''
  const scope = t.main ? ' · agents only' : '' // the saving compares agents with the main model; the main session itself is never a saving
  const versus = (t.base_usd <= 0 ? fmtCost(t.usd) : over ? `${fmtCost(t.usd)} · ${fmtCost(t.usd - t.base_usd)} more than ${fmtCost(t.base_usd)}${on}` : `${fmtCost(t.usd)} of ${fmtCost(t.base_usd)}${on}`) + scope
  const tone: Tone | null = over ? 'red' : null
  const main = mainLines(t)
  const week = t.week && shareText(t.week, 0) ? weekText(t.week) : ''
  const facts: Fact[] = [main ? { label: 'Agents', value: main.agents } : t.tokens > 0 ? { label: 'Tokens', value: fmtTokens(t.tokens) } : null, main ? { label: 'Main session', value: main.main } : null, main ? { label: 'Session total', value: main.total } : null, week ? { label: 'Weekly limit', value: week } : null, openFail && t.open_fail > 0 ? { label: 'Open FAIL', value: String(t.open_fail), tone: 'red' as Tone } : null].filter((x): x is Fact => x !== null)
  const alt = [
    saved,
    versus,
    models.length ? `Spend by model: ${models.map(m => `${m.label} ${m.pct}%`).join(', ')}` : null,
    ...models.map(m => `${m.label}: ${m.tokens > 0 ? `${fmtTokens(m.tokens)} tokens, ` : ''}${plural(m.spawns, 'agent')}, ${fmtCost(m.usd)}, ${m.pct}% of spend${weekShare(t, m) ? `, ${weekShare(t, m)} of the week` : ''}`),
    ...facts.flatMap(f => [f.label, f.value]),
  ]
  return { saved, tone, versus, facts, alt, models: models.map(m => ({ label: m.label, tone: toneOf(MODEL_COLOR[m.model] ?? GREY), tokens: m.tokens > 0 ? fmtTokens(m.tokens) : '', spawns: m.spawns, usd: fmtCost(m.usd), pct: m.pct, week: weekShare(t, m) })) }
}

// Agents on the desktop: the saving and the spend split by model, the history by day (newest first) with its
// Show all and the section's Full details under it.
// The Prompt checkup counts, shown in the Agents page only once the hook has flagged something (nothing to read before that).
function checkupLast(c: PaneCheckup): string | null {
  if (!c.last || c.last.problems.length === 0) return null
  return `Last, ${c.last.kind === 'user' ? 'your ask' : 'an agent prompt'}: ${c.last.problems.join('; ')}`
}
function checkupShown(c: PaneCheckup | null | undefined): c is PaneCheckup {
  return !!c && c.agent + c.user + c.denied > 0
}
export function checkupPic(ui: Ui, look: Look, c: PaneCheckup | null | undefined) {
  if (!checkupShown(c)) return null
  const last = checkupLast(c)
  return pic(ui, look, checkupBlock({ paneW: paneW(look), agent: c.agent, user: c.user, denied: c.denied, last }), [
    'Prompt checkup',
    `Agent prompts flagged ${c.agent}`,
    `Your asks flagged ${c.user}`,
    c.denied > 0 ? `Agents refused ${c.denied}` : null,
    last,
  ])
}
export function checkupText(ui: Ui, c: PaneCheckup | null | undefined) {
  const { Box, Text } = ui
  if (!checkupShown(c)) return null
  const last = checkupLast(c)
  const counts = [`${c.agent} agent prompts`, `${c.user} of your asks`, ...(c.denied > 0 ? [`${c.denied} refused`] : [])].join(' · ')
  return (
    <Box flexDirection="column">
      <Text size="caption" weight="medium" dimColor>Prompt checkup</Text>
      <Text tabular>{counts}</Text>
      {last ? <Text size="caption" dimColor>{last}</Text> : null}
    </Box>
  )
}

// ---- Decisions

// The newest decisions each group shows before its "Show all".
export const DECISION_ROWS = 5

// A decision as every view reads it: the Judge's question loses its "judge: " lead; a note (`memo.py note`) has no question.
export function decisionOf(d: PaneDecision, judge: boolean): DecisionRow {
  const q = plain(judge ? d.q.replace(/^\s*judge:\s*/i, '') : d.q)
  return { when: d.other ? `${fmtWhen(d.ts)} · other` : fmtWhen(d.ts), q, a: plain(d.a), note: q.toLowerCase() === 'note' || q === '' }
}

// ---- the detail page

export type Detail = { icon: IconName; tone: Tone; title: string; sub: string | null; subTone?: Tone | null; cards: Block[]; alt: (string | null | undefined)[] }

// What a Full details button opens: the page's own cards with nothing cut, and their whole text for the alt and for Copy.
export function detailOf(id: string, p: Pane | null, g: Guide | null, look: Look, now: number): Detail | null {
  const w = paneW(look)
  if (id.startsWith('receipt:')) {
    const line = p?.resume?.last[Number(id.slice(8))]
    if (!line) return null
    const x = receiptOf(line)
    const time = x.time ? fmtWhen(x.time, true) : ''
    return { icon: 'receipt', tone: 'blue', title: 'Receipt', sub: null, cards: receiptDetail({ ...x, time }, w), alt: [time, x.usd, x.spawns, x.tokens, x.money, x.text, ...x.details] }
  }
  if (id === 'guide' && g) {
    const v = viewOf(g)
    const items = v.items.map(it => ({ text: plain(it.text), word: priority(it.p).word, tone: toneOf(priority(it.p).tone) }))
    const note = items.length ? null : clearNote(g, v)
    const f = guideFacts(g, v)
    const open = v.items.filter(i => i.p !== '✅').length
    return {
      icon: 'compass',
      tone: 'coral',
      title: 'Guide',
      sub: open > 0 ? `${open} open` : null,
      subTone: open > 0 ? 'amber' : null,
      cards: guideDetail({ paneW: w, items, note, facts: f.facts }),
      alt: [...items.flatMap((x, i) => [i === 0 ? `Next up, ${x.word} priority` : `Then, ${x.word} priority`, x.text]), note?.title, note?.text, ...f.alt],
    }
  }
  if (id === 'resume' && p?.resume) {
    const r = p.resume
    const needs = r.needs.map((n, i) => ({ n: String(n.n ?? i + 1), text: plain(n.text), other: n.other }))
    const list = (title: string, lines: string[]) => (lines.length ? [title, ...lines] : [])
    return {
      icon: 'bookmark',
      tone: 'blue',
      title: 'Resume',
      sub: r.needs_open > 0 ? `${r.needs_open} need you` : null,
      subTone: r.needs_open > 0 ? 'amber' : null,
      cards: resumeDetail({ paneW: w, now: r.now.map(plain), next: r.next.map(plain), needs, needsOpen: r.needs_open, left: r.left.map(plain), facts: [] }),
      alt: [...list('Now', r.now.map(plain)), ...list('Next', r.next.map(plain)), ...list('Needs you', needs.map(n => `${n.text}${n.other ? ' · other' : ''}`)), ...list('Left', r.left.map(plain))],
    }
  }
  if (id === 'spawns' && p?.spawns) {
    const s = p.spawns
    const { days, alt } = spawnRowsOf(s, [...s.rows].reverse(), now)
    return { icon: 'fork', tone: 'violet', title: 'Agents', sub: spawnsSummary(s), subTone: s.totals.open_fail > 0 ? 'red' : null, cards: spawnsDetail({ paneW: w, days }), alt: ['History', ...alt] }
  }
  if (id === 'decisions' && p?.decisions) {
    const d = p.decisions
    const group = (title: string, n: number, list: PaneDecision[], judge: boolean) => {
      const rows = list.map(x => decisionOf(x, judge))
      return { cards: decisionCards(title, n, rows, w, WHOLE), alt: [title, String(n), ...rows.flatMap(x => [x.when, x.note ? null : x.q, x.a])] }
    }
    const you = group('By you', d.n_you, d.you, false)
    const judge = group('By Judge', d.n_judge, d.judge, true)
    return { icon: 'scale', tone: 'teal', title: 'Decisions', sub: `${d.n_you + d.n_judge} · ${d.n_judge} by Judge`, cards: [...you.cards, ...judge.cards], alt: [...you.alt, ...judge.alt] }
  }
  return null
}

// ---- Home

// Nothing open: what the memo says next, or that all is clear.
export function clearNote(g: Guide | null, v: GuideView | null): { title: string; text: string } {
  return g ? clearTitle(plain(v?.top?.text ?? g.line.replace(/^\s*🧭\s*/, ''))) : { title: 'All clear', text: 'Nothing from the guide yet' }
}

// ---- the pane

// The brand line under the last section: on the desktop a muted picture row (the mascot, the English and Arabic name); in the
// terminal the name alone, dim and centred.
export function brandFoot(ui: Ui, look: Look, v: VersionView | null = null) {
  const { Box, Text } = ui
  if (hasSvg(ui, look)) {
    const line = versionFoot(ui, look, v)
    const brand = pic(ui, look, brandFooter(), [`${BRAND_EN} · ${BRAND_AR}`])
    return line ? <Box flexDirection="column">{brand}{line}</Box> : brand
  }
  return (
    <Box flexDirection="column" alignItems="center">
      <Text dimColor>{`${BRAND_EN} · ${BRAND_AR}`}</Text>
      {v ? <Text dimColor>{v.line}</Text> : null}
    </Box>
  )
}

// The payload with this session's part of the weekly limit in its totals (week.ts), for the spend card.
export const withWeek = (p: Pane | null, week: WeekShare | null): Pane | null =>
  p && p.cmd.week && week ? { ...p, spawns: { ...p.spawns, totals: { ...p.spawns.totals, week } } } : p
