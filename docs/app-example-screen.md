# The workspace before a file is open

Requested by the user, 16-17 Dec 2026.

## What it does

- **Results panel, no file open.** The file controls stay at the top ("Load a file", then the
  database and big-Parquet forms). Below the file button sits a bordered, labelled **Example**:
  the landing page's scripted preview (the same `Workspace` component and `SCENES` data), looping
  on the same clock. The four answer-part slots stay at the bottom, where the opening's rays land.
- **Labelled.** An "Example" chip, a sentence ("Scripted, from the demo file retail_sales.csv. It is
  not your data, and it goes away when you open a file."), and the preview's own line
  "Example, not a live answer." beside the question.
- **Stops the moment a file opens.** The example and its clock live in one component (`NoFile` in
  `Panels.tsx`) that is replaced by the real results and chat as soon as a chat has a dataset.
- **Reduced motion.** `useDemo` already shows one finished frame and never ticks; that is reused.
  Replaying a scene under reduced motion shows its finished frame. It also already pauses its ticks
  while the tab is hidden, and on hover.
- **Chat, no file open.** The question box works. A typed question gets a reply that says no file is
  open and nothing can be answered, an "Open a file" button (opens the file picker), and one button per
  example question. Clicking one replays that scene in the example screen from its start and adds a
  note in the chat ("Replaying the example ... It uses a demo file, not yours."). Example numbers are
  never put in the chat. Nothing typed is sent to the backend or a model; the box's note says so.

## Components changed

| File | Change |
|---|---|
| `frontend/src/demo.ts` | `Clock` gains `show(index)`, which restarts a scene (or shows its finished frame under reduced motion) |
| `frontend/src/components/Workspace.tsx` | `embedded` prop: no frame or landmark of its own |
| `frontend/src/components/EmptyWorkspace.tsx` | holds the labelled example; takes the clock and the upload input ref |
| `frontend/src/components/NoFileChat.tsx` (new) | the chat before a file is open, and its reply |
| `frontend/src/components/Panels.tsx` | `NoFile` owns the clock; `LiveChat` is rendered only with a dataset |
| `frontend/src/components/FileUpload.tsx` | optional `inputRef`, so the chat can open the picker |
| `frontend/src/components/ChatShell.tsx` | `submitOnEnter` moved here from `LiveChat` so both chats share it; `ReplyBubble` is a `div` (it now holds buttons and a list) |
| `frontend/src/components/LiveChat.tsx` | uses `submitOnEnter` |
| `frontend/src/Landing.tsx` | one sentence: "The workspace opens with a scripted example." |
| `DESIGN.md` | the empty-workspace and chat paragraphs |
| `frontend/src/components/emptyWorkspace.test.tsx` (new) | vitest render tests |

## Decisions

- Only the **two scenes that exist** are offered as clickable examples. The other follow-up ideas on
  the landing page ("Find clusters...") have no scripted scene, so a button for them could not replay
  anything. The request said 3 to 4; see "Needs the user's yes".
- The example is shown **below the file button**, not first, so the main action stays visible and the
  example is still above the fold at 1500x950.
- Replay continues the loop afterwards (the next scene follows after about 15 s); it does not freeze.
- The vitest tests run in Node with `react-dom/server`: there is no jsdom in `node_modules`, and
  `npm install` was not run. They render first frames, so click behaviour and "hidden once a file
  opens" are not covered by vitest. Both were checked in headless Edge (below).
- The tests are in `frontend/src/components/emptyWorkspace.test.tsx`, next to the Studio tests, so the
  default `vitest run` picks them up (moved there by the coordinator: in `frontend/tests/` they were
  outside vitest's `include` and never ran; vitest is in `package.json` on `main`).

## Checked in headless Edge

Against a Vite dev server from the worktree on port 5199, with the file-upload requests answered by
a stand-in (nothing written to `.prism/`): example loops and is labelled; the headline appears after
about 5 s; a typed question gets the "no file is open" reply with no example numbers; each example
button replays its scene and adds the chat note; the "Open a file" button opens the picker; with
reduced motion the finished frame is there at once and does not change; opening a file removes the
example and the chip, and the chat becomes the real one ("Ask about your file"); dark and light
themes; 760 px wide layout.

## Replaces

CLAUDE.md: "`/app` starts completely empty (user's choice, 6 Dec 2026); the example data in
`frontend/src/example.ts` appears only on the landing page." This request supersedes it: the example
data now also appears in the workspace while no file is open. DESIGN.md's matching sentence ("No
example data appears there.") is updated.

## Needs the user's yes

1. **Test tooling.** Add `vitest` to `devDependencies` (5.1.2 is already in `node_modules`, not in
   `package.json`), a `"test": "vitest run"` script, and a CI step. This needs `npm install -D vitest`
   to update `package-lock.json`, which was not run here.
2. **More clickable examples.** Offering 3 to 4 needs two more scripted scenes computed from
   `data/retail_sales.csv`. Adding them to `SCENES` would also lengthen the landing page's loop, so
   they were not added.
3. **Dead branches.** `LiveChat` is now always given a dataset, so its "no dataset" branches (disabled
   box, "Load a file first.") are unreachable. They were left in place.
4. **Layout alternative.** Put the example first and the file controls below it, if the example should
   be the first thing seen.
