import type { EngineInterface } from 'claude-code'

import type { Guide, GuideItem, Pane, PaneClose, PaneDecision, Plan, PaneLive, PaneCheckup, PaneRow, PaneModel, PaneSpawns, PaneTotals, WeekShare } from '../types'
import { overridesCard, overridesPage } from './editor'
import { BRAND_AR, BRAND_EN, WHOLE, brandFooter, checkupBlock, closeCard, decisionCards, guideBlock, guideDetail, homeBlocks, othersBlock, receiptCard, receiptDetail, resumeBlocks, resumeDetail, spawnsBlocks, spawnsDetail, subhead, toneOf } from './html'
import type { Block, CardItem, DecisionRow, Fact, Receipt, SpawnRow, Tone } from './html'
import { getPlan, planWhere, tasksDetail, tasksHomeCard, tasksTerminal } from './tasks'
import { closeAlt, closeFact, closeHomeCard, closeTerminal, closeView } from './close'
import { getWeek, liveWeek, shareText, weekText } from './week'
import { getVersionView, versionFoot, versionHomeCard } from './version'
import type { VersionView } from './version'
import { getMainRunning, getWaitBusy, getWorkBusy, runningDetail, runningHomeCard, runningPage, runningTerminal } from './running'
import {
  fmtTokens,
  modelName,
  plural,
  ACCENT,
  GREY,
  bar,
  caretOf,
  card,
  copyPrompt,
  copyText,
  dotIcon,
  emptyLine,
  fillPrompt,
  getDismissedTs,
  getFolds,
  getGuide,
  getHiddenKey,
  getPane,
  getPaneDetail,
  getPaneNavTs,
  getPaneTab,
  navBar,
  NAV,
  getPaneView,
  openDetail,
  setPaneView,
  getRunning,
  heading,
  GLYPH,
  buttonRow,
  glyph,
  hasSvg,
  htmlSection,
  emptyPic,
  paneW,
  passedLine,
  pic,
  hideKeyOf,
  idOf,
  isOpen,
  kv,
  longText,
  lookOf,
  moreButton,
  othersToggle,
  plain,
  rule,
  ruled,
  sections,
  setFold,
  shortHash,
  showGuide,
  themeOf,
  undoRow,
  uniqueIds,
  viewOf,
} from './shared'
import type { Folds, GuideView, IconName, Look, RenderEvent, Ui } from './shared'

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
function row(ui: Ui, lead: JSX.Element | null, body: JSX.Element | (JSX.Element | null)[], value?: JSX.Element | null) {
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
function dot(ui: Ui, look: Look, tone: string, word: string) {
  const { Text } = ui
  const theme = themeOf(tone)
  return dotIcon(ui, look, tone, word) ?? (theme ? <Text color={theme}>●</Text> : <Text dimColor>●</Text>)
}

// The dot of a guide priority and its word: red 🔴 urgent, orange 🟠 high, amber 🟡 medium / 💰 budget, green 🟢 / ✅ ok; grey for
// the rest. The colour never carries the meaning alone: the desktop's dot has the word as its alt, the terminal a muted word line.
function priority(p: string | undefined): { word: string; tone: string } {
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
function guideNumbers(ui: Ui, g: Guide, v: GuideView, look: Look): JSX.Element[] {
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

// The guide's actions, right under the items they act on, all buttons in one wrapping row: one primary (Check all when 2+ items
// are open, else Use; Save memo when nothing else is open), the rest secondary, then `extra` (the card's Full details, Show all).
// On the desktop each label leads with its glyph (GLYPH).
function guideActions($: EngineInterface, ui: Ui, g: Guide, v: GuideView, look: Look, extra: (JSX.Element | null)[] = []) {
  const { Button } = ui
  const all = g.all && g.all.n >= 2 ? g.all : null
  return buttonRow(ui, [
    all ? <Button key="check-all" label={glyph(look, GLYPH.all, `Check all (${all.n})`)} variant="primary" onPress={() => fillPrompt($, g, all.fill)} /> : null,
    v.done ? null : <Button key="use" label={glyph(look, GLYPH.use, 'Use')} variant={all ? 'secondary' : 'primary'} onPress={() => fillPrompt($, g, v.prompt)} />,
    v.recheck ? <Button key="recheck" label={glyph(look, GLYPH.recheck, 'Re-check')} variant="secondary" onPress={() => fillPrompt($, g, v.recheck as string)} /> : null,
    v.done ? null : <Button key="copy" label={glyph(look, GLYPH.copy, 'Copy')} variant="secondary" onPress={press => copyPrompt($, v.prompt, press.surface)} />,
    v.memo ? <Button key="memo" label={glyph(look, GLYPH.memo, v.memoAuto ? 'Compact' : 'Save memo')} variant={v.done ? 'primary' : 'secondary'} onPress={() => fillPrompt($, g, v.memoAuto ? '/compact' : '/abofles:memo')} /> : null,
    ...extra,
  ])
}

// A guide item: its priority dot and its text. The top item — the one Use hands over — is shown whole; the others are dim, one row.
function guideItem($: EngineInterface, ui: Ui, look: Look, folds: Folds, it: GuideItem, top: boolean) {
  const { Text } = ui
  const { word, tone } = priority(it.p)
  const text = plain(it.text)
  return row(ui, dot(ui, look, tone, `${word} priority`), [
    top ? <Text>{text}</Text> : longText($, ui, look, folds, `guide:${idOf(it)}`, text, { dim: true, indent: 3 }),
    look.svg ? null : <Text size="caption" dimColor>{word}</Text>,
  ])
}

// Nothing open, by the guide's own line: the open task list's step, the memo's Next, or its Left line when it has no Next; else all is clear.
export function clearTitle(text: string): { title: string; text: string } {
  const m = /\b(?:(next|left) from the memo|(in work)):\s*(.+)$/i.exec(text)
  if (!m) return { title: 'All clear', text }
  return { title: m[2] ? 'In work' : m[1]!.toLowerCase() === 'left' ? 'Left from the memo' : 'Next from the memo', text: m[3]! }
}

// Nothing open: "All clear", or where the next thing comes from and its text.
function clearRows($: EngineInterface, ui: Ui, g: Guide, top: GuideItem | undefined, folds: Folds, look: Look): JSX.Element {
  const { Box } = ui
  const c = clearTitle(plain(top?.text ?? g.line.replace(/^\s*🧭\s*/, '')))
  return (
    <Box flexDirection="column">
      {emptyLine(ui, look, c.title, 'check', 'success')}
      {longText($, ui, look, folds, `guide:clear:${top ? idOf(top) : 'line'}`, c.text, { dim: c.title === 'All clear', lines: 2 })}
    </Box>
  )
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

function guideFacts(g: Guide, v: GuideView): { facts: Fact[]; alt: string[] } {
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

// The Guide where the surface draws SVG: one HTML card (html.ts) — "Next up" with the top item's priority pill and its text, the
// other open items one line each, the numbers as two-edge facts — and the buttons under it, the card's Full details and Show all
// last. The card's alt carries every text, one per line.
function guideHtml($: EngineInterface, ui: Ui, g: Guide, v: GuideView, folds: Folds, look: Look): (JSX.Element | null)[] {
  const { Button } = ui
  const cardItem = (it: GuideItem): CardItem => {
    const { word, tone } = priority(it.p)
    return { text: plain(it.text), word, tone: toneOf(tone) }
  }
  const clear = v.done || v.items.length === 0
  const [top, ...rest] = clear ? [] : v.items
  const shown = isOpen(folds, 'more:guide', false) ? rest : rest.slice(0, 2)
  let note: { title: string; text: string } | null = null
  if (clear) note = clearTitle(plain(v.top?.text ?? g.line.replace(/^\s*🧭\s*/, '')))
  const t = guideFacts(g, v)
  const { block, more } = guideBlock({ paneW: paneW(look), top: top ? cardItem(top) : null, rest: shown.map(cardItem), clear: note, facts: t.facts })
  const alt = [
    ...(top ? [`Next up, ${cardItem(top).word} priority`, cardItem(top).text] : []),
    ...(note ? [note.title, note.text] : []),
    ...(shown.length > 0 ? ['Also open', ...shown.flatMap(it => [`${cardItem(it).word} priority`, cardItem(it).text])] : []),
    ...t.alt,
  ]
  const extra = [
    more || rest.length > shown.length ? <Button key="detail:guide" label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, 'guide')} /> : null,
    moreButton($, ui, folds, 'guide', v.items.length, rest.length > 2 ? 3 : v.items.length, look),
  ]
  return [pic(ui, look, block, alt), !v.done || v.memo || extra.some(Boolean) ? guideActions($, ui, g, v, look, extra) : null]
}

function guideCard($: EngineInterface, ui: Ui, g: Guide, hidden: boolean, last: Guide['last_resolved'], busy: boolean, folds: Folds, look: Look) {
  const { Box, Button, Text } = ui
  const v = viewOf(g)
  const open = v.items.filter(i => i.p !== '✅')
  const parts: (JSX.Element | null)[] = []
  const summary = hidden ? 'hidden' : v.done ? 'all clear' : open.length > 0 ? `${open.length} open` : null
  const tone = hidden ? undefined : v.done ? 'success' : open.length > 0 ? 'warning' : undefined
  if (last) parts.push(undoRow($, ui, g, last, busy, true))
  if (hidden) {
    parts.push(
      <Box flexDirection="row" justifyContent="space-between" alignItems="center" columnGap={1}>
        <Text dimColor>Hidden until the list changes.</Text>
        <Button key="show" label={glyph(look, GLYPH.show, 'Show')} variant={look.svg ? 'secondary' : undefined} plain={look.svg ? undefined : true} dimColor={look.svg ? undefined : true} onPress={() => showGuide($)} />
      </Box>,
    )
  }
  if (hasSvg(ui, look)) {
    if (!hidden) parts.push(...guideHtml($, ui, g, v, folds, look))
    return htmlSection(ui, look, { icon: 'compass', tone: 'coral', title: 'Guide', summary, summaryTone: tone ? toneOf(tone) : null }, parts)
  }
  if (!hidden) {
    if (v.done || v.items.length === 0) parts.push(clearRows($, ui, g, v.top, folds, look))
    else {
      const [top, ...rest] = v.items
      const shown = isOpen(folds, 'more:guide', false) ? rest : rest.slice(0, 2)
      parts.push(
        <Box flexDirection="column" rowGap={1}>
          {guideItem($, ui, look, folds, top!, true)}
          {shown.map(it => guideItem($, ui, look, folds, it, false))}
          {moreButton($, ui, folds, 'guide', v.items.length, rest.length > 2 ? 3 : v.items.length)}
        </Box>,
      )
    }
    if (!v.done || v.memo) parts.push(guideActions($, ui, g, v, look))
    const numbers = guideNumbers(ui, g, v, look)
    if (numbers.length > 0) parts.push(rule(ui, look, 'row divider', true), <Box flexDirection="column">{numbers}</Box>)
  }
  return card($, ui, { id: 'guide', title: 'Guide', summary, tone, folds, icon: 'compass', look }, <Box flexDirection="column" rowGap={1}>{parts}</Box>)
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

// A receipt as one row, as the app lists its own: the grey caret that opens the details, the time, the spawns, and at the right
// the cost and the saving in columns of their own; open, its done / check / open lines under it.
function receiptRow($: EngineInterface, ui: Ui, look: Look, folds: Folds, line: string, i: number): JSX.Element {
  const { Box, Button, Text } = ui
  const r = receiptOf(line)
  const id = `rcpt:${r.time ?? 'x'}:${i}`
  const open = isOpen(folds, id, false)
  const when = r.time ? fmtWhen(r.time) : ''
  return (
    <Box flexDirection="column" rowGap={0}>
      <Box flexDirection="row" alignItems="center" columnGap={1}>
        {r.details.length > 0 ? <Button key={id} label={caretOf(open)} plain dimColor onPress={() => setFold($, id, !open)} /> : null}
        <Box flexDirection="row" flexGrow={1} flexShrink={1} minWidth={0} columnGap={2}>
          {when ? <Text dimColor tabular>{when}</Text> : null}
          {r.spawns ? <Text>{r.spawns}</Text> : longText($, ui, look, folds, `${id}:text`, r.text, { indent: when ? 14 : 0 })}
        </Box>
        {r.spawns ? (
          <Box width={7} justifyContent="flex-end" flexShrink={0}>
            <Text dimColor tabular>{r.usd ?? '-'}</Text>
          </Box>
        ) : null}
        {r.spawns ? (
          <Box width={4} justifyContent="flex-end" flexShrink={0}>
            <Text dimColor tabular>{r.saved ?? '-'}</Text>
          </Box>
        ) : null}
      </Box>
      {open ? (
        <Box flexDirection="column" paddingLeft={3}>
          {r.details.map((d, j) => longText($, ui, look, folds, `${id}:d${j}`, d, { caption: true, dim: true, indent: 3, lines: 2 }))}
        </Box>
      ) : null}
    </Box>
  )
}

// A group of a card: its captioned heading (with an icon and a count or note at the right) and its rows.
function group(ui: Ui, head: JSX.Element, rows: (JSX.Element | null)[]) {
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
const NO_MEMO = 'No memo yet — it starts at the first receipt'

// What the memo's last tidy-up moved, as one fact; nothing moved lately: no fact.
function healthFact(h: Pane['memo_health']): Fact | null {
  if (!h) return null
  const moved = h.archived_items + h.archived_sessions + h.trimmed
  const parts = [moved ? `${moved} archived` : '', h.deduped ? `${h.deduped} duplicate${h.deduped === 1 ? '' : 's'} removed` : ''].filter(Boolean)
  return parts.length > 0 ? { label: 'Tidied', value: parts.join(' · ') } : null
}

function resumeHtml($: EngineInterface, ui: Ui, r: Pane['resume'], folds: Folds, look: Look, g: Guide | null, health: Pane['memo_health']) {
  const { Button } = ui
  const head = { icon: 'bookmark' as const, tone: 'blue' as const, title: 'Resume' }
  if (r === null) return htmlSection(ui, look, head, [emptyPic(ui, look, NO_MEMO)])
  const hp = headParts(r.head)
  const needs = isOpen(folds, 'more:needs', false) ? r.needs : r.needs.slice(0, 3)
  const left = isOpen(folds, 'more:left', false) ? r.left : r.left.slice(0, 3)
  const receipts: Receipt[] = r.last.map(l => {
    const x = receiptOf(l)
    return { ...x, time: x.time ? fmtWhen(x.time) : '' }
  })
  const facts: Fact[] = [hp.session ? { label: 'Session', value: hp.session } : null, hp.memo ? { label: 'Memo saved', value: fmtWhen(hp.memo, true) } : null, hp.away ? { label: 'Away', value: hp.away } : null, healthFact(health)].filter(
    (x): x is Fact => x !== null,
  )
  const nums = needs.map((n, i) => String(n.n ?? i + 1))
  const others = r.others_items ?? []
  const othersN = r.others ? r.others.sessions + r.others.projects : others.length
  const w = paneW(look)
  const b = resumeBlocks({ paneW: w, now: r.now.map(plain), next: r.next.map(plain), needs: needs.map((n, i) => ({ n: nums[i]!, text: plain(n.text), other: n.other })), needsOpen: r.needs_open, left: left.map(plain), facts })
  const body: (JSX.Element | null)[] = []
  if (b.status) body.push(pic(ui, look, b.status, [...(r.now.length ? ['Now', ...r.now.map(plain)] : []), ...(r.next.length ? ['Next', ...r.next.map(plain)] : [])]))
  const needsRow = [
    // secondary: the Guide's action is the pane's one primary (its first item is usually this same ask)
    r.needs_fill ? <Button key="check-needs" label={glyph(look, GLYPH.all, `Check all (${r.needs_open})`)} variant="secondary" onPress={() => fillPrompt($, g, r.needs_fill as string)} /> : null,
    moreButton($, ui, folds, 'needs', r.needs.length, 3, look),
    others.length > 0 ? othersToggle($, ui, folds, 'needs', othersN, look) : null,
  ]
  const leftRow = [moreButton($, ui, folds, 'left', r.left.length, 3, look)]
  // Full details joins the last card's row, so the block ends in one line of buttons
  const detail = b.status || b.needs || b.left ? <Button key="detail:resume" label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, 'resume')} /> : null
  if (b.needs) body.push(pic(ui, look, b.needs, ['Needs you', `${r.needs_open} open`, ...needs.map(n => (n.other ? `${plain(n.text)} · other` : plain(n.text)))]), buttonRow(ui, b.left ? needsRow : [...needsRow, detail]))
  if (!b.needs && others.length > 0) body.push(buttonRow(ui, needsRow))
  if (others.length > 0 && isOpen(folds, 'others:needs', false)) {
    const rows = others.map(n => ({ text: plain(n.text) }))
    body.push(pic(ui, look, othersBlock(othersN, rows, w), ['Other sessions and projects', String(othersN), ...rows.map(x => x.text)]))
  }
  if (b.left) body.push(pic(ui, look, b.left, ['Left', ...left.map(plain)]), buttonRow(ui, [...leftRow, detail]))
  if (detail && !b.needs && !b.left) body.push(buttonRow(ui, [detail]))
  // the last receipts: a card each, with its Full details right under it (every line of the receipt on a page of its own)
  if (receipts.length > 0) {
    body.push(pic(ui, look, subhead('Last receipts'), ['Last receipts']))
    receipts.forEach((x, i) => {
      body.push(pic(ui, look, receiptCard(x, w), [x.time, x.spawns ?? x.text, x.usd, x.saved ? `${x.saved} saved` : null, ...x.details]))
      body.push(buttonRow(ui, [<Button key={`detail:receipt:${i}`} label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, `receipt:${i}`)} />]))
    })
  }
  if (b.facts) body.push(pic(ui, look, b.facts, facts.flatMap(f => [f.label, f.value])))
  const summary = r.needs_open > 0 ? `${r.needs_open} need you` : hp.memo ? `memo ${fmtWhen(hp.memo)}` : null
  return htmlSection(ui, look, { ...head, summary, summaryTone: r.needs_open > 0 ? 'amber' : null }, body)
}

function resumeCard($: EngineInterface, ui: Ui, r: Pane['resume'], folds: Folds, look: Look, g: Guide | null, health: Pane['memo_health']) {
  const { Box, Button, Text } = ui
  if (hasSvg(ui, look)) return resumeHtml($, ui, r, folds, look, g, health)
  if (r === null) return card($, ui, { id: 'resume', title: 'Resume', def: false, folds, icon: 'bookmark', look }, emptyLine(ui, look, NO_MEMO, 'bookmark'))
  const head = headParts(r.head) // not `h`: that name is the JSX factory
  const ic = (name: IconName, color?: string) => ({ look, name, color })
  const lines = (key: string, list: string[], n: number) => list.map((t, i) => longText($, ui, look, folds, `resume:${key}:${i}`, plain(t), { lines: n }))
  const parts: (JSX.Element | null)[] = []
  if (r.now.length > 0) parts.push(group(ui, heading(ui, 'Now', undefined, undefined, ic('clock')), lines('now', r.now, 2)))
  if (r.next.length > 0) parts.push(group(ui, heading(ui, 'Next', undefined, undefined, ic('arrow')), lines('next', r.next, 2)))
  if (r.needs.length > 0) {
    const shown = isOpen(folds, 'more:needs', false) ? r.needs : r.needs.slice(0, 3)
    const rows = shown.map((n, i) => {
      const num = String(n.n ?? i + 1)
      return row(
        ui,
        <Box width={2} justifyContent="flex-end">
          {n.other ? <Text dimColor>•</Text> : <Text color="warning">•</Text>}
        </Box>,
        longText($, ui, look, folds, `resume:needs:${num}`, n.other ? `${plain(n.text)} · other` : plain(n.text), { indent: 3, lines: 2, dim: n.other === true }),
      )
    })
    parts.push(
      group(ui, heading(ui, 'Needs you', String(r.needs_open), 'warning', ic('alert', '#e3a33b')), [
        ...rows,
        moreButton($, ui, folds, 'needs', r.needs.length, 3),
        r.needs_fill ? (
          <Box flexDirection="row">
            <Button key="check-needs" label={`Check all (${r.needs_open})`} variant="primary" onPress={() => fillPrompt($, g, r.needs_fill as string)} />
          </Box>
        ) : null,
      ]),
    )
  }
  const othersList = r.others_items ?? []
  if (othersList.length > 0) {
    const n = r.others ? r.others.sessions + r.others.projects : othersList.length
    const rows = isOpen(folds, 'others:needs', false)
      ? othersList.map((x, i) => {
          const num = String(x.n ?? i + 1)
          return row(ui, <Box width={2} justifyContent="flex-end"><Text dimColor>•</Text></Box>, longText($, ui, look, folds, `resume:others:${num}`, plain(x.text), { indent: 3, lines: 2, dim: true }))
        })
      : []
    parts.push(<Box flexDirection="column">{rows}{othersToggle($, ui, folds, 'needs', n)}</Box>)
  }
  if (r.left.length > 0) {
    const shown = isOpen(folds, 'more:left', false) ? r.left : r.left.slice(0, 3)
    const rows = shown.map((t, i) => row(ui, <Text dimColor>•</Text>, longText($, ui, look, folds, `resume:left:${i}`, plain(t), { indent: 2 })))
    parts.push(group(ui, heading(ui, 'Left', undefined, undefined, ic('list')), [...rows, moreButton($, ui, folds, 'left', r.left.length, 3)]))
  }
  if (r.last.length > 0) parts.push(group(ui, heading(ui, 'Last receipts', undefined, undefined, ic('receipt')), ruled(ui, look, r.last.map((l, i) => receiptRow($, ui, look, folds, l, i)))))
  const facts = [head.session ? kv(ui, 'Session', head.session) : null, head.memo ? kv(ui, 'Memo saved', fmtWhen(head.memo, true)) : null, head.away ? kv(ui, 'Away', head.away) : null, (() => {
    const f = healthFact(health)
    return f ? kv(ui, f.label, f.value) : null
  })()].filter(
    (x): x is JSX.Element => x !== null,
  )
  if (facts.length > 0) parts.push(rule(ui, look, 'row divider', true), <Box flexDirection="column">{facts}</Box>)
  const summary = r.needs_open > 0 ? `${r.needs_open} need you` : head.memo ? `memo ${fmtWhen(head.memo)}` : null
  return card($, ui, { id: 'resume', title: 'Resume', def: false, summary, tone: r.needs_open > 0 ? 'warning' : undefined, folds, icon: 'bookmark', look }, <Box flexDirection="column" rowGap={1}>{parts}</Box>)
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
const cellsOf = (s: string): number => Array.from(s).reduce((n, c) => n + (/\p{Extended_Pictographic}/u.test(c) ? 2 : 1), 0)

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
const HISTORY_ROWS = 5

// A spawn as an activity row: the status dot; the side in semibold and the ask (two rows, then Read more); the cost at the right;
// under them the muted meta line (time, model, tokens, the status word).
function spawnRow($: EngineInterface, ui: Ui, look: Look, folds: Folds, id: string, st: { tone: string; alt: string }, side: string, desc: string, cost: string, meta: string) {
  const { Box, Text } = ui
  const lead = sideLabel(side) || '?'
  return row(
    ui,
    dot(ui, look, st.tone, st.alt),
    [
      <Box flexDirection="row" alignItems="flex-start" columnGap={1}>
        <Box flexShrink={0}>
          <Text weight="semibold">{lead}</Text>
        </Box>
        <Box flexGrow={1} flexShrink={1} minWidth={0}>
          {desc ? longText($, ui, look, folds, id, desc, { indent: 3 + cellsOf(lead) + 1 + (cost ? 7 : 0), lines: 2 }) : null}
        </Box>
      </Box>,
      meta ? <Text size="caption" dimColor>{meta}</Text> : null,
    ],
    cost ? <Text dimColor tabular>{cost}</Text> : null,
  )
}

const askOf = (side: string, description: string): string => [side || '?', plain(description)].filter(Boolean).join(' · ')

// The saving first, as the app's "15% used": the % saved, the spend against the baseline at the right, the split by model.
function spendBlock(ui: Ui, s: PaneSpawns, look: Look) {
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
function spawnRowsOf(s: PaneSpawns, rows: PaneRow[], now: number) {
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
function checkupPic(ui: Ui, look: Look, c: PaneCheckup | null | undefined) {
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
function checkupText(ui: Ui, c: PaneCheckup | null | undefined) {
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

function spawnsHtml($: EngineInterface, ui: Ui, s: PaneSpawns, folds: Folds, look: Look, ts: number, now: number, ck?: PaneCheckup | null) {
  const { Button } = ui
  const t = s.totals
  const head = { icon: 'fork' as const, tone: 'violet' as const, title: 'Agents' }
  if (s.rows.length === 0) return htmlSection(ui, look, head, [emptyPic(ui, look, 'No agents yet'), checkupPic(ui, look, ck)])
  const spend = spendOf(t, true)
  const newest = [...s.rows].reverse()
  const { days, alt } = spawnRowsOf(s, isOpen(folds, 'more:history', false) ? newest : newest.slice(0, HISTORY_ROWS), now)
  const updated = ts > 0 ? `Updated ${fmtStart(ts)} · refreshes when a turn ends` : null
  const b = spawnsBlocks({ ...spend, paneW: paneW(look), days, updated })
  const body: (JSX.Element | null)[] = [
    pic(ui, look, b.spend, spend.alt),
    checkupPic(ui, look, ck),
  ]
  // a long history is split into cards: the first carries the whole list's alt, so it is read once
  b.history.forEach((c, i) => body.push(pic(ui, look, c, i === 0 ? ['History', 'newest first', ...alt, updated] : [])))
  body.push(
    buttonRow(ui, [
      moreButton($, ui, folds, 'history', Math.max(t.spawns + (t.sessions ?? 0), s.rows.length), HISTORY_ROWS, look, s.rows.length),
      <Button key="detail:spawns" label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, 'spawns')} />,
    ]),
  )
  return htmlSection(ui, look, { ...head, summary: spawnsSummary(s), summaryTone: t.open_fail > 0 ? 'red' : null }, body)
}

function spawnsCard($: EngineInterface, ui: Ui, s: PaneSpawns, folds: Folds, look: Look, ts: number, now: number, ck?: PaneCheckup | null) {
  const { Box, Text } = ui
  if (hasSvg(ui, look)) return spawnsHtml($, ui, s, folds, look, ts, now, ck)
  if (s.rows.length === 0) return card($, ui, { id: 'spawns', title: 'Agents', def: false, folds, icon: 'fork', look }, [emptyLine(ui, look, 'No agents yet', 'fork'), checkupText(ui, ck)])
  const t = s.totals
  const labels = Object.fromEntries(t.by_model.map(m => [m.model, m.label]))
  const parts: (JSX.Element | null)[] = [spendBlock(ui, s, look), checkupText(ui, ck)]
  if (s.rows.length > 0) {
    const newest = [...s.rows].reverse()
    const ids = uniqueIds(newest.map(r => `spawn:${r.ts ?? 'x'}:${shortHash(askOf(r.side, r.description))}`))
    const shown = (isOpen(folds, 'more:history', false) ? newest : newest.slice(0, HISTORY_ROWS)).map((r, i) => ({ r, id: ids[i]! }))
    // one muted caption per day; the rows under it show only the time
    const days: { label: string; rows: { r: PaneRow; id: string }[] }[] = []
    for (const x of shown) {
      const label = dayLabel(x.r.ts, now)
      const last = days[days.length - 1]
      if (last && last.label === label) last.rows.push(x)
      else days.push({ label, rows: [x] })
    }
    const daysOut = days.map(d => (
      <Box flexDirection="column" rowGap={1}>
        {d.label ? <Text size="caption" weight="medium" dimColor>{d.label}</Text> : null}
        {ruled(
          ui,
          look,
          d.rows.map(({ r, id }) => {
            const st = rowStatus(r)
            return spawnRow($, ui, look, folds, id, st, r.side, plain(r.description), r.usd !== null ? fmtUsd(r.usd) : '', rowMeta({ time: r.ts === null ? '' : fmtStart(r.ts), model: modelName(r.model, r.effort, r.label ? { [r.model]: r.label } : labels), tokens: r.tokens, word: st.word }))
          }),
        )}
      </Box>
    ))
    parts.push(rule(ui, look, 'row divider', true), group(ui, heading(ui, 'History', 'newest first', undefined, { look, name: 'clock' }), [...daysOut, moreButton($, ui, folds, 'history', Math.max(t.spawns + (t.sessions ?? 0), s.rows.length), HISTORY_ROWS, undefined, s.rows.length)]))
  }
  if (ts > 0) parts.push(<Text size="caption" dimColor>{`Updated ${fmtStart(ts)} · refreshes when a turn ends`}</Text>)
  return card($, ui, { id: 'spawns', title: 'Agents', def: false, summary: spawnsSummary(s), tone: t.open_fail > 0 ? 'error' : undefined, folds, icon: 'fork', look }, <Box flexDirection="column" rowGap={1}>{parts}</Box>)
}

// ---- Decisions

// The newest decisions each group shows before its "Show all".
const DECISION_ROWS = 5

// A decision as every view reads it: the Judge's question loses its "judge: " lead; a note (`memo.py note`) has no question.
function decisionOf(d: PaneDecision, judge: boolean): DecisionRow {
  const q = plain(judge ? d.q.replace(/^\s*judge:\s*/i, '') : d.q)
  return { when: d.other ? `${fmtWhen(d.ts)} · other` : fmtWhen(d.ts), q, a: plain(d.a), note: q.toLowerCase() === 'note' || q === '' }
}

// A decision: its time as a small muted headline, the question, and the answer under it after an arrow, in semibold — what was
// decided reads at a glance. A note is its text alone.
function decisionRow($: EngineInterface, ui: Ui, look: Look, folds: Folds, id: string, d: PaneDecision, judge: boolean) {
  const { Box, Text } = ui
  const { when, q, a, note } = decisionOf(d, judge)
  return (
    <Box flexDirection="column" rowGap={0}>
      <Text size="caption" dimColor tabular>{when}</Text>
      {note ? null : longText($, ui, look, folds, `${id}:q`, q, { lines: 2 })}
      {note
        ? longText($, ui, look, folds, `${id}:a`, a, { lines: 2 })
        : row(ui, <Text dimColor>→</Text>, longText($, ui, look, folds, `${id}:a`, a, { weight: 'semibold', indent: 2, lines: 2 }))}
    </Box>
  )
}

function decisionGroup($: EngineInterface, ui: Ui, look: Look, folds: Folds, id: string, title: string, rows: PaneDecision[], n: number, judge: boolean) {
  const shown = isOpen(folds, `more:${id}`, false) ? rows : rows.slice(0, DECISION_ROWS)
  const ids = uniqueIds(rows.map(d => `dec:${id}:${d.ts}:${shortHash(`${d.q}\n${d.a}`)}`))
  return group(ui, heading(ui, title, String(n), undefined, { look, name: judge ? 'scale' : 'user', color: judge ? ACCENT.scale : GREY }), [
    ...(rows.length === 0 ? [emptyLine(ui, look, 'No decisions yet', judge ? 'scale' : 'user')] : ruled(ui, look, shown.map((d, i) => decisionRow($, ui, look, folds, ids[i]!, d, judge)))),
    moreButton($, ui, folds, id, rows.length, DECISION_ROWS),
  ])
}

// Decisions on the desktop: By you and By Judge, each a card (or more, for a long list) with its Show all right under it; the
// section's Full details at the end.
function decisionsHtml($: EngineInterface, ui: Ui, d: NonNullable<Pane['decisions']>, folds: Folds, look: Look) {
  const { Button } = ui
  const total = d.n_you + d.n_judge
  const body: (JSX.Element | null)[] = []
  const group = (id: string, title: string, rows: PaneDecision[], n: number, judge: boolean) => {
    const shown = isOpen(folds, `more:${id}`, false) ? rows : rows.slice(0, DECISION_ROWS)
    const list = shown.map(x => decisionOf(x, judge))
    const cards = decisionCards(title, n, list, paneW(look))
    const alt = [title, String(n), ...(list.length === 0 ? ['No decisions yet'] : list.flatMap(x => [x.when, x.note ? null : x.q, x.a]))]
    cards.forEach((card, i) => body.push(pic(ui, look, card, i === 0 ? alt : [])))
    body.push(buttonRow(ui, [moreButton($, ui, folds, id, rows.length, DECISION_ROWS, look)]))
  }
  group('dec-you', 'By you', d.you, d.n_you, false)
  group('dec-judge', 'By Judge', d.judge, d.n_judge, true)
  const others = d.others_rows ?? []
  if (others.length > 0) {
    const n = d.others ? d.others.sessions + d.others.projects : others.length
    body.push(buttonRow(ui, [othersToggle($, ui, folds, 'decisions', n, look)]))
    if (isOpen(folds, 'others:decisions', false)) group('dec-others', 'Other sessions and projects', others, n, false)
  }
  if (total > 0) body.push(buttonRow(ui, [<Button key="detail:decisions" label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, 'decisions')} />]))
  return htmlSection(ui, look, { icon: 'scale', tone: 'teal', title: 'Decisions', summary: total > 0 ? `${total} · ${d.n_judge} by Judge` : null }, body)
}

function decisionsCard($: EngineInterface, ui: Ui, d: NonNullable<Pane['decisions']>, folds: Folds, look: Look) {
  const { Box } = ui
  if (hasSvg(ui, look)) return decisionsHtml($, ui, d, folds, look)
  const total = d.n_you + d.n_judge
  return card(
    $,
    ui,
    { id: 'decisions', title: 'Decisions', def: false, summary: total > 0 ? `${total} · ${d.n_judge} by Judge` : null, folds, icon: 'scale', look },
    <Box flexDirection="column" rowGap={1}>
      {decisionGroup($, ui, look, folds, 'dec-you', 'By you', d.you, d.n_you, false)}
      {rule(ui, look, 'row divider', true)}
      {decisionGroup($, ui, look, folds, 'dec-judge', 'By Judge', d.judge, d.n_judge, true)}
      {(d.others_rows ?? []).length > 0 && isOpen(folds, 'others:decisions', false) ? decisionGroup($, ui, look, folds, 'dec-others', 'Other sessions and projects', d.others_rows ?? [], d.others ? d.others.sessions + d.others.projects : (d.others_rows ?? []).length, false) : null}
      {(d.others_rows ?? []).length > 0 ? othersToggle($, ui, folds, 'decisions', d.others ? d.others.sessions + d.others.projects : (d.others_rows ?? []).length) : null}
    </Box>,
  )
}

// ---- the detail page

type Detail = { icon: IconName; tone: Tone; title: string; sub: string | null; subTone?: Tone | null; cards: Block[]; alt: (string | null | undefined)[] }

// What a Full details button opens: the page's own cards with nothing cut, and their whole text for the alt and for Copy.
function detailOf(id: string, p: Pane | null, g: Guide | null, look: Look, now: number): Detail | null {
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

// The detail page: ‹ <the page it returns to> (Home when opened from Home), Copy (a picture's text cannot be selected), the section's header strip and its cards.
async function detailPage($: EngineInterface, ui: Ui, p: Pane | null, g: Guide | null, look: Look, now: number) {
  const { Box, Button, Text } = ui
  const id = await getPaneDetail($)
  const d: Detail | null = !id ? null : id.startsWith('run:') ? await runningDetail($, id.slice(4), p, look) : id === 'tasks' ? await tasksDetail($, look, await getMainRunning($), await getWaitBusy($)) : id === 'close' ? await closeDetail($, p, look, now) : detailOf(id, p, g, look, now)
  const tab = await getPaneTab($)
  const back = <Button key="detail-back" label={glyph(look, '‹', NAV.find(n => n.id === tab)?.label ?? 'Back')} variant="secondary" onPress={() => setPaneView($, 'main')} />
  if (d === null) return <Box flexDirection="column" rowGap="sm"><Box flexDirection="row" alignItems="center">{back}</Box><Text dimColor>Nothing to show here any more.</Text></Box>
  const text = d.alt.filter(Boolean).join('\n')
  return (
    <Box flexDirection="column" rowGap="md">
      <Box flexDirection="row" alignItems="center" columnGap="sm">
        {back}
        <Button key="detail-copy" label={glyph(look, GLYPH.copy, 'Copy')} variant="secondary" onPress={press => copyText($, text, press.surface)} />
      </Box>
      {htmlSection(ui, look, { icon: d.icon, tone: d.tone, title: d.title, summary: d.sub, summaryTone: d.subTone ?? null }, d.cards.map((c, i) => pic(ui, look, c, i === 0 ? d.alt : [])))}
    </Box>
  )
}

// The close check's inputs, or null when `Close place` is not pane: the stored check, the task list (none when Tasks place = off: it
// would hold open steps the pane cannot show), the agents and commands that are not quiet, and whether the session worked yet.
async function closeArgs($: EngineInterface, p: Pane | null, now: number) {
  if (!p || (p.places.close ?? 'pane') !== 'pane') return null
  const plan = p.places.tasks !== 'off' ? await getPlan($) : null
  return { close: p.close ?? null, plan, busy: await getWaitBusy($), worked: p.spawns.totals.spawns > 0 || plan !== null || !!p.close, now }
}

// The close check's Full details page: every line whole, with Copy.
async function closeDetail($: EngineInterface, p: Pane | null, look: Look, now: number): Promise<Detail | null> {
  const a = await closeArgs($, p, now)
  const v = a ? closeView(a.close, a.plan, a.busy, true, now, true, true) : null
  if (!v) return null
  return { icon: 'check', tone: v.tone, title: 'Close check', sub: v.word, subTone: v.tone, cards: [closeCard({ paneW: paneW(look), word: v.word, tone: v.tone, notes: v.notes, rows: v.rows, more: null, whole: true })], alt: closeAlt(v) }
}

// ---- Home

// Nothing open: what the memo says next, or that all is clear.
function clearNote(g: Guide | null, v: GuideView | null): { title: string; text: string } {
  return g ? clearTitle(plain(v?.top?.text ?? g.line.replace(/^\s*🧭\s*/, ''))) : { title: 'All clear', text: 'Nothing from the guide yet' }
}

// The Home page of the desktop: the one thing to do next with its buttons, the numbers that matter from every section at a glance,
// what runs now, the spend card, where the work stands, and the latest decision and receipt. The nav bar's other pages hold the detail.
// Only the sections the pane holds feed it: one placed in the band or the chat is not summed up here (`p` and `g` come filtered).
function homeHtml($: EngineInterface, ui: Ui, p: { resume: Pane['resume']; spawns: PaneSpawns | null; decisions: Pane['decisions'] | null }, g: Guide | null, look: Look, hidden: boolean, running: JSX.Element | null, tasks: JSX.Element | null = null, version: JSX.Element | null = null, live: { now: string; next: string | null; step: string; nextStep: string | null } | null = null, busy = 0, cl: { close: PaneClose | null; plan: Plan | null; busy: number; worked: boolean; now: number } | null = null) {
  const { Button } = ui
  const v = g ? viewOf(g) : null
  const open = v ? v.items.filter(i => i.p !== '✅').length : 0
  const clear = !v || v.done || v.items.length === 0
  const top = !clear && v ? v.items[0] : undefined
  const topItem: CardItem | null = top ? { text: plain(top.text), word: priority(top.p).word, tone: toneOf(priority(top.p).tone) } : null
  const note = clear ? clearNote(g, v) : null
  // the numbers that matter now, one from each section where it says something
  const glance: Fact[] = []
  const gf = g && v ? guideFacts(g, v).facts : []
  const ctx = gf.find(f => f.label === 'Context')
  if (ctx) glance.push({ ...ctx, sub: g ? passedLine(g) : undefined })
  const r = p?.resume ?? null
  if (r && r.needs_open > 0) glance.push({ label: 'Needs you', value: String(r.needs_open), tone: 'amber' })
  const s = p?.spawns ?? null
  if (s && s.totals.open_fail > 0) glance.push({ label: 'Open FAIL', value: String(s.totals.open_fail), tone: 'red' })
  const task = gf.find(f => f.label === 'This task')
  if (task) glance.push(task)
  const cf = cl ? closeFact(cl.close) : null // a stored close check with a blocker: its count mid-session
  if (cf) glance.push(cf)
  // the "Ready to archive?" card: after a close check, or once the guide is clear (with a busy line while work still runs)
  // null when `Close place` is not pane; shown with or without the guide in the pane (Guide place = band keeps it here)
  const cv = cl ? closeView(cl.close, cl.plan, cl.busy, clear, cl.now, false, cl.worked) : null
  const spend = s && s.totals.spawns > 0 ? { ...spendOf(s.totals, false), spawns: s.totals.spawns } : null // the saving and the split by model: its own card under the glance
  // the newest decision of either group (the times sort as written)
  const d = p?.decisions ?? null
  const newest = d ? [d.you[0], d.judge[0]].filter((x): x is PaneDecision => !!x).sort((a, b) => (a.ts < b.ts ? 1 : -1))[0] : undefined
  const decision = newest ? decisionOf(newest, d?.judge[0] === newest) : null
  const last = r?.last[0]
  const rc = last ? receiptOf(last) : null
  const done = rc ? rc.details.map(x => /^done:\s*(.*)$/i.exec(x)?.[1]).find(Boolean) ?? rc.text : null
  // Now and Next are the memo's, as before; what the session knows live is added when the memo does not say it yet: the task list's step
  // in progress and the one after it, and how much runs in the background
  const memoNow = r?.now[0] ? plain(r.now[0]) : null
  // what comes next, in the guide's own order: the task list's step, the memo's Next, its Left line when it has no Next
  const none = (t: string | null | undefined) => !t || /^none\b/i.test(t)
  const memoLeft = r?.left[0] && !none(r.left[0]) ? plain(r.left[0]) : null
  const memoNext = r?.next[0] && !(none(r.next[0]) && memoLeft) ? plain(r.next[0]) : live ? null : memoLeft
  const says = (t: string | null, x: string | null) => !!t && !!x && t.includes(x)
  const nowT = [live && !says(memoNow, live.step) ? live.now : null, memoNow && !/^none\b/i.test(memoNow) ? memoNow : live ? null : memoNow, busy > 0 ? `${busy} ${busy === 1 ? 'agent or command' : 'agents and commands'} running` : null].filter(Boolean).join(' · ') || null
  const nextT = [live?.nextStep && !says(memoNext, live.nextStep) ? live.nextStep : null, memoNext && !(live && /^none\b/i.test(memoNext)) ? memoNext : null].filter(Boolean).join(' · ') || (live ? live.next : null)
  const b = homeBlocks({
    paneW: paneW(look),
    top: topItem,
    clear: note,
    glance,
    spend,
    now: nowT,
    next: nextT,
    decision,
    receipt: rc && done ? { time: rc.time ? fmtWhen(rc.time) : '', text: plain(done) } : null,
  })
  const all = g?.all && g.all.n >= 2 ? g.all : null
  const body: (JSX.Element | null)[] = !g ? [] : [
    hidden
      ? emptyPic(ui, look, 'Guide hidden until the list changes')
      : pic(ui, look, b.next, [...(topItem ? [`Next up, ${topItem.word} priority`, topItem.text] : []), ...(note ? [note.title, note.text] : [])]),
    hidden
      ? buttonRow(ui, [<Button key="show" label={glyph(look, GLYPH.show, 'Show')} variant="secondary" onPress={() => showGuide($)} />])
      : buttonRow(ui, [
          g && v && !v.done && all ? <Button key="check-all" label={glyph(look, GLYPH.all, `Check all (${all.n})`)} variant="primary" onPress={() => fillPrompt($, g, all.fill)} /> : null,
          g && v && !v.done ? <Button key="use" label={glyph(look, GLYPH.use, 'Use')} variant={all ? 'secondary' : 'primary'} onPress={() => fillPrompt($, g, v.prompt)} /> : null,
          // the card cuts a long text at four lines: its whole text is on the Guide's detail page
          b.more ? <Button key="detail:next" label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, 'guide')} /> : null,
        ]),
  ]
  if (b.glance) body.push(pic(ui, look, b.glance, ['At a glance', ...glance.flatMap(f => (f.label === 'Context' && f.sub ? [f.label, f.value, f.sub] : [f.label, f.value]))]))
  if (tasks) body.push(tasks) // where the work stands, step by step: under At a glance, above Running and the Agents spend
  if (running) body.push(running)
  if (b.spend && spend) body.push(pic(ui, look, b.spend, ['Agents', String(spend.spawns), ...spend.alt]))
  if (b.where) body.push(pic(ui, look, b.where, [nowT ? 'Now' : null, nowT, nextT ? 'Next' : null, nextT]))
  if (b.latest) body.push(pic(ui, look, b.latest, [decision ? 'Last decision' : null, decision?.when, decision && !decision.note ? decision.q : null, decision?.a, done ? 'Last receipt' : null, done ? plain(done) : null]))
  if (version) body.push(version) // a newer version waits (Update or Reload): near the end of Home, above the close card
  // Ready to archive? is the last card on Home (owner's pick, 2026-11-24): it matters at the end of a session, and the cards used all day stay on top
  const cc = closeHomeCard($, ui, look, cv, () => openDetail($, 'close'))
  if (cc) body.push(cc)
  if (body.length === 0) body.push(emptyPic(ui, look, 'Nothing to sum up yet'))
  return htmlSection(ui, look, { icon: 'house', tone: 'mint', title: 'Home', summary: g ? (open > 0 ? `${open} open` : 'guide clear') : null, summaryTone: g ? (open > 0 || (cv?.blockers ?? 0) > 0 ? 'amber' : 'green') : null }, body)
}

// ---- the pane

// The brand line under the last section: on the desktop a muted picture row (the mascot, the English and Arabic name); in the
// terminal the name alone, dim and centred.
function brandFoot(ui: Ui, look: Look, v: VersionView | null = null) {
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
const withWeek = (p: Pane | null, week: WeekShare | null): Pane | null =>
  p && p.cmd.week && week ? { ...p, spawns: { ...p.spawns, totals: { ...p.spawns.totals, week } } } : p

export async function renderPane($: EngineInterface, e: RenderEvent) {
  const ui = $.ui.resolve(e)
  const p = withWeek(await getPane($), liveWeek(await getWeek($), await $.clock.now()))
  const folds = await getFolds($)
  const look = lookOf(e)
  const view = await getPaneView($)
  if (view === 'overrides') return overridesPage($, ui, p, folds, look)
  if (view === 'detail' && hasSvg(ui, look)) return detailPage($, ui, p, await getGuide($), look, await $.clock.now())
  const g = await getGuide($)
  const guideHere = async (lk: Look) => {
    if (!(p?.places.guide === 'pane' && g !== null)) return null
    const hidden = hideKeyOf(g) === (await getHiddenKey($))
    const last = g.last_resolved ?? null
    const shownLast = last !== null && last.ts !== (await getDismissedTs($)) ? last : null
    return guideCard($, ui, g, hidden, shownLast, (await getRunning($)) === true, folds, lk)
  }
  if (hasSvg(ui, look)) {
    // the desktop: a nav bar and one page at a time (Home, then each section), so nothing needs a long scroll
    const now = await $.clock.now()
    const tabs = [
      'home',
      ...(p?.places.running !== 'off' ? ['running'] : []),
      ...(p?.places.guide === 'pane' && g !== null ? ['guide'] : []),
      ...(p?.places.resume === 'pane' ? ['resume'] : []),
      ...(p?.decisions ? ['decisions'] : []),
      ...(p?.places.spawns === 'pane' ? ['spawns'] : []),
      'overrides',
    ]
    const want = await getPaneTab($)
    const tab = tabs.includes(want) ? want : 'home'
    const lk: Look = now - (await getPaneNavTs($)) < 1500 ? { ...look, enter: { n: 0 } } : look // just moved here: the cards slide in
    const page =
      tab === 'running'
        ? await runningPage($, ui, p, lk)
        : tab === 'guide'
        ? await guideHere(lk)
        : tab === 'resume' && p
          ? resumeCard($, ui, p.resume, folds, lk, g, p.memo_health)
          : tab === 'decisions' && p?.decisions
            ? decisionsCard($, ui, p.decisions, folds, lk)
            : tab === 'spawns' && p
              ? spawnsCard($, ui, p.spawns, folds, lk, p.ts, now, p.checkup)
              : tab === 'overrides'
                ? await overridesCard($, ui, p, folds, lk)
                : homeHtml(
                    $,
                    ui,
                    { resume: p?.places.resume === 'pane' ? p.resume : null, spawns: p?.places.spawns === 'pane' ? p.spawns : null, decisions: p?.decisions ?? null },
                    p?.places.guide === 'pane' ? g : null,
                    lk,
                    g !== null && hideKeyOf(g) === (await getHiddenKey($)),
                    p?.places.running !== 'off' ? await runningHomeCard($, ui, p, lk) : null,
                    p?.places.tasks !== 'off' ? await tasksHomeCard($, ui, lk, await getMainRunning($), await getWaitBusy($)) : null,
                    await versionHomeCard($, ui, lk),
                    p?.places.tasks !== 'off' ? await planWhere($) : null,
                    await getWorkBusy($),
                    await closeArgs($, p, now),
                  )
    const { Box } = ui
    return (
      <Box flexDirection="column" rowGap="lg">
        {navBar($, ui, look, tab, tabs, await getWorkBusy($))}
        {page}
        {brandFoot(ui, look, await getVersionView($))}
      </Box>
    )
  }
  const cards: JSX.Element[] = []
  const gc = await guideHere(look)
  if (gc) cards.push(gc)
  if (p?.places.tasks !== 'off') {
    const tc = await tasksTerminal($, ui, folds, look, await getMainRunning($), await getWaitBusy($))
    if (tc) cards.push(tc)
  }
  {
    // the terminal has no Home: the close check folds in under the tasks, only while a check is stored
    const a = await closeArgs($, p, await $.clock.now())
    const v = a && a.close ? closeView(a.close, a.plan, a.busy, true, a.now) : null
    const body = closeTerminal($, ui, v)
    if (body && v) cards.push(card($, ui, { id: 'close', title: 'Close check', summary: v.word, folds, icon: 'check', look }, body))
  }
  if (p?.places.running !== 'off') {
    const rc = await runningTerminal($, ui, p, folds, look, e)
    if (rc) cards.push(rc)
  }
  if (p?.places.resume === 'pane') cards.push(resumeCard($, ui, p.resume, folds, look, g, p.memo_health))
  if (p?.decisions) cards.push(decisionsCard($, ui, p.decisions, folds, look))
  if (p?.places.spawns === 'pane') cards.push(spawnsCard($, ui, p.spawns, folds, look, p.ts, await $.clock.now(), p.checkup)) // the engine's clock: Today / Yesterday
  cards.push(await overridesCard($, ui, p, folds, look))
  cards.push(brandFoot(ui, look, await getVersionView($)))
  return sections(ui, look, cards)
}
