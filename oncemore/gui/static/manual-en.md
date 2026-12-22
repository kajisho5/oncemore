# oncemore Help

oncemore makes DVDs and Blu-ray discs with menus from your videos and
pictures: you lay out the menus, link their buttons to titles, chapters and
other menus, check the disc with an on-screen remote, and build a disc image,
a folder, a burned disc or a web version. Everything here works without an
internet connection, but **Help > Check for Updates…**, which asks GitHub for
the latest version when you press **Check** and can download it (the zip for
your Mac, to Downloads, checked against its SHA-256; you replace the app),
and, if you turned it on, one check when the app starts (at most once a day;
the app asks once whether you want it, and **Preferences › Updates** changes
it).

Press **F1** anywhere in the app to open the part of this help about what you
are working on. **Help > Keyboard shortcuts** (or **?**) lists every key.
**Help > What do you want to do?** (⇧F1) takes you to the place where a
task is done: see [What do you want to do?](#guide).

## Getting started {#start}

1. **File > New project…** chooses a folder and a name. In the New Project
   dialog, the *Authoring mode* is DVD or Blu-ray: what Build and Check
   project make (the disc's Properties change it later). *Create sample
   project* gives you a small working disc to look around in; or start
   empty. *Player test disc* makes a disc for trying a set-top player:
   every title says what you should see and hear, and TEST-CHECKLIST.md in
   the project folder lists what to press and what should happen. Build it,
   burn it and follow the list.
2. Drop your video files onto the window (or **File > Import as > Import
   files…**). They appear in the **Project** panel.
3. Make a title from a video: select it and choose *Add as title*, or
   **Timeline > New title from a video…**. Add chapters where scenes start.
4. Make a menu: **Menu > New menu…** starts from a blank page or a template.
   Add buttons and link each one to a title, a chapter or another menu.
5. Press **Try the disc (Project Preview)** (⇧Space) to play the disc with an on-screen remote.
6. **File > Check project** estimates the size and lists problems; **File >
   Build** writes the disc.

Everything you change is saved by itself in `project.oncemore.json` in the
project folder. Undo (⌘Z / Ctrl+Z) goes back step by step.

## What do you want to do? {#guide}

**Help > What do you want to do?** (⇧F1) lists tasks by what you want to
do (add videos, make chapters from a list of names or where a jingle
plays, change where thumbnails are taken, make a chapter menu and choose
how many chapters a page shows, change the look of the menu of names, link
a button, add sound tracks and subtitles, preview, check). Each says where
it is done, in the app's own words, and pressing it takes you there: the
dialog opens, or the setting is shown in Properties and lit for a moment.
When the task needs a title, a recording or a menu's button, the one open
is used, else the last one opened, else the first that fits. The search
field narrows the list.

The **Writing out the disc** tab is a chart: from what you want to make
(DVD, Blu-ray, the web version, MP4, AVCHD, or a disc image you already
have) to how (a disc image, a folder, a disc burned now, several copies).
Press a box to follow its branch; a box at the end takes you there: the
Build panel with the format and the output already chosen, or **File >
Burn disc image…** (with *Copies* ticked for several copies).

## The workspace {#workspace}

The window follows the classic disc authoring layout:

* the **menu bar** (File, Edit, Object, Menu, Timeline, View, Window, Help)
  and, under it, the **Tools** strip (selection, rotate, text, zoom, new
  button, new rectangle, Photoshop, Preview), the **Workspace** menu and a
  search field;
* on the left, **Project · Menus · Timelines · Build**;
* in the middle, **Monitor · Menu Viewer · Flowchart**, with the
  **Timeline** across the bottom;
* on the right, **Properties** and **Library · Layers**.

Panels are resized by dragging their edges. **Window > Workspace** switches
between the default layout, the flowchart, the Project Preview and the build
layout (⌥⇧1 to ⌥⇧4); *Reset workspace* puts every panel back. The **Window**
menu brings any panel to the front.

**Edit > Preferences…** sets the language (English or Japanese), the
brightness, the light or dark theme, the skin (*Modern* or *Classic*: mid-grey
panels and amber timecode) and where the media cache lives.

## Projects and saving {#projects}

A project is a folder: `project.oncemore.json` (the disc's description),
`media/` (your files), `output/` (built discs) and `exports/` (frames,
menus and subtitles you save as files).

* **File > Open project…** and **Open recent project** switch projects;
  **Save as…** copies the whole project folder to a new place and opens the
  copy.
* **From the Finder** (the Mac app): a project folder whose name ends in
  `.oncemore` (`Wedding.oncemore`) shows as one document, and a double-click
  opens it; *Show Package Contents* opens it as a folder. Any project folder,
  or its `project.oncemore.json`, opens when dropped on the Dock icon.
* **Backups**: before a save replaces the project file, the version it
  replaces is kept in `.oncemore-backup/` (at most every five minutes, the
  last 30). **File > Revert to a saved version…** goes back to one of them;
  Undo returns to where you were.
* **When a save fails** (a full disk, a folder that went away), a red bar
  at the top says so and stays until a save succeeds; Build, Check and
  Transcode wait for it. When the project was changed somewhere else since
  this window read it (another window, another tool), the bar offers
  *Reload* or *Save this window's version*; the version on disk is backed up
  before it is replaced.
* **File > Project settings…** shows the disc's settings: its name, the TV
  standard (NTSC or PAL), the aspect ratio, the authoring mode (DVD or
  Blu-ray), the disc size and the video bitrate (on a Blu-ray: BD-25 / BD-50
  and the 1080 / 720 picture), the disc font, the layer break, first play, what the remote's Title key opens, and how
  subtitles look.
* **File > Show project folder** opens the folder in the Finder or the file
  manager.
* **File > Save project as template…** keeps the project's shape for the
  next disc like it (next year's show, the same venue): the menus with
  copies of their pictures, fonts and music, the disc settings and the
  titles' settings. Recordings, chapters, subtitles and the menus a list of
  names made are not kept.
* **File > New project…** > **Create from template** starts a project from
  one. Its titles are empty slots: drop the recording on the dashed frame in
  the monitor. A project with an empty slot is not built.
* The same list starts with the **built-in presets**, for the discs people
  often make: a recital or stage show (DVD), a wedding or event (Blu-ray), a
  concert with high-fidelity sound (uncompressed 24-bit LPCM, on a Blu-ray or a
  DVD) and home movies or a slideshow (DVD). Each comes with its menu,
  chapter menu, colours and sound settings; the line under the list says
  what it holds. The name, standard and aspect you chose above are used.
  Presets cannot be renamed or deleted.
* **File > Import from template…** brings parts of a template into the open
  project: its menus (ticked at first), its disc settings, its titles'
  settings. A menu whose name is taken is added as `top-2` and so on; the
  project's recordings, chapters and subtitles are not touched. The dialog
  lists what it adds and renames before OK, and Undo takes it all back.
* Rename and delete project templates under **Project templates** in the
  Library.
* **Copy and paste between projects**: **Edit > Copy** of a menu, a title
  or the objects of a menu also puts it on the system clipboard; **Edit >
  Paste** in another project's window brings it in. The pictures, fonts,
  music and subtitles they use are copied into that project's `media/`; a
  title's recording is linked there, not copied. A name the project has is
  changed (`main` becomes `main-2`, its links follow), a link to something
  the project does not have becomes *stop*, and one Undo takes the paste
  back. A playlist comes with the titles it plays; its items follow their
  new names.

## Assets {#assets}

Videos, sounds, pictures, subtitle files and Photoshop files are the
project's assets; they live in `media/`.

* Drop files onto the window, or use **File > Import as**: *Import files…*,
  *Menu…* (a picture or a layered Photoshop file becomes a menu),
  *Timeline…* (a video becomes a title), *Slideshow…* (pictures become a
  slideshow) and *Pop-up menu…* (Blu-ray).
* An imported file is copied into `media/`. A recording too big to copy:
  **File > Import as > Link a recording…** keeps it where it is and puts a
  link to it in `media/` (marked ⇢ in the Project panel). The project then
  needs the file there: a copy of the project folder, or the project on
  another Mac, does not carry it (find it again with **Locate asset…**).
  Linking a file again after it was moved replaces its broken link (a file
  in `media/` is never replaced).
* **File > Replace asset…** points every use of one file to another. It is
  also how a missing file is found again: **Locate asset…** offers the
  missing ones first.
* **File > Interpret footage…** sets a title's aspect ratio and how its
  picture is scanned (progressive, interlaced, film with pulldown, or
  telecined film to recover).
* **Edit > Edit original** opens an asset in the program your system uses
  for it.

## Titles {#titles}

A title is a video the disc plays: one file, several clips joined
together, or a slideshow.

* Select a title to see it in the **Monitor** and its tracks in the
  **Timeline**: the picture, its chapters, its sound tracks with their
  waveforms and its subtitles.
* **▶ Play** (Space) plays it; the first time a small preview copy is made.
  Drag the playhead in the ruler, or use ← / → for a frame, Home / End, and
  PgUp / PgDn for the previous and next chapter.
* In **Properties**: the title's name, what happens when it ends (its *When it
  ends*: a menu, another title, the last menu, stop…), the menu the
  remote's Menu key opens, and the remote keys it turns off.
* **File > Transcode > Transcode settings…**: the title's video bitrate (or
  a share of the disc's), its sound (AC-3, LPCM, or DTS copied as it is,
  DTS-HD kept whole on a Blu-ray; stereo or 5.1), or using a disc-ready video as it is.
* **Transcode**: titles are encoded when the disc is built, or ahead of time
  with **File > Transcode > Transcode this title now** or *Transcode all
  titles now*; the build then reuses them. A filled dot next to a title in
  the Project panel means it is transcoded.
* **Multi-angle titles** (Properties > Angles, DVD and Blu-ray): other videos
  of the same scene, switched with the remote's Angle key. A DVD changes
  angle without a break, a Blu-ray with a short one. A Blu-ray title with
  angles cannot have a pop-up menu. An AVCHD card leaves angles out; the
  web version plays each angle as a video of its own (the A key switches).
  The timeline shows each angle's video under the title's picture and the
  flowchart how many angles a title has. A button's link *Angle n* picks
  the angle titles play in (a camera choice on a menu: it stays on the
  menu); a title with fewer angles plays its first. On a Blu-ray such a
  button does nothing (its buttons cannot change angle; the remote's Angle
  key does).

### Chapters {#chapters}

* **◆ Add chapter here** (or `*`) puts a chapter at the playhead. A chapter
  already within half a second of it is kept as it is.
* **Timeline > Add chapter points at intervals…**: a chapter every so many
  minutes or seconds, replacing the chapters or adding to them.
* **Timeline > Add chapter points at scene changes…**: finds the cuts in the
  picture (sensitivity low, medium or high), at least so many seconds apart.
* **Timeline > Add chapters from a list of names…**: for a stage show
  filmed in one take (a dance recital). Write (or paste, or open from Excel
  or CSV) the names in the order of the show; an act starts after each
  pause (so many seconds quieter than so many dB), or where the same music
  plays before every act (the attack video): choose its sound or video
  file, or take it from this recording (play to where it starts, press
  **Playhead**, and say how many seconds it lasts). **Find** shows where each chapter falls; **OK** puts the chapters
  with their names in the title and makes a menu `program` with a button a
  name. **Save an Excel template** writes the list to fill in to the
  project's exports folder and says where under the button. **The menu's
  look** shows page 1 of the menu with the names as they are. Closing the
  dialog stops the reading of the recording. Afterwards drag a chapter mark
  (its line or its label, with the mouse or a finger) to move it (its
  name and its button go with it); a click on it moves the playhead there; adding or removing chapters in between
  shifts the buttons after it, so find again with another list or setting
  instead.
  Tick **No menu of names** to put in only the chapters and their names: no
  menu `program` is made, and first play and the title's *When it ends* stay as
  they are (it starts ticked on a title with a chapter menu of its own).
  **Skip at the start** and **Skip at the end** (0 to 900 s each) keep the
  announcements before the curtain from counting as acts, and **Start before
  the sound** (0 to 10 s) says how long before the act's sound each chapter
  starts. Before **OK** the dialog lists what else changes, such as the
  chapters it replaces.
  Tick **No attack** under the name of an act the jingle does not play
  before (an opening, a finale): it is left out of the count and gets no
  chapter, so add one by hand after **OK**. When the jingle also plays before
  the first act, tick **The first name is at the first play of the jingle**:
  the part before the first play stays a chapter with no name and no button.
  **Choose a file…** picks the jingle's file from any folder (it is added to
  the project's media).
* **Timeline > Import chapter markers from the source**: the chapter markers
  an MP4, MOV or MKV file carries, with their names.
* **Timeline > Import chapters from a file…** (or **Import…** beside
  Chapters): a chapter list from another tool, as `HH:MM:SS.mmm name` lines,
  `CHAPTER01=` text or Matroska XML; it replaces the title's chapters, each on
  the frame its time falls on. **Export chapters to a file…** (**Export…**)
  writes them in any of the three forms to `exports/`.
* **Timeline > Clear all chapter points** removes them.
* Each chapter can have a name and a **poster frame** (the picture its
  button shows): **Timeline > Set poster frame at playhead**, or ⌘⌥-drag
  from a chapter mark. **View > Show chapter names** shows the names on the
  timeline.

### Sound and subtitles {#audio-subtitles}

* **Timeline > Add audio track…** adds another sound track: another stream of
  the same file, or another file. Each track has a language; track *n* has
  the same language on every title.
* **Timeline > Add subtitle track…** and **Import subtitles…** add subtitles
  from SubRip (`.srt`), WebVTT (`.vtt`), ASS / SSA or a text script (`.txt`,
  with timecodes, or with picture files for image subtitles).
* Under the timeline, **Subtitles** edits the cues: start, end, text, top or
  bottom. *+ Cue at the playhead* times a new one from where you are.
* A subtitle track marked *default* is shown when the title starts; without
  one, a Blu-ray starts with subtitles off and a DVD leaves it to the player's
  language setting.
* **Timeline > Export subtitles** saves a track as SubRip or a text script
  in `exports/`.
* The first time the editor rewrites a subtitle file you imported, the file
  as it was is kept beside it (`name.srt.bak`).
* A video shot upright on a phone (one that carries a rotation) is shown
  the right way up, with bars at the sides, or filling the frame when the
  title's fit is *Fill*.
* A phone's **HDR** video (HLG or PQ) is tone-mapped to SDR, so it does not
  look washed out on the disc (the title's *Tone-map HDR to SDR*, on).
* **Sound out of step, or too quiet**: in the title's Properties, *Sound
  delay* moves the sound against the picture (positive: later, -2000 to
  2000 ms; chapters and subtitles stay); *Loudness* brings the title to
  -23 LUFS (for a disc) or -16 LUFS (for the web), measured first; *Volume*
  adds -20 to 20 dB. When either raises the sound, a limiter keeps its peaks
  under -1 dBFS (in step with the picture); the check says when a volume
  after the loudness would have passed full scale. A title without sound
  is warned about if it has these settings. Not for sound copied as it is.
* **24-bit sound in LPCM**: with *Codec* LPCM, *LPCM bits* on Auto keeps a
  24-bit (or 20-bit) recording at 24 bits on a Blu-ray or a DVD; 16 or 24
  sets it. When 24-bit sound would keep the titles from fitting, or (on a
  DVD, with several tracks) leave the picture too little of the disc's
  rate, Auto writes 16 bits and the check says so. Sound brought to fewer bits is dithered (*Dither*: Triangular by
  default, Triangular high-passed, Shibata noise shaping, or None to round),
  never cut off; a 16-bit recording left as it is is written exactly.

### Titles made of clips {#clips}

Under a title's picture, *Add a clip…* joins more videos and still pictures
into the same title: parts of files (in and out points), in any order, of
different sizes, frame rates and sound (or none). A picture is shown for the
seconds you set, whole (*Fit*, with bars around) or filling the frame (*Fill*, the edges cropped). Every clip
starts a chapter unless you set chapters yourself. Clips, like slides and
playlist items, are put in another order by dragging them.

### Start and end, and files joined {#trim}

A recital recording often has minutes of empty stage before and after the
show. Under a title's picture, **Set start here** and **Set end here** keep
only the part between them (or type the times; **Keep all** takes them
away; **Timeline > Set start at playhead / Set end at playhead** do the
same). The monitor still shows the whole recording, with the part left out
shaded on its timeline and in the Timeline panel. Chapters, buttons and
subtitles keep the recording's times; the ones outside the kept part are
named under the buttons and are dropped when the disc is built. Only the
kept part is encoded. On a title made of clips the two buttons set the in or
out point of the clip at the playhead.

A show recorded as several files (a camera that splits at 4 GB, a break)
becomes one title with **Join files into one title**: ⌘-click (Ctrl-click)
the videos in the Project panel in the order they play, then press the
button in Properties (or **Timeline > Join files into one title**). Before
OK it says which files have another picture size or frame rate (they are
converted to the title's) or no sound; ▲ there moves a file earlier. Each
file starts a chapter.

### Buttons over a title {#title-buttons}

A title can have buttons over its picture (DVD): areas the viewer selects
with the arrow keys and presses with OK while the title plays, each from a
start to an end, such as a "skip intro" over the opening or "next episode"
over the credits. Draw what they look like into the video; the disc lights
the area in the *Selected colour* when one is selected and the *Activated
colour* when it is pressed.

* In **Properties > Buttons over the title**, **+ Button** adds one at the
  playhead. Set its link (a menu, a title or chapter, play all, a playlist,
  the last menu, stop, or a sound or subtitle track, which switches and the
  title plays on), when it appears and goes (⏱ takes the playhead; an
  empty *To* is the end of the title), and where it is.
* On the picture, the buttons shown at the playhead are boxes: drag one to
  move it, its corner to resize it. Under the picture, a bar marks when
  each button shows.
* The arrow keys go to the nearest button that way, as on a menu. A link
  to a menu can be come back from with Resume, as from the Menu key.
* The times buttons appear or go are at least a second apart, and from
  chapters. A title with buttons over it cannot have subtitles yet; a
  Blu-ray build stops on them, and the web version plays the title without them.

### Slideshows {#slideshows}

**Timeline > New slideshow** (or *+ Slideshow* in the Project panel, or
**File > Import as > Slideshow…**) turns pictures into a title.

* Set each picture's duration and the order (drag to move), the change
  between pictures (cross-fade, wipes, slides… or cuts), a slow zoom (*pan &
  zoom*), how pictures of another shape are shown (*Fit* or *Fill*) and the
  music.
* *Fit the pictures to the music* makes the slideshow last exactly as long as
  its music.
* *Advance by hand* holds each picture until the viewer presses Next or Play.
* **Render the slideshow & play** (or **File > Render > Slideshows**) shows it as it will
  be on the disc. Every picture starts a chapter.

## Menus {#menus}

A menu is a picture with buttons. Select a menu to edit it in the **Menu
Viewer**.

* **Menu > New menu…** starts blank or from a template (classic, banner,
  minimal, setup, or one of *My templates*). **Menu > Create chapter
  index…** makes a title's chapter menu, six chapters a page, with their
  names and poster frames.
  In a title's properties, the settings of the generated chapter menu (how
  many a page, the label size, 2 or more, **Labels under the
  pictures**, untick it for larger pictures without labels;
  **How the selected chapter is shown**: frames (automatic, every label's as high, or
  each fitted to its label), the label changing colour with no frame, or a
  line under the picture with no frame; without labels, a frame round the
  picture or the line, the choices for labels saying they need them) sit
  under its checkbox and are used once it is ticked.
* **Menu > Add button**, **Add text**, **Add rectangle** and **Add picture…**
  add objects; so do the Tools strip and its keys (T: click where the text
  goes).
* The background is a picture, a video (a *motion menu*) or a colour; a
  menu can have music. Drop a picture onto the menu with Alt (⌥) to make it
  the background, a sound to make it the music.
* **Menu > Add new page** spreads a menu's buttons over pages, turned with
  buttons to the next, previous or a given page.
* **Menu > Set as default button** chooses the button that is selected when
  the menu opens. **Set as first play** makes the menu the first thing the
  disc shows.
* **Menu > Save menu as template…** keeps the menu (with its pictures, fonts
  and music) in your template library for any project; **Save menu as file**
  saves its picture in `exports/`.
* A menu can wait for a while and then go on by itself (Properties: loop
  count or time-out, and its *When it ends*); a motion menu repeats from its
  loop point.
* **Hold the picture** (Properties) plays a menu once and then keeps its
  last picture on the screen, buttons working, until the viewer acts,
  instead of looping it. A menu with video or music plays through (a
  fade-in too) and stops on its last frame; a menu with nothing that moves
  is held at once. With a loop count it holds for the menu's length each
  time. It does not go with a loop point or a fade-out (that would hold a
  black picture). DVD, Blu-ray and the web version (§219, §221).
* On a DVD, **Return key goes to** chooses the menu the remote's Return key
  opens from this one (a chapter menu's way back to the top menu, say). A
  Blu-ray's Return key cannot be given a menu: give the menu a back button.
* A 16:9 DVD menu's highlights are written for the wide picture and again
  for the letterboxed one a 4:3 TV shows, so they stay on the buttons there
  too, for up to 18 buttons on a page. A page with more keeps one set, which
  a 4:3 TV shows off the buttons; *Check project* warns about it.

### A menu of names or a chapter menu {#names-or-chapters}

Both let the viewer choose an act or a chapter to play. **You do not need
both.**

* **Menu of names** (`program`, `program-2`...): a list of names and *PLAY
  ALL*. **Add chapters from a list of names…** makes it by itself. Good for
  many acts chosen from a list of words.
* **Chapter menu** ("Chapters (title) 1/5"...): thumbnails with the chapters'
  names, made with the generated chapter menu in the title's properties. Good
  for choosing by the picture.

With a chapter menu with thumbnails you can delete the menu of names. The
chapters and their names stay.

1. If **When the disc starts** in the disc's properties is `program`, choose
   your top menu or the chapter menu instead.
2. Do the same for **When it ends** and **Menu key opens** in the title's
   properties.
3. Right-click `program` in the Project panel and choose **Delete**; then the
   pages from `program-2` on. Before deleting, oncemore lists the links that
   would become *Stop*. If a button of your own menu is there, cancel, change
   its link and delete again. **Edit > Undo** brings a menu back.
4. **Check project** finds buttons and menus left with nowhere to go.

Next time, tick **No menu of names** in the dialog of the list of names, and
`program` is not made.

### Objects on a menu {#menu-objects}

* Click to select; Shift-click (or ⌘-click) or a box dragged around objects
  selects several. ⌘A selects all.
* Drag to move; Shift-drag moves in a straight line, Alt (⌥)-drag leaves a
  copy, and holding ⌘ / Ctrl while dragging turns snapping off. The arrow keys
  move by a pixel, with Shift by 10. ⌘D duplicates.
* A selected rectangle or picture has handles to resize it (Shift keeps the
  proportions, Alt resizes from the centre); a text or button has corner
  handles that scale its type.
* **Object > Align**, **Distribute** and **Arrange** line objects up, space
  them evenly and change which is in front (⌘[ / ⌘] / ⇧⌘[ / ⇧⌘]). One object
  alone aligns to the safe area.
* **Object > Rotate**, **Flip horizontal** and **Flip vertical** turn and
  mirror texts, buttons, rectangles and pictures; the R tool rotates by
  dragging around the centre.
* A title or chapter button's **thumbnail** (its Properties > Thumbnail)
  can be cut to a **Shape**: rounded corners, an ellipse, or a picture whose
  opaque part shows it (still thumbnails), as the menu shows.
* **Comes in** (a text's or picture's Properties): the object comes in once,
  from a time into the menu over a time, moving from a distance away (a
  picture also growing from smaller) and fading in, to where it is on the
  menu. The menu becomes a motion menu; put its loop point after the
  animation to play it once. The menu editor shows the objects at rest.
* **Adjust** (a picture's Properties, and the menu's for its background
  picture or video): crop a part of it (left, top, width and height in
  percent), and set its brightness, contrast and saturation. The menu shows
  it as the disc will; **Reset** puts it back.
* **Object > Drop shadow and stroke…** adds a shadow and an outline.
  **Convert to button** and **Convert to object** change what an object is.
* Double-click a text or a button's words to type them in place (Esc ends
  it). Ctrl + right click (⌘-Control-click on a Mac) lists the objects under
  the pointer, to pick one that is covered.
* Text: font, size, colour, outline, shadow, bold, italic, letter spacing,
  kerning, and several lines aligned left, centred or right. **My styles**
  in the Library saves a look under a name for any project.
* **Layers**: the eye switches an object off; it stays in the project but is
  not on the disc.
* **View**: zoom (+ / −, ⌘0 fits), the safe area, snapping, guides (⌘; shows
  them, *New guide…* adds one), and *Show button routing*.

### Button highlights and colours {#highlights}

When the viewer moves to a button it lights up in the *Selected colour*;
when they press OK it shows the *Activated colour*. *Highlight* is the
shape that lights up.

* A button's **Highlight** (Properties): its own pixels (the letters, or a
  picture's opaque pixels), a frame, a line under it, or a rectangle or
  ellipse drawn on the menu. A highlight picture can replace it.
* **Menu > Edit menu colour set…**: the Normal colour (buttons while not
  selected, optional), the Selected and the Activated colour, each with its
  opacity.
* **View > Show highlights** shows every button as the disc will in the
  Normal, Selected or Activated state; **View > Show the menu as on the disc** renders the
  menu exactly as the disc will show it, with the buttons' hit areas.
* Buttons whose areas overlap are outlined in red: the remote could not tell
  them apart, so **Check project** lists them and a disc cannot be built
  until they are moved apart.

### Menus from Photoshop {#photoshop}

**File > Import Photoshop design…** (or a layered `.psd` dropped onto the
window) makes a menu from a layered design. Layer groups named `(+) Name`
are buttons; inside them `(=1)` layers are their highlights and `(%)`
layers where a title or chapter thumbnail goes; everything else is the
background. Buttons named like *Play*, *Play all*, *Scene 3* or a title's
name are linked by themselves; check the rest. Top-level groups named
`(page) Name` are the menu's pages (from the top of the Layers panel, shown
or hidden): their artwork and buttons are on that page, buttons named
*Next* and *Prev* turn the page, and the rest is on every page.

**Edit > Edit menu in Photoshop** opens the menu's file; when it is saved
there, the Menu Viewer offers to import it again, keeping every button's link.

## Links and navigation {#links}

Every button, every title's end and the disc's first play has a *link*:
where the disc goes next.

* Choose a button's link in Properties, or with **Menu > Set link…** (⌘L).
  A link can be a title, a chapter, a playlist, *Play all titles*, another
  menu (on a chosen button), *Return to the last menu*, *Resume* (the title
  the Menu key left, from where it was), a sound or subtitle track, or *Stop*.
* **Pick whip**: drag the ◎ next to a link to a title, menu or playlist in
  the Project panel or the flowchart.
* Drag a title, menu, playlist or chapter onto a button to link it, or onto
  an empty part of the menu to add a button for it. A video dropped onto a
  menu makes a title and a button that plays it.
* **Routing**: the remote's arrow keys move between buttons by themselves.
  *Show button routing* draws where each key goes (solid: set by you,
  dashed: automatic); drag an arrow onto another button to send that key
  there.
* A button can play a short clip before it goes (a **link transition**), and
  can change where the title it starts goes when it ends (*When it ends (override)*).
* **Remote keys**: a title or menu can turn off keys (for example a notice
  that cannot be skipped). What the **Title** key opens is a disc setting;
  what the **Menu** key opens is set for each title.

### Navigation scripts {#scripts}

For what a link alone cannot do (count presses, remember a choice, pick a
title at random, ask a pass code), write a few lines of navigation in the
disc's Properties, under *Navigation scripts* (DVD only). **+ Script** adds
one; then choose *Script: <name>* as the link of a menu's or a title's
button, a menu's time-out, or the end of a title or playlist.

* `$name` is a variable: 0 when the disc starts, kept until a script
  changes it (0 to 65535).
* `play <link>;` goes somewhere, as a button would: `play menu:main;`,
  `play title:t1;`, `play chapter:t1:3;`, `play playlist:best;`, `play
  playall;`, `play stop;`, `play audio:2;`, `play subtitle:off;`.
* `if ($n >= 2) { … } else { … }`, `$n += 1;`, `$r = random(3);` (1 to 3).
* `audio`, `subtitle`, `angle` and `button` are the player's own values (as
  dvdauthor reads them: the button is its number × 1024).
* `audio_language`, `subtitle_language`, `menu_language` (compare with
  `'ja'`, `'en'` …), `region` and `s0` to `s23` are the player's settings:
  a script reads them and cannot change them.
* Every way through a script ends with a `play` that goes somewhere.

Example (the second press plays the film): `$n += 1; if ($n >= 2) { $n = 0; play title:film; } else play menu:main;`

Under the text the app says which variables the script uses and where it can
go, or what is wrong. Preview runs scripts and shows the variables; the
flowchart draws a line to each place a script can go. A Blu-ray and the web
version have no scripts.

## Playlists {#playlists}

**Timeline > New playlist** plays titles, chapters or ranges of chapters one
after another, in order, shuffled or at random (shuffled and random play on
a Blu-ray and in the web version; a DVD plays them in order). **New chapter
playlist…** makes one that plays a title's chapters one after another (each
an item you can reorder or remove). Link a button to the playlist to play it.

## Pop-up menus (Blu-ray) {#popups}

On a Blu-ray, a title's Menu-key menu becomes its pop-up menu: the remote's
Pop-up Menu key shows its buttons over the playing picture. **File > Import
as > Pop-up menu…** makes one from a picture or a Photoshop file. A pop-up
menu shows what lies inside each button's area; texts and pictures elsewhere
on the menu, and its background, are left out.

## Flowchart {#flowchart}

The **Flowchart** shows the whole disc: first play, menus, titles, playlists
and every link between them (buttons, *When it ends*, time-outs, the Menu and
Title keys).

* Boxes a viewer can never reach, and menus they cannot leave, are outlined
  in red. Items nothing leads to sit in a *Not used* row at the bottom.
* Click a box to edit it. Drag from one item to another to link them; a
  title, menu or playlist dragged in from the Project panel links by where
  it lands.
* Hold Alt (⌥ on a Mac) and drag a box to move it. A plain drag stays the
  link, so moving takes the key. The project keeps where the box goes, also
  when the item is renamed; **Edit > Undo** puts it back, and **Reset
  layout** above the chart places every box automatically again.

## Project Preview {#preview}

**Try the disc (Project Preview)** (⇧Space, or **File > Try the disc (Project Preview)**) plays the disc with an on-screen
remote before anything is encoded: arrows, OK, Menu, Title, previous and
next chapter, play to the end, and letting a menu time out. Menus are shown
exactly as on the disc with their real highlights; titles show their
chapters' first frames. It follows the same navigation rules as the built
disc.

In a title with buttons over it, *Time in the title* under the picture
moves through the title: the buttons shown then answer the arrows, OK and
the number keys.

In a title with angles, ANGLE on the remote (or A) goes to the next angle:
the picture is that angle's video, and the status says which angle of how
many plays.

Keys: the arrow keys and Enter; 1–9 press that button; Home is the Title
key, Insert the Menu key; A the Angle key; End plays to the end; Space plays; ⌘← / ⌘→ go to
the previous or next chapter. *Insert disc again* starts over; ✕ closes the
preview.

## Checking and building {#build}

The **Build** panel (next to Project) checks and builds the disc.

* **File > Check project** estimates the size and lists problems before
  anything is encoded: missing files, links that lead nowhere, overlapping
  buttons, characters the font does not have. The *bit budget* shows the
  whole disc and, for each title, its length, video and audio rates and the
  space it takes; under it, the planned rates over the show (each title as
  wide as it lasts and as high as its rate, chapters ticked).
* **File > Build** writes a **DVD** or **Blu-ray** as a disc image (`.iso`),
  a folder (`VIDEO_TS` or `BDMV`) or a burned disc, or the **Web (HTML5)**
  version, or **MP4 to share** (one MP4 per title, or the whole show in one,
  with its chapters), into `output/` (the Output folder in Build, or the
  disc's Properties, chooses another), with progress.
* **Burn speed** (Build, when the output is a disc, and Burn disc image):
  *Automatic* leaves it to the writer; a lower speed such as 4× is often more
  reliable on cheap blanks.
* A dual-layer DVD (DVD-9) has a **layer break**: the chapter where the
  second layer starts (the first one past the middle unless you choose).
* **File > DVD-ROM content…** adds files to the disc beside the video, for
  computers.
* Rebuilding is fast: encoded titles and menus are kept in the media cache
  and reused when nothing about them changed.
  The cache holds at most 50 GB per project (Preferences > Media cache, or
  `oncemore cache --limit GB`; 0 keeps everything): after a job, the encodes
  used longest ago are removed until it is under the limit.
* **The drive** (Output: DVD disc, and **File > Burn disc image…**): the
  list shows the writers the Mac reports (↻ looks again); *Other* takes a
  device typed by hand.
* **Cancel** (beside Build while it runs, and beside a transcode in the
  status bar) stops a build, a transcode or a burn after asking. The titles
  already encoded stay in the cache and are used next time; the image or
  folder being written is removed, and the one made before stays as it was.
  A burn stopped half way leaves a disc that is probably unusable.
* While a job runs, the time gone by is shown and, once the encoding has
  got far enough to tell (about 5 % or 20 seconds), *about N min left*. The
  estimate follows the encoding of the titles; writing the image and
  burning come after it. A burn shows how far it has got when the writer
  says so, else *Burning…* and the time gone by.
* Before a build or a transcode starts, the free space is checked: the
  titles still to encode (in the media cache) and the folder and image
  (in `output/`), as the bit budget estimates them. When a disk has less
  than that, the build stops at once and says how much is needed and how
  much is free; with less than 10 % to spare it warns. Importing a file
  checks the space for it too.
* While a job runs the Mac does not go to sleep by itself, and quitting or
  closing the window asks first. When the job ends in the background, a
  notification says so (allow notifications for Oncemore in System Settings)
  and the Dock icon shows a badge.

### Many copies of one disc {#copies}

Build the disc image once (Output: Disc image), then burn it as many times
as you need:

1. **File > Burn disc image…** and choose the `.iso` (the chooser opens on
   `output/`). It shows the image's size and whether it is a DVD or a
   Blu-ray.
2. Insert a blank disc and press **Burn**. The writer ejects the disc when
   it is done.
3. Press **Burn another copy**, insert the next blank disc and press OK.
   The dialog counts the copies; if one fails it says why and offers
   **Try again** with a new blank disc. An image too big for its kind of
   disc is refused before anything is written.

Nothing is built again. In the Terminal the same is
`hdiutil burn <path>.iso` on a Mac (once per disc), or
`oncemore burn <path>.iso --copies 10`, which waits for the next blank disc
between copies.

* **Every disc is checked.** On a Mac the writer reads each disc back
  after writing it and compares it with the image (`hdiutil burn` does
  this unless told `-noverifyburn`, which oncemore never passes). The dialog
  then says *The writer read the whole disc back after writing it, and it
  matches the image*; a disc that does not match fails with *did not read
  back correctly* and should be thrown away. The writer does not say which
  part did not match.
* **Test write** (laser off): the whole burn rehearsed with this disc,
  writer and speed, nothing written; the disc is still blank after it and
  no copy is counted. DVD-R blanks allow it; DVD+R and BD-R blanks usually
  do not, and the writer says so. In the Terminal: `oncemore burn x.iso
  --test`.
* **Several writers at once:** when the Mac reports more than one writer,
  tick the others under **Also burn on**. The image is burned on all of
  them at the same time, each with its own progress, result and **Cancel**,
  and its own log (`output/burn-<writer>.log`). This is the one exception
  to "one job at a time": only burns of an image, each on a writer of its
  own. In the Terminal: `--device A --device B`.
* **The next copy by itself:** tick *Burn the next copy by itself once a
  blank disc is in* and set **Copies**. After each disc the writer ejects
  it; put in the next blank disc and the burn starts without OK (oncemore
  tries every few seconds for up to 30 minutes, then stops and says there
  is no blank disc). In the Terminal: `--copies 20 --auto`.
* **Start at** (Build, and Burn disc image): a time of day (today, or
  tomorrow if it has gone by). The job waits for it as the one job
  running: keep the app open, the Mac does not sleep meanwhile, and
  **Cancel** stops the wait. A build uses the project as it is saved when
  you press Build. In the Terminal: `--at 22:30` on `burn`, `iso` and
  `build`.

### A case insert and a disc label {#print}

**File > Print files > Case insert (PDF)** or **Disc label (PDF)** writes a
PDF into `exports/` at its real size: the insert of a DVD case (a Blu-ray
case for a Blu-ray project), with the first menu's picture and the disc's
name on the front, the titles and their named chapters on the back and the
name on the spine; and the disc's label, 120 mm across, with the edge and
the hole drawn to cut along. Print it at **actual size** (100 %), not fit
to page. The text uses the menus' font, so Japanese prints as it shows.

### A disc read back {#import-disc}

When a disc's recordings are lost, **File > Import from disc…** takes its
titles back: choose its VIDEO_TS folder, the disc's folder or a DVD image
(.iso). The disc's titles are listed with their length and chapters; tick
the ones to take and press **Import**. Each is copied into
`media/<disc>/` and added as a title with its chapters, in one step that
Undo takes back. A picture the disc takes as it is is used without
encoding again, so the disc made again looks and sounds the same. The
disc's menus and subtitles are not taken.

## Blu-ray {#bluray}

A project is made for a Blu-ray when its *Authoring mode* is Blu-ray (New
Project, or the disc's Properties); Build and Check project then make a
Blu-ray, and the Build panel can still make the other. Titles are encoded in
HD (1920 × 1080, or 1280 × 720 when the Picture setting says 720p);
subtitles become Blu-ray subtitle streams with smooth edges; menus are drawn
at HD size with highlights in any colour and opacity; Play All and playlists
work as on the DVD, and a title's Menu-key menu becomes its pop-up menu.
Angles go on too, but changing angle has a short break (on a DVD it has
none). The disc size (BD-25 or BD-50) caps the video rate so the titles fit.
Buttons over a title, closed captions and navigation scripts are DVD-only:
in a project made for a Blu-ray their settings say so.

### AVCHD: an SD card or a USB stick {#avchd}

The Blu-ray for a memory card, in the layout camcorders use, is made in the
Terminal: `oncemore build <project> -o card/ --format avchd` writes
`card/PRIVATE/AVCHD/BDMV`; copy the `PRIVATE` folder to the card. `oncemore
validate <project> --format avchd` checks the project for it first.

## The web version {#web}

**File > Build > Web (HTML5)…** writes a folder a browser plays as the disc:
the menus with their buttons and highlights (arrow keys, Enter, the mouse
and the number keys), every title with its chapters and subtitles, and the
disc's links. Open `index.html` from the folder, or put the folder on any web
server. A browser plays the first sound track and shows text subtitles only.
A title's angles are an MP4 each: the A key (or Angle under the picture)
goes to the next one at the same moment.
A menu with **Hold the picture** plays once and holds there too, as on a DVD,
with a loop count for the menu's length each time (§221).

## Keyboard shortcuts {#shortcuts}

**Help > Keyboard shortcuts** (or **?**) lists every key with what it does.
On a Mac ⌘ is the Command key; elsewhere use Ctrl. A tool key (V, R, T, Z)
held down chooses that tool only while it is held.

Without a mouse: Tab reaches the menu bar and every panel. On the menu bar,
Enter or ↓ opens a menu; ↑ / ↓ (Home / End) go through its commands, → opens
a submenu (← closes it) or the next menu, Enter runs the command and Esc
closes the menu. The Project panel's list is one stop of Tab: focus goes to
the chosen row, ↑ / ↓ choose the item above or below (from the panel's tabs
too), Home / End the first and last, Enter opens it and Delete or Backspace
deletes it (after asking). Shift+F10, or the ContextMenu key, opens the
right-click menu of the row with focus, the Project panel's chosen row or
the menu's chosen object, under it; ↑ / ↓, Home / End and Enter work in it
and Esc closes it. Esc closes a dialog, and focus goes back to where it was
before the dialog opened.

## Menu reference {#reference}

Every command of the menu bar, with its shortcut:

<!-- menu-reference -->

## When something goes wrong {#trouble}

* **A file is missing**: the Project panel lists it first; **File > Locate
  asset…** points the project to it again.
* **Buttons overlap**: move them apart until the red outline goes; Check
  project names them.
* **There is a menu `program` you did not make**: it is the list made from a
  list of names. [A menu of names or a chapter menu](#names-or-chapters) says
  whether you need it and how to delete it.
* **A character is missing from a font**: the build stops instead of drawing
  an empty box. Choose a font that has it for that text (Properties > Font;
  add `.ttf` / `.otf` files to the project to use them).
* **The build needs ffmpeg**: oncemore uses ffmpeg (with libx264 and
  drawtext) to encode. The Mac app carries its own; for the command line and
  the browser app install it (on a Mac: `brew install ffmpeg-full`).
* **A disc does not play in a player**: try the Project Preview first; then
  play the image with VLC. Burn at a low speed on good media (Build's *Burn
  speed*, see [Checking and building](#build)).

## Known limits {#limits}

* Highlights on a DVD have hard edges and one colour for each state (normal,
  selected, activated); a Blu-ray shows the same shapes in any colour and
  opacity.
* Subtitles use one font and size for the whole disc; emoji are not drawn.
* Sound track *n* and subtitle track *n* have one language on the whole disc.
* Buttons over a title are for DVD, and not yet in a title with subtitles.
* There is no copy protection, by design.
