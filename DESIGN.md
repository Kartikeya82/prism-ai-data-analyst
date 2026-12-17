---
name: Prism
description: A data workspace and landing page where each answer sits beside its method, query and check.
colors:
  page: "#0d1218"
  frame: "#121821"
  card: "#1b232f"
  soft: "#161d27"
  ink: "#f2f3ee"
  muted: "#a3b1c4"
  line: "#2d3a4c"
  accent: "#9bb8d9"
  on-accent: "#121821"
  pass: "#7fd6ac"
  pass-soft: "#17332a"
  series-1: "#c2d6ee"
  series-2: "#92b3d9"
  series-3: "#5b84b1"
  series-4: "#3f5c80"
  page-light: "#f6f2e9"
  frame-light: "#eee9dc"
  card-light: "#fffdf8"
  soft-light: "#f9f6ee"
  ink-light: "#14261d"
  muted-light: "#4b5e52"
  line-light: "#ddd7c5"
  accent-light: "#1f5c43"
  on-accent-light: "#fffdf8"
  pass-light: "#12663f"
  pass-soft-light: "#e1f0df"
  series-1-light: "#14432f"
  series-2-light: "#2b6a49"
  series-3-light: "#528f69"
  series-4-light: "#8fb597"
typography:
  display:
    fontFamily: "'Newsreader Variable', Georgia, serif"
    fontSize: "clamp(2.4rem, 1rem + 6vw, 6rem)"
    fontWeight: 380
    lineHeight: 0.98
    letterSpacing: "-0.022em"
  headline:
    fontFamily: "'Newsreader Variable', Georgia, serif"
    fontSize: "clamp(2rem, 1.3rem + 2.8vw, 3.75rem)"
    fontWeight: 400
    lineHeight: 1.04
    letterSpacing: "-0.015em"
  headline-small:
    fontFamily: "'Newsreader Variable', Georgia, serif"
    fontSize: "1.5rem"
    fontWeight: 400
  finding:
    fontFamily: "'Inter Tight Variable', system-ui, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.025em"
  metric:
    fontFamily: "'Inter Tight Variable', system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    letterSpacing: "-0.025em"
    fontFeature: "tnum"
  title:
    fontFamily: "'Inter Tight Variable', system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
  lead:
    fontFamily: "'Inter Tight Variable', system-ui, sans-serif"
    fontSize: "clamp(1.0625rem, 1rem + 0.35vw, 1.25rem)"
    fontWeight: 400
    lineHeight: 1.625
  body:
    fontFamily: "'Inter Tight Variable', system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.625
  label:
    fontFamily: "'Inter Tight Variable', system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
  code:
    fontFamily: "'JetBrains Mono Variable', ui-monospace, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  xl: "12px"
  2xl: "16px"
  full: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  2xl: "24px"
  3xl: "40px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.lg}"
    padding: "0 28px"
    height: "48px"
  button-quiet:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "0 16px"
    height: "40px"
  segment:
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "6px 12px"
  segment-selected:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.md}"
  card:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.xl}"
    padding: "20px"
  metric-tile:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.metric}"
    rounded: "{rounded.xl}"
    padding: "16px"
  frame:
    backgroundColor: "{colors.frame}"
    rounded: "{rounded.2xl}"
    padding: "12px"
  check-badge:
    backgroundColor: "{colors.pass-soft}"
    textColor: "{colors.pass}"
    rounded: "{rounded.md}"
    padding: "4px 12px"
  bubble-user:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.xl}"
    padding: "12px 16px"
  bubble-reply:
    backgroundColor: "{colors.soft}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xl}"
    padding: "12px 16px"
  composer:
    backgroundColor: "{colors.soft}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xl}"
    padding: "12px"
  value-chip:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.card}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "2px 8px"
---

# Design System: Prism

## Overview

**Creative North Star: "The Checkable Prism"**

One question goes in and comes apart into the pieces that let a reader check it: the finding, the method, the query and the check. The workspace is technical and minimal, a developer-oriented data tool: flat panels inside one bordered frame, thin lines, modest radius, tight bold sans headlines and tabular figures. Colour carries data and action, and little else.

The system has two themes with equal standing. Dark is the default: charcoal and steel blue. Light is forest green on warm white. Both use the same token names, so a component is written once. The landing page is the same world at a larger voice: a serif headline face, wide section spacing, triangles and pyramids, accent-tinted light, and motion that splits one line into four.

**Key Characteristics:**
- Two themes behind one set of token names; dark by default.
- Flat, bordered, tonally layered surfaces.
- One accent per theme, plus a four-step single-hue series ramp for data.
- Inter Tight for the interface, Newsreader for landing headlines, JetBrains Mono for queries and conditions.
- Light, not neutral shadow: glows are tinted with the accent.
- Anything illustrative or unavailable says so in words next to it.

## Colors

Each theme is a family of near-neutrals tinted toward its own hue, one accent, a green reserved for a passed check, and a four-step data ramp. Unsuffixed tokens are the dark theme; `-light` tokens are the light theme. In code both sit behind one custom property per role, switched by `data-theme` on the root.

### Primary
- **Steel Blue** (`accent`) / **Forest Green** (`accent-light`): primary buttons, the selected view, the user's chat bubble, the theme switch thumb, the second line of the hero headline, phase numerals, drawn underlines, built roadmap weeks, focus rings, text selection and the caret.
- **Charcoal** (`on-accent`) / **Warm White** (`on-accent-light`): text and icons on the accent.

### Tertiary
- **Check Green** (`pass` on `pass-soft`, and the `-light` pair): the validation indicator and the word that marks what a check has done. It reports a result and is never decoration or a call to action.

### Neutral
- **Page** (`page`): the ground behind everything.
- **Frame** (`frame`): the one container that holds the three workspace panels.
- **Soft** (`soft`): the results panel, reply bubble, composer, segmented control track, code block and table row hover.
- **Card** (`card`): raised blocks, the chat panel, metric tiles, quiet buttons and the chosen output row.
- **Ink** (`ink`): primary text; also the fill of chart value chips and, at reduced opacity, the incoming beam and pyramid edges.
- **Muted** (`muted`): secondary text, column types, axis labels, notes.
- **Line** (`line`): every border, divider, dashed gridline and the scrollbar thumb.

### Data series
- **Series 1 to 4** (`series-1` to `series-4`): an ordered ramp of the theme's hue. Series 1 stands furthest from the ground in both themes (palest on charcoal, deepest on warm white) and the ramp steps toward the ground from there. It colours bars, donut segments, legend swatches, the four answer rays and pyramid parts, and the two halves of the logo mark (series 2 and 3).

### Named Rules
**The Same Name Rule.** Components reference a role, never a theme's literal value. A new surface works in both themes without a second set of styles.

**The Ordered Ramp Rule.** Series colours are assigned in order, to ranked values or to the four answer parts in their fixed order: Finding, Method, Query, Check.

**The Labelled Mark Rule.** A series colour never carries identity alone. The lightest steps in light and the darkest in dark are faint against their ground, so every mark has a name or value in text beside it.

## Typography

**Display Font:** Newsreader Variable (with Georgia, serif)
**Body Font:** Inter Tight Variable (with system-ui, sans-serif)
**Label/Mono Font:** JetBrains Mono Variable (with ui-monospace, monospace)

**Character:** A bookish serif makes the landing page's claims; a tight grotesque does the working. Mono marks text that is literal: a query, a tool name, a rule condition, a question as typed into the prism. All three are self-hosted packages.

### Hierarchy
- **Display** (380, fluid to 6rem, 0.98): the landing hero. The closing landing headline uses the same face and ceiling at weight 400.
- **Headline** (400, fluid to 3.75rem, 1.04): landing section headings, often held to about 20ch.
- **Headline small** (400, 1.5rem): column headings inside a landing section. Phase numerals use the face at 2.25rem in the accent.
- **Finding** (Inter Tight 700, 1.875rem growing to 2.25rem by container width, 1.1, tight): the answer in the workspace, held to 24ch. It is the largest text in the app.
- **Metric** (700, 1.5rem, tabular figures): headline numbers in tiles. The donut centre sits one step down at 1.25rem.
- **Title** (600, 1.125rem): panel and result headings. Smaller card headings are 600 at body or base size. The wordmark is 700 at 1.5rem.
- **Lead** (400, fluid 1.0625 to 1.25rem, 1.625, muted, up to 54ch): landing introductions.
- **Body** (400, 0.875rem, 1.625 for prose): workspace text, lists, tables.
- **Label** (400, 0.75rem): axis ticks and notes under controls.
- **Code** (400, 0.8125rem; 2 line height in the SQL view): queries, tool names, rule conditions.

### Named Rules
**The Serif Stays Outside Rule.** Newsreader appears on the landing page. The workspace is set in Inter Tight and JetBrains Mono.

**The Tabular Figures Rule.** Numbers that are compared (tiles, axes, tables, legends) use tabular figures.

Headings use balanced wrapping. Headings and labels are in sentence case.

## Layout

**Workspace.** A slim header over one frame, with 12px padding around the page and 12px gaps inside the frame. From 1024px the frame is three columns: data at 13rem, results fluid, conversation at 18rem; from 1280px the sides widen to 15rem and 22rem. The page fills the viewport height and each panel scrolls on its own. Below 1024px the panels stack as results, conversation, data, and the page scrolls. Inside the results panel, tiles, the method and check pair, and the finding size respond to the panel's own width through container queries; the chart and share cards sit side by side from 1280px.

**Landing.** A centred column of at most 76rem with 20px side padding (40px from 768px). Sections are separated by a full-width line and fluid vertical space (`clamp(6rem, 12vw, 11rem)`). The recurring section is a twelve-column split from 1024px: heading and lead in five columns, evidence in six starting at the seventh. The embedded workspace breaks wider, to 96rem. Lists are ruled rows with top or bottom lines, not card grids.

**Rhythm.** Steps of 4, 8, 12, 16, 20, 24 and 40px. Cards pad 16 to 20px; ruled landing rows pad 16 to 32px vertically.

**Narrow screens.** Below 1280px the embedded workspace preview on the landing page drops the metric tiles and share card; below 1024px it reduces to the answer itself: finding, chart, method and check. The prism figure turns vertical and its rays are replaced by a short stem above the pyramid. Controls that open things are at least 40 to 48px tall.

## Elevation & Depth

Depth is tonal and bordered: page, frame, soft and card, each separated by a 1px line. Nothing at rest in the workspace casts a shadow. Where there is shadow or glow, it is light from the accent colour, used on the landing page and the opening.

### Shadow Vocabulary
- **Button lift** (`box-shadow: 0 14px 30px -14px color-mix(in oklab, var(--accent) 70%, transparent)`): hover on landing buttons and the opening's skip button, with a 2px rise and slight brightening.
- **Showcase underglow** (`box-shadow: 0 40px 90px -45px color-mix(in oklab, var(--accent) 55%, transparent)`): beneath the embedded workspace on the landing page.
- **Built-week glow** (`box-shadow: 0 0 18px 2px color-mix(in oklab, var(--accent) 55%, transparent)`): completed roadmap segments; it breathes to a wider spread when motion is allowed.
- **Prism halo** (radial gradient of the accent at 22% fading to transparent): behind the pyramid and in the opening.
- **Ray light** (`filter: drop-shadow(0 0 6px currentColor)`): the travelling rays in the opening. Resting rays use a wide, faint stroke under a thin core instead.

### Named Rules
**The Light, Not Shade Rule.** Shadows are accent-tinted light that marks action, progress or the prism. Panels are separated by tone and line.

## Shapes

Modestly rounded rectangles that step with size: 16px for the frame, 12px for panels, cards, bubbles and the composer, 8px for buttons and the control track, 6px for segments, chips, badges and rows, 4px for swatches and roadmap segments. Pills are kept for the theme switch, its thumb and small round or bar marks. Chat bubbles tighten one bottom corner to 4px on the speaker's side. Chart bars round only their tops.

Borders are 1px solid in `line`; chart gridlines are dashed. The recurring silhouette is the triangle: the two-tone logo mark, the pyramid with one face per answer part, and the outlined prism in the opening. Beams and rays are smooth curves with non-scaling strokes.

## Components

Quiet and exact: thin borders, solid fills, state shown by the accent.

### Buttons
- **Primary:** accent fill, on-accent text, 600 weight, 8px radius, 48px minimum height. On the landing page it lifts and glows on hover and settles on press.
- **Quiet:** card fill, 1px line border, 600 weight at body size, 40 to 44px minimum height.
- **Text link:** 600 weight with a 2px accent underline that draws from the left on hover.
- **Focus:** a 2px accent outline offset 2px, on every focusable element.
- **Disabled:** either an outlined button with muted text, or the accent button at 60% opacity; both take the not-allowed cursor and are accompanied by a sentence saying why.

### Segmented control
A soft track with a line border and 4px padding. Segments are 600 weight; hover turns the text accent; the pressed segment is filled with the accent.

### Theme switch
A pill holding sun and moon drawings, with a round accent thumb that slides between them. The new theme opens in a circle from the switch (600ms); with reduced motion it changes at once.

### Cards / Containers
- **Corner Style:** 12px.
- **Background:** card, with a 1px line border. The results panel is the same shape in soft.
- **Shadow Strategy:** none; see Elevation & Depth.
- **Internal Padding:** 16px for tiles, 20px for cards.
- **Metric tile:** muted label above a large tabular number.

### Validation indicator
A compact badge: drawn tick and bold text in check green on its soft ground, with a muted sentence underneath that states what the check covers and what it does not.

### Inputs / Fields
The composer is a soft, line-bordered, 12px box holding a borderless textarea, a hidden but present label, a short note and the submit button. The caret is the accent.

### File control, errors and preview
A full-width quiet button opens the file picker, with a muted note beneath naming the formats, the limit and where the copy goes. While a file is read the button is disabled and the note names the file. A failure appears under it as a line-bordered card: a bold sentence naming the file, then the reason in muted text, with no error hue. A loaded file shows its columns in a compact table (name, type, share of missing values) and its first rows in a scrolling table with a sticky muted header, right-aligned numbers and missing values written as a muted "null".

With no file loaded the results panel holds the file control, then a bordered, labelled example: the landing page's scripted answer, looping, with an "Example" chip (ink fill, as the value chip) and a sentence saying it comes from the demo file and is not the person's data. Along the bottom are four bordered slots naming the parts every answer will have. The example is removed the moment a file opens, shows one still frame under reduced motion, and never appears as the answer to a typed question.

### Navigation
The wordmark (drawn triangle and lowercase "prism") links home. The headers are unboxed rows: wordmark left, theme switch right, and on the landing page a quiet button to the workspace, hidden below 640px.

### Data rows and tables
Column rows pair a name with a muted type, with a card fill on hover. Tables are full width with line rules, muted column headings, right-aligned numbers and a soft row hover. Landing ledger rows nudge 6px right on hover.

### Charts
Solid bars in series order with a dark-on-light or light-on-dark value chip above each, dashed gridlines and a labelled axis. Share is a ring with the total in its centre and a legend listing each name and percentage. Bars brighten on hover.

In the workspace, charts are interactive Plotly figures, each in its own card under its title, themed from the colour tokens and redrawn when the theme changes: series colours, dashed `line` gridlines, `ink` text, transparent background. The correlation heatmap runs from `muted` at -1 through `card` at 0 to `accent` at +1, with the value written in each cell.

### Chat
The user's message is an accent bubble aligned right; the reply is a soft bubble aligned left that holds the finding and says the full answer is in the results panel. A failure is the same line-bordered error card used for files. The composer is enabled once a file is loaded; Enter sends and Shift+Enter adds a line; its note says what is sent to the model provider. Before a file is open it is enabled too, but a typed question only gets a reply that says a file must be opened first, with an accent "Open a file" button and one quiet button per example question that replays that scripted example in the results panel; its note says nothing typed is sent anywhere. The landing preview shows a disabled composer and a bulleted list of example follow-ups.

### Answer
Above the file preview: the question in muted text; the finding, set as a headline only when the model wrote it (otherwise a smaller notice); any charts; the result tables; then a method card, with the query in a collapsed block, beside the check card. A passed check uses the check badge; "No rows returned" and "Query did not run" use a neutral bordered badge.

### Database connection
A collapsed "Connect a database" control at the foot of the data column. The connection string field is masked. A connected database lists its tables, each opening to its columns and types.

### The prism figure
The landing signature. A line carries a mono question into a spinning four-faced pyramid; four rays in series colours run to four rows. Choosing a part by pointer, tap or keyboard unfolds the pyramid, raises that part as a larger small pyramid, thickens its ray and opens its row while the others dim to 35%. Escape or leaving with the mouse closes it.

### The opening
Shown once when arriving at the workspace from a landing link: the question becomes light, passes through an outlined prism, and each ray lands on the empty workspace slot it names, which is revealed through a hole in the backdrop and outlined in its series colour. It lasts about three seconds, has a skip button and Escape, shows a thin progress line, and does not play under reduced motion.

### Motion
Entrances ease out on `cubic-bezier(0.22, 1, 0.36, 1)`: rise, wipe, slide and grow, staggered in order of reading. Landing sections animate once when scrolled into view, and content is visible if that never happens.

## Do's and Don'ts

### Do:
- **Do** use the role tokens so both themes follow, and check any new pairing in both.
- **Do** keep the finding largest in the workspace, with its method, query and check on the same surface.
- **Do** assign series colours in order and name every mark in text.
- **Do** label examples and unavailable controls in plain words beside them.
- **Do** separate surfaces with tone and a 1px line.
- **Do** put new animation behind `prefers-reduced-motion: no-preference`, and leave content readable without it.
- **Do** draw icons and marks as inline SVG.

### Don't:
- **Don't** use check green for anything but a check result, or word it as more verification than was performed.
- **Don't** add neutral drop shadows or lift workspace panels; light is accent-tinted and has a reason.
- **Don't** set workspace text in Newsreader.
- **Don't** add hues outside a theme's family for data; extend meaning with labels and order.
- **Don't** carry the landing page's glows, serif headlines or section spacing into the workspace.
