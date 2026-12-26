"""The look of the HTML report, light and dark.

One colour means one thing on the whole page: health, mana, and the three groups of spells.  Shades of blue are shares, yellow is a warning.  The colours were
checked for colour-blind readers in both modes; orange and aqua are pale on white, so every mark in them also has its number as text."""

CSS = """
:root { color-scheme: light dark; --page: #f9f9f9; --card: #fff; --ink: #191919; --soft: #666; --grid: #e7e7e7; --axis: #c2c2c2;
  --ring: rgba(11,11,11,.1); --warn: #fbb315; --health: #ec4647; --mana: #257de0; --attack: #f47230; --healing: #00b894; --support: #6a4ce2;
  --other: #8a8a8a; --one: #257de0; --heat: 37,125,224 }
@media (prefers-color-scheme: dark) { :root { --page: #0b0b0b; --card: #191919; --ink: #efefef; --soft: #9c9c9c; --grid: #303030; --axis: #474747;
  --ring: rgba(255,255,255,.1); --health: #eb6263; --mana: #338ced; --attack: #e76624; --healing: #00a888; --support: #9887ef;
  --one: #338ced; --heat: 51,140,237 } }

* { box-sizing: border-box }
body { margin: 0; background: var(--page); color: var(--ink); font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; -webkit-text-size-adjust: 100% }
main { max-width: 1120px; margin: 0 auto; padding: 24px 16px 40px }
h1, h2, h3, h4, p, ul, dl, dd { margin: 0; padding: 0 }
h1 { font-size: 24px; line-height: 1.25 } h2 { font-size: 18px; margin: 32px 0 4px } h3 { font-size: 16px; margin-bottom: 10px }
h4 { font-size: 13px; font-weight: 600; margin: 18px 0 6px }
h1, h2, h3, h4, dd, summary, .sub { overflow-wrap: anywhere }
small { font-size: 12px; font-weight: 400 }
small, .sub, .notes, .keys, footer, .tiles dt, .facts dt, thead th, summary { color: var(--soft) }

.card { background: var(--card); border: 1px solid var(--ring); border-radius: 10px; padding: 16px; min-width: 0; margin-top: 16px }
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 16px } .wide { grid-column: 1/-1 }
.tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 16px } .tiles .card { margin: 0; padding: 12px 14px }
.tiles dt { font-size: 12px } .tiles dd { font-size: 26px; font-weight: 600; line-height: 1.3 } .tiles small { display: block; min-height: 1.3em }
.tiles .none { font-size: 15px; font-weight: 400; color: var(--soft) }
.limits li, .notes li { list-style: none; margin-top: 6px } .limits li:first-child { margin-top: 0 } .limits li { padding-left: 28px; position: relative }
.limits li::before { content: "!"; position: absolute; left: 0; top: 1px; width: 18px; height: 18px; border-radius: 50%; background: var(--warn);
  color: #0b0b0b; font: 700 12px/18px system-ui, sans-serif; text-align: center }
.notes { font-size: 12.5px; max-width: 90ch; margin-top: 12px }
.facts { display: grid; grid-template-columns: minmax(120px, max-content) minmax(0, 1fr); gap: 4px 20px }
.facts dt { max-width: 23em } .facts + div { margin-top: 14px }

.scroll { overflow-x: auto } table { border-collapse: collapse; font-variant-numeric: tabular-nums; width: 100% }
.fit { width: auto; min-width: min(100%, 560px) }
th, td { padding: 5px 14px 5px 0; text-align: left; vertical-align: top; border-top: 1px solid var(--grid) }
thead th, thead td { border-top: 0; font-size: 12px; font-weight: 400; vertical-align: bottom }
tbody th { font-weight: 400; min-width: 7em; position: sticky; left: 0; z-index: 1; background: var(--card) } .n { white-space: nowrap }
td:last-child, th:last-child { padding-right: 0 } .r { text-align: right; white-space: nowrap }
.h { text-align: center; padding: 5px 8px; white-space: nowrap } th.h small { display: block } .h + :not(.h) { padding-left: 14px }
td.h { background: rgba(var(--heat), calc(var(--v) * .6)); border: 2px solid var(--card); border-radius: 6px; min-width: 58px }
td.bar { width: 45%; min-width: 84px; padding-top: 11px }
.b { display: block; position: relative; height: 10px; min-width: 2px } tr:hover .b { filter: brightness(1.12) }
.b::before, .b i { content: ""; position: absolute; top: 0; bottom: 0; left: 0; background: var(--k); border-radius: 0 4px 4px 0; forced-color-adjust: none }
.b::before { right: 0; opacity: .45 }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 400px), 1fr)); gap: 0 32px }
.three { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 4px 32px; margin-top: -16px }
.keys { display: flex; flex-wrap: wrap; gap: 2px 16px; font-size: 12px; margin-bottom: 8px } .bars { margin-top: 16px }
.keys i { display: inline-block; width: 12px; height: 10px; border-radius: 2px; background: var(--k); margin-right: 6px; forced-color-adjust: none }
.keys .line { height: 3px; width: 16px; vertical-align: 3px } .keys .pale { opacity: .45 }

.row { display: grid; grid-template-columns: 62px minmax(0, 1fr) }
.axis, .times { position: relative; font-size: 11px; line-height: 12px; color: var(--soft); font-variant-numeric: tabular-nums }
.axis span { position: absolute; right: 8px; transform: translateY(-50%); white-space: nowrap }
.times { height: 26px; grid-column: 2 } .times span { position: absolute; top: 3px; padding-left: 3px }
svg { display: block; width: 100%; height: 140px; forced-color-adjust: none } svg * { vector-effect: non-scaling-stroke }
.g { stroke: var(--grid); stroke-width: 1 } .a { stroke: var(--axis); stroke-width: 1 }
.l { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round } .health { stroke: var(--health) } .mana { stroke: var(--mana) }
.m { fill: var(--other); fill-opacity: .45 } .w { fill: var(--ink); fill-opacity: .05 } .o { fill: var(--warn); fill-opacity: .25 }
.s { fill: var(--other) } .t { stroke: var(--attack); stroke-width: 1.5 } .c { fill: transparent } .c:hover { fill: var(--ink); fill-opacity: .1 }

details { margin-top: 14px } summary { cursor: pointer } details[open] > summary { margin-bottom: 8px }
.reading > summary { font-size: 16px; font-weight: 600; color: var(--ink) }
footer { margin-top: 28px; font-size: 12px }

@media (max-width: 640px) {
  main { padding: 16px 10px 32px } .card { padding: 14px 12px } .grid { grid-template-columns: minmax(0, 1fr) }
  .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px } .tiles dd { font-size: 22px }
  .facts { grid-template-columns: minmax(0, 1fr); gap: 0 } .facts dd { margin-bottom: 8px }
  .row { grid-template-columns: 54px minmax(0, 1fr) } .axis span { right: 5px } .t { stroke-width: 1 } th, td { padding-right: 10px }
  .opt { display: none } td small:not(.n) { display: block; min-width: 11em }
}
"""
