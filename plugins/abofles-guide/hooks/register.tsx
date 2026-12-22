import type { EngineInterface, Register } from 'claude-code'

import type { Guide } from '../types'
import { renderPane } from './pane'
import { PLAN_TOOLS, notePlan, notePlanTurn, planBefore, seedPlan } from './tasks'
import { checkRelease } from './version'
import { checkWeek } from './week'
import { noteBackground, noteNotified, noteStep, noteTool, noteToolDone, noteTurnEnd, noteTurnStart, startTick } from './running'
import {
  anyPane,
  autoOpen,
  closePane,
  getDismissedTs,
  getGuide,
  getHiddenKey,
  getPane,
  getPaneOpen,
  getRunning,
  guideButtons,
  hideKeyOf,
  loadFolds,
  openPane,
  paneIsPlaced,
  passedLine,
  clearLine,
  plain,
  continueAfterCompact,
  noteCompact,
  refresh,
  setPaneOpen,
  undoRow,
  viewOf,
} from './shared'

// The abofles hooks (Python) compute the guide line after every spawn, receipt and prompt and keep it in the
// session's state file as `guide.line`, next to `pane`, the data of the Abo Fles pane. This mod only draws them: the
// band above the prompt, the pane (pane.tsx), and a toast when a new red item appears. It never spawns, blocks or
// writes, and it never settles an item itself: Claude resolves, after a Re-check. The commands it runs: Undo,
// the argv the hook publishes as `guide.last_resolved`, the overrides editor's Save, and week.py (week.ts, read only). The state, its cleaning and the guide's buttons: shared.tsx.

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
