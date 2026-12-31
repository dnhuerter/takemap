# The shared look

How audiomap, papercut, redline and later apps look and behave. Values are in [`macos/web/look.css`](../macos/web/look.css). A new app copies that file and the font, sets `data-module` on its main element and picks from the parts below.

## The idea

In audiomap and redline each view has one coloured sheet, everything around it stays quiet. What sounds or happens in time lies on the sheet: waveform, tracks, calendar. Text, facts and lists lie on the page. The sheet has the shape of the cards on the start screen, so an app is recognized by its colour from the first screen to the last.

## Colour

| | Card | Sheet | On the sheet |
|---|---|---|---|
| audiomap | green `#1f5638` | the same, `#2b774d` in the dark view | cream |
| papercut | yellow `#eab92e` | none | |
| redline | blue `#23479b` | the same | cream |

- Page: `#f3f0e7` with ink `#161614`, swapped in the dark view. Dark is the default.
- papercut has no coloured sheet: the script is the main thing there and already lies on its own page. Everything else here applies to it too.
- A sheet is always dark. A light colour such as yellow glares as a large area.
- Red only marks what needs attention: a passage that leaves the script, a status to check. On a sheet it is `--mark`. Position line, frames and hover are never red.
- What is chosen in a list or in the transcript gets a light tint of the sheet.
- New app: one line in `look.css` with a card colour not used yet.

## Type

Schibsted Grotesk only. Sentence case, no italics, no labels in capitals, no numbering.

- Title 28 to 54 px, weight 700, tight. One per view.
- One sentence below it that says what this is, then short grey lines.
- Section heads 15 px, weight 680. Text 13 to 14 px.
- Times always as `00:02:11`. Tabular figures only where times run or stand in a column.

## Grid

- Three columns on a desktop window: facts and files, the sheet, text. Below 1000 px they stack.
- 20 px between a line and what it separates. 22 px inside a sheet. All boxes in a column share both edges.
- A solid line divides the page, a dashed line divides a sheet.
- Corners: sheet 6 px on top and 28 px below, cards 6 and 36, rows and buttons 6 to 8. No shadows.

## Parts

| Part | Where |
|---|---|
| Card and project menu | `shelf.css`, `shelf.js` |
| Sheet | `.on-sheet`, `.sheet-top`, `.sheet-end` in `look.css` |
| Waveform and tracks | `envelope`, `drawWave`, `drawTracks` in `app.js` |
| Calendar | `calendar.css`, `calendar.js` |
| File row, facts, transcript | `.file`, `#facts`, `.line` in `style.css` |

## Controls

The same in every app.

- Space plays and pauses what is framed. There is no play button.
- A click on a waveform, a track or a word goes to that moment.
- Pinch zooms around the position line, down to single words. Scrolling moves the stretch, the transcript follows. Show all zooms out.
- Arrow keys change the recording, swiping never does.
- `M` mutes a track.
- ← leads back, ↗ opens something outside the view.
