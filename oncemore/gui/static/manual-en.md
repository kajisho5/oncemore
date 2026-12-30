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
   burn it and follow the list. To open a project you already have, use
   *Open project…* or one of the names at the top of this dialog; *Back* (or
   Esc) returns to the project you came from.
2. Drop your video files onto the window (or **File > Import as > Import
   files…**). They appear in the **Project** panel.
3. Make a title from a video: double-click it, or drag it onto the Monitor
   or the Timeline. (*Add as title* in Properties and **Timeline > New title
   from a video…** do the same.) Add chapters where scenes start.
4. Make a menu: **Menu > New menu…** starts from a blank page or a template.
   Add buttons and link each one to a title, a chapter or another menu.
5. Press **Try the disc (Project Preview)** (⇧Space) to play the disc with an on-screen remote.
6. **File > Check project** estimates the size and lists problems; **File >
   Build** writes the disc.

**File > Quick disc…** does all of this in one go: drop the recordings and
choose DVD or Blu-ray, and it makes a project with a title for each file,
chapters, chapter menus and a top menu, then builds the disc. It begins with
the name and the settings of the New Project dialog. Files you drop later are
added, and × takes one out. The project is an ordinary one afterwards.

Everything you change is saved by itself in `project.oncemore.json` in the
project folder. Undo (⌘Z / Ctrl+Z) goes back step by step.

## Assistant {#assistant}

The **Assistant** is a line under the tools, always there. It says what to do next, or what is wrong with the
links, with buttons that repair it.

* **More** opens four things: what a viewer meets in order once the disc goes in, every problem found, what is
  often done on this screen, and a search of the questions. It looks in [Questions and answers](#faq) and the
  rest of this help.
* **Add a button**: a menu nothing opens gets a button on the disc's first menu.
* **Open it with the Menu key**: the remote's Menu key opens it while its title plays.
* **Keep only the pictures**, **Keep only the names**: when a title has two menus for choosing a chapter, one of them
  stays. What led to the other opens the one you keep ([A menu of names or a chapter menu](#names-or-chapters)).
* **Do without it**: the menu is taken off the disc. The chapters stay.
* **Choose bright pictures**: shown when chapters start in the dark and their pictures on the menu are black. The first
  bright picture in each of them becomes its thumbnail. Thumbnails you chose stay.
* **Show them as they are now**: shown when a chapter menu was converted to ordinary menus and a chapter's name or
  thumbnail is another one now than on its button. The buttons keep their places and look.
* **Leave it**: for what you did on purpose. It is not said again until it changes.

**Undo** takes any of them back. **×** puts the assistant away; **Help > Assistant** brings it back. It uses no
network and no AI: it looks at the project and this help only.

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
(DVD, Blu-ray, 4K Blu-ray, the web version, MP4, AVCHD, or a disc image you already
have) to how (a disc image, a folder, a disc burned now, several copies).
Press a box to follow its branch; a box at the end takes you there: the
Build panel with the format and the output already chosen, or **File >
Burn a finished disc…** (with *Copies* ticked for several copies).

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

**To change something you see, press it.** The disc's name, a title's name and
video under the Monitor, the timeline's time, track names and sounds, the
number of a chapter, Build's output folder and others lead to where they are
changed. The picture with ▶ over the project's list plays the title chosen.

The dialogs do the same: a line of the problems the check found leads to where it
is put right, and the time of a chapter found shows the picture there. A greyed
button of a dialog says beside it what it waits for, and one of a panel says it
when the pointer is held over it. So does a grey command of the menu bar.

A dialog begins in its first field, and Enter does what its yellow button does.
Only a disc is never burned by Enter: press the button for that.

Panels are resized by dragging their edges. **Window > Workspace** switches
between the default layout, the flowchart, the Project Preview and the build
layout (⌥⇧1 to ⌥⇧4); *Reset workspace* puts every panel back. The **Window**
menu brings any panel to the front.

**What is yellow.** A solid yellow button is the next step; there is one at a time,
and it is grey until it can be pressed. A yellow line or a faint yellow ground is
what you have chosen. A white ring is where the keyboard is.

**Edit > Preferences…** sets the language (English or Japanese), the
brightness, the theme (*Dark*, *Light*, or *Auto*, as the Mac or system has it),
the skin (*Modern* or *Classic*: mid-grey panels, amber timecode and lower rows)
and where the media cache lives. What you type there counts as soon as you leave
the field or press Enter; what cannot be used is said under the field.

## Projects and saving {#projects}

A project is a folder: `project.oncemore.json` (the disc's description),
`media/` (your files), `output/` (built discs) and `exports/` (frames,
menus and subtitles you save as files). `removed/` holds files you took out of
the project. Two more are hidden in the Finder: `.oncemore-cache/` (encoded
titles and menus, made again when needed) and `.oncemore-backup/`.

* **File > Open project…** and **Open recent project** switch projects (in the
  list, ◉ marks a project: a click chooses it, a double-click opens it);
  **Save as…** copies the whole project folder to a new place and opens the
  copy; built discs, the cache and the backups are not copied, and a linked
  recording stays a link. The new folder must be outside this project, with
  nothing in it yet.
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
  names made are not kept. When there is one of the same name, oncemore asks
  whether to replace it.
* **File > New project…** > **Create from template** starts a project from
  one. Its titles are empty slots: open one and drop the recording on the
  dashed frame in the monitor, from the Finder or from the Project panel's
  list. A project with an empty slot is not built. The dialog shows the mode,
  standard and aspect the template was made with; change them there if this
  disc is to be another.
* The same list starts with the **built-in presets** for the authoring mode you
  chose, for the discs people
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
  slideshow) and *Pop-up menu…* (Blu-ray). A kind of file that cannot be used
  is said, with what to do: save a photo or a PDF page as JPEG or PNG, take a
  disc image in with **File > Import from disc…**, drop the files in a folder
  instead of the folder.
* **Drag a file from the list to where you want it.** On the Monitor, a video
  becomes a title (or opens the title it is), a sound becomes music of the open
  title from the playhead on, and subtitles become its track. A picture is laid
  over the title. On an open slideshow, pictures become slides and sound its
  music. For the Timeline see [Titles](#titles), for a menu [Menus](#menus).
* **Choose several files** with ⌘-click (Ctrl), or Shift-click for all between
  two; with the list in use, **Edit > Select all** (⌘A) takes every file it
  shows.
* An imported file is copied into `media/`. A recording too big to copy:
  **File > Import as > Link a recording…** keeps it where it is and puts a
  link to it in `media/` (marked ⇢ in the Project panel). The project then
  needs the file there: a copy of the project folder, or the project on
  another Mac, does not carry it (find it again with **Locate asset…**).
  Linking a file again after it was moved replaces its broken link (a file
  in `media/` is never replaced).
* **File > Replace asset…** lets you replace selected uses or every use of a file. It is
  also how a missing file is found again: **Locate asset…** offers the
  missing ones first.
* **Remove from project** (right-click a file in the Project panel) and **File >
  Remove unused files…** take files the project does not use out of `media/`.
  They are moved to `removed/` in the project folder, not deleted. **Edit >
  Undo** puts them back; later, drop the file from `removed/` onto the window.
  Of a linked recording only the link is taken out. A file in use is refused:
  replace it first.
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
  Drag the playhead in the ruler (or its line anywhere in the timeline), or use
  ← / → for a frame, Home / End, and PgUp / PgDn for the previous and next
  chapter (the status bar says so when there is none). A time typed into the clock under the picture goes there.
* **Files dropped on a title** go into it, from a folder or from the Project
  panel. On a slideshow, pictures go in where you drop them, and a sound becomes
  its music. A title without a recording takes the video. On any other title, drop
  them on its **Timeline**: subtitles become tracks, a list of
  chapters becomes its chapters, and videos and pictures are joined after its
  own. A sound becomes music that begins where you drop it. To make it an audio
  track, such as another language, drop it on the row of the title's own sound;
  on the row of the voices it becomes a voice. The place that takes them is outlined while you hold them, and **Edit >
  Undo** takes them out again.
* **The order of the titles** is their order in the Project panel: drag a
  title to another place there (menus and playlists too). A list sorted by one
  of its heads has an arrow at that head: click it until the arrow is gone
  first.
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
* To move a chapter, drag its mark in the timeline or over the slider under the
  picture, or type its time in the list of chapters below the picture. It
  stays between the chapters beside it.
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
  name and its button go with it); a click on it moves the playhead there; when you add or remove a
  chapter in between, the other buttons keep their own chapters. A chapter you
  add gets no button in the menu `program`, and the button of one you remove
  plays the chapter before it, so for another number of acts find again with
  another list or setting. A DVD title holds 99 chapters, a Blu-ray title 999;
  a list holds 99 names.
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
  An **EDL** with the markers of a DaVinci Resolve timeline is read there too:
  choose the marker colours that become chapters. The times in an EDL are the
  timeline's timecodes, so the box shows the timecode the video starts with,
  from the video's file when it has one, for you to correct.
* **File > Use from DaVinci Resolve…** puts **oncemore** into DaVinci Resolve's
  own menu. It was tried in Studio; people report that such scripts run in the
  free version too, which is not tried yet. Chosen there (Workspace > Scripts
  > oncemore), it renders the open timeline with the settings of the Deliver
  page, makes a chapter at each marker of the timeline, and opens the result as
  a new project in `Movies/oncemore`. A project made before is left as it is.
* **Timeline > Clear all chapter points** removes them.
* Each chapter can have a name and a **Thumbnail** (the picture its
  button shows, also known as a poster frame): **Timeline > Use the playhead's frame as the thumbnail**, **Thumbnail** beside
  the chapter under the title's picture, a click on the chapter in the chapter menu's picture,
  or ⌘⌥-drag from a chapter mark.
  Without one, the picture is taken 1 second after the chapter starts
  (**Thumbnail offset (s)** in the disc's properties changes it). **View > Show chapter names** shows the names on the
  timeline.

### Sound and subtitles {#audio-subtitles}

* **Timeline > Add audio track…** adds another sound track: another stream of
  the same file, or another file. **+ Track** in Properties takes the next sound
  of the same file, with the language the file gives for it. Each track has a language; track *n* has
  the same language on every title.
* **Timeline > Add subtitle track…** and **Import subtitles…** add subtitles
  from SubRip (`.srt`), WebVTT (`.vtt`), ASS / SSA or a text script (`.txt`,
  with timecodes, or with picture files for image subtitles).
* Under the title's picture, **Subtitle cues** edits the subtitles: start, end,
  text, top or bottom. *+ Cue at the playhead* times a new one from where you
  are. The subtitle at the playhead is shown over the picture (its letters may
  look a little different on the disc). Double-click a subtitle in the timeline
  to go to its words.
* A change of a subtitle is written to its file at once, and **Edit > Undo**
  takes it back. A disc shows one subtitle at a time: a second one cannot
  start where one starts already, and two in a file you import that start
  together are shown as one.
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
* The **colours** of an HD video that does not say which it has (many
  screen recordings and exports) are taken as a player takes them. Before
  2.0 they came out a little off; a disc built again has the right ones.
* A phone's **HDR** video (HLG or PQ) is tone-mapped to SDR, so it does not
  look washed out on the disc (the title's *Tone-map HDR to SDR*, on).
* **Sound out of step, or too quiet**: in the title's Properties, *Sound
  delay* moves the sound against the picture (positive: later, in
  ms; chapters and subtitles stay); *Loudness* brings the title to
  -23 LUFS (for a disc) or -16 LUFS (for the web), measured first; *Volume*
  adds or takes away dB (more than 20 is rarely wanted). When either raises the sound, a limiter keeps its peaks
  under -1 dBFS (in step with the picture); the check says when a volume
  after the loudness would have passed full scale. A title without sound
  is warned about if it has these settings. Not for sound copied as it is.
* **How loud a title is, in numbers**: *Measure how loud it is* in the title's
  Properties gives the loudness of the file's sound (LUFS), its highest peak
  and its range, and how loud it will be on the disc. *Make it -23 LUFS* sets
  it there. A long file takes a while to measure; it can be stopped.
* **The titles beside each other**: **Timeline > Compare how loud the titles
  are…** measures every title and lists them. One that is 3 or more quieter or
  louder than the others is marked. *Make them all -23 LUFS* evens out the
  whole disc. To change just one, press its name: its *Loudness* opens.
* **24-bit sound in LPCM**: with *Codec* LPCM, *LPCM bits* on Auto keeps a
  24-bit (or 20-bit) recording at 24 bits on a Blu-ray or a DVD; 16 or 24
  sets it. When 24-bit sound would keep the titles from fitting, or (on a
  DVD, with several tracks) leave the picture too little of the disc's
  rate, Auto writes 16 bits and the check says so. Sound brought to fewer bits is dithered (*Dither*: Triangular by
  default, Triangular high-passed, Shibata noise shaping, or None to round),
  never cut off; a 16-bit recording left as it is is written exactly.

### Music and your voice {#music-voice}

The timeline's last row, *Add*, has the buttons for music and voices. What you add gets a row of its own above it.
A slideshow has them too.

- **Music.** *Add music…*, or drag a sound file onto the timeline. Drag the song to move it, drag an
  edge to shorten it, and drag the right edge past its end to repeat it. The line across it is its volume; the round
  handles at its upper corners fade it in and out. *Match the speech* makes it as loud as the title's own sound.
- **It steps back where somebody speaks.** oncemore finds those places by itself and shows them as dips in the line.
  Drag an edge of a dip to change it, double-click it to take it away, or double-click the line to add one. *Step back*
  in Properties says how far the song goes down; with Option held, a dip is dragged for that place alone.
- **Your voice.** Put the playhead where you want to begin and press *Record your voice…*, then *Record*. The title
  plays from there while you speak. Use headphones if you want to hear it, or its sound is recorded too. *Record
  again* replaces what you just said. The first time, your Mac asks whether oncemore may use the microphone.
  A voice recorded elsewhere comes in with *Import a voice…*.
- **The title's own sound** has its volume, *Mute* and *Less noise* in Properties, under *Music and voice*. Less
  noise is for steady noise such as hiss or a fan; wind, coughs and echoes stay. In a title made of clips, each clip
  can have its own.
- **Fades.** *Fade the title in and out* in Properties, or the round handles at both ends of the *Video* row. Choose there
  whether the picture, the sound or both fade.

*Use for other titles…* gives the noise setting, the volume and the fades to any titles you tick. The Monitor plays the title as it will be on the
disc; *As recorded* lets you compare. Until the title's loudness is measured, the Monitor says so.
Music and voices cannot be added to a title whose sound is copied as it is.

### Titles made of clips {#clips}

Under a title's picture, *Add a clip…* joins more videos and still pictures
into the same title: parts of files (in and out points), in any order, of
different sizes, frame rates and sound (or none). A picture is shown for the
seconds you set, whole (*Fit*, with bars around) or filling the frame (*Fill*, the edges cropped). Every clip
starts a chapter unless you set chapters yourself. Clips, like slides and
playlist items, are put in another order by dragging them. Videos and pictures
dropped on the title's timeline are added at the end. A title made from a sound
takes no clips: a picture dropped on its timeline is what it shows.

Music, voices, texts and pictures over the title stay at their times when you
move, shorten or take out a clip, and so they do in a slideshow. When something
else is under them now, oncemore asks you to check where they are.

### Start and end, and files joined {#trim}

A recital recording often has minutes of empty stage before and after the
show. Under a title's picture, **Set start here** and **Set end here** keep
only the part between them (or type the times; **Keep all** takes them
away; **Timeline > Set start at playhead / Set end at playhead** do the
same). They are below what a small window shows of the Monitor: **Start and
end** in the title's Properties, which also says what is kept now, and
**Timeline > Start and End…** go there. The monitor still shows the whole recording, with the part left out
shaded on its timeline and in the Timeline panel. Chapters, buttons and
subtitles keep the recording's times; the ones outside the kept part are
named under the buttons and are dropped when the disc is built. Only the
kept part is encoded. On a title made of clips the two buttons set the in or
out point of the clip at the playhead. A title with more than one sound track,
with angles, or with sound or video copied as it is cannot have a start or an
end: they are grey then, and the words under them say what to take out
first. In a title that has a start or an end, those are grey instead.

A show recorded as several files (a camera that splits at 4 GB, a break)
becomes one title with **Join files into one title**: ⌘-click (Ctrl-click)
the videos in the Project panel in the order they play, then press the
button in Properties (or **Timeline > Join files into one title**). Before
OK it says which files have another picture size or frame rate (they are
converted to the title's) or no sound; ▲ there moves a file earlier. Each
file starts a chapter.

### The picture of a title, and text over it {#title-picture}

Under a title's picture in the Monitor:

* **Adjust picture** shows the title's *Adjust picture* settings: turn it by 90 degrees, mirror it, and
  make it brighter, stronger in contrast or colour, warmer or cooler. **Pick something white** takes a click on
  something that ought to be white or grey and takes the colour cast off. On a title made of clips you choose
  the whole title or the clip at the playhead; on a title with angles, all of them or one.
* **Crop** puts a frame over the picture: drag its corners and edges, or press **Find black bars**,
  which looks through the recording for bars that were recorded with it. **Return** crops, **Esc** leaves it as it was.
* **＋ Text** and **＋ Picture** put a text or a picture (a logo, a photo with see-through parts) over the
  video from the playhead on, for five seconds with a fade. Drag it to move it, drag a corner to
  change its size, double-click a text to type. The arrow keys move it by a dot, with Shift by ten;
  ⌘D copies it, ⌫ takes it away. Its font, colour, outline, times and fades are in Properties. A picture from the
  Project panel can be dropped on the Monitor too.

In the timeline, **Text and pictures** has a bar for each: drag the bar to move it in time, its ends to make it
shorter or longer, and the round handles in its upper corners to make the fades. It keeps to the chapters
and to the playhead (hold ⌘ to move it freely).

The Monitor shows what the disc gets. **Use for other titles…** gives the settings, or the text, to the titles you
tick. Each change is one step of **Edit > Undo**. A chapter's thumbnail in a menu shows the adjusted picture, without the text over it.

A title that goes on the disc as it was recorded has to be encoded for any of these; oncemore asks once, before the first
change. When you take the changes away, it goes on the disc as it was recorded again, if it is right for the disc. None of this is for a slideshow (its commands are grey there).
Texts and pictures are over every angle.

### Buttons over a title {#title-buttons}

A title can have buttons over its picture (DVD): areas the viewer selects
with the arrow keys and presses with OK while the title plays, each from a
start to an end, such as a "skip intro" over the opening or "next episode"
over the credits. Draw what they look like into the video; the disc lights
the area in *Frame colour, selected* when one is selected and the *Activated
colour* when it is pressed.

* In **Properties > Buttons over the title**, **+ Button** adds one at the
  playhead. Set its link (a menu, a title or chapter, play all, a playlist,
  the last menu, stop, or a sound or subtitle track, which switches and the
  title plays on), when it appears and goes (⏱ takes the playhead; an
  empty *To* is the end of the title), and where it is.
* On the picture, the buttons shown at the playhead are boxes: drag one to
  move it, its corner to resize it. Under the picture, a bar marks when
  each button shows.
* A click on a box, or in its row in Properties, chooses that button: both
  light up, and the Delete key takes out that button alone. A right-click on
  the box has *Choose where it goes…* and *Delete*.
* The arrow keys go to the nearest button that way, as on a menu. A link
  to a menu can be come back from with Resume, as from the Menu key.
* The subtitles the viewer has chosen stay on in the titles after this one.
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
* To add pictures later, drop them on the slideshow, where they should go. A
  sound dropped there becomes its music.
* *Fit the pictures to the music* makes the slideshow last exactly as long as
  its music.
* *Advance by hand* holds each picture until the viewer presses Next or Play.
* **Render the slideshow & play** (or **File > Render > Slideshows**) shows it as it will
  be on the disc. Every picture starts a chapter.

## Menus {#menus}

A menu is a picture with buttons. Select a menu to edit it in the **Menu
Viewer**.

* **Menu > Make menus from a design…** makes the menus for you: twelve
  designs, each shown with pictures from your videos and the names of your
  titles. See [Menus from a design](#designs).
* **Menu > New menu…** starts blank or from a template (classic, banner,
  minimal, setup, or one of *My templates*). **Menu > Create chapter
  index…** makes a title's chapter menu, six chapters a page, with their
  names and thumbnails.
  In a title's properties, the settings of the generated chapter menu (how
  many a page, the label size, 2 or more, **Labels under the
  pictures**, untick it for larger pictures without labels;
  **How the selected chapter is shown**: frames (automatic, every label's as high, or
  each fitted to its label), the label changing colour with no frame, or a
  line under the picture with no frame; without labels, a frame round the
  picture or the line, the choices for labels saying they need them) sit
  under its checkbox and are used once it is ticked.
  **Use for every title** gives them to the other titles' chapter menus too.
* The generated chapter menu follows the title's chapters by itself. To be rid
  of it, untick its checkbox; it is not deleted from the list. **Convert to
  ordinary menus…** (there too) turns it into menus whose buttons and texts you
  can move one by one, but they no longer follow the chapters. A label too long
  for one line takes two, and what still does not fit is left out with *...*.
* A menu is listed by its **ID** (Properties). Changing it changes every link to
  the menu.
* **Menu > Add button**, **Add text**, **Add rectangle** and **Add picture…**
  add objects; so do the Tools strip and its keys (T: click where the text
  goes).
* **The background of a chapter menu**: click an empty part of the chapter menu's picture, and change it in Properties on the
  right: **Background image**, **Background colour**, **Text colour** (the heading, the names, BACK, PREV and NEXT), **Music**, **Motion background**, the heading and the colour set. **All 5 pages** and
  **Only page 2** at the top choose whether it is for every page or for the one you see. **Import…** beside a list brings in a file
  that is not in the project yet, and uses it there. A picture, a video or a sound dropped onto the chapter menu's picture does it too.
* A chapter without a name is called *Chapter 2* on its menu, by its number. The box where the name is typed says so, and
  *Pictures without any names…* in it leads to the setting that leaves out the names of all.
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

### Menus from a design {#designs}

**Menu > Make menus from a design…** (also in **New menu…**, the Library and
the empty Menus panel) looks through your videos and shows twelve designs with
what it found. Make a title first.

* **What is the disc for?** puts the designs made for it first.
* **Heading** and **Small line** are the words of the first menu; the cards
  change as you type.
* **Scenes to use**: press one to make it the main picture, ✕ leaves one out, and
  one can be dragged onto a place in the large view. **Choose the scene…**
  takes any moment of a title.
* The large view is the picture the disc will have. The buttons under it show
  the other menus: all titles, chapters,
  audio and subtitles. Untick **Make chapter pages too** if you do not want them.
* **Make these menus** adds them. One **Undo** takes them all away.

They are ordinary menus: move, change or delete anything on them. The bar over
the menu has the rest: **Change…** gives another design and keeps your words,
your buttons and what you added, for all menus made together or this one;
**Change picture…**; the three colours; and, when you have made another title
since, a button that puts it on the menu. A menu made from a template has the
pictures the template was made with: **Use pictures from these videos** puts
yours in. A Blu-ray menu that opens over the film and has dark words is hard
to read there: **Show the whole menu, with its background** mends that.

A menu you made yourself can take a design too, with **Give this menu a
design…**. Its shapes are switched off, not deleted.

A shape's **Fade out**, and a picture's **Blur** and **Fade the edges**, are in
the properties of the shape or the picture, on any menu.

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

* On a menu of several pages, a page whose background, music, colours or text size differ from the others has the button
  **Same look on all 2 pages** (or as many as there are) in Properties: the other pages get its look.
* A menu with pages (**Add new page**) can have a background, a background colour, music and a motion background of its own on each page: choose
  **Only page 2** in its Properties.
* When a chapter menu the app makes needs fewer pages, a button that opened
  a page now gone opens the last one.
* Click to select; Shift-click (or ⌘-click) or a box dragged around objects
  selects several. ⌘A selects all. With several selected, Properties changes
  all of them at once: size, colour, font, outline, shadow, glow, gradient,
  bold, italic, underline, strikethrough, letter spacing and kerning, and for the buttons
  *Highlight* and *Run on selection*. A box with a dash in it is ticked for
  some of them only.
* Drag to move; Shift-drag moves in a straight line, Alt (⌥)-drag leaves a
  copy, and holding ⌘ / Ctrl while dragging turns snapping off. The arrow keys
  move by a pixel, with Shift by 10. ⌘D duplicates.
* A selected rectangle or picture has handles to resize it (Shift keeps the
  proportions, Alt resizes from the centre); a text or button has corner
  handles that scale its type.
* **Object > Align**, **Distribute** and **Arrange** line objects up, space
  them evenly and change which is in front (⌘[ / ⌘] / ⇧⌘[ / ⇧⌘]). One object
  alone aligns to the safe area. From the back, a menu has its rectangles,
  pictures, thumbnails and words, as on the disc; **Arrange** changes the
  order among things of the same kind.
* **Object > Rotate**, **Flip horizontal** and **Flip vertical** turn and
  mirror texts, buttons, rectangles and pictures; the R tool rotates by
  dragging around the centre. A thumbnail always stands upright.
* A title or chapter button's **thumbnail** (its Properties > Thumbnail) and
  its words are moved each by itself: drag the picture and only the picture
  moves, drag the words and only the words and their frame do. The arrow keys
  and **Object > Align** move the one you clicked, which has the solid outline.
  To move both at once, tick **Move the picture and the words together**; with
  several objects chosen, and for a copy, both always go.
* A thumbnail's corners resize it, and a double-click chooses the scene it
  shows and the button's words. With no words the button is the picture alone.
* When a thumbnail has black bars beside it, press **Take the black bars off**
  in its Properties: the rectangle takes the picture's shape.
* A thumbnail can be cut to a **Shape**: rounded corners, an ellipse, or a
  picture whose opaque part shows it (still thumbnails), as the menu shows.
* A thumbnail's **Border** is a line that is always there. Click the
  thumbnail, tick **Border** in Properties, and choose its colour and
  **Thickness**. **Border width** and **Border height** are the size inside the
  line: the same as the picture's, and it touches the picture; larger, and it
  stands off it; smaller, and it is over it. **Fit to the picture** puts that
  back. Round a rounded or an elliptic thumbnail it follows the shape. It goes
  along when the thumbnail is moved or resized, and several buttons can be
  given one together. The frame of the selected button is another thing, set
  under **Highlight**. The border is no part of the button's area, so it may
  meet other buttons.
* A rectangle with **Fill** unticked is a line alone. **Border** sets the
  line's colour and thickness. It is drawn inside the rectangle's edge, so the
  frame is as large as the rectangle. It can have both.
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
* A button's words end at Enter; Shift-Enter starts another line, and so does Enter in the button's text in
  Properties. When a button says its chapter's name and you change it, **Rename the chapter too** is offered.
* For a new text, press **T** (Text) at the top, then click where the words
  go. A click on words that are there changes them. Esc puts the tool down.
* Double-click a text or a button's words to type them in place (Esc ends
  it). A text or a button left without words gets its old ones back: to take
  it away, choose it and press Delete. Ctrl + right click (⌘-Control-click on a Mac) lists the objects under
  the pointer, to pick one that is covered.
* The words of a text or a button: font, size, colour, outline, shadow, glow,
  gradient, bold, italic, underline, strikethrough, letter spacing and kerning. A text also has
  several lines aligned left, centred or right (one line alone needs a **Box
  width** for that). **My styles**
  in the Library saves a look under a name for any project.
* **Neon**, **Shadow**, **Gold** and **Silver** change the look of the words with
  one press. **None** clears glow, gradient and shadow. **Undo** restores the previous settings. Use the fields
  below: **Glow** (its colour, size and strength), **Shadow blur** (there once
  the text has a shadow; 0 is a hard edge) and **Gradient** (colours from the
  top of the letters to their foot, 2 to 5 colours). Type a colour code including opacity or set glow strength from 1 to 100%. They go with an outline. The words always
  look so on DVD, Blu-ray, 4K Blu-ray and Web. A glow larger
  than half the text's size makes the letters hard to read.
* **Layers**: the eye switches an object off; it stays in the project but is
  not on the disc. A link to a button that is off opens the button's menu
  meanwhile.
* **View**: zoom (+ / −, ⌘0 fits; the Zoom tool, Z, enlarges the place you
  click), the safe area, snapping, guides (⌘; shows
  them, *New guide…* adds one), and *Show button routing*.

### Button highlights and colours {#highlights}

When the viewer moves to a button it lights up; when they press OK it shows
the *Activated colour*. *Highlight* is the shape that lights up, and the
**Colour set** says in which colours and how thick.

* A button's **Highlight** (Properties): a frame around it, only the text (no
  frame), a line under it, or a rectangle or ellipse drawn on the menu. Drag
  that shape to move it without its button, its corner to resize it. For a
  picture button: a frame, or the picture's own shape (its opaque pixels). For
  one with a thumbnail and text: *Frame around the picture and the text* or
  *Frame around its text*. A highlight picture can replace it.
* A menu made from the **Blank** one has a white frame around every button, and
  the frame of the selected button changes its colour. For a frame on the
  selected button only, untick **Frame colour, not selected** in the *Colour set*. Designs,
  templates and menus made before keep their own way, and a button you add
  follows the others of its menu.
* **Only the text (no frame)** changes the colour of the text and draws nothing
  else, so give it another colour than the text has.
* A frame is drawn close around the letters, the same way for every button, and
  follows the text when you change it. For a larger one choose **A shape I
  draw** and drag its corner on the menu. To give several buttons the same
  frame, select them together and change *Highlight*.
* **Highlight glow** in the selected state of the colour set adds light around the frame or letters on Blu-ray, 4K Blu-ray and Web. Leave it blank to inherit the default or enter 0 to turn it off. The closest pair of buttons limits the glow across the menu. If the glow disappears, move those buttons farther apart. DVD highlights have four colours including transparency, so they omit this glow. The text's own **Glow** works on DVD.
* **Colour set** (a button's Properties, or **Menu > Edit menu colour set…**):
  the colour of the frame, the colour of the text and the width of the frame,
  first while the button is **Selected**, then while it is **Not selected**, and
  the *Activated colour*. Every button of the menu has them, and the menu editor
  shows them. Lines under the text take the frame's colour and width.
* **The frame stays white and only the text turns yellow:** tick **Text colour,
  selected**, choose yellow, and press **Keep the frame as it is**.
* **Thumbnails with a yellow frame beside words that turn yellow:** give the
  thumbnails the highlight *Frame around the picture and the text*, the words
  *Only the text (no frame)*, choose yellow as **Frame colour, selected**, and
  untick **Frame colour, not selected**. The words take the frame's colour until
  you tick **Text colour, selected**.
* **A colour by its number.** Beside every colour is its number, to copy or to
  replace: `#FFD400`, `255, 212, 0` (RGB) or `0, 17, 100, 0` (CMYK). oncemore
  turns CMYK into the screen's colour by the simple formula, so Photoshop, which
  uses a print profile, may show it a little differently; for an exact match
  copy the `#` number from Photoshop.
* For the words of one button alone, use that button's **Colour**, and
  **Underline** for a line that is always there. When a button looks
  nearly the same selected and not, it cannot be told from the others;
  Properties says so then.
* A chapter menu's colours are the **Colour set** under **Chapter menu** in the
  title's Properties. For every menu at once, use the **Theme** in the disc's
  Properties.
* **View > Show highlights** shows every button as the disc will in the
  Not selected, Selected or Activated state; **View > Show the menu as on the disc** renders the
  menu exactly as the disc will show it, with the buttons' hit areas.
* Buttons whose areas overlap are outlined in red: the remote could not tell
  them apart, so **Check project** lists them and a disc cannot be built
  until they are moved apart.
* The area of a button with a thumbnail and text is one rectangle around both.
  Buttons set beside the text, under the picture, overlap it. Select the button:
  the top of Properties says so, with two ways to set them apart: **Only around
  its text** puts a frame around the text, as large as the other buttons have,
  and **Only the text (no frame)** changes the text's colour and draws no frame.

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
  the Project panel or the flowchart. What can take the link lights up; let
  go on something that cannot, and the line at the bottom says why.
* Drag a title, menu, playlist or chapter onto a button to link it, or onto
  an empty part of the menu to add a button for it. A video dropped onto a
  menu makes a title and a button that plays it, and each of several gets its
  own. Pictures dropped together are all placed.
* **Routing**: the remote's arrow keys move between buttons by themselves.
  *Show button routing* draws where each key goes (solid: set by you,
  dashed: automatic); drag an arrow onto another button to send that key
  there.
* The left and right keys go through a chapter menu's BACK, PREV and NEXT in
  the order they stand, and round at the end. So they do after *Convert to
  ordinary menus…*: add a button to that row, move one or delete one, and the
  row is joined in order again. A row in which you sent a key somewhere else
  stays as you made it.
* When the left and right keys pass over a button, the bar at the top and the
  warnings at the bottom left say so. **Join them in order** lets the keys go
  through that row one by one. If you want it passed over, **Leave it** is
  not said again until it changes.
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

Drag a title or a chapter onto the playlist to add it: onto an item, and it
goes before that one; onto the empty place below the items, or onto the
playlist in the Project panel, and it goes last. A right-click on an item
moves or deletes it.

## Pop-up menus (Blu-ray) {#popups}

On a Blu-ray, a title's Menu-key menu becomes its pop-up menu: the remote's
Pop-up Menu key shows its buttons over the playing picture. **File > Import
as > Pop-up menu…** makes one from a picture or a Photoshop file. A pop-up
menu shows what lies inside each button's area. To show the texts, pictures and
shapes elsewhere on the menu too, choose **All of it (but the background)** under
**As a pop-up menu** in its properties. The background is always left out.
The Project Preview shows the buttons over the title's picture. The film
stands still behind them there; on the disc it goes on.

## Flowchart {#flowchart}

The **Flowchart** shows the whole disc: first play, menus, titles, playlists
and every link between them (buttons, *When it ends*, time-outs, the Menu and
Title keys).

* **Connect automatically…** links everything that is not connected yet, at once ([below](#flowchart-auto)).
* Boxes a viewer can never reach, and menus they cannot leave, are outlined
  in red. Items nothing leads to sit in a *Not used* row at the bottom.
* Click a line to open the setting it comes from (a button, *When it ends* …). Where lines lie on top of each other, you are asked which.
* Click a box to edit it. Drag from one item to another to link them; a
  title, menu or playlist dragged in from the Project panel links by where
  it lands. From a menu's picture you are asked which of its buttons is meant;
  from one of the buttons listed under it, it is that one. Of more than eight
  buttons, *5 more* (or as many as there are) shows the rest.
* Is the place you drag to out of sight? Hold the pointer at the edge of the
  chart: it scrolls by itself.
* Right-click a box, a button or a line for what can be done with it. *Take the
  link away* is there (*Back to automatic* for the disc's start, the Title and
  Menu keys and what follows a title).
* A title dropped on a playlist's box plays after the playlist. To put it in
  the list, drop it on the playlist in the Project panel.
* The buttons of a chapter menu the app makes follow the chapters. Drag from it
  or onto it, and you are offered where its BACK button goes.
* Hold Alt (⌥ on a Mac) and drag a box to move it. A plain drag stays the
  link, so moving takes the key. The project keeps where the box goes, also
  when the item is renamed; **Edit > Undo** puts it back, and **Reset
  layout** above the chart places every box automatically again.

A menu of several pages is one box ("5 pages"), and links that go the same way are one line.
**Show each page of a menu** draws every page. Hold the pointer over a box and only its lines stand out.
A link dragged to a later page goes to a button of that page, so the page needs one of its own. The disc's start and
the Title key open a menu's first page.

### Connect automatically {#flowchart-auto}

**Connect automatically…** over the chart lists what is not connected yet, and
where each would go. The number on the button is how many there are. It is also
in **Menu > Connect automatically…**, in the right-click menu of an empty place
of the chart, and in the [assistant](#assistant).

* A button that leads nowhere goes where its **words** say: *Making of* to the
  title of that name, *Back* to the first menu, *Chapters* to the chapter menu.
  Buttons that still say *BUTTON* take the titles that are left, in order, and
  their names.
* A title, menu or playlist that nothing opens gets a **new button**. It goes on
  where the buttons there end, over nothing. When a page is full, another is
  added, so that every name is read as a whole; an emoji, which no menu text can
  show, is left out of it. A menu takes 36 buttons at most; a line that finds no
  room says so. A menu made from a design is set again in that design.
* A menu one cannot leave gets *BACK*, and the pages of a menu *NEXT* and *BACK*.
* On a disc without a menu the titles are made to play one after another.
  **Make a menu instead…** makes one from a design.

The picture on the right is the menu as it will be. The buttons that are linked
have a frame; press one to see its line in the list. Untick what you do not want.
What may be meant as it is (a title that stops the disc when it ends, say) is
listed unticked, with the reason. **What you linked yourself stays as it is.**
**Connect** links them all at once, and one **Edit > Undo** takes it back. A
button whose words do not say where it goes is listed under **For you to decide**.

## Project Preview {#preview}

**Try the disc (Project Preview)** (⇧Space, or **File > Try the disc (Project Preview)**) plays the disc with an on-screen
remote before anything is encoded: arrows, OK, Menu, Title, previous and
next chapter, play to the end, and letting a menu time out. Menus are shown
exactly as on the disc with their real highlights; titles play by
themselves, picture and sound; ▶ on the remote, or Space, pauses and plays them. The first time, a small copy to play is made, which takes a while (a slideshow is made then too). It follows the same navigation rules as the built
disc. A title with a start and an end of its own plays from the one to the other.

It starts as the disc does when it goes in: with what plays first. To start
at the menu you were editing, press **Start at** and its name above the
picture; **Restart** goes back to the disc's start. A menu with a number of
plays goes on by itself when they are over, and the seconds left are said
under the picture. A menu's moving background and music, another audio track
and subtitles are not played in this preview, and it says so where they are.

In a title with buttons over it, *Time in the title* under the picture
goes with the video, and moves through the title when you drag it: the
buttons shown then answer the arrows, OK and the number keys.

In a title with angles, ANGLE on the remote (or A) goes to the next angle:
the picture is that angle's video, and the status says which angle of how
many plays.

Keys: the arrow keys and Enter; 1–9 press that button; Home is the Title
key, Insert the Menu key; A the Angle key; End plays to the end; Space plays; ⌘← / ⌘→ go to
the previous or next chapter. They work wherever in the preview you clicked last. *Insert disc again* starts over; ✕ closes the
preview.

The preview is a window: drag its title to move it, and its lower right corner to
make it larger or smaller. Esc closes it too.

## Checking and building {#build}

The **Build** panel (next to Project) checks and builds the disc.

* **File > Check project** estimates the size and lists problems before
  anything is encoded: missing files, links that lead nowhere, overlapping
  buttons, characters the font does not have. Press a line to go to the
  place it is about. A picture so thin that it would break into blocks is
  said first. The *bit budget* shows the
  whole disc and, for each title, its length, video and audio rates and the
  space it takes; under it, the planned rates over the show (each title as
  wide as it lasts and as high as its rate, chapters ticked).
* **File > Build** writes a **DVD** or **Blu-ray** as a disc image (`.iso`),
  a folder (`VIDEO_TS` or `BDMV`) or a burned disc, or the **Web (HTML5)**
  version, or **MP4 to share** (one MP4 per title, or the whole show in one,
  with its chapters), into `output/` (**Output folder**, in Build or in the
  disc's Properties, chooses another), with progress.
* **See what plays first before you build**: **When the disc starts**, under
  Disc Info, names it. Press it to choose another.
* **How much fits**: the titles of a DVD share the disc, so the longer the
  show, the lower the video rate. Below about 4.5 Mbit/s the check warns that
  fast movement can look blocky: with stereo AC-3 sound that is after about 2
  hours on a DVD-5 (4.7 GB) and 3 and a half on a DVD-9 (8.5 GB). A DVD-9 needs
  a dual-layer blank. **Disc size** is in **Build** and in the disc's Properties.
* **A long Blu-ray**: with **Use the whole disc for picture quality** (the disc's
  Properties; on in a new Blu-ray project) the busiest scenes get up to
  40 Mbit/s. When the titles do not all fit they are encoded a second time to
  fit, which takes up to about twice as long; the progress says so. A short disc
  has the best rate throughout and is made in one go. In an older project,
  **Build** offers it where it helps.
* **Split into two discs…** appears in the check when a DVD is too full or its
  picture would be too thin. It makes two new projects beside this one
  (`-disc1` and `-disc2`) and leaves this one as it is.
* **Fast encoding** (Build) is for a trial disc: quicker, a little lower in
  quality.
* **Pause** holds a build or a transcode until you press **Resume**; a burn
  cannot be paused. **Lower priority** in Preferences lets your other work go
  first.
* **Queue** (Build): **Add to queue** builds several projects one after another,
  as images or folders; **Add another project…** adds one that is not open.
  A build that failed lists what was wrong: press a line to go to its place,
  or **Open this project** when it is another one. **Try again** puts it in
  the queue once more, as it was.
* **Burn speed** (Build, when the output is a disc, and Burn a finished disc):
  *Automatic* leaves it to the writer; a lower speed such as 4× is often more
  reliable on cheap blanks.
* A dual-layer DVD (DVD-9) has a **layer break**: the chapter where the
  second layer starts (the first one past the middle unless you choose).
* **File > DVD-ROM content…** adds files to the disc beside the video, for
  computers. Tick files or whole folders in the list; press a folder's name to
  see what is in it. A file outside the project's folder is taken from where it
  is at every build, so leave it there. One that is gone is named.
* Rebuilding is fast: encoded titles and menus are kept in the media cache
  and reused when nothing about them changed.
  The cache holds at most 50 GB per project (Preferences > Media cache, or
  `oncemore cache --limit GB`; 0 keeps everything): after a job, the encodes
  used longest ago are removed until it is under the limit.
* **The drive** (Output: DVD disc, and **File > Burn a finished disc…**): the
  list shows the writers the Mac reports (↻ looks again); *Other* takes a
  device typed by hand.
* **When burning fails after a build**, the disc image is made already.
  Press **Burn this image again…** beside the error: it is written as it
  is, and nothing is built again.
* **Cancel** (beside Build while it runs, and beside a transcode in the
  status bar) stops a build, a transcode or a burn after asking. If another job starts
  while you are deciding, pressing **Stop** leaves that job running. The titles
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
  much is free; with less than 10 % to spare it warns. A title that is
  already encoded is not counted again, and a video used as it is counts
  at its own size. What is left is checked again after each title, so a
  disk that something else fills stops the build with the same message.
  A media cache on another disk than the project needs room for the titles
  on both. Importing a file checks the space for it too.
* While a job runs the Mac does not go to sleep by itself, and quitting or
  closing the window asks first. When the job ends in the background, a
  notification says so (allow notifications for Oncemore in System Settings)
  and the Dock icon shows a badge.

### Final Check {#final-check}

Goes through what only a person can judge, one thing after another: the
letters of a name, where a song begins, whether the applause is cut off. Open
it with **File > Final Check** or **Final Check** in the **Build** panel. The
things to look at are on the left; the picture or the video is in the middle.
When it is right, press Enter (**Right**) and the next one comes. When it is
not, press X (**To fix**), or write **What to fix** and press Enter. How many
are left always stands at the top right.

* **Words**: every page of the menus as the disc has it, with a list of its
  words. Paste the names of the programme or the cast list into **Compare
  with a list of names**, or **Open Excel / CSV**: letters that are different
  on the disc are marked, also in names that look nearly the same. Names that
  are nowhere on the disc are listed too.
* **Chapter starts**: plays from two seconds before each chapter to three
  seconds after it. The five pictures below are the ones round it, and the one
  with the frame is the first the disc shows. Click another one and the
  chapter starts there. The keys `,` and `.` move it by one picture (with
  Shift by ten).
* **Starts and ends**: plays the first five and the last ten seconds of each
  video.
* **Where buttons lead**: each button beside the picture of what it opens.
  Point at a line, and its button lights on the menu. What comes when the disc
  is put in, when a video ends and with the remote's menu key is listed too.
* **Odd places**: **Find them** reads the videos to the end and lists what is
  black for a second or longer, silent for two or standing still for three. A
  long video takes a while; you can go on with the other things meanwhile.
* **Open this place** takes you to where it is changed, and **Back to the
  final check** at the foot of the window brings you back to the same thing.
  You can also click what you see: a name, the words of a menu, or where a
  button leads. That opens the field it is written in.
* What you looked at and the list of names are kept in the project's folder.
  Only what you change afterwards comes back to be looked at again.
* **Save a checklist** makes a sheet to print: what comes when the disc is put
  in, every button and every chapter, each with a box to tick. Use it to try
  the finished disc on the television.

### Try the disc before it is burned {#try}

After "Writing the disc image" one more step runs by itself: **Trying the
disc**. oncemore reads the finished image, presses every button, chapter and
remote key as a player would, and reads each title to its end.

* **Nothing wrong**: the burn starts, or the build is done. The result says
  how many buttons and chapters were pressed. **See what was tried** opens
  the report.
* **A fault**: nothing is burned, and the image is kept. **See what was
  found** shows what was pressed, what should have come and what came.
  **Burn it anyway…** burns it all the same.
* **The report** shows each menu as it is on the disc. Press a button in the
  picture to see what came, then **Open this button** to go to it in your
  project. The pictures are of a finished disc, so nothing can be moved
  there. **Save the report…** writes one file with the pictures inside.
  **Look at every picture (slow)** also looks for damage between the
  chapters.
* **Notes** in the report stop nothing: a title that starts again for ever, a
  menu that only the remote's keys lead out of, a title no button leads to.
  If you meant it that way, all is well.
* **Not looked at** is always in the report. A program cannot hear how the
  disc sounds and does not know your player: try the first disc in yours.
* **File > Try a disc…** tries an image, a folder with VIDEO_TS or BDMV, or a
  disc in the drive. Nothing on it is changed.
* **Try the burned disc…** (after a burn): put the disc back in, and its
  files are compared with the image.
* The tick **Try the disc before it is burned** (Build > Settings, and the
  burn dialog) switches it off. The web version and MP4 are not tried.

In the Terminal: `oncemore try disc.iso`.

### Many copies of one disc {#copies}

Build the disc image once (Output: Disc image), then burn it as many times
as you need:

1. **File > Burn a finished disc…** and choose the `.iso` (the chooser opens on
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
* **The dialog can be closed while a disc is written.** A button in the status
  bar, at the bottom of the window, says how far the burn is, and then how it
  ended. Press it to open the dialog again.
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
* **Start at** (Build, and Burn a finished disc): a time of day (today, or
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
titles back: choose the folder of a DVD or a Blu-ray, a disc in the drive
or a disc image (.iso). The disc's titles are listed with their length and chapters; tick
the ones to take and press **Import**. Each is copied into
`media/<disc>/` and added as a title with its chapters, in one step that
Undo takes back. A picture the disc takes as it is is used without
encoding again, so the disc made again looks and sounds the same. The
line under a title says whether it is used as it is, or why it is encoded.

Under **Tracks** you choose which sounds and subtitles come along. A disc's
subtitles are pictures: their words cannot be changed, but in the title's
**Subtitle cues** each one can be shown at another time or taken out.

Tick **Bring the menus too** for the menus. Their buttons do what they did
on the disc, and can be moved or given another action; the words stay part
of the menu's picture. A button whose title you leave on the disc stops the
disc until you choose something else for it. Pop-up menus are not taken.

A copy-protected disc cannot be used.

### A finished disc, burned as it is {#burn-finished}

**File > Burn a finished disc…** takes a folder with VIDEO_TS or BDMV in it,
a disc in the drive or a disc image, and burns it or makes a disc image of
it. Nothing is encoded or changed. It says first when a file is missing, and
tries the disc before it is burned, as it does after a build.

A disc image dropped on the window is not brought in as a file: oncemore asks
whether to burn it or to import its titles.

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
A video that goes back to a menu, or stops, has eight seconds of black after
it. A player was seen to go to the menu before the last seconds of a video
were shown; with the black there, it is the black that is cut. *Black added to
the end of a video* in the disc's Properties sets how long, and 0 leaves it out.
Buttons over a title, closed captions and navigation scripts are DVD-only:
in a project made for a Blu-ray their settings say so.

### Without encoding again {#bd-copy}

H.264 exported from an editor can go on the Blu-ray as it is, with nothing
lost, and so can a DVD's MPEG-2 on a DVD. A new title does so by itself when
the file is right for the disc, no setting changes its picture, and there is
room. **How the picture goes on the disc** in the title's properties has the
choice, and the line below it says what happens and why:

* **Automatic**: as it is where that loses nothing; otherwise it is encoded.
* **Encode it**: always encoded.
* **Use it as it is**: also when there is less room for the other titles, or
  when a 29.97p file has to be marked as 1080i.

**Use for other titles…** beside it gives the choice to any others at once. In
the list of titles, *As it is* leads to the same choice. The chapters
of a picture used as it is start at its own key frames, up to a second from
where they are set (a line under the choice and one over the title's chapters
say so); **Encode it** puts them exactly there. A title from an older
project is encoded until you choose.

What to export (the names are DaVinci Resolve's):

* **Format**: QuickTime
* **Codec**: H.264
* **Encoding profile**: High
* **Resolution**: 1920 × 1080
* **Frame rate**: 23.976 or 29.97 (the timeline's own)
* **Quality**: *Restrict to*, with a number from the list below
* **Key frames**: At least every second (every 30 frames at 29.97, 24 at 23.976)
* **Audio**: Linear PCM, 24 bit, 48 kHz

The number depends on how long the titles are together. For a BD-25:

* **Up to 2 hours**: 20000 Kb/s
* **3 hours**: 14000 Kb/s
* **3 and a half hours**: 12000 Kb/s
* **4 hours**: 10000 Kb/s

Only H.264 can go on as it is: H.265 and ProRes are encoded. So is 59.94p,
which a Blu-ray does not have at 1920 × 1080. A Blu-ray holds 29.97p as 1080i:
oncemore writes what says so beside the picture and leaves the picture's data
alone.

### 4K Blu-ray (experimental) {#uhd}

A disc in 4K for an **Ultra HD Blu-ray player**, with the same menus, chapters,
sound and subtitles. In **Build** choose **Format: 4K Blu-ray (experimental)**.
A new project can be one from the start, and any project can be built as one.

**Not every 4K player reads a home-made 4K disc.** Some do, some refuse it, and
no maker promises it. An ordinary Blu-ray plays in far more players. Make one
disc and try it in your own player before you make several. **Help > Who can
play a 4K disc?** says what is known. To try a player thoroughly, make the
**Player test disc** (New project) as a 4K Blu-ray.

* **Disc size**: 25, 50 or 100 GB. People report 100 GB discs to be refused or to
  stutter more often. Beside each size stands what it has for the picture of
  your project, or that the project is too long for it. 50 Mbit/s is the most;
  under 15 the picture suffers.
* **Colour**: **As each video is** keeps HDR video HDR (as HDR10) and ordinary
  video ordinary. If a disc has both, the TV may go dark for a moment between
  them; **All HDR10** avoids that and leaves ordinary video looking as before.
  One title or one menu can have its own answer: **Colour on the disc** in its
  properties. **Use for other titles…** gives it to the ones you tick.
* **Use the Mac's own encoder (quick)** is for ordinary titles. Without it a long
  film takes many hours.
* **Time** says how long the titles still to be encoded will take, going by the
  last 4K title made on this computer. Before the first one it cannot know. With
  **Start at** the work can run at night.
* **HDR10** or **SDR** under the Monitor says what the disc gets. The window itself
  shows ordinary colours. How a player shows subtitles and buttons over HDR
  differs; white and grey are safe.

If your player refuses the disc: try a 25 or 50 GB disc of another maker, then
**Put in an empty AACS folder** in the disc's settings, then make an ordinary
Blu-ray.

In the Terminal: `oncemore iso <project> --format uhd -o film.iso`.

### AVCHD: an SD card or a USB stick {#avchd}

The Blu-ray for a memory card, in the layout camcorders use. In **Build**
choose **Format: AVCHD (memory card, USB stick)**, then **Build**. It makes a
folder named `PRIVATE`: copy it to the card's top level. TVs and players that
know AVCHD show the menus and titles from the card. **Put it on: Blu-ray disc**
makes an image to burn instead.

**Motion** is **Usual** at first, which plays on the most players.
**Smoother** (experimental) gives 59.94 full pictures a second (50 on a PAL
project) to recordings that have them: 50p, 60p and interlaced video. Only a
player made for AVCHD 2.0, also called AVCHD Progressive, shows it. Others may
show nothing, or stop, so try it on yours first. Film and 30p recordings stay
as they are, for they would only show each picture twice.

For one title, open it and set **Motion on AVCHD**; **Use for other titles…**
gives the same answer to the ones you tick.

In the Terminal: `oncemore build <project> -o card/ --format avchd` writes
`card/PRIVATE/AVCHD/BDMV`, and `oncemore iso <project> --format avchd -o
card.iso` the image. `oncemore validate <project> --format avchd` checks the
project for it first.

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
before the dialog opened. The rows of **Layers** are one stop of Tab too: ↑ / ↓,
Home / End choose an object of the menu, and Delete takes it out. **Pause** and
**Cancel** of what is being built or burned are reached with Tab as well.

## Menu reference {#reference}

Every command of the menu bar, with its shortcut:

<!-- menu-reference -->

## Questions and answers {#faq}

Short answers to what people ask most. Each names the place in the app and
links to the part of this help that says more.

### Can I change just one thing? {#faq-edit-parts}

**Can I replace one use of a recording?**

Select the file in Project and choose **Replace asset…**. Tick only the titles, clips or pieces of music to change. The clip and music context menus start with one use selected. A shorter replacement can affect trim points. Check them after the change. Undo restores the references. Quick Disc shows which files failed to import. Before reverting a project, expand the saved version to compare title names.

**How can I try a colour or a transition safely?**

Select the button. The shortcuts in Properties lead to its text, colour set, highlight and transition. Clear the text override to follow the menu again. Changing a palette colour in the design bar keeps the button positions. Escape cancels the colour-set dialog. Use **Copy appearance to other buttons…** to choose other buttons, or copy just a link transition. Choosing targets leaves their words and links in place. The chapter menu preview has a shortcut to its selection frame.

**Can I keep the sound settings when I try another format?**

Changing to audio copy puts incompatible processing aside after confirmation. Switch back in the same editing session to recover the values. Temporary values do not survive reopening the project or restoring an earlier version. DTS copies its source. Copied sound cannot fade. Choose the picture alone or encode the sound. Choosing a fade target alone leaves the durations at zero. In the sound comparison, tick titles to set a common loudness while keeping their gain. You can copy gain, delay or one end of a fade separately.

**Can I adjust the pictures together?**

Tick the destination pictures in a slideshow, press **Copy to selected pictures** on the source, then choose seconds, pan and zoom or transition. A transition on the last picture becomes active when another picture follows. Use the file list on one picture to replace it. Manual advance puts timed effects aside. Switch back before closing to recover them. A background colour fills the bars beside a portrait.

**How can I see the picture as I type subtitles?**

Double-click a subtitle on the timeline. The editor opens beside the Monitor. Return to Properties when done. For a whole track enter `0.5` in Offset for half a second earlier or `-0.5` for half a second later. The file is unchanged. Clear the offset to edit the original cues. A cue shifted entirely before the start disappears from playback.

**What will be in my shared files?**

Select MP4 in Build and check the titles, order, chapters and settings for the joined file. Web and MP4 use one sound track per title. Choose it before adding the job to the queue. Web uses browser subtitles and shows the first forced track when there is no default. Viewers may turn captions off. Use a server with byte-range support for chapter seeking. On the Web player the pressed colour appears briefly and a screen reader reads the button label.

**Will the new DVD projects still play after splitting?**

Allow room beside the original project for copies of the media in each part. In the app you can split even when a single disc would fit. After trimming, check existing playlist ranges. New chapter playlists start with the chapter playing at the in point. When testing an image, clear both comparison boxes to ignore previous builds.

**Can one button have a frame only when selected?**

Select that button and hide its normal highlight. Its base text colour is independent. The menu supplies the highlight colours. Keep the two line widths equal when mixing normal visibility and a separate selected text colour on DVD. Its overlay has three visible pixel types. Focus the colour code field for recent and project colours. When chapter labels become indistinguishable after shortening, the page uses chapter numbers if they fit. Size suggestions assume a standard font. Check the layout with your chosen font.

**How do I adjust a moving photograph?**

In Layers unlock the picture to move it. A rectangle can appear over pictures, below text. In Key frames focus a number to see the position and opacity, then apply the rows. A simple animation can include a starting scale. Only the active version is saved. On a slideshow photo the zoom centre goes from 0% at the left or top to 100% at the right or bottom. The transition length belongs to that photo.

**How do I check what people will hear and see?**

Choose the menu music's start in seconds and gain in dB. In the project preview, try the audio and text subtitle selectors on a title. Check the finished disc for playback on a player. The restore dialog lists changed titles. If tracks change while waiting, choose the audio again and requeue the build.

**Why did the chapter jump miss?**

Open an ISO as a DVD in a player that supports DVD navigation. For Web, inspect the video's Network response when jumping. A Range request should normally receive HTTP 206 and Content-Range. Check the hosting service if you always see 200. In a joined MP4 the first title sets the frame size and rate when conversion is needed. Named chapters keep their names. Enable the title prefix for both names. The list shows times relative to each title.

**Can I switch between individual and shared frames to compare them?**

Switch the shared width off and on. During this editing session the last width and divider are remembered. In the disc theme, expand the list of local widths to reset just those overrides. If buttons are too close for the theme width, Properties shows the menu and the reduced width. Move the buttons apart. In the layout diagram the bars below the pictures show the relative caption positions. Check the numbers below the diagrams for precise changes.

**What if two recordings have the same name?**

Quick Disc shows order and file size. If the name, size and modification time all match, choose whether to add the second recording. An interrupted import stops before authoring. Retry just the missing recordings without selecting the others again.

**Can I check a cut or saved version without changing my work?**

In a playlist, preview up to three seconds at either boundary of a range. The preview uses the source. The total is for one pass. An unavailable duration is shown as a dash. In the list of saved versions, expand a comparison to see disc and title names, chapter counts and changes to the media list. A saved version restores project settings. Changes made to external files are outside that history.

### Button colours and timing {#faq-button-states}

**Can just one button have different frame and text colours when selected?**

Select a framed button on a menu and open **This button · 3 states…** in Properties. Click a state sample to jump to its frame setting. Each column shows the inherited colours for the frame and the text. Enter colour numbers for the parts to change or hide a frame. Individual colours apply to Blu-ray and Web exports. DVD overlays have four pixel types including transparency, so a DVD uses the common menu colours. You can still hide the normal frame on one button or draw a permanent line on the background.

**Can I hear where menu music starts and where it loops?**

Choose music in the menu properties and set its start and level. Hear start plays up to three seconds. Hear loop plays up to two seconds on each side of the return, with the fades. A menu that plays once offers only the start. Automatic length follows the background movie first, then the remaining recording from the selected start. When the music runs out, the menu continues in silence. A repeat starts no earlier than the end of the fade in.

**Can I move just one key frame without moving the picture itself?**

Select a picture or text in the menu and focus a value in the key frame row. Drag the object in the menu, check X and Y and press Apply. The original position and other points stay in place. Starting scale belongs to simple motion. Switching back restores the previous values during editing. Only the active version is saved. While the field has focus, resizing the window keeps the position and opacity preview and lets you continue dragging the same point.

**Can I repair just one occurrence of a missing script destination?**

Press the problem location to reach the script in the disc settings. Go to caller opens the setting that uses it. Press a line number to select that occurrence of the missing destination. Choose a replacement below it to change that occurrence alone.

**Can I start a blank menu while the layouts load?**

Choose Blank immediately. If loading fails, press Reload layouts to try again. Close the dialog with Escape to cancel. A late response leaves it closed.

**How do I edit copied sound or apply just one audio setting to several titles?**

Check the source notice at the audio format. DTS is copy only. To edit sound or keep a trim, choose AC-3 and turn copying off. To keep copying, use the whole recording and fade only the picture. A DVD with LPCM uses stereo. During the edit, changing back restores the previous format settings. In the list of other titles, select the items and check each change. A title may accept only part of the selection. Enable encoding for that title if needed. Original level affects the recording before mixing. Gain adjusts the finished mix.

**Can I match loudness on just some titles?**

In the comparison, select titles and enter a target in LUFS. The estimate includes manual gain unless you choose to clear it. Matching all titles to −23 LUFS clears manual gain for the titles being encoded. Copied sound stays as recorded.

**How do I reach a chapter label that does not fit or an audio level I cannot change?**

Press the problem count at the bottom of the window. In the chapter menu entry, choose the number per page, a type size or the margin. This takes you to the field and leaves its value alone. A suggestion beneath the number per page changes just the setting it names. When copying audio prevents a level or timing change, press the problem’s location to reach the copy switch. For DTS, change the codec.

**How do I keep the disc settings when making another version?**

In Build, choose the format. For Blu-ray, UHD and AVCHD you can leave out buttons over the picture for this output. For AVCHD choose AC-3 or stereo LPCM for the listed DTS titles. The card uses the PRIVATE folder. Check and the queue use the same choices.
For MP4 choose the titles and one picture per title. The sound follows the title. To keep separate angles, use a different output folder each time. Use Web to switch during playback. The size, quality and sound rate controls apply to Web and MP4 together. A title’s own quality takes precedence.
The queue shows the titles in order. Use View queue to return to the added build or remove the last addition while it waits.

**Can I set the size and frame rate of a single MP4 without changing the order?**

In Build choose MP4 and join the titles in one file. Set the joined picture and frame rate separately. An automatic setting follows the first title after conversion. This can differ from the recording. Check the expected output and the list of titles that need conversion. The preview warns you when fixed settings will re-encode the joined picture. A fixed size uses a 16 by 9 frame with padding for other proportions. Enlarging a small picture cannot recover detail. The choices apply to this export and its queue entry. They leave the project and separate MP4 files unchanged.

**Can the frame change colour when I activate a button on the web?**

Set the normal, selected and activated colours and their opacity in the menu colour set. A click, tap or Enter briefly shows the activated colour. Web button PNGs keep the original colour and opacity values when resized for display.

**How will subtitles look on the web?**

See the example in the disc subtitle settings or choose Web in Build. Each track can override the disc settings. WebVTT carries the words, timing and top or bottom position. Colour, size, alignment, bottom margin and outline (approximated with a shadow) depend on the browser and the viewer’s settings. Font files, line spacing and picture subtitles are left out. Before publishing, switch languages in the browser your viewers will use.

**Why does my menu repeat from a later point?**

The fade in plays only once. Move the loop point to the end of the fade or shorten the fade. If the loop point is zero, you can remove the fade.

**What will I lose if I copy fades to other titles?**

Select the start, end and target to see the changes for each title, including settings that will be removed. Check the notices for titles that copy the video or sound unchanged.

**Can I adjust a few slideshow pictures together?**

Use the arrows to order numbered pictures before creating the show. In the show, click one number and Shift-click another to select a range. Copy the settings you choose from a card, skip pictures with their own values, or reset the selection. Replace a single picture and compare it with the previous one. The margin colour shows through where a fitted picture leaves space. Type a HEX value or restore black.

**What happens to the timing if I change the music?**

Replacing a track keeps fitting and the fade. Remove the last track and add one again during this edit to restore them. With fitting on, the seconds entered for pictures set their proportions. Check the fitted times for the result, including any extra time needed for transitions. Hand advance uses cuts and no music. Clear the checkbox to return to timed playback.

**Can I estimate space before rendering a slideshow?**

Check the project to see an estimate first. Start a full check to render any missing videos. The dialog shows which title is rendering and its progress. Cancel to stop. Completed videos can be reused and unfinished ones start over.

**How can I reach another setting without scrolling to the top?**

Use the shortcuts at the top of Properties. For a menu button, choose its own states or the colours shared by the menu. An image or shape with a padlock stays visible and in the output. Unlock it in Layers to move it. The task guide can also search the manual with the same words. An audio stream already in use needs a different source or stream to add another track. The angle settings show how much shorter each recording is. If none can be added, choose Import files there.

**Can I change the chapter highlight on the page I am viewing?**

Choose the frame, letters or line beside the colours. The selection style applies to all pages of that chapter menu. If you open the detailed settings here, use the page number beside the selection field to return. The background tells you when moving thumbnails are paused. In the disc settings you can return individual titles to the disc thumbnail time. An explicit zero uses the start of the chapter.

**How do I reach the controls for a picture button or a chapter menu problem?**

For an underline on a picture button, follow the problem to the highlight control or use Image to change the picture. Chapter menu suggestions use the selected font’s height when available. Change the count or text size, then open the menu beside the count to check how long names wrap.

**Will my text disappear when I trim the video?**

If a layer would have less than one frame left, compare its times with the proposed adjustment. Cancel keeps the video and its layers unchanged. After applying, one Undo restores both.

**How do I copy just one setting to other titles?**

Select the destination titles and review the changes beside their names. Picture adjustments can copy a single colour control, leaving clip and camera overrides in place. Chapter menu settings can copy just the background or include text, selection and layout. Page overrides still apply. Remote restrictions can be added, lifted or replaced. When switching to PAL, review the listed NTSC scan settings before resetting them.

**Which buttons will change when I rename a title?**

The list shows the menus and button IDs with matching labels. An estimate warns if the text may run past the right edge. Custom labels stay as they are. Open the menu afterwards to check the layout.

**Where can I put computer files to share with AVCHD?**

Choose AVCHD in Build to see how many items stay outside the card or ISO and their names. Tick the option to copy them to a separate .files folder. After the build, look beside the card folder or ISO. If the folder already exists, the app makes a new numbered one. Share that folder along with the AVCHD output.

**Can I check the picture subtitles from an imported disc?**

Open a title in Project Preview and choose the language and file under Subtitles. Check the position and any changes to the timing. Choose None to hide the subtitles. Scaling and colours can change on the finished disc.

**How can I tell two tracks in the same language apart?**

In Try the disc, play a title and check the track number, language and file name in the audio list. The status shows the new sound and subtitle choices immediately. If you switch while the sound is loading, the last track you picked plays with the same picture.

**Will menu buttons still select the same sound or subtitles after I reorder the tracks?**

Use the arrows in a row to move the file and its settings together. Check each affected button that should keep selecting the same track. Shared switches start unchecked because they can affect other titles. Check any numbers in scripts yourself.

**How do I put a translucent band over a picture and behind the words?**

Select the rectangle in Layers, choose Bring to front and reduce the fill opacity. The band sits above pictures and thumbnails and below text. Send to back takes it behind the pictures. Layers groups rectangles by which side of the pictures they are on. Use the arrows or drag within a group to reorder it.

**Can I match outline widths without changing the shadows?**

Select the buttons or text and open Drop Shadow. If values differ, the first item supplies the sample. Only the fields you edit are applied. New shadows start at 100% opacity. Each effect has its own opacity slider and percentage. Enter six hex digits and click OK to keep each item’s opacity. Eight digits set the opacity too.

**How do I compare two subtitle tracks?**

Each track shows the effective outline width and line pitch. Reset either value to follow the disc. You can jump to the disc settings and return to that track. Double-click a subtitle in the timeline to type beside the picture and use Previous subtitle or Next subtitle to move between lines.

**Can I change the colour and keep the exact opacity?**

Paste six hex digits into the menu colour set to keep the opacity, or eight to specify it. This also works when you right-click a button and choose This button · 3 states. Switch a normal menu colour or a subtitle track colour off and back on during editing to recover it. Use Reset to white at 40% or Reset to yellow for a fresh start. Colours left off do not survive reopening the project.

**How can I see the frame without editing handles?**

Choose a state just below the menu to render all buttons without editing handles. At Fit, the menu and the state controls fit in the viewer together. Press the same state again to return to editing.

**Why is the normal button text different from the base colour?**

Select the button to see which normal colour takes priority. You can clear a button’s own normal text colour there or jump to the shared setting with Show normal colour for all buttons. For the base text colour, choose Follow menu or Custom under Colour source. A mixed selection has different colours or sources. The colour set dialog previews changes immediately. Cancel restores the previous colours. After OK, one Undo restores the whole set.

**How can I reuse a button’s style without changing its link?**

Right-click the original button and choose Copy style. Select the destination, right-click it and choose Paste style. Shift-click to select several destinations at once. Positions, links and labels stay in place. Image buttons skip text settings.

**Can I try a menu setting and get the previous one back?**

In Properties, the background names the file used for output. Switch between the image and video there. A fixed repeat count restores the ending after repeating forever. If its destination is gone, playback stops. Holding the last picture offers to clear the loop point, delayed buttons and fade-out. Turn holding off to restore them. Without a loop point or fade-in, buttons appear immediately. Set either time again to restore the delay.

**How do I switch a button effect or image without losing its settings?**

For a button, choose no transition, an automatic effect or a video. Returning to automatic restores the effect and duration. A link that cannot use the ending or transition lists what would be removed. Changing to an image explains how to replace a text highlight. Replacing an image keeps its position and asks before shrinking its width. Switching back to horizontal text restores the wrapping width. Vertical text remembers its own height. Temporary choices last during this edit and are cleared by Undo or reopening the project.

**Can I line up a repeated logo without changing when it appears?**

Select the picture or text over the video and open **Use for other titles…**. If it appears more than once, choose the copy by time and coordinates. Select only position to keep its size and timing. Adding a new copy takes all settings.

**How do I start a DVD title on camera 2?**

Add the second video in the title’s Angles section. Give one menu button the Angle 2 link and another the link to the title. Choose the camera first, then play the title. Switching during playback takes effect at the next switch point, usually about a second later. The Angles section links to existing angle buttons. Blu-ray uses the player’s Angle key and may pause briefly.

**Can I replace just one copy of a logo over the video?**

Select it on the timeline and choose another imported picture in Properties. Compare both versions before applying. Keep the new proportions or, if you entered a height, stretch the replacement to the same box. The position, timing, fades, rotation and other copies stay put. Turn on Keep aspect ratio to resize both dimensions together. With automatic height the picture follows its cropped proportions.

**Can I reset the brightness without losing my crop?**

Type a percentage beside the slider for an exact value. In Adjust, use the arrow beside a value to restore its default. You can also reset a group, such as colours or crop. Only Reset all adjustments clears every group. If a menu picture or background fails to load, use the retry button by the picture to see the saved adjustments again.

**How do I fade a shadow without fading the lettering?**

Select the text over the video, enable Shadow and lower the percentage beside its colour. The outline and the letters each have their own percentage. Change the distance and line spacing while watching the same frame. On menu buttons, font, size, bold and italic are shared across states. Use the state colours to make selection stand out.

**Where did my fade go when I moved a clip to the end?**

The fade belongs to the clip leading into the join. At the end it waits. You can remove it there, move the clip back or choose between keeping the fade and cutting when you add a clip. Use Preview join to watch the end of one clip and the start of the next.

**Can I change the transitions of several buttons without changing their links?**

Shift-click the buttons and choose a made transition in Properties. Changing the effect keeps individual durations. Editing seconds changes only buttons with an automatic effect. The list explains which destinations and transition videos are left alone. Removing an effect clears its duration too.

**How do I change the Web player language?**

Use the language button beside the remote to switch between Japanese and English. The remote starts in the browser language when supported. The disc keeps its own labels. A button without text uses its action, such as the title name and chapter number. Switching languages keeps the current selection.

**Why does my DVD start in a different place on my player?**

In the report, expand **Playback starts in the wrong place?** Turn off resume. In VLC use Open Disc with DVD menus enabled. Compare the first screen with the report, then choose a title in the report to see its chapters. mpv bypasses menus and may pick the longest title. To check title 1 use `mpv --no-resume-playback --dvd-device=demo.iso dvd://0`. For title 2 use `dvd://1`. Omit `--start` because even `--start=0` or `--start=#1` can skip the opening frames.

**Why is the first sound on my Blu-ray cut short?**

Some players skip the first packet of AC-3 audio when it starts just before the picture. Build the disc again from the project. oncemore aligns the first packet of the AC-3 it encodes with the first picture, including when it reuses an older encode. This leaves your source files and copied audio tracks unchanged.

**Can I set the number of copies while the disc check loads?**

Yes. Turn on automatic copies and enter the number to burn. You can also set a start time. The dialog keeps both values when the disc report or drive list arrives. The start time applies to the first disc. For the following copies the drive waits for a blank disc.

**Can the disc check confirm camera changes on my player?**

The report lists angle counts. On a DVD or Blu-ray player, change cameras during playback and just after a chapter jump. Check that the scene continues. A DVD switches at the next switch point. For a different first frame, choose a camera in the DVD menu before playback if available. A Blu-ray may pause briefly.

**Which project did the disc check use?**

The report gives the time of the check and its source. A previous check may have used a different version from the one used to build the disc. Clear both comparison boxes to check the disc alone. If only content differs, check the project version first.

**Will splitting a DVD improve picture quality?**

When Check warns about a low average rate you can split the show even if it fits. A fixed bitrate stays fixed, so choose automatic or increase it on the copies. A single recording needs a chapter inside the kept part. Each new project includes its own local media. Allow room for both copies.

**Can I compare files before replacing one?**

Right-click a file and choose Replace asset. An unused file has no uses to replace. Choose a source in the project and pick a replacement explicitly, even for identical filenames. Compare the paths, types and pictures side by side. Click either picture to return to its file selector. The checked uses determine which picture or sound is required. OK waits for that check.

**Why can’t I apply the list of chapter names?**

Read the status beside OK. If the counts differ, jump to the names or the detection settings, correct them and select Find again. The status shows when the new list is ready.

**Can I see how two photos move and change over?**

In an automatic slideshow, choose Set zoom on the photo, click to place the inner frame and set the amount and direction. Use slideshow zoom clears that photo’s override. Preview this pair plays the photo and the next one without sound. It keeps the timing fitted to the music and the zoom direction each photo has in the full show.

**Will a shorter replacement cut off my music?**

Right-click the music or a clip on the timeline and choose Replace asset. Check the selected uses and the new file length before applying. The dialog lists affected ranges or repeat intervals. You can also select all uses and undo the replacement in one step.

**Which audio and subtitles will viewers get on the Web?**

In the title’s audio tracks or in Build, choose a track for Web and MP4 or follow the disc’s initial audio. This leaves the disc order intact. Web starts with the default subtitle track or, if none is set, the first forced track. The editor and Build name any forced tracks that will be missed. Viewers can turn subtitles off. Include essential translations in every language or place them as text over the video.

**Will the last subtitle still fit if I delay the track by half a second?**

For an external file open **Compare subtitle times…**, choose Later and enter 0.5. Check the original and adjusted times and any lines outside the title. Applying replaces the previous offset and leaves the file unchanged. You can enter the delay while the title length loads. The comparison and Apply button become available when loading finishes.

**How can I change the length of a slideshow?**

Press the total above the monitor to go to the first picture’s duration, the option to fit to music, or the manual advance time, depending on what sets the length. For a disabled copy or loudness setting, hover over the control to see what it needs.

**How do I reach overlapping buttons on a title?**

Look for the time range and both IDs in the title’s button list. Press either ID to seek to the overlap and edit the position. Start and end have separate rows with milliseconds. The four fields below show X, Y, width and height. Buttons that appear at different times can share a place.

**Where do chapters start in a joined MP4?**

Select the joined MP4 in Build to see estimated chapter times and names for the selected titles in order. The estimate takes trims into account. When a duration is unknown the later times are marked pending. Including title names leaves the disc’s chapter names intact.

### Menu frames {#faq-uniform-frames}

**How do I match the frame on every thumbnail?**

In Properties for a disc, menu or chapter menu, turn on **Match frame widths across all menus** or enter a width in pixels. This one setting covers the normal, selected and pressed frames, including automatic chapter pages, thumbnail borders and rectangle borders. It keeps the colours and which frames appear. Turn it off to recover each width, even after reopening the project.

**How can the thumbnail and its caption share one line?**

For a caption just below a thumbnail, enable **Align adjacent thumbnail and caption frames with one divider**. Check the menu preview and check the project after increasing the width. Move crowded buttons apart or choose a smaller width. Lines drawn into image files and custom masks are unchanged. The width is in menu design pixels. HD output scales with the picture and DVD rounds to whole columns.

**How do I find uneven thumbnail rows?**

In a menu with several thumbnails, use **Check thumbnail layout**. Choose a reference and inspect the counts for picture size, top edges, horizontal gaps, caption spacing and text size. Compare both diagrams before applying. Undo restores the group. Check the rendered captions too.

### Which one do I use? {#faq-which}

**Do I need the menus called `program`, `program-2`...?**

No, not if you have a chapter menu with thumbnails, or your own menu that
leads to every act. They are the list of names that **Add chapters from a list
of names…** makes. The chapters stay when you delete them. [A menu of names or
a chapter menu](#names-or-chapters) says what to change first.

**What are the menus called `top`, `scenes`, `menu1` or `classic1`?**

Ordinary names with no special meaning. `top` is the first menu of a built-in
preset, `scenes` its chapter menu (listed as "Chapters (title)"), and `menu1`
or `classic1` a menu made blank or from a template. The name of a menu you
edit is its **ID** in Properties. Change it as you like: everything that
points to the menu is changed with it. It is not shown on the disc. See
[Menus](#menus).

**I added or deleted a chapter, and the menu of names does not match. How do I put it right?**

Open the menu of names in the list and press **Make it again from the chapters** in its properties. The same button is above the title's list of chapters when they do not match. Its look and what you added stay.

**Should I use a menu of names or a chapter menu?**

A chapter menu if people choose by the picture, a menu of names if they choose
by the words. One of the two is enough. See [A menu of names or a chapter
menu](#names-or-chapters).

**Chapters in one title, or a title for each part?**

Chapters, if it was filmed in one take and is watched from start to end.
Separate titles, if each part stands alone and should go back to the menu when
it ends: **When it ends** is set for a title, not for a chapter. See
[Chapters](#chapters) and [Titles](#titles).

**Several files: join them, play all, or a playlist?**

Join them if they are one show in several files (**Join files into one
title**). Use the link **Play all** if every title should also play one after
another, in the order of the Timelines list. Make a playlist if only some
titles or chapters should play, or in another order. See [Start and end, and
files joined](#trim) and [Playlists](#playlists).

**Disc image, folder or disc: which output?**

**Disc image (.iso)**, if you are not sure. It is one file that you can play
to check, burn as often as you like, and keep. Choose the folder if another
program asks for `VIDEO_TS` or `BDMV`, and the disc if you want one copy now.
See [Checking and building](#build).

**DVD, Blu-ray, AVCHD, web or MP4?**

DVD, if you do not know what people will play it on. Blu-ray, if they have a
Blu-ray player and you want HD. AVCHD is a Blu-ray for a memory card or a
USB stick. **Web (HTML5)** keeps the menus and plays in a browser.
**MP4 to share** is plain video with no menus. One project can be built as
each of them: choose the format in the Build panel. See [Blu-ray](#bluray),
[AVCHD](#avchd) and [The web version](#web).

**Can I make a 4K disc?**

Yes, as an experiment. It needs an Ultra HD Blu-ray player, and not every one
reads a home-made 4K disc. Try one disc before you make several, and make an
ordinary Blu-ray as well to be safe. See [4K Blu-ray](#uhd).

**My 60p recording looks less smooth on the disc. Can it stay 60p?**

Yes, in two ways. In Build, choose **AVCHD (memory card, USB stick)** as the
**Format** and the smoother of the two under **Motion**: it keeps 1920 × 1080
at 59.94 pictures a second, for a player made for AVCHD 2.0 only. Or make a
**Blu-ray** with a picture of 1280 × 720: it keeps the pictures too and plays
on every Blu-ray player. See [AVCHD](#avchd).

**Should I copy a recording into the project or link it?**

Copy it (drop it onto the window) if there is room: the project folder then
holds everything. Link it (**File > Import as > Link a recording…**) if it is
too big to have twice. A linked file must stay where it is. See
[Assets](#assets).

**A still menu or a motion menu?**

A still one, unless the movement matters: it takes less time to make and less
room on the disc. A motion menu has a video behind the buttons, or thumbnails
that play. A still menu can have music too. See [Menus](#menus).

**Quick disc or a new project?**

**Quick disc…** if a title for each file, chapter menus and one top menu are
enough: it makes all of that and builds. You can change the project afterwards
like any other. Use **New project…** if you want to lay out the menus first.
See [Getting started](#start).

### What can I delete? {#faq-delete}

**What happens to the buttons when I delete a menu or a title?**

Links to it become *Stop*. oncemore lists them before it deletes, and **Edit >
Undo** brings everything back. Afterwards **File > Check project** shows what
leads nowhere. See [Links and navigation](#links).

**I cut a menu to move it in the list. Do its links come back when I paste it?**

Yes. Pasted in the same project, everything that led to it before the cut leads
to it again; a link you changed yourself in between stays as you left it. A
title and a menu's button do the same. To change the order alone, drag its row
in the Project panel: that is quicker. See [Menus](#menus).

**I unticked a title's chapter menu. Is everything I set for it lost?**

No. Tick it again before you close the project, and its settings (background,
colours and the rest) and the links to it are back. See [Menus](#menus).

**Why can I not delete the menu "Chapters (title) 1/5"?**

Because the app makes it from the title's chapters. Untick **Generate a
chapter menu with thumbnails** in the title's properties and all its pages go.
See [Menus](#menus).

**Does deleting a title delete my recording?**

No. The file stays in `media/`. To take it out too, right-click it in the
Project panel and choose **Remove from project**: it is moved to the folder
`removed`, not deleted. See [Assets](#assets).

**I took a file out of the project by mistake. How do I get it back?**

Choose **Edit > Undo**, or press *Undo* beside the message at the bottom of the
window. If you closed the project since, the file is in the folder `removed`
of the project: drop it onto the window. See [Assets](#assets).

**May I delete the original video after I import it?**

Yes, if it was copied (dropped onto the window): the project has its own copy
in `media/`. No, if it is marked ⇢ in the Project panel: that is a link to the
original. See [Assets](#assets).

**What does the Delete key take out?**

What you clicked last: a button over the video (its box lights up), an object
on a menu or a file. A title, menu or playlist goes only after a click on its
row in the Project panel. **Edit > Undo** brings it back. See [Buttons over the
title](#title-buttons).

**The project takes a lot of room. What can go?**

First `.oncemore-cache` (hidden in the Finder): the next build makes it again,
only slower. Then the discs in `output/`, if you can wait for a new build, and
`removed/`, if you need none of those files. Keep `media/` and
`project.oncemore.json`: without them the disc cannot be made again. Do it
while no build is running. See [Projects and saving](#projects).

### Menus and the remote {#faq-remote}

**Can the app choose the pictures of the menu?**

Yes: **Menu > Make menus from a design…**. It passes over dark, blurred and
empty scenes. It does not know faces, so look at the pictures; press another
one, or take the moment you want with **Choose the scene…**.

**Can each menu have a picture of its own?**

Yes. **Change picture…** over a menu changes that menu's; **Background image** in
its properties takes any picture.

**What appears first when the disc goes in?**

What **When the disc starts** says in the disc's properties. On **Automatic**
it is the first menu in the list, or the first title if there is no menu. The
Project panel marks it with ◉. See [Links and navigation](#links).

**Can a video play first, and the menu come after it?**

Yes. Make the video a title, choose it under **When the disc starts**, and set
that title's **When it ends** to your menu. If you leave *Stop* there, the
disc stops after the video. See [Links and navigation](#links).

**What happens when a title ends?**

What the title's **When it ends** says. On **Automatic** it goes to the menu
the disc starts with, or else to the first menu. A button can send the title
it starts somewhere else: **When it ends (override)** in the button's
properties. See [Titles](#titles).

**What do the remote's Menu and Title keys do?**

Both open the first menu unless you choose another. The Menu key is set for
each title (**Menu key opens**), the Title key once for the disc (**Title /
Top Menu key opens**). On a Blu-ray the Menu key's menu is the title's pop-up
menu. See [Links and navigation](#links).

**On a Blu-ray, the menu is shown over the playing video. Why?**

Because a menu is chosen at **Menu key opens** in the title's properties. On a
Blu-ray that is a pop-up menu, whose buttons are shown over the picture. Choose
**The menu the disc starts with** there and build again: the remote's Top Menu
key goes back to the menu screen. See [Pop-up menus](#popups).

**How do I take a link away?**

In the **Flowchart**, right-click the button or the line and choose **Take the
link away**. For the disc's start and what follows a title it is **Back to
automatic**. See [Flowchart](#flowchart).

**Linking everything one by one is tedious. Can it be done at once?**

It can. Press **Connect automatically…** over the **Flowchart**: it lists what is not connected yet, and where each would go. Untick what you do not want, and press **Connect**. What you linked yourself stays as it is. See [Connect automatically](#flowchart-auto).

**Can I change several buttons at once?**

Yes. Hold Shift and click each of them, or drag a box around them. What you
change in Properties (**Size**, **Colour**, **Outline**, **Bold**,
**Highlight** and more) is then for all of them. See [Objects on a
menu](#menu-objects).

**Why does the Return key do nothing in a menu?**

Because no menu is chosen for it. On a DVD, choose one under **Return key goes
to** in the menu's properties. A Blu-ray cannot have this, so put a back
button on the menu. See [Menus](#menus).

**The menu's music starts again and again. Can it stop?**

Yes. A menu repeats until someone presses a button. Tick **Hold the picture**
in the menu's properties: it plays once and then stays, with its buttons
working. See [Menus](#menus).

**Can I find a misspelt name before the disc is burned?**

Yes. Choose **File > Final Check** and paste the names of the programme or the cast list into **Compare with a list of names**; an Excel sheet can be opened too. Letters that are different on the disc are marked, and names that are nowhere on it are listed. See [Final Check](#final-check).

**How do I try the buttons before I burn?**

With **File > Try the disc (Project Preview)**: a remote on the screen, and
the same rules as on the disc. **View > Show the menu as on the disc** only
shows how one menu will look. See [Project Preview](#preview).

### Chapters {#faq-chapters}

**Can a menu button play from a particular chapter?**

Open the title, then the menu. Drag a chapter from the Timelines panel onto the button. If media details arrive during the drag, the list waits until you finish before it refreshes.

**Can I move a chapter?**

Yes. Drag its mark on the Timeline or over the slider under the picture, or
type its time in the list of chapters below the picture. Its name and the
buttons that play it go with it. The first chapter always stays at the start.
See [Chapters](#chapters).

**Can I use the markers I set in DaVinci Resolve?**

Yes. Choose **File > Use from DaVinci Resolve…** once, and Resolve's own menu sends the rendered timeline here with a chapter at each marker. With a video you rendered already, export the markers as an EDL and choose **Import chapters from a file…** on the title. See [Chapters](#chapters).

**Can I rename a chapter after I made the menu?**

Yes. Click the chapter's number in the timeline, or the chapter in the chapter menu's picture, and type the name.
When the number at its start changes, the numbers after it can move with it. The chapter menu and the menu of names take the new name. See
[Chapters](#chapters).

**Can I add a chapter later?**

Yes, and the other buttons still play their own chapters. The chapter menu
with thumbnails shows the new one by itself. A menu of names, or a menu you
made, gets no button for it: add one, or make the list again. See
[Chapters](#chapters).

**Where does a chapter of a slideshow begin?**

Where the transition into its picture is over and the picture is all there, so that choosing it in the menu shows that picture at once. Without a transition it begins where the picture changes.

**How many chapters can a title have?**

99 on a DVD, 999 on a Blu-ray. The numbers for titles are the same. A list of
names holds up to 99. See [Chapters](#chapters).

**The names are one act off. How do I fix it?**

Look at the first name: it belongs to the very start of the recording. If
something else comes first (an opening, an announcement), give that part a
name too, or use **Skip at the start**. Then make the list again. See
[Chapters](#chapters).

### Pictures and letters {#faq-look}

**Can a chapter menu have a picture behind it? Another one on each page?**

Yes. Open the chapter menu and click an empty part of its picture. In Properties on the right, choose a picture under **Background image**, or bring in a new one with **Import…**. For one page alone, first choose **Only page 2** at the top (it has the number of the page you see). You do not need to convert it to ordinary menus. See [Menus](#menus).

**I want PLAY and other words in a row under one large picture, and it says that they overlap. What can I do?**

Select the button that has the picture. At the top of Properties press **Only around its text** for a frame around the text, or **Only the text (no frame)** to change just the colour of the text. The button's area is then around its text alone, and the others fit beside it. In the web version, press the text to play, not the picture. See [Button highlights and colours](#highlights).

**How do I take away the frames around the buttons?**

To have a frame only on the selected button, click a button and untick **Frame colour, not selected** in the **Colour set** in Properties. To have none at all, choose **Only the text (no frame)** under **Highlight** too. Then only the colour of the text changes, so choose one that differs from the text's own. See [Button highlights and colours](#highlights).

**Can a text glow?**

Yes. Click the text or the button and press **Neon** in Properties; **Glow** below it has the colour and the size. For a light only around the button selected, put a number in **Highlight glow** in the menu's Properties. That one works on Blu-ray, 4K Blu-ray and Web. See [Button highlights and colours](#highlights).

**The frame of PLAY, which has a thumbnail, is larger than the others. Can they be the same?**

Yes. Click PLAY and press **Only around its text** at the top of Properties. For the other buttons, choose **Frame around it** under **Highlight**. With the same text size the frames are the same size. In 2.3.1, **Only around its text** drew a slightly larger frame. See [Button highlights and colours](#highlights).

**The arrow keys do not go to a button I added. Why?**

The left and right keys of the buttons beside it lead past it. In versions up to 2.4.0 this happened to a button put between BACK and NEXT of a chapter menu converted to ordinary menus. Press **Join them in order** in the bar at the top. A button you add from now on is joined from the start. The up and down keys, and every key you set yourself, stay as they are. See [Links and navigation](#links).

**I drag PLAY and its picture stays behind. Can they move together?**

Yes. Click the button and tick **Move the picture and the words together** under **Thumbnail** in Properties. Before 2.4.0 they moved together unless you said otherwise. See [Menus](#menus).

**I cannot read the words of a chapter menu on my background. Can they have another colour?**

Yes. Click an empty part of the chapter menu's picture and choose **Text colour** in Properties. It is for every page, or for one after you choose **Only page 2** at the top. See [Menus](#menus).

**Can one chapter have no name on the chapter menu?**

Not while the app makes the menu: a chapter without a name is called *Chapter 2* there, by its number. To leave out all the names,
untick **Labels under the pictures** in the title's properties. For one alone, use **Convert to ordinary menus…** and then leave
that button's words empty. See [Menus](#menus).

**A thumbnail is black or shows the wrong moment. Can I change it?**

Yes. When chapters are black, the **Assistant** at the top says which, and **Choose bright pictures** puts them all
right. For one chapter, open the chapter menu, click the chapter in the picture and choose
the moment under **Thumbnail** with the slider, the buttons for 3 seconds, 1 second and one frame or **Next bright picture**, then press **OK**. ▶ plays the video, and pressed again takes the picture in view; the time can be typed too. After converting the menu to ordinary menus, right-click the button and choose **Edit the thumbnail and the name**. Or, while
watching the title, move the playhead to a good picture and press **Thumbnail** beside the chapter.
A yellow time means that a frame is set: press at another place to choose again, and at the same
place to go back to automatic. For all of them, change **Thumbnail offset (s)** in the
disc's properties: pictures are taken 1 second after each chapter starts
unless you set another time. See [Chapters](#chapters).

**A chapter's label breaks in the wrong place. Can I choose where?**

A break inside 『』 or ( ) is moved before the bracket when the rest fits the second line. For another place, open
the chapter menu from the list, click the chapter in the picture (or its number in the timeline), press Enter where the second line starts and
press **OK**.

**A long name is cut off with "...". What can I do?**

Give it more room or a shorter name. In a chapter menu, lower **Chapters a
page** or **Label size**; a long name already takes two lines there. In a menu
of names, choose fewer columns under **The menu's look** when you make the
list. See [Menus](#menus).

**How large should letters be for a TV?**

12 or more; larger is safer. A DVD menu is only 720 × 480 (or 720 × 576)
pixels, so small letters blur. Look at the menu with **View > Show the menu as
on the disc**. See [Menus](#menus).

**Can I use my own font?**

Yes. Add its `.ttf` or `.otf` file to the project, then choose it under **Disc
font** in the disc's properties, or for one text in its own. Emoji cannot be
drawn. If a font lacks a character, the build stops and says so. See [When
something goes wrong](#trouble).

**Can a thumbnail have a frame that is always there?**

Yes. Click the thumbnail and tick **Border** in Properties; its colour, thickness and size are yours to choose. If you had put a rectangle behind the thumbnail to serve as a frame, delete that first. See [Menus](#menus).

**One line of the rectangle behind my thumbnail is missing on the disc. Why?**

In versions up to 2.4.0, a picture whose X or Y was odd stood one pixel nearer the top or the left on the disc, and hid a thin line. Now it stands where the menu shows it. A menu made before is put right when the disc is built again.

**Can a button be a thumbnail alone, with no words?**

Yes. Double-click the thumbnail on the menu, leave **Words on the button**
empty and press **OK**. See [Menus](#menus).

**I emptied a text and its words came back. How do I take it away?**

Click it once, so that it is chosen, and press Delete. A text or a button with
nothing in it could not be seen on the disc, so its words come back. A button
with a thumbnail can be without words. See [Menus](#menus).

**A picture stays behind the words, even with Bring to front. Why?**

The disc draws every menu in the same order, from the back: rectangles,
pictures, thumbnails, words. **Arrange** changes the order among things of the
same kind. Move the picture beside the words; words that should lie under a
picture have to be part of a picture themselves. See [Menus](#menus).

**I chose Right for a text and it did not move. Why?**

**Lines** sets the lines of a text against each other. A single line needs a
**Box width**, and then stands at the right of that box. To bring a text to the
right of the menu, use **Object > Align**. See [Menus](#menus).

**Since the update the lines of a text stand farther apart on the menu. Does my disc change?**

No, the disc is as it was. The menu in the app now shows the lines where the disc
has them. When they are too far apart, enter a number below 0 under **Line
spacing** in the text's Properties. See [Menus](#menus).

**Can a button's words always be yellow, with a line under them?**

Yes. Click the button, make its **Colour** yellow in Properties and tick
**Underline**. The **Frame colour, not selected** under **Colour set** changes every button
of the menu. See [Menus](#menus).

**How do I give the words under a thumbnail the same line as my other buttons?**

Click the button and tick **Underline** in Properties. With letters of the same
size the line is as thick, and as far below them, as the other buttons' own, in
the app and on the disc. Before 1.6.35 the app drew it too near the letters,
and a Blu-ray had the other buttons' lines thinner than the app showed: update
the app, build the disc again and burn it. See [Menus](#menus).

**Can I move the parts of a chapter menu one by one?**

Not while the app makes it. Use **Convert to ordinary menus…** in the title's
properties; then every button and text can be moved. After that the menu no
longer follows the chapters, so finish the chapters first. See
[Menus](#menus).

### Room and picture quality {#faq-size}

**How many hours fit on a DVD?**

About 2 hours on a DVD-5 and about 3 and a half on a DVD-9 before oncemore
warns about the picture. More fits, but the longer it is, the coarser the
picture. **File > Check project** shows it for your project. See [Checking and
building](#build).

**DVD-5 or DVD-9?**

DVD-5, if it fits: that is the ordinary 4.7 GB disc. DVD-9 holds 8.5 GB and
needs dual-layer blanks (DVD+R DL). Set **Disc size** in the disc's
properties. See [Checking and building](#build).

**It does not fit on one disc. What now?**

Use DVD-9 or two discs. When a DVD is too full or its picture too coarse, the
check shows **Split into two discs…**, which makes two new projects and leaves
yours as it is. See [Checking and building](#build).

**Why does the DVD look less sharp than my recording?**

Because a DVD holds 720 × 480 (or 720 × 576) pixels, however sharp the
recording is. For HD, make a Blu-ray. If the picture breaks into blocks when
things move, the disc is too full: see the question above. If you ticked
**Fast encoding**, build again without it. See [Blu-ray](#bluray).

**Can I put my editor's export on a Blu-ray without encoding it again?**

Yes, and a new title does so by itself. The choice is **How the picture goes on the disc** in the
title's properties. The line below it says whether your file can go on so. For
what to export, see [Without encoding again](#bd-copy).

**I quit while a build was running. Is something left behind?**

No. The encoding stops with oncemore, also when it was paused, and what was
half written is removed. Titles that were finished are kept and used by the
next build. See [Checking and building](#build).

**I built an old project again and the colours are a little different. Why?**

They are right now. An HD video that does not say which colours it has was
taken for an SD one before 2.0, and its reds and greens came out a little off.

**How much free space does a build need?**

About the size of the disc for the encoded titles and once more for the
image; for a DVD also once for its folder. oncemore works it out and says it before it
starts when there is too little. A second build needs less, because the
titles are kept. See [Checking and building](#build).

**I changed one menu. Is everything encoded again?**

No. Titles and menus that did not change are used again. See [Checking and
building](#build).

**Is everything encoded again after I update oncemore?**

No. What an earlier version encoded is used as it is (from 1.6.33 on). Only
when oncemore encodes in another way is it done once more.

**My Stop or Resume button does nothing on a Blu-ray.**

A Blu-ray's button has no such command. The check names the buttons that do
nothing: give them a title or a chapter. On a DVD both work.

### Burning and copies {#faq-burn}

**Which blank discs do I buy?**

DVD-R or DVD+R for a DVD-5, DVD+R DL for a DVD-9, BD-R for a Blu-ray up to 25
GB and BD-R DL above that. Your writer must be able to burn that kind. See
[Many copies of one disc](#copies).

**It says "Nothing was burned". What do I do?**

A fault was found on the finished disc before a blank one was spent. Press
**See what was found**. It is a mistake of oncemore or damage to the file,
not of yours: tick **Encode everything again** and build once more. If it
comes back, save the report and send it with the project file. To burn the
disc all the same, press **Burn it anyway…**. See
[Try the disc before it is burned](#try).

**Nothing wrong was found. Will the disc play everywhere?**

Not for certain. The report says what was looked at and what was not; every
player has its own ways. Try the first disc in yours before you burn many.

**Which burn speed is best?**

**Automatic** is fine for good blanks. If discs fail or stutter, choose a
slower **Burn speed**, such as 4×. See [Checking and building](#build).

**It says my disc image is incomplete. Why?**

The file ends before the disc does: a copy or a download was not finished, or
the disk was full. The message says how much of it is there. Copy it again, or
build the image again; no blank disc is used up. The same is said where you
import a disc's titles.

**I closed the burn dialog. Is the disc still being written?**

Yes. The button in the status bar, at the bottom of the window, says how far it
is. Press it to see the dialog again, or to stop the burn there.

**It has been "Burning the disc" for a long time. Has it stopped?**

It is most likely still at work: after writing, the drive reads the whole disc
back and compares it. A full 25 GB Blu-ray takes about 25 minutes to write at
4×, and about as long again to read back. When the burn began is the time the
disc image (.iso) was modified, which the Finder shows. While the drive's lamp
blinks or the disc can be heard turning, wait: taking the disc out or the cable
off spoils it. If more than two hours have gone by and both lamp and sound
have stopped, press **Cancel**, put a new disc in, and burn the image again with
**File > Burn a finished disc…**. Nothing is encoded again.

**Is the burned disc checked?**

Yes, on a Mac: the writer reads every disc back and compares it with the
image. The dialog says whether it matches. See [Many copies of one
disc](#copies).

**How do I make many copies?**

Build a disc image once, then use **File > Burn a finished disc…** and **Burn
another copy**. Several writers can burn at the same time. See [Many copies of
one disc](#copies).

**Can I burn it with another program, or on another Mac?**

Yes. Give it the `.iso` and choose its command for burning a disc *image*. Do
not copy the `.iso` onto a disc as a file: a player cannot play that. See
[Many copies of one disc](#copies).

**What do I give a duplication or pressing company?**

Ask them first which form they take. If they take a disc image, give them the
`.iso`; if a folder, build that. Burn one disc and play it all through before
you order. **File > Print files** makes a case insert and a disc label as PDF.
See [A case insert and a disc label](#print).

### On the TV and the player {#faq-player}

**The disc does not play. Where do I start?**

Find out whether it is the disc or the content. Play the `.iso` with VLC. If
that works, burn again on a good blank at a lower speed. A Blu-ray needs a
Blu-ray player. *Player test disc* in **New project…** shows what your player
can do. See [When something goes wrong](#trouble).

**On my computer the menus and videos run on as one film. Is the disc broken?**

Probably not. Some video players open an `.iso` as one long video and know
nothing of DVD menus. Open it with VLC, or use the Project Preview. See
[Project Preview](#preview).

**I chose a video to play when the disc starts, but the main film starts. Why?**

First look at **When the disc starts** under Disc Info in **Build**. If it names
another video, press it, choose the right one and build again. If it is right,
it is the player: one that knows nothing of disc menus does not use the disc's
settings and starts with the longest video. They are not used either when you
open the disc's folder or one of its `.m2ts` files. Open the `.iso` with VLC, or
use the Project Preview (only with a DVD, VLC skips the first video and starts
on the menu). See [Checking and building](#build) and [Project Preview](#preview).

**The end of my video is cut off, and the menu comes. Why?**

A player reads the disc ahead of what it shows. It seems that some go to the
menu as soon as they have read a video to its end, and drop what they have not
shown yet. On a Blu-ray, eight seconds of black follow the video, so that it is
the black that is cut. If that is not enough, make **Black added to the end of a
video** longer in the disc's properties and build again (a disc made with oncemore
1.6.31 or before has no black). See [Blu-ray](#bluray).

**The buttons of my Blu-ray's menu stop working after a while. Why?**

On a disc made with 1.6.33 or earlier, a menu with a **Fade in from black** or
a **Repeat from** lost its buttons when it had repeated once. 1.6.34 puts that
right: update the app and build the disc again. Videos encoded with 1.6.33
are used as they are, so nothing is encoded from the start.

**Why are there black bars, or a stretched picture?**

Bars appear when the recording and the disc have different shapes, such as an
old 4:3 video on a 16:9 disc. **Another shape** in the title's properties
fills the frame instead and cuts the edges. If people look too wide or too
thin, the title's **Aspect ratio** is wrong. A 16:9 menu on a 4:3 TV always
has bars above and below. See [Titles](#titles).

**Why are the edges of my menu cut off on the TV?**

Because a TV may hide a little of every edge. Turn on **View > Show safe
area** and keep words and buttons inside it. See [Objects on a
menu](#menu-objects).

**NTSC or PAL?**

The one used where the disc will be played; if you send it abroad, ask first.
NTSC is 720 × 480 pixels at 29.97 frames a second, PAL 720 × 576 at 25. Set
**TV standard** when you make the project, or in the disc's properties. See
[Projects and saving](#projects).

**Do I have to set a region code?**

No. oncemore writes no region code and no copy protection. For a disc that
goes abroad, think of NTSC or PAL instead. See [Known limits](#limits).

**Why is the highlight beside the button on an old TV?**

Because the page has more than 18 buttons. On a 16:9 DVD, keep to 18 or fewer
on a page and it stays on the buttons on a 4:3 TV too. See [Menus](#menus).

### Sound and subtitles {#faq-sound}

**One title is louder than the others. Can I even them out?**

Yes. **Timeline > Compare how loud the titles are…** shows how loud each one
is; press **Make them all -23 LUFS** there. For one title, use its own **Loudness** or **Volume (dB)**. See [Sound and
subtitles](#audio-subtitles).

**Is 5.1 sound kept?**

Only if you say so. Choose **5.1 surround** under **Channels** in the title's
settings; otherwise it is mixed to stereo, and the check tells you. Joined
clips and MP4 or web versions have one sound track. See [Titles](#titles).

**How do I put music in a menu?**

Drop a sound file onto the menu, or choose it under **Music** in the menu's
properties. The menu lasts as long as the music unless you fill in **Menu
length (s)**. See [Menus](#menus).

**The sound is ahead of the picture, or behind it. Can I move it?**

Yes, with **Sound delay (ms)** in the title's properties. A positive number
plays the sound later. See [Sound and subtitles](#audio-subtitles).

**I changed or deleted a subtitle by mistake. Can I get it back?**

Yes. **Edit > Undo** takes the changes of the subtitles back one at a time. The
file as it was when you imported it is also kept beside it (`name.srt.bak`).
See [Sound and subtitles](#audio-subtitles).

**Can two subtitles be shown at the same time?**

No, a disc shows one at a time. Write both lines into one subtitle. When two
in a file you import start together, they are shown as one. See [Sound and
subtitles](#audio-subtitles).

**The subtitles are gone after a title with buttons over it. Why?**

The DVD was made with oncemore 2.1.0 or older, where such a title switched
the subtitles off for the rest of the disc. Build it again with a newer one
and they stay on; the videos already encoded are used as they are. On a disc
you burned before, choose them again in the menu or with the remote's Subtitle
key. See [Buttons over a title](#title-buttons).

**The buttons over a title do not light up in VLC. Is something wrong?**

No. The disc says which one to light, and VLC does so in menus only. There
they can still be pressed, with the arrow keys and Enter. See [Buttons over a
title](#title-buttons).

**Why are the start and the end of a title grey?**

The title has something that needs all of its recording: more than one sound
track, another angle, or sound or video copied as it is. The words under the
buttons say what to take out first. To add one of these to a title that has a
start or an end, press **Keep all** under **Start and end** first. See [Start
and end](#trim).

**One subtitle does not show. Why?**

Use **File > Check project**. A subtitle that ends before it starts, or starts
after the end of the video, is never shown, and the check says at what time the
first one is. Correct its time in **Subtitle cues**. See [Sound and
subtitles](#audio-subtitles).

### Projects and files {#faq-project}

**Where is the ISO my AI assistant built?**

Look in the output folder inside the project. When MCP build_status reports completion, the same reply includes the ISO path under result.iso on success or the reason under error on failure.

**I dropped a file on the window, but it is not in my title. Why?**

In most places a dropped file goes into the project only. To put it into a
title, drop it on that title's **Timeline**. A slideshow, and a title that has no
recording yet, take it anywhere in the Monitor too. The place that takes it is
outlined while you hold the file. See [Titles](#titles).

**How do I change the order of the titles?**

Drag a title up or down in the Project panel. Menus and playlists move the same
way. If the list is sorted by one of its heads, click that head until its arrow
is gone first. See [Titles](#titles).

**Can a build replace one of my recordings by mistake?**

No. When the name or the folder you choose for a disc, an image or an MP4 is
one of the project's own files, or would replace a folder with one of them in
it, nothing is made and the message says which file it is. Choose another name
or folder. See [Checking and building](#build).

**How do I open the project I made before?**

oncemore opens the last one by itself. For another, choose **File > Open recent
project** or **File > Open project…**; the New Project dialog has both at its
top too. See [Projects and saving](#projects).

**I gave a new project the name of an old one. Is the old one gone?**

No. oncemore says that a project of this name is there and changes nothing.
Type another name, or press *Open that project*. See [Projects and
saving](#projects).

**Why can I not add my photo or my PDF?**

Some kinds of file cannot be used, such as PDF and the photos some phones take
(HEIC). Open the file on your Mac, export it as JPEG or PNG, and drop that onto
the window. See [Assets](#assets).

**Do I have to save?**

No. Every change is saved by itself. If a save fails, a red bar at the top
says so. See [Projects and saving](#projects).

**Can I go back to how it was yesterday?**

Usually. **Edit > Undo** goes back step by step while the project is open. For
earlier, use **File > Revert to a saved version…**: the last 30 versions are
kept. See [Projects and saving](#projects).

**How do I move a project to another Mac?**

Copy the whole project folder. Recordings marked ⇢ are links and do not come
along: copy those files too, then find them on the other Mac with **File >
Locate asset…**. See [Assets](#assets).

**Can I use last year's disc for this year's show?**

Yes. Open last year's project, choose **File > Save project as template…**,
and start this year's from it: the menus and settings come along, the
recordings do not. **Save as…** copies the project with its recordings
instead. See [Projects and saving](#projects).

**A menu template or a project template?**

A menu template to use one menu again (**Save menu as template…**), a project
template to use the whole disc's shape again (**Save project as template…**).
See [Menus](#menus) and [Projects and saving](#projects).

**I only have the disc, not the project. Can I still use it?**

Yes: **File > Import from disc…** takes the titles of a DVD or a Blu-ray
back, with chapters and subtitles, and its menus when you tick them. See [A disc read
back](#import-disc).

**Where is the finished disc?**

In `output/` in the project folder, unless you chose another **Output folder**
in the Build panel. **File > Show project folder** opens it. See [Checking and
building](#build).

**Can I put the programme or photos on the disc as files?**

Yes. Choose **File > DVD-ROM content…** and tick the files or folders. They are
on the disc when it is opened on a computer; a player does not show them. See
[Checking and building](#build).

### The app itself {#faq-app}

**A command is grey. What is it waiting for?**

Hold the pointer over it: it says what is missing, such as a text to click first.
On a chapter menu that is made automatically, most commands wait until you press
**Convert to ordinary menus…** in Properties. See [The workspace](#workspace).

**The preview covers what I am working on. Can I move it?**

Yes. Drag it by its title, or make it smaller at its lower right corner. Esc
closes it. See [Project Preview](#preview).

**How do I update oncemore?**

**Help > Check for Updates…**, then **Check** and **Download**. Quit oncemore,
unzip the file, and put the new Oncemore.app in Applications in place of the
old one. Versions before 1.5.0 cannot download it themselves: get the zip from
oncemore's releases page on GitHub.

**Are my projects kept when I update?**

Yes. Projects are folders of their own, outside the app, and your settings and
templates are not inside it either. See [Projects and saving](#projects).

**Which version do I have?**

Choose **Help > About oncemore**. **Help > Check for Updates…** shows it too.

**How do I get the light or the old look back?**

In *Edit > Preferences…*. *Theme* has *Light*, and *Auto*, which goes with the
Mac's own appearance. *Skin* has *Classic*, the mid-grey look with blue for what is
chosen; its rows are lower, so a list shows more of them. Both are kept, and
neither changes the disc.

**What does the app ask the first time?**

Three things. It starts with a new project (later it opens the last one you
used). It asks whether to look for updates at each start; either answer is
fine, and **Preferences…** changes it. When a long job ends while you use
another app, the Mac asks whether oncemore may send notifications. Without
them you only miss the message. See [Checking and building](#build).

**Can I ask an AI how something is done?**

Yes. On oncemore's web site (kajisho5.github.io/oncemore/), under “Ask an AI how
it is done”, copy the text into the AI you use and add your question. The AI
answers from this manual, which is there in a short page for each topic. For an
AI that cannot open links, save the whole manual there and attach it.

**Does oncemore send my videos or anything about me?**

No. Everything is made on your Mac, and there is no account. The app connects
only to GitHub, to look for and download updates, when you ask or if you
turned on the check at start.

**Can I use the Mac while it builds?**

Yes. If it gets slow, tick **Lower priority** in **Edit > Preferences…**. A
build can be stopped for a while with **Pause**; a burn cannot. See [Checking
and building](#build).

## When something goes wrong {#trouble}

* **A file is missing**: the Project panel lists it first; **File > Locate
  asset…** points the project to it again.
* **A video cannot be read**: press *Show 1 issue(s)* at the bottom of the
  window to see which. It is damaged or was not copied to its end: copy it
  again from the camera or the card, or use another file.
* **Buttons overlap**: move them apart until the red outline goes; Check
  project names them. For a button with a thumbnail, **Only around its text** or
  **Only the text (no frame)** in Properties does it.
* **It says that a font has no bold (italic) face**: a text has **Bold** ticked
  in a font without one. Untick it in Properties, or put the bold font file in
  the project too.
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

* DVD highlights have four colours including transparency. Blu-ray supports colour and
  opacity, and the **Highlight glow** too.
* Subtitles use one font for the whole disc (each track can have its own size,
  margin and alignment); emoji are not drawn.
* Sound track *n* and subtitle track *n* have one language on the whole disc.
* Buttons over a title are for DVD, and not yet in a title with subtitles.
* There is no copy protection and no region code, by design.
