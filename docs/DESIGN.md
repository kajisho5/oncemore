# Design system

How the authoring app looks and is put together. The living version is the
style guide page served by the app itself: open `/styleguide.html` next to
the app's address (e.g. `http://127.0.0.1:PORT/styleguide.html`).

## Principles

1. **Pictures read true.** The workspace is neutral grey in both skins
   (Edit > Preferences: Skin, light theme, Brightness). Menus and video sit
   on black, never on a tinted surface, so colours are judged against what a
   TV shows.
2. **Yellow says two things, and nothing else is yellow.** A *solid yellow
   button* is the one next step: one on the screen at a time, and grey until it
   can be pressed. A *yellow line or wash* is what is chosen, or on. So the
   keyboard's place is a white ring, a warning is orange, and progress, links
   and headings have the text's colour (DECISIONS §495).
3. **Two skins, one layout.** *Modern* (the default, dark until a person
   chooses Light or Auto): near-black panels on a black ground, hair lines, flat
   controls, underlined tabs. *Classic*: the classic disc authoring look with
   1.6's values: mid-grey panels, light fields with dark text, raised
   controls, boxed tabs with grips, blue for what is chosen, amber outline and
   amber timecode. Tokens differ, and the few rules under
   `:root[data-skin="classic"]` or `:root:not([data-skin="classic"])`; the
   parts are shared.
4. **Every kind of object has one colour, everywhere.** Menus are straw,
   titles green, playlists purple, remote-control and system entries blue,
   audio teal, subtitles pink, chapters orange: in the project panel, the
   flowchart, the timeline and the layers panel alike. (Menus were yellow
   before 2.0, and looked chosen everywhere.)
5. **The workspace is the classic one.** The layout (both skins) and the
   Classic skin's palette and controls follow the professional disc
   authoring app people learned on: a menu bar, a Tools
   panel with the Workspace menu, a Project frame (Project · Menus ·
   Timelines · Build) and the viewers (Monitor · Menu Viewer · Flowchart)
   side by side, the Timeline across the bottom of both, Properties and
   Library / Layers in a column on the right; tabs with a grip and a close
   box, light text fields, right-aligned labels. The greys were measured from
   that app's published help. Icons and wording are our own; no names, icons,
   artwork or screenshots of other products are used.
6. **Nothing is hidden behind modes.** Every setting of the selected object
   is in the Properties panel; the editor shows the disc exactly (exact
   preview, simulator) rather than an approximation.
7. **Two languages, same layout.** Every string exists in English and
   Japanese; layouts are checked with the longer of the two.

## Tokens

All values live in `oncemore/gui/static/tokens.css`. Components use the
variables only (a test fails if a stylesheet uses an undefined variable or a
raw hex colour outside the tokens).

| Group | Tokens |
|---|---|
| Surfaces | `--c-bg-0` the ground between frames, `--c-bg-1` panels, `--c-bg-2` tab strips / bars, `--c-bg-3` the wash of a chosen row, `--c-bg-4` a button, `--c-bg-5` a button under the pointer, `--c-hover` a row under the pointer, `--c-surround` around a picture (no tint), `--c-field` text fields, `--c-edge` the edge of a frame, a button, a dialog, `--c-line`, `--c-line-strong`, `--c-etch` (the light side of Classic's engraved lines), `--c-scrim` |
| Text | `--c-text`, `--c-text-2` (labels, hints), `--c-text-field` (in text fields), `--c-text-on-accent`, `--c-text-on-ui`, `--c-text-on-danger` |
| Skin | `--raised`, `--raised-hi` (controls, headers), `--bevel`, `--field-shadow`, `--c-field-border`, `--r-field`, `--foot-h`; `:root[data-skin="classic"]` redefines these and the colours, type sizes, radii and bar heights |
| The next step | `--primary-bg`, `-hover`, `-press`, `-line`, `-text` (one button's; never used by a part directly) |
| What is chosen | `--c-ui` (lines), `--c-bg-3` (washes), `--c-ui-soft`, `--on-bg`, `--on-text`, `--on-shadow` (a tool or a small button that is on), `--c-check` (ticks and sliders: light grey, a setting is not what is being worked on) |
| Working | `--c-focus` (the keyboard: white), `--c-active-panel` (outline of the panel in use), `--c-timecode`, `--c-playhead`, `--c-clip`, `--c-clip-head`, `--c-clip-audio`, `--c-clip-sub`, `--c-clip-text` (timeline clips, in their kind's dark colour) |
| Accent | `--c-accent` (highlight yellow), `--c-accent-2` (activated orange), `--c-accent-text` (the accent as text on panels) |
| Brand | `--brand-highlight`, `--brand-activated`, `--brand-ink`, `--brand-paper` (the logo and its ground; the same in every skin and theme) |
| Status | `--c-success`, `--c-warning`, `--c-danger` |
| Kinds | `--c-kind-menu`, `-title`, `-playlist`, `-remote`, `-audio`, `-subtitle`, `-chapter` |
| Picture | `--c-picture` (black), `--c-on-picture`, `--c-select-line` with `--c-select-edge` either side and `--c-handle` (a chosen object: a white line with a dark edge, as a yellow one would look like the disc's highlight), `--c-guide` (snapping), `--c-menu-guide` (guides placed on a menu), `--c-hit` (hit areas) |
| Type | `--font-ui`, `--font-mono`, `--fs-2xs` 11 / `-xs` 12 / `-sm` 13 / `-md` 14 / `-lg` 15 / `-xl` 18; weights 400, `--fw-med` 500 (a tab, a chosen name), `--fw-strong` 600 (headings, the next step); `--lh` one line, `--lh-text` sentences |
| Headings, fields | `--head-bg`, `--head-text` (a list's columns, a group, Properties), `--label-text`, `--label-w`, `--field-gap` |
| Space | `--sp-1` 2 … `--sp-7` 32 (4 px grid) |
| Shape | `--r-sm` 5, `--r-md` 7, `--r-lg` 10, `--r-field` 6, `--r-pill`, `--shadow-1`, `--shadow-2` (under what floats, nowhere else); `--ctl-h`, `--row-h` 24 px (the least that is easy to press) |
| Workspace | `--gap` (round every frame), `--bar-h`, `--panel-head-h`, `--left-w`, `--right-w`, `--timeline-h`, `--splitter` (the three sizes follow the splitters and are remembered per browser) |
| Motion | `--dur-fast` 120 ms, `--dur-med` 200 ms, `--dur-flash` ("here"). What opens over the work appears; nothing slides. With reduced motion the first two are 0 and what flashes stays lit, still |

The light theme (`:root[data-theme="light"]`) redefines the colour tokens
only; sizes and spacing never change between themes. Its greys follow
Brightness through `--ui-l`: darker by as much as the dark ones, lighter by
a third, for they are near white. Classic has light values of its own
(`:root[data-skin="classic"][data-theme="light"]`, §515).

What is written on a black plate, over a picture or over the whole page, is
`--c-on-picture` in every look: the text colour is dark in Light.

**Contrast** (WCAG 2 AA), in both skins and both themes: text at 4.5:1 or
more on the grounds it is used on, marks that carry meaning (the focus
outline, a field's border or fill, the kind colours) at 3:1. The pairs are
listed in `tests/test_gui.py` (`TestDesignSystem.test_contrast`), which
fails when a token change breaks one; the pairs 2.0 added are asked of Modern,
dark and light (Classic keeps its mid grey). Where one hue cannot serve two
grounds, it gets a second token: `--c-accent-text` for the accent as text
(the Light theme's yellow is too pale to read), `--c-text-on-danger` for
text on the danger colour. One known exception: on Classic's mid-grey
panels no blue carries white text and also stands 3:1 off the panel, so
there `--c-ui` only has to carry its text (Classic's tabs are boxed, so
the underline is not what tells them apart).

## A new control: which classes it takes

A new part of the app gives its controls these classes and colours nothing
itself. `test_yellow_says_chosen_or_next` fails for a new yellow rule in
`app.css` until it is in the test's list with its reason, and `test_targets`
for a button too small to press.

| It is | It takes | It looks |
|---|---|---|
| the answer of a dialog | `button.primary` in `.dlg-buttons` (or `.actions`), last, at the right; `disabled` until it can be pressed | solid yellow |
| the next step anywhere else | nothing: the assistant (`.as-line`), a job's question (`.job-ask`), a chapter being edited (`.ch-edit`), the first file of an empty project (`.open-list`) and Build (`button.build-go`) have it, and `app.css` keeps all but one quiet | solid yellow |
| the main button of a panel or a section | `button.primary`, anywhere else | a stronger grey: quiet by itself |
| any other button | `button`; `.small` in a row or beside a field | grey |
| one that deletes | `.danger` | red words |
| a sign alone | `<button class="small" title="…" aria-label="…">${ICONS.name}</button>` | an icon in the text's colour |
| on / off, one of a few | `.on` with `aria-pressed`, or `.seg > button.on` | yellow words on the wash |
| a setting | `<label><input type="checkbox"> …</label>`; the sentence hangs beside the tick by itself | light grey tick |
| a field in Properties | `label.field > span + input`, or `div.field` when it has more than one control; `.frow` for a row of its own | the name right-aligned in `--label-w`, quieter than what is in it |
| settings that belong together | `fieldset.group > legend` | a filled section with its name over it |
| a row that can be chosen | `.layer-row(.selected)`, `.nav-item(.active)`; a new list: the same two properties, `background: var(--c-bg-3)` and `box-shadow: inset 2px 0 0 var(--c-ui)`, and `color: var(--c-text)` | a yellow bar and a wash |
| a row under the pointer | `background: var(--c-hover)` | a shade lighter |
| words that explain | `.hint` | grey, 1.5 lines apart |
| a warning, a fault, all well | `.warn`, `.err`, or `--c-warning`, `--c-danger`, `--c-success`, always with a sign or a word | orange, red, green |
| a dialog | `.dialog` with `.dlg-title`, `.dlg-page`, `.dlg-buttons` (`openModal`) | |
| something a drag can fall on | `.drop-on` or `.reorder-to` | a yellow line where it will go |

* **Icons** are `ICONS` in `app.js`: a 16-unit grid, lines of 1.4 with round
  ends, `currentColor`; filled only for play, pause, steps and small dots. A new
  one is drawn the same way with `svg()`. No letter and no emoji is used as a
  button's sign: each system draws those in its own way. (The remote's keys keep
  theirs: they are what is printed on one.)
* **States** come with the classes; do not write them again:

| | Rest | Pointer | Pressed | Keyboard | Disabled |
|---|---|---|---|---|---|
| the next step | `--primary-bg` | `--primary-hover` | `--primary-press` | white ring, a gap | grey: no yellow until it can be pressed |
| a button | `--c-bg-4` | `--c-bg-5` | `--c-bg-2` | white ring | dimmed |
| a tool, a toggle | – | `--c-bg-4` | – | white ring | dimmed |
| a row | – | `--c-hover` | – | white ring inside | – |

## Brand

* **The mark** is a disc whose rim turns into a loop arrow: play it once
  more. The rim's end and the arrowhead's corners are round. `--brand-highlight` (the DVD highlight yellow) on `--brand-ink`,
  never on a light ground (it does not reach 3:1 there); on light grounds
  use the app icon, which carries its own tile.
* **The wordmark** is `oncemore`, always lower case, set in Outfit SemiBold
  (SIL Open Font License) with -0.01 em tracking and converted to outlines:
  `--brand-paper` on dark grounds, `--brand-ink` on light ones. The app
  itself never loads Outfit; its interface uses the system font.
* **Files**: `docs/images/logo/` (mark, app icon, lockup, the lockup
  without its ground for a black page, wordmarks, and
  `make_logo.py` that draws them; without the font it keeps the word's outlines), `oncemore/gui/static/favicon.svg` and
  `brand-lockup.svg` (served by the app; the New Project dialog shows the
  lockup on `--brand-ink`), `macos/AppIcon.png` (`appicon.svg` at 1024 px,
  the Mac app's icon on macOS 15 and earlier) and `macos/AppIcon.icon` (the
  layered icon of macOS 26 and later, after Apple's Human Interface
  Guidelines: a square `--brand-ink` background the system masks, and the
  mark as its one foreground layer; `make_logo.py --icon`).
* **Rules**: clear space of at least the height of the "o" around the logo;
  the mark at 16 px or more, the lockup at 96 px wide or more; only the four
  brand colours, no gradients, shadows or outlines; the mark is not rotated
  or redrawn. The brand colours are the same in every skin and theme and
  are not used for the interface's own surfaces.

## Workspace anatomy

```
┌ menu bar: File Edit Object Menu Timeline View Window Help (the Mac app: the system menu bar) ┐
├ Tools: ↖ T ⌕ │ ▭ ■ │ PSD ◎ ……………………………………………… Workspace: [Default ▾]  (search) ┤
├ Project · Menus · Timelines · Build ┬ Monitor · Menu: main · Flowchart ┬ Properties ────────┤
│ ▾ [thumb] name                      │                                  │      Timeline      │
│          type, size / length        │   picture on black               │   Name: [……]       │
│ Name ▴        │ Type     │ Duration │                                  │  End action: ◎ [▾] │
│ ▭ Title A     │ Timeline │ 00:00:24 │ Fit▾ ⬚ │ ⏮ ◀| ▶ |▶ ⏭ │ ◆ … 00:00:00.000 ├ Library · Layers ──┤
│ ⇩ ▣ ▤ ≡                       🗑     │                                  │                    │
├ Title A ▾ × ───────────────────────────────────────────────────────────┤                    │
│ Timeline: 00:00:00 │ ruler 00:00 ··· 00:10 ··· 00:20                     │                    │
│ ▣ Video            │ [clip ………………………………]                               │                    │
│ ◆ Chapters         │ 1        2        3                                │                    │
│ ◁ Audio 1          │ [clip ………………………………]                               │                    │
└────────────────────┴───────────────────────────────────────────────────┴────────────────────┘
```

* **Frames and tabs**: each tab strip starts with a grip; the front tab joins
  its panel and has a close box; ≡ on the right is the panel menu. The panel
  you last clicked in has an amber outline.
* **Project** shows a preview of the selection (picture, type, size, length)
  above the list; the bar at the bottom imports files, adds a slideshow, a
  menu or a playlist, and deletes. The search field in the Tools panel
  filters it. Clicking the preview selects the disc (its settings appear in
  Properties).
* **Build** is a panel in the Project frame: Check Project, the format (DVD,
  Blu-ray or the web version; it starts on the project's authoring mode),
  the output (disc image, VIDEO_TS or BDMV folder, or a burned disc),
  settings, disc info and the Build button.
* **Monitor** plays the open timeline: zoom, safe area, ±1 s, frame steps,
  play, chapter navigation with the chapter number, add chapter, timecode.
* **Timeline** stays across the bottom with the last opened timeline, also
  while a menu or the flowchart is in front; "(no Timelines)" until one is
  opened.
* **Flowchart**: the disc first, then cards with each item's picture and
  name; menus list their buttons under an orange band.
* **Project Preview** (File > Preview, ⇧Space) opens in a window of its own.

* **Menu bar**: File, Edit, Object, Menu, Timeline, View, Window, Help, with
  submenus (`.popup.sub`, opened on hover; `▸` in the key column) and ticks
  for what is on (`.check`, `aria-checked`). Every item is a command (app.js
  `COMMANDS`, laid out by `MENUBAR`) that the right-click menus and the
  keyboard shortcuts run too. Inside the Mac app the page hides its own
  menu bar and posts the same list (`window.oncemoreMenuSpec`: labels in the
  page's language, keys, greyed and ticked items) to the app, which makes
  the native menu bar from it; a few items are the app's own (new / open
  project panels, text editing, window items).
* **Folder chooser** (File > New / Open / Save as in a browser): a path field,
  up / home, and the folders in it (`.fb-list > .fb-item`, project folders
  `.is-project` with ◉).
* **Tools panel** (under the menu bar): selection V, rotate R, text T, zoom Z,
  new button, new rectangle, a menu from a Photoshop file, Preview; the
  Workspace menu and the search field on the right.
* **Menu Viewer**: the menu on black with a viewer bar under it (zoom, safe
  area, routing, snapping, normal / selected / activated highlights, exact
  preview).
  Overlapping button areas get a red (danger) outline.
* **Pick whip** (◎, remote blue) next to links in Properties: drag it to a
  project item or a flowchart box; the line follows the pointer and the
  target gets a remote-blue outline. Flowchart boxes link the same way when
  dragged; unused items sit below a dashed line.
* **Menu stage**: *Routing* overlays the remote-control routing (remote
  blue; set by hand: accent, solid; automatic: dashed; wrapping routes arc
  outside the buttons). Project items can be dragged onto a button (link) or
  onto the menu (new linked button).
* **Right-click menus** on titles, menus and playlists in the project panel,
  on files in Media and on elements of the menu stage.
* **Workspaces** (Workspace menu, Window menu, ⌥⇧1–4): Default returns to
  the last edited object; Flowchart, Project Preview and Build bring those
  forward.
* **Project panel**: the disc's objects and the media bin. **Library** tab:
  menu templates, backgrounds from the media, text styles (applied to the
  selected buttons / texts) and Photoshop designs.
* **Timeline** (titles): click the ruler or the picture to move the playhead,
  drag a chapter mark to move it (frame-accurate), click a subtitle to jump
  to it. − / + zoom.
* **Layers** (menus): every element top first, selection shared with the
  stage (shift-click adds), ▲ ▼ reorder, ✕ delete.
* Panels are resized by dragging the splitters; sizes are remembered.

## Components

| Component | Class names |
|---|---|
| Button | `button`, `.primary`, `.danger`, `.small`, `.icon` |
| Field | `label.field > span + input/select`, `.grid2`, `.row`, `.shrink` |
| Panel | `.panel`, `.panel-head` (`.title`, `.crumb`, `.kind-dot`), `.panel-body` |
| Tabs | `.tabs > .tab(.active)` |
| Tools panel, workspace menu | `.toolbar`, `.tools > .tool(.on)`, `.ws-select`, `.search` |
| Frames | `.frame(.active-frame)`, `.tabbar` (`.grip`, `.tab .x`, `.panel-menu`), `.panel-foot .ficon` |
| Properties rows | `#inspector label.field` (label right-aligned, field after it), `fieldset.group`, `.frow > .fl` |
| Monitor | `.monitor`, `.monitor-screen`, `.monitor-bar (.micon, .chnum, .tc-amber)` |
| Dialogs, windows | `.dialog (.dlg-title, .dlg-tabs, .dlg-page, .dlg-buttons)`, `.float-window (.fw-title, .fw-body)` |
| Tree / list rows | `.nav-item(.active)`, `.nav-head`, `.media-item`, `.layer-row(.selected)`, `.layer-group` |
| Library | `.lib-section`, `.lib-grid`, `.lib-item` |
| Timeline | `.tl`, `.tl-row`, `.tl-label`, `.tl-track`, `.tl-ruler`, `.tl-lane`, `.tl-clip.audio/.sub`, `.tl-chapter`, `.tl-playhead` |
| Card, notes | `.card`, `.hint`, `.issues li.warning/.info`, `.pill` |
| Modal | `#modal .modal-card` |
| Menu bar, pop-up menus | `.menubar > button(.open)`, `.popup(.sub) > button(.danger, .has-sub)` with `.check`, `.lbl`, `.key`, `.sep` |
| Menu editor | `.menu-viewer > .tools (button.on, .sep)`, `.viewer-main`, `.viewer-bar (.seg)`, `.overlap` |
| Pick whip | `.whip`, `svg.whip-line`, `.whip-target` |

## Writing

* Sentence case for labels; verbs on buttons ("Import again", "Render & play").
* Say what will happen, not how ("Every picture starts a chapter").
* No names of the classic authoring apps in the interface, the docs or the
  code (outside the README's history paragraph and trademark notice); a
  file format may be named by its program ("a Photoshop file").
* Japanese strings are written for Japanese readers, not translated word by
  word; keep both lists in `app.js` (`I18N.en`, `I18N.ja`) in step — a test
  checks that every key exists in both.
