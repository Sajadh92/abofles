// Cards drawn as HTML and CSS inside an SVG picture, on the surfaces that draw `Svg` (every one but the terminal).
//
// The desktop draws a plain `Svg` (no `isInteractive`) as an <img> of the markup: no scrub on that road, so a <foreignObject>
// holding XHTML lays out with real CSS (flex, grid, ellipsis, line clamps, color-mix). It also writes the app's own `color` on the
// root <svg> when the markup names none, so the HTML inherits the theme's text colour and every grey and tint below is mixed from
// `currentColor`: one markup reads right in light and dark. The root is laid out at the pane's width as the hooks know it (its
// cells × CELL_PX) with a viewBox of that size, and the pane gives the image a 4096 px width capped at the slot and no height: the
// picture is scaled, keeping its ratio, to the slot's real width, so nothing is clipped or left blank and the text is drawn at
// about its own size. (A `width="100%"` root has no natural size: Chrome lays it out at its default 300 px and stretches that.)
// The height is fixed ahead, from the rows each block declares (`h`) and an estimate of a text's wrapped lines (estLines) at that
// same width; every text is clamped to the lines it was given, so a short estimate ends in "…", never spills.
//
// Plain data in, markup and height out, with no engine import: a card can be drawn and checked outside the engine. pane.tsx gives
// each block to an `Svg` (svgOf) and keeps the actions as native Buttons under it.

import { MASCOT_PNG } from './mascot'

// The tones, by name: the dark-theme values. Text in a tone is mixed half and half with the theme's text colour, so it keeps >= 4.5:1
// on both themes (amber and green are the closest, 4.8:1 on white); a fill or a dot uses the tone as it is.
export const TONE = {
  red: '#e5675e',
  orange: '#e0763a',
  amber: '#e3a33b',
  green: '#63c174',
  blue: '#4a8cf0',
  violet: '#8b6cf0',
  teal: '#17a398',
  coral: '#d97757',
  mint: '#4fae8e',
  grey: '#8f8f8f',
} as const
export type Tone = keyof typeof TONE

// The theme keys and hex colours the cards are given, as tones.
const BY_COLOR: Record<string, Tone> = { error: 'red', warning: 'amber', success: 'green', suggestion: 'blue', claude: 'coral' }
export const toneOf = (color: string): Tone => BY_COLOR[color] ?? (Object.entries(TONE).find(([, hex]) => hex === color)?.[0] as Tone | undefined) ?? 'grey'

// The type scale, in px: every block's height is a sum of these, so the layout is known before the surface draws it.
export const LINE = 20 // body text: 14 px on a 20 px line, the size the pane's own text is drawn at
export const CAP = 16 // captions and labels: 11-12 px on a 16 px line
export const PAD = 12 // a section's padding, around and between its rows
export const GAP = 8 // between the rows of a list
// Every length below is on one 4 px scale (4, 8, 12, 16); inside a picture px is the unit (no reader font setting reaches it).

const FONT = '-apple-system,BlinkMacSystemFont,"SF Pro Text",system-ui,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif'
const mix = (c: string, pct: number) => `color-mix(in srgb,${c} ${pct}%,transparent)`
const tones = Object.entries(TONE)
  .map(([n, hex]) => `.t-${n}{--c:${hex}}`)
  .join('')

// The style sheet every card shares. No `<` or `&` in it (it sits in XML).
const CSS = [
  `.root{box-sizing:border-box;width:100%;height:100%;padding:1px;font:14px/${LINE}px ${FONT};-webkit-font-smoothing:antialiased;color:inherit;overflow:hidden}`,
  // no app colour written on the root (a surface without one): the theme's text colour by the media query
  'svg:not([color]) .root{color:#1f1e1d}@media (prefers-color-scheme:dark){svg:not([color]) .root{color:#ececec}}',
  '.root *{box-sizing:border-box;margin:0;padding:0;min-width:0}',
  // a card fills its picture: when a line was estimated too many, the room stays inside the card, so the gap between cards is always the same
  '.root>.card{min-height:100%}',
  `.card{border:1px solid ${mix('currentColor', 14)};border-radius:10px;background:${mix('currentColor', 3)};overflow:hidden}`,
  `.sec{padding:${PAD}px}.sec+.sec{border-top:1px solid ${mix('currentColor', 10)}}`,
  `.col{display:flex;flex-direction:column;gap:${GAP}px}`,
  `.row{display:flex;align-items:center;gap:8px;height:${LINE}px}`,
  '.grow{flex:1 1 auto}.fix{flex:none}',
  '.row .grow{text-align:start}', // a line keeps the column's leading edge (dir=auto still orders an Arabic line's words)
  '.one{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
  `.clamp{display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}`,
  '.whole{overflow-wrap:anywhere}',
  '.dim{opacity:.7}.faint{opacity:.62}', // 6:1 and 4.6:1 on white; more in dark
  `.cap{font-size:11px;line-height:${CAP}px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;opacity:.66;white-space:nowrap}`,
  `.small{font-size:12px;line-height:${CAP}px}`,
  '.num{font-variant-numeric:tabular-nums;white-space:nowrap}',
  '.b{font-weight:600}',
  // a tinted pill: a priority, a status, a count
  `.pill{flex:none;display:inline-flex;align-items:center;height:20px;padding:0 8px;border-radius:10px;font-size:11px;font-weight:650;letter-spacing:.04em;text-transform:uppercase;background:${mix('var(--c)', 17)};color:color-mix(in srgb,var(--c) 50%,currentColor)}`,
  '.dot{flex:none;width:8px;height:8px;border-radius:50%;background:var(--c)}',
  '.ink{color:color-mix(in srgb,var(--c) 50%,currentColor)}',
  // a round badge with a glyph in it (✓, !, …)
  `.badge{flex:none;display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;font-size:12px;font-weight:700;background:${mix('var(--c)', 18)};color:color-mix(in srgb,var(--c) 50%,currentColor)}`,
  // facts held between two edges: the label at the leading edge, muted; the value at the trailing edge
  `.fact{display:flex;align-items:center;justify-content:space-between;gap:12px;height:${LINE}px}`,
  '.fact .k{flex:0 1 auto;opacity:.7}',
  '.fact .v{flex:0 1 auto;text-align:end;font-variant-numeric:tabular-nums}',
  // a row is one line at any width: its parts never wrap, the ones that may shrink end in "…"
  '.row>*,.fact>*{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.row>.fix,.row>.dot,.row>.pill,.row>.nb,.row>.badge,.row>.sw{overflow:visible}',
  `.track{height:4px;border-radius:2px;background:${mix('currentColor', 12)};overflow:hidden}`,
  '.tuck{margin-top:-4px}', // a meter or a note sits 4 px under its fact, not a whole row gap
  '.fill{height:100%;border-radius:2px;background:var(--c)}',
  // a section's header strip: the icon on a tinted tile, the title, the summary at the right; its text on the card content's inset
  `.head{display:flex;align-items:center;gap:8px;height:24px;padding-inline:${PAD + 1}px}`,
  `.htile{flex:none;display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:7px;background:${mix('var(--c)', 16)};color:color-mix(in srgb,var(--c) 50%,currentColor)}`,
  '.htile svg{display:block}',
  `.head.sub{height:${CAP}px}`, // a small heading above a group of cards (subhead)
  '.title{flex:0 1 auto;font-size:15px;line-height:20px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
  // a row whose lead (a dot, a number, a bullet, an arrow) sits on the first line of a text that may wrap
  '.lead{display:flex;align-items:flex-start;gap:8px}',
  `.nb{flex:none;display:inline-flex;align-items:center;justify-content:center;min-width:20px;height:20px;padding:0 6px;border-radius:10px;font-size:12px;font-weight:650;font-variant-numeric:tabular-nums;background:${mix('var(--c)', 17)};color:color-mix(in srgb,var(--c) 50%,currentColor)}`,
  '.bul{flex:none;width:6px;height:6px;margin:7px 0;border-radius:50%;background:currentColor;opacity:.45}',
  '.arrow{flex:none;width:12px;opacity:.5}.arrow:dir(rtl){transform:scaleX(-1)}',
  `.hair{height:1px;background:${mix('currentColor', 9)}}`,
  '.big{font-size:16px;line-height:20px;font-weight:650;white-space:nowrap}',
  `.bar{display:flex;gap:2px;height:6px}.bar i{display:block;flex:none;height:6px;border-radius:3px;background:var(--c)}.bar .rest{flex:1 1 auto;background:${mix('currentColor', 12)}}`,
  '.sw{flex:none;width:8px;height:8px;border-radius:2px;background:var(--c)}',
  '.mt{font-size:12px;line-height:16px;height:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mt .q{opacity:.7}',
  '.word{font-weight:650;letter-spacing:.03em}',
  // a receipt detail's kind (check, open, next, flow) as a small word in its tone, in a column of its own
  '.lbl.word{width:auto}.lbl{flex:none;width:44px;font-size:10px;line-height:16px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:color-mix(in srgb,var(--c) 50%,currentColor)}',
  '.mt2{display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;font-size:12px;line-height:16px}.mt2 .q{opacity:.7}',
  '.pad{padding-inline-start:16px}',
  // the Tasks bar: one segment per step, 3 px apart
  `.segs{display:flex;gap:3px;height:4px}.segs i{display:block;flex:1 1 0;height:4px;border-radius:2px;background:var(--c)}.segs i.rest{background:${mix('currentColor', 12)}}`,
  // a task step not started yet: a dashed ring the size of a badge
  `.ring{flex:none;width:20px;height:20px;border-radius:50%;border:1.5px dashed ${mix('currentColor', 45)}}`,
  '.c0{flex:none;width:52px;text-align:end}.c1{flex:none;width:56px;text-align:end}.c2{flex:none;width:68px;text-align:end}.c3{flex:none;width:48px;text-align:end}.c4{flex:none;width:66px;text-align:end}',
  `.row.thead{height:${CAP}px}.sw0{flex:none;width:8px}`, // a table's column titles: the empty swatch keeps Model on the labels' edge
  // a page's cards slide in when the person moves to it (a short ease-out, one after another); none for reduced motion
  '.enter{animation:enter .26s cubic-bezier(.2,.8,.2,1) both}@keyframes enter{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}',
  '@media (prefers-reduced-motion:reduce){.enter{animation:none}}',
  // the brand line at the foot of a page: no card, no rule (space sets it apart), muted text, the mascot in full colour
  `.foot{display:flex;align-items:center;justify-content:center;gap:6px;height:${LINE + 8}px;font-size:12px;line-height:${CAP}px;white-space:nowrap}`,
  '.foot img{flex:none;display:block;width:24px;height:24px}.foot .nm{opacity:.62}.foot .ar{font-size:13px}.foot .sep{opacity:.4}', // Arabic reads smaller at the same px
  tones,
].join('')

// Text for XML: the five marks escaped; control bytes, lone surrogates and U+FFFE/FFFF dropped (any one of them breaks the picture's XML).
export const esc = (t: string): string =>
  t
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\ufffe\uffff]|[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/g, '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

// A block of a card: its markup and its height in px.
export type Block = { html: string; h: number }

// A block's visible text, one line per element: what a picture with no alt of its own says.
export const textOf = (html: string): string =>
  html
    .replace(/<[^>]+>/g, '\n')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;/g, "'")
    .replace(/&amp;/g, '&')
    .split('\n')
    .map(l => l.trim())
    .filter(Boolean)
    .join('\n')

// The pane's width in px from its width in cells (a cell is 1ch of the pane's body font: about 9 px, read off the app), and the room a text has
// inside a card's section (borders and padding off).
export const CELL_PX = 9
export const paneWidth = (bodyColumns: number): number => Math.max(220, Math.round(bodyColumns * CELL_PX))
export const textRoom = (paneW: number, indent = 0): number => Math.max(120, paneW - 4 - 2 * PAD - indent) // the root's 1 px padding and the card's border, each side

// A character's advance in hundredths of an em in the system UI face (SF Pro Text, measured at 14 px: larger sizes switch to the
// tighter Display cut): printable ASCII by code, then the
// marks the memo and the hooks write; other scripts by range. Close enough to count lines, never to clip by.
const ASCII_EM = [
  27, 30, 47, 62, 62, 91, 70, 29, 37, 37, 46, 62, 29, 46, 29, 29, 62, 45, 59, 62, 63, 61, 63, 58, 63, 63, 29, 29, 62, 62, 62, 50, 91, 66, 65, 71, 72, 58, 56, 74,
  73, 26, 53, 65, 56, 86, 73, 76, 62, 76, 64, 63, 62, 73, 66, 96, 67, 64, 65, 37, 29, 37, 62, 54, 49, 54, 60, 55, 60, 56, 35, 60, 58, 24, 24, 53, 24, 86, 57, 58,
  60, 60, 38, 50, 35, 57, 53, 76, 51, 53, 53, 37, 25, 37, 62,
]
const MARK_EM: Record<string, number> = { '«': 65, '»': 65, '·': 29, '×': 62, '–': 57, '—': 87, '‘': 29, '’': 29, '“': 45, '”': 45, '•': 46, '…': 79, '→': 90 }
function em(ch: string): number {
  const c = ch.codePointAt(0) ?? 0
  if (c >= 32 && c < 127) return ASCII_EM[c - 32]! / 100
  if (MARK_EM[ch] !== undefined) return MARK_EM[ch] / 100
  if (/[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]/.test(ch)) return 0.43 // joined letters run narrower than alone (measured 0.42)
  if (/[\u2e80-\u9fff\uac00-\ud7af\uff00-\uffef]/.test(ch)) return 1
  if (/\p{Extended_Pictographic}/u.test(ch)) return 1.25
  return 0.6
}

// A text drawn with tabular digits, for the estimate: every digit is as wide as a 0 there, the 1 too (alone it is a third narrower).
const tab = (text: string): string => text.replace(/1/g, '0')

// How many lines `text` wraps to in `room` px at `size` px (`bold`: semibold, 4% wider): the words laid greedily on lines 1% short
// of the room, as the surface wraps them (a word that does not fit starts the next line; a word longer than a line breaks).
// Never less than 1.
export function estLines(text: string, room: number, size = 14, bold = false): number {
  const max = Math.max(40, room * 0.99)
  size = bold ? size * 1.04 : size
  const sp = em(' ') * size
  let lines = 1
  let x = 0
  // a hyphen is a break too: `purpose-bound` may end a line at `purpose-`, with no space before `bound`
  const parts = text.split(/\s+/).filter(Boolean).flatMap(word => word.split(/(?<=-)(?=.)/).map((p, i) => ({ p, glued: i > 0 })))
  for (const { p, glued } of parts) {
    let w = 0
    for (const ch of p) w += em(ch) * size
    const gap = glued ? 0 : sp
    if (x === 0) x = w
    else if (x + gap + w <= max) x += gap + w
    else {
      lines++
      x = w
    }
    while (x > max) {
      lines++
      x -= max
    }
  }
  return lines
}

// A text clamped to `lines` lines, its block exactly that tall. `cls` adds classes (dim, b, small); `dir="auto"` lets an Arabic
// line run right to left.
// `loose`: the block keeps only its own lines and the spare estimated line falls under the card's last row, not between this text and
// the row under it (a one-line ask held two lines' room above its command).
export function clamped(text: string, lines: number, cls = '', lineH = LINE, loose = false): Block {
  const h = lines * lineH
  return { html: `<div class="clamp ${cls}" dir="auto" style="-webkit-line-clamp:${lines};${loose ? 'max-height' : 'height'}:${h}px">${esc(text)}</div>`, h }
}

// Blocks stacked in a column with `gap` px between them.
export function stack(blocks: (Block | null)[], gap = GAP): Block {
  const shown = blocks.filter((b): b is Block => b !== null)
  if (shown.length === 0) return { html: '', h: 0 }
  return {
    html: `<div class="col" style="gap:${gap}px">${shown.map(b => b.html).join('')}</div>`,
    h: shown.reduce((n, b) => n + b.h, 0) + gap * (shown.length - 1),
  }
}

// A card: its sections one under another, a hairline between each.
export function cardOf(sections: (Block | null)[]): Block {
  const shown = sections.filter((b): b is Block => b !== null && b.h > 0)
  return {
    html: `<div class="card">${shown.map(s => `<div class="sec">${s.html}</div>`).join('')}</div>`,
    h: 2 + shown.reduce((n, s) => n + s.h + 2 * PAD, 0) + (shown.length - 1),
  }
}

// A fact: a label and its value held between two edges (no divider needed), an optional meter under it (`pct` of the track, in
// `tone`) and an optional muted line under that (`sub`). `tone` colours the value where it carries meaning (a budget at 0).
// A meter or a note is tucked 4 px under its fact (`.tuck` takes 4 px back from the row gap); its `h` counts that.
// `subMark` is the part of `sub` the reader acts on, drawn in amber. With `room` a long `sub` wraps to two lines; without it the line is cut.
export type Fact = { label: string; value: string; tone?: Tone; meter?: { pct: number; tone: Tone }; sub?: string; subMark?: string }
export function facts(list: Fact[], room = 0): Block {
  const parts: Block[] = []
  for (const f of list) {
    parts.push({ html: `<div class="fact"><span class="k">${esc(f.label)}</span><span class="v${f.tone ? ` ink t-${f.tone}` : ''}" dir="auto">${esc(f.value)}</span></div>`, h: LINE })
    if (f.meter) parts.push({ html: `<div class="track tuck"><div class="fill t-${f.meter.tone}" style="width:${Math.max(0, Math.min(100, f.meter.pct)).toFixed(1)}%"></div></div>`, h: 4 - 4 })
    if (f.sub) {
      const n = room ? Math.min(2, estLines(f.sub, room, 12)) : 1
      const text = f.subMark && f.sub.includes(f.subMark) ? f.sub.split(f.subMark).map(x => `<span class="dim">${esc(x)}</span>`).join(`<span class="ink t-amber">${esc(f.subMark)}</span>`) : `<span class="dim">${esc(f.sub)}</span>`
      parts.push({ html: `<div class="small tuck ${n > 1 ? 'clamp' : 'one'}" dir="auto"${n > 1 ? ` style="-webkit-line-clamp:${n}"` : ''}>${text}</div>`, h: n * CAP - 4 })
    }
  }
  return stack(parts, GAP)
}

// The SVG document of a block laid out `w` px wide (paneWidth) and exactly the block's height (the root's 1 px padding around
// it), with a viewBox of that size so the surface scales it to the slot keeping its ratio.
// `enter` >= 0: the picture slides in after that many ms (a page just opened); below 0, it is drawn still.
export function svgOf(b: Block, w: number, enter = -1): string {
  const h = b.h + 2
  const anim = enter >= 0 ? ` enter" style="animation-delay:${Math.min(enter, 240)}ms` : ''
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">` +
    `<style><![CDATA[${CSS}]]></style>` +
    `<foreignObject x="0" y="0" width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml" class="root${anim}">${b.html}</div></foreignObject>` +
    '</svg>'
  )
}

// ---- Guide

// A guide item as the card shows it: the text, its priority word (urgent, high, medium, …) and that priority's tone.
export type CardItem = { text: string; word: string; tone: Tone }

export type GuideIn = {
  paneW: number // the pane's width in px (paneWidth)
  top: CardItem | null // the item Use hands over; null: nothing open
  rest: CardItem[] // the other open items shown (the pane cuts the list)
  clear: { title: string; text: string } | null // nothing open: "All clear" or "Next from the memo", and its text
  facts: Fact[]
}

// The most lines the top item takes; the whole text is on the detail page.
export const TOP_LINES = 4

// The Guide card: "Next up" with the top item's priority pill and its text; the other open items, one line each; the numbers as
// two-edge facts. `more` says a text was cut (the pane then offers Full details).
export function guideBlock(g: GuideIn): { block: Block; more: boolean } {
  const room = textRoom(g.paneW)
  let more = false
  const sections: (Block | null)[] = []
  if (g.top) {
    const need = estLines(g.top.text, room * 0.94) // the same 6% short room as fit(): a text that may need one more line counts as cut
    more = need > TOP_LINES
    const lines = Math.min(need, TOP_LINES)
    const head: Block = {
      html: `<div class="row"><span class="cap grow">Next up</span><span class="pill t-${g.top.tone}">${esc(g.top.word)}</span></div>`,
      h: LINE,
    }
    sections.push(stack([head, clamped(g.top.text, lines)], 8))
  } else if (g.clear) {
    const head: Block = {
      html: `<div class="row"><span class="badge t-green">✓</span><span class="b">${esc(g.clear.title)}</span></div>`,
      h: LINE,
    }
    // the text starts under the title, not under the badge (20 px badge + 8 px gap)
    const need = g.clear.text ? estLines(g.clear.text, (room - 28) * 0.94) : 0
    more = need > 3
    const text = g.clear.text ? clamped(g.clear.text, Math.min(need, 3), 'dim') : null
    sections.push(stack([head, text ? { ...text, html: `<div style="padding-inline-start:28px">${text.html}</div>` } : null], 4))
  }
  if (g.rest.length > 0) {
    const rows = g.rest.map(
      (it): Block => ({
        html: `<div class="row"><span class="dot t-${it.tone}"></span><span class="grow one dim" dir="auto">${esc(it.text)}</span><span class="small faint num fix">${esc(it.word)}</span></div>`,
        h: LINE,
      }),
    )
    sections.push(stack([{ html: '<div class="cap">Also open</div>', h: CAP }, ...rows], GAP))
  }
  if (g.facts.length > 0) sections.push(facts(g.facts, room))
  return { block: cardOf(sections), more }
}

// ---- the parts every card uses

// Lucide-style line icons (24 grid, round caps), drawn in `currentColor` so one asset follows its tile's tone.
export const ICONS = {
  house: '<path d="M15 21v-8a1 1 0 0 0-1-1h-2a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  compass: '<circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/>',
  bookmark: '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>',
  fork: '<circle cx="12" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><path d="M18 9v2c0 .6-.4 1-1 1H7c-.6 0-1-.4-1-1V9"/><path d="M12 12v3"/>',
  scale: '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>',
  sliders: '<path d="M21 4h-7M10 4H3M21 12h-9M8 12H3M21 20h-5M12 20H3M14 2v4M8 10v4M16 18v4"/>',
  clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  arrow: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  alert: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  check: '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  receipt: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8M12 6v2M12 16v2"/>',
} as const
export type IconName = keyof typeof ICONS
const iconSvg = (name: IconName, size = 14, stroke = 2) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`

// The tallest card one picture holds: the surface takes a height of 4096 px at most, so a long list goes on in a second card.
const CARD_MAX = 3000 // a picture past ~1.1× its laid-out width would pass 4096 px high at 3600

// A section's header: the icon on a tile in `tone`, the title, and the summary at the right — a pill where its tone means
// something, else muted. It sits above the section's cards, its text on their content's inset.
export function headerBlock(icon: IconName, tone: Tone, title: string, summary?: string | null, summaryTone?: Tone | null): Block {
  const right = !summary ? '' : summaryTone ? `<span class="pill t-${summaryTone}">${esc(summary)}</span>` : `<span class="dim num small">${esc(summary)}</span>`
  return { html: `<div class="head"><span class="htile t-${tone}">${iconSvg(icon)}</span><span class="title grow">${esc(title)}</span>${right}</div>`, h: 24 }
}

// The room a header strip's parts take, when a button shares its row: a little over what they need, since the picture cuts and the row's free space is blank anyway.
export const headerWidth = (title: string, summary?: string | null): number =>
  PAD + 1 + 24 + 8 + Math.ceil(Array.from(title).length * 8.6) + (summary ? 8 + Array.from(summary).length * 8 + 16 : 0) + 2

// A section's icon tile alone, as the header strip draws it (the icon in `tone` on a tint of it), as a picture `size` px square:
// the nav bar's items. `on` (the page shown) fills the tile with the tone and draws the icon white on it — outline at rest, fill
// for the active one.
// `dy` px of room above the tile: the desktop sets a picture on its line a little high, so the nav bar drops the tile to centre
// it on the button laid over it. `dot`: something runs on that page, seen from every other page.
export function tileSvg(icon: IconName, tone: Tone, size = 32, on = false, dy = 0, dot = false): string {
  const t = size - 2
  const fill = on ? 'background:color-mix(in srgb,var(--c) 80%,#000);color:#fff;box-shadow:0 1px 3px rgba(0,0,0,.25)' : ''
  return svgOf({ html: `<div style="padding-top:${dy}px"><span class="htile t-${tone}" style="position:relative;width:${t}px;height:${t}px;border-radius:10px;${fill}">${iconSvg(icon, Math.round(t * 0.56), on ? 2.25 : 2)}${dot ? `<span style="position:absolute;top:3px;inset-inline-end:3px;width:7px;height:7px;border-radius:50%;background:${on ? '#fff' : 'var(--c)'}"></span>` : ''}</span></div>`, h: t + dy }, size)
}

// A group's caption inside a card, with an optional count at the right (a pill in `tone`, else muted).
export function capRow(text: string, right?: string | null, tone?: Tone | null): Block {
  const r = !right ? '' : tone ? `<span class="nb t-${tone}">${esc(right)}</span>` : `<span class="small dim num">${esc(right)}</span>`
  return { html: `<div class="row"><span class="cap grow">${esc(text)}</span>${r}</div>`, h: LINE }
}

// Rows with a hairline between each (the line on the 4 px scale: half the gap above it, half below).
export function ruledRows(rows: Block[]): Block {
  const parts: Block[] = []
  rows.forEach((r, i) => {
    if (i > 0) parts.push({ html: '<div class="hair"></div>', h: 1 })
    parts.push(r)
  })
  return stack(parts, GAP)
}

// Cards for a list too long for one picture: the head and the rows, split where a card would pass CARD_MAX.
export function listCards(head: Block | null, rows: Block[], tail: Block | null = null): Block[] {
  const cards: Block[] = []
  let cur: Block[] = []
  let h = head ? head.h : 0
  const flush = (first: boolean) => {
    if (cur.length === 0 && !(first && head)) return
    cards.push(cardOf([stack([first ? head : null, cur.length ? ruledRows(cur) : null], GAP)]))
    cur = []
    h = 0
  }
  for (const r of rows) {
    if (h + r.h + 2 * GAP + 1 > CARD_MAX && cur.length > 0) flush(cards.length === 0)
    cur.push(r)
    h += r.h + 2 * GAP + 1
  }
  flush(cards.length === 0)
  if (tail && cards.length > 0) {
    const last = cards.pop() as Block
    cards.push({ html: last.html.replace(/<\/div>$/, `<div class="sec">${tail.html}</div></div>`), h: last.h + tail.h + 2 * PAD + 1 })
  }
  return cards
}

// A muted empty state in a card of its own, wrapped to three lines at most.
export function emptyCard(text: string, paneW: number): Block {
  return cardOf([clamped(text, Math.min(estLines(text, textRoom(paneW) * 0.94), 3), 'dim')])
}

// A text clamped to its estimated lines, at most `max` (the whole text is on the section's detail page). The estimate runs on a
// room 6% short: a text that may need one more line gets it, so a short estimate never hides a last word.
// `max` = WHOLE on a detail page: the text is never cut. There the estimate runs on a room 14% short: on 3,450 real memo texts at six widths, no line was left out.
const WHOLE_ROOM = 0.86
export const WHOLE = 99
function fit(text: string, room: number, max: number, cls = '', loose = false): Block {
  const need = estLines(text, room * (max >= WHOLE ? WHOLE_ROOM : 0.94), 14, /\bb\b/.test(cls))
  if (max >= WHOLE) return { html: `<div class="whole ${cls}" dir="auto">${esc(text)}</div>`, h: need * LINE } // its own height: a spare estimated line falls under the card, not inside a row
  return clamped(text, Math.min(need, max), cls, LINE, loose)
}

// The same at the small size (12 px on a 16 px line, muted); SF Pro Text tracks wider at 12 px than at 14 (+5%).
function fitSmall(text: string, room: number, max: number): Block {
  if (max >= WHOLE) return { html: `<div class="whole small dim" dir="auto">${esc(text)}</div>`, h: estLines(text, (room * WHOLE_ROOM) / 1.05, 12) * CAP }
  return clamped(text, Math.min(estLines(text, (room * 0.94) / 1.05, 12), max), 'small dim', CAP)
}

// A row with a lead on its text's first line: a dot, a number, a bullet, an arrow.
// `loose`: a row that wraps to fewer lines than estimated takes only its own (the spare room falls under the card), so a list's rows stay evenly spaced.
function leadRow(lead: string, leadW: number, text: string, room: number, max: number, cls = '', loose = false): Block {
  const f = fit(text, room - leadW - GAP, max, cls, loose)
  // named here, as `dir=auto` skips a child with its own dir: an Arabic text keeps its lead beside it
  const rtl = /[\u0590-\u08ff]/.test(/[A-Za-z\u0590-\u08ff]/.exec(text)?.[0] ?? '')
  return { html: `<div class="lead" dir="${rtl ? 'rtl' : 'ltr'}">${lead}<div class="grow">${f.html}</div></div>`, h: f.h }
}

// ---- Resume

// A receipt's detail kinds, each a label in its own tone: how it was checked, what is open, what comes next, the steps run.
// `done` is not among them: it is the receipt's headline.
const DETAIL_TONE: Record<string, Tone> = { check: 'blue', open: 'amber', next: 'violet', workflow: 'teal', why: 'grey' }
const DETAIL_WORD: Record<string, string> = { workflow: 'flow' }
const LABEL_W = 44

const kindOf = (d: string): { kind: string; text: string } => {
  const m = /^([a-z][a-z ]{1,14}):\s*(.*)$/i.exec(d)
  return m ? { kind: m[1]!.toLowerCase(), text: m[2]! } : { kind: '', text: d }
}

// A receipt detail: its kind as a small word in its tone, in a column of its own (no fill: nine filled labels in one list would
// all shout), the text beside it, muted, two lines at most.
function detailRow(kind: string, text: string, room: number): Block {
  const tw = kind ? LABEL_W + GAP : 0
  const f = fitSmall(text, room - tw, 2)
  const lead = kind ? `<span class="lbl t-${DETAIL_TONE[kind] ?? 'grey'}">${esc(DETAIL_WORD[kind] ?? kind)}</span>` : ''
  return { html: `<div class="lead">${lead}<div class="grow">${f.html}</div></div>`, h: f.h }
}

export type Receipt = { time: string; spawns: string | null; usd: string | null; saved: string | null; over?: string | null; tokens?: string | null; money?: string | null; text: string; details: string[] } // money: `73% saved ($0.09) vs Opus 5.6`

// A receipt as a card of its own: the time and the cost on two edges; what was done as its headline (body text, two lines, then
// its Full details); the spawns and the saving; then, under a hairline, the other details as quiet labelled rows.
const RECEIPT_MORE = new Set(['why', 'workflow', 'next', 'largest'])
export function receiptCard(x: Receipt, paneW: number): Block {
  const room = textRoom(paneW)
  const kinds = x.details.map(kindOf)
  const done = kinds.find(k => k.kind === 'done')
  const headline = done?.text ?? (x.text || kinds[0]?.text || '')
  // the short card: what was done, how it was checked, what is open; the rest is on its Full details page
  const rest = kinds.filter(k => k !== done && !RECEIPT_MORE.has(k.kind) && (done || x.text || k !== kinds[0]))
  const top: Block = { html: `<div class="fact"><span class="cap k">${esc(x.time)}</span><span class="v">${esc(x.usd ?? '')}</span></div>`, h: LINE }
  const stat: Block | null = x.spawns ? { html: `<div class="mt"><span class="q">${esc(x.spawns)}</span>${x.over ? ` <span class="q">·</span> <span class="ink t-red">${esc(x.over)} over cost</span>` : x.saved ? ` <span class="q">·</span> <span class="ink t-green">${esc(x.saved)} saved</span>` : ''}</div>`, h: CAP } : null
  const head = stack([top, headline ? fit(headline, room, 2) : null, stat], 4)
  const rows = rest.map(k => detailRow(k.kind, k.text, room))
  return cardOf([head, rows.length ? stack(rows, GAP) : null])
}

// A small heading above a group of cards, on their content's inset.
export function subhead(text: string): Block {
  return { html: `<div class="head sub"><span class="cap grow">${esc(text)}</span></div>`, h: CAP }
}

// ---- Prompt checkup (inside the Agents page): two counts, a red count of refused agents only when there is one, and the newest
// hit's problems as a muted line, so the owner can judge whether `warn` is enough.
export type CheckupIn = { paneW: number; agent: number; user: number; denied: number; last: string | null }
export function checkupBlock(c: CheckupIn): Block {
  const list: Fact[] = [
    { label: 'Agent prompts flagged', value: String(c.agent) },
    { label: 'Your asks flagged', value: String(c.user) },
  ]
  if (c.denied > 0) list.push({ label: 'Agents refused', value: String(c.denied), tone: 'red' })
  if (c.last) list[list.length - 1]!.sub = c.last
  return cardOf([stack([subhead('Prompt checkup'), facts(list, textRoom(c.paneW))], GAP)])
}

export type ResumeIn = {
  paneW: number
  now: string[]
  next: string[]
  needs: { n: string; text: string; other?: boolean }[] // the ones shown; other: another session's or project's, information only
  needsOpen: number
  left: string[] // the ones shown
  facts: Fact[] // Session, Memo saved, Away
}

// The Resume cards: where the work stands (Now, Next), what needs the owner (numbered), what is left, and the memo's facts. Each
// is a card of its own so its buttons sit right under it; the receipts are cards of their own (receiptCard).
// An item of another session or project: information, a step back from the owner's own items (muted text, marked).
function otherRow(text: string, room: number, max = 2): Block {
  return leadRow(BUL, 6, `${text} · other`, room, max, 'dim')
}

// The items of other sessions and projects, once Show others is pressed.
export function othersBlock(n: number, rows: { text: string }[], paneW: number): Block {
  const room = textRoom(paneW)
  return cardOf([stack([capRow('Other sessions and projects', String(n)), ruledRows(rows.map(r => leadRow(BUL, 6, r.text, room, 2, 'dim')))], GAP)])
}

export function resumeBlocks(r: ResumeIn): { status: Block | null; needs: Block | null; left: Block | null; facts: Block | null } {
  const room = textRoom(r.paneW)
  const lines = (title: string, list: string[]) => (list.length === 0 ? null : stack([capRow(title), ...list.map(t => fit(t, room, 3))], 4))
  const now = lines('Now', r.now)
  const next = lines('Next', r.next)
  const status = now || next ? cardOf([now, next]) : null
  const needs =
    r.needs.length === 0
      ? null
      : cardOf([stack([capRow('Needs you', String(r.needsOpen), 'amber'), ruledRows(r.needs.map(n => (n.other ? otherRow(n.text, room) : leadRow(BUL, 6, n.text, room, 2))))], GAP)])
  const left = r.left.length === 0 ? null : cardOf([stack([capRow('Left'), ...r.left.map(t => leadRow('<span class="bul"></span>', 6, t, room, 2))], 4)])
  return { status, needs, left, facts: r.facts.length > 0 ? cardOf([facts(r.facts)]) : null }
}

// ---- Spawns

export type SpawnRow = { tone: Tone; side: string; desc: string; cost: string; meta: string; word: string; wordTone: Tone | null; now?: string } // now: what a running one does, its last tool
export type SpendIn = {
  saved: string // "54% saved"
  tone?: Tone | null // 'red' when the agents cost more than the base model: the headline reads "N% over cost"
  versus: string // "$0.41 of $0.90 on Opus 5.6"
  models: { label: string; tone: Tone; tokens: string; spawns: number; usd: string; pct: number; week?: string }[] // week: its part of the weekly limit, `≈ 1.4%`; tokens: '' when no agent of the model reported any
  facts: Fact[] // Tokens, Open FAIL
}
export type SpawnsIn = SpendIn & {
  paneW: number
  days: { label: string; rows: SpawnRow[] }[] // the history rows shown, newest first, by day
  updated: string | null // "Updated 15:30 · refreshes when a turn ends"
}

// A spawn: its status dot, the side in semibold and the cost at the right; the ask under it (two lines; the whole ask is on the
// detail page); the muted meta line (time, model, tokens) with the status word in its tone.
function spawnBlock(x: SpawnRow, room: number, max = 2): Block {
  const top: Block = { html: `<div class="row"><span class="dot t-${x.tone}"></span><span class="b grow one" dir="auto">${esc(x.side || '?')}</span>${x.cost ? `<span class="dim num fix">${esc(x.cost)}</span>` : ''}</div>`, h: LINE }
  const d = !x.desc ? null : max >= WHOLE ? fit(x.desc, room - 16, max) : clamped(x.desc, Math.min(estLines(x.desc, (room - 16) * 0.94), max), '', LINE, true)
  const word = x.word ? ` · <span class="word${x.wordTone ? ` ink t-${x.wordTone}` : ''}">${esc(x.word)}</span>` : ''
  // the meta line wraps to a second line rather than cutting the tokens or the status word
  const metaText = [x.meta, x.word].filter(Boolean).join(' · ')
  const n = max >= WHOLE ? estLines(metaText, (room - 16) * WHOLE_ROOM, 12) : Math.min(2, estLines(metaText, room - 16, 12))
  const meta: Block | null = metaText
    ? { html: `<div class="mt2 pad" style="-webkit-line-clamp:${n};height:${n * CAP}px"><span class="q">${esc(x.meta)}</span>${x.meta ? word : word.replace(/^ · /, '')}</div>`, h: n * CAP }
    : null
  const now: Block | null = !x.now
    ? null
    : max >= WHOLE
      ? { html: `<div class="whole small pad ink t-blue" dir="auto">${esc(x.now)}</div>`, h: estLines(x.now, (room - 16) * WHOLE_ROOM, 12) * CAP }
      : { html: `<div class="mt pad ink t-blue" dir="auto">${esc(x.now)}</div>`, h: CAP }
  return stack([top, d ? { ...d, html: `<div class="pad">${d.html}</div>` } : null, now, meta], 4)
}

// The room the spend table's five columns need: the swatch, `Sonnet 5.6` and the four numbers, 8 px apart.
const SPEND_TABLE = 352
const WEEK_COL = 74 // and its part of the weekly limit, when there is one

// The saving and the spend split by model, on the Spawns page and on Home (`head` titles it there). A pane too narrow for the
// table puts the numbers under each model, every one with its word, so they never lose their column title.
export function spendCard(s: SpendIn, paneW: number, head: Block | null = null): Block {
  const room = textRoom(paneW)
  const weekly = s.models.some(m => !!m.week)
  const wide = room >= SPEND_TABLE + (weekly ? WEEK_COL : 0)
  // the saving as the headline, what it compares under it: the full line at any width, on two lines when the pane is narrow
  const vn = Math.min(3, estLines(tab(s.versus), room - 12, 12)) // room to spare: the estimate may be a few px short, and a blank line beats a cut word
  const top = stack([{ html: `<div class="big${s.tone ? ` ink t-${s.tone}` : ''}">${esc(s.saved)}</div>`, h: 20 }, { html: `<div class="mt2" style="-webkit-line-clamp:${vn};height:${vn * CAP}px;font-variant-numeric:tabular-nums"><span class="q">${esc(s.versus)}</span></div>`, h: vn * CAP }], 2)
  const bar: Block | null =
    s.models.length === 0
      ? null
      : { html: `<div class="bar">${s.models.filter(m => m.pct > 0).map(m => `<i class="t-${m.tone}" style="width:calc(${Math.max(1, m.pct).toFixed(1)}% - 2px)"></i>`).join('')}<i class="rest"></i></div>`, h: 6 }
  const titles: Block | null =
    wide && s.models.length > 0
      ? { html: `<div class="row thead"><span class="sw0"></span><span class="cap grow">Model</span><span class="cap c0">Tokens</span><span class="cap c1">Agents</span><span class="cap c2">Cost</span><span class="cap c3">Share</span>${weekly ? '<span class="cap c4">Week</span>' : ''}</div>`, h: CAP }
      : null
  const rows = s.models.map((m): Block => {
    const name = `<span class="sw t-${m.tone}"></span><span class="grow one">${esc(m.label)}</span>`
    if (wide) return { html: `<div class="row">${name}<span class="c0 dim num">${esc(m.tokens || '—')}</span><span class="c1 dim num">${m.spawns}</span><span class="c2 dim num">${esc(m.usd)}</span><span class="c3 num">${m.pct}%</span>${weekly ? `<span class="c4 num">${esc(m.week ?? '')}</span>` : ''}</div>`, h: LINE }
    // narrow: how many agents and the share of their spend beside the name; tokens, amount and the week's part under it, as the totals read
    const words = [m.tokens, m.usd, m.week].filter(Boolean).join(' · ')
    const n = Math.min(2, estLines(words, room - 20, 12)) // the swatch's indent and the line's padding: room to spare, never a cut
    const side = `${m.spawns} agent${m.spawns === 1 ? '' : 's'} · ${m.pct}%`
    return stack([{ html: `<div class="row">${name}<span class="dim num fix small">${side}</span></div>`, h: LINE }, { html: `<div class="mt2 pad" style="-webkit-line-clamp:${n};height:${n * CAP}px"><span class="q">${esc(words)}</span></div>`, h: n * CAP }], 2)
  })
  return cardOf([stack([head, top, bar, titles, ...rows], GAP), s.facts.length > 0 ? spendFacts(s.facts, room) : null])
}

// The spend card's facts: label and value on one line when both fit, else the value on its own line under the label,
// so no number is ever cut in a narrow pane.
function spendFacts(list: Fact[], room: number): Block {
  const parts = list.map((f): Block => {
    if (estLines(`${f.label} ${tab(f.value)}`, room - 28, 14) <= 1) return facts([f])
    const n = estLines(tab(f.value), room - 12, 14)
    if (n > 1) {
      // wider than the narrowest pane: the value goes on, breaking only after a dot (never between ≈ and its number)
      const text = f.value.replace(/([≈≥]) /g, '$1\u00a0').replace(/ ·/g, '\u00a0·')
      return stack([{ html: `<div class="fact"><span class="k">${esc(f.label)}</span></div>`, h: LINE }, { html: `<div style="text-align:end;white-space:normal;line-height:${LINE}px;height:${n * LINE}px;font-variant-numeric:tabular-nums">${esc(text)}</div>`, h: n * LINE }], 0)
    }
    return stack([{ html: `<div class="fact"><span class="k">${esc(f.label)}</span></div>`, h: LINE }, { html: `<div class="fact" style="justify-content:flex-end"><span class="v" dir="auto">${esc(f.value)}</span></div>`, h: LINE }], 0)
  })
  return stack(parts, GAP)
}

// The history rows, each day's first under its muted caption.
function dayRows(days: SpawnsIn['days'], row: (x: SpawnRow) => Block): Block[] {
  return days.flatMap(d => d.rows.map((x, i) => (i === 0 && d.label ? stack([{ html: `<div class="cap faint">${esc(d.label)}</div>`, h: CAP }, row(x)], GAP) : row(x))))
}

export function spawnsBlocks(s: SpawnsIn): { spend: Block; history: Block[] } {
  const room = textRoom(s.paneW)
  const row = (x: SpawnRow) => spawnBlock(x, room)
  const spend = spendCard(s, s.paneW)
  const rows = dayRows(s.days, row)
  const un = s.updated ? Math.min(2, estLines(s.updated, room, 12)) : 0
  const foot: Block | null = s.updated ? { html: `<div class="mt2" style="-webkit-line-clamp:${un};height:${un * CAP}px"><span class="q">${esc(s.updated)}</span></div>`, h: un * CAP } : null
  const history = rows.length === 0 ? [] : listCards(capRow('History', 'newest first'), rows, foot)
  return { spend, history }
}

// ---- Running

// One running agent or command in a card of its own: its buttons sit under the picture, so each gets its own. Its `cost` holds the elapsed time.
export const runCard = (x: SpawnRow, paneW: number, max = 2): Block => cardOf([spawnBlock(x, textRoom(paneW), max)])

// Its Full details page: the tools it ran, newest first, each with its time on the text's first line.
const RECENT_WHEN = 56 // `15:59:02` at 12 px, tabular
export function runRecent(rows: { when: string; text: string }[], paneW: number): Block {
  const room = textRoom(paneW)
  return cardOf([stack([capRow('Recent tools', String(rows.length)), stack(rows.map(r => leadRow(`<span class="small dim num fix" style="width:${RECENT_WHEN}px;line-height:${LINE}px">${esc(r.when)}</span>`, RECENT_WHEN, r.text, room, WHOLE)), GAP)], GAP)])
}

// A command's Full details page: the end of its output, or one muted line saying why there is none.
export function runOutput(lines: string[], note: string | null, paneW: number): Block {
  const room = textRoom(paneW)
  const body = lines.length ? stack(lines.map(l => fitSmall(l, room, WHOLE)), 2) : fitSmall(note ?? '', room, WHOLE)
  return cardOf([stack([capRow('Output', lines.length ? (note ?? null) : null), body], GAP)])
}

// Home's card: what runs now, the first few rows, with the whole count.
export function runningHome(rows: SpawnRow[], n: number, paneW: number): Block {
  const room = textRoom(paneW)
  return cardOf([stack([capRow('Running', String(n), 'blue'), ruledRows(rows.map(x => spawnBlock(x, room)))], GAP)])
}

// ---- Tasks

// A step of the session's task list: done (a green check, muted text), now (a blue arrow, bold) or still to do (a dashed ring).
export type TaskRow = { text: string; state: 'done' | 'now' | 'todo' }
export type TasksIn = {
  paneW: number
  rows: TaskRow[] // the steps shown
  done: number
  total: number
  word: string // Working · Waiting on 2 agents · Paused · Done
  tone: Tone
  line: string // `Step 4 of 11`, `All 11 steps done`
  before: number // done steps above the rows shown
  after: number // steps under them
  max?: number // lines per step (WHOLE on the detail page)
  steps?: TaskRow['state'][] // every step's state, in order: the bar gets one segment per step
}
export const pctOf = (t: { done: number; total: number }): number => (t.total > 0 ? Math.round((100 * t.done) / t.total) : 0) // share of the steps done
const SEG_MAX = 40 // past this many steps the segments would be slivers: one continuous bar
// The progress bar: one segment per step (done in the tone, the current one a tint of it, the rest the empty track), or one
// continuous fill for a very long list.
function taskBar(t: TasksIn): string {
  const steps = t.steps ?? []
  if (steps.length === 0 || steps.length > SEG_MAX) {
    const pct = t.total > 0 ? (100 * t.done) / t.total : 0
    return `<div class="track"><div class="fill t-${t.tone}" style="width:${pct.toFixed(1)}%"></div></div>`
  }
  const seg = (s: TaskRow['state']) => `<i class="${s === 'todo' ? 'rest' : `t-${t.tone}`}"${s === 'now' ? ' style="opacity:.45"' : ''}></i>`
  return `<div class="segs">${steps.map(seg).join('')}</div>`
}
const TASK_LEAD = {
  done: '<span class="badge t-green">✓</span>',
  now: '<span class="badge t-blue">›</span>',
  todo: '<span class="ring"></span>',
}
export function tasksCard(t: TasksIn): Block {
  const room = textRoom(t.paneW)
  const head = stack(
    [
      capRow('Tasks', `${t.done} / ${t.total}`, t.tone),
      { html: taskBar(t), h: 4 },
      { html: `<div class="row small"><span class="word ink t-${t.tone} fix">${esc(t.word)}</span><span class="dim grow">${esc(t.line)}</span><span class="num b ink t-${t.tone} fix">${pctOf(t)}%</span></div>`, h: LINE },
    ],
    GAP,
  )
  const note = (n: number, what: string): Block | null => (n > 0 ? { html: `<div class="small dim pad">${esc(`+${n} ${what}`)}</div>`, h: CAP } : null)
  const rows = t.rows.map(r => leadRow(TASK_LEAD[r.state], 20, r.text, room, t.max ?? 2, r.state === 'done' ? 'dim' : r.state === 'now' ? 'b' : '', true))
  return cardOf([head, rows.length ? stack([note(t.before, 'done above'), ...rows, note(t.after, 'more')], GAP) : null])
}

// ---- Version

// Home's Version card, shown only when there is something to do: the caption and its pill (Update in blue, Reload in amber), what is
// newer, and one muted line on what this session runs.
export function versionCard(v: { word: string; tone: Tone; title: string; sub: string; paneW: number }): Block {
  const room = textRoom(v.paneW)
  return cardOf([stack([capRow('Version', v.word, v.tone), fit(v.title, room, 2, 'b'), v.sub ? fitSmall(v.sub, room, 2) : null], GAP)])
}

// The footer's line: what this session runs and whether it is current, centred, muted (its state word in the tone when it asks for something).
export function versionLine(text: string, tone: Tone, loud: boolean): Block {
  const at = text.lastIndexOf(' · ')
  const head = at > 0 ? text.slice(0, at + 2) : '' // `… 0.12.1 ·`: the row's gap is the space after it
  const tail = at > 0 ? text.slice(at + 3) : text
  return { html: `<div class="row small" style="justify-content:center"><span class="faint one">${esc(head)}</span><span class="fix ${loud ? `ink b t-${tone}` : 'faint'}">${esc(tail)}</span></div>`, h: LINE }
}

// ---- Decisions

export type DecisionRow = { when: string; q: string; a: string; note: boolean }

// A decision: its time small and muted, the question, then the answer after an arrow in semibold — what was decided reads at a
// glance. A note is its text alone.
export function decisionCards(title: string, n: number, rows: DecisionRow[], paneW: number, max = 2): Block[] {
  const room = textRoom(paneW)
  const head = capRow(title, String(n))
  if (rows.length === 0) return [cardOf([stack([head, { html: '<div class="dim">No decisions yet</div>', h: LINE }], GAP)])]
  const blocks = rows.map(d =>
    stack(
      [
        { html: `<div class="mt"><span class="q num">${esc(d.when)}</span></div>`, h: CAP },
        fit(d.note ? d.a : d.q, room, max),
        d.note ? null : leadRow('<span class="arrow">→</span>', 12, d.a, room, max, 'b'),
      ],
      4,
    ),
  )
  return listCards(head, blocks)
}

// ---- Overrides

// The keys set in a CLAUDE.md, the value and where it is set held at the right; a muted line on the rest.
// One setting of the Overrides card, nothing cut: the name and its value between the two edges, the value under the name when both do not fit on a line;
// then what the setting does, muted.
function overrideRow(k: { key: string; value: string; help?: string }, room: number): Block {
  const fits = estLines(`${k.key}    ${k.value}`, room) === 1
  const top: Block = fits
    ? { html: `<div class="row"><span class="fix">${esc(k.key)}</span><span class="grow"></span><span class="b fix" dir="auto">${esc(k.value)}</span></div>`, h: LINE }
    : stack([{ html: `<div class="one">${esc(k.key)}</div>`, h: LINE }, fit(k.value, room, WHOLE, 'b')], 2)
  return stack([top, k.help ? fitSmall(k.help, room, WHOLE) : null], 2)
}

// The small badge beside an overridden setting's name on the Edit page: a picture, as a mod's Text has no fill. Returns its SVG and its width.
export const chipSvg = (text: string, tone: Tone): { source: string; width: number } => {
  const width = Math.round(Array.from(text).length * 9 + 18)
  return { source: svgOf({ html: `<span class="pill t-${tone}">${esc(text)}</span>`, h: 20 }, width), width }
}

// The Overrides page: one card per place a setting applies, so the scope is said once and the two read as separate lists. What the rest uses is about both, so it
// stands under them, on the cards' content inset.
export function overridesBlocks(groups: { title: string; rows: { key: string; value: string; help?: string }[] }[], note: string, paneW: number): { cards: Block[]; note: Block } {
  const room = textRoom(paneW)
  return {
    cards: groups.filter(g => g.rows.length > 0).map(g => cardOf([stack([capRow(g.title, String(g.rows.length)), ruledRows(g.rows.map(k => overrideRow(k, room)))], GAP)])),
    note: { html: `<div class="small dim" style="padding-inline:${PAD + 1}px">${esc(note)}</div>`, h: CAP },
  }
}

// ---- Home

export type HomeIn = {
  paneW: number
  top: CardItem | null // the Guide's top item
  clear: { title: string; text: string } | null // nothing open: what the memo says next
  glance: Fact[] // the numbers that matter now, from every section
  spend: (SpendIn & { spawns: number }) | null // the Spawns page's spend card, with the count for its title
  now: string | null
  next: string | null
  decision: DecisionRow | null // the newest decision
  receipt: { time: string; text: string } | null // the newest receipt: what was done
}

// The Home page: the one thing to do next (the Guide's top item), the numbers that matter at a glance, the spend, where the work stands, and
// the latest decision and receipt — each section's most important line, so the other pages are for the detail.
export function homeBlocks(h: HomeIn): { next: Block; more: boolean; glance: Block | null; spend: Block | null; where: Block | null; latest: Block | null } {
  const room = textRoom(h.paneW)
  const g = guideBlock({ paneW: h.paneW, top: h.top, rest: [], clear: h.clear, facts: [] })
  const glance = h.glance.length ? cardOf([stack([capRow('At a glance'), facts(h.glance)], GAP)]) : null
  const line = (title: string, t: string | null) => (t ? stack([capRow(title), fit(t, room, 2)], 4) : null)
  const now = line('Now', h.now)
  const next = line('Next', h.next)
  const where = now || next ? cardOf([now, next]) : null
  const dec = h.decision
    ? stack(
        [
          capRow('Last decision', h.decision.when),
          fit(h.decision.note ? h.decision.a : h.decision.q, room, 2),
          h.decision.note ? null : leadRow('<span class="arrow">→</span>', 12, h.decision.a, room, 1, 'b'),
        ],
        4,
      )
    : null
  const rcpt = h.receipt ? stack([capRow('Last receipt', h.receipt.time), fit(h.receipt.text, room, 2)], 4) : null
  const latest = dec || rcpt ? cardOf([dec, rcpt]) : null
  const spend = h.spend ? spendCard(h.spend, h.paneW, capRow('Agents', String(h.spend.spawns))) : null
  return { next: g.block, more: g.more, glance, spend, where, latest }
}

// ---- Detail pages

// What a Full details button opens: the main page's own cards with nothing cut. The text is the point here, so it reads at body size; labels and metadata stay
// quiet. One column, labels on the leading edge, amounts on the trailing edge.
const BUL = '<span class="bul"></span>'

export function guideDetail(g: { paneW: number; items: CardItem[]; note: { title: string; text: string } | null; facts: Fact[] }): Block[] {
  const room = textRoom(g.paneW)
  const row = (x: CardItem, i: number) => stack([{ html: `<div class="row"><span class="cap grow">${i === 0 ? 'Next up' : 'Then'}</span><span class="pill t-${x.tone}">${esc(x.word)}</span></div>`, h: LINE }, fit(x.text, room, WHOLE)], 4)
  const note = g.note ? cardOf([stack([capRow(g.note.title), fit(g.note.text, room, WHOLE)], 4)]) : null
  return [...(g.items.length ? listCards(null, g.items.map(row)) : []), ...(note ? [note] : []), ...(g.facts.length ? [cardOf([facts(g.facts, room)])] : [])]
}

export function resumeDetail(r: ResumeIn): Block[] {
  const room = textRoom(r.paneW)
  const lines = (title: string, list: string[]) => (list.length === 0 ? null : stack([capRow(title), ...list.map(t => fit(t, room, WHOLE))], 4))
  const now = lines('Now', r.now)
  const next = lines('Next', r.next)
  const needs = r.needs.map(n => (n.other ? otherRow(n.text, room, WHOLE) : leadRow(BUL, 6, n.text, room, WHOLE)))
  const left = r.left.map(t => leadRow(BUL, 6, t, room, WHOLE))
  return [
    ...(now || next ? [cardOf([now, next])] : []),
    ...(needs.length ? listCards(capRow('Needs you', String(r.needsOpen), 'amber'), needs) : []),
    ...(left.length ? listCards(capRow('Left', String(left.length)), left) : []),
  ]
}

// A receipt whole: the time and the cost on two edges, what was done, the spawns and the saving; then each kind of detail as its own section, a list when its text
// is a list.
const RECEIPT_ORDER = ['why', 'workflow', 'check', 'open', 'next', 'largest']

// A receipt's Full details page: everything the receipt said, as the chat printed it. Nothing is cut.
export function receiptDetail(x: Receipt, paneW: number): Block[] {
  const room = textRoom(paneW)
  const kinds = x.details.map(kindOf)
  const done = kinds.find(k => k.kind === 'done')
  const headline = done?.text ?? (x.text || kinds[0]?.text || '')
  const order = (k: { kind: string }): number => {
    const at = RECEIPT_ORDER.indexOf(k.kind)
    return at < 0 ? RECEIPT_ORDER.length : at
  }
  const rest = kinds.filter(k => k !== done && (done || x.text || k !== kinds[0])).sort((a, b) => order(a) - order(b))
  const top: Block = { html: `<div class="fact"><span class="cap k">${esc(x.time)}</span><span class="v b">${esc(x.usd ?? '')}</span></div>`, h: LINE }
  const plainStat = [x.spawns, x.tokens].filter(Boolean).join(' · ')
  const statText = [plainStat, x.money].filter(Boolean).join(' · ')
  const stat: Block | null = statText
    ? { html: `<div class="mt2"><span class="q">${esc(plainStat)}</span>${x.money ? `${plainStat ? ' <span class="q">·</span> ' : ''}<span class="ink t-${/over cost/i.test(x.money) ? 'red' : 'green'}">${esc(x.money)}</span>` : ''}</div>`, h: estLines(statText, (room * WHOLE_ROOM) / 1.05, 12) * CAP }
    : null
  const head = stack([top, headline ? fit(headline, room, WHOLE) : null, stat], 4)
  const secs = rest.map(k => {
    const items = k.text.split(/;\s+/).map(t => t.trim()).filter(Boolean)
    const label: Block | null = k.kind ? { html: `<div class="row"><span class="lbl word t-${DETAIL_TONE[k.kind] ?? 'grey'}">${esc(k.kind)}</span></div>`, h: LINE } : null
    return stack([label, ...(items.length > 1 ? items.map(t => leadRow(BUL, 6, t, room, WHOLE)) : [fit(k.text, room, WHOLE)])], 4)
  })
  return [cardOf([head, ...secs])]
}

export function spawnsDetail(s: { paneW: number; days: SpawnsIn['days'] }): Block[] {
  const room = textRoom(s.paneW)
  const row = (x: SpawnRow) => spawnBlock(x, room, WHOLE)
  const rows = dayRows(s.days, row)
  return [...(rows.length ? listCards(capRow('History', 'newest first'), rows) : [])]
}

// ---- Brand

// The foot of every desktop page: the mascot, then the name in English and Arabic, small and muted so it never competes with the
// cards above it. The mascot is inlined (MASCOT_PNG): a picture drawn as an <img> loads no outside file.
export const BRAND_EN = 'Abo Fles'
export const BRAND_AR = 'ابو فليس'
export function brandFooter(): Block {
  return {
    html:
      `<div class="foot"><img src="${MASCOT_PNG}" width="24" height="24" alt=""/>` +
      `<span class="nm b">${esc(BRAND_EN)}</span><span class="sep">·</span><span class="nm b ar" dir="rtl" lang="ar">${esc(BRAND_AR)}</span></div>`,
    h: LINE + 8,
  }
}

// ---- Close check

// The "Ready to archive?" card: a head with the verdict word in its tone, an optional note under it (stale, busy), and one row per
// line of the stored check, blockers first: a dot in the line's tone, its text, and a muted line under it (its fix, "accepted by you",
// "by rule"). Checked lines come last as one row, so the open ones lead.
export type CloseRowIn = { text: string; sub: string | null; tone: Tone; word: string }
export type CloseIn = { paneW: number; word: string; tone: Tone; notes: { text: string; tone: Tone }[]; rows: CloseRowIn[]; more: string | null; whole?: boolean }
// Text that wraps to `n` lines at most (WHOLE: never cut), `lineH` px a line. The close rows hold paths and long agent lines, and Arabic: each
// keeps the card's left edge (`text-align:left`), so a right-to-left line never floats away from its dot.
function wrapped(html: string, plainText: string, room: number, max: number, cls: string, size: number, lineH: number): Block {
  const n = max >= WHOLE ? estLines(plainText, room * WHOLE_ROOM, size) : Math.min(max, estLines(plainText, room * 0.94, size))
  const clampCss = max >= WHOLE ? '' : `-webkit-line-clamp:${n};`
  return { html: `<div class="${cls} ${max >= WHOLE ? 'whole' : 'clamp'}" dir="auto" style="${clampCss}text-align:left">${html}</div>`, h: n * lineH }
}
export function closeCard(c: CloseIn): Block {
  const room = textRoom(c.paneW)
  const max = c.whole ? WHOLE : 2
  const head = capRow('Ready to archive?', c.word, c.tone)
  const notes = c.notes.map(n => wrapped(esc(n.text), n.text, room, max, `small ink t-${n.tone}`, 12, CAP))
  const rows = c.rows.map(r => {
    const tRoom = room - 16
    const n = max >= WHOLE ? estLines(r.text, tRoom * WHOLE_ROOM) : Math.min(2, estLines(r.text, tRoom * 0.94))
    // the dot sits on the first line; the text beside it wraps to two lines on Home, whole on Full details
    const top: Block = { html: `<div class="lead"><span class="dot t-${r.tone}" style="margin:6px 0"></span><div class="grow ${max >= WHOLE ? 'whole' : 'clamp'}" dir="auto" style="${max >= WHOLE ? '' : `-webkit-line-clamp:${n};`}text-align:left">${esc(r.text)}</div></div>`, h: n * LINE }
    const under = [r.word, r.sub].filter(Boolean).join(' · ')
    const subHtml = `<span class="ink t-${r.tone}">${esc(r.word)}</span>${r.sub ? `<span class="dim"> · ${esc(r.sub)}</span>` : ''}`
    const sub = wrapped(subHtml, under, tRoom, max, 'small pad', 12, CAP)
    return stack([top, sub], 4)
  })
  const tail: Block | null = c.more ? { html: `<div class="small dim one">${esc(c.more)}</div>`, h: CAP } : null
  return cardOf([stack([head, ...notes, rows.length ? ruledRows(rows) : null, tail], GAP)])
}
