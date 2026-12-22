import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type {
  Guide,
  GuideItem,
  Pane,
  PaneCheckup,
  PaneClose,
  PaneDecision,
  PaneOverrideKey,
  PaneOverrides,
  PaneRow,
  PaneSpawns,
  Plan,
  Release,
  WeekShare,
  WeekTry,
  WorkCron,
  WorkTask,
} from '../types'
import { CLOSE_CMD, closeAlt, closeFact, closeFill, closeView, fixLabel } from './close'
import type { CloseView } from './close'
import {
  ASK_RESET,
  CUSTOM,
  CUSTOM_KEYS,
  CUSTOM_PICK,
  DEFAULT_PICK,
  GROUPS,
  GROUP_ICON,
  KEY_INFO,
  PLACEHOLDER,
  RAW,
  SCOPE,
  WHERE,
  WHERE_TO,
  askText,
  dirtyCount,
  emptied,
  firstLine as firstFilledLine,
  inTarget,
  invalidNote,
  isChanged,
  isSet,
  plansOf,
  rawBase,
  rawChanged,
  rawLines,
  resetNote,
  ruledGroups,
  scopeOf,
  shortPath,
  unreadable,
  valueOf,
  whereOf,
  written,
} from './editor'
import type { Draft, RawLine, Scope } from './editor'
import {
  WHOLE,
  chipSvg,
  closeCard,
  decisionCards,
  guideBlock,
  homeBlocks,
  othersBlock,
  overridesBlocks,
  receiptCard,
  resumeBlocks,
  runCard,
  runOutput,
  runRecent,
  runningHome,
  spawnsBlocks,
  subhead,
  tileSvg,
  toneOf,
  versionCard,
} from './html'
import type { Block, CardItem, Fact, IconName, Receipt } from './html'
import {
  DECISION_ROWS,
  HISTORY_ROWS,
  NO_MEMO,
  askOf,
  brandFoot,
  cellsOf,
  checkupPic,
  checkupText,
  clearNote,
  clearTitle,
  dayLabel,
  decisionOf,
  detailOf,
  dot,
  fmtStart,
  fmtUsd,
  fmtWhen,
  group,
  guideFacts,
  guideNumbers,
  headParts,
  healthFact,
  priority,
  receiptOf,
  row,
  rowMeta,
  rowStatus,
  sideLabel,
  spawnRowsOf,
  spawnsSummary,
  spendBlock,
  spendOf,
  withWeek,
} from './pane'
import type { Detail } from './pane'
import {
  ACTIVE,
  EMPTY,
  EMPTY_TEXT,
  HOME_ROWS,
  OUTPUT_LINES,
  QUIET_MS,
  RECENT_MAX,
  TICK_MS,
  canStop,
  clock,
  firstLine,
  fmtElapsed,
  fresh,
  grewOf,
  isQuiet,
  liveOf,
  loopMeta,
  loopModel,
  loopQuietSince,
  num,
  plainLines,
  quietSince,
  repliedOf,
  rowAlt,
  toolLabel,
  typeName,
  viewingOf,
  withLoop,
  withSizes,
  word,
} from './running'
import type { RunDetail, RunRow, Running, WorkNow } from './running'
import {
  ACCENT,
  BLANK,
  CONTINUE_PROMPT,
  GLYPH,
  GREY,
  LINK_ROOM,
  NAV,
  NAV_CELL,
  NAV_MIN,
  NAV_SPREAD,
  NAV_TILE,
  NoState,
  PANE_ID,
  PANE_TITLE,
  anyPane,
  buttonRow,
  caretOf,
  cleanClose,
  cleanGuide,
  cleanOverrides,
  cleanPane,
  clearLine,
  cutAt,
  emptyLine,
  emptyPic,
  glyph,
  hasSvg,
  heading,
  heavyRule,
  hideKeyOf,
  htmlSection,
  icon,
  idOf,
  isNum,
  isObj,
  isOpen,
  isStr,
  keyOf,
  kv,
  lookOf,
  modelName,
  paneW,
  passedLine,
  pic,
  plain,
  plural,
  rule,
  ruled,
  sections,
  shortHash,
  styled,
  uniqueIds,
  viewOf,
  withCompactSize,
} from './shared'
import type { Folds, GuideView, Look, RenderEvent, SvgUi, TextLook, Ui } from './shared'
import { PLAN_TOOLS, adoptMirror, applyPlan, nowIndex, planBlock, planState } from './tasks'
import { CHECK_MS, GUIDE_VERSION, cleanRelease, releasesOf, updatePrompt, versionView } from './version'
import type { VersionView } from './version'
import { EVERY_MS, liveWeek, minuteOf, weekOf } from './week'

// The abofles hooks (Python) compute the guide line after every spawn, receipt and prompt and keep it in the
// session's state file as `guide.line`, next to `pane`, the data of the Abo Fles pane. This mod only draws them: the
// band above the prompt, the pane, and a toast when a new red item appears. It never spawns, blocks or
// writes, and it never settles an item itself: Claude resolves, after a Re-check. The commands it runs: Undo,
// the argv the hook publishes as `guide.last_resolved`, the overrides editor's Save, and week.py (checkWeek, read only).
//
// Every function that takes or uses `$`, every state atom and every module-level `let` lives in this file: the plugin directory accepts `$`
// only as `$.noun.method(...)` or as a whole argument to a function declared at the top of the same file (tests/abofles/check_mod_dollar.py
// checks it). The other modules hold the pure parts (types, constants, cleaning, texts, drawing) and import nothing from here.

// ---- the state, the refresh, the guide's actions and buttons (helpers: shared.tsx)

const guide = atom({ plugin: 'abofles-guide', key: 'guide' } as const, null)
// What Hide compares: the ids of the shown items (+ the memo mark when the memo is due), see hideKeyOf.
const hiddenKey = atom({ plugin: 'abofles-guide', key: 'hiddenKey' } as const, null)

// The `ts` of the last_resolved row the person hid: that row stays down, a newer resolve (other ts) draws again.
const dismissedTs = atom({ plugin: 'abofles-guide', key: 'dismissedTs' } as const, null)
// Set while Undo runs its command (up to 30 s): the button is gone, a second press is ignored.
const running = atom({ plugin: 'abofles-guide', key: 'running' } as const, false)
// The ids of the red items already toasted: a toast fires only for a red id not in it (kept across reloads).
const toasted = atom({ plugin: 'abofles-guide', key: 'toasted' } as const, [] as string[])
// The size `session.compact` resolved with; null before a compact is done or when the engine recorded none.
const compactedTo = atom({ plugin: 'abofles-guide', key: 'compactedTo' } as const, null as number | null)

// The pane payload of the state file (null: older hooks, or none yet), see cleanPane.
const pane = atom({ plugin: 'abofles-guide', key: 'pane' } as const, null)
// true after the person or a command opened the pane, false after it was closed; null while undecided. Also kept in $.store.
const paneOpen = atom({ plugin: 'abofles-guide', key: 'paneOpen' } as const, null)
// true once this session tried the unasked open: it is tried once.
const paneAuto = atom({ plugin: 'abofles-guide', key: 'paneAuto' } as const, false)
// The overrides editor's unsaved values by override key ('' = back to the default), plus its own entries: '@scope' (project | user),
// '@raw' (the lines of the complex forms as typed) and '@custom:<key>' (the custom value input of Agents / Receipt is open).
const paneDraft = atom({ plugin: 'abofles-guide', key: 'paneDraft' } as const, {} as Record<string, string>)
// true while the editor's Save runs its command (up to 30 s): a second press is ignored.
const paneSaving = atom({ plugin: 'abofles-guide', key: 'paneSaving' } as const, false)
// Which page the pane shows: the cards, or the overrides editor ('overrides').
const paneView = atom({ plugin: 'abofles-guide', key: 'paneView' } as const, 'main' as 'main' | 'overrides' | 'detail')
// which card the detail page shows (see PluginState)
const paneDetail = atom({ plugin: 'abofles-guide', key: 'paneDetail' } as const, null as string | null)
// the desktop's page (the nav bar's tab), and when the person last moved (its cards slide in for a moment)
const paneTab = atom({ plugin: 'abofles-guide', key: 'paneTab' } as const, 'home')
const paneNavTs = atom({ plugin: 'abofles-guide', key: 'paneNavTs' } as const, 0)
// Open (true) or folded (false) by id: a card ('guide'), an editor group ('g:Agents'), a long list ('more:needs'). Kept in $.store too.
const paneFolds = atom({ plugin: 'abofles-guide', key: 'paneFolds' } as const, {} as Record<string, boolean>)

// The atoms are read here alone: the state library's scan wants the reference and its read in one file.
function getGuide($: EngineInterface) {
  return read($, guide)
}
function getHiddenKey($: EngineInterface) {
  return read($, hiddenKey)
}
function getDismissedTs($: EngineInterface) {
  return read($, dismissedTs)
}
function getRunning($: EngineInterface) {
  return read($, running)
}
function getPane($: EngineInterface) {
  return read($, pane)
}
function getPaneOpen($: EngineInterface) {
  return read($, paneOpen)
}
// The overrides editor's unsaved values: read, and change by a function of the current ones.
function getPaneDraft($: EngineInterface) {
  return read($, paneDraft)
}
function updatePaneDraft($: EngineInterface, fn: (cur: Record<string, string>) => Record<string, string>) {
  return update($, paneDraft, cur => fn(cur ?? {}))
}

function getPaneSaving($: EngineInterface) {
  return read($, paneSaving)
}

async function getPaneView($: EngineInterface): Promise<'main' | 'overrides' | 'detail'> {
  const v = await read($, paneView)
  return v === 'overrides' || v === 'detail' ? v : 'main'
}
function setPaneView($: EngineInterface, view: 'main' | 'overrides' | 'detail') {
  return update($, paneView, () => view)
}
async function getPaneDetail($: EngineInterface): Promise<string | null> {
  const v = await read($, paneDetail)
  return typeof v === 'string' ? v : null
}
async function getPaneTab($: EngineInterface): Promise<string> {
  const v = await read($, paneTab)
  return typeof v === 'string' && v ? v : 'home'
}
async function getPaneNavTs($: EngineInterface): Promise<number> {
  const v = await read($, paneNavTs)
  return typeof v === 'number' ? v : 0
}
// Moves the desktop pane to a page of its nav bar: the cards there slide in, and the page starts at its top.
async function goTab($: EngineInterface, tab: string) {
  const at = await $.clock.now()
  await update($, paneNavTs, () => at)
  await update($, paneTab, () => tab)
  await setPaneView($, 'main')
  try {
    await $.ui.scroll({ in: PANE_ID, to: 'start' })
  } catch {
    // a surface or a test without scrolling
  }
}

// Opens the detail page of one card (`id`: 'guide', 'resume', 'spawns', 'decisions', 'receipt:<n>'); its Back returns to the cards.
async function openDetail($: EngineInterface, id: string) {
  await update($, paneDetail, () => id)
  await setPaneView($, 'detail')
  try {
    await $.ui.scroll({ in: PANE_ID, to: 'start' }) // the button sat low in the pane: the page starts at its top
  } catch {
    // a surface or a test without scrolling: the page still opens
  }
}

async function getFolds($: EngineInterface): Promise<Folds> {
  return (await read($, paneFolds)) ?? {}
}

// Opens or folds one id, in the atom (the pane redraws) and in $.store (the next session finds it the same).
async function setFold($: EngineInterface, id: string, open: boolean) {
  let next: Folds = {}
  await update($, paneFolds, cur => (next = { ...(cur ?? {}), [id]: open }))
  try {
    await $.store.set('paneFolds', next)
  } catch {
    // no store: the session's atom is enough
  }
}

// What an earlier session kept (booleans by id), loaded into the atom at the session start.
async function loadFolds($: EngineInterface) {
  let stored: unknown
  try {
    stored = await $.store.get('paneFolds')
  } catch {
    stored = undefined
  }
  const folds: Folds = {}
  if (isObj(stored)) for (const [k, v] of Object.entries(stored)) if (typeof v === 'boolean') folds[k] = v
  await update($, paneFolds, () => folds)
}

// Takes the editor's "saving" flag; false when a Save already holds it. releaseSave gives it back.
async function claimSave($: EngineInterface): Promise<boolean> {
  let was = false
  await update($, paneSaving, cur => {
    was = cur === true
    return true
  })
  return !was
}
function releaseSave($: EngineInterface) {
  return update($, paneSaving, () => false)
}

// A card's title line.
type CardHead = { id: string; title: string; summary?: string | null; tone?: string; folds: Folds; def?: boolean; icon?: IconName; neutral?: boolean; look?: Look }

// A section in the look of the desktop app's own side panels (Context, Changes, Environment): flat, no box. The header row: a
// 16 px line icon in the section's accent (desktop only), the title, and the small grey caret (▾ open, ▸ folded) — the title and the
// caret are two plain Buttons that both fold the section (a desktop draws a Button's label alone, in one colour, so the caret is a
// Button of its own to be grey) — and at the right a short summary, a Text: grey, or in `tone` (a theme key) where it carries
// meaning. The body sits under the header only while the section is open. `id` names the fold (see isOpen). The pane draws a rule
// between sections.
function card($: EngineInterface, ui: Ui, c: CardHead, body: JSX.Element | (JSX.Element | null)[]) {
  const { Box, Button, Text } = ui
  const open = isOpen(c.folds, c.id, c.def ?? true)
  const toggle = () => setFold($, c.id, !open)
  const mark = c.icon && c.look ? icon(ui, c.look, c.icon, c.neutral ? GREY : ACCENT[c.icon] ?? GREY, 16, `${c.title} icon`) : null
  return (
    <Box flexDirection="column">
      <Box flexDirection="row" justifyContent="space-between" alignItems="center" columnGap={1} paddingY="md">
        <Box flexDirection="row" alignItems="center" columnGap={c.look?.svg === false ? 1 : 0} flexShrink={1}>
          {mark}
          <Button key={`fold:${c.id}`} label={c.title} plain onPress={toggle} />
          <Button key={`fold-caret:${c.id}`} label={caretOf(open)} plain dimColor onPress={toggle} />
        </Box>
        {c.summary ? c.tone ? <Text color={c.tone} tabular>{c.summary}</Text> : <Text dimColor tabular>{c.summary}</Text> : null}
      </Box>
      {open ? <Box flexDirection="column" rowGap={1} paddingBottom="md">{body}</Box> : null}
    </Box>
  )
}

// A description as the app's lists show one. It fits in `lines` rows of the card (`look.width` cells less `indent`, with 20% to
// spare): shown whole, wrapping. Longer: the text fills the row and a small grey "Read more" link — a Button of its own, never the
// text — sits at the row's right end; pressed, the full text with "Show less" there. One row is cut by the surface itself at the
// row's real width (truncate-end, the whole text given), so the text uses every bit of room the pane has at any width; more rows
// cannot be clipped by a surface, so their text is cut at a word with "…" to about that many rows. The text keeps its style (dim,
// caption, weight) and stays plain text. The state is the fold `more:<id>`, kept with the other folds; `id` must be stable per text.
function longText($: EngineInterface, ui: Ui, look: Look, folds: Folds, id: string, text: string, o: TextLook & { indent?: number; lines?: number } = {}) {
  const { Box, Button } = ui
  const chars = Array.from(text)
  const lines = Math.max(1, o.lines ?? 1)
  const avail = Math.max(16, look.width - (o.indent ?? 0))
  if (chars.length <= Math.ceil(avail * lines * 1.2)) return styled(ui, text, o) // at most ~20% over: a cut would save almost nothing
  const key = `more:${id}`
  const open = isOpen(folds, key, false)
  // cells are the surface's code-font advance; a proportional face fits about a tenth more per row
  const shown = open || lines === 1 ? text : cutAt(chars, Math.floor(avail * lines * 1.1) - LINK_ROOM)
  return (
    <Box flexDirection="row" alignItems="flex-end" columnGap={1}>
      <Box flexGrow={1} flexShrink={1} minWidth={0}>
        {styled(ui, shown, o, !open && lines === 1)}
      </Box>
      <Box flexShrink={0}>
        <Button key={key} label={open ? 'Show less' : 'Read more'} plain dimColor onPress={() => setFold($, key, !open)} />
      </Box>
    </Box>
  )
}

// The "Show all N" / "Show fewer" button of a list longer than `limit` (id `more:<id>`, folded by default), or null.
// Items of other sessions and projects stay out of the way until asked for: this button shows them, or hides them again (a view choice, nothing is saved).
function othersToggle($: EngineInterface, ui: Ui, folds: Folds, id: string, n: number, look?: Look) {
  const { Button } = ui
  const open = isOpen(folds, `others:${id}`, false)
  const label = open ? 'Hide others' : `Show others (${n})`
  if (look && hasSvg(ui, look)) return <Button key={`others:${id}`} label={glyph(look, open ? GLYPH.less : GLYPH.more, label)} variant="secondary" onPress={() => setFold($, `others:${id}`, !open)} />
  return <Button key={`others:${id}`} label={label} plain dimColor onPress={() => setFold($, `others:${id}`, !open)} />
}

// `have`: the rows the pane holds, when it holds fewer than `total` (the history keeps only the newest): the button names what it shows.
function moreButton($: EngineInterface, ui: Ui, folds: Folds, id: string, total: number, limit: number, look?: Look, have = total) {
  const { Button } = ui
  if (Math.min(total, have) <= limit) return null
  const all = isOpen(folds, `more:${id}`, false)
  const label = all ? 'Show fewer' : have < total ? `Show last ${have} of ${total}` : `Show all ${total}`
  if (look && hasSvg(ui, look)) return <Button key={`more:${id}`} label={glyph(look, all ? GLYPH.less : GLYPH.more, label)} variant="secondary" onPress={() => setFold($, `more:${id}`, !all)} />
  return <Button key={`more:${id}`} label={label} plain dimColor onPress={() => setFold($, `more:${id}`, !all)} />
}

function navBar($: EngineInterface, ui: Ui, look: Look, tab: string, tabs: string[], busy = 0) {
  const { Box, Button, Svg } = ui as SvgUi
  const shown = NAV.filter(n => tabs.includes(n.id))
  const size = Math.max(NAV_MIN, Math.min(NAV_TILE, Math.floor(paneW(look) / Math.max(1, shown.length))))
  const spread = shown.length >= NAV_SPREAD
  return (
    <Box key="navbar" flexDirection="row" flexWrap="nowrap" justifyContent={spread ? 'space-between' : 'center'} alignItems="center" {...(spread ? {} : { gap: 'xs' as const })}>
      {shown.map(n => (
        <Box key={`navitem:${n.id}`} position="relative" width={size / NAV_CELL} height={2} alignItems="center" justifyContent="center">
          <Svg source={tileSvg(n.icon, n.tone, size, n.id === tab, 2, n.id === 'running' && busy > 0)} alt={[n.label, n.id === 'running' && busy > 0 ? `${busy} running` : '', n.id === tab ? 'shown' : ''].filter(Boolean).join(', ')} width={size} />
          <Box position="absolute" top={0} left={0} right={0} bottom={0} alignItems="center" justifyContent="center">
            <Button key={`nav:${n.id}`} label={BLANK} plain dimColor={n.id !== tab} onPress={() => goTab($, n.id)} />
          </Box>
        </Box>
      ))}
    </Box>
  )
}

// The overrides the editor's script printed after a save: the pane's table follows at once, then the state file is read again (the script refreshed it).
async function applyOverrides($: EngineInterface, raw: unknown) {
  const ov = cleanOverrides(raw)
  if (ov) await update($, pane, cur => (cur ? { ...cur, overrides: ov } : cur))
  await refresh($) // the script also rewrote the state file: a changed place (Guide place = band) shows at once
  // the script may have skipped its state save (a busy lock): the table it printed is the newer one, so it stays drawn
  if (ov) await update($, pane, cur => (cur ? { ...cur, overrides: ov } : cur))
}

// Takes the "running" flag; false when an Undo already holds it (a second press does nothing).
async function claim($: EngineInterface): Promise<boolean> {
  let wasRunning = false
  await update($, running, cur => {
    wasRunning = cur === true
    return true
  })
  return !wasRunning
}

// Keeps the size of a compact and redraws. Never throws: it runs around the compact itself, which a failure here must not touch.
async function noteCompact($: EngineInterface, tokens: number | null) {
  try {
    await update($, compactedTo, () => tokens)
    if (tokens != null) await refresh($)
  } catch {
    // the pane keeps what it shows until the next refresh
  }
}

// What the abofles hooks keep for this session (~/.abofles/state/<session>.json). Throws when there is none.
let lastText = ''
let lastPath = ''
let lastParsed: unknown = null

// The home folder. The Windows desktop app runs the hooks and this mod with HOME unset or "", so a Windows USERPROFILE
// (C:\… or \\server\…) comes first, then HOME, then HOMEDRIVE+HOMEPATH. '' when there is none.
// A Git Bash HOME (/c/…) yields to HOMEDRIVE+HOMEPATH, as Python's ntpath.expanduser does.
// With HOME unset on macOS or Linux this reads nothing, while Python falls back to the passwd entry: accepted, a host always sets HOME there.
// Each name is a literal call: a `$.env.get` with a variable name stops the module loading.
async function homeDir($: EngineInterface): Promise<string> {
  const profile = (await $.env.get('USERPROFILE')) || ''
  if (/^([A-Za-z]:[\\/]|\\\\)/.test(profile)) return profile
  const home = (await $.env.get('HOME')) || ''
  const drive = (await $.env.get('HOMEDRIVE')) || ''
  const hpath = (await $.env.get('HOMEPATH')) || ''
  if (home && !/^\/[a-zA-Z]\//.test(home)) return home
  if (drive && hpath) return `${drive}${hpath}`
  if (home) return home
  return profile
}

async function sessionState($: EngineInterface): Promise<Record<string, unknown>> {
  const home = await homeDir($)
  const dir = (await $.env.get('ABOFLES_STATE_DIR')) || (home ? `${home}/.abofles/state` : '')
  if (!dir) throw new NoState('no home folder') // never read /.abofles/state
  let text: string
  const path = `${dir}/${await $.session.id()}.json`
  try {
    text = await $.fs.read(path)
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err)
    // only a file that is not there means no state; a read refused or cut short keeps the pane as drawn
    if (/ENOENT|no such file|not found|does not exist/i.test(msg)) throw new NoState(msg)
    throw err
  }
  // every tool call refreshes: the same text as last time is not parsed again (the state file is ~100 KB)
  const st: unknown = text === lastText && path === lastPath ? lastParsed : JSON.parse(text)
  if (!isObj(st)) throw new Error('no abofles state')
  lastText = text
  lastPath = path
  lastParsed = st
  return st as Record<string, unknown>
}

// Sends CONTINUE_PROMPT once the session is idle. Not when `Continue after compact = off`, when no abofles hook keeps this session, or when the
// person has started typing (their own prompt follows). Never throws: it runs around the compact itself.
async function continueAfterCompact($: EngineInterface) {
  try {
    const st = await sessionState($)
    if (st.compact_continue === false) return
    if ((await $.prompt.read()).text.trim()) return
    $.prompt.submit({ text: CONTINUE_PROMPT }).catch(() => {})
  } catch {
    // no abofles state, or the box could not be read: the session waits, as before
  }
}

// One read of the state file, tried twice: a write caught mid-way (an older hook wrote in place) reads as bad JSON once.
async function stateTwice($: EngineInterface): Promise<Record<string, unknown>> {
  try {
    return await sessionState($)
  } catch (err) {
    if (err instanceof NoState) throw err // no file: nothing to retry
    return await sessionState($)
  }
}

// Refreshes can overlap (a tool call and a Stop): each takes a number, and one whose read is older than a newer refresh's drops its
// result, so an older state never overwrites a newer pane, and a red toast fires once.
let refreshSeq = 0
let refreshDone = 0
async function refresh($: EngineInterface) {
  const mine = ++refreshSeq
  try {
    const st = (await stateTwice($)) as { guide?: unknown; pane?: unknown; close?: unknown }
    if (mine < refreshDone) return // a newer refresh already wrote what it read
    refreshDone = mine
    const nextPane = cleanPane(isObj(st) ? st.pane : null)
    // the close check lives at the state's top level (memo.py writes it there, not in the pane payload)
    if (nextPane && isObj(st) && st.close !== undefined) nextPane.close = cleanClose(st.close)
    // every tool call refreshes: a pane that reads the same as the one drawn is not written again, so nothing redraws for it
    if (JSON.stringify(await read($, pane)) !== JSON.stringify(nextPane)) await update($, pane, () => nextPane)
    const next = withCompactSize(cleanGuide(isObj(st) ? st.guide : null), await read($, compactedTo))
    if (!next) {
      if ((await read($, guide)) !== null) await update($, guide, () => null)
      return
    }
    if (JSON.stringify(await read($, guide)) !== JSON.stringify(next)) await update($, guide, () => next)
    // Toast when a red item appears that was not toasted before (an old state file without items: the line itself).
    const red = next.items.filter(i => i.p === '🔴').map(idOf)
    if (red.length === 0 && Array.from(keyOf(next.line))[0] === '🔴') red.push(`line:${next.line}`)
    const seen = await read($, toasted)
    if (red.some(r => !seen.includes(r))) {
      // code points, not UTF-16 units: an emoji is two units
      $.ui.toast(Array.from(next.line).slice(0, 160).join(''))
    }
    if (red.length !== seen.length || red.some((r, n) => r !== seen[n])) await update($, toasted, () => red)
  } catch (err) {
    // no state (abofles not installed, no hook ran, or the file is gone): draw nothing. A file that is there but does not read as JSON
    // twice keeps the pane already drawn: a write caught mid-way must not empty it, and the next refresh brings it up to date.
    if (!(err instanceof NoState) && ((await read($, pane)) !== null || (await read($, guide)) !== null)) return
    await update($, guide, () => null)
    await update($, pane, () => null)
  }
}

// ---- the pane's open state

// Keeps paneOpen in the atom (the band redraws on it) and in $.store (the next session honours it).
async function setPaneOpen($: EngineInterface, open: boolean) {
  await update($, paneOpen, () => open)
  try {
    await $.store.set('paneOpen', open)
  } catch {
    // no store: the session's atom is enough
  }
}

// What the store kept from an earlier session (true, false, or null: never decided), loaded into the atom.
async function loadPaneOpen($: EngineInterface): Promise<boolean | null> {
  let stored: unknown
  try {
    stored = await $.store.get('paneOpen')
  } catch {
    stored = undefined
  }
  const open = typeof stored === 'boolean' ? stored : null
  await update($, paneOpen, () => open)
  return open
}

// Opens the pane as asked (a command or a press): it is placed at any width.
async function openPane($: EngineInterface): Promise<{ isPlaced: boolean; reason?: string }> {
  let result: { isPlaced: boolean; reason?: string }
  try {
    result = await $.ui.open({ id: PANE_ID, title: PANE_TITLE })
  } catch (err) {
    result = { isPlaced: false, reason: err instanceof Error ? err.message : String(err) }
  }
  await setPaneOpen($, true)
  return result
}

// Closes the pane for good (the person's next session finds it closed too).
async function closePane($: EngineInterface) {
  try {
    await $.ui.close({ id: PANE_ID })
  } catch {
    // already gone
  }
  await setPaneOpen($, false)
}

// Is the pane open and drawn now?
async function paneIsPlaced($: EngineInterface): Promise<boolean> {
  try {
    return (await $.ui.panes()).some(p => p.id === PANE_ID && p.isPlaced)
  } catch {
    return false
  }
}

// The unasked open: once per session, when the state has a pane payload with a place on the pane and the person
// did not close it. Not placed (a narrow terminal): the band shows the opener.
async function autoOpen($: EngineInterface) {
  const p = await read($, pane)
  if (!anyPane(p) || (await read($, paneAuto)) === true) return
  await update($, paneAuto, () => true)
  if ((await loadPaneOpen($)) === false) return
  try {
    await $.ui.open({ id: PANE_ID, title: PANE_TITLE })
  } catch {
    // the band's opener stays
  }
}

// Show: the hidden guide comes back at once (the pane's "Show" button).
async function showGuide($: EngineInterface) {
  await update($, hiddenKey, () => null)
}

// Hide: the guide stays down until the shown items (or the memo mark) change.
async function hideGuide($: EngineInterface, g: Guide) {
  await update($, hiddenKey, () => hideKeyOf(g))
}

// Put text into the prompt box; keep a draft the person already typed. Hides the guide once it is in.
async function fillPrompt($: EngineInterface, g: Guide | null, text: string) {
  const draft = (await $.prompt.read()).text.trim()
  // a slash command only runs as the first thing in the box: added under a draft it would be sent as plain text
  if (draft && text.trimStart().startsWith('/')) {
    $.ui.toast(`Send or clear your draft first, then press again — ${text.trim().split(/\s/)[0]} must start the prompt`)
    return
  }
  const r = await $.prompt.fill({ text: draft ? `\n${text}` : text, mode: draft ? 'append' : 'replace' })
  if (r.isFilled) {
    if (g) await hideGuide($, g)
  }
  else $.ui.toast('Prompt box is not open — use Copy')
}

async function copyPrompt($: EngineInterface, text: string, surface: Parameters<EngineInterface['ui']['copy']>[0]['surface']) {
  const r = await $.ui.copy({ text, surface })
  $.ui.toast(r.isCopied ? 'Guide copied — paste it in the prompt box' : `Copy failed (${r.reason})`)
}

async function copyText($: EngineInterface, text: string, surface: Parameters<EngineInterface['ui']['copy']>[0]['surface']) {
  const r = await $.ui.copy({ text, surface })
  $.ui.toast(r.isCopied ? 'Copied' : `Copy failed (${r.reason})`)
}

// Undo: runs the argv the hook published as last_resolved (cwd = the project root), then reads the state again.
async function undoLast($: EngineInterface, g: Guide, last: NonNullable<Guide['last_resolved']>) {
  if (!(await claim($))) return
  try {
    const r = await $.process.run(last.unresolve, g.root ? { cwd: g.root } : undefined)
    if (r.exitCode === 0 || r.exitCode === 3) await update($, dismissedTs, () => last.ts) // a failed Undo keeps the row, so it can be retried
    const first = (r.exitCode === 0 ? r.stdout : r.stderr || r.stdout).split('\n').find(l => l.trim()) ?? ''
    if (r.exitCode === 0) $.ui.toast(first || 'Undone')
    else if (r.exitCode === 3) $.ui.toast('Already open') // nothing changed
    else $.ui.toast(`Undo failed — ${first || `exit ${r.exitCode}`}`)
    await refresh($)
  } catch (err) {
    $.ui.toast(`Undo failed — ${err instanceof Error ? err.message : String(err)}`)
  } finally {
    await update($, running, () => false)
  }
}

// The row "✓ resolved: …" with Undo (gone while an Undo runs) and Hide; the band and the pane's guide card both draw it.
function undoRow($: EngineInterface, ui: Ui, g: Guide, last: NonNullable<Guide['last_resolved']>, busy: boolean, inPane = false) {
  const { Box, Button, Text } = ui
  const look = inPane ? ({ variant: 'secondary' } as const) : {}
  return (
    <Box flexDirection="row" flexWrap="wrap" gap={1}>
      <Text>{`✓ resolved: ${inPane ? plain(last.text) : Array.from(last.text).slice(0, 90).join('')}`}</Text>
      {!busy ? <Button key="undo" label="Undo" {...look} onPress={() => undoLast($, g, last)} /> : null}
      {/* the pane keeps the row until the guide changes: no Hide there (the band's row can be put away) */}
      {inPane ? null : <Button key="undo-hide" label="Hide" onPress={() => update($, dismissedTs, () => last.ts)} />}
    </Box>
  )
}

// The band's guide buttons: Use, Re-check, Memo, Copy, Hide (the pane's Guide has its own row, guideActions).
function guideButtons($: EngineInterface, ui: Ui, g: Guide, v: GuideView, extra: unknown = null) {
  const { Box, Button } = ui
  const memoLook = v.done && v.memo ? ({ variant: 'primary' } as const) : {} // nothing else open: the memo is the next step
  return (
    <Box flexDirection="row" flexWrap="wrap" gap={1} marginTop={1}>
      {v.done ? null : <Button key="use" label="Use" onPress={() => fillPrompt($, g, v.prompt)} />}
      {v.recheck ? <Button key="recheck" label="Re-check" onPress={() => fillPrompt($, g, v.recheck as string)} /> : null}
      {v.memo ? <Button key="memo" label={v.memoAuto ? 'Compact' : 'Memo'} {...memoLook} onPress={() => fillPrompt($, g, v.memoAuto ? '/compact' : '/abofles:memo')} /> : null}
      {v.done ? null : <Button key="copy" label="Copy" onPress={press => copyPrompt($, v.prompt, press.surface)} />}
      <Button key="hide" label="Hide" onPress={() => hideGuide($, g)} />
      {extra as never}
    </Box>
  )
}

// /abofles:pane (the abofles plugin's own command file is the fallback when this mod is off) and its alias /abofles-pane:
// open the pane, or close it when it is up. The reply is one short line.
async function togglePane($: EngineInterface) {
  if (await paneIsPlaced($)) {
    await closePane($)
    return { text: 'Abo Fles pane closed.' }
  }
  const r = await openPane($)
  return { text: r.isPlaced ? 'Abo Fles pane opened.' : `Abo Fles pane is open but waits for room (${r.reason ?? 'no surface'}).` }
}

// ---- what runs now: the notes, the tick, the Running page (helpers: running.tsx)

const work = atom({ plugin: 'abofles-guide', key: 'work' } as const, EMPTY)
const workTick = atom({ plugin: 'abofles-guide', key: 'workTick' } as const, 0) // bumped while anything runs: the elapsed times move
const mainOn = atom({ plugin: 'abofles-guide', key: 'mainOn' } as const, false) // the main turn is on: written only at its start and end, so Home (which reads it) does not redraw on every tool call
const workBusy = atom({ plugin: 'abofles-guide', key: 'workBusy' } as const, 0) // agents + background commands: the nav bar's dot reads this alone, so it redraws only when the count changes
const workConfirm = atom({ plugin: 'abofles-guide', key: 'workConfirm' } as const, null as string | null) // the row whose Stop waits for its confirmation

async function activeAgents($: EngineInterface) {
  try {
    return (await $.agent.list()).filter(a => ACTIVE.has(a.status))
  } catch {
    return []
  }
}

// The count the nav bar's dot and the timer read. Written only when it changed: every reader redraws at a write.
async function syncBusy($: EngineInterface): Promise<number> {
  const n = (await activeAgents($)).length + (await read($, work)).tasks.length
  if ((await read($, workBusy)) !== n) await update($, workBusy, () => n)
  return n
}

// The main session's turn is on (its loop started and has not ended).
async function getMainRunning($: EngineInterface): Promise<boolean> {
  try {
    return (await read($, mainOn)) === true
  } catch {
    return false
  }
}

// Each tick: the size of every command's output file. A file that grew moves its `outAt`. Written only when one changed.
async function noteOutput($: EngineInterface) {
  const w = await read($, work)
  if (!w.tasks.some(t => t.out)) return
  const now = await $.clock.now()
  const sizes = new Map<string, number>()
  for (const t of w.tasks) {
    if (!t.out) continue
    try {
      sizes.set(t.id, (await $.fs.stat(t.out)).size)
    } catch {
      // gone or unreadable: its time stays
    }
  }
  if (!w.tasks.some(t => grewOf(t, sizes))) return
  await update($, work, cur => ({ ...cur, tasks: withSizes(cur.tasks, sizes, now) }))
}

// What the Tasks card waits on: the agents at work and the commands that are not quiet.
async function getWaitBusy($: EngineInterface): Promise<number> {
  try {
    const now = await $.clock.now()
    const w = await read($, work)
    // an agent quiet past QUIET_MS (hung, or polling forever) is not waited on, the same as a quiet command
    const agents = (await activeAgents($)).filter(a => {
      const l = w.agents[a.id]
      return !(a.status === 'running' && l && l.endedAt === undefined && now - loopQuietSince(l) >= QUIET_MS)
    })
    return agents.length + w.tasks.filter(t => !isQuiet(t, now)).length
  } catch {
    return 0
  }
}

async function getWorkBusy($: EngineInterface): Promise<number> {
  const n = await read($, workBusy)
  return isNum(n) ? n : 0
}

// ---- the notes, one per engine event

// A note must never disturb the work it watches: each catches its own failure, so the tool or the model call goes on and the page shows less.

async function noteTurnStart($: EngineInterface, agentId?: string) {
  try {
    const at = await $.clock.now()
    await update($, work, w => {
      if (!agentId) return { ...w, main: fresh(at) }
      const l = w.agents[agentId]
      if (!l) return { ...w, agents: { ...w.agents, [agentId]: fresh(at) } }
      if (l.endedAt === undefined) return w
      const { endedAt: _woke, ...rest } = l // a message woke it: it works again
      return { ...w, agents: { ...w.agents, [agentId]: rest } }
    })
    if (agentId) await syncBusy($)
    else if ((await read($, mainOn)) !== true) await update($, mainOn, () => true)
  } catch {
    // the page keeps what it has
  }
}

// An agent's turn ended: its reply is in. The engine may still list it as `waiting` on background work it owns (a CI wait it started),
// so its notes stay, marked, and its row says it replied; the next Stop or SubagentStop drops them once the list no longer names it.
async function noteTurnEnd($: EngineInterface, agentId?: string) {
  try {
    const at = await $.clock.now()
    await update($, work, w => {
      if (!agentId) return { ...w, main: null }
      const l = w.agents[agentId]
      return l ? { ...w, agents: { ...w.agents, [agentId]: { ...l, endedAt: at } } } : w
    })
    if (!agentId && (await read($, mainOn)) !== false) await update($, mainOn, () => false)
    await syncBusy($)
  } catch {
    // the page keeps what it has
  }
}

async function noteStep($: EngineInterface, e: { agentId?: string; model?: unknown; effort?: unknown }, r: { usage?: unknown } | null | undefined) {
  try {
    const at = await $.clock.now()
    const u = isObj(r?.usage) ? r.usage : null
    const tokens = u ? num(u.input_tokens) + num(u.output_tokens) + num(u.cache_read_input_tokens) + num(u.cache_creation_input_tokens) : 0
    await update($, work, w =>
      withLoop(w, e.agentId, at, l => ({ ...l, tokens: l.tokens + tokens, model: isStr(e.model) ? e.model : l.model, effort: isStr(e.effort) ? e.effort : l.effort })),
    )
  } catch {
    // the page keeps what it has
  }
}

async function noteTool($: EngineInterface, e: { tool: string; agentId?: string }) {
  try {
    const at = await $.clock.now()
    await update($, work, w => withLoop(w, e.agentId, at, l => {
      const s = toolLabel(e.tool, e as unknown as Record<string, unknown>)
      return { ...l, now: s, uses: l.uses + 1, recent: [...(l.recent ?? []), { at, s }].slice(-RECENT_MAX) }
    }))
  } catch {
    // the page keeps what it has
  }
}

// A command moved to the background shows at once, not only at the next Stop. A stopped task goes at once too.
async function noteToolDone($: EngineInterface, e: { tool: string; agentId?: string }, ran: unknown) {
  try {
    // an agent's tool returned: its quiet clock starts here, not at the tool's start
    if (e.agentId) {
      const done = await $.clock.now()
      await update($, work, w => {
        const l = w.agents[e.agentId as string]
        return l ? { ...w, agents: { ...w.agents, [e.agentId as string]: { ...l, doneAt: done } } } : w
      })
    }
    const a = e as unknown as Record<string, unknown>
    const out = isObj(ran) && isObj(ran.result) ? ran.result : null
    if (e.tool === 'TaskStop' && isObj(ran) && !ran.deny && !ran.isError) {
      const id = isStr(a.task_id) ? a.task_id : ''
      if (id) await dropTask($, id)
      return
    }
    if (!out || !['Bash', 'PowerShell', 'Monitor'].includes(e.tool)) return
    const id = [out.backgroundTaskId, out.taskId, out.task_id].find(isStr)
    if (!id) return
    const at = await $.clock.now()
    const command = isStr(a.command) ? a.command : ''
    const desc = plain(isStr(a.description) && a.description ? a.description : firstLine(command))
    // the output file, as the result names it: only a path ending in this task's own id
    // a structured result may name it in a field; else the text names it. No path: the row is never called quiet (no size to watch)
    const named = [out.outputFile, out.output_file, out.outputPath].find(isStr)
    const file = named ?? new RegExp(`([^\\s"'\\\\]+/${id.replace(/[^\w-]/g, '')}\\.output)`).exec(JSON.stringify(ran) ?? '')?.[1] ?? null
    const task: WorkTask = { id, kind: e.tool === 'Monitor' ? 'monitor' : 'shell', desc, detail: command ? plain(firstLine(command)) : null, startedAt: at, out: file, owner: e.agentId ?? null }
    await update($, work, w => (w.tasks.some(t => t.id === id) ? w : { ...w, tasks: [...w.tasks, task] }))
    await syncBusy($)
  } catch {
    // the page keeps what it has
  }
}

async function dropTask($: EngineInterface, id: string) {
  await update($, work, w => ({ ...w, tasks: w.tasks.filter(t => t.id !== id) }))
  await syncBusy($)
}

// Every Stop and SubagentStop names all the work still in flight: the one list that also sees what ended quietly. The agents are
// `$.agent.list()`'s to show, so a subagent's task is left out (its id is kept: Stop can stop it); a loop no list names (an engine fork)
// leaves its notes here. A command noted after this handler started is newer than the list: it stays.
async function noteBackground($: EngineInterface, e: { background_tasks?: unknown; session_crons?: unknown }) {
  try {
    const at = await $.clock.now()
    const live = new Set((await activeAgents($)).map(a => a.id))
    await update($, work, w => {
      const known = new Map(w.tasks.map(t => [t.id, t]))
      const tasks: WorkTask[] = !Array.isArray(e.background_tasks)
        ? w.tasks
        : e.background_tasks.flatMap(t => {
            if (!isObj(t) || !isStr(t.id) || t.type === 'subagent' || live.has(t.id)) return []
            const was = known.get(t.id)
            const detail = [t.command, t.name, t.tool].find(isStr)
            return [{ id: t.id, kind: isStr(t.type) ? t.type : 'task', desc: plain(isStr(t.description) ? t.description : ''), detail: detail ? plain(firstLine(detail)) : was?.detail ?? null, startedAt: was?.startedAt ?? at, out: was?.out ?? null, owner: was?.owner ?? null, ...(was?.size !== undefined ? { size: was.size } : {}), ...(was?.outAt !== undefined ? { outAt: was.outAt } : {}) }]
          })
      const listed = new Set(tasks.map(t => t.id))
      const newer = Array.isArray(e.background_tasks) ? w.tasks.filter(t => t.startedAt > at && !listed.has(t.id)) : []
      const crons: WorkCron[] = !Array.isArray(e.session_crons)
        ? w.crons
        : e.session_crons.flatMap(c => (isObj(c) && isStr(c.id) && isStr(c.schedule) ? [{ id: c.id, schedule: c.schedule, recurring: c.recurring === true, prompt: plain(isStr(c.prompt) ? c.prompt : '') }] : []))
      const bg = Array.isArray(e.background_tasks) ? e.background_tasks.flatMap(t => (isObj(t) && isStr(t.id) && t.type === 'subagent' ? [t.id] : [])) : (w as WorkNow).bg
      return { ...w, tasks: [...tasks, ...newer], crons, agents: Object.fromEntries(Object.entries(w.agents).filter(([id]) => live.has(id))), ...(bg ? { bg } : {}) }
    })
    await syncBusy($)
  } catch {
    // the page keeps what it has
  }
}

// A background task's notification reached the session, possibly inside a running turn: that task ended.
async function noteNotified($: EngineInterface, message: unknown) {
  try {
    const id = /<task-id>([^<]+)<\/task-id>/.exec(JSON.stringify(message) ?? '')?.[1]
    if (id) await dropTask($, id)
  } catch {
    // the page keeps what it has
  }
}

async function tick($: EngineInterface) {
  try {
    await noteOutput($).catch(() => {})
    const busy = await syncBusy($)
    // agents or commands at work: every tick moves their times. Only quiet ones (a server, a watcher): every 12th tick (60 s), their
    // minutes still move. Only the main turn: every 6th tick (30 s), enough for its own row
    tickN += 1
    const live = busy > 0 && (await getWaitBusy($)) > 0
    if (live || (busy > 0 && tickN % 12 === 0) || ((await read($, work)).main && tickN % 6 === 0)) await update($, workTick, n => n + 1)
  } catch {
    // the next tick tries again
  }
}

// The elapsed times move while something runs. It starts over at a reload (the module's variables do); the engine ends the old one.
let ticking = false
let tickN = 0
function startTick($: EngineInterface) {
  if (ticking) return
  ticking = true
  try {
    $.clock.every(TICK_MS, () => void tick($))
  } catch {
    ticking = false // a surface or a test without timers: the times move with the events
  }
}

async function runningOf($: EngineInterface, p: Pane | null): Promise<Running> {
  const w = await read($, work)
  await read($, workTick)
  const confirm = await read($, workConfirm)
  const now = await $.clock.now()
  const labels = Object.fromEntries((p?.spawns.totals.by_model ?? []).map(m => [m.model, m.label]))
  const since = (l: { startedAt: number } | undefined) => (l ? fmtElapsed(now - l.startedAt) : '')
  const sides = new Map<string, string>()
  const list = await activeAgents($)
  const rows = liveOf(list, p?.spawns.live ?? [])
  const bg = (w as WorkNow).bg
  const agents = list.map((a): RunRow => {
    const l = w.agents[a.id]
    const desc = plain(a.description)
    const live = rows.get(a.id)
    const side = live?.side || typeName(a.type)
    sides.set(a.id, side)
    const row: RunRow = { id: a.id, ...word(a.status), side, desc, cost: since(l), now: l?.now ?? '', meta: loopMeta(l, loopModel(l, labels, live)), stop: 'agent', open: true, stoppable: canStop(a, Array.isArray(bg) ? bg : [], live) }
    if (a.status === 'running' && l && l.endedAt === undefined && now - loopQuietSince(l) >= QUIET_MS) return { ...row, tone: 'grey', word: `quiet ${Math.floor((now - loopQuietSince(l)) / 60000)}m`, wordTone: 'grey' }
    // its reply is in and the engine holds it only on its own background work: not stuck, so it says so
    return a.status === 'waiting' && l?.endedAt !== undefined ? { ...row, ...repliedOf(w.tasks.filter(t => t.owner === a.id)) } : row
  })
  const tasks = w.tasks.map((t): RunRow => {
    const detail = t.detail && t.detail !== t.desc ? t.detail : ''
    const owner = t.owner ? sides.get(t.owner) : undefined
    if (isQuiet(t, now)) return { id: t.id, tone: 'grey', word: `quiet ${Math.floor((now - quietSince(t)) / 60000)}m`, wordTone: 'grey', side: typeName(t.kind), desc: t.desc, cost: since(t), now: detail, meta: owner ? `started by ${owner}` : '', stop: 'command', open: !!t.out }
    return { id: t.id, tone: 'blue', word: '', wordTone: null, side: typeName(t.kind), desc: t.desc, cost: since(t), now: detail, meta: owner ? `started by ${owner}` : '', stop: 'command', open: !!t.out }
  })
  const crons = w.crons.map((c): RunRow => ({ id: c.id, tone: 'grey', word: '', wordTone: null, side: 'Scheduled', desc: c.prompt, cost: '', now: '', meta: `${c.schedule} · ${c.recurring ? 'repeats' : 'once'}`, stop: null, open: false }))
  const main: RunRow | null = w.main ? { id: 'main', tone: 'blue', word: '', wordTone: null, side: 'Main session', desc: '', cost: since(w.main), now: w.main.now ?? '', meta: loopMeta(w.main, loopModel(w.main, labels)), stop: null, open: false } : null
  const alt = [main, ...agents, ...tasks, ...crons].flatMap(r => (r ? [r.side, r.desc, r.now, r.meta, r.word, r.cost].filter((x): x is string => !!x) : []))
  return { main, agents, tasks, crons, n: agents.length + tasks.length, confirm, alt }
}

// ---- the actions

// The terminal: the agent's transcript in the main view, as the app's own tasks list does. A desktop has no main view a plugin can switch: `Full details` opens a page instead.
async function openAgent($: EngineInterface, id: string) {
  try {
    const r = await $.ui.view({ agentId: id })
    if (r && 'deny' in r && r.deny) $.ui.toast(`Cannot open it here: ${plain(String(r.deny))}`)
  } catch (err) {
    $.ui.toast(`Cannot open it here: ${plain(err instanceof Error ? err.message : String(err))}`)
  }
}

async function backToMain($: EngineInterface) {
  try {
    await $.ui.view({})
  } catch {
    // the main conversation stays where it is
  }
}

async function askStop($: EngineInterface, id: string | null) {
  await update($, workConfirm, () => id)
}

async function stopTask($: EngineInterface, id: string) {
  await askStop($, null)
  try {
    const r = (await $.tool.call({ tool: 'TaskStop', task_id: id } as never)) as { deny?: string; isError?: boolean; text?: string }
    if (r.deny || r.isError) $.ui.toast(`Could not stop it: ${plain(r.deny ?? r.text ?? 'refused')}`)
    else await dropTask($, id)
  } catch (err) {
    $.ui.toast(`Could not stop it: ${plain(err instanceof Error ? err.message : String(err))}`)
  }
}

// Full details (the terminal: Open, for an agent) and Stop under a row. Stop cannot be undone, so its press asks first, in place.
function rowButtons($: EngineInterface, ui: Ui, look: Look, r: RunRow, confirm: string | null, viewing: string | null) {
  const { Button } = ui
  const stop = r.stop !== null && r.stoppable !== false
  if (!stop && !r.open) return null
  const desk = hasSvg(ui, look)
  if (confirm === r.id && stop) {
    return buttonRow(ui, [
      <Button key={`stop-yes:${r.id}`} label={r.stop === 'agent' ? 'Stop agent' : 'Stop command'} variant="primary" onPress={() => stopTask($, r.id)} />,
      <Button key={`stop-no:${r.id}`} label="Keep running" variant="secondary" onPress={() => askStop($, null)} />,
    ])
  }
  return buttonRow(ui, [
    r.open && desk ? <Button key={`open:${r.id}`} label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={() => openDetail($, `run:${r.id}`)} /> : null,
    r.open && !desk && r.stop === 'agent' && viewing !== r.id ? <Button key={`open:${r.id}`} label={glyph(look, GLYPH.open, 'Open')} variant="secondary" onPress={() => openAgent($, r.id)} /> : null,
    stop ? <Button key={`stop:${r.id}`} label={glyph(look, GLYPH.stop, 'Stop')} variant="secondary" onPress={() => askStop($, r.id)} /> : null,
  ])
}

// The desktop's Running page: the main turn, then each agent and command in a card of its own with its buttons, then what is scheduled.
async function runningPage($: EngineInterface, ui: Ui, p: Pane | null, look: Look) {
  const r = await runningOf($, p)
  const w = paneW(look)
  const rowPic = (x: RunRow) => pic(ui, look, runCard(x, w), rowAlt(x))
  const { Box } = ui
  // a row's buttons sit closer to their own card than to the next card
  const item = (x: RunRow) => <Box key={`run:${x.id}`} flexDirection="column" rowGap="xs">{rowPic(x)}{rowButtons($, ui, look, x, r.confirm, null)}</Box>
  const group = (title: string, rows: RunRow[]) => (rows.length === 0 ? [] : [pic(ui, look, subhead(title), [title, String(rows.length)]), ...rows.map(item)])
  const body = [
    r.main ? rowPic(r.main) : null,
    ...group('Agents', r.agents),
    ...group('Background', r.tasks),
    ...group('Scheduled', r.crons),
  ]
  if (!body.some(Boolean)) body.push(emptyPic(ui, look, EMPTY_TEXT))
  return htmlSection(ui, look, { icon: 'activity', tone: 'blue', title: 'Running', summary: r.n > 0 ? String(r.n) : null, summaryTone: r.n > 0 ? 'blue' : null }, body)
}

// A running command's last lines, or why there are none. A file past what one read may hold says so: the page still opens.
async function outputOf($: EngineInterface, file: string | null | undefined): Promise<{ lines: string[]; note: string | null }> {
  if (!file) return { lines: [], note: 'No output file for this one.' }
  try {
    const all = plainLines(await $.fs.read(file))
    return all.length === 0 ? { lines: [], note: 'No output yet.' } : { lines: all.slice(-OUTPUT_LINES), note: all.length > OUTPUT_LINES ? `last ${OUTPUT_LINES} of ${all.length}` : null }
  } catch {
    return { lines: [], note: `Too large or gone: ${file}` }
  }
}

// A row's Full details page on the desktop: the row with nothing cut, then what it did. Null once it ended.
async function runningDetail($: EngineInterface, id: string, p: Pane | null, look: Look): Promise<RunDetail | null> {
  const r = await runningOf($, p)
  const row = [...r.agents, ...r.tasks].find(x => x.id === id)
  if (!row) return null
  const w = await read($, work)
  const width = paneW(look)
  const cards: Block[] = [runCard(row, width, WHOLE)]
  const alt: (string | null | undefined)[] = rowAlt(row)
  if (row.stop === 'agent') {
    const recent = [...(w.agents[id]?.recent ?? [])].reverse().map(x => ({ when: clock(x.at), text: x.s }))
    if (recent.length) {
      cards.push(runRecent(recent, width))
      alt.push('Recent tools', ...recent.flatMap(x => [x.when, x.text]))
    }
  } else {
    const o = await outputOf($, w.tasks.find(t => t.id === id)?.out)
    cards.push(runOutput(o.lines, o.note, width))
    alt.push('Output', o.note, ...o.lines)
  }
  return { icon: 'activity', tone: 'blue', title: 'Running', sub: null, cards, alt }
}

// Home's card: the agents and commands that run now, the first few; the rest and the buttons are on the Running page. The main turn
// stays off it: it runs whenever the chat does, so the card would come and go with every reply. Nothing runs: no card.
async function runningHomeCard($: EngineInterface, ui: Ui, p: Pane | null, look: Look) {
  const { Button } = ui
  const r = await runningOf($, p)
  if (r.n === 0) return null
  const rows = [...r.agents, ...r.tasks]
  const shown = rows.slice(0, HOME_ROWS)
  const { Box } = ui
  return (
    <Box flexDirection="column" rowGap="sm">
      {pic(ui, look, runningHome(shown, r.n, paneW(look)), ['Running', String(r.n), ...shown.flatMap(rowAlt)])}
      {rows.length > HOME_ROWS ? buttonRow(ui, [<Button key="home-running" label={glyph(look, GLYPH.detail, `All running (${r.n})`)} variant="secondary" onPress={() => goTab($, 'running')} />]) : null}
    </Box>
  )
}

// The terminal has one long list of folding cards: this one only while an agent or a command runs.
async function runningTerminal($: EngineInterface, ui: Ui, p: Pane | null, folds: Folds, look: Look, e: RenderEvent) {
  const { Box, Text } = ui
  const r = await runningOf($, p)
  if (r.n === 0 && r.crons.length === 0) return null
  const viewing = viewingOf(e)
  const { Button } = ui
  const row = (x: RunRow) => (
    <Box key={`run:${x.id}`} flexDirection="column">
      <Box flexDirection="row" justifyContent="space-between" columnGap={1}>
        <Text>{[x.side, x.word].filter(Boolean).join(' · ')}</Text>
        {x.cost ? <Text dimColor tabular>{x.cost}</Text> : null}
      </Box>
      {x.desc ? <Text>{x.desc}</Text> : null}
      {x.now ? <Text dimColor>{x.now}</Text> : null}
      {x.meta ? <Text dimColor>{x.meta}</Text> : null}
      {rowButtons($, ui, look, x, r.confirm, viewing)}
    </Box>
  )
  const back = viewing ? buttonRow(ui, [<Button key="view-main" label="Back to main chat" variant="secondary" onPress={() => backToMain($)} />]) : null
  const head: CardHead = { id: 'running', title: 'Running', summary: r.n > 0 ? `${r.n} running` : null, folds, icon: 'activity', look }
  const body = <Box flexDirection="column" rowGap={1}>{back}{[...r.agents, ...r.tasks, ...r.crons].map(row)}</Box>
  return card($, ui, head, body)
}

// ---- the session's task list (helpers: tasks.tsx)

const plan = atom({ plugin: 'abofles-guide', key: 'plan' } as const, null as Plan | null)

// After a tool ran: a main-session call that changes the list (a subagent's own list is its own business). Never throws.
async function notePlan($: EngineInterface, e: { tool: string; agentId?: string }, ran: unknown, before?: Plan | null) {
  try {
    if (e.agentId) return
    if (isObj(ran) && (ran.deny || ran.isError)) return
    // the list as it stood when the call began: a PostToolUse refresh during the call may already have adopted the hook's copy, which
    // holds this very call, and applying the call to that copy would count it twice (an advance moving two steps)
    const cur = before !== undefined ? before : (await seedPlan($), await read($, plan))
    const at = await $.clock.now()
    const next = applyPlan(cur, e.tool, e as unknown as Record<string, unknown>, ran, at)
    if (next) await update($, plan, () => next)
  } catch {
    // the card keeps what it has
  }
}

// The list before a tool call, for notePlan. A list made before the mod loaded starts from the hook's copy.
async function planBefore($: EngineInterface): Promise<Plan | null> {
  try {
    await seedPlan($)
    return await read($, plan)
  } catch {
    return null
  }
}

async function getPlan($: EngineInterface): Promise<Plan | null> {
  await seedPlan($)
  const p = await read($, plan)
  return isObj(p) && Array.isArray(p.items) && p.items.length > 0 && !p.hidden ? p : null
}

// No list call seen by the mod yet (it loaded after the session made its list: a reload, an update, a restart): start from the hook's
// mirror, which it rebuilds from the transcript. Once the mod holds a list, its own notes keep it.
async function seedPlan($: EngineInterface) {
  try {
    const cur = await read($, plan)
    const pane = await getPane($)
    const from = pane?.plan
    if (!from || from.items.length === 0) return
    const copy = (): Plan => ({ items: from.items.map(x => ({ ...x })), ts: from.ts, closed: from.closed, ...(from.wrapped ? { wrapped: true } : {}) })
    // a finished list read back while no turn is on (a restart, or a copy that came after the turn's end): the turn that would have hidden it
    // is over, so `Tasks hide` counts here too. After a restart `next` has no earlier turn to compare with: an old finished list stays away
    const mode = pane?.tasks_hide ?? 'manual'
    const away = from.closed && (mode === 'auto' || (mode === 'next' && cur === null)) && !(await getMainRunning($))
    if (cur === null) {
      await update($, plan, c => c ?? { ...copy(), ...(away ? { hidden: true } : {}) })
      return
    }
    // the hook rebuilds its copy from the transcript: one 2 s or more newer that reads differently saw calls the mod missed
    if (adoptMirror(cur, from)) await update($, plan, c => (c && adoptMirror(c, from) ? { ...copy(), hidden: away || (c.hidden && from.closed) } : c))
  } catch {
    // no card yet
  }
}

// A finished list taken off Home: its Hide button, or `Tasks hide`. An unfinished list never hides; the next list shows again.
async function hidePlan($: EngineInterface) {
  try {
    await update($, plan, p => (p && p.closed ? { ...p, hidden: true } : p))
  } catch {
    // the card stays
  }
}

// `Tasks hide = auto`: the main turn that finished the list ended; `next`: the next main turn starts. Never throws.
async function notePlanTurn($: EngineInterface, phase: 'start' | 'end', agentId?: string) {
  try {
    if (agentId) return
    const mode = (await getPane($))?.tasks_hide ?? 'manual'
    if ((phase === 'end' && mode === 'auto') || (phase === 'start' && mode === 'next')) await hidePlan($)
  } catch {
    // the card stays
  }
}

// Home's Now and Next while a list is open: the step in progress and the one after it (the memo's Now says the same, written by the hook).
async function planWhere($: EngineInterface): Promise<{ now: string; next: string | null; step: string; nextStep: string | null } | null> {
  const p = await getPlan($)
  if (!p || p.closed) return null
  const i = nowIndex(p)
  const cur = i >= 0 ? i : p.items.findIndex(x => x.status === 'pending')
  if (cur < 0) return null
  const after = p.items.slice(cur + 1).find(x => x.status !== 'completed') ?? p.items.slice(0, cur).find(x => x.status !== 'completed')
  return { now: `Step ${cur + 1} of ${p.items.length} — ${p.items[cur]!.content}`, next: after ? after.content : 'The last step: then the receipt', step: p.items[cur]!.content, nextStep: after?.content ?? null }
}

// Home's Tasks card, with `All tasks (N)` when the card shows part of the list.
async function tasksHomeCard($: EngineInterface, ui: Ui, look: Look, running: boolean, busy: number) {
  const p = await getPlan($)
  if (!p) return null
  const { Box, Button } = ui
  const b = planBlock(p, running, busy, paneW(look), false)
  return (
    <Box flexDirection="column" rowGap="sm">
      {pic(ui, look, b.block, b.alt)}
      {buttonRow(ui, [
        b.cut ? <Button key="detail:tasks" label={glyph(look, GLYPH.detail, `All tasks (${p.items.length})`)} variant="secondary" onPress={() => openDetail($, 'tasks')} /> : null,
        p.closed ? <Button key="tasks:hide" label={glyph(look, '×', 'Hide')} variant="secondary" onPress={() => hidePlan($)} /> : null,
      ])}
    </Box>
  )
}

// The detail page: every step, nothing cut.
async function tasksDetail($: EngineInterface, look: Look, running: boolean, busy: number) {
  const p = await getPlan($)
  if (!p) return null
  const b = planBlock(p, running, busy, paneW(look), true)
  const s = planState(p, running, busy)
  return { icon: 'list' as const, tone: s.tone, title: 'Tasks', sub: `${s.done} / ${p.items.length}`, subTone: s.tone, cards: [b.block], alt: b.alt }
}

// The terminal: a folding card of plain rows.
async function tasksTerminal($: EngineInterface, ui: Ui, folds: Folds, look: Look, running: boolean, busy: number) {
  const p = await getPlan($)
  if (!p) return null
  const { Box, Button, Text } = ui
  const s = planState(p, running, busy)
  const mark = { completed: '✓', in_progress: '›', pending: '○' } as const
  const hide = p.closed ? buttonRow(ui, [<Button key="tasks:hide" label="Hide" variant="secondary" onPress={() => hidePlan($)} />]) : null
  const head: CardHead = { id: 'tasks', title: 'Tasks', summary: `${s.done}/${p.items.length} · ${s.word}`, folds, icon: 'list', look }
  const body = (
    <Box flexDirection="column">
      {p.items.map((x, i) => (
        <Text key={`task:${i}`} dimColor={x.status === 'completed'} bold={x.status === 'in_progress'}>{`${mark[x.status]} ${x.content}`}</Text>
      ))}
      {hide}
    </Box>
  )
  return card($, ui, head, body)
}

// ---- the versions: this session's, the installed ones, the newest release (helpers: version.tsx)

const release = atom({ plugin: 'abofles-guide', key: 'release' } as const, null as Release | null)

// The newest releases: the session's copy, else the one an earlier session kept; asked of GitHub again when older than 6 hours (or `force`).
// With `Update check = off` no request is made. Never throws.
export async function checkRelease($: EngineInterface, force = false) {
  try {
    // `Update check = off`: no request. Before the hook's state is read the setting is unknown, so no request either.
    const v = (await getPane($))?.version
    if (!v || v.check === 'off') return
    let cur = await read($, release)
    if (!cur) {
      cur = cleanRelease(await $.store.get('release').catch(() => undefined))
      if (cur) await update($, release, () => cur)
    }
    const now = await $.clock.now()
    if (!force && cur && now - cur.checkedAt < CHECK_MS) return
    const r = await $.http.fetch('https://api.github.com/repos/Sajadh92/abofles/releases?per_page=30', { headers: { Accept: 'application/vnd.github+json', 'User-Agent': 'abofles-guide' } })
    if (!r.ok) {
      // refused (403, rate limit) or not found: the attempt counts, so the next ask waits the same 6 hours
      const tried = { ...(cur ?? { abofles: null, guide: null }), checkedAt: now }
      await update($, release, () => tried)
      return
    }
    const next = releasesOf(JSON.parse(r.text), now)
    await update($, release, () => next)
    await $.store.set('release', next).catch(() => {})
  } catch {
    // offline: the card shows what it knows, and the attempt counts (no request on every turn while offline)
    try {
      const now = await $.clock.now()
      await update($, release, c => ({ ...(c ?? { abofles: null, guide: null }), checkedAt: now }))
    } catch {
      // nothing to stamp
    }
  }
}

async function getVersionView($: EngineInterface): Promise<VersionView | null> {
  return versionView(await getPane($), GUIDE_VERSION, await read($, release))
}

async function reloadNow($: EngineInterface) {
  try {
    await $.command.run({ command: 'reload-plugins', args: '' })
  } catch {
    // a typed draft is never replaced: the command only runs as the first thing in the box
    const draft = (await $.prompt.read().catch(() => ({ text: '' }))).text.trim()
    if (draft) {
      $.ui.toast('Send or clear your draft first, then type /reload-plugins')
      return
    }
    const r = await $.prompt.fill({ text: '/reload-plugins', mode: 'replace' }).catch(() => ({ isFilled: false }))
    if (!r.isFilled) $.ui.toast('Type /reload-plugins to load the new version')
  }
}

async function updateNow($: EngineInterface, market: string | null) {
  const text = updatePrompt(market)
  const draft = (await $.prompt.read().catch(() => ({ text: '' }))).text.trim()
  const r = await $.prompt.fill({ text: draft ? `\n${text}` : text, mode: draft ? 'append' : 'replace' }).catch(() => ({ isFilled: false }))
  if (!r.isFilled) $.ui.toast('Prompt box is not open')
}

// Home's card: only when there is something to do (Update or Reload); up to date is the footer's line alone.
async function versionHomeCard($: EngineInterface, ui: Ui, look: Look) {
  const v = await getVersionView($)
  if (!v || v.kind === 'ok') return null
  const { Box, Button, Link } = ui as Ui & { Link: (props: { href: string; label?: string }) => JSX.Element }
  const market = (await getPane($))?.version?.market ?? null
  const b: Block = versionCard({ word: v.word, tone: v.tone, title: v.title, sub: v.sub, paneW: paneW(look) })
  return (
    <Box flexDirection="column" rowGap="sm">
      {pic(ui, look, b, ['Version', v.word, v.title, v.sub])}
      {buttonRow(ui, [
        v.kind === 'update' ? <Button key="version:update" label={glyph(look, GLYPH.use, 'Update')} variant="primary" onPress={() => updateNow($, market)} /> : null,
        v.kind === 'reload' ? <Button key="version:reload" label={glyph(look, GLYPH.show, 'Reload now')} variant="primary" onPress={() => reloadNow($)} /> : null,
        v.url ? <Link key="version:notes" href={v.url} label="What's new" /> : null,
      ])}
    </Box>
  )
}

// ---- the week's spend (helpers: week.ts)

const week = atom({ plugin: 'abofles-guide', key: 'week' } as const, null as WeekShare | null)
const tried = atom({ plugin: 'abofles-guide', key: 'weekTry' } as const, null as WeekTry | null)
let busy = false

function getWeek($: EngineInterface) {
  return read($, week)
}

// Reads the weekly percent and the week's spend again. Nothing without a subscription, with `Weekly share = off` or with older hooks. Never throws.
async function checkWeek($: EngineInterface) {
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

// ---- the close check (helpers: close.tsx)

function closeHomeCard($: EngineInterface, ui: Ui, look: Look, v: CloseView | null, openDetails: (() => Promise<void>) | null = null) {
  if (!v) return null
  const { Box, Button } = ui
  return (
    <Box flexDirection="column" rowGap="sm">
      {pic(ui, look, closeCard({ paneW: paneW(look), word: v.word, tone: v.tone, notes: v.notes, rows: v.rows, more: v.more }), closeAlt(v))}
      {buttonRow(ui, [
        <Button key="close-run" label={glyph(look, GLYPH.recheck, 'Run close check')} variant={v.blockers > 0 ? 'secondary' : 'primary'} onPress={() => fillPrompt($, null, CLOSE_CMD)} />,
        ...v.fixes.map((l, n) => <Button key={`close-fix:${l.id}`} label={glyph(look, GLYPH.use, fixLabel(l, v.fixes))} variant={n === 0 && v.blockers > 0 ? 'primary' : 'secondary'} onPress={() => fillPrompt($, null, closeFill(l))} />),
        openDetails && (v.more || v.lines > 0) ? <Button key="detail:close" label={glyph(look, GLYPH.detail, 'Full details')} variant="secondary" onPress={openDetails} /> : null,
      ])}
    </Box>
  )
}

// The terminal has no Home: a folding card with the same words, while a check is stored.
function closeTerminal($: EngineInterface, ui: Ui, v: CloseView | null) {
  if (!v) return null
  const { Box, Button, Text } = ui
  return (
    <Box flexDirection="column" rowGap={1}>
      <Text>{`Ready to archive? ${v.word}`}</Text>
      {v.notes.map((n, i) => <Text key={`cn${i}`} dimColor>{n.text}</Text>)}
      {v.rows.map((r, i) => (
        <Box key={`cr${i}`} flexDirection="column">
          <Text>{`${r.word} · ${r.text}`}</Text>
          {r.sub ? <Text dimColor>{r.sub}</Text> : null}
        </Box>
      ))}
      {v.more ? <Text dimColor>{v.more.replace(' on Full details', `: run ${CLOSE_CMD}`)}</Text> : null}
      {buttonRow(ui, [
        <Button key="close-run" label="Run close check" variant="secondary" onPress={() => fillPrompt($, null, CLOSE_CMD)} />,
        ...v.fixes.map(l => <Button key={`close-fix:${l.id}`} label={fixLabel(l, v.fixes)} variant="secondary" onPress={() => fillPrompt($, null, closeFill(l))} />),
      ])}
    </Box>
  )
}

// ---- the overrides editor (helpers: editor.tsx)

// The toggle: this key's value goes to that file.
function setWhere($: EngineInterface, key: string, to: Scope) {
  return updatePaneDraft($, cur => ({ ...cur, [`${WHERE_TO}${key}`]: to }))
}

// Reset takes the key's value out, as the Select's default does. Undo takes the key's edits back.
function resetKey($: EngineInterface, key: string) {
  return updatePaneDraft($, cur => {
    const next: Draft = { ...cur, [key]: '' }
    delete next[`${CUSTOM}${key}`]
    delete next[`${WHERE_TO}${key}`]
    return next
  })
}
function undoKey($: EngineInterface, key: string) {
  return updatePaneDraft($, cur => {
    const next: Draft = { ...cur }
    delete next[key]
    delete next[`${CUSTOM}${key}`]
    delete next[`${WHERE_TO}${key}`]
    return next
  })
}

function askResetAll($: EngineInterface, asked: boolean) {
  return updatePaneDraft($, cur => {
    const next: Draft = { ...cur }
    if (asked) next[ASK_RESET] = '1'
    else delete next[ASK_RESET]
    return next
  })
}

// Reset all, confirmed: every overridden key goes back one level, shown as an edit until Save.
function resetAll($: EngineInterface, keys: PaneOverrideKey[]) {
  return updatePaneDraft($, cur => {
    const next: Draft = { ...cur }
    delete next[ASK_RESET]
    for (const k of keys) {
      next[k.key] = ''
      delete next[`${CUSTOM}${k.key}`]
      delete next[`${WHERE_TO}${k.key}`]
    }
    return next
  })
}

function setDraft($: EngineInterface, key: string, value: string, custom: boolean | null = null) {
  return updatePaneDraft($, cur => {
    const next: Draft = { ...cur, [key]: value }
    if (custom === true) next[`${CUSTOM}${key}`] = '1'
    if (custom === false) delete next[`${CUSTOM}${key}`]
    return next
  })
}

// Another scope is another file: the lines typed for the old one are dropped, so they are never written to the new one.
function setScope($: EngineInterface, scope: Scope) {
  return updatePaneDraft($, cur => {
    if (scopeOf(cur) === scope) return cur
    const next: Draft = { ...cur, [SCOPE]: scope }
    delete next[RAW]
    return next
  })
}

// ---- the buttons

async function save($: EngineInterface, p: Pane, ov: PaneOverrides, d: Draft, files: Record<Scope, string>) {
  const argv = p.cmd.overrides
  if (!argv) {
    $.ui.toast('Update the abofles plugin to save here')
    return
  }
  const scope = scopeOf(d)
  const plan = plansOf(ov, d)
  const bodies: { to: Scope; body: { set: Record<string, string>; raw?: string[] } }[] = []
  // All projects first: if the second write fails, a value moved up is in both files, and the project's copy still wins with the same value
  for (const to of ['user', 'project'] as const) {
    const body: { set: Record<string, string>; raw?: string[] } = { set: plan[to] }
    if (to === scope && rawChanged(ov, d, scope)) body.raw = rawLines(ov, d, scope)
    if (Object.keys(body.set).length > 0 || body.raw !== undefined) bodies.push({ to, body })
  }
  if (bodies.length === 0) {
    $.ui.toast('Nothing to save')
    return
  }
  if (!(await claimSave($))) return
  try {
    const saved: string[] = []
    for (const { to, body } of bodies) {
      const r = await $.process.run([...argv, 'set', '--scope', to], { ...(p.root ? { cwd: p.root } : {}), stdin: JSON.stringify(body) })
      if (r.exitCode !== 0) {
        if (saved.length > 0) await refresh($)
        $.ui.toast(firstFilledLine(r.stderr) || firstFilledLine(r.stdout) || `Save failed (exit ${r.exitCode})`) // the draft stays
        return
      }
      saved.push(files[to])
      let again: unknown = null
      try {
        again = JSON.parse(r.stdout)
      } catch {
        // the file is written; the state file has the table
      }
      if (again !== null) await applyOverrides($, again)
      else await refresh($)
    }
    // only what was saved leaves the draft: a value typed while the save ran (it can take seconds) stays to be saved next
    await updatePaneDraft($, cur => {
      const out: Draft = emptied(cur)
      for (const k of Object.keys(cur) as (keyof Draft)[]) if (k !== SCOPE && JSON.stringify(cur[k]) !== JSON.stringify(d[k])) (out as Record<string, unknown>)[k as string] = cur[k]
      return out
    })
    $.ui.toast(`Saved to ${saved.join(' and ')}`)
  } catch (err) {
    $.ui.toast(`Save failed — ${err instanceof Error ? err.message : String(err)}`)
  } finally {
    await releaseSave($)
  }
}

async function askClaude($: EngineInterface, ov: PaneOverrides, d: Draft, files: Record<Scope, string>) {
  if (dirtyCount(ov, d) === 0) {
    $.ui.toast('Nothing changed to ask for')
    return
  }
  const text = askText(files, ov, d)
  const have = (await $.prompt.read()).text.trim()
  const r = await $.prompt.fill({ text: have ? `\n${text}` : text, mode: have ? 'append' : 'replace' })
  if (!r.isFilled) $.ui.toast('Prompt box is not open')
}

// One key as a settings block, one thing per line: the name (with "· edited" while unsaved) and at its end the badge when a file sets it; what it does; the control; the
// custom value Input when open; then the key's own target and, at the end of that line, Reset. The name stands above the control, so
// the control itself carries no label.
function field($: EngineInterface, ui: Ui, look: Look, k: PaneOverrideKey, d: Draft) {
  const { Box, Button, Input, Select, Text } = ui
  const help = KEY_INFO[k.key]?.help ?? ''
  const edited = isChanged(k, d)
  const value = valueOf(k, d)
  const to = whereOf(k, d)
  const Svg = hasSvg(ui, look) ? (ui as SvgUi).Svg : null
  const chip = isSet(k) && Svg ? chipSvg('Set', 'blue') : null
  const resetting = isSet(k) && value === ''
  // the two targets: the chosen one marked ✓ and at full strength
  const target = (scope: Scope, label: string) => <Button key={`where:${k.key}:${scope}`} label={to === scope ? `✓ ${label}` : label} variant="secondary" dimColor={to !== scope} onPress={() => setWhere($, k.key, scope)} />
  const fallback = PLACEHOLDER[k.key] ?? (k.default ? `default ${k.default}` : 'none')
  const custom = CUSTOM_KEYS[k.key]
  const cur = written(k, d[k.key] ?? k.value)
  const known = k.options.find(o => o.toLowerCase() === cur.toLowerCase())
  const open = k.kind === 'select' && custom !== undefined && (d[`${CUSTOM}${k.key}`] !== undefined || (cur !== '' && known === undefined))
  let control: JSX.Element
  if (k.kind !== 'select') {
    // the app holds a one-line input at about 176 px and a plugin cannot widen it: the one long value gets a second line, so it shows whole
    control = <Input key={`in:${k.key}`} {...(k.key === 'Context marks' ? { rows: 2 } : {})} value={d[k.key] ?? k.value} placeholder={fallback} onInput={v => setDraft($, k.key, v)} onSubmit={v => setDraft($, k.key, v)} />
  } else {
    const pick = open ? CUSTOM_PICK : cur === '' ? DEFAULT_PICK : (known ?? cur)
    const options = [
      { value: DEFAULT_PICK, label: k.default ? `default (${k.default})` : 'default' },
      ...k.options.map(o => ({ value: o })),
      ...(custom ? [{ value: CUSTOM_PICK, label: 'custom value' }] : known === undefined && cur !== '' ? [{ value: cur }] : []),
    ]
    const onSelect = (v: string) => {
      if (v === CUSTOM_PICK) return setDraft($, k.key, cur !== '' && known === undefined ? cur : custom?.start ?? '', true)
      return setDraft($, k.key, v === DEFAULT_PICK ? '' : v, false)
    }
    control = <Select key={`sel:${k.key}`} options={options} value={pick} onSelect={onSelect} />
  }
  return (
    <Box key={`row:${k.key}`} flexDirection="column" rowGap="sm">
      <Box flexDirection="column" rowGap="xs">
        <Box key={`head:${k.key}`} flexDirection="row" justifyContent="space-between" alignItems="center" columnGap={1}>
          <Box flexDirection="row" flexWrap="wrap" alignItems="center" columnGap={1} flexShrink={1}>
            <Text>{k.key}</Text>
            {edited ? <Text color="warning">{'· edited'}</Text> : null}
          </Box>
          {chip && Svg ? <Svg key={`set:${k.key}`} source={chip.source} alt="Overridden" width={chip.width} /> : isSet(k) ? <Text color="suggestion">set</Text> : null}
        </Box>
        {help ? <Text size="caption" dimColor>{help}</Text> : null}
      </Box>
      {control}
      {open ? (
        <Box flexDirection="column" rowGap="xs">
          <Text size="caption" dimColor>{custom?.hint ?? ''}</Text>
          <Input key={`custom:${k.key}`} value={d[k.key] ?? k.value} placeholder={custom?.hint} onInput={v => setDraft($, k.key, v, true)} onSubmit={v => setDraft($, k.key, v, true)} />
        </Box>
      ) : null}
      {resetting ? <Text size="caption" color="warning">{resetNote(k)}</Text> : k.invalid && !edited ? <Text size="caption" color="warning">{invalidNote(k)}</Text> : null}
      {value !== '' || isSet(k) ? (
        <Box flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" gap="xs">
          <Box flexDirection="row" alignItems="center" gap="xs">
            {value !== '' ? target('project', 'This project') : null}
            {value !== '' ? target('user', 'All projects') : null}
          </Box>
          {isSet(k) ? <Button key={`reset:${k.key}`} label={resetting ? 'Undo reset' : 'Reset'} variant="secondary" onPress={() => (resetting ? undoKey($, k.key) : resetKey($, k.key))} /> : null}
        </Box>
      ) : null}
    </Box>
  )
}

// What the page and the short card both need: the draft, the file names, the counts.
async function editorState($: EngineInterface, p: Pane, ov: PaneOverrides) {
  const d = (await getPaneDraft($)) ?? {}
  const home = await homeDir($)
  const scope = scopeOf(d)
  const files = { project: shortPath(ov.files.project, p.root, home) || 'CLAUDE.md', user: shortPath(ov.files.user, p.root, home) || '~/.claude/CLAUDE.md' }
  return { d, scope, files, home, dirty: dirtyCount(ov, d) }
}

// The page's top row: ‹ Overrides (back to the cards) and the unsaved count.
function pageTop($: EngineInterface, ui: Ui, dirty: number) {
  const { Box, Button, Text } = ui
  return (
    <Box flexDirection="row" justifyContent="space-between" alignItems="center" columnGap={1}>
      <Button key="back" plain label="‹ Overrides" onPress={() => setPaneView($, 'main')} />
      {dirty > 0 ? <Text color="warning">{`${dirty} unsaved`}</Text> : null}
    </Box>
  )
}

// The page the pane turns into: the groups of keys, the other forms with their own target, and Save / Ask Claude / Reset all / Discard.
async function overridesPage($: EngineInterface, ui: Ui, p: Pane | null, folds: Folds, look: Look) {
  const { Box, Button, Input, Text } = ui
  const ov: PaneOverrides | null = p?.overrides ?? null
  if (p === null || ov === null) {
    return (
      <Box flexDirection="column" gap={1}>
        {pageTop($, ui, 0)}
        <Text dimColor>{unreadable}</Text>
      </Box>
    )
  }
  const { d, scope, files, home, dirty } = await editorState($, p, ov)
  const saving = (await getPaneSaving($)) === true
  const raw = rawLines(ov, d, scope)
  const others: RawLine[] = ov.raw.filter(r => !inTarget(ov, r, scope))
  // a line of the other scope: switch to edit it; one of this project's other file: Save does not write that file
  const where = (r: RawLine) => (r.source === scope && r.path ? `${shortPath(r.path, p.root, home)}; edit it in that file` : `${WHERE[r.source] ?? r.source}; switch above to edit it`)
  const groups = GROUPS.map(name => ({ name, keys: ov.keys.filter(k => (KEY_INFO[k.key]?.group ?? 'More') === name) })).filter(g => g.keys.length > 0)
  const rawEdited = rawChanged(ov, d, scope)
  const setKeys = ov.keys.filter(k => isSet(k) && valueOf(k, d) !== '')
  const inAll = setKeys.filter(k => k.source === 'user').length
  const asking = d[ASK_RESET] === '1' && setKeys.length > 0
  // both secondary, the chosen one marked ✓: Save stays the page's one primary
  const scopeButton = (value: Scope, label: string) => <Button key={`scope:${value}`} label={scope === value ? `✓ ${label}` : label} variant="secondary" onPress={() => setScope($, value)} />
  // folded while this file has none of these lines: they are the rare, free-form overrides
  const otherHead: CardHead = { id: 'g:Other', title: 'Other overrides', summary: rawEdited ? 'edited' : raw.length > 0 ? `${raw.length} line${raw.length === 1 ? '' : 's'}` : others.length > 0 ? `${others.length} in ${WHERE[others[0]!.source] ?? others[0]!.source}` : null, tone: rawEdited ? 'warning' : undefined, folds, icon: 'sliders', neutral: true, look, def: raw.length > 0 || rawEdited }
  const otherBody = (
    <Box flexDirection="column" rowGap={1}>
      <Box flexDirection="row" alignItems="center" flexWrap="wrap" columnGap={1}>
        {scopeButton('project', 'This project')}
        {scopeButton('user', 'All projects')}
      </Box>
      <Text size="caption" dimColor>{`${files[scope]} · one per line: topic tiers, cells, reviewers, workflows, close rules — e.g. Close: Tests = the test suite passes`}</Text>
      <Input key="raw" rows={Math.min(8, Math.max(2, raw.length + 1))} placeholder="Topic: Billing = T3" value={d[RAW] ?? rawBase(ov, scope).join('\n')} onInput={v => setDraft($, RAW, v)} onSubmit={v => setDraft($, RAW, v)} />
      {others.map(r => (
        <Text size="caption" dimColor>{`${r.line} — in ${where(r)}`}</Text>
      ))}
    </Box>
  )
  const otherCard = card($, ui, otherHead, otherBody)
  return (
    <Box flexDirection="column" gap={1}>
      {pageTop($, ui, dirty)}
      <Text size="caption" dimColor>A project value wins over an all-projects value.</Text>
      {ruledGroups(ui, look, [...groups.map(g => {
        const edited = g.keys.filter(k => isChanged(k, d)).length
        const set = g.keys.filter(k => WHERE[k.source]).length
        const head: CardHead = { id: `g:${g.name}`, title: g.name, summary: edited > 0 ? `${edited} edited` : set > 0 ? `${set} set` : 'default', tone: edited > 0 ? 'warning' : undefined, folds, icon: GROUP_ICON[g.name], neutral: true, look }
        const rows = <Box flexDirection="column" rowGap="md">{ruled(ui, look, g.keys.map(k => field($, ui, look, k, d)))}</Box>
        return card($, ui, head, rows)
      }), otherCard])}
      {heavyRule(ui, look, 'actions divider')}
      {asking ? (
        <Box flexDirection="column" rowGap="xs">
          <Text size="caption" color="warning">{`Resets ${plural(setKeys.length, 'setting')}${inAll > 0 ? `; ${inAll} of them for every project` : ''}. Save applies it.`}</Text>
          <Box flexDirection="row" flexWrap="wrap" gap="xs">
            <Button key="reset-all-yes" label={`Reset ${plural(setKeys.length, 'setting')}`} variant="secondary" onPress={() => resetAll($, setKeys)} />
            <Button key="reset-all-no" label="Keep" variant="secondary" onPress={() => askResetAll($, false)} />
          </Box>
        </Box>
      ) : null}
      <Box flexDirection="row" flexWrap="wrap" alignItems="center" gap="xs">
        {saving ? (
          <Button key="save" label="Saving…" variant="secondary" onPress={() => undefined} />
        ) : (
          <Button key="save" label={dirty > 0 ? `Save ${dirty} change${dirty === 1 ? '' : 's'}` : 'Save'} variant={dirty > 0 ? 'primary' : 'secondary'} onPress={() => save($, p, ov, d, files)} />
        )}
        {dirty > 0 ? <Button key="reset" label="Discard" variant="secondary" onPress={() => updatePaneDraft($, emptied)} /> : null}
        <Button key="ask" label="Ask Claude" variant="secondary" onPress={() => askClaude($, ov, d, files)} />
        {setKeys.length > 0 && !asking ? <Button key="reset-all" label="Reset all" variant="secondary" onPress={() => askResetAll($, true)} /> : null}
      </Box>
    </Box>
  )
}

// Opens the editor page; `group` (an editor group's fold id) is opened with it.
async function openEditor($: EngineInterface, group?: string) {
  if (group) await setFold($, group, true)
  await setPaneView($, 'overrides')
}

// The short card on the pane's main page: a table of the values a file sets, the other lines, and Edit.
async function overridesCard($: EngineInterface, ui: Ui, p: Pane | null, folds: Folds, look: Look) {
  const { Box, Button, Text } = ui
  const ov: PaneOverrides | null = p?.overrides ?? null
  const html = hasSvg(ui, look)
  if (p === null || ov === null) {
    if (html) return htmlSection(ui, look, { icon: 'sliders', tone: 'grey', title: 'Overrides' }, [emptyPic(ui, look, unreadable)])
    return card($, ui, { id: 'overrides', title: 'Overrides', def: false, folds, icon: 'sliders', look }, <Text dimColor>{unreadable}</Text>)
  }
  const { dirty } = await editorState($, p, ov)
  const set = ov.keys.filter(k => WHERE[k.source])
  if (html) {
    // the desktop: the keys set as one card (the key, its value and where it is set), Edit and the other lines as buttons under it
    const note = set.length > 0 ? 'Everything else uses the defaults.' : 'Everything uses the defaults.'
    const summary = dirty > 0 ? `${dirty} unsaved` : set.length > 0 ? `${set.length} set` : 'defaults'
    const other = ov.raw.length > 0 ? `${ov.raw.length} other line${ov.raw.length === 1 ? '' : 's'} · tiers, reviewers` : null
    const rowsOf = (source: Scope) => set.filter(k => k.source === source).map(k => ({ key: k.key, value: plain(k.value), help: KEY_INFO[k.key]?.help }))
    const groups = [{ title: 'This project', rows: rowsOf('project') }, { title: 'All projects', rows: rowsOf('user') }]
    const shown = groups.filter(g => g.rows.length > 0)
    const blocks = overridesBlocks(groups, note, paneW(look))
    // Edit on the title's row: the list can be long, and changing it is what this page is for
    const edit = <Button key="edit-overrides" label={glyph(look, GLYPH.edit, 'Edit')} variant="secondary" onPress={() => openEditor($)} />
    return htmlSection(ui, look, { icon: 'sliders', tone: 'grey', title: 'Overrides', summary, summaryTone: dirty > 0 ? 'amber' : set.length > 0 ? 'blue' : null, action: edit }, [
      other ? buttonRow(ui, [<Button key="edit-other" label={glyph(look, GLYPH.other, other)} variant="secondary" onPress={() => openEditor($, 'g:Other')} />]) : null,
      ...shown.map((g, i) => pic(ui, look, blocks.cards[i]!, [g.title, String(g.rows.length), ...g.rows.flatMap(k => [k.key, k.value, k.help])])),
      pic(ui, look, blocks.note, [note]),
    ])
  }
  const rows: JSX.Element[] = set.map(k => (
    <Box flexDirection="column">
      <Box flexDirection="row" columnGap={1}>
        <Box flexGrow={1} flexShrink={1}>
          <Text dimColor>{k.key}</Text>
        </Box>
        <Text>{plain(k.value)}</Text>
        <Box width={13} justifyContent="flex-end" flexShrink={0}>
          <Text size="caption" dimColor>{WHERE[k.source]}</Text>
        </Box>
      </Box>
      {KEY_INFO[k.key]?.help ? <Text size="caption" dimColor>{KEY_INFO[k.key]!.help}</Text> : null}
    </Box>
  ))
  const summary = dirty > 0 ? `${dirty} unsaved` : set.length > 0 ? `${set.length} set` : 'defaults'
  const head: CardHead = { id: 'overrides', title: 'Overrides', def: false, summary, tone: dirty > 0 ? 'warning' : set.length > 0 ? 'suggestion' : undefined, folds, icon: 'sliders', look }
  const body = (
    <Box flexDirection="column" rowGap={1}>
      {rows.length > 0 ? <Box flexDirection="column">{rows}</Box> : null}
      {ov.raw.length > 0 ? (
        <Button key="edit-other" plain dimColor label={`${ov.raw.length} other line${ov.raw.length === 1 ? '' : 's'} · tiers, reviewers ›`} onPress={() => openEditor($, 'g:Other')} />
      ) : null}
      <Box flexDirection="row" justifyContent="space-between" alignItems="center" columnGap={1}>
        <Text size="caption" dimColor>{set.length > 0 ? 'Everything else uses the defaults.' : 'Everything uses the defaults.'}</Text>
        <Button key="edit-overrides" label="Edit" plain dimColor onPress={() => openEditor($)} />
      </Box>
    </Box>
  )
  return card($, ui, head, body)
}

// ---- the pane's pages (helpers: pane.tsx)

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
    cards.forEach((html, i) => body.push(pic(ui, look, html, i === 0 ? alt : [])))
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
  const head: CardHead = { id: 'decisions', title: 'Decisions', def: false, summary: total > 0 ? `${total} · ${d.n_judge} by Judge` : null, folds, icon: 'scale', look }
  const body = (
    <Box flexDirection="column" rowGap={1}>
      {decisionGroup($, ui, look, folds, 'dec-you', 'By you', d.you, d.n_you, false)}
      {rule(ui, look, 'row divider', true)}
      {decisionGroup($, ui, look, folds, 'dec-judge', 'By Judge', d.judge, d.n_judge, true)}
      {(d.others_rows ?? []).length > 0 && isOpen(folds, 'others:decisions', false) ? decisionGroup($, ui, look, folds, 'dec-others', 'Other sessions and projects', d.others_rows ?? [], d.others ? d.others.sessions + d.others.projects : (d.others_rows ?? []).length, false) : null}
      {(d.others_rows ?? []).length > 0 ? othersToggle($, ui, folds, 'decisions', d.others ? d.others.sessions + d.others.projects : (d.others_rows ?? []).length) : null}
    </Box>
  )
  return card($, ui, head, body)
}

// The detail page: ‹ <the page it returns to> (Home when opened from Home), Copy (a picture's text cannot be selected), the section's header strip and its cards.
async function detailPage($: EngineInterface, ui: Ui, p: Pane | null, g: Guide | null, look: Look, now: number) {
  const { Box, Button, Text } = ui
  const id = await getPaneDetail($)
  const running = await getMainRunning($)
  const busy = await getWaitBusy($)
  const d: Detail | null = !id ? null : id.startsWith('run:') ? await runningDetail($, id.slice(4), p, look) : id === 'tasks' ? await tasksDetail($, look, running, busy) : id === 'close' ? await closeDetail($, p, look, now) : detailOf(id, p, g, look, now)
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
  const openClose = () => openDetail($, 'close')
  const cc = closeHomeCard($, ui, look, cv, openClose)
  if (cc) body.push(cc)
  if (body.length === 0) body.push(emptyPic(ui, look, 'Nothing to sum up yet'))
  return htmlSection(ui, look, { icon: 'house', tone: 'mint', title: 'Home', summary: g ? (open > 0 ? `${open} open` : 'guide clear') : null, summaryTone: g ? (open > 0 || (cv?.blockers ?? 0) > 0 ? 'amber' : 'green') : null }, body)
}

// Home on the desktop: what homeHtml draws, read here one value a line.
async function homePage($: EngineInterface, ui: Ui, p: Pane | null, g: Guide | null, look: Look, now: number) {
  const parts = { resume: p?.places.resume === 'pane' ? p.resume : null, spawns: p?.places.spawns === 'pane' ? p.spawns : null, decisions: p?.decisions ?? null }
  const hidden = g !== null && hideKeyOf(g) === (await getHiddenKey($))
  const running = p?.places.running !== 'off' ? await runningHomeCard($, ui, p, look) : null
  const showTasks = p?.places.tasks !== 'off'
  const mainRunning = await getMainRunning($)
  const waitBusy = await getWaitBusy($)
  const tasks = showTasks ? await tasksHomeCard($, ui, look, mainRunning, waitBusy) : null
  const version = await versionHomeCard($, ui, look)
  const where = showTasks ? await planWhere($) : null
  const busy = await getWorkBusy($)
  const close = await closeArgs($, p, now)
  return homeHtml($, ui, parts, p?.places.guide === 'pane' ? g : null, look, hidden, running, tasks, version, where, busy, close)
}

async function renderPane($: EngineInterface, e: RenderEvent) {
  const ui = $.ui.resolve(e)
  const p = withWeek(await getPane($), liveWeek(await getWeek($), await $.clock.now()))
  const folds = await getFolds($)
  const look = lookOf(e)
  const view = await getPaneView($)
  if (view === 'overrides') return overridesPage($, ui, p, folds, look)
  const g = await getGuide($)
  const now = await $.clock.now()
  if (view === 'detail' && hasSvg(ui, look)) return detailPage($, ui, p, g, look, now)
  const guideHere = async (lk: Look) => {
    if (!(p?.places.guide === 'pane' && g !== null)) return null
    const hidden = hideKeyOf(g) === (await getHiddenKey($))
    const last = g.last_resolved ?? null
    const shownLast = last !== null && last.ts !== (await getDismissedTs($)) ? last : null
    const running = (await getRunning($)) === true
    return guideCard($, ui, g, hidden, shownLast, running, folds, lk)
  }
  if (hasSvg(ui, look)) {
    // the desktop: a nav bar and one page at a time (Home, then each section), so nothing needs a long scroll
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
                : await homePage($, ui, p, g, lk, now)
    const { Box } = ui
    const busy = await getWorkBusy($)
    return (
      <Box flexDirection="column" rowGap="lg">
        {navBar($, ui, look, tab, tabs, busy)}
        {page}
        {brandFoot(ui, look, await getVersionView($))}
      </Box>
    )
  }
  const cards: JSX.Element[] = []
  const gc = await guideHere(look)
  if (gc) cards.push(gc)
  if (p?.places.tasks !== 'off') {
    const running = await getMainRunning($)
    const busy = await getWaitBusy($)
    const tc = await tasksTerminal($, ui, folds, look, running, busy)
    if (tc) cards.push(tc)
  }
  {
    // the terminal has no Home: the close check folds in under the tasks, only while a check is stored
    const a = await closeArgs($, p, now)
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
  if (p?.places.spawns === 'pane') cards.push(spawnsCard($, ui, p.spawns, folds, look, p.ts, now, p.checkup)) // the engine's clock: Today / Yesterday
  cards.push(await overridesCard($, ui, p, folds, look))
  cards.push(brandFoot(ui, look, await getVersionView($)))
  return sections(ui, look, cards)
}

// `text` cut at a word end to at most `n` characters (code points), with … when cut: the opener row stays one line.
function words(text: string, n: number): string {
  const cs = Array.from(plain(text))
  if (cs.length <= n) return cs.join('')
  const cut = cs.slice(0, n - 1).join('')
  const at = cut.lastIndexOf(' ')
  return `${at > n / 2 ? cut.slice(0, at) : cut}…`
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    $.ui.status(undefined) // an entry an earlier build of this mod pinned: the band is enough
    try {
      await $.command.register({ name: 'abofles-pane', description: 'Open or close the Abo Fles pane (guide, resume, agents, overrides)' })
    } catch {
      // the command file of the abofles plugin still answers /abofles:pane
    }
    await loadFolds($)
    await refresh($)
    await seedPlan($)
    await autoOpen($)
    startTick($)
    void checkRelease($) // the network call never holds the session's start
    void checkWeek($)
    return next(e)
  })

  // What runs now, for the Running page (running.tsx). Each note catches its own failure: the tool or the model call goes on whatever happens there.
  on('turn.start', async ($, e, next) => {
    startTick($) // after /reload-plugins no session.start runs again: the first turn restarts the tick (a second call does nothing)
    await noteTurnStart($, e.agentId)
    await notePlanTurn($, 'start', e.agentId)
    // the prompt hook may have marked the close check stale: the main turn's start shows it before its first tool
    if (!e.agentId) await refresh($).catch(() => {})
    return next(e)
  })

  on('turn.step', async function* ($, e, next) {
    const r = yield* next(e)
    await noteStep($, e, r)
    return r
  })

  on('tool.call', async ($, e, next) => {
    await noteTool($, e)
    const before = PLAN_TOOLS.has(e.tool) && !e.agentId ? await planBefore($) : undefined
    const ran = await next(e)
    await noteToolDone($, e, ran)
    await notePlan($, e, ran, before)
    return ran
  })

  on('session.append', async ($, e, next) => {
    if (e.origin.kind === 'task-notification') await noteNotified($, e.message)
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    await noteTurnEnd($, e.agentId)
    await notePlanTurn($, 'end', e.agentId)
    await refresh($)
    await seedPlan($)
    if (!e.agentId) void checkRelease($) // at most every 6 hours: a session left open sees a new release too
    if (!e.agentId) void checkWeek($) // the week's spend, after the reply: never holds the turn
    return result
  })

  on('classic.Stop', async ($, e, next) => {
    const result = await next(e)
    await noteBackground($, e)
    await refresh($)
    await seedPlan($)
    return result
  }).catch(($, e, next) => next(e)) // a failed refresh must not change the Stop result

  // The pane's live spawns: a subagent ended, or a tool (the Agent tool's spawn among them) ran.
  on('classic.SubagentStop', async ($, e, next) => {
    const result = await next(e)
    await noteBackground($, e)
    await refresh($)
    await seedPlan($)
    await autoOpen($)
    return result
  }).catch(($, e, next) => next(e))

  on('classic.PostToolUse', async ($, e, next) => {
    const result = await next(e)
    await refresh($)
    await seedPlan($)
    await autoOpen($)
    return result
  }).catch(($, e, next) => next(e))

  // A compact shrinks the context and rewrites the memo, and no turn ends with it: nothing else redraws the pane until the next reply.
  on('classic.PostCompact', async ($, e, next) => {
    const result = await next(e)
    await refresh($)
    await seedPlan($)
    return result
  }).catch(($, e, next) => next(e))

  // The size after a compact. The transcript gets it only after the hooks ran, so PostCompact cannot read it there.
  // After the person's own /compact one turn picks the work up (an automatic compact goes on with its turn by itself).
  // No `.catch` that calls next again: it would compact twice. noteCompact and continueAfterCompact never throw.
  on('session.compact', async ($, e, next) => {
    const main = !e.agentId && e.trigger !== 'precompute'
    if (main) await noteCompact($, null)
    const result = await next(e)
    if (main) await noteCompact($, result.skip === undefined ? result.tokensAfter ?? null : null)
    if (main && e.trigger === 'manual' && !result.skip) await continueAfterCompact($)
    return result
  })

  // The person's command, by the name the engine gives a plugin's command file (`<plugin>:<name>`) and by the alias this mod registers.
  on('command.run', { command: 'abofles:pane' }, $ => togglePane($)).catch(($, e, next) => next(e)) // a failure leaves the command file to answer
  on('command.run', { command: 'abofles-pane' }, $ => togglePane($))

  // The pane's id is 'abofles' (PANE_ID in shared.tsx), spelled out in the matchers so the scan reads them.
  // Closed by the person (the mark or the key): it stays closed in the next session too.
  on('ui.close', { id: 'abofles' }, async ($, e, next) => {
    const result = await next(e)
    if (e.origin.kind === 'person') await setPaneOpen($, false)
    return result
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'Pane', requestId: 'abofles' }, ($, e) => renderPane($, e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const g = await getGuide($)
    const p = await getPane($)
    const open = await getPaneOpen($) // a change redraws the band: the Pane button and the opener follow the pane
    // Where the pane has something to show but is not drawn (a narrow terminal, or closed): the band is its opener.
    const wants = anyPane(p)
    const placed = wants ? await paneIsPlaced($) : false
    const ui = $.ui.resolve(e)
    const { Box, Button, Text } = ui
    const openerRow = (g: Guide | null) => {
      const top = g?.items?.[0]
      const what = top ? `${top.p} ${words(top.text, 70)}` : g ? words(g.line.replace(/^\s*🧭\s*/, ''), 70) : ''
      const row = (
        <Box flexDirection="row" flexWrap="wrap" gap={1}>
          <Text>{what ? `Abo Fles · ${what}` : 'Abo Fles'}</Text>
          <Button key="pane" label="Open pane" variant="secondary" onPress={() => openPane($)} />
        </Box>
      )
      const passed = g ? passedLine(g) : undefined // a passed context mark: the pane that says it is not up
      const clear = g ? clearLine(g) : undefined // the clear hint: likewise
      return passed || clear ? <Box flexDirection="column">{row}{passed ? <Text dimColor>{passed}</Text> : null}{clear ? <Text dimColor>{clear}</Text> : null}</Box> : row
    }
    // The guide lives in the pane: the band stays empty while the pane is up, else one row that opens it.
    if (p !== null && p.places.guide === 'pane') return placed ? next(e) : openerRow(g)
    // Claude's last resolve (published by the hook until the Stop of the turn after it), unless the person hid that row.
    const busy = (await getRunning($)) === true
    const last = g?.last_resolved ?? null
    if (g !== null && last !== null && last.ts !== (await getDismissedTs($))) {
      return undoRow($, ui, g, last, busy)
    }
    // Hidden, or nothing open: the band is quiet, save for the opener of a pane that is not drawn (and was not closed by hand).
    const quiet = () => (wants && !placed && open !== false ? openerRow(g) : next(e))
    if (g === null || hideKeyOf(g) === (await getHiddenKey($))) return quiet()
    const v = viewOf(g)
    if (v.done && !v.memo && !passedLine(g)) return quiet()
    const paneButton = p !== null ? <Button key="pane" label="Open pane" variant="secondary" onPress={() => openPane($)} /> : null
    return (
      <Box flexDirection="column">
        {v.done ? null : <Text>{g.line.replace(/`/g, '')}</Text>}
        {clearLine(g) ? <Text dimColor>{clearLine(g)}</Text> : null}
        {v.meter ? <Text dimColor>{v.meter}</Text> : null}
        {guideButtons($, ui, g, v, paneButton)}
      </Box>
    )
  })
}
