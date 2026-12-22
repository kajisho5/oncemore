/* oncemore GUI — vanilla JS, no build step. Talks to oncemore/gui/server.py. */
"use strict";

// ---------------------------------------------------------------- i18n
const I18N = {
  en: {
    check: "Check", build: "Build", drop_here: "Drop files to add them to the project",
    disc: "Disc", titles: "Titles", menus: "Menus", media: "Media", generated: "generated",
    add: "+ Add", add_files: "Drop files here or click to add",
    saved: "Saved", saving: "Saving…", unsaved: "Unsaved", save_error: "Save failed",
    save_failed: "The project could not be saved ({why}). Your changes are only in this window until a save succeeds.",
    err_project_gone: "The project's folder is not where it was ({dir}): moved, renamed, or on a disk that is not connected. Your edits are kept in this window.",
    project_gone_open: "Open it where it is now…", project_gone_leave: "Opened where it is now, the same project keeps the edits made here; another project does not. Go on?", edits_carried: "The edits made before were put into the project again.",
    warn_very_low: "the picture gets only {rate} Mbit/s on average: it will look blocky. Use a DVD-9 (two layers) or split the show over two discs.",
    past_end_n: "{n} chapters of “{t}” are after the end of the video ({end} s).", past_end_open: "Open the title", past_end_delete: "Delete them ({n})",
    no_burner_ask: "No disc drive was found, so the disc cannot be burned here. Make a disc image (ISO) instead? It can be burned later with File › Burn image to disc.",
    result_older: "The project was changed after this was built.", ra_choose: "Choose a file…", ra_pick: "Choose the file to use",
    same_name_ask: "“{name}” was already in the project and is used in it.\n\nOK: use the new file wherever the old one is used.\nCancel: keep both (the new one is “{now}”).",
    files_read_again: "Changed outside the app, and read again: {names}",
    save_conflict: "The project was changed elsewhere (another window, the command line or an agent) since this window read it. Nothing was saved from here.",
    save_other_project: "Another project was opened in another window, so this window can no longer save. Its changes were not saved.",
    save_retry: "Try again", save_reload: "Reload", save_mine: "Save this window's version",
    save_mine_confirm: "Replace the project on disk with this window's version? The version on disk is kept as a backup (File > Revert to a saved version).",
    save_failed_stop: "Not started, because the project could not be saved.", save_failed_leave: "Open the other project anyway? The changes not saved are lost.",
    err_save_conflict: "The project was changed elsewhere since this window read it.", err_save_other_project: "This window shows another project than the one open now.",
    err_io_error: "The disk could not be read or written ({detail}).",
    issues: "{n} issue(s)", no_issues: "No issues", n_warnings: "{n} warning(s)", tools_missing: "Missing tools: {t}", issues_show: "Show {n} issue(s)", issues_replace: "Replace {file}…",
    new_project: "New project", new_hint: "No project in {dir} yet.",
    label: "Disc label", standard: "TV standard", aspect: "Aspect ratio", target: "Disc size",
    first_play: "When the disc starts", video_bitrate: "Video bitrate",
    auto: "Automatic", empty_project: "Create empty project", sample_project: "Create sample project",
    testdisc_project: "Player test disc", testdisc_hint: "A disc for trying a DVD or Blu-ray player: every feature, each title saying what you should see and hear, and a checklist (TEST-CHECKLIST.md in the project folder)",
    testdisc_done: "Made the player test disc. Build the image (Build menu), burn it, play it on the player and follow TEST-CHECKLIST.md in the project folder: {path}",
    title_props: "Title", name: "Name", id: "ID", source: "Video file", audio: "Audio",
    codec: "Codec", bitrate: "Bitrate", language: "Language", end_action: "When it ends",
    title_key: "Title / Top Menu key opens", menu_key: "Menu key opens", menu_key_hint: "On a Blu-ray, a menu chosen here is this title's pop-up menu: the Pop-up key shows its buttons over the picture.", first_menu: "First menu",
    playback: "Playback", loop: "Plays", loop_forever: "Repeat forever", loop_n: "{n} time(s), then…",
    loop_point: "Repeat from (s)", buttons_at_loop: "Buttons appear at the loop point (the intro plays out)", fade_in: "Fade in from black (s)", menu_end: "When it ends", default_button: "Button highlighted first",
    remember_button: "Come back to the button used last",
    menu_still: "Hold the picture", menu_still_hint: "Plays the menu once, then holds its last picture with the buttons working until the viewer acts, instead of looping. A menu with video or music plays through first. With a loop count, it holds for the menu's length each time. Not with a loop point or a fade-out.",
    return_to: "Return key goes to", return_to_hint: "DVD: the menu the remote's Return key opens from this one.",
    popup_shows: "As a pop-up menu", popup_buttons: "Its buttons", popup_all: "All of it (but the background)", popup_shows_hint: "Blu-ray: what a title's pop-up menu shows over the picture. All of it adds the texts, pictures and shapes outside the buttons.",
    err_still_moving: "A menu that holds its picture plays once, so it has no loop point and no fade-out (it would hold a black picture). It has {what}.",
    err_still_too_long: "A still menu that times out holds at most 254 seconds at a time ({seconds} s); give it more plays instead.",
    warn_wide_menu_buttons: "Menu “{menu}” has {n} buttons, more than the {max} a 16:9 DVD menu has with highlights for the letterboxed picture, so on a 4:3 TV its highlights will be off the buttons. {max} or fewer buttons a page fixes it.", auto_activate: "Run on selection (no Enter needed)",
    chapter_menu: "Chapter menu", chapter_menu_on: "Generate a chapter menu with thumbnails",
    subtitles: "Subtitles", audio_tracks: "Audio tracks", audio_default: "start with this", audio_default_hint: "The disc starts with this audio track (once, at first play; a viewer's choice later stays)", theme: "Theme", theme_hint: "What every menu (the chapter menus too) and a title's buttons take unless they set their own. Empty: as built in.", theme_font_size: "Text size",
    theme_duration: "Menu length (s)", theme_duration_hint: "For each still menu with no music or video whose own Menu length is empty (1 s or more; a DVD's menus up to 1800 s). Empty: 5 s.", theme_colour_bad: "Type a colour as #RRGGBB (or #RRGGBBAA, with its opacity), or pick one. This one is not saved.", thumb_offset: "Thumbnail offset (s)",
    thumb_offset_hint: "How long after a chapter's start its thumbnail is taken (0 s or more; never later than half way through the chapter). Empty: 1 s.", subtitles_off: "Subtitles off at start", subtitles_off_hint: "Start with subtitles off instead of the player's language setting (a subtitle track marked on at start still wins)", default_on: "on at start", sub_forced: "forced",
    sub_forced_hint: "Forced subtitles: each is shown even with subtitles off while this track is selected (signs, lines in another language). With no track on at start, the disc starts with this one selected and subtitles off.",
    add_chapter: "Add chapter here", chapters: "Chapters", delete: "Delete",
    add_shape: "+ Rectangle", add_picture: "+ Picture", picture: "Picture", pictures: "Pictures",
    place_on_menu: "Place on the menu", picture_hint: "A picture on the menu that is not a button: a logo, a photo. PNG keeps its transparency.",
    pick_picture: "Choose a picture from the project's files (first File › Import as › Import files…).", keep_ratio: "Keep proportions", snap: "Snap", align: "Align", n_selected: "{n} selected", multi_style_hint: "Changes the {n} texts and text buttons among them.", multi_mixed: "(mixed)",
    align_left: "Align left edges", align_hcenter: "Centre horizontally", align_right: "Align right edges",
    align_top: "Align tops", align_vcenter: "Centre vertically", align_bottom: "Align bottoms",
    distribute_h: "Distribute horizontally", distribute_v: "Distribute vertically",
    stage_keys: "Shift-click or drag a box: select several · arrows: nudge · Shift-drag: straight · Alt-drag: copy · ⌘-drag: no snapping · ⌘D: duplicate · ⌘C/⌘V",
    multi_hint: "Drag to move them together, or use the align buttons above the menu.",
    shape: "Rectangle", height: "Height", fill: "Fill", opacity: "Opacity",
    box_width: "Box width", box_height: "Column length", box_none: "none", vertical_text: "Vertical", underline: "Underline", strikethrough: "Strikethrough",
    box_hint: "With a box width (a column length when vertical), lines are broken to fit it, keeping stops, closing brackets and small kana off the start of a line.",
    paragraph: "Paragraph", para_align: "Lines", para_left: "Left", para_center: "Centre", para_right: "Right", line_spacing: "Line spacing", paragraph_hint: "Each line of the text is a line on the menu (Return starts a new one); X is the paragraph's left edge.",
    text_style: "Text style", font: "Font", disc_font: "Disc font", disc_font_hint: "The font of the menus' texts and buttons (unless they have their own) and of text subtitles (unless the subtitle look has its own). Auto picks one that has every character.", outline: "Outline", shadow: "Shadow",
    font_hint: "Add .ttf / .otf files to the project (drop them on the window) to use them here.",
    bold: "Bold", italic: "Italic", letter_spacing: "Letter spacing", size_hint: "2 to 576. Under 12 is hard to read on a TV: check it in the preview.", thumb_size_hint: "A picture under about 40 pixels high is hard to make out on a TV.", style_hint: "Outline 1 to 150 px, shadow 0 to 720 px, letter spacing -720 to 720 px.", range_value: "A number", range_note: "{what}: {v} is outside {lo} to {hi}, so {n} is kept.", range_note_min: "{what}: {v} is under {lo}, so {n} is kept.", kerning: "Kerning",
    faces_hint: "Bold and italic use those faces of the font's family: put their files next to the font (or install them). Letter spacing and kerning off draw the characters one by one.",
    no_face: "This font's family has no such face",
    highlight_image: "Highlight picture", highlight_image_hint: "Optional: a picture whose opaque pixels light up when the button is selected.",
    new_menu: "New menu", blank_menu: "Blank", template_hint: "Start from a layout; everything stays editable.",
    motion_bg: "Motion background", animated_thumbs: "Thumbnails play the chapter",
    set_audio: "Set audio", set_subtitle: "Set subtitles", no_change: "No change",
    last_menu: "Return to the last menu",
    override: "When it ends (override)", override_none: "The title's own “When it ends”",
    override_hint: "Where to go when the title this button plays ends, instead of its own “When it ends” (only when started from this button).",
    transition: "Link transition", transition_hint: "A short video played when the button is pressed, before its link: for example this menu dissolving into the next one.",
    transition_effect: "Made transition", transition_effect_hint: "Or one oncemore makes: this menu going into the next menu with this effect (into black before a title), no video editor needed. Its length: 0.2 s or more (on a DVD at most 1800 s, as a menu).",
    thumb_section: "Thumbnail", thumb_on: "Show a picture of the linked title / chapter",
    thumb_time: "Frame at (s)", thumb_anim: "Play it (motion menus)",
    thumb_mask: "Shape", mask_rect: "Rectangle", mask_rounded: "Rounded corners", mask_ellipse: "Ellipse", mask_picture: "Picture…",
    thumb_mask_image: "Shape picture", thumb_mask_hint: "The thumbnail shows where the picture is opaque (a frame shape, a heart), stretched to its rectangle. Still thumbnails only.",
    sub_style: "Subtitle look (all tracks)", sub_margin: "Bottom margin", outline_w: "Outline width",
    sub_font: "Subtitle font", sub_font_hint: "Auto: the disc font. A font of their own must have every character of the subtitles.",
    sub_pitch: "Line pitch", sub_pitch_hint: "From one line to the next, in font sizes (0.01 or more; empty: 1.25). Under 1 the lines overlap.", sub_size_hint: "2 to 576 pixels. Under about 20 is hard to read on a TV; a cue too tall or too wide for the picture is drawn smaller.", sub_margin_hint: "0 to the frame's height less 1 (479 NTSC, 575 PAL); past it the lines would be off the picture.", sub_outline_hint: "0 to 576 pixels. Wider than about a third of the size fills the letters in.", sub_align_hint: "Left and right: as far from the edge as the bottom margin.",
    cm_heading: "Heading", cm_label_format: "Labels ({n} = number)", cm_back_label: "BACK button",
    cm_per_page: "Chapters a page", cm_label_size: "Label size", cm_label_size_hint: "2 or more. Under 12 is hard to read on a TV (a 720 \u00d7 480 menu): check it in the preview.", cm_off_hint: "Tick the box above to make the chapter menu; these settings are used once it is ticked.", cm_labels: "Labels under the pictures", cm_labels_hint: "Untick it for pictures alone: they grow into the room the labels took. The label settings are then not used; how the selected chapter is shown is chosen below.",
    cm_selection: "How the selected chapter is shown", cm_sel_auto: "Frames (automatic)", cm_sel_picture: "A frame round the picture", cm_sel_even: "Frames round the picture and the label, every label's as high", cm_sel_fit: "Frames round the picture and the label, each fitted to its label", cm_sel_letters: "The label changes colour, no frame", cm_sel_line: "A line under the picture, no frame", cm_sel_needs_labels: "{o} (needs labels)",
    cm_sel_hint: "Shown in the highlight colour when a chapter is chosen with the remote. Automatic: frames round the picture and the label, every label's as high when the labels take two lines. A line under the picture leaves out every frame.", cm_sel_off_hint: "There are no labels, so the choices that frame a label or change its colour do not apply: a frame round the picture or a line under it shows the selected chapter.", cm_sel_line_hint: "A line as wide as the picture, just under it, in the highlight colour; no frame round the picture or the label. The same on DVD, Blu-ray and the web version.", cm_sel_kept: "The label's frame chosen before is kept for when the labels are back.",
    cm_nav_size: "BACK / PREV / NEXT size", cm_heading_size: "Heading size", cm_margin: "Margin",
    cm_thumb_offset_hint: "How long after a chapter's start its thumbnail is taken (0 s or more; never later than half way through the chapter). Empty: the disc's (Disc, Thumbnail offset).", cm_duration: "Menu length (s)",
    cm_duration_hint: "How long the menu plays before it repeats (1 s or more; a DVD's menus up to 1800 s). Empty: the music's or the video's length; with neither, the disc's Menu length (Disc, Theme), else 5 s.", cm_heading_align: "Heading position", cm_label_align: "Label position", cm_page_format: "Page number", cm_to_disc: "Use for every title",
    cm_to_disc_hint: "Keep these settings as the disc's: every title's chapter menu takes them where its own are empty.", cm_to_disc_ask: "Make these the chapter-menu settings of every title? They move to the disc; this title's heading and Back stay its own.", cm_to_disc_none: "This title's chapter menu has no settings of its own to give the disc.", cm_disc_note: "Empty fields take the disc's chapter-menu settings.",
    cm_edit_numbers: "Renumber the {n} after it ({x})",
    cm_edit_empty: "Name", tl_edit_name: "Click: name and line break. Drag: move",
    cm_cut: "Too long for the place under the picture, so cut with “...”: chapter {n}. Click one to shorten it or break it in two lines, or make the letters smaller.", cm_cut_size: "Label size…",
    cm_edit_label: "Edit the thumbnail and the name", cm_edit_tip: "Click a chapter in the picture to change its thumbnail, its name and where the line breaks.", cm_edit_hint: "Press Enter where the second line starts. ⌘Enter: OK, Esc: Cancel.",
    cm_convert: "Convert to ordinary menus…", cm_convert_hint: "Write this chapter menu into the project as ordinary menus, one a page, looking as it does now, so each button, label and text can be moved and changed on its own.",
    cm_convert_ask: "Convert the chapter menu of “{t}” to {n} ordinary menu(s)?\n\nThey look as they do now and can be edited element by element, but they no longer follow the chapters: a chapter added or removed later is not on them, and the settings here no longer apply. Undo takes it back.",
    err_no_chapter_menu: "Title \"{id}\" has no chapter menu.",
    err_convert_id_long: "The chapter menu of title \"{id}\" cannot be converted: its page {menu} would be a menu with an ID of more than {max} characters. Give the title a shorter ID first; the links to its chapter menu follow it.",
    cm_page_format_hint: "Put after the heading when the title has more than one page; {p} is the page and {pages} how many. Empty: (1/2) after two spaces.", highlight_width: "Highlight width (px)", highlight_width_hint: "How thick the highlight's frames and underlines are (1 to 576; a width that makes buttons overlap is said by the check). Empty: 3.",
    highlight_width_menu_hint: "How thick this menu's highlight frames and underlines are (1 to 576; a width that makes buttons overlap is said by the check). Empty: the theme's, else 3.", fade_out: "Fade out at the end (s)", thumb_disc_goto: "Disc setting…", thumb_disc_goto_hint: "Go to the disc's Thumbnail offset, used by every title that leaves its own empty.",
    nl_thumb_hint: "The thumbnails of the title's chapter menu are taken {s} s after each chapter starts: set it in Disc, Thumbnail offset (s).", cm_fit_hint: "Sizes 2 or more, a margin 0 or more. Sizes or a margin that leave the pictures too small are said by the check.",
    menu_fade_hint: "0 or more. The fade-in ends at least 0.5 s before the end of the menu, the fade-out starts at the loop point or later: the build says when not.", adj_contrast_hint: "1 leaves it (-1000 to 1000). Under 0 the picture is a negative; over about 3 it is harsh.", slide_secs_hint: "0.5 s or more; a transition must be shorter than every picture.",
    pz_amount_hint: "0.1 to 900 % (ffmpeg zooms to 10 times at most). Over about 30 % the zoom is fast.", ss_td_hint: "0.1 s or more; every picture must be longer.", loudness_lufs: "LUFS", copies_hint: "1 or more.", sc_gap_hint: "1 s or more.", nl_length_hint: "1 s or more.", nl_heading_size_hint: "2 to 48 (it stays above the first row).",
    cm_prev_label: "PREV button", cm_next_label: "NEXT button",
    scan: "Picture", scan_auto: "Automatic", scan_progressive: "Progressive",
    scan_interlaced: "Interlaced (keep fields)", scan_pulldown: "Film, 3:2 pulldown (23.976)",
    scan_ivtc: "Telecined film (29.97i → 23.976 + pulldown)",
    scan_hint: "Automatic: on a DVD, interlaced and 60p video stays as fields and 23.976 film gets pulldown flags; on a Blu-ray, film stays 23.976; on a 1080 disc interlaced and 60p video keeps its fields in 1080i (25 / 29.97) and the rest becomes frames, on a 720 disc every field becomes a frame (50 / 59.94).",
    no_transcode: "Don't transcode (the source already is disc video)", no_transcode_hint: "MPEG-2 at the disc's frame size and rate goes on the disc as it is (on a Blu-ray: H.264 that already is Blu-ray video); the sound is still made to the settings below. The build says why when the file does not qualify.", status_no_transcode: "Used as it is",
    auto_shared: "Automatic (share the disc)", passthrough: "Copy AC-3 unchanged",
    passthrough_hint: "For AC-3 (48 kHz) sources: no re-encoding. Channels must match the source.",
    ep_open: "Encode presets…", ep_open_hint: "Save this title's encode settings under a name, give them to other titles of any project, or export and import them",
    ep_title: "Encode presets", ep_hint: "A preset keeps a title's video bitrate, scan, fit, HDR conversion and sound settings (codec, bitrate, channels, LPCM bits, loudness). Applying one replaces those settings of the title; its sources, language, delay and gain stay as they are.",
    ep_none: "No presets yet. Save this title's settings below, or import a preset file.", ep_apply: "Apply", ep_apply_all: "Apply to all titles", ep_export: "Export",
    ep_delete: "Delete", ep_delete_ask: "Delete the preset {name}?", ep_save_as: "Save this title's settings as", ep_save: "Save", ep_import: "Import…",
    ep_close: "Close", ep_default_name: "My encode settings", ep_defaults: "The defaults", ep_applied: "Applied to {n} titles.",
    ss_pick_title: "Pictures for the slideshow", ss_pick_hint: "Click the pictures in the order they are to be shown; click one again to leave it out. The order can be changed later too.",
    ss_pick_all: "All, by name", ss_pick_none: "None", ss_pick_make: "Make slideshow ({n})",
    wd_speed: "Writing at {x}×", wd_average: "on average {r}/s", wd_buffer: "buffer {p} %", wd_drive_buffer: "drive buffer {p} %", wd_written: "{a} of {b}",
    dts_copy: "DTS (copy)", dts_hint: "DTS is copied from the sources as it is: a Blu-ray keeps DTS-HD whole (48, 96 or 192 kHz), a DVD takes the 48 kHz DTS core. Channels: Stereo for a stereo source, 5.1 for 5.1 or more.",
    layer_break: "Layer break", layer_break_hint: "Where a dual-layer disc goes on to its second layer: the start of a chapter past the middle of the disc. The built-in ISO writer puts it on an ECC block, and burning on Linux passes it to the writer (on a Mac, hdiutil chooses the place itself).", layer_break_at: "{t}, chapter {n}",
    rom_files: "Files for computers", rom_hint: "Files or folders (one per line, relative to the project) put next to VIDEO_TS (BDMV on a Blu-ray) for computers.",
    no_cache: "Encode everything again (ignore the cache)", fast_cache_hint: "Fast encoding is for a trial disc. Encode everything again when an encoded title or menu looks wrong. Both are for this session only: they are off again when oncemore starts.",
    sub_bottom: "Bottom", sub_top: "Top", sub_color: "Own colour",
    add_slideshow: "+ Slideshow", slideshow: "Slideshow", slideshow_hint: "A title made from pictures",
    slideshow_need_images: "Add some pictures to the project first (drop them onto the window).",
    slideshow_preview_hint: "Render & play shows the slideshow as it will be on the disc.",
    render_play: "Render the slideshow & play", rendering: "Rendering…", ss_add_picture: "+ Add a picture…", seconds: "Seconds on screen",
    ss_transition: "Transition", crossfade: "Cross-fade", cut: "Cut", transition_duration: "Transition length (s)",
    tr_dissolve: "Dissolve", tr_fadeblack: "Through black", tr_fadewhite: "Through white", tr_wipeleft: "Wipe left", tr_wiperight: "Wipe right", tr_wipeup: "Wipe up", tr_wipedown: "Wipe down",
    tr_slideleft: "Slide left", tr_slideright: "Slide right", tr_slideup: "Slide up", tr_slidedown: "Slide down", tr_circleopen: "Circle open", tr_circleclose: "Circle close", tr_radial: "Radial", tr_pixelize: "Pixelate", tr_random: "Random", tr_own: "Slideshow's transition", tr_next: "To the next picture",
    pan_zoom: "Slow zoom in / out (pan & zoom)", pz_amount: "Zoom", pz_alternate: "in, then out", pz_in: "in", pz_out: "out", pz_own: "Zoom: the slideshow's", pz_on: "Zoom: on", pz_in_pic: "Zoom: in", pz_out_pic: "Zoom: out", pz_off: "Zoom: none", slide_secs_all_hint: "Use these seconds for every picture", audio_fade: "Fade out",
    audio_fade_hint: "Seconds the music fades out at the end (0: none; empty: 2). At most a quarter of the slideshow: a longer one is made that.", slideshow_chapters: "Every picture starts a chapter.",
    routing: "Routing", routing_hint: "Show where the remote's arrow keys go from each button (solid: set by you, dashed: automatic)",
    link_hint: "Drag a title, menu or playlist from the project panel onto a button to link it, or onto the menu to add a button for it.",
    cmd_transcode_title: "Transcode this title now", cmd_transcode_all: "Transcode all titles now",
    transcoding: "Transcoding", transcoded: "Encoded: the build will reuse it", not_transcoded: "Not encoded yet (encoded when the disc is built)",
    m_object: "Object", m_menu: "Menu", m_timeline: "Timeline", m_view: "View", m_window: "Window",
    cmd_preview: "Try the disc (Project Preview)", cmd_set_link: "Set link…", cmd_routing: "Show button routing", cmd_safe_area: "Show safe area",
    cmd_tool_select: "Selection tool", cmd_tool_text: "Text tool", cmd_tool_zoom: "Zoom tool", cmd_zoom_in: "Zoom in", cmd_zoom_out: "Zoom out",
    cmd_align_left: "Align left edges", cmd_align_hcenter: "Align horizontal centres", cmd_align_right: "Align right edges",
    cmd_align_top: "Align top edges", cmd_align_vcenter: "Align vertical centres", cmd_align_bottom: "Align bottom edges",
    cmd_distribute_h: "Distribute horizontally", cmd_distribute_v: "Distribute vertically", cmd_bring_front: "Bring to front", cmd_send_back: "Send to back",
    cmd_convert: "Convert text ⇄ button", cmd_new_timeline: "New title from a video…", cmd_prev_chapter: "Previous chapter", cmd_next_chapter: "Next chapter",
    new_timeline_hint: "Choose the video the title plays.", tools: "Tools", tool_select: "Selection", tool_text: "Text: click where the text goes", tool_zoom: "Zoom: click to zoom in, Alt-click to zoom out",
    zoom_fit: "Fit", menu_px: "DVD px", menu_px_bd: "px (scaled to HD on the Blu-ray)", zoom_hint: "Zoom (+ / −)", safe_hint: "Action-safe and title-safe areas: TVs may cut off the edges",
    subpictures: "Highlights:", subpictures_hint: "Show every button as it looks when not selected, selected or activated (the exact disc picture)",
    sp_normal: "Normal", sp_selected: "Selected", sp_activated: "Activated", overlap_hint: "This button's area overlaps another button: the remote may not reach one of them",
    whip_hint: "Drag to a title, menu or playlist (project panel or flowchart) to link it", flow_link_hint: "Drag from an item to another to link it: first play, “When it ends”, a button of a menu.", flow_move_hint: "{k}-drag a box to move it; the project keeps where it goes.", flow_reset: "Reset layout",
    pick_button: "Which button links there?", unused: "Not used",
    type_clips: "Timeline (clips)", type_timeline: "Timeline", type_chapter_menu: "Chapter menu", n_buttons: "{n} buttons", n_items: "{n} items", kind_video: "Video", kind_audio: "Audio", kind_image: "Still image", kind_subtitle: "Subtitles", kind_design: "Photoshop design", kind_font: "Font", col_name: "Name", col_type: "Type", col_duration: "Duration", col_buttons: "Buttons", col_first: "First play", fp_mark: "Played when the disc starts", col_chapters: "Chapters", col_transcode: "Encoding", buttons_of: "Buttons of {m}", chapters_of: "Chapters of {t}", status_transcoded: "Encoded", status_untranscoded: "At build", add_menu_short: "+ Menu", add_playlist_short: "+ Playlist", panel_menu: "Panel menu", menu_viewer: "Menu Viewer", layers_hint: "Open a menu to see its layers.", timelines: "Timelines", preferences: "Preferences", cmd_preferences: "Preferences…", appearance: "Appearance", brightness: "Brightness", brightness_hint: "Lighter or darker interface greys (the menu and video pictures are not changed).", darker: "Darker", lighter: "Lighter", default: "Default", welcome: "Welcome", new_project_basic: "Basic", authoring_mode: "Authoring mode",
    m_file: "File", m_edit: "Edit", m_disc: "Disc", m_help: "Help",
    cmd_import_files: "Import files…", cmd_import_psd: "Import Photoshop design…", cmd_check: "Check project",
    cmd_build: "Build disc…", cmd_reveal: "Show project folder", cmd_undo: "Undo", cmd_redo: "Redo",
    cmd_duplicate: "Duplicate", cmd_delete: "Delete", cmd_new_slideshow: "New slideshow", cmd_new_menu: "New menu…",
    cmd_new_playlist: "New playlist", cmd_add_chapter: "Add chapter at playhead", cmd_play: "Play / pause",
    cmd_ws_author: "Workspace: Default", cmd_ws_flow: "Workspace: Flowchart", cmd_ws_sim: "Workspace: Project Preview", cmd_ws_build: "Workspace: Build",
    cmd_theme: "Light / dark theme", cmd_language: "日本語", cmd_shortcuts: "Keyboard shortcuts", cmd_about: "About oncemore",
    open: "Open", set_first_play: "Play first when the disc starts", copy_of: "{x} copy", reveal_file: "Show in folder",
    copy: "Copy", paste: "Paste", nudge: "Move selected elements (10 px with Shift)", copy_paste: "Copy / paste elements",
    about_text: "Open-source authoring for DVD-Video and Blu-ray (and a web version): menus, chapters, playlists and a disc image, on your own computer. No copy protection.",
    trim: "Start and end", trim_start: "Start", trim_end: "End", set_start_here: "Set start here", set_end_here: "Set end here", trim_clear: "Keep all",
    trim_hint: "Only the part from the start to the end goes on the disc. Chapters, buttons and subtitles keep the recording's times; the ones outside that part are dropped.",
    trim_clip_hint: "Sets the in or out point of the clip at the playhead.", trim_dropped: "{n} chapters are outside the kept part and are dropped when the disc is built.",
    trim_order: "The end must be after the start.", trim_still: "A still picture has no start or end to set; how long it is shown is its seconds in the clip list.", trim_bad_time: "Type a time as 00:01:30 or 90.5 (seconds).",
    cmd_trim_start: "Set start at playhead", cmd_trim_end: "Set end at playhead", cmd_join_files: "Join files into one title", add_each_title: "Add each as a title", join_hint: "The files play one after another as one title, in the order you chose them (Cmd/Ctrl-click in the Project panel; ▲ in the Join dialog moves one earlier). Each one starts a chapter.", join_up: "Play this file earlier",
    join_same: "They have the same picture size and frame rate.", join_converted: "{file} is {size} at {fps} fps. It is converted to the title's {to_size} at {to_fps} fps.",
    join_silent: "{file} has no sound. The title is silent while it plays.", join_no_video: "{file} has no picture and cannot be joined.", n_files: "{n} files",
    pasted_note: "Pasted {n} from another project. Files copied into media/ ({f}), recordings linked ({l}).",
    err_trim_not_with: "A title kept from a start to an end of its recording cannot have {key}.", err_paste_nothing: "The clipboard has nothing oncemore can paste.",
    err_paste_version: "What the clipboard holds was copied by another version of oncemore.", err_paste_source_gone: "The project it was copied from is gone. Open that project and copy again.",
    err_paste_no_menu: "Open the menu to paste into first.",
    clips: "Clips", add_clip: "Add a clip…", clip_in: "In", clip_out: "Out", clip_end: "end",
    clips_hint: "The clips play one after another as one title. Without chapters of its own, every clip starts a chapter.",
    clip_add_drops: "Joined clips have one sound track, encoded again. This title would lose {what}. Join the clip anyway?", clip_list_sep: ", ",
    clip_drop_tracks: "its sound tracks ({n})", clip_drop_angles: "its angles ({n})", clip_drop_copy: "the AC-3 copy", clip_drop_dts: "the DTS sound (made AC-3)",
    probe_failed: "{f} could not be read.", probe_retry: "Read it again",
    joining: "Joining the clips…", clip_whole: "whole file", clips_n: "{n} clips", clip_source_hint: "Add a clip to join more videos and still pictures into this title.",
    clip_still: "still", clip_duration: "Seconds the picture is shown", fit: "Scaling", fit_fit: "Fit (whole picture, bars around)", fit_fill: "Fill (crop the edges)", fit_own: "Slideshow's scaling", fit_title_own: "Title's scaling",
    pic_fit: "Another shape", pic_fit_hint: "A picture of another shape than the title (a 4:3 recording on a 16:9 disc, a phone's video). Fit shows all of it with bars around; Fill scales it up to fill the frame and crops the edges. Still pictures among the clips follow it unless they have their own.", bars_color: "Bar colour",
    clip_join: "To the next clip", clip_cut: "Cut", clip_fade: "Fade through black", clip_fade_secs: "Seconds of the fade (half out, half in; 0.1 or more, a clip too short for it shares what it has)", apply_all_short: "To all", clip_join_all_hint: "Use this join between every two clips", clip_still_all_hint: "Use these seconds for every picture", bd_quality: "Quality (CRF; lower is better)",
    bd_quality_hint: "Lower is better and bigger (1 to 51, 19 if empty; 0, lossless, is not Blu-ray video). Under about 16 the titles grow a lot for little to see; over about 28 the picture shows blocks. The disc's size still limits a long show.",
    bd_hw: "Encode with the Mac's hardware encoder", bd_hw_hint: "Faster, using the Mac's video encoder (VideoToolbox) when the ffmpeg in use has it; otherwise x264 is used, with a warning. It encodes at a set rate (3/4 of the peak) rather than at the quality above, and only progressive pictures (23.976 film, 720p): 1080i titles use x264. Each title it makes is checked to be Blu-ray video before it is kept.",
    warn_bd_hw_missing: "This ffmpeg has no hardware H.264 encoder (VideoToolbox, on a Mac), so the titles are encoded with x264.",
    warn_bd_hw_interlaced: "Title “{title}” goes on the disc as 1080i, which the hardware encoder cannot make, so it is encoded with x264.",
    err_bd_hw_bad: "Title “{title}”: the hardware encoder's picture is not Blu-ray video ({why}).",
    web_height: "Picture", web_quality: "Quality (CRF; lower is better)", web_quality_title: "Web quality (CRF)", web_quality_title_hint: "This title in the web version and an MP4: lower is better and bigger (1 to 51; empty: the disc's).", web_audio: "Sound",
    web_settings_hint: "1080 lines only from a source that has them (a smaller one gets 720). Quality: lower is better and bigger (1 to 51, 21 if empty). Under about 16 the files grow a lot for little to see; over about 28 the picture shows blocks.",
    subtitle_editor: "Subtitle cues", no_sub_tracks: "No subtitle track yet.", new_srt: "+ New subtitle file",
    sub_readonly: "This file is shown read-only (only a SubRip file without an offset is edited here).", convert_srt: "Convert to .srt to edit",
    sub_track_pos: "Track", add_cue: "+ Cue at the playhead", new_cue_text: "New subtitle", cue_bad_time: "Subtitle {n}: its start and end must be times, and it must end after it starts. Not saved.",
    image: "Image", width: "Width", highlight_style: "Highlight", hl_frame: "Frame around it", hl_shape: "Its own pixels", hl_underline: "Line under it", hl_drawn: "A shape I draw",
    hl_auto: "Line under text, frame around a picture", hl_menu_default: "The menu's ({k})", hl_menu_theme: "The theme's ({k})",
    hl_theme_hint: "For the buttons that choose none. A picture button never gets a line under it (it gets a frame).", hl_menu_hint: "For this menu's buttons that choose none. Empty: the theme's.",
    hl_form: "Shape", hl_rect: "Rectangle", hl_ellipse: "Ellipse", hl_filled: "Filled", hl_drawn_hint: "Drag the dashed shape on the menu to move it, its corner to resize it. It is the button's whole highlight and the area it takes up.",
    image_hint: "An image button shows the picture instead of the text (PNG with transparency works best).",
    chapter_name: "Name on the chapter menu", poster: "Thumbnail", poster_hint: "Use the frame at the playhead as this chapter's thumbnail on the menu. Yellow: a frame is set. Click again at the same place to go back to automatic.",
    playlists: "Playlists", playlist: "Playlist", playlist_item: "Playlist: {p}", items: "Items", add_item: "+ Item",
    from_chapter: "From chapter", to_chapter: "To chapter", to_end: "the end", playlist_end: "When it ends",
    playlist_order: "Order", order_sequential: "As listed", order_random: "Random", order_shuffle: "Shuffle",
    order_hint: "Random plays as many items as there are, each picked at random (one can come again); Shuffle plays each once in a random order. On Blu-ray and the web version; a DVD plays them as listed.",
    playlist_hint: "A playlist plays titles and chapter ranges in this order. Point a button at it (“Playlist: …”).",
    move_up: "Move up", move_down: "Move down", order_title: "Play all follows this order.",
    order_menu: "The first menu opens when the disc starts, unless “When the disc starts” says otherwise.",
    play: "Play", pause: "Pause", preparing: "Preparing preview… {p}%", play_err: "This preview cannot be played here.",
    no_titles: "No titles yet. Drop a video file on this window, or choose {file} › {import} › {files}; it appears in this list. Select it and press “{add}” in {props}.",
    add_as_title: "Add as title", use_as_bg: "Use as menu background", use_as_music: "Use as menu music",
    use_as_video_bg: "Use as motion menu background", add_sub_to: "Add as subtitles to",
    new_menu_with_bg: "New menu with this background",
    menu_props: "Menu", background: "Background image", background_video: "Background video",
    background_color: "Background colour", music: "Music", duration: "Menu length (s)", duration_hint: "How long the menu plays before it repeats (1 s or more; a DVD's menus up to 1800 s, which share one file that must stay under 1 GiB). Empty: the music's or the video's length; a still menu with neither takes the disc's Menu length (Disc, Theme), else 5 s.",
    sound_picture: "Picture", black: "Black", sound_picture_hint: "The source is sound only: this still is shown while it plays.",
    advance_manual: "Advance by hand (each picture stays until Next / Play)", manual_seconds: "Plays before it is held (s)", manual_seconds_hint: "How long each picture plays before it stays on screen (0.5 s or more; empty: 1).",
    add_music: "+ Add music…", fit_to_music: "Fit the pictures to the music (their seconds become proportions)", fitted_to: "Fitted: {d}",
    font_size: "Text size", text_color: "Text colour", highlight: "Selected colour", select_color: "Activated colour", add_button: "+ Button", add_text: "+ Text", exact_preview: "Show as on the disc", hide_preview: "Hide the disc picture", preview_stop: "Stop rendering ({s} s)",
    safe_area: "Safe area", button: "Button", text: "Text", action: "Action", size: "Size", color: "Colour",
    nav: "Remote navigation", nav_auto: "auto", none: "None", stop: "Stop",
    playall: "Play all titles", resume: "Resume (the title the Menu key left)", channels: "Channels", stereo: "Stereo", surround: "5.1 surround",
    generated_menu: "This menu is generated from the chapters of “{t}”. Change it in that title's settings.",
    go_to_title: "Open title",
    build_iso: "Disc image (.iso)", build_folder: "VIDEO_TS folder", build_disc: "DVD disc (the image, then burned)",
    build_format: "Format", format_dvd: "DVD", format_bluray: "Blu-ray", format_web: "Web (HTML5)", build_web_folder: "A folder with index.html (open it in a browser, or put it on a web server)",
    web_note: "The disc for browsers: the menus with their buttons, the titles as MP4 with chapters and subtitles (and an MP4 for each angle, the A key switching), and the links as on the disc. One sound track per title; picture subtitles and closed captions are left out, and so are buttons over a title (the title plays without them).", build_bdmv: "BDMV folder", build_bd_disc: "Blu-ray disc (the image, then burned)", bd_size: "Disc size",
    bd_picture: "Picture", bd_1080: "1920×1080 (1080i 25 / 29.97, film 1080p 23.976)", bd_720: "1280×720 (720p 50 / 59.94: keeps 50 or 60 frames a second)", bd_note: "Blu-ray: titles in HD with chapters, playlists, Play All, menus (pop-up menus too), subtitles and angles (changed with a short break). Buttons over a title, closed captions and navigation scripts are DVD-only.",
    recorder: "Recorder", recorder_hint: "Choose the drive (the first one when none is chosen), or type its device under “Other”. Insert a blank disc (DVD, or BD for a Blu-ray) before you build.",
    burned: "Burned to the disc", step_burn: "Burning the disc", fast: "Fast encoding (DVD: one pass; a little lower quality)",
    start_build: "Start", building: "Building…", build_done: "Done", build_failed: "Build failed",
    reveal: "Show in Finder", reveal_other: "Open folder", output: "Output", warnings: "Warnings",
    step_probe: "Checking sources", step_menu: "Rendering menu “{i}”", step_encode: "Encoding title “{i}”",
    step_subtitles: "Subtitles for “{i}”", step_author: "Writing the disc's files", step_iso: "Writing the disc image",
    media_cache: "Media cache", cache_folder: "Folder", cache_in_project: "In the project folder (.oncemore-cache)", cache_use: "Use",
    cache_in_project_short: "In the project", cache_now: "This project's: {p}",
    cache_limit: "Keep at most", cache_limit_unit: "GB per project", cache_limit_hint: "When a build or a transcode ends, the encoded titles and menus used longest ago are removed while the project's encode cache is over this (0 keeps everything). This project's holds {n} GB now.",
    cache_hint: "Encoded titles and menus, rendered slideshows and playback copies are kept here so builds go fast. A folder for every project (e.g. on a larger or faster drive): each project gets its own folder in it.",
    check_ok: "Ready to build", estimated: "Estimated size", of: "of", video_avg: "Average video bitrate", video_peak: "Video bitrate up to",
    rt_heading: "Planned rate over the show (video, sound above it; dashed: the disc's video rate)", rt_scale: "top {m} Mbit/s",
    budget: "Bit budget", budget_menus: "Menus", budget_other: "Disc files", budget_free: "Free", budget_video: "Video Mbit/s",
    budget_audio: "Audio", budget_size: "Size", budget_share: "Of the disc", col_length: "Length",
    menu_item: "Menu: {m}", menu_button_item: "Menu: {m} › {b}", title_item: "Title: {t}", chapter_item: "{t} › Chapter {n}",
    audio_item: "Audio stream {n}", subtitle_item: "Subtitles {n}", subtitle_off: "Subtitles off",
    nothing_selected: "Select a button or text on the menu, or edit the menu settings below.",
    rename_hint: "Changing an ID also updates everything that points to it.",
    flowchart: "Flowchart", menu: "Menu", title: "Title",
    ws_author: "Author", ws_preview: "Project Preview", properties: "Properties", project: "Project", library: "Library",
    lib_templates: "Menu templates", lib_backgrounds: "Backgrounds", lib_text_styles: "Text styles",
    lib_style_hint: "Select buttons or texts in a menu, then click a style.",
    style_plain: "Plain", style_outline: "Outline", style_shadow: "Shadow", style_outline_shadow: "Outline + shadow",
    layers: "Layers", buttons: "Buttons", texts: "Texts", shapes: "Rectangles", rectangle: "Rectangle",
    timeline: "Timeline", video: "Video",
    import_psd: "Import from Photoshop", import: "Import", importing: "Reading the layers…",
    import_psd_hint: "A layered .psd / .psb: groups named \"(+) Name\" become buttons, their \"(=1)\" layers the highlight and a \"(%)\" layer the thumbnail; everything else visible is the background. Drop the file onto the window to add it.",
    no_psd: "No Photoshop files in the project yet: drop a .psd onto the window.",
    imported_n: "{n} button(s) imported.", psd_actions_hint: "Check each button's target in the right-hand panel; names like \"Play\", \"Scene 2\" or a title's name are linked automatically.",
    reimport: "Import again", reimport_hint: "After editing the file in Photoshop: updates the pictures and keeps the buttons' targets.",
    make_menu_from_psd: "Make a menu from this design",
    flow_hint: "Everything a viewer can do on the disc: buttons, “When it ends”, time-outs, playlists and the remote's Menu / Title keys. Click a box to edit it. Red boxes cannot be reached or cannot be left.",
    sim_hint: "Play the disc with a remote before building: arrows, OK, Menu, Title, next / previous chapter. Nothing is encoded; the pictures are the exact menu previews. Keyboard: arrow keys, Enter, M, T, N, P.",
    fp: "First play", title_key_node: "Title key", stop_node: "Stop", play_all: "Play all",
    nav_ok: "No navigation problems.", restart: "Insert disc again", play_chapter: "Play chapter",
    sim_to_end: "Play to the end", time_out: "Let the menu time out", now: "Now", chapter_n: "Chapter {n} of {m}",
    stopped: "Playback stopped.", audio_n: "Audio {n}", sub_off: "Subtitles off", sub_n: "Subtitles {n}",
    in_playall: "playing all", in_playlist: "playlist",
    disc_tips: "Coordinates are on the menu's 720-wide grid (a Blu-ray scales the menu up to HD). Text uses the disc's font, or an element's own; Auto picks one that has every character.",
    ok: "OK", missing: "missing", tracks_hint: "Leave empty to use the video's own sound.", tracks_clips: "A title joined from clips takes no added sound track: each clip plays with its own sound.",
    stream: "Stream", file: "File", add_track: "+ Track", add_sub: "+ Subtitle file",
    limit_reached: "The disc can have at most {n} of these, so there is no room for another.",
    tbtn: "Buttons over the title", tbtn_add: "+ Button", tbtn_hint: "Areas of the picture the viewer selects with the arrow keys and presses with OK while the title plays (DVD only: a Blu-ray build stops on them; the web version plays the title without them). Draw what they look like into the video; the disc lights the area. On the picture, drag a box to move it and its corner to resize it.", tbtn_from: "From", tbtn_to: "To", tbtn_to_end: "the end", tbtn_here: "Set to the playhead", tbtn_subs: "A title with subtitles cannot have buttons over it yet: the player lights the buttons in the subtitle stream it shows.", tbtn_hl: "Selected", tbtn_sel: "Activated", tbtn_link: "Link", sim_time: "Time in the title",
    tbtn_bd: "This project is made for a Blu-ray, which has no buttons over a title: a Blu-ray build stops on them (they still go on a DVD).",
    angles_bd: "On a Blu-ray, changing angle has a short break (on a DVD it has none).", angles_bd_popup: "A Blu-ray title with angles cannot have a pop-up menu: clear its Menu-key menu or its angles.",
    cc_bd: "This project is made for a Blu-ray: its build leaves closed captions out (they still go on a DVD).",
    scripts_bd: "This project is made for a Blu-ray, which has no navigation scripts yet: links cannot choose them, and a Blu-ray build stops on those that do (they still work on a DVD).",
    transcode_bd: "Transcode now makes the titles for the project's authoring mode: a Blu-ray project's are made as its build makes them, and the build reuses them.",
    cs_all_buttons: "The colours while selected and pressed are the menu's: every button on it has them. “Color” above is this button's own, while it is not selected.",
    cs_dvd: "A DVD player has 16 levels of opacity.",
    order_dvd: "{o} (Blu-ray / web; a DVD plays in order)",
    animate: "Comes in", anim_on: "Comes in on a motion of its own", anim_start: "From (s)", anim_duration: "Over (s)",
    anim_dx: "From x away", anim_dy: "From y away", anim_scale: "Grows from %", anim_fade: "Fades in",
    anim_keys: "Key frames instead", anim_keys_list: "Key frames", anim_keys_hint: "Up to 98, one a line: time (s), x away, y away, opacity (0 to 1). Between two it moves and fades in a straight line; before the first and after the last it stays. For example 0 -300 0 0, then 1 0 0 1, then 4 0 0 1, then 5 300 0 0: in from the left, still, out to the right.",
    anim_hint: "Once, from that time into the menu (0 to 1800 s; one that starts after the menu ends never comes in; it takes 0.1 to 1800 s): it moves from that far away (and grows, a picture) to where and as it is on the menu. The menu becomes a motion menu; set its loop point after it to play it once.",
    adjust: "Adjust", adj_left: "Crop left %", adj_top: "Crop top %", adj_width: "Crop width %", adj_height: "Crop height %",
    adj_brightness: "Brightness", adj_contrast: "Contrast %", adj_saturation: "Saturation %", adj_reset: "Reset",
    adj_hint: "Made to the picture before it is placed (crop, then brightness, contrast and saturation), as the disc gets it.",
    scripts: "Navigation scripts", scripts_hint: "A few lines of navigation for what a link cannot do: count, remember, choose at random. A menu's or a title's button, a menu's time-out or the end of a title or playlist runs one when its link is “Script: …”. $name is a variable (0 when the disc starts); play <link>; goes somewhere, e.g. play menu:main; or play title:t1;. DVD only.", add_script: "+ Script", script_item: "Script: {s}", script_ok: "Variables: {v} · goes to: {a}", script_none: "none", sim_vars: "Variables",
    angles: "Angles", add_angle: "+ Angle", angle_n: "Angle {n}", angle_item: "Angle {n}", angle_of: "Angle {n} of {m}", n_angles: "{n} angles", sim_angle_key: "Angle key (A): the next angle of a title with angles", sim_no_angles: "No angles here", tl_angle: "Angle {n}", angles_hint: "Other views of the same scene, switched with the remote's Angle key (an AVCHD card leaves them out). Each video must be at least as long as the title's; it is encoded with the title's settings and sound.", angles_none: "Angles need a single video file as the title's source.", angles_no_video: "To add an angle, import another video first: the project has no video but this title's.",
    frame_err: "Cannot show this frame", preview_err: "Preview failed",
    confirm_delete: "Delete “{x}”?", chapter_at: "Chapter {n}", playhead: "Playhead",
    workspace: "Workspace", menu_bar: "Menu bar", drag_resize: "Drag to resize", close_window: "Close", ws_default: "Default", monitor: "Monitor", no_menus: "(no Menus)", no_timelines: "(no Timelines)",
    project_preview: "Project Preview", search: "Search", step_back: "Step Backward", step_fwd: "Step Forward",
    prev_ch: "Previous Chapter", next_ch: "Next Chapter", tc_source: "Source", no_timeline_open: "Open a timeline from the Project panel to see it here.",
    prop_disc: "Disc", prop_title: "Timeline", prop_menu: "Menu", prop_button: "Button", prop_text: "Text", prop_shape: "Rectangle",
    prop_asset: "Asset", prop_playlist: "Chapter Playlist", prop_slideshow: "Slideshow",
    name_location: "Name and Location", project_settings: "Project Settings", location: "Location", transcode_settings: "Transcode Settings",
    np_transcode: "Codec: MPEG-2; Dimensions: {d}; Frame Rate: {f}; Audio: AC-3 / LPCM / DTS; Maximum Audio/Video Bitrate: 9.8 Mbps",
    np_transcode_bd: "Codec: H.264; Dimensions: 1920 × 1080 (or 1280 × 720); Frame Rate: {f}; Audio: AC-3 / LPCM / DTS; Maximum Video Bitrate: 40 Mbps",
    authoring_mode_hint: "What the project is made for: Build, Check project and the disc settings follow it. The Build panel can still make the other.",
    np_info: "The disc's settings can be changed at any time in the Properties panel (select the disc in the Flowchart).",
    cmd_quick_disc: "Quick disc…", qd_hint: "Drop a recording (one or more video files) and choose DVD or Blu-ray: oncemore makes the project, a title of each file, chapters and a chapter menu, then builds the disc. The project is an ordinary one afterwards, to change as you like.",
    qd_drop: "Drop video files here", qd_choose: "Choose files…", qd_preset: "Preset", qd_basic_hint: "Basic: a title of each file, each with a chapter menu, and a top menu from the Classic template.", qd_preset_hint: "A built-in preset is listed when it has as many titles as there are files.",
    qd_every: "Every few minutes", qd_scenes: "At scene changes", qd_burn: "Burn a disc when it is built", qd_make: "Make the disc",
    qd_step_project: "Making the project…", qd_step_upload: "Bringing in the files…", qd_step_chapters: "Placing the chapters…", qd_step_menu: "Making the menu…",
    qd_no_video: "None of the files is a video file.", qd_stopped: "The project made so far is kept: open it from the Project panel to go on.",
    np_open_sample: "Open the sample project", advanced: "Advanced", cancel: "Cancel",
    build_source: "Source", current_project: "Current Project", disc_info: "Disc Info",
    settings: "Settings", size_estimate: "Estimated size", check_project: "Check Project…", new_item: "New Item", delete_item: "Delete",
    tool_import_psd: "Make a menu from a Photoshop file", preview_close: "Close the preview",
    basic: "Basic", motion: "Motion", toggle_safe: "Show Safe Area",
    cmd_chapters_interval: "Add chapter points at intervals…", cmd_chapters_scenes: "Add chapter points at scene changes…",
    cmd_chapters_list: "Add chapters from a list of names…",
    nl_hint: "For a stage show filmed in one take (a dance recital): a chapter where each act starts, named from the list in the order of the show, and a menu with a button a name. The first name is the start of the recording: add a name first (an opening) if something comes before the first act. When the jingle plays before the first act too, tick \u201cThe first name is at the first play of the jingle\u201d instead.",
    nl_names: "Names, one a line", nl_open: "Open Excel / CSV…", nl_template: "Save an Excel template", nl_by: "Acts start",
    nl_by_silence: "after a pause", nl_by_marker: "where a jingle plays: a sound or video file of it",
    nl_by_here: "where a jingle plays: as it plays in this recording", nl_from: "The jingle starts at",
    nl_from_playhead: "Playhead", nl_length: "and lasts (s)", nl_here_hint: "Before opening this dialog, play the recording to where the jingle (the attack video's music) starts: that place is filled in below (Playhead puts it in again). Or type the time.",
    nl_seconds: "Pause of at least (s)", nl_noise: "Quieter than (dB)", nl_sound: "Jingle (a sound or video file)",
    nl_match: "Match (0–1)", nl_at: "Chapter", nl_at_start: "where the jingle starts", nl_at_end: "after the jingle", nl_edge_start: "Skip at the start (s)", nl_edge_end: "Skip at the end (s)", nl_edge_hint: "A pause or a jingle this close to the start (the announcements before the curtain) or to the end of the recording starts no act (0 or more).",
    nl_err_edge: "The start and the end to skip are 0 to 900 seconds.", nl_edge_said: "(Within {s} s of either end, none counts.)", nl_edge_said2: "(Within {a} s of the start and {b} s of the end, none counts.)", nl_preroll: "Start before the sound (s)", nl_preroll_hint: "Each chapter starts this long before the act's sound comes back (0 or more; at most half the silence is taken).",
    nl_err_preroll: "The start before the sound is 0 to 10 seconds.", nl_err_long: "Name {what} is longer than 120 characters. Make it shorter.", nl_heading: "Heading", nl_heading_size: "Heading size", nl_per_page: "Names a page", nl_columns: "Columns", nl_err_grid: "Too many names a page for the columns (at most 11 in a column): choose more columns or fewer names a page.", nl_look: "The menu's look",
    nl_look_hint: "Empty: as made (PLAY ALL, PREV, NEXT, “01  name”). The number and name: {n} (or {n:02d}) and {name}.", nl_look_preview: "Page 1 of the menu as these names and this look make it", nl_look_preview_none: "Type or open the names to see the menu here.", nl_playall: "PLAY ALL", nl_prev: "PREV", nl_next: "NEXT", nl_format: "Each name", nl_bg: "Background", nl_hl: "Selected colour",
    nl_sel: "Activated colour", nl_text: "Text",
    nl_find: "Find", nl_looking: "Reading the sound… (about half a minute an hour)", nl_found: "{n} chapters, and a menu with a button a name.", nl_found_only: "{n} chapters with their names (no menu of names).",
    nl_noattack: "\u201cNo attack\u201d marks", nl_noattack_one: "No attack", nl_noattack_first: "(the first name is the recording start)", nl_noattack_hint: "An act the jingle does not play before can be marked \u201cNo attack\u201d under the names: it is then not counted.", nl_noattack_why: "Can be marked when acts start where a jingle plays, once the names are typed.", nl_unplaced_head: "No chapter was placed for the \u201cno attack\u201d act(s):", nl_unplaced_how: "Play the recording to each act and use \u201cAdd chapter at playhead\u201d, then add their buttons in the menu editor.",
    nl_first_at_play: "The first name is at the first play of the jingle", nl_first_at_play_hint: "Tick it when the first act starts with the jingle too. The part before the first play (the opening) gets no name: it stays the title's first chapter, with no button in the menu of names, and the names start at chapter 2.", nl_head_row: "(before the first play: no name, no button)", nl_fewer_match_head: "For fewer parts, raise the match (e.g. 0.8). Or put the list right (the part before the first play has no name).", nl_more_match_head: "For more parts, lower the match (e.g. 0.45). Or put the list right (the part before the first play has no name).",
    nl_no_sound: "Choose the jingle's sound or video file: it is added to the project's media.", nl_choose_sound: "Choose a file\u2026", nl_none: "Write at least one name.",
    nl_no_from: "Give the time the jingle starts (play the recording to it, then press Playhead).",
    nl_mismatch: "{names} names, but the recording splits into {parts} parts.",
    nl_fewer_silence: "For fewer parts, make the pause longer or the level lower (e.g. -50 dB). Or put the list right (a name for the part before the first act).",
    nl_more_silence: "For more parts, make the pause shorter or the level higher (e.g. -30 dB). With applause or noise in the pauses and the same music before each act, choose \"where a jingle plays\" instead. Or put the list right (a name for the part before the first act).",
    nl_fewer_match: "For fewer parts, raise the match (e.g. 0.8). Or put the list right (a name for the part before the first play).",
    nl_has_chapters: "This title has {n} chapter(s) now. OK replaces them with the chapters found from the list: chapters and names you set by hand go; a thumbnail you chose stays with the chapter it falls in (Edit → Undo brings them back).",
    nl_fx_head: "OK also changes the following.", nl_fx_button: "button “{button}” of menu “{menu}”", nl_fx_playlist: "playlist “{id}”", nl_fx_sep: ", ", nl_fx_page: "“{id}”",
    nl_fx_chapters_replaced: "The title's {count} chapter(s) now (and their names) are replaced; thumbnails you chose stay with the chapter they fall in.",
    nl_fx_first_play: "The disc will start on the menu of names “{menu}”, not on “{was}”. To keep “{was}”, set the disc's “When the disc starts” afterwards.",
    nl_fx_end_action: "When this title ends, the menu of names “{menu}” shows, not “{was}”.",
    nl_fx_chapter_links: "These play a chapter of this title by its number, and that number will be another act: {where}. Check them after OK.",
    nl_fx_pages_removed: "Pages of the earlier list go: {pages}. Links to them go to “{menu}”.",
    nl_fx_names_menu_kept: "The menu of names {pages} is left as it is: its buttons play the chapters by number, now the new acts.",
    nl_no_menu: "No menu of names (the chapters and their names only)", nl_no_menu_hint: "For a chapter menu made from the chapters' names (the title's chapter menu) and a top menu of your own: the disc's first play and the title's “When it ends” are left as they are.",
    nl_remake: "This recording already has a menu of names: OK makes it again from the list. Its names, heading and PLAY ALL go back to how the list makes them; buttons, texts, a background and colours you added stay. Edit → Undo brings it back.",
    nl_sheet: "{n} names read from the sheet \u201c{s}\u201d.",
    answer_other: "Another project was opened meanwhile, so nothing was put in.", answer_changed: "The same part of the project was changed while this was being made, so nothing was put in. Please do it again.",
    nl_changed: "The project changed while the recording was read. Press Find again.",
    nl_err_silence: "The pause lasts more than 0 seconds.", nl_err_length: "The jingle lasts a second or more.",
    nl_err_big: "This file is larger than 10 MB: it is not a list of names.", nl_err_look: "The menu's look: a label is 1 to 40 characters, and each name is written with {n} and {name}.",
    nl_err_none: "No names in the file. Write one name a row under the heading \"チーム名\" (the template's column B), save it, and open it again.",
    nl_err_99: "More than 99 names: a title holds at most 99 chapters. Split the recording into two titles.",
    nl_err_end: "The jingle's start is past the recording's end, or less than a second before it. Play to the jingle and press Playhead.",
    nl_err_time: "The jingle's start is not a time. Write it as 0:12:30, or play to the jingle and press Playhead.",
    nl_err_glyph: "Name {what} has a character the menu cannot draw (an emoji, for one). Take it out.",
    nl_err_noname: "Chapter {what} has a name button, so its name cannot be empty. Give it a name, or write the list of names again.",
    nl_err_date: "{what}: Excel made these names a date or a time (3-1 becomes March 1st). Format the column as Text, type them again and save.",
    nl_err_file: "This file cannot be read as a list. Save it from Excel as an Excel Workbook (.xlsx) or CSV; from Numbers or Google Sheets, export it as Excel or CSV.",
    nl_err_short: "The jingle has less than a second of sound. Start it at the jingle's first sound.",
    nl_more_match: "For more parts, lower the match (e.g. 0.45). Or put the list right (a name for the part before the first play).",
    sc_sensitivity: "Sensitivity", sc_low: "Low (clear cuts only)", sc_medium: "Medium", sc_high: "High (smaller changes too)", sc_gap: "At least (s) apart", sc_threshold: "Threshold (lower finds more)", sc_threshold_ph: "by sensitivity", sc_threshold_hint: "0.05 to 0.95, instead of the sensitivity: lower finds smaller changes (high is 0.2, medium 0.35, low 0.5).",
    sc_find: "Find", sc_looking: "Looking for scene changes…",
    sc_err_gap: "The least gap {v} s is not a number of seconds from 1.", sc_err_threshold: "The threshold {v} is not from 0.05 to 0.95. Lower finds smaller changes (high is 0.2, low 0.5).",
    sc_err_number: "The threshold and the gap are numbers.", sc_err_read: "Cannot read {v} for scene changes.", sc_err_missing: "The file is not there: {v}", sc_found: "{n} scene changes found: {c} chapters.", sc_changed: "The settings changed: press Find again.", sc_stopped: "Stopped. Press Find to look again.",
    sc_hint: "Finds the cuts in the picture and puts a chapter at each, at least the given seconds apart.", cmd_replace_asset: "Replace asset…", cmd_project_settings: "Project settings…",
    cmd_edit_psd: "Edit menu in Photoshop", cmd_win_project: "Project", cmd_win_menus: "Menus", cmd_win_timelines: "Timelines", cmd_win_build: "Build",
    cmd_win_monitor: "Monitor", cmd_win_flowchart: "Flowchart", cmd_win_properties: "Properties", cmd_win_layers: "Layers", cmd_win_library: "Library",
    ci_every: "A chapter every", ci_minutes: "minutes", ci_seconds: "seconds", ci_replace: "Remove the chapters there are now (the first stays)",
    ci_preview: "{n} chapters on {d}.", ch_capped: "A title on this disc can have at most {max} chapters: {n} of the points are left out, and those kept are spread over the title.", cmd_chapters_from_source: "Import chapter markers from the source",
    cmd_import_chapters: "Import chapters from a file…", cmd_export_chapters: "Export chapters to a file…", ch_import: "Import…", ch_export: "Export…",
    chf_text: "Text (HH:MM:SS.mmm and the name)", chf_ogm: "OGM chapter text (CHAPTER01=)", chf_xml: "Matroska chapter XML",
    chf_imported: "{n} chapters read from the file ({f}).", chf_left_out: "{n} chapter(s) after the end of the title left out.",
    chf_hint: "The chapters and their names, in exports/ of the project folder. Each time is the one that starts the chapter's frame on the disc.",
    err_chapter_file_text: "The chapter file is not UTF-8, UTF-16 or Shift_JIS text.", err_chapter_file_time: "{where}: {value} is not a time (HH:MM:SS.mmm).",
    err_chapter_file_line: "{where}: the line is not CHAPTERnn= or CHAPTERnnNAME= with its time.", err_chapter_file_xml: "The chapter XML cannot be read as Matroska chapters ({why}).",
    err_chapter_file_empty: "The chapter file has no chapters.",
    no_source_chapters: "The source has no chapter markers.", ra_what: "Replace", ra_with: "With", ra_uses: "Used {n} time(s) in the project.", ra_missing: "missing",
    ra_hint: "Every use in the project then points to the new file: titles, clips, audio and subtitle tracks, menu backgrounds, buttons, slideshows, music.",
    ra_none: "The project uses no files yet.", psd_changed: "The Photoshop file of this menu has changed.", open_failed: "This system has no program to open the file with.",
    colour_set: "Colour set", cs_normal: "Normal colour", 
    cs_normal_hint: "Show the buttons' highlight shapes in this colour while they are not selected",
    cs_hint: "The colours of the buttons' highlight shapes: Normal (while not selected; optional), Selected and Activated.",
    layer_hide: "Hide (not on the disc)", layer_show: "Show",
    layers_show_all: "Show all", layers_hide_others: "Hide others",
    cmd_save_project_template: "Save project as template…", cmd_import_template: "Import from template…",
    ptpl_hint: "Keeps this project's shape for next time: the disc settings, the menus with copies of their pictures, fonts and music, and the titles as empty slots with their settings. The recordings, chapters, subtitles and the menus a list of names made are not kept.",
    ptpl_saved: "Saved “{n}” to your project templates. File > New project can start from it.", lib_project_templates: "Project templates",
    ptpl_none: "File > Save project as template keeps this project's menus and settings, without its recordings, for the next disc like it.",
    ptpl_titles: "{n} titles", ptpl_rename: "Rename", ptpl_new_name: "New name for “{x}”",
    np_presets: "Built-in presets", np_your_templates: "Your templates", np_builtin: "Built-in preset",
    np_template: "Template", np_from_template: "Create from template", np_template_hint: "The template's menus and settings, its titles waiting for this disc's recordings.",
    slot_empty: "No recording yet", slot_hint: "This title is an empty slot from a template: add its video. Choose a file, or drop one here.",
    slot_choose: "Choose a file…", slot_none: "— No recording yet —", status_slot: "No recording",
    imp_template: "Template", imp_bring: "Bring in", imp_menus: "Menus (with their pictures, fonts and music)",
    imp_disc: "Disc settings (first play, theme, font, thumbnail offset, subtitle style, sound, the look of the chapter menus)", imp_titles: "Title settings (When it ends, Menu key, chapter menu, web quality) on titles of the same id",
    imp_hint: "This project's media, chapters, menus of names and subtitles are not changed. Undo takes it all back.",
    imp_added: "Menus added", imp_renamed: "“{a}” is added as “{b}” (this project has a “{a}”)", imp_disc_set: "Disc settings", imp_titles_set: "Title settings on",
    imp_skipped: "Not taken (this project has no such link)", imp_nothing: "Nothing to bring in.", imp_none: "No project templates yet: File > Save project as template makes one.",
    cmd_revert_backup: "Revert to a saved version…", revert: "Revert", no_backups: "No earlier versions yet.",
    backups_hint: "oncemore keeps the project as it was before your changes, at most every {m} minutes (the last 30, in .oncemore-backup next to the project). Reverting is one more edit: Undo brings you back.",
    backup_counts: "{t} titles, {m} menus", confirm_revert: "Replace the project with this version? (Undo brings the current one back.)",
    cmd_save_template: "Save menu as template…", cmd_chapter_index: "Create chapter index…", cmd_add_page: "Add new page", cmd_delete_page: "Delete page",
    pages: "Pages", pages_hint: "The menu's pages, one shown at a time: each is a menu of its own on the disc. Buttons turn the pages (Next page, Previous page, Page n).",
    page_field: "Page", page_all: "every page", page_item: "Page {n}", page_next: "Next page", page_prev: "Previous page", page_of: "Page {n} of {m}",
    page_hint: "On this page only, or on every page of the menu (a heading, a background, buttons that turn the pages).", lib_my_styles: "My styles", ustyle_use: "Give the selected objects this look (a shape takes its colour)", ustyle_none: "No styles yet: select a text, button or shape and save its look.", ustyle_save: "Save selection as style…", ustyle_save_hint: "Keep the look of the selected object (font, size, colour, outline, shadow) for any menu of any project", ustyle_name: "Style name", ustyle_default_name: "My style", lib_my_templates: "My templates",
    utpl_use: "New menu from this template", utpl_none: "Menu > Save menu as template keeps a menu here, with its pictures, for every project.",
    utpl_hint: "The menu and copies of the files it uses (backgrounds, pictures, fonts, music) are kept in your template library, so any project can start a menu from it.",
    utpl_saved: "Saved “{n}” to the Library (My templates).",
    chapter_index_hint: "Makes the title's chapter menu (six chapters a page unless set otherwise, with the chapters' names and thumbnails) and opens it.",
    theme_dark: "Dark", theme_light: "Light",
    theme_auto: "Auto (as the Mac or system)", busy_build: "Building the disc", busy_transcode: "Transcoding titles", busy_slideshows: "Rendering slideshows", busy_burn: "Burning a disc",
    ended_build_ok: "The build is done", ended_build_fail: "The build failed", ended_transcode_ok: "Transcoding is done", ended_transcode_fail: "Transcoding failed", ended_slideshows_ok: "The slideshows are rendered", ended_slideshows_fail: "Rendering the slideshows failed",
    ended_burn_ok: "The disc is burned", ended_burn_fail: "Burning failed",
    skin: "Skin", skin_modern: "Modern", skin_classic: "Classic", skin_hint: "Classic: the look of the classic disc authoring apps (mid-grey panels, light fields, amber timecode). The layout is the same.",
    // P48: the full menu bar
    m_open_recent: "Open recent project", m_import_as: "Import as", m_transcode: "Transcode", m_render: "Render", m_build: "Build", m_export_subs: "Export subtitles",
    m_align: "Align", m_distribute: "Distribute", m_arrange: "Arrange", m_rotate: "Rotate", m_tools: "Tools", m_highlights: "Show highlights", m_workspace: "Workspace",
    cmd_new_project: "New project…", cmd_open_project: "Open project…", cmd_save: "Save", cmd_save_as: "Save as…",
    cmd_import_menu: "Menu…", cmd_import_timeline: "Timeline…", cmd_import_slideshow: "Slideshow…", cmd_import_popup: "Pop-up menu…",
    cmd_locate_asset: "Locate asset…", cmd_interpret_footage: "Interpret footage…", cmd_transcode_settings: "Transcode settings…",
    cmd_render_slideshows: "Slideshows", cmd_rom_folder: "DVD-ROM content…",
    cmd_build_dvd_iso: "DVD image…", cmd_build_dvd_folder: "DVD folder…", cmd_build_dvd_disc: "DVD disc…",
    cmd_build_bd_iso: "Blu-ray image…", cmd_build_bd_folder: "Blu-ray folder…", cmd_build_bd_disc: "Blu-ray disc…", cmd_build_web: "Web (HTML5)…", cmd_close_window: "Close window",
    cmd_cut: "Cut", cmd_copy: "Copy", cmd_paste: "Paste", cmd_select_all: "Select all", cmd_deselect_all: "Deselect all",
    cmd_rename: "Rename…", cmd_edit_original: "Edit original",
    cmd_bring_forward: "Bring forward", cmd_send_backward: "Send backward", cmd_convert_button: "Convert to button", cmd_convert_object: "Convert to object",
    cmd_drop_shadow: "Drop shadow and stroke…",
    cmd_add_button: "Add button", cmd_add_text: "Add text", cmd_add_rectangle: "Add rectangle", cmd_add_picture: "Add picture…",
    cmd_default_button: "Set as default button", cmd_colour_set: "Edit menu colour set…", cmd_save_menu_file: "Save menu as file",
    cmd_set_first_play: "Set as first play",
    remove_media: "Remove from project",
    remove_media_used: "{x} is used {n} time(s) in the project, so it cannot be removed. Point those uses at another file first with File > Replace asset…, then remove it.",
    remove_media_confirm: "Remove {x} from the project?\n\nThe file is moved to the \"removed\" folder in the project folder; you can put it back from there.",
    fp_stops: "{x} is played when the disc starts, but its \"When it ends\" is Stop, so the disc stops after it. To go to a menu next, set \"When it ends\" to a menu in its properties.",
    cmd_chapter_playlist: "New chapter playlist…", cmd_add_audio_track: "Add audio track…", cmd_add_subtitle_track: "Add subtitle track…",
    cmd_import_subtitles: "Import subtitles…", cmd_export_subtitles: "SubRip…", cmd_export_subtitles_script: "Text script…", cmd_clear_chapters: "Clear all chapter points",
    cmd_set_poster: "Use the playhead's frame as the thumbnail", cmd_save_frame: "Save frame as file",
    cmd_zoom_fit: "Fit in window", cmd_zoom_actual: "Actual size", cmd_snap: "Snap to objects and safe area",
    cmd_show_guides: "Show guides", cmd_lock_guides: "Lock guides", cmd_clear_guides: "Clear guides", cmd_new_guide: "New guide…",
    cmd_snap_guides: "Snap to guides", cmd_rotate_180: "180°", cmd_rotate_cw: "90° CW", cmd_rotate_ccw: "90° CCW",
    cmd_flip_h: "Flip horizontal", cmd_flip_v: "Flip vertical", cmd_tool_rotate: "Rotate tool",
    tool_rotate: "Rotate: drag an object around its centre (Shift: 45° steps)", guides: "Guides", new_guide: "New guide",
    guide_horizontal: "Horizontal guide", guide_vertical: "Vertical guide", guide_position: "Position (pixels)",
    guide_hint: "Guides help place objects in this menu; they are kept with it and never appear on the disc. Drag a guide to move it, off the menu to remove it.",
    transform: "Rotate and flip", rotation: "Rotation (° clockwise)", flip: "Flip", flip_none: "None", flip_horizontal: "Horizontal",
    flip_vertical: "Vertical", flip_both: "Both", transform_thumb_hint: "The label or picture turns with its highlight; the thumbnail stays as it is.",
    cmd_view_normal: "Normal", cmd_view_selected: "Selected", cmd_view_activated: "Activated", cmd_exact_preview: "Show the menu as on the disc",
    cmd_reset_workspace: "Reset workspace", cmd_reload: "Reload", cmd_full_screen: "Enter full screen", cmd_minimize: "Minimise", cmd_zoom_window: "Zoom",
    cmd_help: "oncemore help", help_search: "Search the help", help_none: "Nothing found.",
    cmd_guide: "What do you want to do?", gd_tab_tasks: "Tasks", gd_tab_chart: "Writing out the disc", gd_tasks_hint: "Choose what you want to do: the app opens its dialog or shows its setting, lit for a moment.", gd_chart_hint: "Follow the arrows from what you want to make to how. A box at the end takes you there, with the format and the output already chosen.", gd_group_start: "Getting started", gd_group_chapters: "Chapters", gd_group_menus: "Menus", gd_group_sound: "Sound and subtitles", gd_group_write: "Check and write out", gd_out: "Write out the project", gd_burn_now: "Burn a disc now", gd_copies: "Many copies of one disc", gd_web_folder: "A folder to open in a browser", gd_avchd: "AVCHD for an SD card or a USB stick", gd_avchd_card: "In the Terminal", gd_have_iso: "An .iso disc image I already have", gd_one_disc: "One disc", gd_need_button: "Make a menu with a button first.", gd_need_recording: "This needs a title made from one recording (not a slideshow or joined clips).", gd_need_chapter_menu: "No title has a chapter menu yet. Make one first (Menu › Create chapter index…).", gd_not_now: "Not possible right now.", gd_add_videos: "Add my videos to the project", gd_make_title: "Make a title from a video", gd_slideshow: "Make a slideshow of pictures", gd_dvd_or_bd: "Make a Blu-ray instead of a DVD (or back)", gd_from_template: "Start a new project from a preset or a template", gd_save_template: "Keep this project's shape as a template", gd_import_template: "Bring menus or settings in from a template", gd_chapter_here: "Add a chapter where the playhead is", gd_chapters_names: "Make chapters from a list of names (a recital, a concert)", gd_chapters_jingle: "Make chapters where a jingle or a song plays", gd_chapters_scenes: "Make chapters at scene changes", gd_chapters_interval: "Make a chapter every few minutes", gd_new_menu: "Make a menu", gd_chapter_menu: "Make a chapter menu with thumbnails", gd_chapter_menu_settings: "Change a title's chapter menu", gd_chapters_per_page: "Change how many chapters a chapter menu page shows", gd_thumb_disc: "Change where thumbnails are taken (the whole disc)", gd_thumb_title: "Change where thumbnails are taken (one title's chapter menu)", gd_open_chapter_menu: "See a chapter menu as it will look", gd_names_look: "Change the look of the menu of names", gd_link_button: "Link a button to a title, a chapter or a menu", gd_first_play: "Choose what plays when the disc goes in", gd_menu_template: "Start a menu from a template", gd_sound_track: "Add another sound track (a language, a commentary)", gd_subtitles: "Add subtitles", gd_preview: "Try the disc with an on-screen remote", gd_check: "Check the project and its size before building", gd_write_out: "Write out the disc: DVD, Blu-ray, web or MP4", gd_burn_iso: "Burn a disc image I already have",
    cmd_check_updates: "Check for Updates…", updates_text: "This is oncemore {v}. oncemore connects to the internet only here, when you ask, and once at start if you turn that on below: Check asks GitHub for the latest version.", open_releases: "Open the releases page",
    up_check: "Check", up_checking: "Asking GitHub…", up_latest: "oncemore {v} is the latest version.", up_newer: "oncemore {v} is out (you have {c}).",
    up_download: "Download", up_downloading: "Downloading {name}… {pct}", up_done: "Downloaded and checked ({path}). Quit oncemore, unzip it and move Oncemore.app to Applications, replacing the old one.",
    up_reveal: "Show in Finder", up_no_mac: "To update, run pip install --upgrade git+https://github.com/kajisho5/oncemore@v{v}", up_whats_new: "What is new",
    up_at_start: "Check for updates when the app starts", up_at_start_hint: "When the app starts, at most once a day, oncemore asks GitHub (api.github.com) for the latest version, and says something only when a newer one is out. Nothing about you is sent but what any download sends.",
    up_ask_title: "Check for updates when the app starts?", up_ask_text: "oncemore can ask GitHub (api.github.com) whether a newer version is out each time the app starts, at most once a day. That connects to the internet; nothing about you is sent but what any download sends. Until you answer, it does not. You can change this later in Preferences or in Help › Check for Updates.",
    up_ask_yes: "Check at start", up_ask_no: "Don't check", up_available: "oncemore {v} is available", up_you_have: "You have {c}.", up_later: "Later", up_skip: "Skip this version", updates_heading: "Updates",
    cmd_sponsor: "Support oncemore (GitHub Sponsors)…", sponsor_text: "oncemore is free. If it helps you, you can support its development through GitHub Sponsors.",
    folder: "Folder", shadow_offset: "Shadow distance", outline_width: "Stroke width",
    no_recent: "No recent projects", folders: "Folders", fb_up: "Up one folder", fb_home: "Home", fb_empty: "No folders in here.",
    fb_hint_open: "Choose the project's folder (◉ marks folders with a project). A folder without one starts a new project.",
    fb_hint_new: "The project gets a folder of its own here: the project file, and the media you bring in.",
    fb_hint_save_as: "The project and its media are copied to a new folder here, which you then work in (builds and caches are not copied).",
    cmd_burn_image: "Burn disc image…", fb_hint_burn: "Choose a disc image (.iso) made before. It is written as it is: nothing is built again.",
    fb_empty_iso: "No folders or disc images in here.", bi_dvd: "DVD-Video", bi_bluray: "Blu-ray", bi_other: "Disc image",
    m_print: "Print files", cmd_print_jacket: "Case insert (PDF)", cmd_print_label: "Disc label (PDF)",
    cmd_import_disc: "Import from disc…", dk_hint: "Choose a VIDEO_TS folder, a disc's folder or a DVD image (.iso). The titles you tick are copied into media/ with their chapters; a picture a DVD takes as it is is used without encoding again.",
    dk_titles: "Titles on the disc", dk_none: "Not a DVD-Video folder or image.", dk_copying: "Copying the titles…", dk_ok: "Import",
    dk_title: "Title {n}: {len}, {ch} chapter(s), {audio}", dk_done: "Added to the project", dk_as_is: "used as it is", dk_encoded: "encoded ({why})",
    bi_go: "Burn", bi_choose: "Choose another image", bi_burning: "Burning… (the writer ejects the disc when it is done)",
    bi_done_1: "1 copy burned", bi_done_n: "{n} copies burned", bi_failed: "Burning failed", bi_again: "Try again", bi_another: "Burn another copy",
    bi_insert: "Insert a blank disc in the writer, then press OK to burn the next copy.",
    bi_verified: "The writer read the whole disc back after writing it, and it matches the image.",
    bi_test: "Test write (the laser stays off: nothing is written)", bi_testing: "Test write… (the laser is off)",
    bi_test_hint: "A rehearsal of the whole burn with this disc, writer and speed. DVD-R blanks allow it; DVD+R and BD-R blanks usually do not, and the writer then says so. Needs a Mac.",
    bi_test_done: "Test write finished: burning this disc this way works. Nothing was written, so the disc is still blank.",
    bi_also: "Also burn on", bi_auto: "Burn the next copy by itself once a blank disc is in", bi_copies: "Copies (each writer)",
    start_at: "Start at", start_at_hint: "Empty: start now. Otherwise at that time today (tomorrow if it has gone by). Keep the app open; the Mac stays awake until then, and Cancel stops the wait.",
    step_wait: "Waiting until {i}", step_wait_disc: "Waiting for a blank disc",
    err_start_at: "A start time is hours and minutes, like 22:30 on a 24-hour clock.", err_burn_test_mac: "A test write needs a Mac.",
    bp_no_writer: "No disc writer was found. Connect the writer (and switch it on), or name it as the Recorder.",
    bp_no_blank: "There is no blank disc in the writer, or the disc cannot be written. Insert a new blank disc (a DVD-R / DVD+R, or a BD-R for a Blu-ray image).",
    bp_too_small: "The image does not fit on this disc. A DVD image over 4.7 GB needs a dual-layer blank (DVD+R DL); a Blu-ray image over 25 GB needs a BD-R DL.",
    bp_verify: "The disc was written but did not read back correctly. Throw it away and try another blank disc, if you can of another brand, and at a lower speed.",
    bp_busy: "The writer is busy. Close any other program that uses it and try again.",
    bp_burn_stopped: "Burning was stopped before the end: the disc may be unusable. Try it in a player; if it does not play, burn the image again on a new blank disc.",
    cancel_job: "Cancel", cancelling: "Stopping…", build_cancelled: "Stopped",
    cancel_confirm: "Stop this job? Titles already encoded are kept and used next time; the output being written is removed.",
    cancel_burn_confirm: "Stop burning? The disc being written will probably be unusable.",
    job_ask_stop: "Stop", job_ask_keep: "Keep going",
    job_elapsed: "{t} elapsed", job_left_min: "about {n} min left", job_left_less: "less than a minute left",
    pause_job: "Pause", resume_job: "Resume", job_paused: "Paused",
    burn_no_pause: "A burn cannot be paused: a disc whose writing stops half way is ruined. The build before it can be.",
    err_pause_burn: "A burn cannot be paused: a disc whose writing stops half way is ruined.",
    jobs_heading: "Building and transcoding", enc_threads: "Encoder threads", enc_threads_unit: "of {n} (empty or 0 for all)",
    enc_threads_hint: "At most this many threads for each ffmpeg that encodes (its decoding, filters and encoder), so that the Mac stays usable during a long build. Fewer threads take longer.",
    low_priority: "Lower priority", low_priority_hint: "Builds and transcodes run their programs at a lower priority, so that other work comes first. Turned on during a job, it applies at once; turned off, from the next program. A burn keeps its priority.",
    no_space: "Not enough free space: about {need} is needed on the disk of {folder}, and {free} is free.",
    bp_too_big: "The image is bigger than any disc of its kind holds. Build the disc smaller (shorter titles or a lower bitrate).",
    bp_other: "Try another blank disc, at a lower speed. The full log is in burn.log.",
    bi_hint: "Insert a blank disc (DVD, or BD for a Blu-ray image) before you burn. After each disc you can burn another copy of the same image.",
    id_taken: "That id is empty or already used.", export: "Export", exported_to: "Saved in the project folder:",
    rendering_n: "Rendering {i} of {n}: {t}…", rendered_n: "{n} slideshows rendered.", this_title: "this title",
    chapter_playlist_hint: "A playlist that plays the title's chapters one after another (each is an item you can reorder or remove).",
    export_subs_hint: "Which track? It is saved in exports/.", export_all_tracks: "Export all",
    fmt_srt: "SubRip (.srt)", fmt_script: "Text script (.txt)", script_import: "Import subtitles (text script)",
    script_hint: "A text script has a number, the start and end timecode and the text for each subtitle; its look comes from the subtitle style. Timecode hh;mm;ss;ff is NTSC drop frame. In an image script the text is a picture file next to the script (import them together); the pictures keep their own colours. Display_Area and Directory lines, FAB image scripts (each picture with its place) and UTF-16 files are read too.",
    tc_absolute: "Absolute: the timecode is the title's", tc_relative: "Relative to", sub_offset: "Offset",
    captions: "Closed captions", cc_hint: "Line-21 captions for TVs and players with a caption decoder: an .scc caption file as it is, or a subtitle file sent as pop-on captions (32 characters a row, Latin letters). DVD only.", cc_pal: "Closed captions (line 21) are for NTSC discs.",
    sub_offset_hint: "Taken off every subtitle's time: the start of the source's own timecode (e.g. 01;00;00;00)",
    why_no_project: "Open a project first.", why_no_timeline: "Open a timeline first (the Timelines tab).", why_slideshow: "Not for a slideshow, whose chapters are its slides.",
    why_no_recording: "This timeline has no recording yet.", why_clips: "Only for a timeline of one recording, not one made of clips.", why_no_length: "The recording is still being read.",
    why_no_chapters: "This timeline has no chapter points to clear.", why_no_titles: "The project has no timeline yet.", why_no_chaptered: "No timeline has chapter points yet.", why_join: "Choose two or more videos in the Project panel first: Cmd-click (Ctrl-click) each, in the order they are to play.",
    cmd_chapter_names: "Show chapter names", chapter_label: "Chapter {n}",
    button_number: "Number", number_on_remote: "{n} (number key {k})",
    button_number_hint: "The button's number: the remote's number keys select it by this number. The other buttons are numbered again to close up.",
    button_offset: "Button number offset", button_offset_hint: "Added to every button's number for the number keys: with 10, the first button is 11 (to match chapter numbers, say). The last button's number is 99 at most (a remote's number keys), so the offset is at most 99 less the buttons on a page.",
    confirm_clear_chapters: "Remove every chapter point after the start?",
    at_add_all: "Add all", at_stream_item: "{n}: {c}, {ch} ch", at_stream_used: "(already a track)", at_stream_pick: "The source's streams…",
    sub_own_look: "Look", sub_own_look_hint: "This track's own size, margin and alignment. Empty: the disc's subtitle look.", sub_align_disc: "The disc's",
    uops: "Remote keys turned off", uops_all_titles: "Apply to all titles", uops_all_menus: "Apply to all menus",
    uops_all_titles_ask: "Turn off these remote keys, and only these, in every title?", uops_all_menus_ask: "Turn off these remote keys, and only these, in every menu?", uops_hint_title: "What the viewer cannot do while this title plays, e.g. skip a notice. Players follow it (DVD: user operations; Blu-ray: UO mask).",
    uops_hint_menu: "What the viewer cannot do while this menu shows.",
    uop_next: "Next chapter", uop_prev: "Previous chapter", uop_fast_forward: "Fast forward", uop_rewind: "Rewind", uop_pause: "Pause", uop_stop: "Stop",
    uop_search: "Number keys (title, chapter, time search)", uop_menu: "Menu / Pop-up key", uop_title: "Title / Top Menu key", uop_audio: "Audio change", uop_subtitle: "Subtitle change",
    // errors, check issues and navigation notes by their code (DECISIONS §189)
    err_project_not_found: "The project file is not there ({file}).", err_bad_json: "The project file cannot be read (line {line}, column {column}).",
    err_project_not_utf8: "The project file is not UTF-8 text ({file}).", err_project_unreadable: "The project file cannot be opened ({file}).",
    err_schema_invalid: "The project has settings oncemore cannot use.", err_project_invalid: "The project has problems.",
    err_file_not_found: "File not found ({file}).", err_video_bitrate_range: "The video bitrate is from 1M to 8M.",
    err_web_audio_bitrate_range: "The sound bitrate is from 64k to 320k.", err_page_no_buttons: "Page {n} has no buttons.",
    err_duplicate_id: "The id \"{id}\" is used twice.", err_chapters_order: "Each chapter must come after the one before it.",
    err_ac3_bitrate_range: "The AC-3 bitrate is from 64k to 448k.", err_title_no_source: "Give the title a video, a slideshow or clips.",
    err_lpcm_bits: "LPCM bits are auto, 16 or 24.", err_lpcm_rate: "{n} tracks of 24-bit LPCM need {rate} Mbit/s; a DVD carries 9.8 Mbit/s and the picture needs at least 1. Set LPCM bits to 16 or Auto.", err_dither: "Dither is triangular, triangular_hp, shibata or none.",
    err_out_before_in: "The out point must be after the in point.", err_no_recording: "Title \"{title}\" has no recording yet. Add its video.",
    err_one_default_audio: "Only one audio track can be the default.", err_keys_and_more: "Key frames set the movement and fading themselves; remove the other animation settings.", err_keys_too_few: "Key frames need at least two: where the object starts and where it goes.", err_keys_order: "Each key frame's time must be later than the one before it.", err_transition_both: "A button has either a transition video or a transition made here, not both.", err_too_many_audio_tracks: "This title has {n} audio tracks; a title on this disc has at most {max}.", err_too_many_angles: "This title has {n} angles besides its video; a title on this disc has at most {max}. Remove some.", err_bd_angles_popup: "A Blu-ray title with angles cannot have a pop-up menu ({menu}): clear the title's Menu-key menu or its angles.", err_one_default_subtitle: "Only one subtitle track can be the default.",
    err_captions_ntsc: "Closed captions (line 21) are for NTSC discs.", err_pulldown_ntsc: "3:2 pulldown is for NTSC discs.",
    err_end_before_start: "The end must be after the start.", err_all_buttons_hidden: "Every button is hidden. A menu needs at least one.",
    err_y_too_low: "It must be higher than {max} (the bottom of a {standard} picture).", err_no_button_here: "There is no button \"{id}\" in this menu.",
    err_subtitle_margin: "The subtitles' bottom margin must be less than the frame's height ({h}): the lines would be off the picture.", err_dvd_menu_too_long: "A DVD menu or link transition is at most 1800 seconds (“{menu}”, {seconds} s): they share one file that must stay under 1 GiB. A Blu-ray's can be longer.", err_playlist_empty: "A playlist needs at least one item.",
    err_no_title: "There is no title \"{id}\".", err_no_menu: "There is no menu \"{id}\".", err_no_playlist: "There is no playlist \"{id}\".",
    err_no_script: "There is no script \"{id}\".", err_menu_no_button: "Menu \"{menu}\" has no button \"{button}\".",
    err_few_chapters: "Title \"{title}\" has only {n} chapters.", err_no_audio_stream: "There is no audio track {n} (the titles have {have}).",
    err_no_subtitle_stream: "There is no subtitle track {n} (the titles have {have}).", err_resume_menu_only: "Resume is only for menu buttons.",
    err_lastmenu_no_menu: "Going back to the last menu needs a menu.",
    err_no_video: "There is no picture in this file.", err_no_duration: "The length of this file cannot be read.",
    err_chapter_past_end: "The chapter at {at} s is after the end ({end} s).", err_button_past_end: "The button starts at {at} s, after the end ({end} s).",
    err_no_audio: "There is no sound in this file.", err_not_video: "This must be a video whose length can be read.",
    err_subtitle_colours: "The subtitles use {n} colours; a DVD title has 16. Use fewer.",
    err_media_check: "Some media files have problems.", err_menu_check: "Some menus have problems.",
    err_buttons_overlap: "In menu \"{menu}\", buttons \"{a}\" and \"{b}\" overlap. Move them apart.",
    err_menus_too_big: "The menus and link transitions are {mib} MiB; a DVD holds at most {max} MiB of them.",
    err_menus_too_big_hint: "Make the motion menus shorter, or give a long piece of music to a still menu.",
    err_subtitle_too_big: "The subtitle at {at} is too large to put on the disc.",
    err_subtitle_too_big_hint: "Make the subtitles smaller (subtitle size) or the cue shorter.",
    err_disc_too_full: "The disc is {gib} GB, more than a {target} holds ({max} GB).", err_disc_too_full_hint: "Lower the video bitrate, use shorter titles or a larger disc.",
    err_image_too_big: "The disc image is {gib} GB, more than a {target} holds.",
    err_image_busy: "{name} is being built already, in another window or on the command line. Wait for it to end.",
    err_disk_full: "The disk is full ({tool} could not write its output).", err_disk_full_hint: "Make room on the disk (the output folder, the media cache and the temporary folder are on it), then build again.",
    err_file_missing: "A file is not there ({path}).", err_file_missing_hint: "Put the file back, or choose it again, then build again.",
    err_file_denied: "No permission to read or write {path}.",
    err_too_many_chapters: "This title has {n} chapters; a title on this disc has at most {max} (a Blu-ray title 999).", err_too_many_titles: "The project has {n} titles; this disc has at most {max} (a Blu-ray 999).",
    err_folder_read_only: "Cannot write in {path}: the folder is read-only.", err_folder_read_only_hint: "Choose an output folder you may write in (or change this folder's permissions), then build again.",
    err_library_failed: "Writing the disc failed in {library} ({detail}).",
    err_burn_failed: "Burning the disc failed.",
    err_not_fit_full: "It does not fit on the disc: the sound, the menus and the titles with their own bitrate already take all of it.",
    warn_low_rate: "the picture gets {rate} Mbit/s on average ({hours} hours of video on one disc). Below about {min} Mbit/s, fast movement can look blocky on a TV. For a clearer picture, split the show over two discs.",
    warn_low_rate_bigger: "the picture gets {rate} Mbit/s on average ({hours} hours of video on one disc). Below about {min} Mbit/s, fast movement can look blocky on a TV. For a clearer picture, use a {bigger} disc or split the show over two discs.",
    warn_sound_limited: "Title “{title}”: {gain} dB after the loudness takes the peaks past full scale, so a limiter holds them under -1 dBFS (the loudest moments come out a little quieter). For a louder title without that, raise its loudness instead.",
    warn_sound_none: "Title “{title}” has no sound, so its sound settings ({keys}) do nothing.", warn_title_very_short: "Title “{title}” is {seconds} s long, so it is over before it can be seen.", warn_sound_only_black: "Title “{title}” has sound and no picture, so it shows a black picture. Give it a still picture, or make it a slideshow.",
    warn_surround_to_stereo: "Title “{title}” has surround sound ({n} channels), which is mixed to stereo. Choose 5.1 surround under Channels to keep it (or Stereo to leave it so).", warn_sound_shifted_out: "Title “{title}”: a delay of {ms} ms moves its sound out of the title, so it has no sound.",
    warn_lpcm_rate_16: "Title “{title}”: with 24-bit LPCM the picture would have less than a DVD needs of its rate, so its sound is written at 16 bits (dithered).",
    warn_lpcm_fit_16: "Title “{title}”: with 24-bit LPCM the titles would not fit on the disc, so its sound is written at 16 bits (dithered).",
    err_not_fit: "It does not fit on the disc: {minutes} min would need {rate} Mbit/s of video (at least {min}). Use shorter titles or a larger disc.",
    err_estimate_too_big: "The disc would be about {gib} GB, more than it holds ({max} GB).",
    split_disc: "Split into two discs…", split_disc_hint: "Two new projects beside this one's folder, the titles shared between them so each fits",
    split_ask: "Two new projects are written beside this project's folder (its name with -disc1 and -disc2), the titles shared between them at the place where both halves fit best. This project is not changed. A button, or a When it ends setting, that leads to what went to the other disc opens a short notice instead.",
    split_next: "Continued on Disc 2", split_prev: "Continued from Disc 1", split_back: "Back",
    split_go: "Split", split_working: "Splitting…", split_done: "The project was split into two discs",
    split_disc_n: "Disc {n}", split_open: "Open disc {n}", split_nothing: "Nothing was written; the project is as it was.",
    split_where_title: "Cut after the title {title}.", split_where_chapter: "Cut in the title {title} at a chapter ({time}).",
    err_split_not_dvd: "Splitting is for a DVD project; a Blu-ray holds five times as much.",
    err_split_scripts: "The project has navigation scripts, which could jump to either disc, so it is not split.",
    err_split_empty: "The title {title} has no recording yet.",
    err_split_no_cut: "There is no place to cut: one title that cannot be cut at a chapter, or playlists that hold titles from both ends of the disc.",
    err_split_no_fit: "No cut leaves two halves that each fit on the disc.",
    err_split_fits: "It fits on one disc with a good picture as it is, so it is not split.",
    err_split_exists: "{folder} already exists. Move or rename it first.",
    err_split_invalid: "Disc {side} would not pass the project check ({detail}).",
    err_title_no_video: "Title \"{title}\" has no picture in its file.", err_cannot_read: "{file} cannot be read.",
    err_sound_copied: "The sound is copied as it is (AC-3 copied unchanged, or DTS), so it cannot be moved or made louder.", err_burn_speed: "A burn speed is Max or 1 to 16.", err_cannot_link: "The file cannot be linked here; import it instead (it is copied).", err_no_such_title: "There is no title \"{title}\" in the project.",
    audio_delay: "Sound delay (ms)", audio_gain: "Volume (dB)", loudness: "Loudness", loudness_off: "As recorded", loudness_23: "-23 LUFS (broadcast, discs)", loudness_16: "-16 LUFS (louder, for the web)",
    disc_audio_codec: "Titles' sound", disc_audio_loud: "Titles' loudness", disc_audio_hint: "For every title whose own audio settings leave it out. Sound copied as it is keeps its own; a 5.1 title stays AC-3.", disc_audio_codec_own: "The disc's ({c})", disc_audio_loud_own: "The disc's ({l} LUFS)",
    sound_hint: "For a recording whose sound is out of sync, or too quiet next to the menu music. Delay: positive plays the sound later, negative earlier (any number of ms; by the title's length or more it has no sound, and the build says so); the picture, chapters and subtitles keep their times. Loudness measures the title first, then brings it to that level (-70 to -5 LUFS; empty: off). Volume is added after it (-144 to 144 dB; past ±20 is rarely wanted).",
    lpcm_bits: "LPCM bits", lpcm_bits_auto: "Auto (24 for a 24-bit source where the disc takes it)", bits_16: "16-bit", bits_24: "24-bit",
    dither: "Dither", dither_triangular: "Triangular (default)", dither_triangular_hp: "Triangular, high-passed", dither_shibata: "Shibata (noise shaped)", dither_none: "None (rounded)",
    lpcm_hint: "A Blu-ray or a DVD keeps 24-bit sound at 24 bits. When the sound is brought to fewer bits, it is dithered; a 16-bit source left as it is is written exactly.",
    sound_copied_hint: "The sound is copied as it is (AC-3 copied unchanged, or DTS), so its delay, volume and loudness cannot be changed.",
    tone_map: "Tone-map HDR to SDR", tone_map_hint: "A phone's HDR video (HLG or PQ) looks washed out on a DVD or Blu-ray unless it is tone-mapped. Leave it on; it does nothing to other video.",
    output_folder: "Output folder", output_folder_hint: "Where Build writes the disc image, the disc folder, the web version and MP4 files: a folder in the project, or a full path. Empty: output.",
    burn_speed: "Burn speed", burn_speed_hint: "A lower speed is often more reliable on cheap blank discs. Automatic: the writer chooses. A writer goes no faster than it can, whatever is asked; a project can ask for any whole number from 1.", speed_auto: "Automatic", speed_max: "Max",
    format_mp4: "MP4 to share", mp4_note: "The titles as MP4 (H.264 and AAC, the web version's size and quality) with their chapters, to send or put online. One sound track per title; no menus or subtitles.", mp4_titles: "One MP4 per title", mp4_joined: "The whole show in one MP4 (a chapter at every title and chapter)",
    cmd_link_files: "Link a recording…", link_ok: "Link", link_warn: "The file stays where it is and is not copied into the project. Keep it there: a copy of the project folder, or the project on another Mac, does not carry it (use Locate asset there).", linked_hint: "Linked: the file is kept outside the project",
    err_font_not_found: "The font {font} is not there.", err_font_lacks: "The font {font} has no characters for {chars}",
    err_disc_not_found: "{path} is not there.", err_disc_no_video_ts: "This is not a DVD-Video disc: choose a VIDEO_TS folder, a disc's folder or a DVD image (.iso).",
    err_disc_no_iso9660: "This image has no ISO 9660 folders. Open it in the Finder and choose the VIDEO_TS folder of the disc it shows.",
    err_disc_bad_ifo: "The disc's IFO files cannot be read.", err_disc_no_titles: "The disc has no titles.", err_disc_no_title: "The disc has no title {n} (it has {count}).",
    err_font_lacks_hint: "They would be drawn as empty boxes. Choose a font that has them.",
    err_no_font: "No font for the menu text was found.", err_no_font_hint: "Choose a font file (.ttf, .otf or .ttc) for the disc.",
    err_no_font_draws: "No installed font can draw {chars}", err_no_font_draws_hint: "Install a font that has them, or choose one for the disc. Emoji cannot be drawn.",
    err_menu_emoji: "The menu font cannot draw emoji ({chars}), in {where}", err_menu_emoji_hint: "Take the emoji out: menu text is drawn with one font, and no font draws emoji.",
    err_image_transparent: "The picture of button \"{button}\" in menu \"{menu}\" is fully transparent. Use a frame highlight.",
    err_image_off_menu: "The picture of button \"{button}\" in menu \"{menu}\" runs off the menu. Make it smaller or move it.",
    err_label_off_menu: "The label of button \"{button}\" in menu \"{menu}\" is empty or off the screen.",
    err_tools_missing: "Some programs oncemore needs are missing ({tools}).", err_tools_missing_hint: "Install them with {install}",
    err_tool_cannot_run: "{tool} cannot be run.", err_tool_failed: "{tool} failed. The log below says why.",
    err_busy: "A build is already running.", err_busy_burn: "A burn is already running.", err_busy_transcode: "A transcode is already running.", err_busy_slideshows: "Slideshows are being rendered.", err_busy_build_burn: "A build and burn is already running.", err_wait_job: "Wait for the build or transcode to finish first.",
    queue: "Queue", queue_add: "Add to queue", queue_add_hint: "Builds in the queue run one after another, each from its project as saved when its turn comes. A burn cannot wait in it; build an image, then burn it.",
    queue_other: "Add another project…", queue_clear: "Clear finished", queue_empty: "Nothing waits in the queue.", queue_up: "Earlier", queue_down: "Later", queue_remove: "Remove from the queue",
    queue_waiting: "Waiting", queue_running: "Building", queue_done: "Done", queue_failed: "Failed", queue_cancelled: "Stopped", queue_iso: "image", queue_folder: "folder", queue_fast: "fast encoding",
    cmd_queue: "Add a project to the queue…", fb_hint_queue: "Choose a project's folder (◉). It is built in its own authoring mode into its own output folder, as an image or a folder as chosen in Build.",
    busy_queue: "Building the projects in the queue", ended_queue_ok: "A build in the queue is done", ended_queue_fail: "A build in the queue failed",
    err_queue_no_project: "There is no project in {folder}.", err_queue_burn: "A burn cannot wait in the queue. Build an image, then burn it.", err_queue_full: "The queue holds at most {n} builds.",
    err_queue_gone: "That build is no longer in the queue.", err_queue_not_waiting: "Only a waiting build can be moved.", err_queue_running: "The build that runs can be cancelled, not removed.", err_queue_not_running: "That build is not running.",
    err_project_exists: "There is already a project in this folder.", err_internal: "Something went wrong inside oncemore ({detail}).",
    err_forbidden: "Not allowed ({detail}).", err_bad_request: "The request was not understood ({detail}).",
    err_not_found: "Not found ({file}).", err_no_endpoint: "The app asked for something this version does not have.",
    err_nav_menu_unreached: "Menu \"{menu}\" cannot be reached: no button, “When it ends” or remote key leads to it.",
    err_nav_menu_stuck: "Menu \"{menu}\" has no button that leaves it and no time-out.",
    err_nav_menu_loops: "Menu \"{menu}\" loops forever, so its “When it ends” is never used.",
    err_nav_title_unreached: "Title \"{title}\" cannot be reached: no button, playlist or “When it ends” plays it.",
    err_nav_stops_after: "Playback stops after title \"{title}\" (choose a menu to return to).",
    err_nav_playlist_unreached: "Playlist \"{playlist}\" is not started by any button, “When it ends” or remote key.",
    err_schema_type: "This must be {want}, not {got}.", err_schema_enum: "This must be one of {list}.",
    err_schema_min: "This must be {n} or more.", err_schema_max: "This must be {n} or less.",
    err_schema_min_len: "This needs at least {n} characters.", err_schema_max_len: "This can have at most {n} characters.",
    err_schema_min_items: "This needs at least {n} items.", err_schema_max_items: "This can have at most {n} items.",
    err_schema_required: "\"{key}\" is missing.", err_schema_unknown: "oncemore does not know this setting.",
    err_schema_pattern: "{value} is not written the way this needs.", err_schema_nan: "This must be a number.",
    err_type_string: "text", err_type_integer: "a whole number", err_type_number: "a number", err_type_boolean: "on or off",
    err_type_array: "a list", err_type_object: "a group of settings", err_type_null: "empty",
    err_path_sep: " › ", err_at_title: "Title \"{x}\"", err_at_menu: "Menu \"{x}\"", err_at_playlist: "Playlist \"{x}\"", err_at_disc: "Disc",
    err_f_source: "video", err_f_chapters: "chapter {n}", err_f_buttons: "button \"{n}\"", err_f_audio_tracks: "audio track {n}",
    err_f_subtitles: "subtitle track {n}", err_f_clips: "clip {n}", err_f_angles: "angle {n}", err_f_audio: "sound",
    err_f_background: "background", err_f_background_video: "background video", err_f_video_bitrate: "video bitrate",
    err_f_texts: "text {n}", err_f_items: "item {n}", err_f_font: "font", err_f_fade_in: "fade-in", err_f_fade_out: "fade-out",
    err_f_loop_point: "loop point", err_f_default_button: "first selected button", err_f_end_action: "When it ends",
    err_f_action: "link", err_f_layer_break: "layer break", err_f_first_play: "first play",
    cm_menu_name: "Chapters ({t})", cm_back_to: "BACK button goes to", iso_builtin: "built in",
    cm_goto_on: "On: its settings…", cm_goto_off: "Off: its settings…", cm_goto_hint: "Go to this title's chapter menu settings, further down.", cm_open: "Open the menu",
    sim_inserting: "Inserting the disc: reading the project…", sim_drawing_menu: "Drawing the menu “{m}”…", sim_loading_picture: "Fetching the picture…", sim_busy_secs: "{s} s", simlog_fp: "First play → {a}", simlog_timeout: "Menu “{m}” timed out", simlog_resume: "Resume → {x}", simlog_script: "Script {s}", simlog_override: "When it ends (override) → {a}", sim_pressing: "Pressing the key…",
    simlog_not_allowed: "The {k} key is not allowed here", simlog_no_button: "No button {n} here", simlog_at: "At {s} s, chapter {n}", simlog_chapter: "Chapter {n}", simlog_button: "Button {b} → {a}",
    menu_key_edge: "Menu key", edge_chapter: "chapter {n}", edge_chapters: "chapters {a}–{b}", edge_after: "after {n} plays", edge_override: "When it ends (from {m} › {b})",
    no_titles_media: "No titles yet. Select a video in this list and press “{add}” in {props}.",
    cmd_assistant: "Assistant", as_name: "Assistant", as_more: "More", as_less: "Close", as_off: "Put the assistant away (Help > Assistant brings it back)",
    as_ready: "Nothing to repair. More shows what a viewer meets, and answers questions.", as_more_problems: "{n} more", as_see: "Show it",
    as_story: "What a viewer meets", as_tasks: "Often done here", as_ask: "Questions", as_flow: "See it as a chart",
    as_how_in: "The disc goes in", as_how_end: "When it ends", as_how_press: "Pressing “{b}”", as_how_pick: "Choosing a chapter", as_colon: ":",
    og_pages: "Pages of this menu",
    og_menus: "Menus",
    og_auto: "Chapter menus the app makes",
    og_titles: "Titles",
    og_chapters: "Chapters",
    og_other: "Other",
    og_buttons: "A menu, with one of its buttons chosen",
    names_menu: "Menu of names",
    link_none: "Nowhere yet: pressing it stops the disc. Choose where it goes here.",
    as_new_button: "A button on the menu “{m}” has no link yet: pressing it stops the disc.",
    ch_pictures_gone: "The chapter's {n} picture buttons on the menus went with it. Edit > Undo brings them back.", bg_video_off: "The background video was taken off, so that the picture shows.",
    slot_offer: "The title “{t}” is waiting for its video. Put this video in it? (Cancel: a new title)", menu_end_unset: "Not chosen yet: the disc stops here.",
    as_fix_first: "Play it first", as_tip_first: "Plays “{t}” when the disc goes in, then goes on as now", as_did_first: "“{t}” plays when the disc goes in.",
    as_fix_after: "Play it after “{x}”", as_tip_after: "Plays “{t}” when “{x}” ends, then goes on as now", as_did_after: "“{t}” plays after “{m}”.", as_idle: "(left alone: {x})",
    as_fix_link: "Choose its link",
    as_tip_link: "Opens the menu and the list of links",
    auto_menu_hint: "The app makes this menu from the chapters of “{t}”, and makes it again when they change. Click a name on the picture to change it. To move or restyle each button on its own, convert it to ordinary menus.",
    cm_open_settings: "Open the chapter menu's settings",
    cm_stop_making: "Stop making this chapter menu…",
    cm_stop_ask: "Stop making the chapter menu of “{t}”? The chapters stay.",
    disc_settings_row: "Disc settings",
    dir_up: "Up",
    dir_down: "Down",
    dir_left: "Left",
    dir_right: "Right",
    menu_none_open: "Menu (none open)",
    choose_link: "Choose where it goes…",
    ctx_add_button: "Add a button",
    checking_wait: "Checking the project. This can take a while with long videos.",
    pic_all: "All thumbnails’ place…", pic_all_hint: "How long after each chapter's start its picture is taken, for every chapter without one of its own", del_chapter: "Delete chapter {n}", poster_lost: "The thumbnail of chapter {n} was in the chapter beside it now, so it is automatic again.", names_stale: "The menu of names does not match the chapters now.", names_remake: "Make it again from the chapters", names_remake_hint: "The names on it become the chapters as they are now. Its look and what you added to it stay.", names_remade: "The menu of names was made again from the chapters.",
    chapter_not_in_names: "The new chapter is not in the menu of names “{m}”: add a button for it there, or make the menu again.",
    copy_same_link: "The copy goes where the first button goes: change its link in Properties.",
    gd_after_end: "Choose what happens after a video ends",
    cm_edit_pic: "Thumbnail",
    pic_step_frame: "One frame",
    pic_step_second: "{n} s",
    pic_play_hint: "Play from here; press again to take the picture in view", pic_time_hint: "The picture's time in the title: type one, such as 1:23:45", pic_auto: "Automatic",
    sim_video: "Play the video",
    sim_from_menu: "Start at “{m}”", sim_idle: "Left alone, in {s} s: {a}", sim_quiet: "Its moving background and music are not played here. They are on the disc.",
    sim_no_sound: "The sound here is the video's own, not the audio track chosen for the disc.", sim_no_subs: "Subtitles are not shown here. They are on the disc.",
    sim_sound_only: "The sound is not played here. The preview goes on when it would end.", sim_held: "This picture is held until ▶ or ⏭, as on the disc.", sim_muted: "Playing without sound: press ▶ for sound.", sim_still: "A still of where the chapter starts: black when it starts in the dark. ▶ plays the video.",
    ch_offer_name: "Name chapter {n} and choose its thumbnail…",
    ch_show_time: "Show it in the title", ch_poster_auto: "Back to the automatic thumbnail", ch_first_stays: "The first chapter is where the title starts, so it stays.",
    cm_edit_word: "Edit the words",
    cm_page_prev: "Previous page",
    cm_page_next: "Next page",
    as_lost_chapters: "No way to the chapter menu “{m}”: nothing on the disc opens it.", as_lost_menu: "No way to the menu “{m}”: nothing on the disc opens it.",
    as_two_lists: "“{t}” has two menus for choosing a chapter: “{a}” (names) and “{b}” (pictures). One is enough.",
    as_fix_button: "Add a button to “{m}”", as_fix_menu_key: "Open it with the Menu key", as_fix_pictures: "Keep only the pictures", as_fix_names: "Keep only the names", as_fix_drop: "Do without it",
    as_tip_button: "Puts a button on “{m}” that opens it; drag it where you like.", as_tip_menu_key: "The remote's Menu key opens it while “{t}” plays.",
    as_tip_pictures: "Deletes the menu “{n}” and its pages; what led there opens the menu with pictures. The chapters and their names stay.",
    as_tip_names: "Takes the menu with pictures off; what led there opens “{n}”. The chapters and their names stay.", as_tip_drop: "Takes this menu off the disc. The chapters stay.",
    as_and_more: "{l} … ({n} in all)", as_dark: "The menu's picture is black for these chapters of “{t}”: {l}", as_fix_brighten: "Choose bright pictures", as_tip_brighten: "Takes the first bright picture in each of these chapters. You can change each one later.",
    as_did_brighten: "Bright pictures chosen: {n}.", as_no_bright: "No bright picture was found near the start of these chapters.", as_busy: "Looking through the video…",
    as_stale: "“{m}” does not show these chapters as they are now: {l}. A name or a thumbnail was changed after the menu was made.", as_stale_pic: "“{m}” shows other pictures than the thumbnails you chose for these chapters: {l}",
    as_fix_refresh: "Show them as they are now", as_tip_refresh: "Puts the chapters' names and thumbnails on these buttons. Their places and look stay.", as_did_refresh: "Buttons put right: {n}.",
    as_fix_leave: "Leave it", as_tip_leave: "Not said again until it changes",
    pic_bright: "Next bright picture", pic_bright_hint: "Goes on to the next picture in this chapter that is not dark", pic_bright_none: "No bright picture after this",
    as_btn_chapters: "CHAPTERS", as_did_button: "A button was added to “{m}”. Drag it to where you want it.", as_did_key: "The Menu key now opens the chapter menu while “{t}” plays.",
    as_did_pictures: "“{m}” is gone; the menu with pictures takes its place.", as_did_names: "The menu with pictures is gone; “{m}” takes its place.", as_did_drop: "“{m}” is off the disc.",
    flow_n_pages: "{n} pages", flow_pages: "Show each page of a menu", flow_n_links: "{n} links",
    next_title: "Next: make a title from your video.", next_chapters: "Next: chapters for “{t}”, so a viewer can go straight to each part.", next_skip: "No chapters",
    next_check: "Next: check the project before you build.", next_build: "Checked. Next: build the disc.", next_hide: "Hide this tip",
    drive_looking: "Looking for drives…", drive_first: "The first drive", drive_none: "No drive found (the first one)", drive_other: "Other (type its device)…", drive_rescan: "Look for drives again", drive_device: "Device",
    // (refusals said where they happen, and what a change takes with it; §330–§335)
    id_empty: "An ID cannot be empty.", id_chars: "An ID can have only the letters A–Z, the digits, - and _, up to 100 of them (for example {x}).", id_used: "The ID {x} is already used.",
    cm_page_format_bad: "Only {p} and {pages} can stand in braces. Kept as it was.", label_empty: "The disc's label cannot be empty. Kept as it was.",
    confirm_del_cue: "Delete subtitle {n} ({x})?\n\nThe file is written at once; Undo does not bring it back.",
    fx_stop: "These will stop instead: {where}.", fx_playlists_gone: "These playlists are left empty and are removed: {where}.", fx_end_of: "the end of {x}", fx_title_button: "button “{button}” over title “{title}”", fx_script: "script “{id}”",
    fx_from_start: "These play one of its chapters and will play the title from its start: {where}.",
    fx_transitions: "transitions", fx_seconds: "each picture's seconds", fx_pan_zoom: "pan and zoom",
    confirm_manual: "Advancing by hand holds each picture until Next or Play, so the slideshow loses its {what}. Go on? (Edit > Undo brings them back.)",
    np_empty_hint: "A project with nothing in it yet. To start from the template chosen above, press Create from template.",
    undone: "Undone: {what}", redone: "Redone: {what}", chg_titles: "title “{n}”", chg_menus: "menu “{n}”", chg_playlists: "playlist “{n}”", chg_disc: "the disc's settings", chg_order: "the order", chg_more: " and {n} more",
    why_last_button: "A menu keeps at least one button, so its last button is not deleted.", deleted_undo: "Deleted. Edit > Undo brings it back.",
    page_deleted_undo: "Deleted page {p} and the {n} object(s) on it. Edit > Undo brings them back.",
    why_chapter_near: "Not added: there is a chapter point within half a second of the playhead.", name_empty: "Type a name first.",
    why_delete_key: "The Delete key does not delete a title, menu or playlist. Use Edit > Delete, the trash button or the right-click menu.",
    still_off_hint: "Not used while the menu holds its picture.",
    job_lost: "The app's server is not answering. The job may still be running; this keeps asking, and opening the page again picks the job up again.",
    cmd_remove_unused: "Remove unused files…", remove_media_confirm_n: "Remove these {n} files from the project?\n\n{x}\n\nThey are moved to the \"removed\" folder in the project folder; you can put them back from there.",
    remove_media_kept: "These are used in the project and stay: {x}", remove_media_all_used: "The {n} files chosen are all used in the project, so none is removed. Point their uses at other files first with File > Replace asset….",
    remove_unused_none: "Every file in the list is used in the project.",
  },
  ja: {
    check: "チェック", build: "ビルド", drop_here: "ファイルをドロップしてプロジェクトに追加",
    disc: "ディスク", titles: "タイトル", menus: "メニュー", media: "素材", generated: "自動生成",
    add: "＋追加", add_files: "ここにファイルをドロップ、またはクリックして追加",
    saved: "保存済み", saving: "保存中…", unsaved: "未保存", save_error: "保存に失敗",
    save_failed: "プロジェクトを保存できませんでした（{why}）。保存できるまで、変更はこのウインドウの中にしかありません。",
    err_project_gone: "プロジェクトのフォルダーが元の場所（{dir}）にありません。移動したか、名前を変えたか、ディスクがつながっていません。編集した内容はこのウインドウに残っています。",
    project_gone_open: "今ある場所から開く…", project_gone_leave: "移動した同じプロジェクトを開くと、ここでの編集を引き継ぎます。別のプロジェクトを開くと、編集は失われます。続けますか？", edits_carried: "開く前の編集を、プロジェクトに入れ直しました。",
    warn_very_low: "映像の平均ビットレートが {rate} Mbit/s しかなく、映像がブロック状に崩れて見えます。DVD-9（2 層）にするか、2 枚に分けてください。",
    past_end_n: "「{t}」のチャプター {n} 個が、映像の終わり（{end} 秒）より後ろにあります。", past_end_open: "タイトルを開く", past_end_delete: "まとめて削除（{n} 個）",
    no_burner_ask: "ディスクドライブが見つからないため、ここではディスクに書き込めません。代わりにディスクイメージ（ISO）を作りますか？ あとで「ファイル」›「イメージをディスクに書き込む」で書き込めます。",
    result_older: "このビルドのあとに、プロジェクトを変更しています。", ra_choose: "ファイルを選ぶ…", ra_pick: "使うファイルを選んでください",
    same_name_ask: "「{name}」はすでにプロジェクトにあり、使われています。\n\nOK：古いファイルを使っている所を、すべて新しいファイルに替えます。\nキャンセル：両方を残します（新しいほうは「{now}」）。",
    files_read_again: "アプリの外で変更されたため、読み直しました：{names}",
    save_conflict: "このウインドウが読み込んだあとに、プロジェクトがほかの場所（別のウインドウ、コマンドライン、エージェント）で変更されました。ここからは何も保存していません。",
    save_other_project: "別のウインドウでほかのプロジェクトが開かれたため、このウインドウからは保存できません。変更は保存されていません。",
    save_retry: "もう一度保存", save_reload: "読み込み直す", save_mine: "このウインドウの内容で保存",
    save_mine_confirm: "ディスク上のプロジェクトを、このウインドウの内容で置き換えますか？ ディスク上の内容はバックアップに残ります（ファイル > 保存済みの版に戻す）。",
    save_failed_stop: "プロジェクトを保存できなかったため、開始していません。", save_failed_leave: "このままほかのプロジェクトを開きますか？ 保存されていない変更は失われます。",
    err_save_conflict: "このウインドウが読み込んだあとに、プロジェクトがほかの場所で変更されました。", err_save_other_project: "このウインドウのプロジェクトはいま開かれているものと違います。",
    err_io_error: "ディスクの読み書きができませんでした（{detail}）。",
    issues: "問題 {n} 件", no_issues: "問題なし", n_warnings: "警告 {n} 件", tools_missing: "不足ツール：{t}", issues_show: "問題 {n} 件を表示", issues_replace: "{file} を置き換え…",
    new_project: "新規プロジェクト", new_hint: "{dir} にはまだプロジェクトがありません。",
    label: "ディスクラベル", standard: "テレビ方式", aspect: "アスペクト比", target: "ディスク容量",
    first_play: "ディスク挿入時", video_bitrate: "映像ビットレート",
    auto: "自動", empty_project: "空のプロジェクトを作成", sample_project: "サンプル付きで作成",
    testdisc_project: "実機テスト用ディスク", testdisc_hint: "DVD・Blu-ray プレーヤーで試すためのディスク。機能をひととおり使い、各タイトルに見えるもの・聞こえるものを表示します。チェックリスト（プロジェクトのフォルダーの TEST-CHECKLIST.md）付き",
    testdisc_done: "実機テスト用ディスクを作りました。イメージを書き出して（ビルドメニュー）ディスクに書き込み、プレーヤーで再生して、プロジェクトのフォルダーにある TEST-CHECKLIST.md の順に確かめてください：{path}",
    title_props: "タイトル", name: "名前", id: "ID", source: "動画ファイル", audio: "音声",
    codec: "形式", bitrate: "ビットレート", language: "言語", end_action: "再生終了後",
    title_key: "タイトル／トップメニューキーで開く", menu_key: "メニューキーで開く", menu_key_hint: "Blu-ray では、ここで選んだメニューがこのタイトルのポップアップメニューになり、ポップアップキーで映像の上にボタンが表示されます。", first_menu: "最初のメニュー",
    playback: "再生", loop: "再生回数", loop_forever: "ずっと繰り返す", loop_n: "{n} 回再生して…",
    loop_point: "繰り返しの開始位置（秒）", buttons_at_loop: "ボタンを繰り返しの開始位置から表示（イントロは最後まで再生）", fade_in: "黒からのフェードイン（秒）", menu_end: "再生終了後", default_button: "最初に選ばれるボタン",
    remember_button: "戻ってきたら前に使ったボタンを選ぶ",
    menu_still: "絵を止めて見せる", menu_still_hint: "ループさせずにメニューを 1 回再生し、そのあとは見る人が操作するまで最後の絵を止めて、ボタンを使えるようにします。動画や音楽のあるメニューは最後まで流れてから止まります。ループ回数を決めたときは、1 回ごとにメニューの長さだけ止めます。ループポイントやフェードアウトとは一緒に使えません。",
    return_to: "戻るキーで行くメニュー", return_to_hint: "DVD：このメニューでリモコンの「戻る」キーを押したときに開くメニュー。",
    popup_shows: "ポップアップメニューに出すもの", popup_buttons: "ボタンだけ", popup_all: "背景以外のすべて", popup_shows_hint: "Blu-ray：タイトルのポップアップメニューで映像の上に出すもの。「背景以外のすべて」にすると、ボタンの外にある文字・画像・図形も出ます。",
    err_still_moving: "絵を止めて見せるメニューは 1 回だけ再生するので、ループポイントとフェードアウトは使えません（フェードアウトすると黒い画面で止まります）。このメニューには {what} があります。",
    err_still_too_long: "時間で先へ進む静止メニューは、1 回に 254 秒まで止められます（{seconds} 秒）。代わりに再生回数を増やしてください。",
    warn_wide_menu_buttons: "メニュー「{menu}」のボタンは {n} 個で、レターボックス表示用のハイライトを書ける 16:9 の DVD メニューの {max} 個を超えています。4:3 のテレビでは、このメニューのハイライトがボタンからずれて表示されます。1 ページのボタンを {max} 個以下にすると直ります。", auto_activate: "選んだだけで実行（決定キー不要）",
    chapter_menu: "チャプターメニュー", chapter_menu_on: "サムネイル付きチャプターメニューを自動生成",
    subtitles: "字幕", audio_tracks: "音声トラック", audio_default: "最初はこの音声", audio_default_hint: "ディスクをこの音声トラックで始めます（ディスク挿入時の再生で 1 回だけ。後で視聴者が選んだものはそのまま）", theme: "テーマ", theme_hint: "すべてのメニュー（チャプターメニューも）とタイトルのボタンが、自分で指定しないときに使う値です。空欄は既定のまま。", theme_font_size: "文字サイズ", theme_duration: "メニューの長さ（秒）", theme_duration_hint: "音楽も動画もない静止メニューで、メニュー自身の「メニューの長さ」が空欄のときに使います（1 秒以上。DVD のメニューは 1800 秒まで）。空欄は 5 秒。",
    theme_colour_bad: "色は #RRGGBB（不透明度も付けるなら #RRGGBBAA）で入力するか、左の色から選んでください。この値は保存していません。", thumb_offset: "サムネイルの位置（秒）", thumb_offset_hint: "チャプターの始まりから何秒後の絵をサムネイルにするか（0 秒以上。チャプターの半分より後にはしません）。空欄は 1 秒。", subtitles_off: "最初は字幕オフ", subtitles_off_hint: "プレーヤーの言語設定に任せず、字幕オフで始めます（「最初から表示」の字幕トラックがあればそちらが優先）", default_on: "最初から表示", sub_forced: "強制字幕",
    sub_forced_hint: "強制字幕：このトラックが選ばれていれば、字幕オフでも表示します（看板や別の言語のせりふ）。「最初から表示」のトラックが無いときは、このトラックを選び字幕オフの状態でディスクを始めます。",
    add_chapter: "ここにチャプター", chapters: "チャプター", delete: "削除",
    add_shape: "＋長方形", add_picture: "＋画像", picture: "画像", pictures: "画像",
    place_on_menu: "メニューに配置", picture_hint: "ボタンではない画像（ロゴ・写真）。PNG は透明部分がそのまま残ります。",
    pick_picture: "プロジェクトのファイルから画像を選んでください（先にファイル › 読み込み › ファイルを読み込む…）。", keep_ratio: "縦横比を保つ", snap: "スナップ", align: "整列", n_selected: "{n} 個選択中", multi_style_hint: "選択中の文字とテキストボタン {n} 個をまとめて変更します。", multi_mixed: "（混在）",
    align_left: "左揃え", align_hcenter: "左右中央揃え", align_right: "右揃え",
    align_top: "上揃え", align_vcenter: "上下中央揃え", align_bottom: "下揃え",
    distribute_h: "左右に等間隔", distribute_v: "上下に等間隔",
    stage_keys: "Shift+クリックか範囲ドラッグで複数選択・矢印キーで移動・Shift+ドラッグで直線移動・Alt(⌥)+ドラッグで複製・⌘+ドラッグでスナップなし・⌘D 複製・⌘C/⌘V",
    multi_hint: "ドラッグでまとめて移動、またはメニュー上の整列ボタンを使えます。",
    shape: "長方形", height: "高さ", fill: "塗り", opacity: "不透明度",
    box_width: "ボックスの幅", box_height: "列の長さ", box_none: "なし", vertical_text: "縦書き", underline: "下線", strikethrough: "取り消し線",
    box_hint: "ボックスの幅（縦書きでは列の長さ）を入れると、その中に収まるように改行します。句読点・閉じ括弧・小書きの仮名は行頭に来ないようにします。",
    paragraph: "段落", para_align: "行揃え", para_left: "左揃え", para_center: "中央揃え", para_right: "右揃え", line_spacing: "行間", paragraph_hint: "テキストの各行がメニューの 1 行になります（Return で改行）。X は段落の左端です。",
    text_style: "文字のスタイル", font: "フォント", disc_font: "ディスクのフォント", disc_font_hint: "メニューのテキストとボタン（個別のフォントが無いもの）と文字の字幕（字幕のフォントを指定していないとき）のフォント。自動なら全文字を描けるフォントを選びます。", outline: "縁取り", shadow: "影",
    font_hint: ".ttf / .otf ファイルをプロジェクトに読み込む（ウィンドウにドロップ）と、ここで選べます。",
    bold: "太字", italic: "斜体", letter_spacing: "文字間隔", size_hint: "2〜576。12 より小さいとテレビでは読みにくくなります。プレビューで確かめてください。", thumb_size_hint: "高さがおよそ 40 ピクセルより小さい絵は、テレビでは見分けにくくなります。", style_hint: "境界線は 1〜150 px、影は 0〜720 px、文字間隔は -720〜720 px。", range_value: "数値", range_note: "{what}：{v} は {lo}〜{hi} の範囲外なので、{n} にしました。", range_note_min: "{what}：{v} は {lo} より小さいので、{n} にしました。", kerning: "カーニング",
    faces_hint: "太字・斜体には、同じフォントファミリーの太字・斜体のフォントを使います（フォントと同じ場所に置くか、インストールしてください）。文字間隔やカーニングを外したときは、1 文字ずつ描きます。",
    no_face: "このフォントファミリーにはこの書体がありません",
    highlight_image: "ハイライト画像", highlight_image_hint: "任意：不透明な部分が選択中に光る画像。",
    new_menu: "新しいメニュー", blank_menu: "白紙", template_hint: "レイアウトから始められます。あとから全部編集できます。",
    motion_bg: "動く背景", animated_thumbs: "サムネイルでチャプターを再生",
    set_audio: "音声を切替", set_subtitle: "字幕を切替", no_change: "変更しない",
    last_menu: "直前のメニューに戻る",
    override: "再生終了後（上書き）", override_none: "タイトル自身の「再生終了後」",
    override_hint: "このボタンで再生したタイトルが終わったときの行き先。タイトル自身の「再生終了後」の代わりに使われます（このボタンから再生したときだけ）。",
    transition: "リンクトランジション", transition_hint: "ボタンを押したとき、リンク先の前に再生する短い動画。たとえばこのメニューが次のメニューへ溶けていく映像。",
    transition_effect: "自動で作るトランジション", transition_effect_hint: "動画を用意しなくても、oncemore がこの効果で作ります。このメニューから次のメニューへ切り替わる映像です（タイトルへ行くときは黒へ）。長さは 0.2 秒以上です（DVD ではメニューと同じく 1800 秒まで）。",
    thumb_section: "サムネイル", thumb_on: "リンク先のタイトル／チャプターの絵を表示",
    thumb_time: "フレーム位置（秒）", thumb_anim: "再生する（モーションメニュー）",
    thumb_mask: "形", mask_rect: "長方形", mask_rounded: "角丸", mask_ellipse: "楕円", mask_picture: "画像…",
    thumb_mask_image: "形の画像", thumb_mask_hint: "画像の不透明な部分にだけサムネイルを表示します（額縁の形、ハートなど）。サムネイルの長方形に合わせて伸ばします。静止したサムネイルのみ。",
    sub_style: "字幕の見た目（全トラック）", sub_margin: "下の余白", outline_w: "縁取りの太さ",
    sub_font: "字幕のフォント", sub_font_hint: "自動ならディスクのフォントを使います。別のフォントにするときは、字幕の全文字を描けるものを選んでください。",
    sub_pitch: "行送り", sub_pitch_hint: "行から次の行までの間隔を文字サイズの何倍かで指定します（0.01 以上、空欄は 1.25）。1 より小さいと行が重なります。", sub_size_hint: "2〜576 ピクセル。20 くらいより小さいとテレビでは読みにくくなります。画面に収まらない字幕は小さくして描きます。", sub_margin_hint: "0 から画面の高さより 1 小さい値まで（NTSC は 479、PAL は 575）。それを超えると行が画面の外に出ます。", sub_outline_hint: "0〜576 ピクセル。文字サイズの 3 分の 1 くらいより太いと、文字が縁取りで埋まります。", sub_align_hint: "左揃え・右揃えでは、画面の端から「下の余白」と同じ距離をあけます。",
    cm_heading: "見出し", cm_label_format: "ラベル（{n} = 番号）", cm_back_label: "BACK ボタン",
    cm_per_page: "1 ページの個数", cm_label_size: "ラベルの文字サイズ", cm_label_size_hint: "2 以上。12 より小さいと、テレビ（720 × 480 のメニュー）では読みにくくなります。プレビューで確かめてください。", cm_off_hint: "上のチェックボックスに印を付けるとチャプターメニューを作ります。ここの設定は、印を付けると使われます。", cm_labels: "サムネイルの下にラベルを付ける", cm_labels_hint: "印を外すとサムネイルだけになり、ラベルの分だけ大きくなります。ラベルの設定は使いません。選んでいるチャプターの示し方は下で選びます。",
    cm_selection: "選んでいるチャプターの示し方", cm_sel_auto: "枠線（自動）", cm_sel_picture: "サムネイルを枠線で囲む", cm_sel_even: "サムネイルとラベルを枠線で囲む（ラベルの枠はページ内で同じ高さ）", cm_sel_fit: "サムネイルとラベルを枠線で囲む（ラベルの枠は文字に合わせる）", cm_sel_letters: "ラベルの文字の色を変える（枠線なし）", cm_sel_line: "サムネイルの下に線を引く（枠線なし）", cm_sel_needs_labels: "{o}（ラベルが必要）",
    cm_sel_hint: "リモコンでチャプターを選ぶと、ハイライトの色で示します。自動ではサムネイルとラベルを枠線で囲み、ラベルが 2 行になるときはラベルの枠をページ内で同じ高さにします。サムネイルの下に線を引くと、枠線はどこにも描きません。", cm_sel_off_hint: "ラベルがないので、ラベルを囲む選択肢と、ラベルの色を変える選択肢は使えません。サムネイルを枠線で囲むか、サムネイルの下に線を引くかで示します。", cm_sel_line_hint: "サムネイルのすぐ下に、サムネイルと同じ幅の線をハイライトの色で引きます。サムネイルにもラベルにも枠線を描きません。DVD、Blu-ray、Web 版のどれでも同じです。", cm_sel_kept: "前に選んだラベルの枠線はラベルを付け直したときのために残してあります。",
    cm_nav_size: "BACK・PREV・NEXT の文字サイズ", cm_heading_size: "見出しの文字サイズ", cm_margin: "左右の余白", cm_thumb_offset_hint: "チャプターの始まりから何秒後の絵をサムネイルにするか（0 秒以上。チャプターの半分より後にはしません）。空欄はディスクの値（ディスクの「サムネイルの位置」）。", cm_duration: "メニューの長さ（秒）",
    cm_duration_hint: "メニューが繰り返すまでの長さ（1 秒以上。DVD のメニューは 1800 秒まで）。空欄は音楽や動画の長さ。どちらもなければディスクの「メニューの長さ」（ディスクのテーマ）、それも空欄なら 5 秒。", cm_heading_align: "見出しの位置", cm_label_align: "ラベルの位置", cm_page_format: "ページ番号", cm_to_disc: "すべてのタイトルに使う", cm_to_disc_hint: "この設定をディスクの設定にします。各タイトルのチャプターメニューで空欄の項目はこの値になります。", cm_to_disc_ask: "この設定を、すべてのタイトルのチャプターメニューの設定にしますか？ 設定はディスクに移り、このタイトルの見出しと「戻る」の行き先はこのタイトルのままです。", cm_to_disc_none: "このタイトルのチャプターメニューには、ディスクに移す独自の設定がありません。",
    cm_edit_numbers: "このあとの {n} 個の番号もずらす（{x}）",
    cm_edit_empty: "名前", tl_edit_name: "クリック：名前と改行を編集　ドラッグ：移動",
    cm_cut: "名前が長くて「...」で切れています：チャプター {n}。画像の中のチャプターをクリックして短くするか改行を入れてください。文字を小さくする方法もあります。", cm_cut_size: "ラベルの文字サイズ…",
    cm_edit_label: "サムネイルと名前を編集", cm_edit_tip: "画像の中のチャプターをクリックすると、サムネイルの場面・名前・改行の位置を変えられます。", cm_edit_hint: "2 行目にしたいところで Enter を押します。⌘Enter で決定、Esc でキャンセルです。",
    cm_convert: "通常のメニューに変換…", cm_convert_hint: "このチャプターメニューを、今の見た目のまま 1 ページ 1 メニューの通常のメニューとしてプロジェクトに書き込みます。ボタン・ラベル・テキストを 1 つずつ動かしたり変えたりできます。",
    cm_convert_ask: "「{t}」のチャプターメニューを {n} 個の通常のメニューに変換しますか？\n\n見た目は今のままで、要素ごとに編集できるようになりますが、チャプターに合わせて変わらなくなります。後でチャプターを足したり消したりしても反映されず、ここの設定も効かなくなります。取り消しで元に戻せます。",
    err_no_chapter_menu: "タイトル「{id}」にはチャプターメニューがありません。",
    err_convert_id_long: "タイトル「{id}」のチャプターメニューは変換できません。ページ {menu} が、ID が {max} 文字を超えるメニューになるためです。先にタイトルの ID を短くしてください。チャプターメニューへのリンクも新しい ID に変わります。",
    cm_disc_note: "空欄の項目はディスクのチャプターメニュー設定になります。", cm_page_format_hint: "ページが 2 つ以上あるとき、見出しの後ろに付けます。{p} がページ、{pages} がページ数です。空欄は空白 2 つの後に (1/2) の形。", highlight_width: "ハイライトの太さ（px）", highlight_width_hint: "ハイライトの枠と下線の太さ（1〜576。ボタンどうしが重なる太さはチェックで知らせます）。空欄は 3。", highlight_width_menu_hint: "このメニューのハイライトの枠と下線の太さ（1〜576。ボタンどうしが重なる太さはチェックで知らせます）。空欄はテーマの値、なければ 3。", fade_out: "終わりに黒へフェードアウト（秒）",
    thumb_disc_goto: "ディスクの設定へ…", thumb_disc_goto_hint: "ディスクの「サムネイルの位置」へ移ります。タイトルのこの欄が空欄なら、その値を使います。", nl_thumb_hint: "タイトルのチャプターメニューのサムネイルは、各チャプターの始まりから {s} 秒後の絵です。ディスクの「サムネイルの位置（秒）」で変えられます。", cm_fit_hint: "文字サイズは 2 以上、余白は 0 以上。サムネイルが小さくなりすぎるサイズや余白は、チェックで知らせます。", menu_fade_hint: "0 以上。フェードインはメニューの終わりの 0.5 秒前までに終わり、フェードアウトはループ開始点以降に始まります。そうならないときはビルドが伝えます。",
    adj_contrast_hint: "1 でそのまま（-1000〜1000）。0 より小さいとネガのような絵になり、3 くらいを超えると極端になります。", slide_secs_hint: "0.5 秒以上。切り替え効果はどの写真よりも短くしてください。", pz_amount_hint: "0.1〜900 %（ffmpeg のズームは 10 倍まで）。30 % くらいを超えると速いズームになります。", ss_td_hint: "0.1 秒以上。どの写真もこれより長くしてください。", loudness_lufs: "LUFS", copies_hint: "1 以上。", sc_gap_hint: "1 秒以上。", nl_length_hint: "1 秒以上。", nl_heading_size_hint: "2〜48（最初の行より上に収まります）。",
    cm_prev_label: "PREV ボタン", cm_next_label: "NEXT ボタン",
    scan: "走査方式", scan_auto: "自動", scan_progressive: "プログレッシブ",
    scan_interlaced: "インターレース（フィールドを保持）", scan_pulldown: "フィルム・3:2 プルダウン（23.976）",
    scan_ivtc: "テレシネ済みフィルム（29.97i → 23.976 + プルダウン）",
    scan_hint: "自動：DVD では、インターレースと 60p の映像はフィールドのまま、23.976 のフィルム素材はプルダウン指定で収録します。Blu-ray では、フィルムは 23.976 のまま。1080 のディスクでは、インターレースと 60p の映像はフィールドのまま 1080i（25／29.97）に、それ以外はフレームにします。720 のディスクでは、フィールドをそれぞれ 1 コマにします（50／59.94）。",
    no_transcode: "トランスコードしない（素材がすでにディスク用の動画）", no_transcode_hint: "ディスクと同じフレームサイズ・フレームレートの MPEG-2 をそのまま収録します（Blu-ray では、すでに Blu-ray 用になっている H.264）。音声は下の設定で作り直します。条件を満たさないファイルはビルド時に理由を表示します。", status_no_transcode: "変換しない",
    auto_shared: "自動（ディスク全体で配分）", passthrough: "AC-3 をそのままコピー",
    passthrough_hint: "AC-3（48kHz）素材向け：再エンコードしません。チャンネル数は素材と同じにしてください。",
    ep_open: "エンコードプリセット…", ep_open_hint: "このタイトルのエンコード設定に名前を付けて保存し、どのプロジェクトのタイトルにも適用したり、ファイルに書き出し・読み込みしたりできます",
    ep_title: "エンコードプリセット", ep_hint: "プリセットには、タイトルの映像ビットレート・スキャン・画面への合わせ方・HDR の変換と、音声の設定（コーデック・ビットレート・チャンネル・LPCM のビット数・ラウドネス）が入ります。適用するとタイトルのこれらの設定が置き換わります。素材・言語・ずれの補正・音量の増減はそのままです。",
    ep_none: "まだプリセットはありません。下でこのタイトルの設定を保存するか、プリセットのファイルを読み込んでください。", ep_apply: "適用", ep_apply_all: "すべてのタイトルに適用", ep_export: "書き出し",
    ep_delete: "削除", ep_delete_ask: "プリセット「{name}」を削除しますか？", ep_save_as: "このタイトルの設定を保存", ep_save: "保存", ep_import: "読み込み…",
    ep_close: "閉じる", ep_default_name: "マイエンコード設定", ep_defaults: "既定の設定", ep_applied: "{n} 個のタイトルに適用しました。",
    ss_pick_title: "スライドショーの写真", ss_pick_hint: "表示したい順に写真をクリックしてください。もう一度クリックすると外せます。順番は後からでも変えられます。",
    ss_pick_all: "すべて（名前順）", ss_pick_none: "選択を解除", ss_pick_make: "スライドショーを作成（{n} 枚）",
    wd_speed: "書き込み速度 {x}×", wd_average: "平均 {r}/s", wd_buffer: "バッファ {p} %", wd_drive_buffer: "ドライブのバッファ {p} %", wd_written: "{b} 中 {a}",
    dts_copy: "DTS（コピー）", dts_hint: "DTS は素材からそのままコピーします。Blu-ray では DTS-HD を丸ごと（48／96／192kHz）、DVD では 48kHz の DTS コア部分を収録します。チャンネル：ステレオの素材はステレオ、5.1ch 以上の素材は 5.1ch。",
    layer_break: "レイヤーブレーク", layer_break_hint: "2 層ディスクが 2 層目へ移る位置です。ディスクの中ほどより後のチャプターの先頭に置きます。内蔵の ISO 作成が ECC ブロック境界に合わせ、Linux での書き込みではドライブへ渡します（Mac では hdiutil が位置を自分で決めます）。", layer_break_at: "{t}、チャプター {n}",
    rom_files: "パソコン向けのファイル", rom_hint: "パソコン向けに VIDEO_TS（Blu-ray では BDMV）と並べて入れるファイル／フォルダー（1 行に 1 つ、プロジェクトからの相対パス）。",
    no_cache: "すべてエンコードし直す（キャッシュを使わない）", fast_cache_hint: "高速エンコードは試しに作るディスク向けです。エンコード済みのタイトルやメニューがおかしいときは、すべてエンコードし直してください。どちらも今回の起動中だけの設定で、oncemore を起動し直すとオフに戻ります。",
    sub_bottom: "下", sub_top: "上", sub_color: "色を指定",
    add_slideshow: "＋スライドショー", slideshow: "スライドショー", slideshow_hint: "写真から作るタイトル",
    slideshow_need_images: "先に写真をプロジェクトに読み込んでください（ウィンドウにドロップ）。",
    slideshow_preview_hint: "「書き出して再生」でディスクと同じ見え方を確認できます。",
    render_play: "スライドショーを書き出して再生", rendering: "書き出し中…", ss_add_picture: "＋写真を追加…", seconds: "表示秒数",
    ss_transition: "切り替え", crossfade: "クロスフェード", cut: "カット", transition_duration: "切り替えの長さ（秒）",
    tr_dissolve: "ディゾルブ", tr_fadeblack: "黒を経由", tr_fadewhite: "白を経由", tr_wipeleft: "ワイプ（左へ）", tr_wiperight: "ワイプ（右へ）", tr_wipeup: "ワイプ（上へ）", tr_wipedown: "ワイプ（下へ）",
    tr_slideleft: "スライド（左へ）", tr_slideright: "スライド（右へ）", tr_slideup: "スライド（上へ）", tr_slidedown: "スライド（下へ）", tr_circleopen: "円形（開く）", tr_circleclose: "円形（閉じる）", tr_radial: "放射状", tr_pixelize: "ピクセル化", tr_random: "ランダム", tr_own: "スライドショーの設定に従う", tr_next: "次の写真への切り替え",
    pan_zoom: "ゆっくりズーム（パン＆ズーム）", pz_amount: "ズーム量", pz_alternate: "寄る・引くを交互", pz_in: "寄る", pz_out: "引く", pz_own: "ズーム：スライドショーに従う", pz_on: "ズーム：あり", pz_in_pic: "ズーム：寄る", pz_out_pic: "ズーム：引く", pz_off: "ズーム：なし", slide_secs_all_hint: "この秒数をすべての写真に適用", audio_fade: "フェードアウト", audio_fade_hint: "最後に音楽を何秒でフェードアウトするか（0 はなし、空欄は 2 秒）。スライドショーの長さの 4 分の 1 までで、それより長いときは 4 分の 1 にします。",
    slideshow_chapters: "写真ごとにチャプターになります。",
    routing: "ルーティング", routing_hint: "各ボタンからリモコンの矢印キーで移る先を表示（実線：指定、破線：自動）",
    link_hint: "プロジェクトパネルのタイトル・メニュー・プレイリストをボタンにドラッグするとリンク、メニューの空いた所にドラッグするとそのボタンを追加します。",
    cmd_transcode_title: "このタイトルを今すぐトランスコード", cmd_transcode_all: "すべてのタイトルを今すぐトランスコード",
    transcoding: "トランスコード中", transcoded: "変換済み（ビルド時に再利用）", not_transcoded: "まだ変換していません（ビルド時に変換します）",
    m_object: "オブジェクト", m_menu: "メニュー", m_timeline: "タイムライン", m_view: "表示", m_window: "ウィンドウ",
    cmd_preview: "ディスクを試す（プロジェクトプレビュー）", cmd_set_link: "リンクを設定…", cmd_routing: "ボタンのルーティングを表示", cmd_safe_area: "セーフエリアを表示",
    cmd_tool_select: "選択ツール", cmd_tool_text: "テキストツール", cmd_tool_zoom: "ズームツール", cmd_zoom_in: "ズームイン", cmd_zoom_out: "ズームアウト",
    cmd_align_left: "左端揃え", cmd_align_hcenter: "左右中央揃え", cmd_align_right: "右端揃え",
    cmd_align_top: "上端揃え", cmd_align_vcenter: "上下中央揃え", cmd_align_bottom: "下端揃え",
    cmd_distribute_h: "左右に等間隔", cmd_distribute_v: "上下に等間隔", cmd_bring_front: "最前面へ", cmd_send_back: "最背面へ",
    cmd_convert: "テキスト ⇄ ボタンに変換", cmd_new_timeline: "動画から新規タイトル…", cmd_prev_chapter: "前のチャプター", cmd_next_chapter: "次のチャプター",
    new_timeline_hint: "タイトルで再生する動画を選んでください。", tools: "ツール", tool_select: "選択", tool_text: "テキスト：置きたい場所をクリック", tool_zoom: "ズーム：クリックで拡大、Alt+クリックで縮小",
    zoom_fit: "全体表示", menu_px: "DVD ピクセル", menu_px_bd: "ピクセル（Blu-ray では HD に拡大）", zoom_hint: "表示倍率（+ / −）", safe_hint: "アクションセーフ／タイトルセーフ：テレビでは端が切れることがあります",
    subpictures: "ハイライト：", subpictures_hint: "全ボタンを通常・選択中・決定時の見え方で表示（ディスクと同じ画）",
    sp_normal: "通常", sp_selected: "選択中", sp_activated: "決定時", overlap_hint: "このボタンの範囲が他のボタンと重なっています：リモコンでどちらかに移れないことがあります",
    whip_hint: "タイトル・メニュー・プレイリスト（プロジェクトパネルかフローチャート）までドラッグしてリンク", flow_link_hint: "項目から別の項目へドラッグしてリンク：ディスク挿入時の再生、「再生終了後」、メニューのボタン。", flow_move_hint: "{k} を押しながら箱をドラッグすると動かせます。置いた場所はプロジェクトに保存されます。", flow_reset: "配置を自動に戻す",
    pick_button: "どのボタンからリンクしますか？", unused: "未使用",
    type_clips: "タイムライン（クリップ）", type_timeline: "タイムライン", type_chapter_menu: "チャプターメニュー", n_buttons: "ボタン {n}", n_items: "{n} 項目", kind_video: "動画", kind_audio: "音声", kind_image: "静止画", kind_subtitle: "字幕", kind_design: "Photoshop デザイン", kind_font: "フォント", col_name: "名前", col_type: "種類", col_duration: "長さ", col_buttons: "ボタン", col_first: "ディスク挿入時", fp_mark: "ディスク挿入時に再生", col_chapters: "チャプター", col_transcode: "変換", buttons_of: "{m} のボタン", chapters_of: "{t} のチャプター", status_transcoded: "変換済み", status_untranscoded: "ビルド時に変換", add_menu_short: "＋メニュー", add_playlist_short: "＋プレイリスト", panel_menu: "パネルメニュー", menu_viewer: "メニュービューア", layers_hint: "メニューを開くとレイヤーが表示されます。", timelines: "タイムライン", preferences: "環境設定", cmd_preferences: "環境設定…", appearance: "アピアランス", brightness: "明るさ", brightness_hint: "インターフェイスのグレーを明るく／暗くします（メニューや映像の画は変わりません）。", darker: "暗く", lighter: "明るく", default: "初期設定", welcome: "ようこそ", new_project_basic: "基本", authoring_mode: "オーサリングモード",
    m_file: "ファイル", m_edit: "編集", m_disc: "ディスク", m_help: "ヘルプ",
    cmd_import_files: "ファイルを読み込む…", cmd_import_psd: "Photoshop デザインを読み込む…", cmd_check: "プロジェクトをチェック",
    cmd_build: "ディスクをビルド…", cmd_reveal: "プロジェクトのフォルダーを表示", cmd_undo: "取り消す", cmd_redo: "やり直す",
    cmd_duplicate: "複製", cmd_delete: "削除", cmd_new_slideshow: "新規スライドショー", cmd_new_menu: "新規メニュー…",
    cmd_new_playlist: "新規プレイリスト", cmd_add_chapter: "再生位置にチャプターを追加", cmd_play: "再生／一時停止",
    cmd_ws_author: "ワークスペース：初期設定", cmd_ws_flow: "ワークスペース：フローチャート", cmd_ws_sim: "ワークスペース：プロジェクトプレビュー", cmd_ws_build: "ワークスペース：ビルド",
    cmd_theme: "ライト／ダーク", cmd_language: "English", cmd_shortcuts: "キーボードショートカット", cmd_about: "oncemore について",
    open: "開く", set_first_play: "ディスク挿入時に再生", copy_of: "{x} のコピー", reveal_file: "フォルダーで表示",
    copy: "コピー", paste: "ペースト", nudge: "選択した要素を移動（Shift で 10px）", copy_paste: "要素のコピー／ペースト",
    about_text: "オープンソースの DVD-Video／Blu-ray オーサリング（Web 版も）。メニュー・チャプター・プレイリスト・ディスクイメージを自分のコンピュータで作れます。コピーガードはありません。",
    trim: "開始と終了", trim_start: "開始", trim_end: "終了", set_start_here: "ここを開始に", set_end_here: "ここを終了に", trim_clear: "すべて使う",
    trim_hint: "開始から終了までの部分だけがディスクに入ります。チャプター・ボタン・字幕の時刻は元の動画の時刻のままで、その部分の外にあるものは使われません。",
    trim_clip_hint: "再生ヘッドの位置にあるクリップのイン点・アウト点を設定します。", trim_dropped: "{n} 個のチャプターが使う部分の外にあり、ディスクを作るときに使われません。",
    trim_order: "終了は開始より後ろにしてください。", trim_still: "静止画には開始と終了を設定できません。表示する長さは、クリップの一覧にある秒数で決めます。", trim_bad_time: "時刻は 00:01:30 や 90.5（秒）のように入力してください。",
    cmd_trim_start: "再生ヘッドの位置を開始に", cmd_trim_end: "再生ヘッドの位置を終了に", cmd_join_files: "ファイルをつないで 1 つのタイトルに", add_each_title: "それぞれをタイトルとして追加", join_hint: "選んだ順に（プロジェクトパネルで Cmd／Ctrl を押しながらクリック。つなぐときのダイアログの ▲ で前へ移せます）、ファイルを続けて 1 つのタイトルとして再生します。ファイルごとにチャプターになります。", join_up: "このファイルを前へ",
    join_same: "画面サイズとフレームレートはすべて同じです。", join_converted: "{file} は {size}・{fps} fps です。タイトルの {to_size}・{to_fps} fps に変換します。",
    join_silent: "{file} には音声がありません。その間は無音になります。", join_no_video: "{file} には映像がないため、つなげません。", n_files: "{n} 個のファイル",
    pasted_note: "別のプロジェクトから {n} 個をペーストしました。media/ にコピーしたファイル {f} 個、リンクした動画 {l} 個。",
    err_trim_not_with: "元の動画の開始から終了までを使うタイトルには {key} を設定できません。", err_paste_nothing: "クリップボードに oncemore でペーストできるものがありません。",
    err_paste_version: "クリップボードの内容は別のバージョンの oncemore でコピーされたものです。", err_paste_source_gone: "コピー元のプロジェクトが見つかりません。そのプロジェクトを開いてもう一度コピーしてください。",
    err_paste_no_menu: "ペースト先のメニューを先に開いてください。",
    clips: "クリップ", add_clip: "クリップを追加…", clip_in: "イン", clip_out: "アウト", clip_end: "最後",
    clips_hint: "クリップは順番に続けて 1 つのタイトルとして再生されます。チャプターを指定しなければ、クリップごとにチャプターになります。",
    clip_add_drops: "つないだクリップの音声は 1 トラックで、エンコードし直します。このタイトルの{what}はなくなります。クリップをつなぎますか？", clip_list_sep: "、",
    clip_drop_tracks: "音声トラック（{n} 本）", clip_drop_angles: "アングル（{n} 個）", clip_drop_copy: "AC-3 のそのままコピー", clip_drop_dts: "DTS 音声（AC-3 にします）",
    probe_failed: "{f} を読み込めませんでした。", probe_retry: "もう一度読み込む",
    joining: "クリップをつないでいます…", clip_whole: "ファイル全体", clips_n: "{n} クリップ", clip_source_hint: "クリップを追加すると、複数の動画や静止画を 1 つのタイトルにつなげられます。",
    clip_still: "静止画", clip_duration: "静止画の表示秒数", fit: "拡大・縮小", fit_fit: "全体を表示（周囲に帯）", fit_fill: "画面いっぱい（端を切り抜き）", fit_own: "スライドショーの設定に従う", fit_title_own: "タイトルの設定に従う",
    pic_fit: "形の違う映像", pic_fit_hint: "タイトルと形の違う映像（16:9 のディスクに入れる 4:3 の録画、スマートフォンの動画）の扱いです。「全体を表示」は全体を見せて周囲に帯を付け、「画面いっぱい」は拡大して画面を埋め、はみ出す端を切り抜きます。クリップの静止画は個別に指定しなければこの設定に従います。", bars_color: "帯の色",
    clip_join: "次のクリップへ", clip_cut: "カット", clip_fade: "黒を挟んでフェード", clip_fade_secs: "フェードの秒数（半分でフェードアウト、半分でフェードイン。0.1 以上で、クリップが短ければその長さを分け合います）", apply_all_short: "すべてに", clip_join_all_hint: "このつなぎ方をすべてのつなぎ目に適用", clip_still_all_hint: "この秒数をすべての静止画に適用", bd_quality: "画質（CRF。小さいほど高画質）",
    bd_quality_hint: "小さいほど高画質で容量が増えます（1〜51、空欄なら 19。0 は可逆圧縮で、Blu-ray の映像になりません）。16 くらいより小さいと、見た目はほとんど変わらずに容量が大きく増えます。28 くらいより大きいとブロックが見えます。長い公演はディスク容量による上限がかかります。",
    bd_hw: "Mac のハードウェアエンコーダーでエンコード", bd_hw_hint: "使っている ffmpeg に Mac の映像エンコーダー（VideoToolbox）があれば、それで速くエンコードします。なければ x264 を使い、警告を出します。上の画質ではなく決まったビットレート（上限の 3/4）でエンコードし、プログレッシブの映像（23.976 のフィルム、720p）だけが対象です。1080i のタイトルは x264 を使います。作ったタイトルは Blu-ray の映像になっているかを確かめてから残します。",
    warn_bd_hw_missing: "この ffmpeg には H.264 のハードウェアエンコーダー（Mac の VideoToolbox）がないため、タイトルは x264 でエンコードします。",
    warn_bd_hw_interlaced: "タイトル「{title}」はディスクに 1080i で入り、ハードウェアエンコーダーでは作れないため、x264 でエンコードします。",
    err_bd_hw_bad: "タイトル「{title}」：ハードウェアエンコーダーの映像が Blu-ray の映像になっていません（{why}）。",
    web_height: "映像", web_quality: "画質（CRF。小さいほど高画質）", web_quality_title: "Web 版の画質（CRF）", web_quality_title_hint: "Web 版と MP4 でのこのタイトルの画質。小さいほど高画質で容量が増えます（1〜51、空欄ならディスクの設定）。", web_audio: "音声", web_settings_hint: "1080 はその解像度がある素材のときだけで、それより小さい素材は 720 になります。画質は小さいほど高画質で容量が増えます（1〜51、空欄なら 21）。16 くらいより小さいと、見た目はほとんど変わらずに容量が大きく増えます。28 くらいより大きいとブロックが見えます。",
    subtitle_editor: "字幕の編集", no_sub_tracks: "字幕トラックはまだありません。", new_srt: "＋新しい字幕ファイル",
    sub_readonly: "このファイルは表示のみです（ここで編集できるのはオフセットのない SubRip だけです）。", convert_srt: ".srt に変換して編集",
    sub_track_pos: "トラック設定", add_cue: "＋再生位置に字幕を追加", new_cue_text: "新しい字幕", cue_bad_time: "字幕 {n}：開始と終了は時刻で、終了は開始より後にしてください。保存していません。",
    image: "画像", width: "幅", highlight_style: "ハイライト", hl_frame: "周りに枠", hl_shape: "ボタン自身の形", hl_underline: "下線", hl_drawn: "描いた図形",
    hl_auto: "文字は下線、画像は枠", hl_menu_default: "メニューの設定（{k}）", hl_menu_theme: "テーマの設定（{k}）",
    hl_theme_hint: "ハイライトを選んでいないボタンに使います。画像のボタンは下線にならず枠になります。", hl_menu_hint: "このメニューでハイライトを選んでいないボタンに使います。空欄ならテーマの設定です。",
    hl_form: "図形", hl_rect: "長方形", hl_ellipse: "楕円", hl_filled: "塗りつぶし", hl_drawn_hint: "メニュー上の点線の図形をドラッグで移動、角のつまみで大きさを変えます。これがボタンのハイライト全体で、ボタンの範囲にもなります。",
    image_hint: "画像ボタンは文字の代わりに画像を表示します（透過 PNG がおすすめ）。",
    chapter_name: "チャプターメニューに出す名前", poster: "サムネイル", poster_hint: "いまの再生位置の画を、このチャプターのサムネイルにします。黄色は設定済みの印です。別の位置で押すと選び直し、同じ位置でもう一度押すと自動に戻ります",
    playlists: "プレイリスト", playlist: "プレイリスト", playlist_item: "プレイリスト：{p}", items: "再生する内容", add_item: "＋追加",
    from_chapter: "開始チャプター", to_chapter: "終了チャプター", to_end: "最後まで", playlist_end: "再生終了後",
    playlist_order: "再生順", order_sequential: "並び順", order_random: "ランダム", order_shuffle: "シャッフル",
    order_hint: "ランダムは項目の数だけ、毎回ランダムに選んで再生します（同じ項目が続くこともあります）。シャッフルは全項目を 1 回ずつ、ランダムな順で再生します。Blu-ray と Web 版で有効です。DVD では並び順に再生します。",
    playlist_hint: "プレイリストはタイトルやチャプターの範囲をこの順に再生します。ボタンのリンク先に「プレイリスト：…」を選んでください。",
    move_up: "上へ", move_down: "下へ", order_title: "「全タイトルを連続再生」はこの順番で再生します。",
    order_menu: "ディスク挿入時は先頭のメニューが開きます（「ディスク挿入時」で別の指定がない場合）。",
    play: "再生", pause: "一時停止", preparing: "プレビューを準備中… {p}%", play_err: "このプレビューはここでは再生できません。",
    no_titles: "タイトルがまだありません。動画をこのウィンドウにドロップするか、{file} › {import} › {files} で読み込むと、この一覧に入ります。それを選んで、{props}の「{add}」を押してください。",
    add_as_title: "タイトルとして追加", use_as_bg: "メニュー背景に使う", use_as_music: "メニューの BGM に使う",
    use_as_video_bg: "動画背景（モーションメニュー）に使う", add_sub_to: "字幕として追加：",
    new_menu_with_bg: "この背景で新しいメニュー",
    menu_props: "メニュー", background: "背景画像", background_video: "背景動画",
    background_color: "背景色", music: "BGM", duration: "メニューの長さ（秒）", duration_hint: "メニューが繰り返すまでの長さ（1 秒以上。DVD のメニューは 1800 秒までです。すべてのメニューが 1 GiB 未満の 1 つのファイルに入るため）。空欄は音楽や動画の長さ。どちらもない静止メニューはディスクの「メニューの長さ」（ディスクのテーマ）、それも空欄なら 5 秒。",
    sound_picture: "画像", black: "黒", sound_picture_hint: "素材が音声のみなので、再生中はこの静止画を表示します。",
    advance_manual: "手動で送る（次へ／再生を押すまで写真を表示）", manual_seconds: "止まるまでの秒数", manual_seconds_hint: "各写真が静止するまでに再生する秒数（0.5 秒以上。空欄は 1 秒）。",
    add_music: "＋BGM を追加…", fit_to_music: "写真の表示時間を BGM の長さに合わせる（秒数は比率になります）", fitted_to: "調整後：{d}",
    font_size: "文字サイズ", text_color: "文字色", highlight: "選択中の色", select_color: "決定時の色",
    add_button: "＋ボタン", add_text: "＋テキスト", exact_preview: "ディスクと同じ画で表示", hide_preview: "ディスクの画を閉じる", preview_stop: "レンダリングを中止（{s} 秒）",
    safe_area: "セーフエリア", button: "ボタン", text: "テキスト", action: "リンク先", size: "サイズ", color: "色",
    nav: "リモコンの移動先", nav_auto: "自動", none: "なし", stop: "停止",
    playall: "全タイトルを連続再生", resume: "再生再開（メニューキーで中断したタイトル）", channels: "チャンネル", stereo: "ステレオ", surround: "5.1ch サラウンド",
    generated_menu: "このメニューは「{t}」のチャプターから自動生成されます。変更はそのタイトルの設定で行います。",
    go_to_title: "タイトルを開く",
    build_iso: "ディスクイメージ（.iso）", build_folder: "VIDEO_TS フォルダー", build_disc: "DVD ディスク（イメージを作って書き込み）",
    build_format: "フォーマット", format_dvd: "DVD", format_bluray: "Blu-ray", format_web: "Web（HTML5）", build_web_folder: "index.html の入ったフォルダー（ブラウザで開くか、Web サーバーに置きます）",
    web_note: "ブラウザ向けのディスク：ボタン付きのメニュー、チャプターと字幕付きの MP4 のタイトル（アングルはそれぞれ MP4 にし、A キーで切り替え）、ディスクと同じリンク。音声はタイトルごとに 1 本です。画像の字幕、クローズドキャプション、タイトル上のボタンは省きます（タイトルはボタンなしで再生されます）。", build_bdmv: "BDMV フォルダー", build_bd_disc: "Blu-ray ディスク（イメージを作って書き込み）", bd_size: "ディスク容量",
    bd_picture: "映像", bd_1080: "1920×1080（1080i 25／29.97、フィルムは 1080p 23.976）", bd_720: "1280×720（720p 50／59.94：毎秒 50／60 コマのまま）", bd_note: "Blu-ray: タイトルを HD で、チャプター・プレイリスト・全タイトルの連続再生・メニュー（ポップアップメニューも）・字幕・アングル（切り替えに少し途切れがあります）付きでビルドします。タイトル上のボタン、クローズドキャプション、ナビゲーションスクリプトは DVD のみです。",
    recorder: "ドライブ", recorder_hint: "ドライブを選びます（選ばなければ最初のドライブ）。一覧にないときは「その他」でデバイス名を入力します。ビルドの前に空のディスク（Blu-ray なら BD）を入れてください。",
    burned: "ディスクに書き込みました", step_burn: "ディスクに書き込み", fast: "高速エンコード（DVD は 1 パス。画質はやや下がります）",
    start_build: "開始", building: "ビルド中…", build_done: "完了", build_failed: "ビルドに失敗",
    reveal: "Finder で表示", reveal_other: "フォルダーを開く", output: "出力先", warnings: "警告",
    step_probe: "素材をチェック", step_menu: "メニュー「{i}」を作成", step_encode: "タイトル「{i}」をエンコード",
    step_subtitles: "「{i}」の字幕を作成", step_author: "ディスクのファイルを作成", step_iso: "ディスクイメージを作成",
    media_cache: "メディアキャッシュ", cache_folder: "フォルダー", cache_in_project: "プロジェクトフォルダー内（.oncemore-cache）", cache_use: "使う",
    cache_in_project_short: "プロジェクト内", cache_now: "このプロジェクトの場所：{p}",
    cache_limit: "上限", cache_limit_unit: "GB（プロジェクトごと）", cache_limit_hint: "ビルドやトランスコードが終わったとき、プロジェクトのエンコードキャッシュがこれを超えていれば、使ってから一番時間のたったエンコード済みのタイトルとメニューから消します（0 ならすべて残します）。このプロジェクトの今の量は {n} GB です。",
    cache_hint: "エンコード済みのタイトルとメニュー、レンダリングしたスライドショー、再生用のコピーをここに置き、ビルドを速くします。全プロジェクト共通のフォルダー（容量の大きいドライブや速いドライブなど）を選ぶと、その中にプロジェクトごとのフォルダーを作ります。",
    check_ok: "ビルドできます", estimated: "推定サイズ", of: "／", video_avg: "平均映像ビットレート", video_peak: "映像ビットレートの上限",
    rt_heading: "計画レートの時間軸（映像、その上に音声。破線はディスクの映像レート）", rt_scale: "上端 {m} Mbit/s",
    budget: "ビットバジェット", budget_menus: "メニュー", budget_other: "ディスクのファイル", budget_free: "空き", budget_video: "映像 Mbit/s",
    budget_audio: "音声", budget_size: "サイズ", budget_share: "ディスクに占める割合", col_length: "長さ",
    menu_item: "メニュー：{m}", menu_button_item: "メニュー：{m} › {b}", title_item: "タイトル：{t}", chapter_item: "{t} › チャプター {n}",
    audio_item: "音声 {n}", subtitle_item: "字幕 {n}", subtitle_off: "字幕オフ",
    nothing_selected: "メニュー上のボタンやテキストを選択するか、下のメニュー設定を編集してください。",
    rename_hint: "ID を変えると、それを参照している箇所もまとめて更新されます。",
    flowchart: "フローチャート", menu: "メニュー", title: "タイトル",
    ws_author: "オーサリング", ws_preview: "プロジェクトプレビュー", properties: "プロパティ", project: "プロジェクト", library: "ライブラリ",
    lib_templates: "メニューテンプレート", lib_backgrounds: "背景", lib_text_styles: "文字スタイル",
    lib_style_hint: "メニューのボタンやテキストを選んでからスタイルをクリックします。",
    style_plain: "なし", style_outline: "縁取り", style_shadow: "影", style_outline_shadow: "縁取り＋影",
    layers: "レイヤー", buttons: "ボタン", texts: "テキスト", shapes: "長方形", rectangle: "長方形",
    timeline: "タイムライン", video: "映像",
    import_psd: "Photoshop から読み込み", import: "読み込む", importing: "レイヤーを読み込んでいます…",
    import_psd_hint: "レイヤー付きの .psd / .psb：「(+) 名前」のグループがボタン、その中の「(=1)」レイヤーがハイライト、「(%)」レイヤーがサムネイルの位置になり、それ以外の表示中のレイヤーが背景になります。ファイルはウィンドウにドロップして追加します。",
    no_psd: "プロジェクトに Photoshop ファイルがありません。.psd をウィンドウにドロップしてください。",
    imported_n: "{n} 個のボタンを読み込みました。", psd_actions_hint: "各ボタンのリンク先を右パネルで確認してください。「Play」「Scene 2」やタイトル名などの名前は自動でリンクします。",
    reimport: "読み込み直す", reimport_hint: "Photoshop で編集した後に：画像を更新し、ボタンのリンク先はそのまま残します。",
    make_menu_from_psd: "このデザインからメニューを作る",
    flow_hint: "ディスクで視聴者ができることの全体図です（ボタン、「再生終了後」、タイムアウト、プレイリスト、リモコンのメニュー／タイトルキー）。箱をクリックすると編集できます。赤い箱はたどり着けないか、抜け出せない場所です。",
    sim_hint: "ビルドする前にリモコンでディスクを操作できます（矢印・決定・メニュー・タイトル・前後のチャプター）。エンコードはせず、メニューは実レンダリングの画像です。キーボード：矢印、Enter、M、T、N、P。",
    fp: "ディスク挿入時", title_key_node: "タイトルキー", stop_node: "停止", play_all: "全タイトルを連続再生",
    nav_ok: "ナビゲーションの問題はありません。", restart: "ディスクを入れ直す", play_chapter: "チャプターを再生",
    sim_to_end: "最後まで再生", time_out: "メニューをタイムアウトさせる", now: "現在", chapter_n: "チャプター {n} / {m}",
    stopped: "再生が停止しました。", audio_n: "音声 {n}", sub_off: "字幕オフ", sub_n: "字幕 {n}",
    in_playall: "連続再生中", in_playlist: "プレイリスト",
    disc_tips: "座標はメニューの幅 720 の格子です（Blu-ray ではメニューを HD に拡大します）。文字はディスクのフォントか要素ごとのフォントで描きます。自動なら全文字を描けるフォントを選びます。",
    ok: "OK", missing: "不足", tracks_hint: "空なら動画自体の音声を使います。", tracks_clips: "クリップをつないだタイトルには音声トラックを追加できません（各クリップは自身の音声で再生します）。",
    stream: "ストリーム", file: "ファイル", add_track: "＋トラック", add_sub: "＋字幕ファイル",
    limit_reached: "ディスクに入れられるのは {n} 個までなので、これ以上は追加できません。",
    tbtn: "タイトル上のボタン", tbtn_add: "＋ボタン", tbtn_hint: "タイトルの再生中に、矢印キーで選び 決定で押せる映像上の領域です（DVD のみ。Blu-ray のビルドはこれがあると止まり、Web 版はボタンなしで再生します）。見た目は映像に描いておき、ディスクはその領域を光らせます。映像上の枠はドラッグで移動、角のドラッグで大きさを変えられます。", tbtn_from: "開始", tbtn_to: "終了", tbtn_to_end: "最後まで", tbtn_here: "再生位置にする", tbtn_subs: "字幕のあるタイトルには、まだボタンを置けません（プレーヤーは表示中の字幕ストリームの上でボタンを光らせるため）。", tbtn_hl: "選択中", tbtn_sel: "決定時", tbtn_link: "リンク", sim_time: "タイトル内の時刻",
    tbtn_bd: "このプロジェクトは Blu-ray 向けで、Blu-ray にはタイトル上のボタンがありません。Blu-ray のビルドはこれがあると止まります（DVD には入ります）。",
    angles_bd: "Blu-ray ではアングルを切り替えるときに映像が少し途切れます（DVD では途切れません）。", angles_bd_popup: "アングルのある Blu-ray のタイトルにはポップアップメニューを付けられません。メニューキーのメニューかアングルを外してください。",
    cc_bd: "このプロジェクトは Blu-ray 向けです。Blu-ray のビルドではクローズドキャプションを省きます（DVD には入ります）。",
    scripts_bd: "このプロジェクトは Blu-ray 向けで、Blu-ray にはナビゲーションスクリプトがまだありません。リンクからは選べず、選んでいるものがあると Blu-ray のビルドは止まります（DVD では動きます）。",
    transcode_bd: "「今すぐトランスコード」はプロジェクトのオーサリングモードに合わせてタイトルを作ります。Blu-ray のプロジェクトではビルドと同じ方法で作り、ビルドはそれを再利用します。",
    cs_all_buttons: "選択中と決定時の色は、このメニューのすべてのボタンに共通です。上の「色」は、選ばれていないときのこのボタンの色です。",
    cs_dvd: "DVD プレーヤーの不透明度は 16 段階です。",
    order_dvd: "{o}（Blu-ray／Web 版。DVD は並び順に再生）",
    animate: "登場", anim_on: "動いて登場する", anim_start: "開始（秒）", anim_duration: "長さ（秒）",
    anim_dx: "開始時の横のずれ", anim_dy: "開始時の縦のずれ", anim_scale: "開始時の大きさ %", anim_fade: "フェードイン",
    anim_keys: "キーフレームで動かす", anim_keys_list: "キーフレーム", anim_keys_hint: "98 個まで、1 行に 1 つ：時刻（秒）、横のずれ、縦のずれ、不透明度（0〜1）。2 つのあいだはまっすぐ動いて変わり、最初より前と最後より後はそのままです。たとえば「0 -300 0 0」「1 0 0 1」「4 0 0 1」「5 300 0 0」で、左から入り、止まり、右へ出ていきます。",
    anim_hint: "メニュー開始からその時刻（0〜1800 秒。メニューが終わった後の時刻では現れません。長さは 0.1〜1800 秒）に一度だけ、ずらした位置から（画像は小さい大きさから）メニュー上の位置と大きさへ動きます。メニューはモーションメニューになります。一度だけ再生するには、ループポイントをその後に置いてください。",
    adjust: "調整", adj_left: "切り抜き 左 %", adj_top: "切り抜き 上 %", adj_width: "切り抜き 幅 %", adj_height: "切り抜き 高さ %",
    adj_brightness: "明るさ", adj_contrast: "コントラスト %", adj_saturation: "彩度 %", adj_reset: "リセット",
    adj_hint: "配置する前の画像に対して行います（切り抜き、続いて明るさ・コントラスト・彩度）。ディスクにもこのとおり入ります。",
    scripts: "ナビゲーションスクリプト", scripts_hint: "リンクだけではできないこと（回数を数える、覚えておく、ランダムに選ぶ）を数行のナビゲーションで書けます。メニューやタイトルのボタン、メニューのタイムアウト、タイトル・プレイリストの終了時のリンクを「スクリプト：…」にすると実行されます。$name は変数（ディスク開始時は 0）、play <リンク>; で移動します（例：play menu:main; play title:t1;）。DVD のみ。", add_script: "＋スクリプト", script_item: "スクリプト：{s}", script_ok: "変数：{v} · 行き先：{a}", script_none: "なし", sim_vars: "変数",
    angles: "アングル", add_angle: "＋アングル", angle_n: "アングル {n}", angle_item: "アングル {n}", angle_of: "アングル {n}／{m}", n_angles: "{n} アングル", sim_angle_key: "アングルキー（A）：アングルのあるタイトルで次のアングルへ", sim_no_angles: "ここにはアングルがありません", tl_angle: "アングル {n}", angles_hint: "同じ場面の別の映像で、リモコンのアングルキーで切り替えます（AVCHD カードでは省きます）。各動画はタイトルの長さ以上が必要で、タイトルと同じ設定・音声でエンコードします。", angles_none: "アングルを使うには、タイトルのソースが 1 本の動画ファイルである必要があります。", angles_no_video: "アングルにできる動画がほかにありません。先に別の動画を読み込んでください。",
    frame_err: "このフレームを表示できません", preview_err: "プレビューに失敗",
    confirm_delete: "「{x}」を削除しますか？", chapter_at: "チャプター {n}", playhead: "再生位置",
    workspace: "ワークスペース", menu_bar: "メニューバー", drag_resize: "ドラッグしてサイズを変更", close_window: "閉じる", ws_default: "初期設定", monitor: "モニター", no_menus: "（メニューなし）", no_timelines: "（タイムラインなし）",
    project_preview: "プロジェクトプレビュー", search: "検索", step_back: "1 フレーム戻る", step_fwd: "1 フレーム進む",
    prev_ch: "前のチャプター", next_ch: "次のチャプター", tc_source: "ソース", no_timeline_open: "プロジェクトパネルでタイムラインを開くとここに表示されます。",
    prop_disc: "ディスク", prop_title: "タイムライン", prop_menu: "メニュー", prop_button: "ボタン", prop_text: "テキスト", prop_shape: "長方形",
    prop_asset: "アセット", prop_playlist: "チャプタープレイリスト", prop_slideshow: "スライドショー",
    name_location: "名前と場所", project_settings: "プロジェクト設定", location: "場所", transcode_settings: "トランスコード設定",
    np_transcode: "コーデック：MPEG-2、サイズ：{d}、フレームレート：{f}、音声：AC-3 / LPCM / DTS、最大ビットレート：9.8 Mbps",
    np_transcode_bd: "コーデック：H.264、サイズ：1920 × 1080（または 1280 × 720）、フレームレート：{f}、音声：AC-3 / LPCM / DTS、映像の最大ビットレート：40 Mbps",
    authoring_mode_hint: "このプロジェクトで作るもの。ビルド、プロジェクトのチェック、ディスクの設定がこれに従います。ビルドパネルでもう一方を作ることもできます。",
    np_info: "ディスクの設定は、あとからいつでもプロパティパネルで変更できます（フローチャートでディスクを選択）。",
    cmd_quick_disc: "クイックディスク…", qd_hint: "録画（1 つまたは複数の動画ファイル）をドロップして DVD か Blu-ray を選ぶと、プロジェクト、ファイルごとのタイトル、チャプター、チャプターメニューを作り、そのままディスクをビルドします。できたプロジェクトは通常のものと同じで、あとから自由に変更できます。",
    qd_drop: "ここに動画ファイルをドロップ", qd_choose: "ファイルを選択…", qd_preset: "プリセット", qd_basic_hint: "基本：ファイルごとにタイトルを作り、それぞれにチャプターメニューを付け、トップメニューはクラシックのテンプレートで作ります。", qd_preset_hint: "組み込みのプリセットは、タイトルの数がファイルの数と同じものだけが表示されます。",
    qd_every: "数分ごと", qd_scenes: "シーンチェンジで", qd_burn: "ビルド後にディスクに書き込む", qd_make: "ディスクを作成",
    qd_step_project: "プロジェクトを作成しています…", qd_step_upload: "ファイルを取り込んでいます…", qd_step_chapters: "チャプターを配置しています…", qd_step_menu: "メニューを作成しています…",
    qd_no_video: "動画ファイルがありません。", qd_stopped: "ここまでに作ったプロジェクトは残っています。プロジェクトパネルから続けてください。",
    np_open_sample: "サンプルプロジェクトを開く", advanced: "詳細", cancel: "キャンセル",
    build_source: "ソース", current_project: "現在のプロジェクト", disc_info: "ディスク情報",
    settings: "設定", size_estimate: "推定サイズ", check_project: "プロジェクトをチェック…", new_item: "新規項目", delete_item: "削除",
    tool_import_psd: "Photoshop ファイルからメニューを作る", preview_close: "プレビューを閉じる",
    basic: "基本", motion: "モーション", toggle_safe: "セーフエリアを表示",
    cmd_chapters_interval: "一定間隔でチャプターポイントを追加…", cmd_chapters_scenes: "シーンチェンジにチャプターポイントを追加…",
    cmd_chapters_list: "名前のリストからチャプターを追加…",
    nl_hint: "一続きで撮った舞台（ダンス発表会など）向けです。演目が始まるところにチャプターを置き、出演順のリストの名前を付けて、名前のボタンを並べたメニューを作ります。最初の名前は録画の先頭です。最初の演目より前（オープニングなど）があれば、その名前を先頭に書いてください。最初の演目の前にもジングルが流れるときは、代わりに「最初の名前を、最初にジングルが流れたところに置く」に印を付けてください。",
    nl_names: "名前（1 行に 1 つ）", nl_open: "Excel / CSV を開く…", nl_template: "Excel のテンプレートを保存", nl_by: "演目の区切り",
    nl_by_silence: "無音のあと", nl_by_marker: "同じ曲が流れたところ（曲の音声・動画ファイルで指定）",
    nl_by_here: "同じ曲が流れたところ（この録画の中の 1 回分で指定）", nl_from: "曲の始まり",
    nl_from_playhead: "再生位置", nl_length: "長さ（秒）", nl_here_hint: "このウィンドウを開く前に、録画を曲（アタック映像の BGM）が始まるところまで再生しておくと、その位置が下に入ります（「再生位置」で入れ直せます）。時刻を入力してもかまいません。",
    nl_seconds: "無音の長さ（秒以上）", nl_noise: "無音とみなす音量（dB 以下）", nl_sound: "曲（音声か動画のファイル）",
    nl_match: "一致度（0〜1）", nl_at: "チャプターの位置", nl_at_start: "曲の始まり", nl_at_end: "曲の終わり", nl_edge_start: "始まりの除外（秒）", nl_edge_end: "終わりの除外（秒）", nl_edge_hint: "録画の始まり（開演前のアナウンスなど）と終わりからこの秒数以内の無音やジングルは、演目の区切りにしません（0 以上）。", nl_err_edge: "始まりと終わりの除外は 0〜900 秒で指定してください。", nl_edge_said: "（始まりと終わりから {s} 秒以内は数えていません。）", nl_edge_said2: "（始まりから {a} 秒以内と、終わりから {b} 秒以内は数えていません。）", nl_preroll: "音の何秒前から（秒）", nl_preroll_hint: "各チャプターを、演目の音が戻るこの秒数前から始めます（0 以上。無音の長さの半分までしか前にしません）。", nl_err_preroll: "「音の何秒前から」は 0〜10 秒で指定してください。", nl_err_long: "名前 {what} が 120 文字を超えています。短くしてください。", nl_heading: "見出し", nl_heading_size: "見出しの文字サイズ", nl_per_page: "1 ページの名前の数", nl_columns: "列の数", nl_err_grid: "列の数に対して 1 ページの名前が多すぎます（1 列に 11 個まで）。列を増やすか、1 ページの数を減らしてください。", nl_look: "メニューの見た目", nl_look_hint: "空欄はそのまま（PLAY ALL、PREV、NEXT、「01  名前」）。番号と名前は {n}（2 桁なら {n:02d}）と {name} で書きます。", nl_look_preview: "この名前と見た目で作るメニューの 1 ページ目", nl_look_preview_none: "名前を入力するか開くと、ここにメニューが表示されます。", nl_playall: "PLAY ALL の文字", nl_prev: "PREV の文字", nl_next: "NEXT の文字", nl_format: "名前の書き方", nl_bg: "背景の色", nl_hl: "選択中の色", nl_sel: "決定時の色", nl_text: "文字の色",
    nl_find: "検出", nl_looking: "音を読み取っています…（1 時間あたり 30 秒ほど）", nl_found: "チャプター {n} 個と、名前のメニューを作ります：", nl_found_only: "チャプター {n} 個と名前を入れます（名前のメニューは作りません）：",
    nl_noattack: "「アタックなし」の印", nl_noattack_one: "アタックなし", nl_noattack_first: "（最初の名前は録画の先頭です）", nl_noattack_hint: "ジングルが流れない演目は、名前の下の「アタックなし」に印を付けると数に入れません。", nl_noattack_why: "区切りが「同じ曲が流れたところ」のとき、名前を入れると印を付けられます。", nl_unplaced_head: "「アタックなし」の演目にはチャプターを置いていません：", nl_unplaced_how: "録画を各演目まで再生して「再生位置にチャプター」で追加し、メニューエディタでボタンを足してください。",
    nl_first_at_play: "最初の名前を、最初にジングルが流れたところに置く", nl_first_at_play_hint: "最初の演目の前にもジングルが流れるときに印を付けます。最初のジングルより前の部分（オープニングなど）には名前を付けません。タイトルの最初のチャプターとして残し、名前のメニューにボタンは作らず、名前はチャプター 2 から付けます。", nl_head_row: "（最初のジングルより前：名前とボタンなし）", nl_fewer_match_head: "区切りを減らすには、一致度を上げてください（例：0.8）。またはリストを直してください（最初に曲が流れる前の部分には名前を付けません）。", nl_more_match_head: "区切りを増やすには、一致度を下げてください（例：0.45）。またはリストを直してください（最初に曲が流れる前の部分には名前を付けません）。",
    nl_no_sound: "「ファイルを選ぶ…」で曲の音声か動画のファイルを選んでください。プロジェクトのメディアに追加されます。", nl_choose_sound: "ファイルを選ぶ…", nl_none: "名前を 1 つ以上書いてください。",
    nl_no_from: "曲の始まりの時刻を入れてください（録画を曲の始まりまで再生して「再生位置」を押します）。",
    nl_mismatch: "名前は {names} 個ですが、録画は {parts} 個に分かれました。",
    nl_fewer_silence: "区切りを減らすには、無音の長さを長くするか、無音とみなす音量を下げてください（例：-50 dB）。またはリストを直してください（最初の演目より前の部分にも名前が要ります）。",
    nl_more_silence: "区切りを増やすには、無音の長さを短くするか、無音とみなす音量を上げてください（例：-30 dB）。間に拍手や雑音が入り、各演目の前に同じ曲が流れるなら、「同じ曲が流れたところ」で区切ってください。またはリストを直してください（最初の演目より前の部分にも名前が要ります）。",
    nl_fewer_match: "区切りを減らすには、一致度を上げてください（例：0.8）。またはリストを直してください（最初に曲が流れる前の部分にも名前が要ります）。",
    nl_has_chapters: "このタイトルには今チャプターが {n} 個あります。OK でリストから見つけたチャプターに置き換えるので、手で打ったチャプターと名前は消えます。選んだサムネイルは、その時刻を含むチャプターに残ります（編集 › 取り消す で戻せます）。",
    nl_fx_head: "OK で、ほかにも次のものが変わります：", nl_fx_button: "メニュー「{menu}」のボタン「{button}」", nl_fx_playlist: "プレイリスト「{id}」", nl_fx_sep: "、", nl_fx_page: "「{id}」",
    nl_fx_chapters_replaced: "今あるチャプター {count} 個（名前も）が置き換わります。選んだサムネイルは、その時刻を含むチャプターに残ります。",
    nl_fx_first_play: "ディスクは「{was}」ではなく、名前のメニュー「{menu}」から始まります。「{was}」から始めたいときは、OK のあとディスク設定の「ディスク挿入時」を設定してください。",
    nl_fx_end_action: "このタイトルが終わると、「{was}」ではなく名前のメニュー「{menu}」が出ます。",
    nl_fx_chapter_links: "次のものはこのタイトルのチャプターを番号で再生していて、その番号は別の演目になります：{where}。OK のあと確かめてください。",
    nl_fx_pages_removed: "前のリストのページ {pages} はなくなります。そこへのリンクは「{menu}」に付け替えます。",
    nl_fx_names_menu_kept: "名前のメニュー{pages}は残ります。ボタンはチャプターを番号で再生するので、押すと新しい演目が再生されます。",
    nl_no_menu: "名前のメニューを作らない（チャプターと名前だけ入れる）", nl_no_menu_hint: "タイトルのチャプターメニュー（チャプター名から作るメニュー）と自分のトップメニューを使うときに選びます。ディスク挿入時の動作とタイトルの「再生終了後」は変えません。",
    nl_remake: "この録画にはもう名前のメニューがあります。OK でリストから作り直すので、名前・見出し・PLAY ALL はリストどおりに戻ります。あとから足したボタン・文字・背景・色はそのまま残ります（編集 › 取り消す で戻せます）。",
    nl_sheet: "シート「{s}」から名前を {n} 個読みました。",
    answer_other: "その間に別のプロジェクトを開いたので、結果は入れませんでした。", answer_changed: "作業の間にプロジェクトの同じ所が変わったので、結果は入れませんでした。もう一度実行してください。",
    nl_changed: "録画を調べている間にプロジェクトが変わりました。もう一度「検出」を押してください。",
    nl_err_silence: "無音の長さは 0 秒より長くしてください。", nl_err_length: "曲の長さは 1 秒以上にしてください。",
    nl_err_big: "このファイルは 10 MB を超えています。名前のリストではありません。", nl_err_look: "メニューの見た目：文字は 1〜40 文字、名前の書き方は {n} と {name} で書きます。",
    nl_err_none: "ファイルに名前がありません。見出し「チーム名」の下（テンプレートの B 列）に 1 行に 1 つ名前を書いて保存し、もう一度開いてください。",
    nl_err_99: "名前が 99 個を超えています。1 つのタイトルのチャプターは 99 個までです。録画を 2 つのタイトルに分けてください。",
    nl_err_end: "曲の始まりが録画の終わりより後か、終わりの 1 秒前より後です。録画を曲の始まりまで再生して「再生位置」を押してください。",
    nl_err_time: "曲の始まりが時刻になっていません。0:12:30 のように書くか、曲の始まりまで再生して「再生位置」を押してください。",
    nl_err_glyph: "名前 {what} に、メニューに描けない文字（絵文字など）があります。取り除いてください。",
    nl_err_noname: "チャプター {what} には名前のボタンがあるため、名前を空にできません。名前を付けるか、名前の一覧から作り直してください。",
    nl_err_date: "{what}：Excel がこの名前を日付や時刻に変えています（3-1 は 3月1日 になります）。列の書式を「文字列」にして入力し直し、保存してください。",
    nl_err_file: "このファイルはリストとして読めません。Excel で「Excel ブック（.xlsx）」か CSV で保存してください。Numbers や Google スプレッドシートからは Excel か CSV で書き出してください。",
    nl_err_short: "曲の音が 1 秒に足りません。曲の最初の音から始めてください。",
    nl_more_match: "区切りを増やすには、一致度を下げてください（例：0.45）。またはリストを直してください（最初に曲が流れる前の部分にも名前が要ります）。",
    sc_sensitivity: "感度", sc_low: "低（はっきりしたカットだけ）", sc_medium: "中", sc_high: "高（小さな変化も）", sc_gap: "最小間隔（秒）", sc_threshold: "しきい値（小さいほど細かく検出）", sc_threshold_ph: "感度のまま", sc_threshold_hint: "0.05〜0.95。感度の代わりに使います。小さいほど小さな変化も拾います（高 0.2、中 0.35、低 0.5）。",
    sc_find: "検出", sc_looking: "シーンチェンジを探しています…",
    sc_err_gap: "最小間隔 {v} 秒は 1 秒以上の数値にしてください。", sc_err_threshold: "しきい値 {v} は 0.05〜0.95 の範囲外です。小さいほど小さな変化まで見つけます（高は 0.2、低は 0.5）。",
    sc_err_number: "しきい値と最小間隔は数値で入力してください。", sc_err_read: "{v} からシーンチェンジを読み取れません。", sc_err_missing: "ファイルがありません：{v}", sc_found: "シーンチェンジが {n} か所見つかりました：チャプター {c} 個。", sc_changed: "設定が変わりました。もう一度「検出」を押してください。", sc_stopped: "中止しました。もう一度探すには「検出」を押してください。",
    sc_hint: "映像のカット（場面の切り替わり）を見つけ、指定した秒数以上の間隔でチャプターを置きます。", cmd_replace_asset: "アセットを置き換え…", cmd_project_settings: "プロジェクト設定…",
    cmd_edit_psd: "Photoshop でメニューを編集", cmd_win_project: "プロジェクト", cmd_win_menus: "メニュー", cmd_win_timelines: "タイムライン", cmd_win_build: "ビルド",
    cmd_win_monitor: "モニター", cmd_win_flowchart: "フローチャート", cmd_win_properties: "プロパティ", cmd_win_layers: "レイヤー", cmd_win_library: "ライブラリ",
    cmd_chapters_from_source: "ソースのチャプターマーカーを読み込む",
    cmd_import_chapters: "ファイルからチャプターを読み込む…", cmd_export_chapters: "チャプターをファイルに書き出す…", ch_import: "読み込む…", ch_export: "書き出す…",
    chf_text: "テキスト（HH:MM:SS.mmm と名前）", chf_ogm: "OGM 形式のチャプターテキスト（CHAPTER01=）", chf_xml: "Matroska のチャプター XML",
    chf_imported: "ファイルから {n} 個のチャプターを読み込みました（{f}）。", chf_left_out: "タイトルの終わりより後の {n} 個のチャプターは入れていません。",
    chf_hint: "チャプターとその名前を、プロジェクトフォルダの exports/ に書き出します。時刻は、ディスクでそのチャプターが始まるフレームの時刻です。",
    err_chapter_file_text: "チャプターファイルが UTF-8・UTF-16・Shift_JIS のテキストではありません。", err_chapter_file_time: "{where}: {value} は時刻（HH:MM:SS.mmm）ではありません。",
    err_chapter_file_line: "{where}: CHAPTERnn= か CHAPTERnnNAME= の行ではないか、時刻がありません。", err_chapter_file_xml: "チャプター XML を Matroska のチャプターとして読めません（{why}）。",
    err_chapter_file_empty: "チャプターファイルにチャプターがありません。", no_source_chapters: "ソースにチャプターマーカーがありません。",
    ci_every: "チャプターの間隔", ci_minutes: "分", ci_seconds: "秒", ci_replace: "今あるチャプターを消す（最初のチャプターは残します）",
    ci_preview: "{d} の中にチャプターが {n} 個になります。", ch_capped: "このディスクでは 1 つのタイトルにチャプターを {max} 個までしか入れられません。{n} 個を省き、残りをタイトル全体に均等に配置します。", ra_what: "置き換えるファイル", ra_with: "新しいファイル", ra_uses: "プロジェクト内で {n} か所で使われています。", ra_missing: "見つかりません",
    ra_hint: "プロジェクト内のすべての使用箇所（タイトル、クリップ、音声・字幕トラック、メニューの背景、ボタン、スライドショー、BGM）が新しいファイルを指すようになります。",
    ra_none: "プロジェクトはまだファイルを使っていません。", psd_changed: "このメニューの Photoshop ファイルが変更されました。", open_failed: "このシステムにはファイルを開くプログラムがありません。",
    colour_set: "カラーセット", cs_normal: "通常時の色", 
    cs_normal_hint: "選択されていないボタンのハイライト形状をこの色で表示します",
    cs_hint: "ボタンのハイライト形状の色：通常時（選択されていないとき・任意）、選択中、決定時。",
    layer_hide: "非表示にする（ディスクに入れない）", layer_show: "表示する",
    layers_show_all: "すべて表示", layers_hide_others: "他を隠す",
    cmd_save_project_template: "プロジェクトをテンプレートとして保存…", cmd_import_template: "テンプレートから読み込む…",
    ptpl_hint: "このプロジェクトの形を次回のために残します。ディスクの設定、メニューとその画像・フォント・BGM のコピー、タイトルの設定（素材なしの空き枠として）を保存します。録画・チャプター・字幕と、名前のリストで作ったメニューは保存しません。",
    ptpl_saved: "「{n}」をプロジェクトテンプレートに保存しました。ファイル > 新規プロジェクトから使えます。", lib_project_templates: "プロジェクトテンプレート",
    ptpl_none: "ファイル > プロジェクトをテンプレートとして保存 で、このプロジェクトのメニューと設定を録画なしで残し、同じようなディスクに使えます。",
    ptpl_titles: "タイトル {n}", ptpl_rename: "名前を変更", ptpl_new_name: "「{x}」の新しい名前",
    np_presets: "組み込みのプリセット", np_your_templates: "自分のテンプレート", np_builtin: "組み込みのプリセット",
    np_template: "テンプレート", np_from_template: "テンプレートから作成", np_template_hint: "テンプレートのメニューと設定で作ります。タイトルは今回の録画を入れるまで空き枠です。",
    slot_empty: "まだ録画がありません", slot_hint: "このタイトルはテンプレートの空き枠です。ファイルを選ぶか、ここに動画をドロップしてください。",
    slot_choose: "ファイルを選ぶ…", slot_none: "— まだ録画がありません —", status_slot: "録画なし",
    imp_template: "テンプレート", imp_bring: "読み込むもの", imp_menus: "メニュー（画像・フォント・BGM も）",
    imp_disc: "ディスクの設定（ディスク挿入時・テーマ・フォント・サムネイルの位置・字幕のスタイル・音声・チャプターメニューの見た目）", imp_titles: "タイトルの設定（再生終了後・メニューキー・チャプターメニュー・Web の画質。同じ ID のタイトルに入れます）",
    imp_hint: "このプロジェクトの素材・チャプター・名前のメニュー・字幕は変わりません。「取り消す」を 1 回押すと、すべて元に戻せます。",
    imp_added: "追加するメニュー", imp_renamed: "「{a}」は「{b}」として追加します（このプロジェクトに「{a}」があるため）", imp_disc_set: "ディスクの設定", imp_titles_set: "設定するタイトル",
    imp_skipped: "読み込まないもの（このプロジェクトにないリンク先）", imp_nothing: "読み込むものがありません。", imp_none: "プロジェクトテンプレートはまだありません。ファイル > プロジェクトをテンプレートとして保存 で作れます。",
    cmd_revert_backup: "保存済みの版に戻す…", revert: "戻す", no_backups: "まだ以前の版はありません。",
    backups_hint: "oncemore は変更前のプロジェクトを最大 {m} 分ごとに保存しています（直近 30 版、プロジェクトの隣の .oncemore-backup）。戻すのも 1 つの編集なので、「取り消す」で今の状態に戻れます。",
    backup_counts: "タイトル {t}・メニュー {m}", confirm_revert: "プロジェクトをこの版に置き換えますか？（「取り消す」で今の状態に戻せます）",
    cmd_save_template: "メニューをテンプレートとして保存…", cmd_chapter_index: "チャプターインデックスを作成…", cmd_add_page: "新規ページを追加", cmd_delete_page: "ページを削除",
    pages: "ページ", pages_hint: "メニューのページ（一度に 1 ページを表示）。ディスクではページごとに別のメニューになります。ボタンでページをめくります（次のページ・前のページ・ページ n）。",
    page_field: "ページ", page_all: "すべてのページ", page_item: "ページ {n}", page_next: "次のページ", page_prev: "前のページ", page_of: "ページ {n} / {m}",
    page_hint: "このページだけに置くか、メニューのすべてのページに置くか（見出し・背景・ページをめくるボタンなど）。", lib_my_styles: "マイスタイル", ustyle_use: "選択中のオブジェクトにこの見た目を適用（図形は色のみ）", ustyle_none: "まだありません：テキスト・ボタン・図形を選んで見た目を保存してください。", ustyle_save: "選択範囲をスタイルとして保存…", ustyle_save_hint: "選択中のオブジェクトの見た目（フォント・サイズ・色・縁取り・影）を、どのプロジェクトのどのメニューでも使えるよう保存します", ustyle_name: "スタイル名", ustyle_default_name: "マイスタイル", lib_my_templates: "マイテンプレート",
    utpl_use: "このテンプレートから新しいメニュー", utpl_none: "メニュー > メニューをテンプレートとして保存 で、画像ごとメニューをここに保存し、どのプロジェクトでも使えます。",
    utpl_hint: "メニューと、使っているファイル（背景・画像・フォント・BGM）のコピーをテンプレートライブラリに保存します。どのプロジェクトからでもこのメニューを元に作れます。",
    utpl_saved: "「{n}」をライブラリ（マイテンプレート）に保存しました。",
    chapter_index_hint: "タイトルのチャプターメニュー（既定は 1 ページ 6 チャプター、チャプター名とサムネイル付き）を作って開きます。",
    theme_dark: "ダーク", theme_light: "ライト",
    theme_auto: "自動（Mac・システムに合わせる）", busy_build: "ディスクをビルド中", busy_transcode: "タイトルをトランスコード中", busy_slideshows: "スライドショーを書き出し中", busy_burn: "ディスクに書き込み中",
    ended_build_ok: "ビルドが終わりました", ended_build_fail: "ビルドに失敗しました", ended_transcode_ok: "トランスコードが終わりました", ended_transcode_fail: "トランスコードに失敗しました", ended_slideshows_ok: "スライドショーの書き出しが終わりました", ended_slideshows_fail: "スライドショーの書き出しに失敗しました",
    ended_burn_ok: "ディスクに書き込みました", ended_burn_fail: "書き込みに失敗しました",
    skin: "スキン", skin_modern: "モダン", skin_classic: "クラシック", skin_hint: "クラシック：昔ながらのディスクオーサリングアプリの見た目（中間グレーのパネル、明るい入力欄、琥珀色のタイムコード）。配置は同じです。",
    // P48: メニューバー
    m_open_recent: "最近使用したプロジェクトを開く", m_import_as: "読み込み", m_transcode: "トランスコード", m_render: "レンダリング", m_build: "ビルド", m_export_subs: "字幕を書き出し",
    m_align: "整列", m_distribute: "分布", m_arrange: "重ね順", m_rotate: "回転", m_tools: "ツール", m_highlights: "ハイライトを表示", m_workspace: "ワークスペース",
    cmd_new_project: "新規プロジェクト…", cmd_open_project: "プロジェクトを開く…", cmd_save: "保存", cmd_save_as: "別名で保存…",
    cmd_import_menu: "メニュー…", cmd_import_timeline: "タイムライン…", cmd_import_slideshow: "スライドショー…", cmd_import_popup: "ポップアップメニュー…",
    cmd_locate_asset: "アセットを探す…", cmd_interpret_footage: "フッテージを変換…", cmd_transcode_settings: "トランスコード設定…",
    cmd_render_slideshows: "スライドショー", cmd_rom_folder: "DVD-ROM コンテンツ…",
    cmd_build_dvd_iso: "DVD イメージ…", cmd_build_dvd_folder: "DVD フォルダー…", cmd_build_dvd_disc: "DVD ディスク…",
    cmd_build_bd_iso: "Blu-ray イメージ…", cmd_build_bd_folder: "Blu-ray フォルダー…", cmd_build_bd_disc: "Blu-ray ディスク…", cmd_build_web: "Web（HTML5）…", cmd_close_window: "ウィンドウを閉じる",
    cmd_cut: "カット", cmd_copy: "コピー", cmd_paste: "ペースト", cmd_select_all: "すべてを選択", cmd_deselect_all: "選択を解除",
    cmd_rename: "名前を変更…", cmd_edit_original: "オリジナルを編集",
    cmd_bring_forward: "前面へ", cmd_send_backward: "背面へ", cmd_convert_button: "ボタンに変換", cmd_convert_object: "オブジェクトに変換",
    cmd_drop_shadow: "ドロップシャドウと境界線…",
    cmd_add_button: "ボタンを追加", cmd_add_text: "テキストを追加", cmd_add_rectangle: "長方形を追加", cmd_add_picture: "画像を追加…",
    cmd_default_button: "デフォルトのボタンに設定", cmd_colour_set: "メニューカラーセットを編集…", cmd_save_menu_file: "メニューをファイルとして保存",
    cmd_set_first_play: "ディスク挿入時に再生",
    remove_media: "プロジェクトから削除",
    remove_media_used: "{x} はプロジェクト内で {n} か所で使われているため、削除できません。先に「ファイル」＞「アセットを置き換え…」で別のファイルに置き換えてから削除してください。",
    remove_media_confirm: "{x} をプロジェクトから削除しますか？\n\nファイルはプロジェクトフォルダーの「removed」フォルダーに移動します。戻すときはそこから元の場所に移してください。",
    fp_stops: "{x} はディスク挿入時に再生されますが、「再生終了後」が「停止」のため、再生後にディスクが止まります。続けてメニューを表示するには、プロパティの「再生終了後」でメニューを選んでください。",
    cmd_chapter_playlist: "新規チャプタープレイリスト…", cmd_add_audio_track: "音声トラックを追加…", cmd_add_subtitle_track: "字幕トラックを追加…",
    cmd_import_subtitles: "字幕を読み込み…", cmd_export_subtitles: "SubRip…", cmd_export_subtitles_script: "テキストスクリプト…", cmd_clear_chapters: "すべてのチャプターポイントを消去",
    cmd_set_poster: "再生ヘッドの位置の画をサムネイルにする", cmd_save_frame: "フレームをファイルとして保存",
    cmd_zoom_fit: "ウィンドウに合わせる", cmd_zoom_actual: "実際のサイズ", cmd_snap: "オブジェクトとセーフエリアにスナップ",
    cmd_show_guides: "ガイドを表示", cmd_lock_guides: "ガイドをロック", cmd_clear_guides: "ガイドを消去", cmd_new_guide: "新規ガイド…",
    cmd_snap_guides: "ガイドにスナップ", cmd_rotate_180: "180°", cmd_rotate_cw: "90°（時計回り）", cmd_rotate_ccw: "90°（反時計回り）",
    cmd_flip_h: "水平方向に反転", cmd_flip_v: "垂直方向に反転", cmd_tool_rotate: "回転ツール",
    tool_rotate: "回転：オブジェクトを中心のまわりにドラッグ（Shift：45° ずつ）", guides: "ガイド", new_guide: "新規ガイド",
    guide_horizontal: "水平ガイド", guide_vertical: "垂直ガイド", guide_position: "位置（ピクセル）",
    guide_hint: "ガイドはこのメニューでオブジェクトを配置するための線です。メニューと一緒に保存され、ディスクには出ません。ドラッグで移動、メニューの外へドラッグで削除します。",
    transform: "回転と反転", rotation: "回転（時計回りの角度）", flip: "反転", flip_none: "なし", flip_horizontal: "水平",
    flip_vertical: "垂直", flip_both: "両方", transform_thumb_hint: "ラベルや画像はハイライトと一緒に回ります。サムネイルはそのままです。",
    cmd_view_normal: "通常", cmd_view_selected: "選択", cmd_view_activated: "決定", cmd_exact_preview: "メニューをディスクと同じ画で表示",
    cmd_reset_workspace: "ワークスペースをリセット", cmd_reload: "再読み込み", cmd_full_screen: "フルスクリーンにする", cmd_minimize: "しまう", cmd_zoom_window: "拡大／縮小",
    cmd_help: "oncemore ヘルプ", help_search: "ヘルプを検索", help_none: "見つかりませんでした。",
    cmd_guide: "やりたいことから探す", gd_tab_tasks: "やりたいこと", gd_tab_chart: "ディスクの書き出し", gd_tasks_hint: "やりたいことを選ぶと、そのダイアログを開くか、その設定を表示して少しの間目立たせます。", gd_chart_hint: "作りたいものから矢印をたどります。右端の枠を押すと、フォーマットや出力先を選んだ状態でその画面を開きます。", gd_group_start: "はじめる", gd_group_chapters: "チャプター", gd_group_menus: "メニュー", gd_group_sound: "音声と字幕", gd_group_write: "チェックと書き出し", gd_out: "プロジェクトを書き出す", gd_burn_now: "今すぐディスクに焼く", gd_copies: "同じディスクを何枚も焼く", gd_web_folder: "ブラウザで開くフォルダー", gd_avchd: "SD カードや USB メモリー用の AVCHD", gd_avchd_card: "ターミナルで", gd_have_iso: "手元にある .iso ディスクイメージ", gd_one_disc: "1 枚だけ", gd_need_button: "先にボタンのあるメニューを作ってください。", gd_need_recording: "1 本の録画から作ったタイトルが必要です（スライドショーやクリップをつないだタイトルは使えません）。", gd_need_chapter_menu: "チャプターメニューのあるタイトルがまだありません。先に作ってください（メニュー › チャプターインデックスを作成…）。", gd_not_now: "今はできません。", gd_add_videos: "動画をプロジェクトに読み込みたい", gd_make_title: "動画からタイトルを作りたい", gd_slideshow: "写真でスライドショーを作りたい", gd_dvd_or_bd: "DVD ではなく Blu-ray にしたい（または DVD に戻したい）", gd_from_template: "プリセットやテンプレートから新しいプロジェクトを始めたい", gd_save_template: "このプロジェクトの形をテンプレートとして残したい", gd_import_template: "テンプレートからメニューや設定を取り込みたい", gd_chapter_here: "再生位置にチャプターを打ちたい", gd_chapters_names: "名前のリストからチャプターを作りたい（発表会、コンサート）", gd_chapters_jingle: "ジングルや曲が流れたところでチャプターを打ちたい", gd_chapters_scenes: "シーンチェンジでチャプターを打ちたい", gd_chapters_interval: "数分ごとにチャプターを打ちたい", gd_new_menu: "メニューを作りたい", gd_chapter_menu: "サムネイル付きのチャプターメニューを作りたい", gd_chapter_menu_settings: "タイトルのチャプターメニューを変えたい", gd_chapters_per_page: "チャプターメニュー 1 ページのチャプター数を変えたい", gd_thumb_disc: "サムネイルの位置を変えたい（ディスク全体）", gd_thumb_title: "サムネイルの位置を変えたい（タイトルのチャプターメニューだけ）", gd_open_chapter_menu: "チャプターメニューの仕上がりを見たい", gd_names_look: "名前のメニューの見た目を変えたい", gd_link_button: "ボタンをタイトル・チャプター・メニューにリンクしたい", gd_first_play: "ディスクを入れたときに再生するものを決めたい", gd_menu_template: "テンプレートからメニューを作りたい", gd_sound_track: "音声トラックを追加したい（別の言語、解説）", gd_subtitles: "字幕を付けたい", gd_preview: "画面上のリモコンでディスクを試したい", gd_check: "ビルドの前にプロジェクトと容量をチェックしたい", gd_write_out: "ディスクを書き出したい（DVD、Blu-ray、Web、MP4）", gd_burn_iso: "手元のディスクイメージを書き込みたい",
    cmd_check_updates: "アップデートを確認…", updates_text: "このアプリは oncemore {v} です。oncemore がインターネットに接続するのは、ここで確認を頼んだときと、下でオンにした場合の起動時の 1 回だけです。「確認」で GitHub に最新の版を問い合わせます。", open_releases: "リリースのページを開く",
    up_check: "確認", up_checking: "GitHub に問い合わせています…", up_latest: "oncemore {v} が最新です。", up_newer: "oncemore {v} が出ています（今は {c}）。",
    up_download: "ダウンロード", up_downloading: "{name} をダウンロードしています… {pct}", up_done: "ダウンロードして確認しました：{path}。oncemore を終了し、展開した Oncemore.app を「アプリケーション」に入れて古いものと置き換えてください。",
    up_reveal: "Finder で表示", up_no_mac: "更新するには：pip install --upgrade git+https://github.com/kajisho5/oncemore@v{v}", up_whats_new: "新機能",
    up_at_start: "起動時にアップデートを確認する", up_at_start_hint: "アプリの起動時に（1 日に 1 回まで）GitHub（api.github.com）に最新の版を問い合わせ、新しい版があるときだけお知らせします。あなたについての情報は、ふつうのダウンロードで送られるもの以外は送りません。",
    up_ask_title: "起動時にアップデートを確認しますか？", up_ask_text: "oncemore は、アプリを起動するたびに（1 日に 1 回まで）GitHub（api.github.com）に新しい版が出ていないか問い合わせることができます。インターネットに接続しますが、あなたについての情報は、ふつうのダウンロードで送られるもの以外は送りません。答えるまでは問い合わせません。あとから環境設定か「ヘルプ › アップデートを確認…」で変えられます。",
    up_ask_yes: "起動時に確認する", up_ask_no: "確認しない", up_available: "oncemore {v} が出ています", up_you_have: "お使いの版は {c} です。", up_later: "あとで", up_skip: "この版はスキップ", updates_heading: "アップデート",
    cmd_sponsor: "oncemore を支援（GitHub Sponsors）…", sponsor_text: "oncemore は無料です。役に立ったら GitHub Sponsors から開発を支援できます。",
    folder: "フォルダー", shadow_offset: "影の距離", outline_width: "境界線の幅",
    no_recent: "最近使用したプロジェクトはありません", folders: "フォルダー", fb_up: "1 つ上のフォルダー", fb_home: "ホーム", fb_empty: "フォルダーがありません。",
    fb_hint_open: "プロジェクトのフォルダーを選びます（◉ はプロジェクトのあるフォルダー）。プロジェクトのないフォルダーでは新しいプロジェクトを始めます。",
    fb_hint_new: "ここにプロジェクト専用のフォルダーを作ります（プロジェクトファイルと、読み込んだ素材が入ります）。",
    fb_hint_save_as: "プロジェクトと素材をここの新しいフォルダーにコピーし、以後はそちらで作業します（ビルド結果とキャッシュはコピーしません）。",
    cmd_burn_image: "ディスクイメージを書き込む…", fb_hint_burn: "前に作ったディスクイメージ（.iso）を選びます。そのまま書き込むので、ビルドはやり直しません。",
    fb_empty_iso: "フォルダーもディスクイメージもありません。", bi_dvd: "DVD-Video", bi_bluray: "Blu-ray", bi_other: "ディスクイメージ",
    m_print: "印刷用ファイル", cmd_print_jacket: "ケースのジャケット（PDF）", cmd_print_label: "ディスクのレーベル（PDF）",
    cmd_import_disc: "ディスクから読み込む…", dk_hint: "VIDEO_TS フォルダー、ディスクのフォルダー、または DVD イメージ（.iso）を選びます。チェックしたタイトルをチャプターごと media/ にコピーします。DVD にそのまま入る映像は、エンコードし直さずに使います。",
    dk_titles: "ディスクのタイトル", dk_none: "DVD-Video のフォルダーやイメージではありません。", dk_copying: "タイトルをコピーしています…", dk_ok: "読み込む",
    dk_title: "タイトル {n}：{len}、チャプター {ch} 個、{audio}", dk_done: "プロジェクトに追加しました", dk_as_is: "そのまま使います", dk_encoded: "エンコードします（{why}）",
    bi_go: "書き込む", bi_choose: "別のイメージを選ぶ", bi_burning: "書き込み中…（終わるとドライブがディスクを出します）",
    bi_done_1: "1 枚書き込みました", bi_done_n: "{n} 枚書き込みました", bi_failed: "書き込みに失敗しました", bi_again: "もう一度試す", bi_another: "もう 1 枚書き込む",
    bi_insert: "空のディスクをドライブに入れてから OK を押すと、次の 1 枚を書き込みます。",
    bi_verified: "書き込んだあと、ドライブがディスク全体を読み返し、イメージと一致しました。",
    bi_test: "テスト書き込み（レーザーを使わないので、何も書き込みません）", bi_testing: "テスト書き込み中…（レーザーは使いません）",
    bi_test_hint: "このディスク・ドライブ・速度で、書き込みを最後まで試します。DVD-R は試せますが、DVD+R と BD-R はたいてい試せず、ドライブがそう知らせます。Mac が必要です。",
    bi_test_done: "テスト書き込みが終わりました。この組み合わせで書き込めます。何も書き込んでいないので、ディスクは空のままです。",
    bi_also: "同時に書き込むドライブ", bi_auto: "空のディスクを入れたら、次の 1 枚を自動で書き込む", bi_copies: "枚数（ドライブごと）",
    start_at: "開始時刻", start_at_hint: "空欄ならすぐに始めます。時刻を入れると今日のその時刻（過ぎていれば明日）に始めます。それまでアプリを開いたままにしてください。Mac はスリープせず、キャンセルで待つのをやめます。",
    step_wait: "{i} まで待っています", step_wait_disc: "空のディスクを待っています",
    err_start_at: "開始時刻は 24 時間制の時と分で指定します（例：22:30）。", err_burn_test_mac: "テスト書き込みには Mac が必要です。",
    bp_no_writer: "ドライブが見つかりません。ドライブをつないで電源を入れるか、「ドライブ」に名前を入れてください。",
    bp_no_blank: "ドライブに空のディスクが入っていないか、書き込めないディスクです。新しい空のディスク（DVD-R／DVD+R、Blu-ray のイメージなら BD-R）を入れてください。",
    bp_too_small: "イメージがこのディスクに入りきりません。4.7 GB を超える DVD のイメージには 2 層のディスク（DVD+R DL）、25 GB を超える Blu-ray のイメージには BD-R DL が要ります。",
    bp_verify: "書き込みはしましたが、読み返すと内容が合いませんでした。そのディスクは使わず、別の空のディスク（できれば別のメーカー）で、速度を落として試してください。",
    bp_busy: "ドライブが使用中です。ドライブを使っているほかのアプリを閉じてから、もう一度試してください。",
    bp_burn_stopped: "書き込みを途中で止めました。このディスクは使えないかもしれません。プレーヤーで試して、再生できなければ新しい空のディスクにもう一度書き込んでください。",
    cancel_job: "キャンセル", cancelling: "止めています…", build_cancelled: "中止しました",
    cancel_confirm: "この処理を止めますか？ エンコードが済んだタイトルは残り、次に使われます。書きかけの出力は消します。",
    cancel_burn_confirm: "書き込みを止めますか？ 書きかけのディスクはおそらく使えなくなります。",
    job_ask_stop: "止める", job_ask_keep: "続ける",
    job_elapsed: "経過 {t}", job_left_min: "残り約{n}分", job_left_less: "残り1分未満",
    pause_job: "一時停止", resume_job: "再開", job_paused: "一時停止中",
    burn_no_pause: "ディスクへの書き込みは一時停止できません。書き込みを途中で止めるとディスクが使えなくなります。その前のビルドは一時停止できます。",
    err_pause_burn: "ディスクへの書き込みは一時停止できません。書き込みを途中で止めるとディスクが使えなくなります。",
    jobs_heading: "ビルドとトランスコード", enc_threads: "エンコードのスレッド数", enc_threads_unit: "（{n} のうち。空欄か 0 ですべて）",
    enc_threads_hint: "エンコードする ffmpeg ごとに（デコード、フィルター、エンコーダーを合わせて）この数までのスレッドを使います。長いビルドの間も Mac を使いやすくするためのものです。少ないほど時間がかかります。",
    low_priority: "優先度を下げる", low_priority_hint: "ビルドとトランスコードのプログラムを低い優先度で動かし、ほかの作業を優先させます。ジョブの途中でオンにするとすぐに効き、オフにすると次のプログラムから元に戻ります。ディスクへの書き込みの優先度は変えません。",
    no_space: "空き容量が足りません。{folder} のあるディスクに約{need}必要ですが、空きは{free}です。",
    bp_too_big: "イメージがその種類のディスクに入る大きさを超えています。タイトルを短くするかビットレートを下げて、小さくビルドしてください。",
    bp_other: "別の空のディスクで、速度を落として試してください。詳しい記録は burn.log にあります。",
    bi_hint: "書き込む前に空のディスク（Blu-ray のイメージなら BD）を入れてください。1 枚ごとに、同じイメージをもう 1 枚書き込めます。",
    id_taken: "ID が空か、すでに使われています。", export: "書き出し", exported_to: "プロジェクトのフォルダーに保存しました：",
    rendering_n: "{n} 件中 {i} 件目をレンダリング中：{t}…", rendered_n: "{n} 件のスライドショーをレンダリングしました。", this_title: "このタイトル",
    chapter_playlist_hint: "タイトルのチャプターを順に再生するプレイリストです（各チャプターが項目になり、並べ替えや削除ができます）。",
    export_subs_hint: "どのトラックを書き出しますか？ exports/ に保存します。", export_all_tracks: "すべて書き出す",
    fmt_srt: "SubRip（.srt）", fmt_script: "テキストスクリプト（.txt）", script_import: "字幕を読み込み（テキストスクリプト）",
    script_hint: "テキストスクリプトは字幕ごとに番号・開始と終了のタイムコード・テキストを並べたファイルです。見た目は字幕スタイルに従います。タイムコード hh;mm;ss;ff は NTSC のドロップフレームです。画像スクリプトではテキストの代わりにスクリプトと同じ場所の画像ファイル名を書きます（スクリプトと一緒に読み込んでください）。画像は自分の色のまま使われます。Display_Area・Directory 行、FAB 画像スクリプト（画像ごとに位置を持つ形式）、UTF-16 のファイルも読み込めます。",
    tc_absolute: "絶対：タイムコードがそのままタイトルの時間", tc_relative: "相対：基準", sub_offset: "オフセット",
    captions: "クローズドキャプション", cc_hint: "キャプションデコーダー付きのテレビやプレーヤー向けの Line 21 キャプション：.scc ファイルはそのまま、字幕ファイルはポップオン方式で送ります（1 行 32 文字、ラテン文字のみ）。DVD のみ。", cc_pal: "クローズドキャプション（Line 21）は NTSC のディスク用です。",
    sub_offset_hint: "各字幕の時間から引く値：素材自身のタイムコードの開始（例 01;00;00;00）",
    why_no_project: "先にプロジェクトを開いてください。", why_no_timeline: "先にタイムラインを開いてください（「タイムライン」タブ）。", why_slideshow: "スライドショーでは使えません（スライドがそのままチャプターになります）。",
    why_no_recording: "このタイムラインにはまだ動画がありません。", why_clips: "1 本の動画でできたタイムラインでのみ使えます（クリップをつないだものは対象外です）。", why_no_length: "動画を読み込んでいる途中です。",
    why_no_chapters: "このタイムラインには消去するチャプターポイントがありません。", why_no_titles: "プロジェクトにまだタイムラインがありません。", why_no_chaptered: "チャプターポイントのあるタイムラインがまだありません。", why_join: "先にプロジェクトパネルで動画を 2 つ以上選んでください（Cmd／Ctrl を押しながら、再生する順にクリック）。",
    cmd_chapter_names: "チャプター名を表示", chapter_label: "チャプター {n}",
    button_number: "番号", number_on_remote: "{n}（数字キー {k}）",
    button_number_hint: "ボタンの番号：リモコンの数字キーでこの番号のボタンを選びます。他のボタンの番号は詰めて付け直されます。",
    button_offset: "ボタン番号のオフセット", button_offset_hint: "数字キー用に各ボタンの番号へ足す値。10 なら最初のボタンは 11（チャプター番号と合わせるときなど）。リモコンの数字キーは 99 までなので、最後のボタンの番号が 99 を超えない値、つまり 99 から 1 ページのボタン数を引いた値までにしてください。",
    confirm_clear_chapters: "先頭以外のチャプターポイントをすべて削除しますか？",
    at_add_all: "すべて追加", at_stream_item: "{n}：{c}、{ch} ch", at_stream_used: "（追加済み）", at_stream_pick: "素材のストリーム…",
    sub_own_look: "見た目", sub_own_look_hint: "このトラックだけの文字サイズ・余白・配置。空欄はディスクの字幕の見た目に従います。", sub_align_disc: "ディスクの設定",
    uops: "無効にするリモコン操作", uops_all_titles: "すべてのタイトルに適用", uops_all_menus: "すべてのメニューに適用",
    uops_all_titles_ask: "すべてのタイトルで、無効にするリモコン操作をこれと同じにしますか？", uops_all_menus_ask: "すべてのメニューで、無効にするリモコン操作をこれと同じにしますか？", uops_hint_title: "このタイトルの再生中に視聴者ができない操作（注意書きを飛ばせないようにするなど）。プレーヤーはこれに従います（DVD：ユーザー操作、Blu-ray：UO マスク）。",
    uops_hint_menu: "このメニューの表示中に視聴者ができない操作。",
    uop_next: "次のチャプター", uop_prev: "前のチャプター", uop_fast_forward: "早送り", uop_rewind: "巻き戻し", uop_pause: "一時停止", uop_stop: "停止",
    uop_search: "数字キー（タイトル・チャプター・時間の検索）", uop_menu: "メニュー／ポップアップキー", uop_title: "タイトル／トップメニューキー", uop_audio: "音声の切り替え", uop_subtitle: "字幕の切り替え",
    // errors, check issues and navigation notes by their code (DECISIONS §189)
    err_project_not_found: "プロジェクトファイルがありません（{file}）。", err_bad_json: "プロジェクトファイルを読めません（{line} 行目 {column} 文字目）。",
    err_project_not_utf8: "プロジェクトファイルが UTF-8 の文字ではありません（{file}）。", err_project_unreadable: "プロジェクトファイルを開けません（{file}）。",
    err_schema_invalid: "プロジェクトに oncemore が使えない設定があります。", err_project_invalid: "プロジェクトに問題があります。",
    err_file_not_found: "ファイルが見つかりません（{file}）。", err_video_bitrate_range: "映像のビットレートは 1M から 8M までです。",
    err_web_audio_bitrate_range: "音声のビットレートは 64k から 320k までです。", err_page_no_buttons: "{n} ページ目にボタンがありません。",
    err_duplicate_id: "ID「{id}」が 2 か所で使われています。", err_chapters_order: "チャプターは前のチャプターより後ろに置いてください。",
    err_ac3_bitrate_range: "AC-3 のビットレートは 64k から 448k までです。", err_title_no_source: "タイトルに映像、スライドショー、クリップのどれかを入れてください。",
    err_lpcm_bits: "LPCM のビット数は auto、16、24 のどれかです。", err_lpcm_rate: "24 ビット LPCM の音声 {n} 本で {rate} Mbit/s になります。DVD の転送レートは 9.8 Mbit/s で、映像に少なくとも 1 Mbit/s 要ります。LPCM のビット数を 16 か自動にしてください。", err_dither: "ディザーは triangular、triangular_hp、shibata、none のどれかです。",
    err_out_before_in: "アウト点はイン点より後ろにしてください。", err_no_recording: "タイトル「{title}」にはまだ映像がありません。映像を追加してください。",
    err_one_default_audio: "最初に流れる音声トラックは 1 つだけです。", err_keys_and_more: "キーフレームで動きとフェードを指定しているときは、ほかのアニメーションの設定を外してください。", err_keys_too_few: "キーフレームは動き始めの位置と行き先の位置の 2 つ以上が必要です。", err_keys_order: "キーフレームの時刻は 1 つ前のキーフレームより後にしてください。", err_transition_both: "ボタンのトランジションは動画ファイルか、ここで作るトランジションのどちらか 1 つにしてください。", err_too_many_audio_tracks: "このタイトルの音声トラックは {n} 本です。このディスクでは 1 タイトル {max} 本までです。", err_too_many_angles: "このタイトルには元の映像のほかにアングルが {n} 個あります。このディスクでは 1 タイトル {max} 個までです。減らしてください。", err_bd_angles_popup: "アングルのある Blu-ray のタイトルにはポップアップメニュー（{menu}）を付けられません。タイトルのメニューキーのメニューかアングルを外してください。", err_one_default_subtitle: "最初に出る字幕トラックは 1 つだけです。",
    err_captions_ntsc: "クローズドキャプション（ライン 21）は NTSC のディスク用です。", err_pulldown_ntsc: "3:2 プルダウンは NTSC のディスク用です。",
    err_end_before_start: "終わりは始まりより後ろにしてください。", err_all_buttons_hidden: "ボタンがすべて隠れています。メニューには 1 つ以上のボタンが必要です。",
    err_y_too_low: "位置が下すぎます。{max} より上にしてください（{standard} の画面の下端）。", err_no_button_here: "このメニューにボタン「{id}」はありません。",
    err_subtitle_margin: "字幕の下の余白は画面の高さ（{h}）より小さくしてください。行が画面の外に出てしまいます。", err_dvd_menu_too_long: "DVD のメニューとリンクの切り替え映像は 1800 秒までです（「{menu}」、{seconds} 秒）。すべてが 1 GiB 未満の 1 つのファイルに入るためです。Blu-ray ならもっと長くできます。", err_playlist_empty: "プレイリストには 1 つ以上の項目が必要です。",
    err_no_title: "タイトル「{id}」はありません。", err_no_menu: "メニュー「{id}」はありません。", err_no_playlist: "プレイリスト「{id}」はありません。",
    err_no_script: "スクリプト「{id}」はありません。", err_menu_no_button: "メニュー「{menu}」にボタン「{button}」はありません。",
    err_few_chapters: "タイトル「{title}」のチャプターは {n} 個だけです。", err_no_audio_stream: "音声トラック {n} はありません（タイトルの音声は {have} 本です）。",
    err_no_subtitle_stream: "字幕トラック {n} はありません（タイトルの字幕は {have} 本です）。", err_resume_menu_only: "「続きから再生」はメニューのボタンでだけ使えます。",
    err_lastmenu_no_menu: "「前のメニューに戻る」にはメニューが必要です。",
    err_no_video: "このファイルには映像がありません。", err_no_duration: "このファイルの長さを読み取れません。",
    err_chapter_past_end: "{at} 秒のチャプターが映像の終わり（{end} 秒）より後ろにあります。", err_button_past_end: "ボタンが映像の終わり（{end} 秒）より後の {at} 秒に出ます。",
    err_no_audio: "このファイルには音声がありません。", err_not_video: "長さを読み取れる動画を選んでください。",
    err_subtitle_colours: "字幕の色が {n} 色あります。DVD のタイトルで使えるのは 16 色までです。色を減らしてください。",
    err_media_check: "素材のファイルに問題があります。", err_menu_check: "メニューに問題があります。",
    err_buttons_overlap: "メニュー「{menu}」のボタン「{a}」と「{b}」が重なっています。離してください。",
    err_menus_too_big: "メニューとリンクのトランジションが {mib} MiB あります。DVD に入るのは {max} MiB までです。",
    err_menus_too_big_hint: "動くメニュー（背景の動画や入ってくるオブジェクト）を短くするか、長い音楽は静止画のメニューに付けてください。",
    err_subtitle_too_big: "{at} の字幕は大きすぎて、ディスクに入れられません。",
    err_subtitle_too_big_hint: "字幕の文字を小さくするか、その字幕を短くしてください。",
    err_disc_too_full: "ディスクの中身が {gib} GB あり、{target}（{max} GB）に入りません。", err_disc_too_full_hint: "映像のビットレートを下げるか、タイトルを短くするか、容量の大きいディスクにしてください。",
    err_image_too_big: "ディスクイメージが {gib} GB あり、{target} に入りません。",
    err_image_busy: "{name} は、別のウインドウかコマンドラインで書き出し中です。終わるまで待ってください。",
    err_disk_full: "ディスクの空きがありません（{tool} が書き出せませんでした）。", err_disk_full_hint: "ディスクの空きを作ってから（出力フォルダー、メディアキャッシュ、一時フォルダーがそのディスクにあります）、もう一度ビルドしてください。",
    err_file_missing: "ファイルが見つかりません（{path}）。", err_file_missing_hint: "ファイルを元の場所に戻すか、選び直してから、もう一度ビルドしてください。",
    err_file_denied: "{path} を読み書きする権限がありません。",
    err_too_many_chapters: "このタイトルのチャプターは {n} 個です。このディスクでは 1 タイトル {max} 個までです（Blu-ray は 999 個）。", err_too_many_titles: "プロジェクトのタイトルは {n} 個です。このディスクでは {max} 個までです（Blu-ray は 999 個）。",
    err_folder_read_only: "{path} に書き込めません。このフォルダは読み出し専用です。", err_folder_read_only_hint: "書き込めるフォルダを出力先に選ぶか、このフォルダのアクセス権を変えてから、もう一度ビルドしてください。",
    err_library_failed: "ディスクの書き出しが {library} で失敗しました（{detail}）。",
    err_burn_failed: "ディスクへの書き込みに失敗しました。",
    err_not_fit_full: "ディスクに入りません。音声、メニュー、ビットレートを決めたタイトルだけでディスクがいっぱいです。タイトルを短くするか、容量の大きいディスクにしてください。",
    warn_low_rate: "映像の平均ビットレートは {rate} Mbit/s です（1 枚に {hours} 時間分の映像）。{min} Mbit/s を下回ると、動きの速い場面がテレビでブロック状に崩れて見えることがあります。きれいに残すには、2 枚のディスクに分けてください。",
    warn_low_rate_bigger: "映像の平均ビットレートは {rate} Mbit/s です（1 枚に {hours} 時間分の映像）。{min} Mbit/s を下回ると、動きの速い場面がテレビでブロック状に崩れて見えることがあります。きれいに残すには、{bigger} のディスクを使うか、2 枚のディスクに分けてください。",
    warn_sound_limited: "タイトル「{title}」：ラウドネスをそろえたあとに {gain} dB 上げるとピークがフルスケールを超えるため、リミッターで -1 dBFS より下に抑えます（いちばん大きな部分は少し小さくなります）。抑えずに大きくするには、ラウドネスの値を上げてください。",
    warn_sound_none: "タイトル「{title}」には音声がないため、音声の設定（{keys}）は効きません。", warn_title_very_short: "タイトル「{title}」は {seconds} 秒しかないため、見る間もなく終わります。", warn_sound_only_black: "タイトル「{title}」は音声だけで映像がないため、黒い画面になります。静止画を付けるか、スライドショーにしてください。", warn_surround_to_stereo: "タイトル「{title}」はサラウンドの音声（{n} チャンネル）ですが、ステレオにまとめられます。サラウンドのままにするにはチャンネルで「5.1ch サラウンド」を、ステレオでよければ「ステレオ」を選んでください。",
    warn_sound_shifted_out: "タイトル「{title}」：{ms} ミリ秒のずれで音がタイトルの外に出るため、音声がありません。",
    warn_lpcm_rate_16: "タイトル「{title}」：LPCM を 24 ビットにすると DVD の転送レートのうち映像に残る分が足りないため、16 ビットで書き込みます（ディザーをかけます）。",
    warn_lpcm_fit_16: "タイトル「{title}」：LPCM を 24 ビットにするとディスクに収まらないため、16 ビットで書き込みます（ディザーをかけます）。",
    err_not_fit: "ディスクに入りません。{minutes} 分の映像には {rate} Mbit/s しか使えず、最低の {min} Mbit/s に足りません。タイトルを短くするか、容量の大きいディスクにしてください。",
    err_estimate_too_big: "ディスクの中身が約 {gib} GB になり、入る量（{max} GB）を超えます。",
    split_disc: "2 枚のディスクに分ける…", split_disc_hint: "このプロジェクトのフォルダの隣に新しいプロジェクトを 2 つ作り、それぞれ 1 枚に入るようにタイトルを分けます",
    split_ask: "このプロジェクトのフォルダの隣に、新しいプロジェクトを 2 つ書き出します（フォルダ名の後ろに -disc1 と -disc2）。タイトルは、どちらも 1 枚に入り、いちばん均等になるところで分けます。このプロジェクト自体は変わりません。もう 1 枚のほうに移った内容へ進むボタンや「再生終了後」の設定は、その代わりに短いお知らせのメニューを開きます。",
    split_next: "Disc 2 に続きます", split_prev: "Disc 1 からの続きです", split_back: "戻る",
    split_go: "分ける", split_working: "分けています…", split_done: "プロジェクトを 2 枚のディスクに分けました",
    split_disc_n: "Disc {n}", split_open: "Disc {n} を開く", split_nothing: "何も書き出していません。プロジェクトはそのままです。",
    split_where_title: "タイトル「{title}」の後ろで分けました。", split_where_chapter: "タイトル「{title}」をチャプター（{time}）の位置で分けました。",
    err_split_not_dvd: "2 枚に分けられるのは DVD のプロジェクトだけです。Blu-ray には DVD の約 5 倍入ります。",
    err_split_scripts: "ナビゲーションスクリプトがあり、どちらのディスクへ飛ぶかわからないため、分けられません。",
    err_split_empty: "タイトル「{title}」にまだ映像がありません。",
    err_split_no_cut: "分けられる位置がありません。チャプターで分けられないタイトルが 1 つだけか、プレイリストがディスクの前と後ろのタイトルを両方含んでいます。",
    err_split_no_fit: "どこで分けても、どちらかが 1 枚に入りません。",
    err_split_fits: "このままで 1 枚に十分な画質で入るため、分けません。",
    err_split_exists: "{folder} がすでにあります。先に移動するか名前を変えてください。",
    err_split_invalid: "Disc {side} がプロジェクトのチェックを通りません（{detail}）。",
    err_title_no_video: "タイトル「{title}」のファイルに映像がありません。", err_cannot_read: "{file} を読み取れません。",
    err_sound_copied: "音声をそのままコピーするので（「AC-3 をそのままコピー」または DTS）、ずらしたり音量を変えたりできません。", err_burn_speed: "書き込み速度は「最大」か 1〜16 です。", err_cannot_link: "このファイルはリンクできません。読み込んでください（コピーされます）。", err_no_such_title: "プロジェクトにタイトル「{title}」はありません。",
    audio_delay: "音声のずれ（ミリ秒）", audio_gain: "音量（dB）", loudness: "ラウドネス", loudness_off: "録音のまま", loudness_23: "-23 LUFS（放送・ディスク向け）", loudness_16: "-16 LUFS（大きめ、Web 向け）",
    disc_audio_codec: "タイトルの音声形式", disc_audio_loud: "タイトルのラウドネス", disc_audio_hint: "タイトル側で指定していないすべてのタイトルに使います。そのままコピーする音声は元のまま、5.1ch のタイトルは AC-3 のままです。", disc_audio_codec_own: "ディスクの設定（{c}）", disc_audio_loud_own: "ディスクの設定（{l} LUFS）",
    sound_hint: "音が映像とずれている録画や、メニューの音楽より小さすぎる録画に使います。ずれは正の値で音を遅らせ、負の値で早めます（ミリ秒。範囲はありませんが、タイトルの長さ以上ずらすと音がなくなり、ビルドがそう伝えます）。映像、チャプター、字幕の時刻は変わりません。ラウドネスはタイトルの音を測ってからその大きさにそろえます（-70〜-5 LUFS、空欄はオフ）。音量はそのあとに足します（-144〜144 dB。±20 を超えることはまずありません）。",
    lpcm_bits: "LPCM のビット数", lpcm_bits_auto: "自動（24 ビットの素材は、ディスクが対応していれば 24 ビットのまま）", bits_16: "16 ビット", bits_24: "24 ビット",
    dither: "ディザー", dither_triangular: "三角分布（標準）", dither_triangular_hp: "三角分布・高域寄り", dither_shibata: "Shibata（ノイズシェーピング）", dither_none: "なし（丸めるだけ）",
    lpcm_hint: "Blu-ray でも DVD でも、24 ビットの音を 24 ビットのまま書き込みます。ビット数を減らすときはディザーをかけます。16 ビットの素材に手を加えないときは、そのまま書き込みます。",
    sound_copied_hint: "音声をそのままコピーするので（「AC-3 をそのままコピー」または DTS）、ずれ・音量・ラウドネスは変えられません。",
    tone_map: "HDR を SDR に変換（トーンマッピング）", tone_map_hint: "スマートフォンの HDR 動画（HLG・PQ）は、変換しないと DVD や Blu-ray で白っぽく色あせて見えます。オンのままにしてください。HDR でない動画には何もしません。",
    output_folder: "出力フォルダー", output_folder_hint: "ビルドがディスクイメージ、ディスクのフォルダー、Web 版、MP4 を書き出す場所です。プロジェクト内のフォルダー名か、フルパスで指定します。空欄は output。",
    burn_speed: "書き込み速度", burn_speed_hint: "安い空ディスクでは、速度を落とすほうが失敗しにくくなります。「自動」はドライブに任せます。ドライブは指定に関係なく、出せる速度までしか出しません。プロジェクトでは 1 以上の整数を指定できます。", speed_auto: "自動", speed_max: "最大",
    format_mp4: "共有用 MP4", mp4_note: "タイトルを MP4（H.264・AAC、Web 版と同じ大きさと画質）にし、チャプターも入れます。送ったりネットに載せたりする用です。音声はタイトルごとに 1 本で、メニューと字幕は入りません。", mp4_titles: "タイトルごとに 1 本の MP4", mp4_joined: "公演全体を 1 本の MP4 に（タイトルとチャプターごとにチャプター）",
    cmd_link_files: "録画をリンク…", link_ok: "リンク", link_warn: "ファイルは今の場所に置いたままで、プロジェクトにはコピーしません。その場所から動かさないでください。プロジェクトのフォルダーをコピーしたり別の Mac で開いたりしても、このファイルは付いていきません（そのときは「アセットを探す」で指定し直します）。", linked_hint: "リンク：ファイルはプロジェクトの外にあります",
    err_font_not_found: "フォント {font} が見つかりません。", err_font_lacks: "フォント {font} には次の文字がありません（{chars}）。",
    err_disc_not_found: "{path} が見つかりません。", err_disc_no_video_ts: "DVD-Video のディスクではありません。VIDEO_TS フォルダー、ディスクのフォルダー、または DVD イメージ（.iso）を選んでください。",
    err_disc_no_iso9660: "このイメージには ISO 9660 のフォルダーがありません。Finder で開き、表示されたディスクの VIDEO_TS フォルダーを選んでください。",
    err_disc_bad_ifo: "ディスクの IFO ファイルを読めません。", err_disc_no_titles: "ディスクにタイトルがありません。", err_disc_no_title: "ディスクにタイトル {n} はありません（{count} 個です）。",
    err_font_lacks_hint: "このままでは空の四角で表示されます。これらの文字があるフォントを選んでください。",
    err_no_font: "メニューの文字に使えるフォントが見つかりません。", err_no_font_hint: "ディスクのフォントにフォントファイル（.ttf / .otf / .ttc）を選んでください。",
    err_no_font_draws: "次の文字を描けるフォントがありません（{chars}）。", err_no_font_draws_hint: "これらの文字があるフォントを入れるか、ディスクのフォントを選んでください。絵文字は使えません。",
    err_menu_emoji: "メニューのフォントでは絵文字（{chars}）を描けません（{where}）。", err_menu_emoji_hint: "絵文字を消してください。メニューの文字は 1 つのフォントで描くため、絵文字は描けません。",
    err_image_transparent: "メニュー「{menu}」のボタン「{button}」の画像が全部透明です。ハイライトを枠にしてください。",
    err_image_off_menu: "メニュー「{menu}」のボタン「{button}」の画像が画面からはみ出しています。小さくするか動かしてください。",
    err_label_off_menu: "メニュー「{menu}」のボタン「{button}」の文字が空か、画面の外にあります。",
    err_tools_missing: "oncemore に必要なプログラムがありません（{tools}）。", err_tools_missing_hint: "次のコマンドでインストールしてください。{install}",
    err_tool_cannot_run: "{tool} を実行できません。", err_tool_failed: "{tool} が失敗しました。理由は下のログにあります。",
    err_busy: "ビルドが動いています。", err_busy_burn: "ディスクへの書き込みが動いています。", err_busy_transcode: "トランスコードが動いています。", err_busy_slideshows: "スライドショーを書き出しています。", err_busy_build_burn: "ビルドとディスクへの書き込みが動いています。", err_wait_job: "ビルドか変換が終わるまで待ってください。",
    queue: "キュー", queue_add: "キューに追加", queue_add_hint: "キューのビルドは 1 つずつ順に動きます。どのビルドも、順番が来たときに保存されているプロジェクトから作ります。ディスクへの書き込みはキューに入れられません。イメージを作ってから書き込んでください。",
    queue_other: "ほかのプロジェクトを追加…", queue_clear: "終わったものを消す", queue_empty: "キューで待っているビルドはありません。", queue_up: "前へ", queue_down: "後ろへ", queue_remove: "キューから外す",
    queue_waiting: "待機中", queue_running: "ビルド中", queue_done: "完了", queue_failed: "失敗", queue_cancelled: "中止", queue_iso: "イメージ", queue_folder: "フォルダー", queue_fast: "高速エンコード",
    cmd_queue: "プロジェクトをキューに追加…", fb_hint_queue: "プロジェクトのフォルダー（◉）を選びます。そのプロジェクトのオーサリングモードで、その出力フォルダーに、ビルドで選んだとおりイメージかフォルダーとして作ります。",
    busy_queue: "キューのプロジェクトをビルド中", ended_queue_ok: "キューのビルドが 1 つ終わりました", ended_queue_fail: "キューのビルドが 1 つ失敗しました",
    err_queue_no_project: "{folder} にはプロジェクトがありません。", err_queue_burn: "ディスクへの書き込みはキューに入れられません。イメージを作ってから書き込んでください。", err_queue_full: "キューに入れられるビルドは {n} 個までです。",
    err_queue_gone: "そのビルドはもうキューにありません。", err_queue_not_waiting: "動かせるのは待機中のビルドだけです。", err_queue_running: "動いているビルドは外せません。キャンセルしてください。", err_queue_not_running: "そのビルドは動いていません。",
    err_project_exists: "このフォルダーにはもうプロジェクトがあります。", err_internal: "oncemore の中で問題が起きました（{detail}）。",
    err_forbidden: "この操作はできません（{detail}）。", err_bad_request: "要求の内容が正しくありません（{detail}）。",
    err_not_found: "見つかりません（{file}）。", err_no_endpoint: "このバージョンにない機能が呼ばれました。",
    err_nav_menu_unreached: "メニュー「{menu}」に行く方法がありません。ボタン、「再生終了後」、リモコンのキーのどれもここに来ません。",
    err_nav_menu_stuck: "メニュー「{menu}」には出ていくボタンも時間切れもありません。",
    err_nav_menu_loops: "メニュー「{menu}」はずっと繰り返すので、「再生終了後」は使われません（繰り返す回数を決めてください）。",
    err_nav_title_unreached: "タイトル「{title}」を再生する方法がありません。ボタン、プレイリスト、「再生終了後」のどれもこのタイトルを再生しません。",
    err_nav_stops_after: "タイトル「{title}」の後で再生が止まります（戻るメニューを選べます）。",
    err_nav_playlist_unreached: "プレイリスト「{playlist}」を始めるボタン、「再生終了後」、リモコンのキーがありません。",
    err_schema_type: "{want}にしてください（今は{got}です）。", err_schema_enum: "{list} のどれかにしてください。",
    err_schema_min: "{n} 以上にしてください。", err_schema_max: "{n} 以下にしてください。",
    err_schema_min_len: "{n} 文字以上にしてください。", err_schema_max_len: "{n} 文字以内にしてください。",
    err_schema_min_items: "{n} 個以上必要です。", err_schema_max_items: "{n} 個までです。",
    err_schema_required: "「{key}」がありません。", err_schema_unknown: "oncemore が知らない設定です。",
    err_schema_pattern: "{value} は書き方が違います。", err_schema_nan: "数にしてください。",
    err_type_string: "文字", err_type_integer: "整数", err_type_number: "数", err_type_boolean: "オンかオフ",
    err_type_array: "リスト", err_type_object: "設定のまとまり", err_type_null: "空",
    err_path_sep: "の", err_at_title: "タイトル「{x}」", err_at_menu: "メニュー「{x}」", err_at_playlist: "プレイリスト「{x}」", err_at_disc: "ディスク",
    err_f_source: "映像", err_f_chapters: "チャプター {n}", err_f_buttons: "ボタン「{n}」", err_f_audio_tracks: "音声トラック {n}",
    err_f_subtitles: "字幕トラック {n}", err_f_clips: "クリップ {n}", err_f_angles: "アングル {n}", err_f_audio: "音声",
    err_f_background: "背景", err_f_background_video: "背景の動画", err_f_video_bitrate: "映像のビットレート",
    err_f_texts: "テキスト {n}", err_f_items: "項目 {n}", err_f_font: "フォント", err_f_fade_in: "フェードイン", err_f_fade_out: "フェードアウト",
    err_f_loop_point: "ループ位置", err_f_default_button: "最初に選ばれるボタン", err_f_end_action: "再生終了後",
    err_f_action: "リンク先", err_f_layer_break: "レイヤーブレイク", err_f_first_play: "ディスク挿入時の再生",
    cm_menu_name: "チャプター（{t}）", cm_back_to: "BACK ボタンのリンク先", iso_builtin: "内蔵",
    cm_goto_on: "オン：設定へ…", cm_goto_off: "オフ：設定へ…", cm_goto_hint: "このタイトルのチャプターメニューの設定（下のほう）へ移ります。", cm_open: "メニューを開く",
    sim_inserting: "ディスクを入れています（プロジェクトを読み込み中）…", sim_drawing_menu: "メニュー「{m}」を描いています…", sim_loading_picture: "画面を読み込んでいます…", sim_busy_secs: "{s} 秒", simlog_fp: "ディスク挿入時 → {a}", simlog_timeout: "メニュー「{m}」がタイムアウト", simlog_resume: "再生再開 → {x}", simlog_script: "スクリプト {s}", simlog_override: "再生終了後（上書き）→ {a}", sim_pressing: "キーの操作を待っています…",
    simlog_not_allowed: "ここでは {k} キーを使えません", simlog_no_button: "ボタン {n} はありません", simlog_at: "{s} 秒、チャプター {n}", simlog_chapter: "チャプター {n}", simlog_button: "ボタン {b} → {a}",
    menu_key_edge: "メニューキー", edge_chapter: "チャプター {n}", edge_chapters: "チャプター {a}〜{b}", edge_after: "{n} 回再生後", edge_override: "再生終了後（{m} › {b} から）",
    no_titles_media: "タイトルがまだありません。この一覧の動画を選んで、{props}の「{add}」を押してください。",
    cmd_assistant: "アシスタント", as_name: "アシスタント", as_more: "もっと見る", as_less: "閉じる", as_off: "アシスタントをしまう（「ヘルプ」＞「アシスタント」で戻せます）",
    as_ready: "直すところはありません。「もっと見る」で、見る人から見た流れとよくある質問を確かめられます。", as_more_problems: "ほか {n} 件", as_see: "その画面を開く",
    as_story: "見る人から見た流れ", as_tasks: "この画面でよくすること", as_ask: "質問を探す", as_flow: "図で見る",
    as_how_in: "ディスクを入れると", as_how_end: "終わると", as_how_press: "「{b}」を押すと", as_how_pick: "チャプターを選ぶと", as_colon: "：",
    og_pages: "このメニューのページ",
    og_menus: "メニュー",
    og_auto: "自動で作るチャプターメニュー",
    og_titles: "タイトル",
    og_chapters: "チャプター",
    og_other: "その他",
    og_buttons: "メニュー（ボタンを選んだ状態で開く）",
    names_menu: "名前のメニュー",
    link_none: "行き先がまだありません。押すとディスクが止まります。ここで行き先を選んでください。",
    as_new_button: "メニュー「{m}」に、行き先を決めていないボタンがあります。押すとディスクが止まります。",
    ch_pictures_gone: "メニューにあったこのチャプターの画像ボタン {n} 個も消しました（編集 > 取り消し で戻せます）。", bg_video_off: "画像が見えるように、背景の動画を外しました。",
    slot_offer: "タイトル「{t}」に動画がまだ入っていません。この動画を入れますか？（キャンセルすると新しいタイトルを作ります）", menu_end_unset: "まだ選んでいません。このままだと、ここでディスクが止まります。",
    as_fix_first: "最初に再生する", as_tip_first: "ディスクを入れると「{t}」を再生し、その後は今までどおり進みます", as_did_first: "ディスクを入れると「{t}」を再生します。",
    as_fix_after: "「{x}」の後に再生する", as_tip_after: "「{x}」が終わると「{t}」を再生し、その後は今までどおり進みます", as_did_after: "「{m}」の後に「{t}」を再生します。", as_idle: "（操作しないと：{x}）",
    as_fix_link: "行き先を選ぶ",
    as_tip_link: "メニューと行き先の一覧を開きます",
    auto_menu_hint: "「{t}」のチャプターからアプリが自動で作るメニューです。チャプターを変えると作り直します。名前は画面の文字をクリックすると変えられます。ボタンを 1 つずつ動かしたいときは、通常のメニューに変換してください。",
    cm_open_settings: "チャプターメニューの設定を開く",
    cm_stop_making: "自動で作るのをやめる…",
    cm_stop_ask: "「{t}」のチャプターメニューを作るのをやめますか？チャプターは残ります。",
    disc_settings_row: "ディスクの設定",
    dir_up: "上",
    dir_down: "下",
    dir_left: "左",
    dir_right: "右",
    menu_none_open: "メニュー（未選択）",
    choose_link: "行き先を選ぶ…",
    ctx_add_button: "ボタンを追加",
    checking_wait: "プロジェクトをチェックしています。長い動画があると時間がかかります。",
    pic_all: "全部のサムネイルの位置…", pic_all_hint: "場面を選んでいないチャプターのサムネイルを、始まりの何秒後にするかをまとめて決めます", del_chapter: "チャプター {n} を削除", poster_lost: "チャプター {n} のサムネイルは、隣のチャプターの場面になるので自動に戻しました。", names_stale: "名前のメニューが、今のチャプターと合っていません。", names_remake: "今のチャプターから作り直す", names_remake_hint: "メニューの名前を今のチャプターに合わせます。見た目と、自分で足したものは残ります。", names_remade: "名前のメニューを、今のチャプターから作り直しました。",
    chapter_not_in_names: "追加したチャプターは、名前のメニュー「{m}」には入っていません。そのメニューにボタンを足すか、メニューを作り直してください。",
    copy_same_link: "複製したボタンの行き先は、元のボタンと同じです。プロパティで変えられます。",
    gd_after_end: "動画が終わったあとの動きを決める",
    cm_edit_pic: "サムネイルの場面",
    pic_step_frame: "1 コマ動かす",
    pic_step_second: "{n} 秒動かす",
    pic_play_hint: "ここから再生。もう一度押すと、見えている場面をサムネイルにします", pic_time_hint: "サムネイルの時刻（タイトルの中の時刻）。1:23:45 のように入力できます", pic_auto: "自動に戻す",
    sim_video: "動画を再生",
    sim_from_menu: "「{m}」から始める", sim_idle: "操作しないと、あと {s} 秒で「{a}」へ進みます", sim_quiet: "動く背景と音楽は、ここでは再生しません。ディスクには入ります。",
    sim_no_sound: "ここで鳴るのは動画そのものの音です。ディスクでは、選んだ音声トラックが鳴ります。", sim_no_subs: "字幕はここでは表示しません。ディスクでは表示されます。",
    sim_sound_only: "音はここでは鳴りません。音が終わる時間になると次へ進みます。", sim_held: "ディスクと同じように、▶ か ⏭ を押すまでこの写真で止まります。", sim_muted: "音なしで再生中です。▶ を押すと音が出ます。", sim_still: "いまの画は、チャプターの始まりの静止画です。暗転から始まるチャプターは黒く見えます。▶ で動画を再生します。",
    ch_offer_name: "チャプター {n} の名前とサムネイルを決める…",
    ch_show_time: "タイトルのこの場面を表示", ch_poster_auto: "サムネイルを自動に戻す", ch_first_stays: "最初のチャプターはタイトルの先頭なので、削除できません。",
    cm_edit_word: "文字を編集",
    cm_page_prev: "前のページ",
    cm_page_next: "次のページ",
    as_lost_chapters: "チャプターメニュー「{m}」を開く方法がありません。どこからもつながっていません。", as_lost_menu: "メニュー「{m}」を開く方法がありません。どこからもつながっていません。",
    as_two_lists: "「{t}」のチャプターを選ぶメニューが 2 つあります。「{a}」（名前）と「{b}」（画像付き）です。1 つで足ります。",
    as_fix_button: "「{m}」にボタンを追加", as_fix_menu_key: "メニューキーで開く", as_fix_pictures: "画像付きだけにする", as_fix_names: "名前だけにする", as_fix_drop: "使わない",
    as_tip_button: "「{m}」に、これを開くボタンを置きます。好きな場所にドラッグできます。", as_tip_menu_key: "「{t}」の再生中に、リモコンのメニューキーで開くようにします。",
    as_tip_pictures: "メニュー「{n}」とそのページを消し、そこへのリンクは画像付きのメニューを開くようにします。チャプターと名前は残ります。",
    as_tip_names: "画像付きのメニューをやめ、そこへのリンクは「{n}」を開くようにします。チャプターと名前は残ります。", as_tip_drop: "このメニューをディスクに入れません。チャプターは残ります。",
    as_and_more: "{l} …（全 {n} 個）", as_dark: "「{t}」のチャプター {l} は、メニューの画像が真っ黒です。", as_fix_brighten: "明るい場面を選ぶ", as_tip_brighten: "それぞれのチャプターで、最初に明るくなる場面をサムネイルにします。あとから 1 つずつ変えられます。",
    as_did_brighten: "チャプター {n} 個に、明るい場面を選びました。", as_no_bright: "これらのチャプターの始めのほうに、明るい場面が見つかりませんでした。", as_busy: "動画の中を探しています…",
    as_stale: "「{m}」のチャプター {l} が、今の内容と違います。メニューを作ったあとに、名前かサムネイルが変わりました。", as_stale_pic: "「{m}」のチャプター {l} の画像が、選んだサムネイルと違います。",
    as_fix_refresh: "今の内容にそろえる", as_tip_refresh: "チャプターの名前とサムネイルをボタンに入れ直します。位置と見た目は変わりません。", as_did_refresh: "ボタン {n} 個を、チャプターの今の内容にそろえました。",
    as_fix_leave: "このままにする", as_tip_leave: "変わるまで、もう知らせません",
    pic_bright: "次の明るい場面", pic_bright_hint: "このチャプターの中で、次に明るくなる場面へ進みます", pic_bright_none: "この先に明るい場面はありません",
    as_btn_chapters: "チャプター", as_did_button: "「{m}」にボタンを追加しました。好きな場所にドラッグしてください。", as_did_key: "「{t}」の再生中に、メニューキーでチャプターメニューが開くようにしました。",
    as_did_pictures: "「{m}」を消し、画像付きのメニューに置き換えました。", as_did_names: "画像付きのメニューをやめ、「{m}」に置き換えました。", as_did_drop: "「{m}」をディスクから外しました。",
    flow_n_pages: "{n} ページ", flow_pages: "メニューをページごとに表示", flow_n_links: "リンク {n} 本",
    next_title: "次は動画からタイトルを作ります。", next_chapters: "次は「{t}」のチャプターです。見たい場面にすぐ移れるようになります。", next_skip: "チャプターなし",
    next_check: "次はビルドの前にプロジェクトをチェックします。", next_build: "チェックが済みました。次はビルドです。", next_hide: "このヒントを隠す",
    drive_looking: "ドライブを探しています…", drive_first: "最初のドライブ", drive_none: "ドライブが見つかりません（最初のドライブ）", drive_other: "その他（デバイス名を入力）…", drive_rescan: "ドライブを探し直す", drive_device: "デバイス名",
    // (§330–§335)
    id_empty: "ID は空にできません。", id_chars: "ID に使えるのは英字 A–Z、数字、- と _ だけで、100 文字までです（たとえば {x}）。", id_used: "ID {x} はすでに使われています。",
    cm_page_format_bad: "{…} に入れられるのは {p} と {pages} だけです。元のままにしました。", label_empty: "ディスクのラベルは空にできません。元のままにしました。",
    confirm_del_cue: "字幕 {n}（{x}）を削除しますか？\n\nファイルはすぐに書き換わり、「取り消す」では戻せません。",
    fx_stop: "次のものは「停止」に変わります：{where}。", fx_playlists_gone: "次のプレイリストは空になるため削除されます：{where}。", fx_end_of: "{x} の終了時", fx_title_button: "タイトル「{title}」の上のボタン「{button}」", fx_script: "スクリプト「{id}」",
    fx_from_start: "次のものはこのタイトルのチャプターを再生していて、タイトルの先頭から再生するように変わります：{where}。",
    fx_transitions: "切り替え効果", fx_seconds: "各画像の秒数", fx_pan_zoom: "パン・ズーム",
    confirm_manual: "手動送りでは「次へ」か「再生」まで画像を止めて見せるため、スライドショーの{what}はなくなります。続けますか？（「編集」＞「取り消す」で戻せます）",
    np_empty_hint: "何も入っていないプロジェクトを作ります。上で選んだテンプレートから作るときは「テンプレートから作成」を押してください。",
    undone: "取り消しました：{what}", redone: "やり直しました：{what}", chg_titles: "タイトル「{n}」", chg_menus: "メニュー「{n}」", chg_playlists: "プレイリスト「{n}」", chg_disc: "ディスクの設定", chg_order: "並び順", chg_more: " ほか {n} 件",
    why_last_button: "メニューにはボタンが 1 つ以上必要なので、最後のボタンは削除しません。", deleted_undo: "削除しました。「編集」＞「取り消す」で戻せます。",
    page_deleted_undo: "ページ {p} とその上の {n} 個のオブジェクトを削除しました。「編集」＞「取り消す」で戻せます。",
    why_chapter_near: "追加しませんでした：再生位置から 0.5 秒以内にチャプターポイントがあります。", name_empty: "先に名前を入力してください。",
    why_delete_key: "Delete キーではタイトル・メニュー・プレイリストは削除しません。「編集」＞「削除」、ゴミ箱ボタン、または右クリックメニューを使ってください。",
    still_off_hint: "絵を止めて見せるメニューでは使いません。",
    job_lost: "アプリのサーバーが応答しません。処理は続いている可能性があります。このまま問い合わせを続けます。ページを開き直すと処理につなぎ直します。",
    cmd_remove_unused: "未使用のファイルを削除…", remove_media_confirm_n: "次の {n} 個のファイルをプロジェクトから削除しますか？\n\n{x}\n\nファイルはプロジェクトフォルダーの「removed」フォルダーに移動します。戻すときはそこから元の場所に移してください。",
    remove_media_kept: "次のファイルはプロジェクトで使われているため残します：{x}", remove_media_all_used: "選んだ {n} 個のファイルはすべてプロジェクトで使われているため、削除しません。先に「ファイル」＞「アセットを置き換え…」で別のファイルに置き換えてください。",
    remove_unused_none: "一覧のファイルはすべてプロジェクトで使われています。",
  },
};
let LANG = (() => {
  try { const saved = localStorage.getItem("oncemore.lang"); if (saved) return saved; } catch (e) { /* storage blocked */ }
  return (navigator.language || "en").toLowerCase().startsWith("ja") ? "ja" : "en";
})();
// links a link transition can lead into (not stream switches, resume or stop)
const TRANSITION_RE = /^(menu|title|chapter|playlist):|^playall$/;

function t(key, vars) {
  let s = (I18N[LANG] && I18N[LANG][key]) || I18N.en[key] || key;
  for (const [k, v] of Object.entries(vars || {})) s = s.split(`{${k}}`).join(v);
  return s;
}
// An error, a check issue, a job's error event or a navigation note in the
// app's language: the server gives each a stable `code` and its `params`
// beside the English message (DECISIONS §189). English shows the server's own
// message; another language its `err_<code>` string, or for a message
// without a known code the common shapes of the schema's messages, or else
// the English as it is.
function errParams(p) {
  const out = {};
  for (const [k, v] of Object.entries(p || {})) out[k] = v === null || v === undefined ? "" : String(v);
  return out;
}
function errFields(e) {
  if (e === null || e === undefined) return { message: "" };
  if (typeof e !== "object") return { message: String(e) };
  const d = e.data && typeof e.data === "object" && !Array.isArray(e.data) ? e.data : e;
  return { message: String((e instanceof Error ? e.message : d.message ?? d.error ?? e.message) ?? ""), code: d.code, params: d.params, hint: d.hint };
}
function errText(e) {
  const f = errFields(e);
  if (LANG === "en") return f.message;
  if (f.code && I18N.en["err_" + f.code]) return t("err_" + f.code, errParams(f.params));
  return schemaText(f.message) ?? f.message;
}
// a check's warning in the app's language: the server gives the code and
// values of the ones it can (summary.warning_codes, DECISIONS §196)
const VERY_LOW_RE = /^average video bitrate is only (\S+) Mbit\/s/;
function warnText(w, codes) {
  const c = codes && codes[w], low = VERY_LOW_RE.exec(w);
  if (low) return t("warn_very_low", { rate: low[1] });
  if (LANG === "en" || !c || !I18N.en["warn_" + c.code]) return w;
  return t("warn_" + c.code, errParams(c.params));
}
function hintText(e) {
  const f = errFields(e);
  if (LANG !== "en" && f.code && I18N.en["err_" + f.code + "_hint"]) return t("err_" + f.code + "_hint", errParams(f.params));
  return f.hint || "";
}
// the messages of the schema check (schemalite.py), said generically
function schemaText(m) {
  const type = (x) => x.split(" or ").map((y) => I18N.en["err_type_" + y] ? t("err_type_" + y) : y).join(" / ");
  const shapes = [
    [/^expected (.+), got (\w+)$/, (h) => t("err_schema_type", { want: type(h[1]), got: type(h[2]) })],
    [/^must be one of (.+)$/, (h) => t("err_schema_enum", { list: h[1] })],
    [/^must be >= (\S+)$/, (h) => t("err_schema_min", { n: h[1] })],
    [/^must be <= (\S+)$/, (h) => t("err_schema_max", { n: h[1] })],
    [/^must have at least (\d+) characters$/, (h) => t("err_schema_min_len", { n: h[1] })],
    [/^must have at most (\d+) characters$/, (h) => t("err_schema_max_len", { n: h[1] })],
    [/^must have at least (\d+) items$/, (h) => t("err_schema_min_items", { n: h[1] })],
    [/^must have at most (\d+) items$/, (h) => t("err_schema_max_items", { n: h[1] })],
    [/^missing required property '(.+)'$/, (h) => t("err_schema_required", { key: h[1] })],
    [/^unknown property$/, () => t("err_schema_unknown")],
    [/^('.*') does not match /, (h) => t("err_schema_pattern", { value: h[1] })],
    [/^must be a number \(not NaN/, () => t("err_schema_nan")]];
  for (const [re, say] of shapes) { const h = re.exec(m || ""); if (h) return say(h); }
  return null;
}
// A place in the project as people name it: titles[0].source is the video of
// the title "show" (the path itself stays in the tooltip). English shows the
// path as it is.
const ERR_FIELDS = ["source", "chapters", "buttons", "audio_tracks", "subtitles", "clips", "angles", "audio", "background",
  "background_video", "video_bitrate", "texts", "items", "font", "fade_in", "fade_out", "loop_point", "default_button",
  "end_action", "action", "layer_break", "first_play"];
function pathText(path) {
  if (!path || LANG === "en") return path || "";
  const p = P() || {}, parts = [];
  const byId = (list, id) => (list || []).find((x) => x.id === id);
  let s = String(path), m, owner = null;
  if ((m = /^titles\[(\d+)\]/.exec(s))) { owner = p.titles?.[+m[1]]; parts.push(t("err_at_title", { x: owner?.name || owner?.id || +m[1] + 1 })); }
  else if ((m = /^title:(.+)$/.exec(s))) { const x = byId(p.titles, m[1]); parts.push(t("err_at_title", { x: x?.name || m[1] })); }
  else if ((m = /^menus\[(\d+)\]/.exec(s))) { owner = p.menus?.[+m[1]]; parts.push(t("err_at_menu", { x: owner?.id || +m[1] + 1 })); }
  else if ((m = /^menu '([^']*)'/.exec(s)) || (m = /^menu:(.+)$/.exec(s))) { owner = byId(p.menus, m[1]); parts.push(t("err_at_menu", { x: m[1] })); }
  else if ((m = /^playlists\[(\d+)\]/.exec(s))) parts.push(t("err_at_playlist", { x: p.playlists?.[+m[1]]?.id || +m[1] + 1 }));
  else if ((m = /^playlist:(.+)$/.exec(s))) parts.push(t("err_at_playlist", { x: m[1] }));
  else if ((m = /^disc(?=\.|$)/.exec(s))) parts.push(t("err_at_disc"));
  else return s;
  s = s.slice(m[0].length);
  for (let f; (f = /^\.([a-z_]+)(?:\[(\d+)\])?/.exec(s)) && ERR_FIELDS.includes(f[1]); s = s.slice(f[0].length)) {
    const j = f[2] === undefined ? null : +f[2];
    const b = f[1] === "buttons" && j !== null ? owner?.buttons?.[j] : null;
    const n = b ? b.label || b.id : j === null ? "" : j + 1;
    parts.push(t("err_f_" + f[1], { n }).replace(/「」|""|\s+$/g, ""));
    owner = null;
  }
  return parts.join(t("err_path_sep")) + (s ? ` (${s.replace(/^\./, "")})` : "");
}

// ---------------------------------------------------------------- state
const S = {
  token: "", project: null, dir: "", media: [], check: null, tools: {}, platform: "",
  sel: { view: "disc" }, element: null, probes: {}, playhead: {},
  undo: [], redo: [], saveTimer: null, saveState: "saved",
  preview: null, previewFor: null, showSafe: true, selectedMedia: null,
  job: null, jobEvents: [], uploads: {},
};

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const clone = (o) => JSON.parse(JSON.stringify(o));

async function api(path, { method = "GET", body, raw, keepalive } = {}) {
  const headers = { "X-Oncemore-Token": S.token };
  let payload;
  if (raw !== undefined) payload = raw;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const res = await fetch(path, { method, headers, body: payload, ...(keepalive ? { keepalive: true } : {}) });
  const data = res.headers.get("Content-Type")?.includes("json") ? await res.json() : null;
  if (!res.ok) { const e = new Error((data && data.error) || res.statusText); e.data = data; e.status = res.status; throw e; }
  return data;
}
const imgUrl = (endpoint, params) =>
  `/api/${endpoint}?` + new URLSearchParams({ ...params, ...(S.fileRev?.[params.path] ? { v: S.fileRev[params.path] } : {}), token: S.token }).toString();
// a menu picture (or a video's first frame) with its adjustments, as the disc gets it
function adjustedUrl(path, a, w, video = false) {
  if (!a) return video ? imgUrl("frame", { path, t: 0, w }) : imgUrl("file", { path });
  const c = a.crop;
  return imgUrl("adjusted", { path, t: 0, w, crop: c ? [c.x, c.y, c.w, c.h].join(",") : "",
    b: a.brightness ?? 0, c: a.contrast ?? 1, s: a.saturation ?? 1 });
}
// the Adjust section of a picture's or a menu background's Properties
function adjustHtml(a) {
  a = a || {};
  const c = a.crop || { x: 0, y: 0, w: 1, h: 1 }, pc = (v) => Math.round(v * 100);
  const num = (k, v, min, max) => `<label class="field"><span>${t("adj_" + k)}</span><input type="number" data-adj="${k}" min="${min}" max="${max}" value="${v}"></label>`;
  return `<h3>${t("adjust")}</h3><div class="hint">${esc(t("adj_hint"))}</div><div data-nobind data-adjust>
    <div class="grid2">${num("left", pc(c.x), 0, 99)}${num("top", pc(c.y), 0, 99)}${num("width", pc(c.w), 1, 100)}${num("height", pc(c.h), 1, 100)}</div>
    <label class="field"><span>${t("adj_brightness")}</span><input type="range" data-adj="brightness" min="-100" max="100" value="${pc(a.brightness ?? 0)}"></label>
    <label class="field"><span>${t("adj_contrast")}</span><input type="number" data-adj="contrast" min="-1000" max="1000" step="0.05" style="width:90px" value="${a.contrast ?? 1}"><div class="hint">${esc(t("adj_contrast_hint"))}</div></label>
    <label class="field"><span>${t("adj_saturation")}</span><input type="range" data-adj="saturation" min="0" max="300" value="${pc(a.saturation ?? 1)}"></label>
    <button class="small" data-adj-reset>${t("adj_reset")}</button></div>`;
}
// its fields write `key` of the object find(p) returns (left out when it leaves the picture as it is)
function bindAdjust(el, find, key) {
  const box = el.querySelector("[data-adjust]");
  if (!box) return;
  // (contrast is the factor itself, -1000 to 1000, eq's range; the others in %: §317)
  const val = (k) => (k === "contrast" ? Math.min(1000, Math.max(-1000, Number(box.querySelector("[data-adj=contrast]").value) || 0))
    : Number(box.querySelector(`[data-adj=${k}]`).value) / 100);
  const save = () => commit((p) => {
    const o = find(p);
    let x = Math.min(Math.max(val("left"), 0), 0.99), y = Math.min(Math.max(val("top"), 0), 0.99);
    const w = Math.min(Math.max(val("width"), 0.01), 1 - x), h = Math.min(Math.max(val("height"), 0.01), 1 - y);
    const a = {};
    if (x || y || w < 1 || h < 1) a.crop = { x, y, w: +w.toFixed(4), h: +h.toFixed(4) };
    if (val("brightness")) a.brightness = val("brightness");
    if (val("contrast") !== 1) a.contrast = val("contrast");
    if (val("saturation") !== 1) a.saturation = val("saturation");
    if (Object.keys(a).length) o[key] = a; else delete o[key];
  });
  box.querySelectorAll("[data-adj]").forEach((i) => (i.onchange = save));
  box.querySelector("[data-adj-reset]").onclick = () => commit((p) => { delete find(p)[key]; });
}

// ---------------------------------------------------------------- time helpers
function parseTime(v) {
  if (typeof v === "number") return v;
  const parts = String(v).trim().split(":").map(Number);
  return parts.reduce((acc, p) => acc * 60 + p, 0);
}
function fmtTime(sec, ms = true) {
  // (to the millisecond first: 59.9996 s is 00:01:00.000, not 00:00:60.000)
  sec = Math.max(0, ms ? Math.round(sec * 1000) / 1000 : sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const ss = ms ? s.toFixed(3).padStart(6, "0") : String(Math.floor(s)).padStart(2, "0");
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${ss}`;
}
const fmtBytes = (n) => n > 2 ** 30 ? (n / 2 ** 30).toFixed(2) + " GiB" : n > 2 ** 20 ? (n / 2 ** 20).toFixed(1) + " MiB" : Math.round(n / 1024) + " KiB";

// ---------------------------------------------------------------- project model helpers
const P = () => S.project;
const discH = () => (P()?.disc?.standard === "PAL" ? 576 : 480);
const discDar = (aspect) => (aspect || P()?.disc?.aspect) === "4:3" ? 4 / 3 : 16 / 9;
const displayW = () => Math.round((discH() * discDar()) / 2) * 2;
// chapters are times or {time, name, poster} objects
// (a chapter's name may hold a line break, where its label on the chapter
// menu breaks (§448): one line everywhere else, `broken` as it is written)
const oneLine = (x) => String(x).replace(/\r\n|[\r\n]/g, " ").trim();
function chapterEntries(title) {
  let e = (title.chapters || []).map((c) => (typeof c === "object" && c !== null
    ? { time: parseTime(c.time), name: oneLine(c.name || ""), ...(/[\r\n]/.test(c.name || "") ? { broken: c.name } : {}), poster: c.poster == null ? null : parseTime(c.poster) }
    : { time: parseTime(c), name: "", poster: null })).sort((a, b) => a.time - b.time);
  const join = !title.chapters && title.clips ? clipJoinNow(title) : null;
  if (join) e = join.starts.map((time) => ({ time, name: "", poster: null }));
  if (!e.length || e[0].time > 0) e.unshift({ time: 0, name: "", poster: null });
  return e;
}
// titles made of clips: the server joins them into one preview (cached) and
// says where each clip starts on the title's timeline
// (keyed by what the joined picture is made of, as the server's cache is:
// an edit of the sound's bit rate or a clip's other fields does not join
// them again, a change of the title's fit or bars colour does; §287)
const clipKey = (ti) => JSON.stringify([(ti.clips || []).map((c) => [c.source, c.in ?? null, c.out ?? null, c.duration ?? null, c.fit || null,
  c.transition && c.transition !== "cut" ? [c.transition, c.transition_duration ?? null] : null]),
  P().disc.standard, ti.aspect || P().disc.aspect, ti.fit || null, ti.background_color || null]);
function clipJoin(ti) {
  S.clipJoins = S.clipJoins || {};
  const k = clipKey(ti);
  if (!S.clipJoins[k]) {
    S.clipJoins[k] = api("/api/clips", { method: "POST", body: { title: ti.id, project: S.project } })
      .then((r) => (S.clipJoins[k] = r), (e) => { delete S.clipJoins[k]; throw e; });
  }
  return Promise.resolve(S.clipJoins[k]);
}
function clipJoinNow(ti) {
  const r = S.clipJoins && S.clipJoins[clipKey(ti)];
  return r && !(r instanceof Promise) ? r : null;
}
const STILL_RE = /\.(png|jpe?g|bmp|tiff?|webp|gif|tga)$/i;
const isStill = (c) => STILL_RE.test(c.source || "");
function clipEditorHtml(ti, join) {
  const list = ti.clips || [];
  const add = selectHtml("addclip", [["", t("add_clip")], ...mediaOf("video").map((v) => [v, v.replace(/^media\//, "")]),
    ...mediaOf("image").filter((v) => STILL_RE.test(v)).map((v) => [v, `${v.replace(/^media\//, "")} (${t("clip_still")})`])], "", 'id="clip-add" class="shrink"');
  if (!list.length) return `<h3>${t("clips")}</h3><div class="hint">${esc(t("clip_source_hint"))}</div><div class="row clip-add-row">${add}</div>`;
  return `<h3>${t("clips")} (${list.length})</h3><div class="hint">${esc(t("clips_hint"))}</div>
    <table class="clips"><tbody>${list.map((c, i) => {
      const j = join && join.clips[i];
      return `<tr data-clip="${i}"><td class="n">${i + 1}</td>
        <td class="src" ${j ? `data-cseek="${j.start}"` : ""}>${esc(c.source.replace(/^media\//, ""))}${j ? ` <span class="muted mono">${fmtTime(j.start)} · ${j.duration.toFixed(2)}s</span>` : ""}</td>
        ${isStill(c) ? `<td><input type="number" class="mono" data-cd min="0.5" step="0.5" value="${c.duration != null ? parseTime(c.duration) : 5}" title="${esc(t("clip_duration"))}"> s${list.filter(isStill).length > 1
          ? ` <button class="small" data-cdall title="${esc(t("clip_still_all_hint"))}">${t("apply_all_short")}</button>` : ""}</td>
        <td>${selectHtml("fit", [["", t("fit_title_own")], ["fit", t("fit_fit")], ["fill", t("fit_fill")]], c.fit || "", `data-cfit title="${esc(t("fit"))}"`)}</td>`
        : `<td><input class="mono" data-cf="in" value="${c.in != null ? fmtTime(parseTime(c.in)) : ""}" placeholder="00:00:00.000" title="${esc(t("clip_in"))}"></td>
        <td><input class="mono" data-cf="out" value="${c.out != null ? fmtTime(parseTime(c.out)) : ""}" placeholder="${esc(t("clip_end"))}" title="${esc(t("clip_out"))}"></td>`}
        <td>${i + 1 < list.length ? `${selectHtml("transition", [["cut", t("clip_cut")], ["fade", t("clip_fade")]], c.transition || "cut", `data-ctr title="${esc(t("clip_join"))}"`)}${c.transition === "fade"
          ? ` <input type="number" class="mono" data-ctd min="0.1" step="0.1" style="width:60px" value="${c.transition_duration ?? ""}" placeholder="0.5" title="${esc(t("clip_fade_secs"))}">` : ""}${list.length > 2
          ? ` <button class="small" data-ctall title="${esc(t("clip_join_all_hint"))}">${t("apply_all_short")}</button>` : ""}` : ""}</td>
        <td class="act"><button class="small" data-cmv="-1" ${i ? "" : "disabled"}>▲</button><button class="small" data-cmv="1" ${i + 1 < list.length ? "" : "disabled"}>▼</button><button class="small danger" data-crm ${list.length > 1 ? "" : "disabled"}>✕</button></td></tr>`;
    }).join("")}</tbody></table>
    <div class="row"><span class="spacer"></span>${add}</div>`;
}
function bindClipEditor(m, ti, seek) {
  const edit = (fn) => commit((p) => {
    const x = p.titles.find((y) => y.id === ti.id);
    fn(x);
    // one whole video clip left: an ordinary title again (a picture stays a clip)
    if (x.clips && x.clips.length === 1 && x.clips[0].in == null && x.clips[0].out == null && !isStill(x.clips[0])) { x.source = x.clips[0].source; delete x.clips; }
  });
  const add = m.querySelector("#clip-add");
  if (add) add.onchange = () => {
    const v = add.value;
    // (what a title from one video has and clips cannot: said first, kept when the person says no; §260)
    const cur = (P().titles || []).find((y) => y.id === ti.id) || ti, au = cur.audio || {};
    const drops = cur.clips ? [] : [
      (cur.audio_tracks || []).length && t("clip_drop_tracks", { n: cur.audio_tracks.length }),
      (cur.angles || []).length && t("clip_drop_angles", { n: cur.angles.length }),
      au.passthrough && au.codec !== "dts" && t("clip_drop_copy"),
      au.codec === "dts" && t("clip_drop_dts")].filter(Boolean);
    if (v && drops.length && !confirm(t("clip_add_drops", { what: drops.join(t("clip_list_sep")) }))) { add.value = ""; return; }
    if (v) edit((x) => {
      if (!x.clips) {
        // the title's own video becomes the first clip; joined clips have one sound track
        x.clips = [{ source: x.source }]; delete x.source; delete x.audio_tracks; delete x.angles;   // (angles need one video)
        // (DTS is copied from the source: joined clips are encoded again, as AC-3)
        if (x.audio?.codec === "dts") delete x.audio.codec;
        // a title's start and end become its first clip's in and out; its
        // chapters (the recording's times) move to the clips' timeline (§205)
        if (x.in != null || x.out != null) {
          const a = x.in != null ? parseTime(x.in) : 0, b = x.out != null ? parseTime(x.out) : Infinity;
          if (x.in != null) x.clips[0].in = x.in;
          if (x.out != null) x.clips[0].out = x.out;
          delete x.in; delete x.out;
          if (x.chapters) x.chapters = x.chapters.filter((c) => { const s = parseTime(typeof c === "object" ? c.time : c); return s >= a - 1e-6 && s < b; })
            .map((c) => typeof c === "object" ? { ...c, time: fmtTime(parseTime(c.time) - a) } : fmtTime(parseTime(c) - a));
        }
        if (x.audio) delete x.audio.passthrough;
        // only the start marked: let every clip start a chapter instead
        if ((x.chapters || []).every((c) => typeof c !== "object" && parseTime(c) === 0)) delete x.chapters;
      }
      x.clips.push({ source: v });
    });
  };
  m.querySelectorAll("tr[data-clip]").forEach((row) => {
    const i = Number(row.dataset.clip);
    row.querySelectorAll("[data-cf]").forEach((inp) => (inp.onchange = () => {
      const v = inp.value.trim();
      // (what is not a time is said and not kept, as the title's start and end are; §260)
      if (v && !Number.isFinite(parseTime(v))) { alert(t("trim_bad_time")); renderMain(); return; }
      edit((x) => { if (v) x.clips[i][inp.dataset.cf] = fmtTime(parseTime(v)); else delete x.clips[i][inp.dataset.cf]; });
    }));
    const cd = row.querySelector("[data-cd]");
    if (cd) cd.onchange = () => edit((x) => {
      // (0.5 s or more, no longest; §317)
      const v = Math.max(0.5, Number(cd.value) || 5);
      if (v !== 5) x.clips[i].duration = v; else delete x.clips[i].duration;
    });
    // these seconds for every picture of the title, in one step (#237, §338)
    const cdall = row.querySelector("[data-cdall]");
    if (cdall) cdall.onclick = () => edit((x) => {
      const d = x.clips[i].duration;
      for (const c of x.clips) if (isStill(c)) { if (d != null) c.duration = d; else delete c.duration; }
    });
    const cf = row.querySelector("[data-cfit]");
    // (none: the title's scaling; DECISIONS §182)
    if (cf) cf.onchange = () => edit((x) => { if (cf.value) x.clips[i].fit = cf.value; else delete x.clips[i].fit; });
    // the join to the next clip: a cut, or a fade through black of 0.1 s or
    // more (0.5 if empty); a clip too short shares its length (§317)
    const ctr = row.querySelector("[data-ctr]");
    if (ctr) ctr.onchange = () => edit((x) => {
      if (ctr.value === "fade") x.clips[i].transition = "fade";
      else { delete x.clips[i].transition; delete x.clips[i].transition_duration; }
    });
    const ctd = row.querySelector("[data-ctd]");
    if (ctd) ctd.onchange = () => edit((x) => {
      const v = Number(ctd.value), n = ctd.value.trim() === "" || !Number.isFinite(v) ? 0.5 : Math.max(0.1, Math.round(v * 10) / 10);
      if (n !== 0.5) x.clips[i].transition_duration = n; else delete x.clips[i].transition_duration;
    });
    // this join for every join of the title, in one step (#236, §338)
    const ctall = row.querySelector("[data-ctall]");
    if (ctall) ctall.onclick = () => edit((x) => {
      const { transition: tr, transition_duration: td } = x.clips[i];
      x.clips.forEach((c, j) => {
        if (j + 1 >= x.clips.length) return;
        if (tr) c.transition = tr; else delete c.transition;
        if (td != null) c.transition_duration = td; else delete c.transition_duration;
      });
    });
    row.querySelectorAll("[data-cmv]").forEach((b) => (b.onclick = () => edit((x) => {
      const j = i + Number(b.dataset.cmv); [x.clips[i], x.clips[j]] = [x.clips[j], x.clips[i]];
    })));
    row.querySelector("[data-crm]").onclick = () => edit((x) => { x.clips.splice(i, 1); });
    const go = row.querySelector("[data-cseek]");
    if (go && seek) go.onclick = () => seek(Number(go.dataset.cseek));
  });
  dragReorder([...m.querySelectorAll("tr[data-clip]")].map((el) => ({ el, at: Number(el.dataset.clip) })),
    (a, b) => edit((x) => spliceMove(x.clips, a, b)));
}
const chaptersOf = (title) => chapterEntries(title).map((e) => e.time);
// a chapter added or deleted by hand: the links to the title's chapters
// (menu buttons, end actions, playlists) follow theirs, so a button named for
// an act still plays that act (DECISIONS §151). to(n): the new number of
// chapter n (a deleted chapter's links go to the one before it).
function relinkChapters(p, tid, to) {
  const pre = `chapter:${tid}:`;
  const fix = (a) => (a && a.startsWith(pre) && /^\d+$/.test(a.slice(pre.length)) ? pre + to(Number(a.slice(pre.length))) : a);
  p.disc.first_play = fix(p.disc.first_play);
  if (p.disc.title_key) p.disc.title_key = fix(p.disc.title_key);
  for (const ti of p.titles || []) {
    if (ti.end_action) ti.end_action = fix(ti.end_action);
    if (ti.auto_chapter_menu && typeof ti.auto_chapter_menu === "object" && ti.auto_chapter_menu.back) ti.auto_chapter_menu.back = fix(ti.auto_chapter_menu.back);
    for (const b of ti.buttons || []) { if (b.action) b.action = fix(b.action); if (b.override) b.override = fix(b.override); }
  }
  // (a script names chapters inside its text; the layer break is <title>:<n>)
  const inText = new RegExp(`chapter:${tid.replace(/[-]/g, "\\-")}:(\\d+)(?![0-9])`, "g");
  for (const k of Object.keys(p.scripts || {})) p.scripts[k] = p.scripts[k].replace(inText, (_, n) => pre + to(Number(n)));
  const lb = p.disc.layer_break && p.disc.layer_break.match(/^([^:]+):(\d+)$/);
  if (lb && lb[1] === tid) p.disc.layer_break = `${tid}:${to(Number(lb[2]))}`;
  for (const m of p.menus || []) {
    if (m.end_action) m.end_action = fix(m.end_action);
    for (const b of m.buttons || []) { b.action = fix(b.action); if (b.override) b.override = fix(b.override); }
  }
  for (const pl of p.playlists || []) {
    if (pl.end_action) pl.end_action = fix(pl.end_action);
    pl.items = pl.items.map((it) => {
      const m = it.match(/^([^:]+):(\d+)(?:-(\d+))?$/);
      if (!m || m[1] !== tid) return it;
      return `${tid}:${to(Number(m[2]))}` + (m[3] ? `-${to(Number(m[3]))}` : "");
    });
  }
}
// Chapters replaced as a whole (at intervals, at scene changes, from the
// source): each link to a chapter goes to the new one holding its start
// (a link to a chapter the title did not have stays as it is, for the
// check to name)
function replaceChapters(p, tid, list) {
  const x = p.titles.find((y) => y.id === tid), before = chapterEntries(x).map((c) => c.time);
  setChapters(x, list);
  relinkChapters(p, tid, (n) => (n > before.length ? n : Math.max(1, list.filter((c) => c.time <= before[n - 1] + 0.001).length)));
}
function setChapters(title, entries) {
  title.chapters = entries.map((e) => {
    const time = e.time === 0 ? "00:00:00" : fmtTime(e.time);
    if (!e.name && e.poster == null) return time;
    const o = { time };
    if (e.name) o.name = e.broken && oneLine(e.broken) === e.name ? e.broken : e.name;
    if (e.poster != null) o.poster = fmtTime(e.poster);
    return o;
  });
}
function generatedMenus(p = P()) {
  const out = [];
  for (const ti of p?.titles || []) {
    const spec = ti.auto_chapter_menu;
    if (!spec) continue;
    const base = (spec === true ? null : spec.id) || `chapters_${ti.id}`;
    const pages = Math.max(1, Math.ceil(chaptersOf(ti).length / ((spec === true ? null : spec.chapters_per_page) || p.disc?.chapter_menu?.chapters_per_page || 6)));
    for (let i = 0; i < pages; i++) out.push({ id: i ? `${base}_${i + 1}` : base, title: ti.id });
  }
  return out;
}
const allMenuIds = () => [...(P()?.menus || []).map((m) => m.id), ...generatedMenus().map((g) => g.id)];
// What the person reads for a menu or a title (DECISIONS §199): a menu's id
// is its name; a chapter menu the app makes is called after its title
// ("Chapters (Recital)", with its page), not "chapters_t1"; a title by
// its name. The id stays as a tooltip or in Properties.
function menuName(id) {
  if ((P()?.menus || []).some((m) => m.id === id)) return id;
  const all = generatedMenus(), g = all.find((x) => x.id === id);
  if (!g) return id;
  const pages = all.filter((x) => x.title === g.title);
  return t("cm_menu_name", { t: titleName(g.title) }) + (pages.length > 1 ? ` ${pages.indexOf(g) + 1}/${pages.length}` : "");
}
function titleName(id) {
  const ti = (P()?.titles || []).find((x) => x.id === id);
  return ti ? ti.name || ti.id : id;
}
// a name quoted in a sentence, cut to n characters and "…" (§365): the
// sentence keeps to a line or two, and its title shows the whole of it
function shortName(s, n = 40) {
  const c = [...String(s ?? "")];
  return c.length > n ? c.slice(0, n - 1).join("").trimEnd() + "…" : c.join("");
}
// a link (menu:main, chapter:t1:2, playall …) said in words
function actionLabel(a) {
  if (!a) return "";
  const m = /^(menu|title|chapter|playlist):([^:]+)(?::(.+))?$/.exec(a);
  if (m && m[1] === "menu") {
    const b = m[3] && (P()?.menus || []).find((x) => x.id === m[2])?.buttons?.find((x) => x.id === m[3]);
    return m[3] ? t("menu_button_item", { m: menuName(m[2]), b: b ? b.label || b.id : m[3] }) : t("menu_item", { m: menuName(m[2]) });
  }
  if (m && m[1] === "title") return t("title_item", { t: titleName(m[2]) });
  if (m && m[1] === "chapter") return t("chapter_item", { t: titleName(m[2]), n: m[3] });
  if (m && m[1] === "playlist") { const pl = (P()?.playlists || []).find((x) => x.id === m[2]); return t("playlist_item", { p: pl ? pl.name || pl.id : m[2] }); }
  const words = { playall: t("playall"), stop: t("stop_node"), lastmenu: t("last_menu"), resume: t("resume"), "subtitle:off": t("subtitle_off") };
  if (a in words) return words[a];
  let k = /^audio:(\d+)$/.exec(a); if (k) return t("audio_item", { n: k[1] });
  k = /^subtitle:(\d+)$/.exec(a); if (k) return t("subtitle_item", { n: k[1] });
  k = /^angle:(\d+)$/.exec(a); if (k) return t("angle_item", { n: k[1] });
  return a;
}
// one line of the Project Preview's log (simulate.py's notes) in the page's language
function simLogText(line) {
  const rules = [
    [/^first play: (.+)$/, (m) => t("simlog_fp", { a: actionLabel(m[1]) })],
    [/^menu (\S+) timed out$/, (m) => t("simlog_timeout", { m: menuName(m[1]) })],
    [/^menu (\S+)$/, (m) => t("menu_item", { m: menuName(m[1]) })],
    [/^resume title (\S+) chapter (\d+)$/, (m) => t("simlog_resume", { x: t("chapter_item", { t: titleName(m[1]), n: m[2] }) })],
    [/^title (\S+) chapter (\d+)$/, (m) => t("chapter_item", { t: titleName(m[1]), n: m[2] })],
    [/^stop$/, () => t("stop_node")],
    [/^script (.+)$/, (m) => t("simlog_script", { s: m[1] })],
    [/^audio (\d+)$/, (m) => t("audio_n", { n: m[1] })],
    [/^subtitle off$/, () => t("sub_off")],
    [/^subtitle (\d+)$/, (m) => t("sub_n", { n: m[1] })],
    [/^angle (\d+) of (\d+)$/, (m) => t("angle_of", { n: m[1], m: m[2] })],
    [/^angle (\d+)$/, (m) => t("angle_item", { n: m[1] })],
    [/^no angles here$/, () => t("sim_no_angles")],
    [/^override: (.+)$/, (m) => t("simlog_override", { a: actionLabel(m[1]) })],
    [/^(\S+) not allowed here$/, (m) => t("simlog_not_allowed", { k: m[1] })],
    [/^no button (\S+) here$/, (m) => t("simlog_no_button", { n: m[1] })],
    [/^at ([\d.]+) s, chapter (\d+)$/, (m) => t("simlog_at", { s: m[1], n: m[2] })],
    [/^chapter (\d+)$/, (m) => t("simlog_chapter", { n: m[1] })],
    [/^button (\S+) -> (.+)$/, (m) => t("simlog_button", { b: m[1], a: actionLabel(m[2]) })],
    [/^transition (.+)$/, (m) => `${t("transition")}: ${m[1]}`],
  ];
  for (const [re, fn] of rules) { const m = re.exec(line); if (m) return fn(m); }
  return line;
}
function uniqueId(prefix, existing) {
  let n = 1;
  while (existing.includes(`${prefix}${n}`)) n++;
  return `${prefix}${n}`;
}
function actionOptions({ forButton = true, allowStop = true, includeChapters = forButton, allowPlayAll = forButton, allowLast = false, allowScripts = true } = {}) {
  allowScripts = allowScripts && !isBD();      // (a Blu-ray has no navigation scripts yet)
  const p = P(), opts = [];
  const here = forButton && S.sel.view === "menu" ? curMenu() : null;
  if (here && pagesOf(here) > 1) {
    opts.push(["page:next", pageName("next"), "pages"], ["page:prev", pageName("prev"), "pages"]);
    for (let i = 1; i <= pagesOf(here); i++) opts.push([`page:${i}`, pageName(String(i)), "pages"]);
  }
  // (in groups, the least used last: a menu opened with one of its buttons
  // chosen; the chapters with their names; §451)
  if (allowLast && (p.menus || []).length) opts.push(["lastmenu", t("last_menu"), "menus"]);
  const auto = new Set(generatedMenus().map((g) => g.id)), names = namesPages();
  for (const id of allMenuIds()) opts.push([`menu:${id}`, t("menu_item", { m: menuName(id) }) + (names[id] ? ` (${names[id]})` : ""), auto.has(id) ? "auto" : "menus"]);
  if (allowPlayAll && (p.titles || []).length) opts.push(["playall", t("playall"), "titles"]);
  if (allowPlayAll) for (const pl of p.playlists || []) opts.push([`playlist:${pl.id}`, t("playlist_item", { p: pl.name || pl.id }), "titles"]);
  for (const ti of p.titles || []) {
    opts.push([`title:${ti.id}`, t("title_item", { t: ti.name || ti.id }), "titles"]);
  }
  if (includeChapters) for (const ti of p.titles || []) {
    const list = chapterEntries(ti);
    chaptersOf(ti).forEach((_, i) => opts.push([`chapter:${ti.id}:${i + 1}`,
      t("chapter_item", { t: ti.name || ti.id, n: i + 1 }) + (list[i]?.name ? ` ${list[i].name}` : ""), "chapters"]));
  }
  if (forButton && (p.titles || []).length) opts.push(["resume", t("resume")]);
  if (forButton) {
    const na = Math.max(1, ...(p.titles || []).map((x) => (x.audio_tracks || []).length));
    const ns = Math.max(0, ...(p.titles || []).map((x) => (x.subtitles || []).length));
    if (na > 1) for (let i = 1; i <= na; i++) opts.push([`audio:${i}`, t("audio_item", { n: i })]);
    for (let i = 1; i <= ns; i++) opts.push([`subtitle:${i}`, t("subtitle_item", { n: i })]);
    if (ns) opts.push(["subtitle:off", t("subtitle_off")]);
    // the angle titles play in (DVD: a Blu-ray here has no angles; §403)
    const ng = Math.max(1, ...(p.titles || []).map((x) => 1 + (x.angles || []).length));
    if (ng > 1 && !isBD()) for (let i = 1; i <= ng; i++) opts.push([`angle:${i}`, t("angle_item", { n: i })]);
  }
  // (navigation scripts: DVD, buttons and end actions)
  if (allowScripts) for (const id of Object.keys(p.scripts || {})) opts.push([`commands:${id}`, t("script_item", { s: id })]);
  if (allowStop) opts.push(["stop", t("stop")]);
  for (const m of p.menus || []) for (const b of m.buttons || [])
    opts.push([`menu:${m.id}:${b.id}`, t("menu_button_item", { m: m.id, b: b.label || b.id }), "buttons"]);
  return opts.map(([v, l, g]) => [v, l, g || "other"]);
}
// what a page of a menu of names is, for the lists: {id: "Menu of names 1/4"}
function namesPages(p = P()) {
  const out = {};
  for (const ti of p?.titles || []) {
    const first = namesMenuOf(ti.id, p);
    if (!first) continue;
    const pages = menuGroup(first, p);
    pages.forEach((id, i) => { out[id] = t("names_menu") + (pages.length > 1 ? ` ${i + 1}/${pages.length}` : ""); });
  }
  return out;
}
// a button's audio / subtitle switches made along with its action
function streamsHtml(b) {
  const p = P();
  const na = Math.max(1, ...(p.titles || []).map((x) => (x.audio_tracks || []).length));
  const ns = Math.max(0, ...(p.titles || []).map((x) => (x.subtitles || []).length));
  if (/^(audio|subtitle):/.test(b.action || "") || (na < 2 && !ns)) return "";
  const range = (n) => Array.from({ length: n }, (_, i) => [String(i + 1), String(i + 1)]);
  return `<div class="grid2">
    ${na > 1 ? `<label class="field"><span>${t("set_audio")}</span>${selectHtml("audio", [["__none__", t("no_change")], ...range(na)], b.audio ? String(b.audio) : "__none__")}</label>` : ""}
    ${ns ? `<label class="field"><span>${t("set_subtitle")}</span>${selectHtml("subtitle", [["__none__", t("no_change")], ["0", t("subtitle_off")], ...range(ns)], b.subtitle != null ? String(b.subtitle) : "__none__")}</label>` : ""}
  </div>`;
}

// -- button highlights: the button's own pixels, a frame or a line, or a
// shape drawn on the menu (highlight "drawn" + highlight_area)
// the highlight a button that gives none takes: the menu's, else the
// theme's highlight_style (a picture never an underline), else frame or
// underline (oncemore/project.py default_highlight; §338)
function hlStyleSet(menu = curMenu()) { return menu?.highlight_style || P()?.disc?.theme?.highlight_style || null; }
function hlDefault(b, menu = curMenu()) {
  const style = hlStyleSet(menu);
  if (b.image) return ["shape", "frame"].includes(style) ? style : "frame";
  return style || "underline";
}
function highlightOf(b, menu = curMenu()) {
  return b.highlight || (b.highlight_area ? "drawn" : hlDefault(b, menu));
}

function highlightHtml(b) {
  const kinds = b.image ? ["frame", "shape", "drawn"] : ["underline", "shape", "frame", "drawn"];
  const a = b.highlight_area, H = discH();
  // (a menu or theme style: "the menu's" is a choice of its own, kept as no key)
  const styled = !!hlStyleSet();
  const opts = [...(styled ? [["__none__", t("hl_menu_default", { k: t("hl_" + hlDefault(b)) })]] : []), ...kinds.map((k) => [k, t("hl_" + k)])];
  return `<label class="field"><span>${t("highlight_style")}</span>${selectHtml("highlight", opts, styled && !b.highlight && !b.highlight_area ? "__none__" : highlightOf(b))}</label>
    ${a ? `<div data-nobind><div class="grid2">
      <label class="field"><span>${t("hl_form")}</span>${selectHtml("hla-form", [["rectangle", t("hl_rect")], ["ellipse", t("hl_ellipse")]], a.form || "rectangle", 'data-hla="form"')}</label>
      <label class="field"><span></span><label><input type="checkbox" data-hla="filled" ${a.filled === false ? "" : "checked"}> ${t("hl_filled")}</label></label>
      ${["x", "y", "w", "h"].map((k) => `<label class="field"><span>${k === "w" ? t("width") : k === "h" ? t("height") : k.toUpperCase()}</span><input type="number" data-hla="${k}" min="${k === "w" || k === "h" ? 4 : 0}" max="${k === "y" || k === "h" ? H : 720}" value="${a[k]}"></label>`).join("")}
    </div><div class="hint">${esc(t("hl_drawn_hint"))}</div></div>` : ""}`;
}

// a button moved from (x0, y0): its drawn highlight goes with it
function moveArea(o, x0, y0) {
  const a = o.highlight_area;
  if (!a || (o.x === x0 && o.y === y0)) return;
  a.x = Math.max(0, Math.min(720 - a.w, a.x + o.x - x0));
  a.y = Math.max(0, Math.min(discH() - a.h, a.y + o.y - y0));
}

// `o` (a button of the project) gets highlight `kind`; a drawn one starts
// as a rectangle around the button as the stage shows it
function setHighlight(o, kind, i) {
  if (kind !== "drawn") {
    delete o.highlight_area;
    // (with a menu or theme style, any kind chosen is kept: "the menu's" is no key)
    if (!kind || (!hlStyleSet() && kind === (o.image ? "frame" : "underline"))) delete o.highlight; else o.highlight = kind;
    return;
  }
  delete o.highlight;
  delete o.highlight_image;
  if (o.highlight_area) return;
  const H = discH(), stage = $("#stage"), node = stage?.querySelector(`.el[data-kind="button"][data-i="${i}"]`);
  let x = o.x, y = o.y, w = 160, h = 40;
  if (stage && node) {
    const s = stage.getBoundingClientRect(), r = node.getBoundingClientRect();
    const kx = s.width / 720, ky = s.height / H;
    x = (r.left - s.left) / kx; y = (r.top - s.top) / ky; w = r.width / kx; h = r.height / ky;
  }
  const x0 = Math.max(0, Math.round(x - 8)), y0 = Math.max(0, Math.round(y - 6));
  o.highlight_area = { x: x0, y: y0, w: Math.max(4, Math.min(720 - x0, Math.round(w + 16))), h: Math.max(4, Math.min(H - y0, Math.round(h + 12))) };
}

// a chapter menu's page number: {p} and {pages} (with a format such as
// {p:02d}), braces doubled to be kept, and no other {...} (project.py)
const pageFormatOk = (v) => !/[{}]/.test(String(v).replace(/\{\{|\}\}/g, "").replace(/\{(p|pages)(:[^{}]*)?\}/g, ""));
function selectHtml(name, opts, value, attrs = "") {
  const has = opts.some(([v]) => v === value);
  const extra = !has && value ? `<option value="${esc(value)}" selected>${esc(value)}</option>` : "";
  // (options that name a group, the third of each, are shown under its heading)
  let html = "", group;
  for (const [v, l, g] of opts) {
    if (g !== group) { html += (group ? "</optgroup>" : "") + (g ? `<optgroup label="${esc(t("og_" + g))}">` : ""); group = g; }
    html += `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(l)}</option>`;
  }
  return `<select data-k="${esc(name)}" ${attrs}>${extra}${html}${group ? "</optgroup>" : ""}</select>`;
}
function renameRefs(p, kind, oldId, newId) {
  // the menus renamed: the menu itself, or the chapter menus a title makes
  // named after it (chapters_<id> and its pages), which follow the title in
  // every link, a script's too, and in the Flowchart (§350, §380)
  const menus = new Map(kind === "menu" ? [[oldId, newId]] : []);
  const spec = kind === "title" && (p.titles || []).find((x) => x.id === oldId)?.auto_chapter_menu;
  if (spec && (spec === true || !spec.id) && oldId !== newId) {
    const auto = `chapters_${oldId}`;
    for (const g of generatedMenus(p)) if (g.title === oldId && g.id.startsWith(auto)) menus.set(g.id, `chapters_${newId}${g.id.slice(auto.length)}`);
  }
  const fix = (a) => {
    if (!a) return a;
    const m = /^menu:([^:]+)(:.*)?$/.exec(a);
    if (m && menus.has(m[1])) return `menu:${menus.get(m[1])}${m[2] || ""}`;
    if (kind === "title") {
      if (a === `title:${oldId}`) return `title:${newId}`;
      if (a.startsWith(`chapter:${oldId}:`)) return `chapter:${newId}:` + a.split(":")[2];
    }
    if (kind === "playlist" && a === `playlist:${oldId}`) return `playlist:${newId}`;
    if (kind === "script" && a === `commands:${oldId}`) return `commands:${newId}`;
    return a;
  };
  const menuId = (x) => (menus.has(x) ? menus.get(x) : x);
  // (the links inside the scripts: play menu:<id>; ...)
  for (const id of Object.keys(p.scripts || {}))
    p.scripts[id] = p.scripts[id].replace(/\b(?:menu|title|chapter|playlist):[A-Za-z0-9_:-]+/g, fix);
  p.disc.first_play = fix(p.disc.first_play);
  for (const ti of p.titles || []) {
    ti.end_action = fix(ti.end_action);
    if (ti.remote_menu) ti.remote_menu = menuId(ti.remote_menu);
    if (ti.auto_chapter_menu && typeof ti.auto_chapter_menu === "object") ti.auto_chapter_menu.back = fix(ti.auto_chapter_menu.back);
    // (the buttons over a title link as a menu's do; §380)
    for (const b of ti.buttons || []) { b.action = fix(b.action); if (b.override) b.override = fix(b.override); }
  }
  for (const m of p.menus || []) {
    for (const b of m.buttons || []) { b.action = fix(b.action); if (b.override) b.override = fix(b.override); }
    if (m.end_action) m.end_action = fix(m.end_action);
    if (m.return_to) m.return_to = menuId(m.return_to);
  }
  for (const ti of p.titles || [])
    if (ti.auto_chapter_menu?.return_to) ti.auto_chapter_menu.return_to = menuId(ti.auto_chapter_menu.return_to);
  p.disc.title_key = fix(p.disc.title_key);
  // (the layer break is <title>:<n>: it follows its title's new id; §266)
  if (kind === "title" && p.disc.layer_break?.startsWith(oldId + ":")) p.disc.layer_break = newId + p.disc.layer_break.slice(oldId.length);
  for (const pl of p.playlists || []) {
    pl.end_action = fix(pl.end_action);
    if (kind === "title") pl.items = pl.items.map((it) => (it === oldId || it.startsWith(oldId + ":") ? newId + it.slice(oldId.length) : it));
  }
  // (a box moved by hand in the Flowchart stays put under the new id, and so do the
  // chapter menus a title makes, named after it; §350)
  const ps = p.flowchart?.positions;
  if (ps && ["menu", "title", "playlist"].includes(kind) && oldId !== newId) {
    const mv = (a, b) => { if (a in ps) { ps[b] = ps[a]; delete ps[a]; } };
    if (kind === "title") for (const [a, b] of menus) mv(`menu:${a}`, `menu:${b}`);
    mv(`${kind}:${oldId}`, `${kind}:${newId}`);
  }
}
const mediaOf = (kind) => S.media.filter((m) => m.kind === kind).map((m) => m.path);
// ▲/▼ for the order of titles or menus (project order matters: play all, first menu)
const orderHtml = (hint) => `<div class="row" style="margin:10px 0 4px">
    <button class="small shrink" data-move="-1">▲ ${t("move_up")}</button>
    <button class="small shrink" data-move="1">▼ ${t("move_down")}</button></div><div class="hint">${esc(hint)}</div>`;
function bindOrder(el, listName, id) {
  el.querySelectorAll("[data-move]").forEach((b) => {
    const list = P()[listName] || [], i = list.findIndex((x) => x.id === id), j = i + Number(b.dataset.move);
    if (i < 0 || j < 0 || j >= list.length) { b.disabled = true; return; }
    b.onclick = () => commit((p) => { const l = p[listName]; [l[i], l[j]] = [l[j], l[i]]; });
  });
}

// ---------------------------------------------------------------- edits, undo, save
function commit(fn, { render = true } = {}) {
  S.undo.push(JSON.stringify(S.project));
  if (S.undo.length > 200) S.undo.shift();
  S.redo = []; S.chOffer = null;
  const had = menuButtonLinks(S.project), pics = postersOf(S.project);
  fn(S.project);
  thumbsFollow(S.project, pics);
  dropLostButtonLinks(S.project, had);
  S.preview = null;
  scheduleSave();
  if (render) renderAll();
}
// what the server made of the project (a disc brought in, a paste, a template), put in
// its place: what was changed while it worked stays (each part one side changed is
// taken from that side), and it never goes into another project (§462)
const askedNow = () => ({ dir: S.dir, was: JSON.stringify(S.project) });
function putAnswer(asked, answer, opts) {
  if (S.dir !== asked.dir) { sayNote(t("answer_other")); return false; }
  let next = answer;
  if (JSON.stringify(S.project) !== asked.was) {
    try { next = JSON.parse(JSON.stringify(bothChanges(JSON.parse(asked.was), S.project, answer))); } catch (e) { alert(t("answer_changed")); return false; }
  }
  commit((p) => { for (const k of Object.keys(p)) delete p[k]; Object.assign(p, next); }, opts);
  return true;
}
function bothChanges(was, now, answer) {
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  if (same(answer, was) || same(answer, now)) return now;
  if (same(now, was)) return answer;
  const list = (x) => Array.isArray(x) && x.every((y) => y?.id), plain = (x) => x && typeof x === "object" && !Array.isArray(x);
  if (list(was || []) && list(now || []) && list(answer || [])) {
    const by = (l, id) => (l || []).find((x) => x.id === id), out = [];
    for (const x of now || []) { const y = bothChanges(by(was, x.id), x, by(answer, x.id)); if (y !== undefined) out.push(y); }
    for (const x of answer || []) if (!by(now, x.id) && bothChanges(by(was, x.id), undefined, x) !== undefined) out.push(x);
    return out;
  }
  if (!plain(was) || !plain(now) || !plain(answer)) throw new Error("both changed");
  const out = {};
  for (const k of new Set([...Object.keys(now), ...Object.keys(answer)])) { const y = bothChanges(was[k], now[k], answer[k]); if (y !== undefined) out[k] = y; }
  return out;
}
// A chapter's thumbnail chosen (or automatic again), on every menu button that
// shows it: a chapter menu made ordinary menus follows too (DECISIONS §454)
const postersOf = (p) => new Map((p?.titles || []).map((ti) => [ti.id, chapterEntries(ti)]));
function thumbsFollow(p, before) {
  for (const ti of p?.titles || []) {
    const was = before.get(ti.id);
    if (!was) continue;
    chapterEntries(ti).forEach((c, i) => {
      const old = was.find((x) => Math.abs(x.time - c.time) < 0.0005);
      if (!old || old.poster === c.poster) return;
      for (const m of p.menus || []) for (const b of m.buttons || []) {
        if (!b.thumbnail || b.action !== `chapter:${ti.id}:${i + 1}`) continue;
        if (c.poster != null) b.thumbnail.time = c.poster; else delete b.thumbnail.time;
      }
    });
  }
}
// "menu:<menu>:<button>" of each button the project has
const menuButtonLinks = (p) => new Set((p?.menus || []).flatMap((m) => (m.buttons || []).map((b) => `menu:${m.id}:${b.id}`)));
// a link to a button that is gone (deleted, made text) opens its menu as usual;
// in a script's text too, for a button the edit took away (`had`: the links
// before it), so a script naming a button not made yet keeps it
function dropLostButtonLinks(p, had) {
  const has = (mid, bid) => ((p.menus || []).find((m) => m.id === mid)?.buttons || []).some((b) => b.id === bid);
  const fix = (a) => {
    const m = /^menu:([^:]+):(.+)$/.exec(a || "");
    return m && !has(m[1], m[2]) ? `menu:${m[1]}` : a;
  };
  if (!p.disc) return;
  if (had) for (const k of Object.keys(p.scripts || {}))
    p.scripts[k] = p.scripts[k].replace(/\bmenu:[A-Za-z0-9_-]+:[A-Za-z0-9_-]+(?![A-Za-z0-9_:-])/g, (a) => (had.has(a) ? fix(a) : a));
  p.disc.first_play = fix(p.disc.first_play);
  if (p.disc.title_key) p.disc.title_key = fix(p.disc.title_key);
  for (const ti of p.titles || []) if (ti.end_action) ti.end_action = fix(ti.end_action);
  for (const pl of p.playlists || []) if (pl.end_action) pl.end_action = fix(pl.end_action);
  for (const m of p.menus || []) {
    if (m.end_action) m.end_action = fix(m.end_action);
    for (const b of m.buttons || []) { b.action = fix(b.action); if (b.override) b.override = fix(b.override); }
  }
}
// what a step of Undo or Redo changed, by the names of the project's list: it
// is often not in view (DECISIONS §461)
function changedText(a, b) {
  const same = (x, y) => JSON.stringify(x) === JSON.stringify(y), out = [], lists = ["titles", "menus", "playlists"];
  for (const k of lists) {
    const A = a[k] || [], B = b[k] || [];
    for (const id of new Set([...B, ...A].map((x) => x.id))) {
      const x = A.find((v) => v.id === id), y = B.find((v) => v.id === id);
      if (!same(x, y)) out.push(t(`chg_${k}`, { n: shortName((y || x).name || id, 24) }));
    }
    if (!same(A, B) && !out.length) out.push(t("chg_order"));
  }
  const rest = (p) => Object.entries(p).filter(([k]) => !lists.includes(k));
  if (!same(rest(a), rest(b))) out.push(t("chg_disc"));
  return out.slice(0, 2).join(t("clip_list_sep")) + (out.length > 2 ? t("chg_more", { n: out.length - 2 }) : "");
}
function stepTo(from, to, said) {
  if (!from.length) return;
  const was = S.project;
  S.chOffer = null; to.push(JSON.stringify(was));
  S.project = JSON.parse(from.pop());
  S.preview = null; scheduleSave(); renderAll();
  const what = changedText(was, S.project);
  if (what) sayNote(t(said, { what }));
}
function undo() { stepTo(S.undo, S.redo, "undone"); }
function redo() { stepTo(S.redo, S.undo, "redone"); }
// Saving (DECISIONS §192). Each save says which project it is (the folder)
// and the revision of the file the page read; the server refuses one meant
// for another project or made from an older revision. One save is under way
// at a time, so each carries the revision the one before it returned.
function scheduleSave() {
  S.edits = (S.edits || 0) + 1;
  // (a failed save stays said, in the banner too, until one succeeds)
  if (!S.saveProblem) S.saveState = "unsaved";
  renderTopbar();
  clearTimeout(S.saveTimer);
  // (a project changed elsewhere waits for the person's choice, not a timer)
  if (!S.saveProblem?.conflict) S.saveTimer = setTimeout(save, 500);
}
// a browser keeps a request alive past the page (keepalive) only up to 64 KiB
const KEEPALIVE_BYTES = 60000;
const saveTag = () => Math.random().toString(36).slice(2) + Date.now().toString(36);
function saveRequest(extra) {
  const body = JSON.stringify({ project: S.project, dir: S.dir, ...extra });
  return { body, small: new Blob([body]).size <= KEEPALIVE_BYTES };
}
// one save sent: the request leaves before this returns (so it can be sent
// as the page goes), the answer is taken when it comes. A save sent after
// it (`follows`, on leaving the page) makes its answer of no account.
function sendSave({ force = false, follows } = {}) {
  const edits = S.edits || 0, tag = saveTag(), dir = S.dir, id = (S.saveSeq = (S.saveSeq || 0) + 1);
  const req = saveRequest(force ? { force: true, tag } : { rev: S.rev ?? undefined, tag, follows });
  S.saveState = "saving"; S.savingTag = tag; S.savingEdits = edits; S.savingSmall = req.small;
  const mine = (async () => {
    let ok = false;
    try {
      const r = await api("/api/project", { method: "PUT", raw: req.body, keepalive: req.small });
      if (S.saveSeq !== id) return true;
      if (dir === S.dir) {         // (else: answered after another project was opened)
        S.check = r.check; S.rev = r.rev; S.saveProblem = null;
        menuCheckLater();
        S.saveState = (S.edits || 0) === edits ? "saved" : "unsaved";
      }
      ok = true;
    } catch (e) {
      if (S.saveSeq !== id) return false;
      console.error(e);
      if (dir === S.dir) {
        const code = e.data?.code;
        S.saveState = "error";
        S.saveProblem = { text: errText(e), conflict: code === "save_conflict" || code === "save_other_project", code };
        // (a disk that said no may say yes later: tried again, the banner staying)
        if (!S.saveProblem.conflict) { clearTimeout(S.saveTimer); S.saveTimer = setTimeout(save, 5000); }
      }
    }
    S.saving = null;
    return ok;
  })();
  S.saving = mine;
  renderTopbar();
  return mine;
}
// true when the project is on disk as the page had it when the save was
// sent (an edit made meanwhile is saved by its own timer; see flushSave);
// false when it could not be saved, which the banner then says
async function save({ force = false } = {}) {
  clearTimeout(S.saveTimer); S.saveTimer = null;
  while (S.saving) await S.saving;
  if (!P()) return true;
  if (S.saveProblem?.conflict && !force) return false;
  const ok = await sendSave({ force });
  renderTopbar(); renderStatus();
  refreshEncodeStatus();
  return ok;
}
// everything the page has, on disk: what Build, Check and leaving the
// project wait for. Resolves false when it cannot be saved.
async function flushSave() {
  if (!P()) return true;
  for (let i = 0; i < 20; i++) {
    if (!S.saving && S.saveState === "saved") return true;
    if (!(await save())) return false;
  }
  return S.saveState === "saved";
}
// the Mac app calls this before it quits or closes the window, and waits
window.oncemoreFlush = () => { prefFlush(); return flushSave(); };
// before something that reads the saved project (Build, Check, Transcode):
// false, and said, when the project cannot be saved; nothing then runs on
// the older file
async function savedOrSay() {
  if (await flushSave()) return true;
  alert(`${t("save_failed_stop")}\n${saveProblemText()}`);
  return false;
}
function saveProblemText() {
  const sp = S.saveProblem;
  if (!sp) return "";
  return sp.code === "project_gone" ? t("err_project_gone", { dir: S.dir }) : sp.code === "save_conflict" ? t("save_conflict") : sp.code === "save_other_project" ? t("save_other_project") : t("save_failed", { why: sp.text });
}
// a failed save: a banner that stays until a save succeeds
function renderSaveBanner() {
  const el = $("#save-banner");
  if (!el) return;
  const sp = P() ? S.saveProblem : null;
  el.hidden = !sp;
  if (!sp) { el.innerHTML = ""; return; }
  el.innerHTML = `<span class="save-banner-text">${esc(saveProblemText())}</span><span class="spacer"></span>` +
    (sp.conflict ? `<button class="small" id="save-reload">${t("save_reload")}</button>${sp.code === "save_conflict" ? `<button class="small" id="save-mine">${t("save_mine")}</button>` : ""}`
      : `${sp.code === "project_gone" ? `<button class="small" id="save-find">${esc(t("project_gone_open"))}</button>` : ""}<button class="small" id="save-retry">${t("save_retry")}</button>`);
  if ($("#save-find")) $("#save-find").onclick = () => folderBox("open");
  if ($("#save-retry")) $("#save-retry").onclick = () => save();
  if ($("#save-mine")) $("#save-mine").onclick = () => { if (confirm(t("save_mine_confirm"))) save({ force: true }); };
  if ($("#save-reload")) $("#save-reload").onclick = reloadProject;
}
// the project as it is on disk now (changed elsewhere, or another project
// opened in another window). The same project: what this window had stays
// one Undo away.
async function reloadProject() {
  let r;
  try { r = await api("/api/state"); } catch (e) { alert(errText(e)); return; }
  clearTimeout(S.saveTimer); S.saveTimer = null;
  if (r.dir !== S.dir || !r.project || !P()) { S.saveProblem = null; S.saveState = "saved"; projectSwitched(r); return; }
  S.undo.push(JSON.stringify(S.project)); S.redo = [];
  applyState(r);
  S.saveProblem = null; S.saveState = "saved"; S.preview = null; S.probes = {};
  const sel = S.sel || {};
  // (a chapter menu the app makes is a menu too: allMenuIds)
  const ids = sel.view === "menu" ? allMenuIds() : (P()[{ title: "titles", playlist: "playlists" }[sel.view]] || []).map((x) => x.id);
  if (sel.id && !ids.includes(sel.id)) S.sel = { view: "disc" };
  S.element = null; S.sels = [];
  renderAll(); refreshEncodeStatus();
}
// leaving the page (the window closed, the tab reloaded): what is not saved
// yet is sent in a request the browser finishes after the page is gone
// (fetch keepalive: it carries the token header, which a beacon cannot). It
// follows the save under way, if any: the server takes it after that one.
// false when what there was to save is too large to be sent this way.
function saveOnLeave() {
  if (!P() || S.saveProblem?.conflict) return true;
  const edits = S.edits || 0;
  if (S.saving ? S.savingEdits === edits : S.saveState === "saved") return S.saving ? S.savingSmall : true;
  clearTimeout(S.saveTimer); S.saveTimer = null;
  sendSave({ follows: S.saving ? S.savingTag : undefined });
  return S.savingSmall;
}
window.addEventListener("pagehide", () => { saveOnLeave(); });
// which titles are already transcoded (encoded into the cache ahead of the build)
function refreshEncodeStatus() {
  clearTimeout(S.encTimer);
  S.encTimer = setTimeout(async () => {
    // (a Blu-ray project's titles too: Transcode now makes them as its build does; §234)
    if (!P() || S.check?.issues?.length) { S.encStatus = null; if (!P() || S.leftTab !== "build") renderSidebar(); return; }
    // (the project as saved, when the page has nothing more: the server reads
    // its own file, not the whole project sent again after each save; §297)
    const saved = S.saveState === "saved" && !S.saving && !S.saveProblem;
    try { S.encStatus = (await api("/api/encode_status", { method: "POST", body: saved ? { dir: S.dir } : { project: S.project } })).titles; }
    catch (e) { S.encStatus = null; }
    // (the Build panel shows none of it: left as it is, with what is typed there; §260)
    if (S.leftTab !== "build") renderSidebar();
  }, 800);
}
async function transcode(ids) {
  askToNotify();
  if (!(await savedOrSay())) return;
  let r;
  try { r = await api("/api/transcode", { method: "POST", body: { titles: ids || null } }); }
  catch (e) { alert(errText(e)); return; }
  followTranscode(r.job);
}
// (also after the page is opened again while one runs). kind "slideshows":
// slideshows rendered as a job, said in the same place with its Cancel
// (§281). What it ended with: { ok, error, cancelled }.
async function followTranscode(id, kind = "transcode") {
  const ss = kind === "slideshows";
  S.transcoding = { id, kind, next: 0, text: t(ss ? "rendering" : "transcoding"), done: false };
  // (a slideshow's step: "Rendering 1 of 3: name…")
  const ssText = () => t("rendering_n", { i: S.transcoding.i || 1, n: S.transcoding.n || 1,
    t: (P()?.titles || []).find((x) => x.id === S.transcoding.item)?.name || S.transcoding.item || "" });
  renderStatus();
  let cancelled = false;
  for (let misses = 0; ;) {
    let j;
    try { j = await api(`/api/jobs/${id}?since=${S.transcoding.next}`); misses = 0; S.transcoding.lost = false; }
    catch (e) {
      // gone (the app restarted): stop; not answering: try again, and after
      // a while say so in the status bar and keep asking, more slowly (§334)
      if (e.status === 404) { S.transcoding.error = errText(e); break; }
      if (++misses > JOB_MISSES && !S.transcoding.lost) { S.transcoding.lost = true; S.transcoding.text = t("job_lost"); renderStatus(); }
      await new Promise((res) => setTimeout(res, S.transcoding.lost ? JOB_LOST_POLL : 1000));
      continue;
    }
    if (S.transcoding.text === t("job_lost")) S.transcoding.text = t("transcoding");
    S.transcoding.next = j.next;
    Object.assign(S.transcoding, { elapsed: j.elapsed, remaining: j.remaining, cancelling: j.cancelling, paused: j.paused, pausable: j.pausable });
    for (const ev of j.events) {
      if (ss) {
        if (ev.event === "work") S.transcoding.n = Object.keys(ev.items || {}).length;
        if (ev.event === "step" && ev.item) { S.transcoding.i = (S.transcoding.i || 0) + 1; S.transcoding.item = ev.item; S.transcoding.text = ssText(); }
        if (ev.event === "progress" && ev.item) S.transcoding.text = `${ssText()} ${Math.round(ev.fraction * 100)}%`;
      } else {
        if (ev.event === "step" && ev.item) S.transcoding.text = `${t("transcoding")} ${ev.item}`;
        if (ev.event === "progress") S.transcoding.text = `${t("transcoding")} ${ev.item || ""} ${Math.round(ev.fraction * 100)}%`;
      }
      if (ev.event === "error" && ev.cancelled) cancelled = true;
      if (ev.event === "error" && !ev.cancelled) S.transcoding.error = jobError(ev);
    }
    renderStatus();
    if (j.done) break;
    await new Promise((res) => setTimeout(res, 500));
  }
  S.transcoding.done = true;
  const error = S.transcoding.error;
  jobEnded(kind, !error, error);
  if (error) alert(error);
  S.transcoding = null;
  renderStatus(); refreshEncodeStatus();
  return { ok: !error && !cancelled, error, cancelled };
}

async function refreshMedia() {
  try { S.media = (await api("/api/state")).media; } catch (e) { console.error(e); }
  renderSidebar();
}

// ---------------------------------------------------------------- rendering
function renderAll() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  document.querySelectorAll("[data-i18n-title]").forEach((el) => (el.title = t(el.dataset.i18nTitle)));
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nAria)));
  renderMenubar(); renderTopbar(); renderToolbar(); renderWorkspaces(); renderLeft(); renderCenterHead(); renderMain();
  renderInspector(); renderTimeline(); renderStatus(); renderAssist(); markFrame();
}
function renderTopbar() {
  const label = P()?.disc?.label || "";
  $("#disc-name").textContent = label;
  const st = $("#save-state");
  st.textContent = P() ? t({ saved: "saved", saving: "saving", unsaved: "unsaved", error: "save_error" }[S.saveState]) : "";
  st.className = "save-state" + (S.saveState === "error" ? " err" : "");
  renderSaveBanner();
  // the window title names the project, with * while it has unsaved changes
  document.title = P() ? `${label}${S.saveState === "saved" ? "" : " *"} - oncemore` : "oncemore";
}
// The Tools panel under the menu bar: selection, text and zoom for the menu
// viewer, new button / rectangle, a menu from a Photoshop file, Preview.
function renderToolbar() {
  const bar = $("#tools"), onMenu = S.sel.view === "menu" && !!curMenu(), tool = S.tool || "select";
  const b = (attrs, title, icon, on = false, enabled = true) => `<button ${attrs} class="tool ${on ? "on" : ""}" title="${esc(title)}" ${enabled ? "" : "disabled"}>${icon}</button>`;
  bar.innerHTML = !P() ? "" : [
    b('data-tool="select"', `${t("tool_select")} (V)`, ICONS.select, tool === "select", onMenu),
    b('data-tool="rotate"', `${t("tool_rotate")} (R)`, ICONS.rotate, tool === "rotate", onMenu),
    b('data-tool="text" id="add-text"', `${t("tool_text")} (T)`, ICONS.text, tool === "text", onMenu),
    b('data-tool="zoom"', `${t("tool_zoom")} (Z)`, ICONS.zoom, tool === "zoom", onMenu),
    `<span class="sep"></span>`,
    onMenu && full("menu_buttons", curMenu().buttons.length) ? `<button id="add-btn" class="tool" data-limit="menu_buttons" title="${esc(limitText("menu_buttons"))}" disabled>${ICONS.button}</button>`
      : b('id="add-btn"', t("add_button"), ICONS.button, false, onMenu),
    b('id="add-shape"', t("add_shape"), ICONS.rect, false, onMenu),
    b('id="add-picture"', t("add_picture"), ICONS.picture, false, onMenu),
    `<span class="sep"></span>`,
    b('id="tool-psd"', onMenu && curMenu().psd ? t("cmd_edit_psd") : t("tool_import_psd"), ICONS.psd),
    b('id="tool-preview"', `${t("cmd_preview")} (${keyLabel("shift+space")})`, ICONS.preview, false, (P().titles || []).length > 0),
  ].join("");
  bar.querySelectorAll("[data-tool]").forEach((x) => (x.onclick = () => setTool(x.dataset.tool)));
  const on = (id, fn) => { const x = $(id); if (x) x.onclick = fn; };
  on("#add-btn", addMenuButton);
  on("#add-shape", addMenuShape);
  on("#add-picture", pickMenuPicture);
  on("#tool-psd", () => (onMenu && curMenu().psd ? editPsd() : pickPsd()));
  on("#tool-preview", () => runCommand("preview"));
}
// small line icons for the tool buttons (drawn here; no images)
const svg = (d, extra = "") => `<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" ${extra}>${d}</svg>`;
const ICONS = {
  select: svg('<path d="M3 1.5v11.5l3-3 2 4.5 1.8-.8-2-4.4H12z" fill="currentColor"/>'),
  text: svg('<path d="M2.5 2.5h11v2.5h-1.3l-.4-1.2H9v8.7l1.4.4V14H5.6v-1.1l1.4-.4V3.8H4.2l-.4 1.2H2.5z" fill="currentColor"/>'),
  zoom: svg('<circle cx="6.5" cy="6.5" r="4.2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M9.6 9.6l4.6 4.6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>'),
  rotate: svg('<path d="M12.6 8.6A4.8 4.8 0 1 1 10.8 4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><path d="M9.2 1.6l3.6 1.9-2.6 3.1z" fill="currentColor"/>'),
  button: svg('<rect x="1.5" y="4" width="13" height="8" rx="2" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M5 8h6" stroke="currentColor" stroke-width="1.4"/>'),
  rect: svg('<rect x="2" y="3" width="12" height="10" fill="currentColor"/>'),
  picture: svg('<rect x="2" y="3" width="12" height="10" rx="1"/><path d="M3 12l3.5-4 2.5 3 1.5-1.5L13 12"/><circle cx="10.5" cy="6" r="1"/>'),
  psd: svg('<rect x="1.5" y="1.5" width="13" height="13" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M4 4.5h8M4 7.5h8M4 10.5h5" stroke="currentColor" stroke-width="1.3"/>'),
  preview: svg('<circle cx="8" cy="8" r="6.3" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="8" cy="8" r="1.4" fill="currentColor"/><path d="M11 10.5l4 2.3-4 2.2z" fill="currentColor"/>'),
  import: svg('<path d="M8 1.5v8M4.5 6l3.5 3.5L11.5 6" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M2 11v3h12v-3" fill="none" stroke="currentColor" stroke-width="1.5"/>'),
  slideshow: svg('<rect x="1.5" y="3" width="13" height="10" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M4 11l3-3.5 2 2 1.5-1.5 2 3z" fill="currentColor"/><circle cx="11" cy="6" r="1" fill="currentColor"/>'),
  menu: svg('<rect x="1.5" y="2.5" width="13" height="11" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M4 6h3M4 8.5h3M4 11h3M9 5.5h3.5v3H9z" fill="currentColor" stroke="currentColor" stroke-width=".8"/>'),
  playlist: svg('<path d="M2 3.5h9M2 7h9M2 10.5h6" stroke="currentColor" stroke-width="1.5"/><path d="M10 9.5l4.5 2.5-4.5 2.5z" fill="currentColor"/>'),
  trash: svg('<path d="M3 4.5h10M6 4.5V3h4v1.5M4.5 4.5l.7 9.5h5.6l.7-9.5" fill="none" stroke="currentColor" stroke-width="1.3"/>'),
  timeline: svg('<rect x="1.5" y="3" width="13" height="10" rx="1" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M1.5 6h13M4 3v3M7 3v3M10 3v3M13 3v3" stroke="currentColor"/>'),
  disc: svg('<circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="8" cy="8" r="1.8" fill="none" stroke="currentColor" stroke-width="1.2"/>'),
  video: svg('<rect x="1.5" y="3.5" width="9" height="9" rx="1" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M10.5 7l4-2.5v7l-4-2.5z" fill="currentColor"/>'),
  audio: svg('<path d="M2 6h3l4-3v10l-4-3H2z" fill="currentColor"/><path d="M11 5.5a3.5 3.5 0 010 5M12.8 3.8a6 6 0 010 8.4" fill="none" stroke="currentColor" stroke-width="1.2"/>'),
  image: svg('<rect x="1.5" y="2.5" width="13" height="11" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M3.5 11.5l3.5-4 2.5 2.5 1.5-1.5 2 3z" fill="currentColor"/>'),
  safe: svg('<rect x="1.5" y="2.5" width="13" height="11" fill="none" stroke="currentColor" stroke-width="1.2"/><rect x="4" y="5" width="8" height="6" fill="none" stroke="currentColor" stroke-width="1" stroke-dasharray="1.5 1"/>'),
  play: svg('<path d="M4.5 2.5l9 5.5-9 5.5z" fill="currentColor"/>'),
  pause: svg('<path d="M4 2.5h3v11H4zM9 2.5h3v11H9z" fill="currentColor"/>'),
  stepb: svg('<path d="M3 3h2v10H3zM13 3v10L6 8z" fill="currentColor"/>'),
  stepf: svg('<path d="M11 3h2v10h-2zM3 3v10l7-5z" fill="currentColor"/>'),
  prevch: svg('<path d="M3 2v12M3 3h4" stroke="currentColor" stroke-width="1.4" fill="none"/><path d="M13 5v6L8 8z" fill="currentColor"/>'),
  nextch: svg('<path d="M13 2v12M13 3H9" stroke="currentColor" stroke-width="1.4" fill="none"/><path d="M3 5v6l5-3z" fill="currentColor"/>'),
  addch: svg('<path d="M4 2v12M4 3h5l-1.5 2L9 7H4" stroke="currentColor" stroke-width="1.3" fill="none"/><path d="M11 9v5M8.5 11.5h5" stroke="currentColor" stroke-width="1.5"/>'),
  eye: svg('<path d="M1 8s2.6-4.5 7-4.5S15 8 15 8s-2.6 4.5-7 4.5S1 8 1 8z" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="8" cy="8" r="2.2" fill="currentColor"/>'),
  eyeOff: svg('<path d="M1 8s2.6-4.5 7-4.5S15 8 15 8s-2.6 4.5-7 4.5S1 8 1 8z" fill="none" stroke="currentColor" stroke-width="1.3" opacity=".45"/><path d="M2.5 13.5l11-11" stroke="currentColor" stroke-width="1.4"/>'),
  mtnS: svg('<path d="M3 12l3-4 2 2 2-3 3 5z" fill="currentColor"/>'),
  mtnL: svg('<path d="M0.5 14l4.5-7 3 3.5 3-5 4.5 8.5z" fill="currentColor"/>'),
};
// the panel being worked in gets an amber outline
function markFrame() {
  document.querySelectorAll("[data-frame]").forEach((f) => f.classList.toggle("active-frame", f.dataset.frame === S.activeFrame));
}
document.addEventListener("pointerdown", (ev) => {
  const f = ev.target.closest?.("[data-frame]");
  if (f && S.activeFrame !== f.dataset.frame) { S.activeFrame = f.dataset.frame; markFrame(); }
}, true);
// (and the panel focus moves into from the keyboard: Tab to the Project panel's tabs, then ↑ / ↓; §210)
document.addEventListener("focusin", (ev) => {
  const f = ev.target.closest?.("[data-frame]");
  if (f && S.activeFrame !== f.dataset.frame) { S.activeFrame = f.dataset.frame; markFrame(); }
});
// The menus as validate and build lay them out (§364): texts and buttons
// drawn off the picture or outside the title-safe area (warnings), buttons
// that overlap (issues). The server draws each text for it, so it is asked a
// moment after a save, and what it said last stays shown until it answers.
// A newer check stops the one the server is running, which answers "stale"
// at once: one runs at a time, and the page's other requests never wait
// behind a queue of checks (§374).
function menuCheckLater() {
  clearTimeout(S.menuCheckTimer);
  if (!P() || !((P().menus || []).length || generatedMenus().length)) { S.menuCheck = null; return; }
  const dir = S.dir;
  S.menuCheckTimer = setTimeout(async () => {
    try {
      const r = await api("/api/menu_check", { method: "POST", body: {} });
      if (r.stale || dir !== S.dir || r.rev !== S.rev) return;   // (an earlier save's answer)
      S.menuCheck = r;
      renderStatus();
    } catch (e) { console.error(e); }
  }, 500);
}
function renderStatus() {
  const bar = $("#statusbar");
  if (!P()) { bar.textContent = S.dir; return; }
  const mc = S.menuCheck || {};
  const issues = [...(S.check?.issues || []), ...(mc.issues || [])];
  // (a menu nothing leads to is one warning for all its pages, in the app's words, with a way to it; §451)
  const nav = S.check?.navigation || [], said = new Set(nav.map((n) => `${n.path}: ${n.message}`));
  const lost = assistProblems(nav).filter((x) => x.warn), rest = [...(S.check?.warnings || []).filter((w) => !said.has(w)), ...(mc.warnings || [])];
  const warns = [...lost, ...rest];
  const tl = S.tools, miss = [];
  if (!tl.ffmpeg) miss.push("ffmpeg"); else if (tl.drawtext === false) miss.push("drawtext");
  if (!tl.iso) miss.push("ISO");
  // (the issues are a button that opens them, not a coloured word; §327)
  bar.innerHTML = `${issues.length ? `<button class="small err" id="st-issues">⚠ ${esc(t("issues_show", { n: issues.length }))}</button>` : `<span class="ok" id="st-issues">✓ ${esc(t("no_issues"))}</span>`}
    ${warns.length ? `<span class="warn" id="st-warnings" role="button" tabindex="0">⚠ ${esc(t("n_warnings", { n: warns.length }))}</span>` : ""}
    ${miss.length ? `<span class="warn">${esc(t("tools_missing", { t: miss.join(", ") }))} — <span class="mono">${esc(tl.install || "")}</span></span>` : ""}
    ${S.transcoding ? `<span class="busy" id="st-transcode">${esc(S.transcoding.text)}${S.transcoding.elapsed != null ? ` · ${esc(jobTimes(S.transcoding))}` : ""}</span>
      ${S.transcoding.pausable || S.transcoding.paused ? `<button class="small" id="st-pause" ${S.transcoding.cancelling ? "disabled" : ""}>${t(S.transcoding.paused ? "resume_job" : "pause_job")}</button>` : ""}
      <button class="small" id="st-cancel" ${S.transcoding.cancelling ? "disabled" : ""}>${t(S.transcoding.cancelling ? "cancelling" : "cancel_job")}</button>` : ""}
    ${S.pasteNote ? `<span id="st-paste">${esc(S.pasteNote)}</span>` : ""}
    ${S.rangeNote ? `<span class="warn" id="st-range">${esc(S.rangeNote)}</span>` : ""}
    <span class="spacer"></span><span class="mono">${esc(S.dir)}</span>`;
  $("#st-issues").onclick = () => issues.length && showIssues(issues);
  const sw = $("#st-warnings");
  if (sw) sw.onclick = sw.onkeydown = (ev) => {
    if (ev.type === "keydown" && ev.key !== "Enter" && ev.key !== " ") return;
    openModal(`<h2>${esc(t("warnings"))}</h2><ul class="issues">${lost.map((x, i) => `<li>${esc(x.text)} <button class="small" data-warn-go="${i}">${esc(t("open"))}</button></li>`).join("")}${rest.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>`);
    document.querySelectorAll("#modal-body [data-warn-go]").forEach((b) => (b.onclick = () => {
      const x = lost[Number(b.dataset.warnGo)];
      closeModal(); select(x.kind === "chapters" ? "menu" : x.kind, x.id);
      if (x.element) { S.element = x.element; S.sels = [S.element]; renderMain(); renderInspector(); }
    }));
  };
  const stop = $("#st-cancel");
  const ps = $("#st-pause");
  if (ps) ps.onclick = async () => { const r = await pauseJob(!S.transcoding.paused); if (r != null && S.transcoding) { S.transcoding.paused = r; renderStatus(); } };
  if (stop) stop.onclick = async () => { if (await cancelJob(false) && S.transcoding) { S.transcoding.cancelling = true; renderStatus(); } };
}
// a word in the status bar for ten seconds (where the paste's goes): why a
// key or button did nothing, or what a delete took that Undo brings back (§331)
function sayNote(text) {
  S.pasteNote = text; renderStatus();
  setTimeout(() => { if (S.pasteNote === text) { S.pasteNote = null; renderStatus(); } }, 10000);
}
// a value a field refuses: the field shows `was` (or keeps what was typed
// when `was` is undefined) and says why under it until it is typed in again (§332)
function refuseField(inp, text, was) {
  if (was !== undefined) inp.value = was;
  let n = inp.nextElementSibling?.classList.contains("field-err") ? inp.nextElementSibling : null;
  if (!n) { n = document.createElement("div"); n.className = "hint warn field-err"; inp.insertAdjacentElement("afterend", n); }
  n.textContent = text;
  inp.addEventListener("input", () => n.remove(), { once: true });
}
// what is wrong with an id typed (null: nothing): empty, a character an id
// cannot have or too long (with the id it could be), or taken (§332)
function idProblem(nid, current, taken) {
  if (!nid) return t("id_empty");
  if (!/^[A-Za-z0-9_-]{1,100}$/.test(nid)) return t("id_chars", { x: nid.replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 100) });
  if (nid !== current && taken.includes(nid)) return t("id_used", { x: nid });
  return null;
}
function showIssues(issues, title) {
  const have = new Set(S.media.map((m) => m.path)), missing = P() ? [...assetRefs().keys()].filter((r) => !have.has(r)) : [];
  // chapters after the end (a shorter video put in): one line a title, with
  // what to do about them (§459)
  const past = new Map();
  for (const i of issues) {
    const at = i.code === "chapter_past_end" && /^titles\[(\d+)\]\.chapters/.exec(i.path || ""), ti = at && P()?.titles[Number(at[1])];
    if (ti) past.set(ti.id, [...(past.get(ti.id) || []), i]);
  }
  const alone = issues.filter((i) => ![...past.values()].some((l) => l.includes(i)));
  openModal(`<h2>${esc(title || t("issues", { n: issues.length }))}</h2><ul class="issues">${[...past].map(([id, l]) =>
    `<li>${esc(t("past_end_n", { n: l.length, t: titleName(id), end: l[0].params?.end }))}<div class="row"><button class="small shrink" data-past-open="${esc(id)}">${esc(t("past_end_open"))}</button><button class="small shrink" data-past-del="${esc(id)}">${esc(t("past_end_delete", { n: l.length }))}</button></div></li>`).join("")}${alone.map((i) =>
    `<li>${i.path ? `<span class="path" title="${esc(i.path)}">${esc(pathText(i.path))}</span><br>` : ""}${esc(errText(i))}</li>`).join("")}</ul>
    ${missing.length ? `<div class="dlg-buttons issues-replace"><span class="spacer"></span>${missing.map((r, i) => `<button data-replace="${i}" title="${esc(r)}">${esc(t("issues_replace", { file: r.replace(/^media\//, "") }))}</button>`).join("")}</div>` : ""}`);
  // (a button for each missing file, not the first alone; §327)
  document.querySelectorAll("#modal-body [data-past-open]").forEach((b) => (b.onclick = () => { closeModal(); select("title", b.dataset.pastOpen); }));
  document.querySelectorAll("#modal-body [data-past-del]").forEach((b) => (b.onclick = () => {
    const id = b.dataset.pastDel, end = Number(past.get(id)[0].params.end);
    closeModal(); select("title", id);
    commit((p) => { const ti = p.titles.find((x) => x.id === id); setChapters(ti, chapterEntries(ti).filter((c) => c.time < end)); });
  }));
  document.querySelectorAll("#modal-body [data-replace]").forEach((b) => (b.onclick = () => replaceAssetBox(missing[Number(b.dataset.replace)])));
}
// asked for before a wait: true after it when another dialog was opened meanwhile, which
// is in use: one that comes late does not take its place (§462)
const dialogLate = () => { const n = S.modalNo; return () => n !== S.modalNo; };
function openModal(html, cls) {
  S.modalNo = (S.modalNo || 0) + 1;
  // (what had focus before the dialog gets it back when the dialog closes;
  // a dialog that replaces another keeps the first one's; §210)
  if ($("#modal").hidden) {
    const a = document.activeElement;
    S.modalFrom = a && a !== document.body && !a.closest?.(".popup") ? a : popupFrom();
  }
  modalGone();                 // (the dialog shown before is replaced)
  $("#modal-body").innerHTML = html; $("#modal .modal-card").classList.remove("help-card", "fixed-buttons"); $("#modal").hidden = false;
  if (cls) $("#modal .modal-card").classList.add(cls);
  // (focus in the dialog, not left on the app behind it, which Tab reached
  // and changed while a dialog was waiting to put its result in; §155)
  const first = modalFocusables()[0];
  if (first && !$("#modal").contains(document.activeElement)) first.focus({ preventScroll: true });
}
function modalFocusables() {
  return [...$("#modal").querySelectorAll("button, input, select, textarea, a[href], [tabindex]:not([tabindex='-1'])")]
    .filter((el) => !el.disabled && !el.hidden && el.offsetParent !== null && el.type !== "file");
}
function closeModal() {
  const was = !$("#modal").hidden, from = S.modalFrom;
  $("#modal").hidden = true; modalGone();
  if (!was) return;
  S.modalFrom = null;
  // (unless something else has taken focus since)
  const a = document.activeElement;
  if (from?.isConnected && from.offsetParent !== null && !from.disabled && (!a || a === document.body || $("#modal").contains(a))) from.focus({ preventScroll: true });
}
// what a dialog does when it goes, closed or replaced (S.onModalGone, set
// after openModal): the names dialog stops reading its recording (§204)
function modalGone() {
  const f = S.onModalGone;
  S.onModalGone = null;
  if (f) try { f(); } catch (e) { /* (a dialog's own tidying never stops another) */ }
}

// The Project frame: Project (every element and asset in one list with its
// type, length and state), Menus (menus and their buttons) and Timelines
// (titles with their chapters and encode state).
// `el`'s contents made `html`, keeping each element that is still there (the
// same tag and the same data-view, data-id and data-media) and changing only
// its attributes and text; the others are replaced. Handlers are set again by
// whoever draws (as `on...` properties), as after innerHTML.
function morphInto(el, html) {
  const tpl = document.createElement("template");
  tpl.innerHTML = html;
  morphKids(el, tpl.content);
}
const MORPH_KEYS = ["data-view", "data-id", "data-media", "id"];
function morphKids(a, b) {
  const ac = [...a.childNodes], bc = [...b.childNodes];
  if (ac.length !== bc.length) { a.replaceChildren(...bc); return; }
  ac.forEach((x, i) => {
    const y = bc[i];
    if (x.nodeType !== y.nodeType || x.nodeName !== y.nodeName
        || (x.nodeType === 1 && MORPH_KEYS.some((k) => x.getAttribute(k) !== y.getAttribute(k)))) a.replaceChild(y, x);
    else if (x.nodeType === 1) {
      for (const { name } of [...x.attributes]) if (!y.hasAttribute(name)) x.removeAttribute(name);
      for (const { name, value } of [...y.attributes]) if (x.getAttribute(name) !== value) x.setAttribute(name, value);
      morphKids(x, y);
    } else if (x.nodeValue !== y.nodeValue) x.nodeValue = y.nodeValue;
  });
}
function renderSidebar() {
  const sb = $("#sidebar");
  if (!P()) { sb.innerHTML = ""; return; }
  const tab = S.leftTab || "project";
  if (tab === "build") return renderBuild(sb);
  if (tab === "menus") return renderMenusPanel(sb);
  if (tab === "timelines") return renderTimelinesPanel(sb);
  const rowFocused = !!document.activeElement?.matches?.(PROJECT_ROWS) && sb.contains(document.activeElement);
  const v = S.sel;
  const enc = (id) => (S.encStatus && id in S.encStatus ? `<span class="enc ${S.encStatus[id] ? "ok" : ""}" title="${esc(t(S.encStatus[id] ? "transcoded" : "not_transcoded"))}"></span>` : `<span class="enc none"></span>`);
  const q = (S.search || "").toLowerCase(), hit = (...xs) => !q || xs.some((x) => String(x || "").toLowerCase().includes(q));
  const row = (view, id, ico, label, type, len, mark = "", extra = "") => !hit(label, id, type) ? "" :
    `<div class="nav-item prow ${(v.view === view && v.id === id) || (view === "settings" && v.view === "disc") ? "active" : ""}" data-view="${view}" data-id="${esc(id || "")}" ${extra}>
      <span class="c-name"><span class="ico k-${view}">${ICONS[ico] || ico}</span>${mark}<span class="name">${esc(label)}</span></span><span class="c-type">${esc(type)}</span><span class="c-len">${esc(len)}</span></div>`;
  const len = (path) => { const pr = path && S.probes[path]; return pr && pr.duration ? fmtTime(pr.duration, false) : ""; };
  const titles = (P().titles || []).map((ti) => row("title", ti.id, ti.slideshow ? "slideshow" : "timeline", ti.name || ti.id,
    t(ti.slideshow ? "slideshow" : ti.clips ? "type_clips" : "type_timeline"), isSlot(ti) ? t("status_slot") : len(ti.source), enc(ti.id))).join("");
  const names = namesPages();
  const menus = (P().menus || []).map((m) => row("menu", m.id, "menu", m.id, names[m.id] || t("menu"), t("n_buttons", { n: (m.buttons || []).length }))).join("");
  const gen = generatedMenus().map((g) => row("menu", g.id, "menu", menuName(g.id), t("type_chapter_menu"), "", "", `title="${esc(g.id)}"`)).join("");
  const pls = (P().playlists || []).map((pl) => row("playlist", pl.id, "playlist", pl.name || pl.id, t("playlist"), t("n_items", { n: pl.items.length }))).join("");
  const chosen = mediaChoice();
  const media = S.media.filter((m) => hit(m.path, t("kind_" + m.kind))).map((m) => `<div class="media-item prow ${chosen.includes(m.path) ? "selected" : ""}" data-media="${esc(m.path)}" draggable="true">
      <span class="c-name"><span class="ico">${{ video: ICONS.video, audio: ICONS.audio, image: ICONS.image, subtitle: "≣", design: ICONS.psd, font: "Aa" }[m.kind] || "·"}</span><span class="name" title="${esc(m.linked ? `${m.path} → ${m.linked}` : m.path)}">${esc(m.path.replace(/^media\//, ""))}${m.linked ? ` <span class="muted" title="${esc(t("linked_hint"))}">⇢</span>` : ""}</span></span>
      <span class="c-type">${esc(t("kind_" + m.kind))}</span><span class="c-len">${len(m.kind === "video" || m.kind === "audio" ? m.path : null) || fmtBytes(m.bytes)}</span></div>`).join("");
  const ups = Object.entries(S.uploads).map(([n, pct]) => `<div class="media-item prow"><span class="c-name"><span class="name">${esc(n)}</span></span><span class="c-type">${t("importing")}</span><span class="c-len">${pct}%</span></div>`).join("");
  const sel = (P().titles || []).find((x) => v.view === "title" && x.id === v.id);
  const prev = S.selectedMedia ? S.media.find((m) => m.path === S.selectedMedia) : null;
  const selMenu = v.view === "menu" ? (P().menus || []).find((x) => x.id === v.id) : null;
  const thumbPath = prev ? (prev.kind === "image" ? imgUrl("file", { path: prev.path }) : prev.kind === "video" ? imgUrl("frame", { path: prev.path, t: 1, w: 160 }) : "")
    : sel && sel.source && !sel.slideshow ? imgUrl("frame", { path: sel.source, t: 1, w: 160 })
    : selMenu && selMenu.background ? imgUrl("file", { path: selMenu.background })
    : selMenu && selMenu.background_video ? imgUrl("frame", { path: selMenu.background_video, t: 0, w: 160 }) : "";
  const name = prev ? prev.path.replace(/^media\//, "") : v.view === "disc" ? P().disc.label : sel ? sel.name || sel.id : (v.id || P().disc.label);
  const count = (P().titles || []).length + (P().menus || []).length + (P().playlists || []).length + S.media.length;
  const durOf = sel && !sel.slideshow ? len(sel.source) : prev ? len(prev.kind === "video" || prev.kind === "audio" ? prev.path : null) : "";
  const pi = prev ? S.probes[prev.path] : sel ? S.probes[sel.source] : null;
  const dims = pi && pi.width ? `${pi.width}×${pi.height}` : "";
  // (drawn again in place: a row that stays keeps its element, so the one
  // under the pointer, with focus, or just found is not swapped for a copy
  // when the durations come in; §393)
  morphInto(sb, `
    <div class="proj-preview nav-item ${v.view === "disc" && !prev ? "active" : ""}" data-view="disc" data-id="" title="${esc(t("prop_disc"))}">
      <span class="disclose" aria-hidden="true">▾</span>
      <div class="thumb">${thumbPath ? `<img src="${thumbPath}" alt="">` : `<div class="ph">${ICONS.disc}</div>`}<span class="tplay" aria-hidden="true">${ICONS.play}</span></div>
      <div class="info"><b>${esc(name)}</b><span>${esc(prev ? t("kind_" + prev.kind) : t(v.view === "title" ? "type_timeline" : v.view === "menu" ? "menu" : v.view === "playlist" ? "playlist" : "disc"))}${dims ? ", " + dims : ""}</span>
      <span>${esc(durOf || t("n_items", { n: count }))}</span></div></div>
    <div class="proj-table" role="listbox" aria-label="${esc(t("project"))}">
      <div class="prow phead" aria-hidden="true"><span class="c-name">${t("col_name")}</span><span class="c-type">${t("col_type")}</span><span class="c-len">${t("col_duration")}</span></div>
      ${titles || pls || menus || media ? row("settings", "", "disc", t("disc_settings_row"), t("disc"), "") : ""}
      ${titles}${pls}${menus}${gen}${media}${ups}
      ${(P().titles || []).length ? "" : `<div class="hint" id="empty-hint" style="padding:8px">${esc(emptyHint())}</div>`}
    </div>
    ${assistOn() ? "" : nextStepHtml()}
    <div class="panel-foot">
      <button class="ficon" id="dropzone" title="${esc(t("add_files"))}">${ICONS.import}</button>
      <button class="ficon" id="add-slideshow" title="${esc(t("add_slideshow"))} — ${esc(t("slideshow_hint"))}">${ICONS.slideshow}</button>
      <button class="ficon" id="add-menu" title="${esc(t("add_menu_short"))}">${ICONS.menu}</button>
      <button class="ficon" id="add-playlist" title="${esc(t("add_playlist_short"))}">${ICONS.playlist}</button>
      <span class="spacer"></span>
      <button class="ficon" id="trash" title="${esc(t(prev ? "remove_media" : "delete_item"))}" ${prev || (LISTS[v.view] && v.id && editing()) ? "" : "disabled"}>${ICONS.trash}</button>
    </div>`);
  sb.querySelectorAll(".nav-item").forEach((el) => (el.onclick = () => (el.dataset.view === "settings" ? select("disc") : select(el.dataset.view, el.dataset.id))));
  rovingRows(sb, rowFocused);
  bindLinkSources(sb);
  sb.querySelectorAll(".media-item[data-media]").forEach((el) => {
    el.onclick = (e) => {
      // Cmd/Ctrl-click: more files, in the order clicked (Join files into one title, §205)
      const path = el.dataset.media, more = e.metaKey || e.ctrlKey;
      const had = mediaChoice();
      S.mediaSels = more ? (had.includes(path) ? had.filter((x) => x !== path) : [...had, path]) : [path];
      S.selectedMedia = more ? S.mediaSels[S.mediaSels.length - 1] || null : path;
      S.element = null; renderSidebar(); renderInspector();
    };
    // dragged onto a menu: a button for a video, a picture, the menu's music … (bindLinkDrop)
    el.ondragstart = (e) => { e.dataTransfer.setData(MEDIA_TYPE, el.dataset.media); e.dataTransfer.effectAllowed = "copyLink"; };
  });
  $("#add-menu").onclick = addMenu;
  $("#add-playlist").onclick = addPlaylist;
  $("#add-slideshow").onclick = addSlideshow;
  $("#dropzone").onclick = pickFiles;
  $("#trash").onclick = () => runCommand("delete");
  bindNextStep(sb);
  // durations of titles and media fill in as they are probed
  const want = [...(P().titles || []).filter((x) => x.source && !x.slideshow).map((x) => x.source), ...S.media.filter((m) => m.kind === "video" || m.kind === "audio").map((m) => m.path)]
    .filter((x) => !S.probes[x]);
  if (want.length && !S.probing) {
    S.probing = true;
    Promise.all(want.slice(0, 12).map(probe)).finally(() => { S.probing = false; if ((S.leftTab || "project") === "project") renderSidebar(); });
  }
}
// The Project panel's list is one Tab stop (§212): the chosen row has tabindex 0, the others
// -1; ↑ / ↓ / Home / End (projectKeys) move the choice and focus goes with it, Enter opens
// the row, Delete / Backspace deletes it (asking first). A row that had focus before the
// list was drawn again gives it to the row chosen now.
const PROJECT_ROWS = ".nav-item[data-view], .media-item[data-media]";
function chosenRow(rows) {
  return (S.selectedMedia && rows.find((r) => r.dataset.media === S.selectedMedia))
    || rows.find((r) => r.classList.contains("active") && !S.selectedMedia) || null;
}
function rovingRows(sb, refocus) {
  const rows = [...sb.querySelectorAll(PROJECT_ROWS)], cur = chosenRow(rows) || rows[0];
  for (const r of rows) {
    r.tabIndex = r === cur ? 0 : -1;
    if (r.closest(".proj-table")) { r.setAttribute("role", "option"); r.setAttribute("aria-selected", String(r === cur)); }
  }
  if (refocus && cur) { cur.focus({ preventScroll: true }); cur.scrollIntoView({ block: "nearest" }); }
}
$("#sidebar").addEventListener("keydown", (e) => {
  const row = e.target;
  if (!row.matches?.(PROJECT_ROWS) || imeComposing(e) || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
  if (e.key !== "Enter" && e.key !== "Delete" && e.key !== "Backspace") return;
  e.preventDefault(); e.stopPropagation();
  if (e.key === "Enter") row.click();
  else if (row.dataset.media) removeMedia(mediaChoice().includes(row.dataset.media) ? mediaChoice() : row.dataset.media);
  else if (LISTS[row.dataset.view]) deleteItem(row.dataset.view, row.dataset.id);
});
// The project with no title yet says where things are (DECISIONS §199): the
// menu names are the menu bar's own, so the words cannot name a panel that
// is not there.
function emptyHint() {
  const where = { file: t("m_file"), import: t("m_import_as"), files: t("cmd_import_files"), add: t("add_as_title"), props: t("properties") };
  return t(S.media.some((m) => m.kind === "video") ? "no_titles_media" : "no_titles", where);
}
// What to do next, said lightly under the project's list (§199): after a
// recording is added, make chapters; with chapters, check; once checked
// (and nothing changed since), build. One line and a button; × hides it
// until the step changes.
function nextStep() {
  const p = P();
  if (!p) return null;
  const titles = p.titles || [];
  if (!titles.length) return mediaOf("video").length ? { id: "title", cmd: "new_timeline" } : null;
  const plain = titles.find((x) => !x.slideshow && !isSlot(x) && chaptersOf(x).length <= 1);
  if (plain && !(S.nextSkipChapters || {})[plain.id]) return { id: "chapters:" + plain.id, title: plain.id };
  if (S.checkedProject === JSON.stringify(S.project)) return { id: "build", cmd: "ws_build" };
  return { id: "check", cmd: "check" };
}
function nextStepHtml() {
  const n = nextStep();
  if (!n || S.nextHidden === n.id) return "";
  const kind = n.id.split(":")[0];
  const text = kind === "chapters" ? t("next_chapters", { t: shortName(titleName(n.title)) }) : t("next_" + kind);
  const whole = kind === "chapters" ? t("next_chapters", { t: titleName(n.title) }) : text;
  const buttons = kind === "chapters"
    ? `<button class="small" data-next="chapters_list">${esc(t("cmd_chapters_list"))}</button><button class="small" data-next="chapters_interval">${esc(t("cmd_chapters_interval"))}</button><button class="small" data-next="skip">${esc(t("next_skip"))}</button>`
    : `<button class="small primary" data-next="${n.cmd}">${esc(t({ title: "cmd_new_timeline", check: "check", build: "build" }[kind]))}</button>`;
  return `<div class="next-step" id="next-step" role="note"><span class="next-text"${whole !== text ? ` title="${esc(whole)}"` : ""}>${esc(text)}</span>${buttons}<button class="small next-x" data-next="hide" title="${esc(t("next_hide"))}" aria-label="${esc(t("next_hide"))}">×</button></div>`;
}
// a command that waits for the title's length (read a moment after it is
// chosen) runs once it can, or says why not after a few seconds
function runWhenReady(what, tries = 40) {
  const c = COMMANDS[what];
  if (tries && c?.when && !c.when()) { setTimeout(() => runWhenReady(what, tries - 1), 100); return; }
  setTimeout(() => runCommand(what), 0);
}
const renderTips = () => { renderSidebar(); renderAssist(); };
function bindNextStep(root) {
  root.querySelectorAll("[data-next]").forEach((b) => (b.onclick = () => {
    const n = nextStep(), what = b.dataset.next;
    if (!n) return;
    if (what === "hide") { S.nextHidden = n.id; renderTips(); return; }
    if (what === "skip") { S.nextSkipChapters = { ...S.nextSkipChapters, [n.title]: true }; renderTips(); return; }
    if (what === "check") return runCheck();
    if (n.title) { select("title", n.title); runWhenReady(what); return; }
    runCommand(what);
  }));
}
function renderMenusPanel(sb) {
  const v = S.sel, menus = [...(P().menus || []).map((m) => ({ id: m.id, n: (m.buttons || []).length, gen: false })), ...generatedMenus().map((g) => ({ id: g.id, n: null, gen: true }))];
  const cur = v.view === "menu" ? curMenu() : null;
  sb.innerHTML = `<div class="proj-table">
      <div class="prow phead"><span class="c-name">${t("col_name")}</span><span class="c-type">${t("col_buttons")}</span><span class="c-len">${t("col_first")}</span></div>
      ${menus.map((m) => `<div class="nav-item prow ${v.view === "menu" && v.id === m.id ? "active" : ""}" data-view="menu" data-id="${esc(m.id)}">
        <span class="c-name" title="${esc(m.id)}"><span class="ico k-menu">${ICONS.menu}</span>${esc(menuName(m.id))}</span><span class="c-type">${m.gen ? t("generated") : m.n}</span>${P().disc.first_play === "menu:" + m.id ? `<span class="c-len fp-mark" title="${esc(t("fp_mark"))}" aria-label="${esc(t("fp_mark"))}">◉</span>` : `<span class="c-len"></span>`}</div>`).join("")}
    </div>
    ${cur ? `<div class="sub-head">${esc(t("buttons_of", { m: cur.id }))}</div><div class="proj-table">
      ${cur.buttons.map((b, i) => `<div class="prow brow ${S.element?.kind === "button" && S.element.i === i ? "selected" : ""}" data-bi="${i}">
        <span class="c-name"><span class="ico">${i + 1}</span>${esc(b.label || b.id)}</span><span class="c-type">${esc(linkName(b.action))}</span><span class="c-len"></span></div>`).join("")}</div>` : ""}
    <div class="panel-foot"><button class="icon-text" id="add-menu">${t("add_menu_short")}</button></div>`;
  sb.querySelectorAll(".nav-item").forEach((el) => (el.onclick = () => select("menu", el.dataset.id)));
  bindLinkSources(sb);
  sb.querySelectorAll(".brow").forEach((r) => (r.onclick = () => {
    const b = cur.buttons[Number(r.dataset.bi)];
    if (b.page && b.page !== curPage(cur)) (S.pages = S.pages || {})[cur.id] = b.page;
    S.element = { kind: "button", i: Number(r.dataset.bi) }; S.sels = [S.element]; renderMain(); renderInspector(); renderSidebar(); renderLayers();
  }));
  $("#add-menu").onclick = addMenu;
}
function renderTimelinesPanel(sb) {
  const v = S.sel, ts = P().titles || [];
  const cur = v.view === "title" ? curTitle() : ts.find((x) => x.id === S.lastTitle) || null;
  sb.innerHTML = `<div class="proj-table">
      <div class="prow phead"><span class="c-name">${t("col_name")}</span><span class="c-type">${t("col_chapters")}</span><span class="c-len">${t("col_transcode")}</span></div>
      ${ts.map((ti) => `<div class="nav-item prow ${v.view === "title" && v.id === ti.id ? "active" : ""}" data-view="title" data-id="${esc(ti.id)}">
        <span class="c-name"><span class="ico k-title">${ICONS.timeline}</span>${esc(ti.name || ti.id)}</span><span class="c-type">${chaptersOf(ti).length}</span>
        <span class="c-len">${isSlot(ti) ? `<span class="slot-tag">${esc(t("status_slot"))}</span>` : ti.transcode === false ? t("status_no_transcode") : S.encStatus && ti.id in S.encStatus ? t(S.encStatus[ti.id] ? "status_transcoded" : "status_untranscoded") : ""}</span></div>`).join("")}
    </div>
    ${cur ? `<div class="sub-head" title="${esc(t("chapters_of", { t: cur.name || cur.id }))}">${esc(t("chapters_of", { t: cur.name || cur.id }))}</div><div class="proj-table">
      ${chapterEntries(cur).map((c, i) => `<div class="prow crow" data-ct="${c.time}" data-link="chapter:${esc(cur.id)}:${i + 1}"><span class="c-name"><span class="ico k-chapter">◆</span>${i + 1}${c.name ? " · " + esc(c.name) : ""}</span><span class="c-type mono">${fmtTime(c.time)}</span><span class="c-len"></span></div>`).join("")}</div>` : ""}
    <div class="panel-foot"><button class="icon-text" id="add-slideshow">${t("add_slideshow")}</button></div>`;
  sb.querySelectorAll(".nav-item").forEach((el) => (el.onclick = () => select("title", el.dataset.id)));
  bindLinkSources(sb);
  sb.querySelectorAll(".crow").forEach((r) => (r.onclick = () => S.titleSeek && S.titleSeek(Number(r.dataset.ct))));
  $("#add-slideshow").onclick = addSlideshow;
}
const linkName = (a) => {
  if (!a) return "";
  const [k, id, n] = a.split(":");
  // (names, not ids: §199)
  if (k === "title") return "▶ " + titleName(id);
  if (k === "chapter") return `▶ ${titleName(id)} ◆${n}`;
  if (k === "menu") { const b = n && (P()?.menus || []).find((x) => x.id === id)?.buttons?.find((x) => x.id === n); return "▦ " + menuName(id) + (n ? ` › ${b ? b.label || b.id : n}` : ""); }
  if (k === "playlist") { const pl = (P()?.playlists || []).find((x) => x.id === id); return "≡ " + (pl ? pl.name || pl.id : id); }
  if (k === "page") return "⇥ " + pageName(id);
  return actionLabel(a);
};
// -- pages: a menu with pages (menus[].pages) shows one page at a time in the
// viewer; its objects with a page are on that page only, the rest on every
// page. On the disc each page is a menu of its own, <id>~<n> after the first.
const pagesOf = (menu) => Math.max(1, Number(menu?.pages) || 1);
const curPage = (menu) => Math.min(pagesOf(menu), (S.pages || {})[menu?.id] || 1);
const onPage = (menu, x) => pagesOf(menu) === 1 || !x.page || x.page === curPage(menu);
const pageId = (menu) => (curPage(menu) > 1 ? `${menu.id}~${curPage(menu)}` : menu.id);
const newOnPage = (menu) => (pagesOf(menu) > 1 ? { page: curPage(menu) } : {});
const pageName = (n) => (n === "next" ? t("page_next") : n === "prev" ? t("page_prev") : t("page_item", { n }));
function showPage(menu, n) {
  (S.pages = S.pages || {})[menu.id] = n;
  S.element = null; S.sels = []; S.preview = null;
  renderMain(); renderInspector(); renderLayers();
}
// Menu > Add New Page: the page after the last, with a button back to the one
// before (and a NEXT button there if it has no way on). The first time, the
// menu's buttons become page 1's; its texts, rectangles and pictures stay on
// every page.
function addPage() {
  const menu = curMenu();
  if (!menu) return;
  const n = pagesOf(menu) + 1;
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    if (n === 2) for (const b of mm.buttons) if (!b.page) b.page = 1;
    mm.pages = n;
    const ids = () => mm.buttons.map((b) => b.id);
    const prev = mm.buttons.filter((b) => !b.page || b.page === n - 1);
    if (!prev.some((b) => b.action === "page:next"))
      mm.buttons.push({ id: uniqueId("next", ids()), label: "NEXT", x: 560, y: Math.min(discH() - 40, Math.round(discH() * 0.85)), action: "page:next", page: n - 1 });
    mm.buttons.push({ id: uniqueId("back", ids()), label: "BACK", x: 80, y: Math.round(discH() * 0.85), action: "page:prev", page: n });
  });
  showPage(curMenu(), n);
}
// Menu > Delete Page: the page shown and what is on it alone; the pages after
// it move up one, and so do the page links to them
function deletePage() {
  const menu = curMenu();
  if (!menu || pagesOf(menu) < 2) return;
  const pg = curPage(menu), n = pagesOf(menu) - 1;
  const on = ["buttons", "texts", "shapes", "images"].reduce((a, k) => a + (menu[k] || []).filter((x) => x.page === pg).length, 0);
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    for (const k of ["buttons", "texts", "shapes", "images"]) {
      if (!mm[k]) continue;
      mm[k] = mm[k].filter((x) => x.page !== pg);
      for (const x of mm[k]) if (x.page > pg) x.page -= 1;
    }
    for (const b of mm.buttons) {
      const m = /^page:(\d+)$/.exec(b.action);
      if (m && Number(m[1]) >= pg) b.action = Number(m[1]) === pg ? "page:prev" : `page:${Number(m[1]) - 1}`;
    }
    if (n === 1) {
      // one page left: no pages, no page links
      delete mm.pages;
      for (const k of ["buttons", "texts", "shapes", "images"]) for (const x of mm[k] || []) delete x.page;
      const rest = mm.buttons.filter((b) => !b.action.startsWith("page:"));
      if (rest.length) mm.buttons = rest; else for (const b of mm.buttons) b.action = "stop";
    } else mm.pages = n;
    if (!mm.buttons.length) mm.buttons.push({ id: "button1", label: "BUTTON", x: 80, y: 200, action: "stop" });
    if (mm.default_button && !mm.buttons.some((b) => b.id === mm.default_button)) delete mm.default_button;
    for (const b of mm.buttons) if (b.nav) for (const [d, v] of Object.entries(b.nav)) if (!mm.buttons.some((x) => x.id === v)) delete b.nav[d];
    dropLostButtonLinks(p);
  });
  showPage(curMenu(), Math.max(1, Math.min(pg, n)));
  sayNote(t("page_deleted_undo", { p: pg, n: on }));      // (what went, and the way back; §331)
}
// the page an object is on (Properties): one page, or every page
function pageHtml(menu, it) {
  if (pagesOf(menu) < 2) return "";
  return `<label class="field" data-nobind><span>${t("page_field")}</span>${selectHtml("obj-page", [["0", t("page_all")], ...Array.from({ length: pagesOf(menu) }, (_, i) => [String(i + 1), t("page_item", { n: i + 1 })])], String(it.page || 0), 'id="obj-page"')}<div class="hint">${esc(t("page_hint"))}</div></label>`;
}
function bindPage(el, get) {
  const f = el.querySelector("#obj-page");
  if (!f) return;
  f.onchange = () => {
    const v = Number(f.value);
    commit((p) => { const o = get(p); if (v) o.page = v; else delete o.page; });
    if (v && v !== curPage(curMenu())) showPage(curMenu(), v);
  };
}
function select(view, id) {
  if (view === "title") S.lastTitle = id;       // (its chapters stay in the Timelines panel to drag onto menus)
  if (view === "build") {                       // Build is a panel in the Project frame
    S.leftTab = "build";
    if (S.sel.view === "sim") S.sel = S.lastAuthor || { view: "disc" };
    renderAll(); return;
  }
  if (view === "menu" && /~\d+$/.test(id || "")) {        // a page of a menu (flowchart)
    const [base, n] = id.split("~");
    (S.pages = S.pages || {})[base] = Number(n);
    id = base;
  }
  S.sel = { view, id }; S.element = null; S.selectedMedia = null; S.preview = null;
  if (workspaceOf(view) === "author") S.lastAuthor = { view, id };
  if (view === "title") S.lastTitle = id;
  if (view === "menu") S.lastMenu = id;
  if (view === "playlist") S.lastPlaylist = id;
  renderAll();
}

// redraw the Monitor once something it waited for has loaded, but never
// under the user's typing: with a field there focused, it waits for the blur
// (an edit committed meanwhile redraws it anyway)
function renderMainLater() {
  const a = document.activeElement, m = $("#main");
  if (a && m && m.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) {
    if (S.renderPending === a) return;          // (one redraw waits on the field, however many asked)
    S.renderPending = a;
    a.addEventListener("blur", () => setTimeout(() => { S.renderPending = null; if (a.isConnected) renderMainLater(); }, 0), { once: true });
    return;
  }
  renderMain();
}
function renderMain() {
  const m = $("#main");
  postMenuSpec();                                       // (what the Mac app's menus can do now)
  if (S.sel.view !== "title") S.titleSeek = null;      // (the Monitor is not showing a timeline)
  renderPreviewWindow();
  if (!P()) return renderWelcome(m);
  const v = S.sel.view;
  if (v === "title") return renderTitle(m);
  if (v === "menu") return renderMenu(m);
  if (v === "playlist") return renderPlaylist(m);
  if (v === "flow") return renderFlow(m);
  return renderMonitorEmpty(m);
}
// the Monitor with nothing open in it
function renderMonitorEmpty(m) {
  m.innerHTML = `<div class="monitor empty"><div class="monitor-screen"><span class="hint">${esc(t("no_timeline_open"))}</span></div>
    <div class="monitor-bar"><span class="spacer"></span><span class="tc-amber">00:00:00.000</span></div></div>`;
}
// File > Preview: the disc played with a remote, in a window of its own
function renderPreviewWindow() {
  const w = $("#pv-window"), body = $("#pv-body"), open = !!P() && S.sel.view === "sim";
  w.hidden = !open;
  if (!open) { if (body.childElementCount) body.innerHTML = ""; return; }
  $("#pv-title").textContent = t("project_preview");
  $("#pv-close").title = t("preview_close");
  $("#pv-close").onclick = () => { const last = S.lastAuthor || { view: "disc" }; select(last.view, last.id); };
  renderSim(body);
}
// a key pressed while an input method (Japanese) is composing: Enter there
// chooses the words, Esc cancels them; neither is the app's
const imeComposing = (e) => e.isComposing || e.keyCode === 229;
// a field's label cut short in Properties (a long Japanese one) shows whole
// on hover: each label is its own tooltip, however the panel was drawn
function tipFieldLabels(root) {
  for (const sp of root.querySelectorAll("label.field > span:first-child")) {
    const s = sp.textContent.trim();
    if (s && !sp.title) sp.title = s;
  }
}
function renderInspector() {
  postMenuSpec();
  $("#right-head").innerHTML = tabStrip([["props", t("properties")]], "props", "data-rt");
  renderLayers();
  const el = $("#inspector");
  if (!el.dataset.tips) { el.dataset.tips = "1"; new MutationObserver(() => tipFieldLabels(el)).observe(el, { childList: true, subtree: true }); }
  if (!P()) { el.innerHTML = ""; return; }
  // (another item: its properties from the top, not where the last one's stood; §458)
  const what = JSON.stringify([S.sel.view, S.sel.id, S.element && [S.element.kind, S.element.i], S.selectedMedia]);
  if (el.dataset.what !== what) { el.dataset.what = what; el.scrollTop = 0; }
  if (S.selectedMedia) return renderMediaInspector(el);
  const v = S.sel.view;
  if (v === "title") return renderTitleInspector(el);
  if (v === "menu") return renderMenuInspector(el);
  if (v === "playlist") { el.innerHTML = `<h2>${t("playlist")}</h2><div class="hint">${esc(t("playlist_hint"))}</div>`; return; }
  if (v === "flow") { el.innerHTML = `<h2>${t("flowchart")}</h2><div class="hint">${esc(t("flow_hint"))}</div>`; return; }
  if (v === "sim") { el.innerHTML = `<h2>${t("project_preview")}</h2><div class="hint">${esc(t("sim_hint"))}</div>`; return; }
  return renderDisc(el);
}
// Disc's properties, scrolled to one field, flashed and focused: the way
// from a setting that overrides it, or a dialog that uses it (§322)
function gotoDiscField(key) {
  S.activeFrame = "props";
  select("disc");
  const inp = $(`#inspector [data-k="${key}"]`), f = inp?.closest(".field");
  if (!f) return;
  f.scrollIntoView({ block: "center", behavior: "smooth" });
  f.classList.remove("flash"); void f.offsetWidth; f.classList.add("flash");
  inp.focus({ preventScroll: true });
}
function renderToolsInfo(el) {
  el.insertAdjacentHTML("beforeend", `<h3>${t("tools")}</h3>
    <div class="hint">ffmpeg: ${S.tools.ffmpeg ? t("ok") : t("missing")}<br>drawtext: ${S.tools.drawtext ? t("ok") : t("missing")}<br>
    ISO: ${esc(S.tools.iso === "builtin" ? t("iso_builtin") : S.tools.iso || t("missing"))}</div>
    <h3>oncemore</h3><div class="hint">${esc(t("disc_tips"))}</div>`);
}

// a number typed outside what the project takes: brought to the nearest it
// takes, and said in the status bar for a while, never changed silently
// (`hi` undefined: no ceiling). Returns undefined for a value not a number.
// `what`: the field's name, else the label of the field `inp` is in (§310).
function clampSay(v, lo, hi, whole, what) {
  if (!Number.isFinite(v)) return undefined;
  const n = Math.min(hi ?? Infinity, Math.max(lo, whole ? Math.round(v) : v));
  if (n !== v && !(whole && n === Math.round(v))) sayRange(what, v, lo, hi, n);
  return n;
}
// the most a menu's button_offset can be: the last button's number on its
// fullest page is 99 at most, the remote's number keys (as the check; §310)
function offsetMax(menu) {
  const bs = menu.buttons || [], pages = Math.max(1, menu.pages || 1);
  let most = 0;
  for (let n = 1; n <= pages; n++) most = Math.max(most, bs.filter((b) => !b.hidden && (!b.page || b.page === n)).length);
  return Math.max(0, Math.min(98, 99 - most));
}
function fieldName(inp) {
  return (inp?.closest?.("label.field")?.querySelector("span")?.textContent || "").trim();
}
function sayRange(what, v, lo, hi, n) {
  const note = t(hi == null ? "range_note_min" : "range_note", { what: what || t("range_value"), v, lo, hi, n });
  S.rangeNote = note;
  renderStatus();
  setTimeout(() => { if (S.rangeNote === note) { S.rangeNote = null; renderStatus(); } }, 10000);
}

// generic binding: inputs with data-k="path.to.key" inside root update obj
function bindFields(root, getTarget, { numeric = [], onAfter } = {}) {
  root.querySelectorAll("[data-k]").forEach((el) => {
    if (el.closest("[data-nobind]")) return;   // rows with their own handlers
    el.addEventListener("change", () => {
      const key = el.dataset.k;
      let val = el.type === "checkbox" ? el.checked : el.value;
      if (numeric.includes(key)) val = val === "" ? undefined : Number(val);
      commit((p) => {
        const target = getTarget(p);
        const path = key.split(".");
        let o = target;
        for (const k of path.slice(0, -1)) o = o[k] = o[k] || {};
        const last = path[path.length - 1];
        if (val === undefined || val === "" || val === "__none__") delete o[last];
        else o[last] = val;
        onAfter && onAfter(p, key, val);
      });
    });
  });
}

// ---------------------------------------------------------------- welcome
function renderWelcome(m) {
  // File > New Project, over the empty workspace
  const tx = () => {
    const pal = $("#np-std")?.value === "PAL";
    if (mode() === "bluray") return t("np_transcode_bd", { f: pal ? "25" : "23.976 / 29.97" });
    return t("np_transcode", { d: pal ? "720 × 576" : "720 × 480", f: pal ? "25" : "29.97" });
  };
  const mode = () => document.querySelector("input[name=np-mode]:checked")?.value || "dvd";
  m.innerHTML = `<div class="welcome"><div class="dialog np-dialog" role="dialog" aria-label="${esc(t("new_project"))}">
    <div class="np-brand"><img src="brand-lockup.svg" alt="oncemore"></div>
    <div class="dlg-title">${esc(t("new_project"))}</div>
    <div class="dlg-body">
      <div class="dlg-page">
        <fieldset class="group"><legend>${t("name_location")}</legend>
          <label class="frow"><span class="fl">${t("name")}:</span><input id="np-label" value="MY_DISC"></label>
          <div class="frow"><span class="fl">${t("location")}:</span><input class="mono" readonly value="${esc(S.dir)}" title="${esc(S.dir)}"></div>
        </fieldset>
        <fieldset class="group"><legend>${t("project_settings")}</legend>
          <div class="frow" title="${esc(t("authoring_mode_hint"))}"><span class="fl">${t("authoring_mode")}:</span><span class="np-modes"><label><input type="radio" name="np-mode" value="dvd" checked> ${t("format_dvd")}</label><label><input type="radio" name="np-mode" value="bluray"> ${t("format_bluray")}</label></span></div>
          <label class="frow"><span class="fl">${t("standard")}:</span><select id="np-std" class="shrink"><option>NTSC</option><option>PAL</option></select></label>
          <label class="frow"><span class="fl">${t("aspect")}:</span><select id="np-aspect" class="shrink"><option>16:9</option><option>4:3</option></select></label>
          <div class="frow top"><span class="fl">${t("transcode_settings")}:</span><span class="np-tx" id="np-tx"></span></div>
        </fieldset>
        <fieldset class="group" id="np-tpl" hidden><legend>${t("np_template")}</legend>
          <div class="frow"><span class="fl">${t("np_template")}:</span><select id="np-template" class="shrink"></select> <button id="np-from-template">${t("np_from_template")}</button></div>
          <div class="hint" id="np-tpl-desc">${esc(t("np_template_hint"))}</div>
        </fieldset>
        <div class="np-info"><span class="i" aria-hidden="true">i</span><span>${esc(t("np_info"))}</span></div>
      </div>
      <div class="dlg-buttons"><button id="np-quick" title="${esc(t("qd_hint"))}">${t("cmd_quick_disc")}</button><button id="np-sample">${t("sample_project")}</button><button id="np-test" title="${esc(t("testdisc_hint"))}">${t("testdisc_project")}</button><span class="spacer"></span><button id="np-empty" class="primary" title="${esc(t("np_empty_hint"))}">${t("empty_project")}</button></div>
    </div></div></div>`;
  $("#np-tx").textContent = tx();
  // (the dialog's first field takes focus, as a dialog's does, not the menu bar behind it; §210)
  if (!document.activeElement || document.activeElement === document.body) $("#np-label").focus({ preventScroll: true });
  $("#np-std").onchange = () => { $("#np-tx").textContent = tx(); };
  for (const r of document.querySelectorAll("input[name=np-mode]")) r.onchange = () => { $("#np-tx").textContent = tx(); };
  const go = async (sample) => {
    let r;
    try { r = await api("/api/new", { method: "POST", body: { sample, label: $("#np-label").value, standard: $("#np-std").value, aspect: $("#np-aspect").value, format: mode() } }); }
    catch (e) { alert(errText(e)); return; }
    applyState(r); S.buildFormat = null; S.sel = { view: "disc" }; renderAll(); refreshEncodeStatus();
    if (sample === "testdisc") alert(t("testdisc_done", { path: S.dir }));
  };
  // (a project template: its menus and settings, its titles empty slots; §184;
  // the built-in presets first, marked as such, then the person's own; §218)
  let presets = [];
  const loc = (x) => (x && typeof x === "object" ? x[LANG] || x.en : x) || "";
  const describe = () => {
    const v = $("#np-template")?.value || "", p = presets.find((x) => "preset:" + x.id === v);
    if ($("#np-tpl-desc")) $("#np-tpl-desc").textContent = p ? `${t("np_builtin")}: ${loc(p.description)}` : t("np_template_hint");
  };
  api("/api/project_templates").then((r) => {
    const sel = $("#np-template");
    presets = r.presets || [];
    if (!sel || !(r.templates.length || presets.length)) return;
    sel.innerHTML = (presets.length ? `<optgroup label="${esc(t("np_presets"))}">${presets.map((x) => `<option value="preset:${esc(x.id)}">${esc(loc(x.name))}</option>`).join("")}</optgroup>` : "")
      + (r.templates.length ? `<optgroup label="${esc(t("np_your_templates"))}">${r.templates.map((x) => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("")}</optgroup>` : "");
    sel.onchange = describe;
    describe();
    $("#np-tpl").hidden = false;
  }, () => {});
  $("#np-from-template").onclick = async () => {
    let r;
    const v = $("#np-template").value, label = $("#np-label").value.trim() === "MY_DISC" ? "" : $("#np-label").value;
    const body = v.startsWith("preset:") ? { preset: v.slice(7), label, standard: $("#np-std").value, aspect: $("#np-aspect").value }
      : { template: v, label };
    try { r = await api("/api/new", { method: "POST", body }); }
    catch (e) { alert(errText(e)); return; }
    applyState(r); S.buildFormat = null; S.sel = { view: "disc" }; renderAll(); refreshEncodeStatus();
  };
  $("#np-quick").onclick = () => quickDiscBox();
  $("#np-empty").onclick = () => go(false);
  $("#np-sample").onclick = () => go(true);
  $("#np-test").onclick = () => go("testdisc");
}

// File > Quick disc (§301): a recording (one or more video files) made into
// a disc in one go, by the steps the app takes for the same choices: a new
// project (a built-in preset's, or a basic one), a title of each file,
// chapters at intervals or at scene changes, a chapter menu, a top menu from
// the Classic template (basic), and Build. The project is an ordinary one.
// (the server's video files, MEDIA_EXT)
const QD_VIDEO = /\.(mp4|mov|m4v|mkv|avi|mpg|mpeg|mts|m2ts|ts|webm|wmv|dv|vob|mxf|m2v)$/i;
function quickDiscBox(dropped) {
  // (a project is open: a new folder for the disc first, as File > New project)
  if (P()) return folderBox("new", () => quickDiscBox(dropped));
  let files = [...(dropped || [])].filter((f) => QD_VIDEO.test(f.name)), presets = [];
  const last = S.qdLast || { mode: "dvd", standard: "NTSC", aspect: "16:9", ch: "interval", n: 5, burn: false };
  const opt = (v, l, cur) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(l)}</option>`;
  openModal(`<h2>${esc(t("cmd_quick_disc").replace(/…$/, ""))}</h2>
    <div class="hint">${esc(t("qd_hint"))}</div>
    <div class="card empty-slot" id="qd-drop"><div id="qd-files"></div><div class="row" style="margin-top:8px"><button id="qd-choose">${esc(t("qd_choose"))}</button></div></div>
    <div class="field"><span>${t("authoring_mode")}</span><span class="np-modes">${["dvd", "bluray"].map((v) => `<label><input type="radio" name="qd-mode" value="${v}" ${last.mode === v ? "checked" : ""}> ${t("format_" + v)}</label>`).join("")}</span></div>
    <div class="field"><span>${t("standard")}</span><div class="row"><select id="qd-std" class="shrink">${opt("NTSC", "NTSC", last.standard)}${opt("PAL", "PAL", last.standard)}</select>
      <select id="qd-aspect" class="shrink" aria-label="${esc(t("aspect"))}">${opt("16:9", "16:9", last.aspect)}${opt("4:3", "4:3", last.aspect)}</select></div></div>
    <label class="field"><span>${t("qd_preset")}</span><select id="qd-preset"></select><div class="hint" id="qd-preset-desc"></div></label>
    <div class="field"><span>${t("col_chapters")}</span><div class="row"><select id="qd-ch" class="shrink">${opt("interval", t("qd_every"), last.ch)}${opt("scenes", t("qd_scenes"), last.ch)}</select>
      <input id="qd-n" type="number" min="1" step="1" value="${last.n}" class="shrink" style="width:70px" aria-label="${esc(t("ci_every"))}"> <span id="qd-unit">${t("ci_minutes")}</span></div></div>
    <label class="field"><span></span><label><input type="checkbox" id="qd-burn" ${last.burn ? "checked" : ""}> ${esc(t("qd_burn"))}</label></label>
    <div class="dlg-buttons"><span class="spacer"></span><button id="qd-go" class="primary" disabled>${esc(t("qd_make"))}</button></div>`);
  const mode = () => document.querySelector("input[name=qd-mode]:checked")?.value || "dvd";
  const loc = (x) => (x && typeof x === "object" ? x[LANG] || x.en : x) || "";
  // (a preset fits when it has a title for each file, of the format chosen)
  const fits = () => presets.filter((x) => x.format === mode() && x.titles.length === files.length);
  const describe = () => {
    const p = presets.find((x) => x.id === $("#qd-preset").value);
    $("#qd-preset-desc").textContent = p ? loc(p.description) : `${t("qd_basic_hint")} ${t("qd_preset_hint")}`;
  };
  const show = () => {
    if (!$("#qd-go")) return;
    $("#qd-files").textContent = files.length ? files.map((f) => f.name).join(", ") : t("qd_drop");
    const sel = $("#qd-preset"), was = sel.value;
    sel.innerHTML = opt("", t("new_project_basic"), was) + fits().map((x) => opt(x.id, loc(x.name), was)).join("");
    describe();
    $("#qd-n").hidden = $("#qd-unit").hidden = $("#qd-ch").value !== "interval";
    $("#qd-go").disabled = !files.length;
  };
  show();
  api("/api/project_templates").then((r) => { presets = r.presets || []; show(); }, () => {});
  const take = (list) => { files = [...list].filter((f) => QD_VIDEO.test(f.name)); show(); };
  $("#qd-choose").onclick = () => {
    const inp = document.createElement("input");
    inp.type = "file"; inp.multiple = true; inp.accept = "video/*,.mts,.m2ts,.vob,.m2v,.mkv,.mxf,.dv";
    inp.onchange = () => take(inp.files);
    inp.click();
  };
  const box = $("#qd-drop");
  box.addEventListener("dragover", (e) => { e.preventDefault(); box.classList.add("drop-on"); });
  box.addEventListener("dragleave", () => box.classList.remove("drop-on"));
  box.addEventListener("drop", (e) => {
    e.preventDefault(); e.stopPropagation(); box.classList.remove("drop-on");
    if (e.dataTransfer?.files?.length) take(e.dataTransfer.files);
  });
  $("#qd-preset").onchange = describe;
  $("#qd-ch").onchange = show;
  for (const r of document.querySelectorAll("input[name=qd-mode]")) r.onchange = show;
  $("#qd-go").onclick = () => {
    const o = { files, format: mode(), standard: $("#qd-std").value, aspect: $("#qd-aspect").value, preset: $("#qd-preset").value,
      ch: $("#qd-ch").value, n: Number($("#qd-n").value.normalize("NFKC")), burn: $("#qd-burn").checked };
    if (!files.length || (o.ch === "interval" && !(o.n > 0))) return;
    S.qdLast = { mode: o.format, standard: o.standard, aspect: o.aspect, ch: o.ch, n: o.n, burn: o.burn };
    quickDiscRun(o);
  };
}
async function quickDiscRun(o) {
  const head = `<h2>${esc(t("cmd_quick_disc").replace(/…$/, ""))}</h2>`;
  const step = (k) => openModal(`${head}<p class="hint" id="qd-step">${esc(t(k))}</p>`);
  const stop = (text) => openModal(`${head}<p id="qd-error">${esc(text)}</p><div class="hint">${esc(t("qd_stopped"))}</div>`);
  try {
    // 1. the project, as File > New project makes it (a preset's, or OK's)
    step("qd_step_project");
    const r = await api("/api/new", { method: "POST", body: o.preset ? { preset: o.preset, standard: o.standard, aspect: o.aspect }
      : { standard: o.standard, aspect: o.aspect, format: o.format } });
    applyState(r); S.buildFormat = null; S.sel = { view: "disc" }; renderAll(); refreshEncodeStatus();
    if (full("titles", o.files.length - 1)) return stop(limitText("titles"));
    // 2. the files, brought in as a drop brings them
    step("qd_step_upload");
    const paths = (await uploadFiles(o.files)).filter((x) => QD_VIDEO.test(x));
    if (!paths.length) return stop(t("qd_no_video"));
    // (each upload's answer lists the media as they were when it ended, and
    // the answers can come in another order: the list read again once all are in)
    try { S.media = (await api("/api/state")).media || S.media; } catch (e) { /* (the next state brings it) */ }
    // 3. a title of each: a preset's titles filled in order (as fillSlot),
    // else Add as title with the title's Chapter menu box ticked
    const slots = (P().titles || []).filter(isSlot).map((x) => x.id), ids = [];
    commit((p) => paths.forEach((path, i) => {
      const x = slots[i] && p.titles.find((y) => y.id === slots[i]);
      if (x) { x.source = path; if (!x.chapters) x.chapters = ["00:00:00"]; ids.push(x.id); return; }
      const id = addTitleFrom(p, path);
      p.titles.find((y) => y.id === id).auto_chapter_menu = true;
      ids.push(id);
    }));
    // 4. chapters, as Timeline > Add chapter points at intervals / at scene
    // changes do with their first settings (replacing, medium, 10 s apart)
    // (no more than the format holds, spread over the title, and said
    // before the build; §382)
    step("qd_step_chapters");
    const capped = [];
    for (const id of ids) {
      const ti = P().titles.find((x) => x.id === id), info = await probe(ti.source), dur = info?.duration || 0;
      if (!(dur > 0)) continue;
      const times = o.ch === "scenes"
        ? (await api("/api/scenes", { method: "POST", body: { path: ti.source, sensitivity: "medium", min_gap: 10 } })).times
        : everyTimes(o.n * 60, dur);
      const { list, dropped } = chaptersWith(chapterEntries(ti).slice(0, 1), times, dur, limitOf("chapters"));
      commit((p) => replaceChapters(p, id, list));
      if (dropped) capped.push(`${ti.name || ti.id}: ${chaptersDroppedText(dropped)}`);
    }
    // 5. a top menu from the Classic template, as Menu > New menu does (a
    // preset brings its own)
    if (!o.preset) {
      step("qd_step_menu");
      const id = uniqueId("classic", allMenuIds());
      const m = await api("/api/template", { method: "POST", body: { template: "classic", id, project: S.project, back: null } });
      commit((p) => { (p.menus = p.menus || []).push(m.menu); });
    }
    // 6. Build (an image, or a disc burned), in the Build panel
    closeModal();
    if (capped.length) alert(capped.join("\n"));
    S.buildKind = o.burn ? "disc" : "iso";
    select("build");
    await startBuild();
  } catch (e) { stop(errText(e)); }
}

// ---------------------------------------------------------------- disc
// a frame of what a thumbnail button plays (its title's source, else nothing)
function thumbSrc(b) {
  const [kind, tid, n] = (b.action || "").split(":");
  const ti = (P().titles || []).find((x) => x.id === tid);
  if (!ti || ti.slideshow || !/^(title|chapter)$/.test(kind)) return "";
  const chs = chaptersOf(ti), k = kind === "chapter" ? Number(n) - 1 : 0, start = chs[k] || 0;
  // (as the disc grabs it, project.thumb_time: its own time in the title, or
  // the offset after the start, but no later than half way to the next
  // chapter; DECISIONS §158, §454)
  const off = Number(b.thumbnail.offset ?? P().disc?.thumbnail_offset ?? 1), next = chs[k + 1] ?? start + 2 * Math.max(1, off);
  const f = frameAt(ti, b.thumbnail.time != null ? parseTime(b.thumbnail.time) : start + Math.min(off, (next - start) / 2));
  return f ? imgUrl("frame", { path: f.path, t: f.t.toFixed(3), w: 240 }) : "";
}

function renderDisc(m) {
  const d = P().disc, label0 = d.label, ss = d.subtitle_style || {}, pal = d.standard === "PAL", bd = d.format === "bluray";
  const fp = actionOptions({ forButton: false, allowStop: false, includeChapters: false, allowPlayAll: true, allowScripts: false });
  m.innerHTML = `<h2>${t("prop_disc")}</h2><div class="card">
    <label class="field"><span>${t("label")}</span><input data-k="label" data-nobind value="${esc(d.label)}"></label>
    <div class="grid2">
      <label class="field"><span>${t("standard")}</span>${selectHtml("standard", bd ? [["NTSC", "NTSC (29.97, film 23.976)"], ["PAL", "PAL (25)"]] : [["NTSC", "NTSC (720×480, 29.97)"], ["PAL", "PAL (720×576, 25)"]], d.standard)}</label>
      <label class="field"><span>${t("aspect")}</span>${selectHtml("aspect", [["16:9", "16:9"], ["4:3", "4:3"]], d.aspect)}</label>
      <label class="field"><span>${t("authoring_mode")}</span>${selectHtml("format", [["dvd", t("format_dvd")], ["bluray", t("format_bluray")]], d.format || "dvd", `title="${esc(t("authoring_mode_hint"))}"`)}</label>
      ${bd ? `<label class="field"><span>${t("bd_size")}</span>${selectHtml("bluray.target", [["BD25", "BD-25 (25 GB)"], ["BD50", "BD-50 (50 GB)"]], d.bluray?.target || "BD25")}</label>
      <label class="field"><span>${t("bd_picture")}</span>${selectHtml("bluray.video", [["1080", t("bd_1080")], ["720", t("bd_720")]], d.bluray?.video || "1080")}</label>
      <label class="field"><span>${t("bd_quality")}</span><input type="number" data-k="bluray.quality" min="1" max="51" step="1" style="width:90px" value="${d.bluray?.quality ?? ""}" placeholder="19"><div class="hint">${esc(t("bd_quality_hint"))}</div></label>
      <label class="field"><span></span><label><input type="checkbox" id="bd-hw" data-k="bluray.hardware_encoder" ${d.bluray?.hardware_encoder ? "checked" : ""}> ${t("bd_hw")}</label><div class="hint">${esc(t("bd_hw_hint"))}</div></label>` :
      `<label class="field"><span>${t("target")}</span>${selectHtml("target", [["DVD5", "DVD-5 (4.7 GB)"], ["DVD9", "DVD-9 (8.5 GB)"]], d.target || "DVD5")}</label>
      <label class="field"><span>${t("video_bitrate")}</span>${selectHtml("video_bitrate", [["auto", t("auto")], ...["1M", "2M", "3M", "4M", "5M", "6M", "7M", "8M"].map((b) => [b, b.replace("M", " Mbit/s")])], d.video_bitrate || "auto")}</label>`}
    </div>
    ${bd ? `<div class="hint">${esc(t("bd_note"))}</div>` : ""}
    ${!bd && d.target === "DVD9" ? `<label class="field"><span>${t("layer_break")}</span>${selectHtml("layer_break", [["__none__", t("auto")], ...(P().titles || []).flatMap((ti) => chaptersOf(ti).map((_, k) => [`${ti.id}:${k + 1}`, t("layer_break_at", { t: ti.name || ti.id, n: k + 1 })]))], d.layer_break || "__none__")}<div class="hint">${esc(t("layer_break_hint"))}</div></label>` : ""}
    <label class="field"><span>${t("disc_font")}</span>${selectHtml("font", [["__none__", t("auto")], ...mediaOf("font").map((x) => [x, x.replace(/^media\//, "")])], d.font || "__none__")}<div class="hint">${esc(t("disc_font_hint"))}</div></label>
    <label class="field"><span>${t("first_play")} ${whipHtml("first_play")}</span>${selectHtml("first_play", [["__none__", t("auto")], ...fp], d.first_play || "__none__")}</label>
    <label class="field"><span>${t("title_key")}</span>${selectHtml("title_key", [["__none__", t("first_menu")], ...fp], d.title_key || "__none__")}</label>
    <label class="field"><span>${t("thumb_offset")}</span><input type="number" data-k="thumbnail_offset" min="0" step="0.5" style="width:90px" value="${d.thumbnail_offset ?? ""}" placeholder="1"><div class="hint">${esc(t("thumb_offset_hint"))}</div></label>
    <label class="field"><span>${t("output_folder")}</span><input class="mono" data-k="output_folder" value="${esc(d.output_folder || "")}" placeholder="output"><div class="hint">${esc(t("output_folder_hint"))}</div></label>
    <label class="field"><span>${t("burn_speed")}</span>${selectHtml("burn_speed", burnSpeedOptions(), String(d.burn_speed ?? "__none__"))}<div class="hint">${esc(t("burn_speed_hint"))}</div></label>
    <label class="field"><span></span><label title="${esc(t("subtitles_off_hint"))}"><input type="checkbox" data-k="subtitles_off" ${d.subtitles_off ? "checked" : ""}> ${t("subtitles_off")}</label></label>
    <div class="grid2">
      <label class="field"><span>${t("disc_audio_codec")}</span>${selectHtml("audio.codec", [["__none__", "AC-3"], ["lpcm", "LPCM"]], d.audio?.codec === "lpcm" ? "lpcm" : "__none__", 'id="disc-acodec"')}</label>
      <label class="field"><span>${t("disc_audio_loud")}</span>${selectHtml("audio.loudness", [["__none__", t("loudness_off")], ["-23", t("loudness_23")], ["-16", t("loudness_16")], ...(d.audio?.loudness != null && ![-23, -16].includes(d.audio.loudness) ? [[String(d.audio.loudness), `${d.audio.loudness} LUFS`]] : [])], d.audio?.loudness != null ? String(d.audio.loudness) : "__none__", 'id="disc-aloud"')}</label>
    </div>
    <div class="hint">${esc(t("disc_audio_hint"))}</div>
    <label class="field" data-nobind><span>${t("rom_files")}</span><textarea id="rom-files" rows="3" placeholder="extras/">${esc((d.rom_files || []).join("\n"))}</textarea><div class="hint">${esc(t("rom_hint"))}</div></label>
    <h3>${t("theme")}</h3><div class="hint">${esc(t("theme_hint"))}</div>
    <div class="grid2">
      ${[["highlight_color", "highlight", "#FFD400"], ["select_color", "select_color", "#FF5A00"], ["text_color", "text_color", "#FFFFFF"], ["background_color", "background_color", "#000000"]].map(([k, l, ph]) =>
        `<label class="field" data-theme-colour="${k}"><span>${t(l)}</span><span class="row"><input type="color" class="shrink" data-theme-pick="${k}" value="${splitColour(/^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test((d.theme || {})[k] || "") ? d.theme[k] : ph).rgb}" title="${esc(t(l))}"><input class="mono" data-k="theme.${k}" maxlength="9" style="width:110px" value="${esc((d.theme || {})[k] || "")}" placeholder="${ph}"></span><div class="hint warn" data-theme-bad hidden>${esc(t("theme_colour_bad"))}</div></label>`).join("")}
      <label class="field"><span>${t("highlight_width")}</span><input type="number" data-k="theme.highlight_width" min="1" max="576" step="1" style="width:90px" value="${(d.theme || {}).highlight_width ?? ""}" placeholder="3"><div class="hint">${esc(t("highlight_width_hint"))}</div></label>
      <label class="field"><span>${t("highlight_style")}</span>${selectHtml("theme.highlight_style", [["__none__", t("hl_auto")], ...["underline", "shape", "frame"].map((k) => [k, t("hl_" + k)])], (d.theme || {}).highlight_style || "__none__", 'id="theme-hl"')}<div class="hint">${esc(t("hl_theme_hint"))}</div></label>
      <label class="field"><span>${t("theme_font_size")}</span><input type="number" data-k="theme.font_size" min="2" max="576" style="width:90px" value="${(d.theme || {}).font_size ?? ""}" placeholder="32"><div class="hint">${esc(t("size_hint"))}</div></label>
      <label class="field"><span>${t("theme_duration")}</span><input type="number" data-k="theme.menu_duration" min="1" ${bd ? "" : 'max="1800"'} step="0.5" style="width:90px" value="${(d.theme || {}).menu_duration ?? ""}" placeholder="5"><div class="hint">${esc(t("theme_duration_hint"))}</div></label>
    </div>
    <h3>${t("sub_style")}</h3>
    <div class="grid2">
      <label class="field"><span>${t("size")}</span><input type="number" data-k="subtitle_style.size" min="2" max="576" value="${ss.size ?? ""}" placeholder="${pal ? 36 : 30}"><div class="hint">${esc(t("sub_size_hint"))}</div></label>
      <label class="field"><span>${t("sub_margin")}</span><input type="number" data-k="subtitle_style.margin" min="0" max="${pal ? 575 : 479}" value="${ss.margin ?? ""}" placeholder="${pal ? 43 : 36}"><div class="hint">${esc(t("sub_margin_hint"))}</div></label>
      <label class="field"><span>${t("color")}</span><input type="color" data-k="subtitle_style.color" value="${esc((ss.color || "#FFFFFF").slice(0, 7))}"></label>
      <label class="field"><span>${t("outline")}</span><input type="color" data-k="subtitle_style.outline" value="${esc((ss.outline || "#000000").slice(0, 7))}"></label>
      <label class="field"><span>${t("outline_w")}</span><input type="number" data-k="subtitle_style.outline_width" min="0" max="576" value="${ss.outline_width ?? ""}" placeholder="3"><div class="hint">${esc(t("sub_outline_hint"))}</div></label>
      <label class="field"><span>${t("sub_pitch")}</span><input type="number" data-k="subtitle_style.line_spacing" min="0.01" step="0.05" value="${ss.line_spacing ?? ""}" placeholder="1.25"><div class="hint">${esc(t("sub_pitch_hint"))}</div></label>
      <label class="field"><span>${t("para_align")}</span>${selectHtml("subtitle_style.align", [["center", t("para_center")], ["left", t("para_left")], ["right", t("para_right")]], ss.align || "center")}<div class="hint">${esc(t("sub_align_hint"))}</div></label>
    </div>
    <label class="field"><span>${t("sub_font")}</span>${selectHtml("subtitle_style.font", [["__none__", t("auto")], ...mediaOf("font").map((x) => [x, x.replace(/^media\//, "")])], ss.font || "__none__")}<div class="hint">${esc(t("sub_font_hint"))}</div></label>
  </div>
  ${scriptsHtml()}`;
  renderToolsInfo(m);
  bindScripts(m);
  // the theme's colours: a picker beside the typed value; a value typed
  // wrong is said there and not saved, rather than going back to the
  // default without a word (the field's own change handler never sees it;
  // §325)
  m.querySelectorAll("[data-theme-colour]").forEach((f) => {
    const k = f.dataset.themeColour, inp = f.querySelector(`[data-k="theme.${k}"]`), pick = f.querySelector("[data-theme-pick]"), bad = f.querySelector("[data-theme-bad]");
    const ok = (v) => !v || /^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(v);
    f.addEventListener("change", (e) => {
      if (e.target !== inp || ok(inp.value.trim())) return;
      e.stopPropagation(); bad.hidden = false;
    }, true);
    inp.addEventListener("input", () => { if (ok(inp.value.trim())) bad.hidden = true; });
    pick.onchange = () => {
      const v = inp.value.trim(), pct = ok(v) && v ? splitColour(v).pct : 100;
      inp.value = joinColour(pick.value, pct);
      inp.dispatchEvent(new Event("change"));
    };
  });
  // (the disc's label is never left out: emptied, it stays as it was, and
  // the field says so; §332)
  m.querySelector('input[data-k="label"]').onchange = (e) => {
    if (!e.target.value.trim()) { refuseField(e.target, t("label_empty"), label0); return; }
    commit((p) => { p.disc.label = e.target.value; });
  };
  bindFields(m, (p) => p.disc, {
    numeric: ["subtitle_style.size", "subtitle_style.margin", "subtitle_style.outline_width", "subtitle_style.line_spacing", "thumbnail_offset", "theme.font_size", "theme.menu_duration", "theme.highlight_width", "bluray.quality"],
    onAfter: (p, key, val) => {
      const st = p.disc.subtitle_style;
      if (st && (key.endsWith(".color") || key.endsWith(".outline"))) st[key.split(".")[1]] = val.toUpperCase();
      // (the size 2 to 576, the margin under the frame's height, the
      // outline 0 to 576, the line pitch 0.01 font sizes or more, as the
      // hints say; centred is the default; §183, §314)
      if (st && key === "subtitle_style.line_spacing") { const v = Number.isFinite(val) ? Math.max(0.01, val) : undefined; if (v === undefined) delete st.line_spacing; else st.line_spacing = v; }
      for (const [k, lo, hi] of [["size", 2, 576], ["margin", 0, discH() - 1], ["outline_width", 0, 576]]) {
        if (st && key === "subtitle_style." + k && Number.isFinite(val)) st[k] = Math.min(hi, Math.max(lo, Math.round(val)));
      }
      if (st && key === "subtitle_style.align" && val === "center") delete st.align;
      if (st && !Object.keys(st).length) delete p.disc.subtitle_style;
      if (key === "subtitles_off" && !val) delete p.disc.subtitles_off;
      // (the titles' sound where a title says nothing; AC-3 and as recorded leave no key; §338)
      if (key === "audio.loudness" && p.disc.audio?.loudness != null) p.disc.audio.loudness = Math.min(-5, Math.max(-70, Number(val)));
      if (p.disc.audio && !Object.keys(p.disc.audio).length) delete p.disc.audio;
      // (a number in its range, as the chapter menu's are; empty: the
      // default; DECISIONS §157, §158)
      const inRange = (v, lo, hi, whole) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, whole ? Math.round(v) : v)) : undefined);
      // (0 s or more, never past half the chapter; DECISIONS §158, §310)
      if (key === "thumbnail_offset") { const v = clampSay(val, 0, undefined, false, t("thumb_offset")); if (v === undefined) delete p.disc.thumbnail_offset; else p.disc.thumbnail_offset = v; }
      // (where the app's builds go, and how fast it burns; empty: output/
      // and the writer's own speed; DECISIONS §200)
      if (key === "output_folder") { const v = String(val ?? "").trim(); if (!v || v === "output") delete p.disc.output_folder; else p.disc.output_folder = v; }
      // (a whole number from 1: the writer goes no faster than it can; §315)
      if (key === "burn_speed" && val !== undefined && val !== "__none__" && val !== "max") p.disc.burn_speed = inRange(Number(val), 1, Infinity, true);
      // (the theme: a colour #RRGGBB, a size 2 to 576 and a highlight 1 to
      // 576 px, said when brought into it, a length from 1 s (1800 s at most
      // on a DVD); §163, §181, §310, §317)
      const th = p.disc.theme;
      if (th && key.startsWith("theme.")) {
        const k = key.slice(6), v = th[k];
        if (k.endsWith("_color")) { if (typeof v === "string" && /^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(v.trim())) th[k] = v.trim().toUpperCase(); else delete th[k]; }
        if (k === "font_size") { const n = clampSay(v, 2, 576, true, t("theme_font_size")); if (n === undefined) delete th[k]; else th[k] = n; }
        if (k === "menu_duration") { const n = inRange(v, 1, isBD() ? Infinity : 1800); if (n === undefined) delete th[k]; else th[k] = n; }
        if (k === "highlight_width") { const n = clampSay(v, 1, 576, true, t("highlight_width")); if (n === undefined) delete th[k]; else th[k] = n; }
        if (!Object.keys(th).length) delete p.disc.theme;
      }
      // (the pages of names still in the earlier theme's colours take the
      // new ones; colours set by hand stay; §204. The earlier theme: the
      // project as it was before this change, the last Undo step)
      if (key.startsWith("theme.") && key.endsWith("_color")) {
        let was = {};
        try { was = JSON.parse(S.undo[S.undo.length - 1] || "{}").disc?.theme || {}; } catch (e) { /* (none) */ }
        rethemeNames(p, was);
      }
      if (key === "format" && val === "dvd") delete p.disc.format;          // (the default)
      // (the layer break is a DVD-9's: another size or format leaves none; §266)
      if ((key === "target" && val !== "DVD9") || (key === "format" && val && val !== "dvd")) delete p.disc.layer_break;
      if (key === "format") S.buildFormat = null;                           // (Build follows it)
      if ((key === "bluray.target" && val === "BD25") || (key === "bluray.video" && val === "1080")) delete p.disc.bluray[key.split(".")[1]];
      // (a whole CRF from 1 to 51; empty or 19, the default, leaves no key; §182, §315)
      // (the hardware encoder: on, or no key at all; §235)
      if (key === "bluray.hardware_encoder" && p.disc.bluray && !val) delete p.disc.bluray.hardware_encoder;
      if (key === "bluray.quality" && p.disc.bluray) { const v = inRange(val, 1, 51, true); if (v === undefined || v === 19) delete p.disc.bluray.quality; else p.disc.bluray.quality = v; }
      if (p.disc.bluray && !Object.keys(p.disc.bluray).length) delete p.disc.bluray;
    },
  });
  $("#rom-files").onchange = (e) => commit((p) => {
    const list = e.target.value.split("\n").map((x) => x.trim()).filter(Boolean);
    if (list.length) p.disc.rom_files = list; else delete p.disc.rom_files;
  });
}

// -- navigation scripts (DVD): {id: text}, run by links commands:<id>
function scriptsHtml() {
  const sc = P().scripts || {};
  return `<h2>${t("scripts")}</h2><div class="card" id="scripts" data-nobind>
    <div class="hint">${esc(t("scripts_hint"))}</div>
    ${isBD() ? `<div class="hint warn">${esc(t("scripts_bd"))}</div>` : ""}
    ${Object.entries(sc).map(([id, text]) => `<div class="script-row" data-script="${esc(id)}" style="margin:10px 0">
      <div class="row"><input class="mono" data-sid value="${esc(id)}" aria-label="id">
        <button class="small danger shrink" data-del-script title="${esc(t("delete"))}">✕</button></div>
      <textarea class="mono" rows="5" spellcheck="false" data-stext>${esc(text)}</textarea>
      <div class="hint" data-scheck></div></div>`).join("")}
    <button class="small" id="add-script">${t("add_script")}</button></div>`;
}
// what the server said of each script text (it reads the text alone), so a
// redraw of the Disc panel asks only for a text it has not read yet (§297)
const SCRIPT_CHECKS = new Map();
async function checkScript(row) {
  const out = row.querySelector("[data-scheck]"), text = row.querySelector("[data-stext]").value;
  try {
    let r = SCRIPT_CHECKS.get(text);
    if (!r) {
      r = await api("/api/script_check", { method: "POST", body: { text } });
      if (SCRIPT_CHECKS.size >= 200) SCRIPT_CHECKS.delete(SCRIPT_CHECKS.keys().next().value);
      SCRIPT_CHECKS.set(text, r);
    }
    if (row.querySelector("[data-stext]").value !== text) return;          // (typed on since)
    out.className = r.ok ? "hint" : "hint warn";
    out.textContent = r.ok ? t("script_ok", { v: r.variables.map((v) => "$" + v).join(", ") || t("script_none"), a: r.actions.join(", ") }) : r.error;
  } catch (e) { out.className = "hint warn"; out.textContent = errText(e); }
}
function bindScripts(el) {
  const box = el.querySelector("#scripts");
  if (!box) return;
  box.querySelectorAll("[data-script]").forEach((row) => {
    const id = row.dataset.script, ta = row.querySelector("[data-stext]");
    let timer;
    checkScript(row);
    ta.oninput = () => { clearTimeout(timer); timer = setTimeout(() => checkScript(row), 300); };
    ta.onchange = () => commit((p) => { p.scripts[id] = ta.value; }, { render: false });
    row.querySelector("[data-sid]").onchange = (e) => {
      const nid = e.target.value.trim(), bad = idProblem(nid, id, Object.keys(P().scripts || {}));
      if (bad) { refuseField(e.target, bad, id); return; }      // (§332)
      if (nid === id) return;
      commit((p) => {
        renameRefs(p, "script", id, nid);
        p.scripts = Object.fromEntries(Object.entries(p.scripts).map(([k, v]) => [k === id ? nid : k, v]));
      });
    };
    row.querySelector("[data-del-script]").onclick = () => commit((p) => {
      delete p.scripts[id];
      if (!Object.keys(p.scripts).length) delete p.scripts;
    });
  });
  box.querySelector("#add-script").onclick = () => commit((p) => {
    const id = uniqueId("script", Object.keys(p.scripts || {}));
    const first = (p.menus || [])[0];
    p.scripts = { ...(p.scripts || {}), [id]: first ? `play menu:${first.id};` : "play stop;" };
  });
}

// ---------------------------------------------------------------- titles
async function probe(path) {
  if (!path) return null;
  // (its own answer, kept or not: what was read can be dropped meanwhile; §459)
  let r = S.probes[path];
  if (!r) {
    const all = S.probes;
    try { r = await api("/api/probe?" + new URLSearchParams({ path })); }
    catch (e) { r = { error: errText(e) }; }
    all[path] = r;
  }
  return r;
}
const curTitle = () => (P().titles || []).find((x) => x.id === S.sel.id);
// a title with nothing to build from yet (a slot of a project template, §184)
const isSlot = (ti) => !!ti && !ti.source && !ti.clips && !ti.slideshow;
function fillSlot(id, path) {
  commit((p) => {
    const x = p.titles.find((y) => y.id === id);
    x.source = path;
    if (!x.chapters) x.chapters = ["00:00:00"];
  });
  takeSourceChapters(id);
}
function renderSlot(m, ti) {
  const files = [...mediaOf("video"), ...mediaOf("audio")];
  m.innerHTML = `<div class="card empty-slot" id="slot-drop">
    <h2>${esc(ti.name || ti.id)}</h2>
    <p><b>${esc(t("slot_empty"))}</b></p>
    <div class="hint">${esc(t("slot_hint"))}</div>
    <div class="row" style="margin-top:10px">
      ${files.length ? `<select id="slot-file" class="shrink"><option value="">${esc(t("slot_none"))}</option>${files.map((f) => `<option value="${esc(f)}">${esc(f.replace(/^media\//, ""))}</option>`).join("")}</select>` : ""}
      <button id="slot-choose" class="primary">${esc(t("slot_choose"))}</button>
    </div></div>`;
  const id = ti.id;
  if ($("#slot-file")) $("#slot-file").onchange = (e) => e.target.value && fillSlot(id, e.target.value);
  $("#slot-choose").onclick = () => pickUpload("video/*,audio/*,.mts,.m2ts,.vob,.m2v,.mkv", false, (paths) => fillSlot(id, paths[0]));
  const box = $("#slot-drop");
  box.addEventListener("dragover", (e) => { e.preventDefault(); box.classList.add("drop-on"); });
  box.addEventListener("dragleave", () => box.classList.remove("drop-on"));
  box.addEventListener("drop", async (e) => {
    e.preventDefault(); e.stopPropagation();
    dragDepth = 0; $("#drop-overlay").hidden = true; box.classList.remove("drop-on");
    const f = [...(e.dataTransfer?.files || [])][0];
    if (!f) return;
    const paths = await uploadFiles([f]);
    if (paths.length) fillSlot(id, paths[0]);
  });
}

function renderTitle(m) {
  S.titleSeek = null;      // (set again below for a title with a timeline: never another title's)
  const ti = curTitle();
  if (!ti) return select("disc");
  if (ti.slideshow) return renderSlideshow(m, ti);
  if (isSlot(ti)) return renderSlot(m, ti);
  let src = ti.source, join = null;
  if (ti.clips) {
    join = clipJoinNow(ti);
    if (!join) {
      m.innerHTML = `<div class="card"><h2>${esc(ti.name || ti.id)}</h2><div class="muted" id="clip-wait">${esc(t("joining"))}</div><div id="clip-box">${clipEditorHtml(ti, null)}</div></div>`;
      bindClipEditor(m, ti);
      clipJoin(ti).then(() => S.sel.view === "title" && S.sel.id === ti.id && renderMainLater(),
        (e) => { const w = $("#clip-wait"); if (w) { w.className = "hint"; w.textContent = errText(e); } });
      return;
    }
    src = join.path;
  }
  const info = S.probes[src];
  if (!info) { m.innerHTML = `<div class="muted">…</div>`; probe(src).then(() => S.sel.view === "title" && renderMainLater()); return; }
  // (a video that could not be read says so, with its error, and is read
  // again on Try again: never a title of 0 seconds; §264)
  if (info.error) {
    m.innerHTML = `<div class="card"><h2>${esc(ti.name || ti.id)}</h2><p class="hint warn" id="probe-error">${esc(t("probe_failed", { f: src.replace(/^media\//, "") }))}</p>
      <pre class="log" id="probe-error-text">${esc(info.error)}</pre><button id="probe-retry">${t("probe_retry")}</button>${ti.clips ? `<div id="clip-box">${clipEditorHtml(ti, join)}</div>` : ""}</div>`;
    if (ti.clips) bindClipEditor(m, ti);
    $("#probe-retry").onclick = () => { delete S.probes[src]; renderMain(); renderTimeline(); };
    return;
  }
  const fps = (() => { const [a, b] = String(info.fps || "30").split(/[/:]/).map(Number); return b ? a / b : a || 30; })();
  const dur = join ? join.duration : info.duration || 0;
  const ph = Math.min(S.playhead[ti.id] || 0, dur);
  const chapters = chaptersOf(ti);
  const ar = ti.aspect || P().disc.aspect;
  const chNow = Math.max(1, chapters.filter((c) => c <= ph + 1e-6).length);
  const zoom = S.monZoom || "fit";
  m.innerHTML = `<div class="monitor">
    <div class="monitor-screen ${zoom === "fit" ? "fit" : ""}"><div class="viewer" style="aspect-ratio:${ar.replace(":", " / ")};${zoom === "fit" ? "" : `width:${Math.round(720 * Number(zoom))}px`}"><img id="frame" alt=""><video id="player" playsinline preload="none" hidden></video>
      ${S.showSafe ? `<div class="safe-guides"><i></i><b></b></div>` : ""}
      ${(ti.buttons || []).length ? `<div class="tbtn-layer" id="tbtn-layer"></div>` : ""}
      <span class="tc" id="tc">${fmtTime(ph)}</span><span class="proxy-msg" id="proxy-msg" hidden></span></div></div>
    <div class="timeline" id="timeline">
      ${chapters.map((c, i) => `<div class="marker" data-ch="${i}" title="${esc(t("chapter_at", { n: i + 1 }))} ${fmtTime(c)}" style="left:${dur ? (c / dur) * 100 : 0}%"></div>`).join("")}
      ${dur ? (ti.buttons || []).map((b) => { const a = Math.min(dur, Number(b.start) || 0), e = b.end == null ? dur : Math.min(dur, Number(b.end));
        return `<div class="tbtn-bar" data-tbar="${b.start}" title="${esc(b.id)} ${fmtTime(a)}–${fmtTime(e)}" style="left:${a / dur * 100}%;width:${Math.max(0, e - a) / dur * 100}%"></div>`; }).join("") : ""}
      ${trimShades(ti, dur, "%")}
      <input type="range" id="scrub" min="0" max="${dur}" step="${(1 / fps).toFixed(5)}" value="${ph}">
    </div>
    <div class="monitor-bar transport">
      <select id="mon-zoom" class="shrink" title="${esc(t("zoom_hint"))}">${[["fit", t("zoom_fit")], ["0.5", "50%"], ["1", "100%"]].map(([v, l]) => `<option value="${v}" ${v === zoom ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
      <button class="micon ${S.showSafe ? "on" : ""}" id="mon-safe" title="${esc(t("toggle_safe"))}">${ICONS.safe}</button>
      <span class="sep"></span>
      <button class="micon" data-step="-1" title="−1s">−1s</button>
      <button class="micon" data-step="${-1 / fps}" title="${esc(t("step_back"))}">${ICONS.stepb}</button>
      <button id="play" class="micon play" title="${esc(t("play"))} (Space)">${ICONS.play}<span class="sr">${t("play")}</span></button>
      <button class="micon" data-step="${1 / fps}" title="${esc(t("step_fwd"))}">${ICONS.stepf}</button>
      <button class="micon" data-step="1" title="+1s">+1s</button>
      <span class="sep"></span>
      <button class="micon" id="mon-prev" title="${esc(t("prev_ch"))} (PgUp)">${ICONS.prevch}</button>
      <span class="chnum mono" id="mon-ch">${String(chNow).padStart(2, "0")}</span>
      <button class="micon" id="mon-next" title="${esc(t("next_ch"))} (PgDn)">${ICONS.nextch}</button>
      <button id="add-ch" class="micon" ${full("chapters", chapters.length) ? `disabled data-limit="chapters" title="${esc(limitText("chapters"))}"` : `title="${esc(t("add_chapter"))} (*)"`}>${ICONS.addch}</button>
      <span class="spacer"></span>
      <input id="tc-input" class="tc-amber mono" value="${fmtTime(ph)}" title="${t("playhead")}">
    </div>
    <div class="monitor-extra">
    <div class="meta-line"><b title="${esc(ti.name || ti.id)}">${esc(ti.name || ti.id)}</b> <span class="muted" title="${esc(join ? "" : ti.source)}">${join ? esc(t("clips_n", { n: ti.clips.length })) : esc(ti.source) + ` · ${info.width || "?"}×${info.height || "?"}`} · ${dur.toFixed(2)}s</span></div>
    ${trimHtml(ti)}
    <div id="clip-box">${clipEditorHtml(ti, join)}</div>
    <h3>${t("chapters")} (${chapters.length})${ti.slideshow ? "" : ` <button class="small" id="ch-import" title="${esc(t("cmd_import_chapters"))}">${esc(t("ch_import"))}</button> <button class="small" id="ch-export" title="${esc(t("cmd_export_chapters"))}">${esc(t("ch_export"))}</button>`}</h3>
    ${chapterOfferHtml(ti)}${namesStaleHtml(ti.id)}
    <ul class="chapter-list">${chapterEntries(ti).map((c, i) => `<li><span class="n">${i + 1}</span><span class="t" data-seek="${c.time}">${fmtTime(c.time)}</span>
      <input class="ch-name" data-ch-name="${i}" value="${esc(c.name)}" placeholder="${esc(t("chapter_at", { n: i + 1 }))}" title="${esc(t("chapter_name"))}">
      <button class="small ${c.poster != null ? "on" : ""}" data-poster="${i}" title="${esc(t("poster_hint"))}">🖼 ${c.poster != null ? fmtTime(c.poster) : t("poster")}</button>
      ${i ? `<button class="small danger" data-del="${i}" title="${esc(t("del_chapter", { n: i + 1 }))}" aria-label="${esc(t("del_chapter", { n: i + 1 }))}">✕</button>` : ""}</li>`).join("")}</ul>
    <div id="sub-editor"></div>
  </div></div>`;
  const img = $("#frame");
  let pending = null, last = -1;
  const show = (time) => {
    S.playhead[ti.id] = time; tlPlayhead(time);
    $("#tc").textContent = fmtTime(time); $("#tc-input").value = fmtTime(time);
    titleButtonLayer(ti, time);
    const n = Math.max(1, chapters.filter((c) => c <= time + 1e-6).length), chEl = $("#mon-ch");
    if (chEl) chEl.textContent = String(n).padStart(2, "0");
    const tlTc = $("#tl-tc"); if (tlTc) tlTc.textContent = fmtTime(time);
    clearTimeout(pending);
    pending = setTimeout(() => {
      if (Math.abs(time - last) < 1e-4) return;
      last = time;
      img.src = imgUrl("frame", { path: src, t: time.toFixed(3), w: 960 });
    }, 90);
  };
  img.onerror = () => { img.alt = t("frame_err"); };
  const scrub = $("#scrub");
  // Playback uses a small H.264 copy made by the server; when it stops, the
  // exact frame at that time is shown again (frame-accurate chapter marks).
  const video = $("#player"), msg = $("#proxy-msg"), playBtn = $("#play");
  const snap = (x) => Math.round(x * fps) / fps;
  const format = video.canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"') ? "mp4" : "webm";
  let playing = false;
  const toFrames = (time) => {
    playing = false; video.pause(); video.hidden = true; img.hidden = false;
    playBtn.innerHTML = `${ICONS.play}<span class="sr">${t("play")}</span>`;
    if (time != null) seek(time);
  };
  const seek = (time) => {
    if (playing) toFrames(null);
    time = Math.max(0, Math.min(dur, time)); scrub.value = time; show(time);
  };
  S.titleSeek = seek;
  scrub.oninput = () => { if (playing) toFrames(null); show(Number(scrub.value)); };
  video.onpause = () => { if (playing) toFrames(snap(video.currentTime)); };
  video.ontimeupdate = () => {
    if (!playing) return;
    scrub.value = video.currentTime; S.playhead[ti.id] = video.currentTime; tlPlayhead(video.currentTime);
    $("#tc").textContent = fmtTime(video.currentTime); $("#tc-input").value = fmtTime(video.currentTime);
    titleButtonLayer(ti, video.currentTime);
  };
  video.onerror = () => { if (video.getAttribute("src")) { msg.hidden = false; msg.textContent = t("play_err"); toFrames(null); } };
  playBtn.onclick = async () => {
    if (playing) { video.pause(); return; }
    playBtn.disabled = true;
    try {
      for (;;) {
        const st = await api("/api/proxy?" + new URLSearchParams({ path: src, format }), { method: "POST" });
        if (st.state === "ready") break;
        if (st.state === "error") throw new Error(st.error || t("play_err"));
        // (the button greyed meanwhile says why where the person looks: §174)
        msg.hidden = false; msg.textContent = playBtn.title = t("preparing", { p: Math.round(st.fraction * 100) });
        await new Promise((r) => setTimeout(r, 500));
        if (S.sel.view !== "title" || S.sel.id !== ti.id || !document.body.contains(video)) return;
      }
    } catch (e) { msg.hidden = false; msg.textContent = errText(e); return; }
    finally { playBtn.disabled = false; playBtn.title = `${t("play")} (Space)`; }
    msg.hidden = true;
    const url = imgUrl("proxy", { path: src, format });
    if (video.getAttribute("src") !== url) video.src = url;
    video.currentTime = Number(scrub.value) >= dur - 0.05 ? 0 : Number(scrub.value);
    playing = true; video.hidden = false; img.hidden = true;
    playBtn.innerHTML = `${ICONS.pause}<span class="sr">${t("pause")}</span>`;
    video.play().catch((e) => { if (playing) { msg.hidden = false; msg.textContent = errText(e); toFrames(null); } });
  };
  m.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => seek(Number(scrub.value) + Number(b.dataset.step))));
  m.querySelectorAll("[data-seek]").forEach((el) => (el.onclick = () => seek(Number(el.dataset.seek))));
  m.querySelectorAll(".marker").forEach((el) => (el.onclick = () => seek(chapters[Number(el.dataset.ch)])));
  m.querySelectorAll("[data-tbar]").forEach((el) => (el.onclick = () => seek(Number(el.dataset.tbar))));
  $("#tc-input").onchange = (e) => seek(parseTime(e.target.value));
  $("#mon-prev").onclick = () => jumpChapter(-1);
  $("#mon-next").onclick = () => jumpChapter(1);
  $("#mon-zoom").onchange = (e) => { S.monZoom = e.target.value; renderMain(); };
  $("#mon-safe").onclick = () => { S.showSafe = !S.showSafe; renderMain(); };
  if ($("#ch-import")) {
    $("#ch-import").onclick = () => runCommand("import_chapters", "button");
    $("#ch-export").onclick = () => runCommand("export_chapters", "button");
  }
  $("#add-ch").onclick = () => {
    if (playing) toFrames(snap(video.currentTime));
    const time = Number(scrub.value);
    // (a chapter within half a second of another is not added, and that is said; §331)
    if (chapters.some((c) => Math.abs(c - time) < 0.5)) { sayNote(t("why_chapter_near")); return; }
    if (refuseAtLimit("chapters", chapters.length)) return;
    commit((p) => {
      const x = p.titles.find((y) => y.id === ti.id);
      const list = chapterEntries(x); list.push({ time, name: "", poster: null }); list.sort((a, b) => a.time - b.time);
      const k = list.findIndex((c) => c.time === time) + 1;     // (the new chapter's number)
      setChapters(x, list);
      relinkChapters(p, ti.id, (n) => (n >= k ? n + 1 : n));
    });
    if (namesMenuOf(ti.id) && !namesPagesOf(ti.id).length) sayNote(t("chapter_not_in_names", { m: namesMenuOf(ti.id) }));
    S.chOffer = { tid: ti.id, added: time }; renderMain();
  };
  bindChapterOffer(ti); bindNamesStale(ti.id);
  m.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => deleteChapter(ti.id, Number(b.dataset.del))));
  // chapter names (chapter menu labels) and poster frames (their thumbnails)
  // (a name button playing the chapter takes the new name too, DECISIONS §167)
  m.querySelectorAll("[data-ch-name]").forEach((inp) => (inp.onchange = async () => {
    const i = Number(inp.dataset.chName), was = nameNumber(chapterEntries(ti)[i].name), now = nameNumber(inp.value), text = inp.value;
    const before = await renameChapter(ti.id, i, text);
    if (before != null) inp.value = before;
    else if (now && now.n !== was?.n) offerNumbers(ti.id, i, text);
  }));
  m.querySelectorAll("[data-poster]").forEach((b) => (b.onclick = () => commit((p) => {
    const x = p.titles.find((y) => y.id === ti.id), list = chapterEntries(x), e = list[Number(b.dataset.poster)];
    // (pressed again where it was set: automatic again; anywhere else, that frame; §452)
    const now = Number(scrub.value);
    e.poster = e.poster != null && Math.abs(e.poster - now) < 0.02 ? null : now; setChapters(x, list);
  })));
  show(ph);
  bindTrim(m, ti, () => { if (playing) toFrames(snap(video.currentTime)); return Number(scrub.value); });
  bindClipEditor(m, ti, seek);
  renderSubEditor(ti, () => Number(scrub.value), seek);
}

// The number a name starts with ("20. Act", "０３ Act"), in its own writing
const nameNumber = (x) => {
  const m = /^\s*([0-9]{1,3}|[０-９]{1,3})(?![0-9０-９:：])/.exec(x || "");
  return m ? { at: m[0].length - m[1].length, text: m[1], n: Number(m[1].normalize("NFKC")) } : null;
};
const withNumber = (x, n) => {
  const was = nameNumber(x), wide = /[０-９]/.test(was.text);
  let num = String(n).padStart(was.text.length > 1 && /^[0０]/.test(was.text) || was.text.length > String(n).length ? was.text.length : 0, "0");
  if (wide) num = num.replace(/[0-9]/g, (d) => String.fromCharCode(d.charCodeAt(0) + 0xfee0));
  return x.slice(0, was.at) + num + x.slice(was.at + was.text.length);
};
// The names after chapter `i` numbered in a row (one without a number between
// them is passed over), made to follow `text`'s own number: [{i, name}], none
// when they do already or there is no row (DECISIONS §450)
function followNumbers(list, i, text) {
  const own = nameNumber(text), out = [];
  if (!own) return out;
  let last = null, to = own.n;
  for (let k = i + 1; k < list.length; k++) {
    const name = list[k].broken || list[k].name, got = nameNumber(name);
    if (!got) continue;
    if (last != null && got.n !== last + 1) break;
    last = got.n; to += 1;
    if (got.n === to) return [];
    out.push({ i: k, name: withNumber(name, to), from: got.text });
  }
  return out;
}
const chapterRows = (text) => {
  const rows = text.split(/\r\n|[\r\n]/).map((x) => x.trim()).filter(Boolean), name = rows.join(" ");
  return { name, broken: rows.length > 1 ? rows[0] + "\n" + rows.slice(1).join(" ") : undefined };
};
// Under the chapters' heading, after an edit: the numbers after it made to
// follow, or the chapter just added named; gone with the next edit (§455).
// `from`: only where the next number is that one
function offerNumbers(tid, i, text, from) {
  const ti = P().titles.find((y) => y.id === tid);
  const list = ti ? followNumbers(chapterEntries(ti), i, text) : [];
  if (!list.length || (from != null && nameNumber(chapterEntries(ti)[list[0].i].name).n !== from)) return;
  S.chOffer = { tid, list };
  if (S.sel.view === "title" && S.sel.id === tid) renderMain();
}
const numbersText = (list) => {
  const one = (x) => `${x.from}→${nameNumber(x.name).text}`, a = list[0], z = list[list.length - 1];
  return t("cm_edit_numbers", { n: list.length, x: list.length > 1 ? `${one(a)} … ${one(z)}` : one(a) });
};
// The menu of names against the chapters as they are now (§455): what is in it is
// each chapter once (but a first one with no name, the part before the first act)
function namesStale(tid) {
  const pages = namesPagesOf(tid), ti = P().titles.find((x) => x.id === tid);
  if (!pages.length || !ti) return false;
  if (S.namesOld?.[tid]) return "imported";
  const list = chapterEntries(ti), head = list.length > 1 && !list[0].name && list.some((c) => c.name);
  const has = pages.flatMap((m) => m.buttons.filter((b) => /^act[0-9]+$/.test(b.id || "")).map((b) => Number(b.action.split(":").pop()))).sort((a, b) => a - b);
  const all = list.map((_, i) => i + 1), want = head ? all.slice(1) : all;
  return String(has) !== String(want) && String(has) !== String(all) && S.namesKept?.[tid] !== String(has) + "/" + want.length ? String(has) + "/" + want.length : false;
}
function namesPagesOf(tid, p = P()) {
  return (p.menus || []).filter((m) => {
    const acts = (m.buttons || []).filter((b) => /^act[0-9]+$/.test(b.id || ""));
    return acts.length && acts.every((b) => (b.action || "").startsWith(`chapter:${tid}:`));
  });
}
const namesTitleOf = (m) => (P().titles || []).find((ti) => namesPagesOf(ti.id).includes(m));
const namesStaleHtml = (tid) => (namesStale(tid) ? `<div class="row ch-offer" id="names-stale"><span class="hint">${esc(t("names_stale"))}</span><button class="small primary shrink" id="names-stale-do">${esc(t("names_remake"))}</button>
    <button class="small shrink" id="names-stale-no" title="${esc(t("ep_close"))}">✕</button></div>` : "");
function bindNamesStale(tid) {
  if (!$("#names-stale")) return;
  $("#names-stale-do").onclick = () => remakeNames(tid);
  $("#names-stale-no").onclick = () => { if (S.namesOld?.[tid]) delete S.namesOld[tid]; else S.namesKept = { ...S.namesKept, [tid]: namesStale(tid) }; renderAll(); };
}
const ownNumbers = (names) => names.length > 1 && names.filter((n) => nameNumber(n)).length * 2 > names.length;
async function remakeNames(tid) {
  const ti = P().titles.find((x) => x.id === tid), look = nlLookOf(ti), names = chapterEntries(ti).map((c) => c.name).filter(Boolean);
  // (names with numbers of their own are not numbered twice)
  if (ownNumbers(names)) look.label_format = "{name}";
  const asked = S.project, was = JSON.stringify(asked);
  let r;
  try { r = await api("/api/names_menu_remake", { method: "POST", body: { project: asked, title: tid, menu_options: look } }); }
  catch (e) { alert(nlError(e)); return; }
  if (S.project !== asked || JSON.stringify(S.project) !== was) return;     // (changed meanwhile: not over it)
  if (S.namesOld) delete S.namesOld[tid];
  commit((p) => { for (const k of Object.keys(p)) delete p[k]; Object.assign(p, r.project); }, { render: false });
  if (S.sel.view === "menu" && !allMenuIds().includes(S.sel.id)) select("menu", r.menu_id); else { S.element = null; S.sels = []; renderAll(); }
  sayNote(t("names_remade"));
}
function chapterOfferHtml(ti) {
  const o = S.chOffer;
  if (!o || o.tid !== ti.id) return "";
  const i = o.list ? 0 : chapterEntries(ti).findIndex((c) => Math.abs(c.time - o.added) < 0.0005);
  return i < 0 ? "" : `<div class="row ch-offer" id="ch-offer"><button class="small primary" id="ch-offer-do">${esc(o.list ? numbersText(o.list) : t("ch_offer_name", { n: i + 1 }))}</button>
    <button class="small shrink" id="ch-offer-no" title="${esc(t("ep_close"))}">✕</button></div>`;
}
function bindChapterOffer(ti) {
  const go = $("#ch-offer-do"), o = S.chOffer;
  if (!go || !o) return;
  $("#ch-offer-no").onclick = () => { S.chOffer = null; renderMain(); };
  go.onclick = () => {
    if (o.list) { const [a, ...more] = o.list; renameChapter(ti.id, a.i, a.name, more); return; }
    editChapterLabel(ti.id, chapterEntries(ti).findIndex((c) => Math.abs(c.time - o.added) < 0.0005), go);
  };
}
// A chapter named `text` (a line break in it: where its label breaks on the
// chapter menu), with `more` chapters ([{i, name}]) in the same step, and the
// name buttons playing them, and its `poster` when given; gives the name back when it could not be done.
async function renameChapter(tid, i, text, more = [], poster = undefined) {
  const list0 = chapterEntries(P().titles.find((y) => y.id === tid)), before = list0[i]?.name || "";
  const todo = [{ i, name: text }, ...more].map((x) => ({ ...chapterRows(x.name), i: x.i, was: list0[x.i] })).filter((x) => x.was);
  let labels = [];
  try {
    labels = (await Promise.all(todo.filter((x) => x.name !== x.was.name || (x.broken || "") !== (x.was.broken || "")).map((x) => api("/api/chapter_rename", { method: "POST",
      body: { project: P(), title: tid, chapter: x.i + 1, old: x.was.name, name: x.name, ...(x.broken ? { broken: x.broken } : {}) } })))).flatMap((x) => x.labels);
  } catch (e) { alert(nlError(e)); return before; }
  // (the chapters by their times: one added or deleted while the server
  // answered moves the numbers; a chapter gone since is left alone)
  const find = (list, x) => list.find((c) => Math.abs(c.time - x.was.time) < 0.0005);
  const now = P().titles.find((y) => y.id === tid);
  if (!now || !todo.length || !find(chapterEntries(now), todo[0])) return null;
  commit((p) => {
    const x = p.titles.find((y) => y.id === tid), list = chapterEntries(x);
    for (const d of todo) { const e = find(list, d); if (e) { e.name = d.name; e.broken = d.broken; } }
    if (poster !== undefined) find(list, todo[0]).poster = poster;
    setChapters(x, list);
    for (const l of labels) {
      const b = (p.menus || []).find((mm) => mm.id === l.menu)?.buttons?.find((bb) => bb.id === l.button);
      if (b) b.label = l.label;
    }
  });
  return null;
}
// The chapter menu the app makes: a chapter clicked on its picture opens its
// name there, on the lines it is to have (DECISIONS §448)
function drawChapterSpots() {
  // (while the menu is drawn again, the places of the picture still shown)
  const stage = $("#stage"), gen = generatedMenus().find((g) => g.id === S.sel.id), r = S.preview || (S.genShown?.id === S.sel.id ? S.genShown : null);
  if (!stage || !gen || !r?.buttons) return;
  stage.querySelectorAll(".ch-spot").forEach((n) => n.remove());
  const W = 720, H = discH(), ti = P().titles.find((x) => x.id === gen.title);
  const put = ([x0, y0, x1, y1], title) => {
    const el = document.createElement("button");
    el.className = "ch-spot"; el.title = title; el.setAttribute("aria-label", title);
    el.style.cssText = `left:${x0 / W * 100}%;top:${y0 / H * 100}%;width:${(x1 - x0) / W * 100}%;height:${(y1 - y0) / H * 100}%`;
    stage.appendChild(el);
    return el;
  };
  const word = (rect, key, name, given) => {
    const el = put(rect, `${t("cm_edit_word")}: ${t(name)}`);
    el.dataset.word = key; el.onclick = () => editMenuWord(ti.id, key, t(name), given, el);
  };
  let top = H, left = W;
  for (const b of r.buttons) {
    const ch = /^chapter:(.+):(\d+)$/.exec(b.action || "");
    if (!ch || ch[1] !== gen.title) {
      const w = { back: "BACK", prev: "PREV", next: "NEXT" }[b.id];
      if (w) word(b.rect, `${b.id}_label`, `cm_${b.id}_label`, w);
      continue;
    }
    const i = Number(ch[2]) - 1;
    top = Math.min(top, b.rect[1]); left = Math.min(left, b.rect[0]);
    if (!chapterEntries(ti)[i]) continue;
    const el = put(b.rect, t("cm_edit_label"));
    el.dataset.spot = i;
    el.setAttribute("aria-label", `${t("cm_edit_label")}: ${chapterEntries(ti)[i].name || i + 1}`);
    el.onclick = () => editChapterLabel(ti.id, i, el);
  }
  // (names too long for their place: said, with the way to more room; §461)
  const flat = (x) => String(x ?? "").replace(/\s+/g, ""), tip = $("#cm-edit-tip");
  const cut = r.buttons.map((b) => [b, /^chapter:.+:(\d+)$/.exec(b.action || "")]).filter(([b, ch]) => {
    const name = ch && chapterEntries(ti)[ch[1] - 1]?.name;
    return name && String(b.label ?? "").includes("...") && flat(b.label) !== flat(name);
  }).map(([, ch]) => Number(ch[1]));
  $("#cm-cut")?.remove();
  if (cut.length && tip) {
    tip.insertAdjacentHTML("afterend", `<div class="hint warn" id="cm-cut">${esc(t("cm_cut", { n: cut.join(t("clip_list_sep")) }))} <button class="small" id="cm-cut-size">${esc(t("cm_cut_size"))}</button></div>`);
    $("#cm-cut-size").onclick = async () => { await chapterMenuSettings(gen.title); const f = $("#inspector [data-cmn=label_size]"); f?.scrollIntoView({ block: "center" }); f?.focus(); };
  }
  // (the heading: what is over the first row of pictures)
  const h0 = 40 * H / 480;
  if (left < W && top - 2 > h0 + 8) word([left, h0, W - left, top - 2], "title", "cm_heading", ti.name || ti.id);
}
// (`spot`: what was clicked, on the menu's picture or in the timeline; the
// editor stands beside it, and a press anywhere else keeps what was typed)
// where a chapter's automatic picture is taken, and where the chapter ends
function chapterShot(ti, i, all = chapterEntries(ti), len = titleLength(ti)) {
  const c = all[i], cm = typeof ti.auto_chapter_menu === "object" ? ti.auto_chapter_menu : {};
  const off = Number(cm.thumbnail_offset ?? P().disc.thumbnail_offset ?? 1), next = all[i + 1]?.time ?? (len > c.time ? len : c.time + 2 * Math.max(1, off));
  return { auto: c.time + Math.min(off, (next - c.time) / 2), next };
}
// How much of a picture is not black, 0 to 1 (DECISIONS §464), kept by its
// address, which changes with the file
const LIT = new Map(), BLACK = 0.01, BRIGHT = 0.15;
async function litShare(f) {
  const url = imgUrl("frame", { path: f.path, t: f.t.toFixed(3), w: 96 });
  if (!LIT.has(url)) {
    let share = 1;       // (no picture to read: nothing is said of it)
    try {
      const img = new Image(), c = document.createElement("canvas");
      img.src = url; await img.decode();
      c.width = 48; c.height = 27;
      const g = c.getContext("2d", { willReadFrequently: true });
      g.drawImage(img, 0, 0, 48, 27);
      const d = g.getImageData(0, 0, 48, 27).data;
      let n = 0;
      for (let k = 0; k < d.length; k += 4) if (Math.max(d[k], d[k + 1], d[k + 2]) > 40) n++;
      share = n / (d.length / 4);
    } catch (e) { /* (said where the picture is shown) */ }
    LIT.set(url, share);
  }
  return LIT.get(url);
}
// the first picture after `at` that is bright, or the brightest there is before `till`
async function brighterAt(ti, at, till, on = () => true) {
  let best = null;
  for (const d of [1, 2, 3, 5, 8, 12, 17, 23, 30, 40, 55, 75, 100, 140, 200]) {
    const x = Math.round((at + d) * 1000) / 1000, f = x < till ? frameAt(ti, x) : null;
    if (!f) break;
    const v = await litShare(f);
    if (!on()) return null;
    if (v >= BRIGHT) return x;
    if (v > BLACK && (!best || v > best.v)) best = { v, x };
  }
  return best ? best.x : null;
}
// The automatic pictures of the chapters a menu shows: [{title, i, at}]
function autoShots(p = P()) {
  const out = [];
  for (const ti of p.titles || []) {
    if (ti.slideshow) continue;
    const shown = new Set((p.menus || []).flatMap((m) => (m.buttons || []).filter((b) => b.thumbnail && b.thumbnail.time == null).map((b) => b.action)));
    const all = chapterEntries(ti), len = titleLength(ti);
    all.forEach((c, i) => {
      if (c.poster == null && (ti.auto_chapter_menu || shown.has(`chapter:${ti.id}:${i + 1}`))) out.push({ title: ti.id, i, at: chapterShot(ti, i, all, len).auto });
    });
  }
  return out;
}
const shotsKey = (shots) => JSON.stringify([S.dir, shots, S.fileRev]);
// looked at one by one, a moment after an edit; said by the assistant when a picture is black
function darkLook() {
  const shots = autoShots(), now = shotsKey(shots);
  if (S.dark?.of === now || S.darkAsked === now) return;
  S.darkAsked = now;
  clearTimeout(S.darkTimer);
  if (!shots.length) { S.dark = { of: now, list: [] }; return; }
  S.darkTimer = setTimeout(async () => {
    const list = [];
    for (const x of shots) {
      const ti = (P()?.titles || []).find((y) => y.id === x.title), f = ti && frameAt(ti, x.at);
      if (f && await litShare(f) < BLACK) list.push(x);
      if (S.darkAsked !== now || !P()) return;
    }
    S.dark = { of: now, list };
    if (list.length) renderAssist();
  }, 1500);
}
// The buttons with a chapter's picture whose words or picture are not the
// chapter's own: a chapter menu made ordinary menus, and chapters changed since
// (before 1.6.27 they did not follow): [{menu, button, title, i, label, time}]
function staleButtons(p = P()) {
  const bare = (x) => String(x || "").replace(/\s+/g, ""), out = [];
  for (const ti of p.titles || []) {
    const all = chapterEntries(ti);
    for (const m of p.menus || []) for (const b of m.buttons || []) {
      const at = b.thumbnail ? new RegExp(`^chapter:${ti.id}:(\\d+)$`).exec(b.action || "") : null, c = at && all[Number(at[1]) - 1];
      if (!c) continue;
      const has = bare(b.label), name = bare(c.name);
      const label = !!name && !!has && has !== name && !(has.endsWith("...") && name.startsWith(has.slice(0, -3)));
      const time = c.poster != null && Math.abs((b.thumbnail.time == null ? -1 : parseTime(b.thumbnail.time)) - c.poster) > 0.0005;
      if (label || time) out.push({ menu: m.id, button: b.id, title: ti.id, i: Number(at[1]) - 1, label, time });
    }
  }
  return out;
}
// what the person said to leave as it is, until it changes
const leftKey = (pr) => `${S.dir}|${pr.leave}`;
const isLeft = (pr) => (store.get("assist_left", {}) || {})[leftKey(pr)] === pr.sig;
function editChapterLabel(tid, i, spot, button = null) {
  closeChapterEdit?.();
  const c = chapterEntries(P().titles.find((x) => x.id === tid))[i];
  if (!c) return;
  const r = spot.getBoundingClientRect(), written = (c.broken || c.name).trim();
  // (its picture too, chosen in the chapter with the menu in view; §452)
  const ti = P().titles.find((x) => x.id === tid), all = chapterEntries(ti), len = titleLength(ti), fps = P().disc.standard === "PAL" ? 25 : 30000 / 1001;
  const { auto, next } = chapterShot(ti, i, all, len);
  let poster = c.poster, at = poster ?? auto, timer = null;
  let video = null, asked = 0, where = () => at, stopVideo = () => {}, readTime = () => {};
  const from = Math.min(c.time, at), till = Math.max(next - 1 / fps, at), pic = !ti.slideshow && !!frameAt(ti, at);
  const box = document.createElement("div");
  box.id = "ch-edit"; box.className = "ch-edit"; box.setAttribute("role", "dialog"); box.setAttribute("aria-labelledby", "ch-edit-head");
  box.innerHTML = `<div class="ch-edit-top"><button class="small shrink" data-ch-go="-1" title="${esc(t("prev_ch"))}" ${i ? "" : "disabled"}>◀</button>
      <label id="ch-edit-head" for="ch-edit-text">${esc(t("chapter_label", { n: i + 1 }))}</label>
      <button class="small shrink" data-ch-go="1" title="${esc(t("next_ch"))}" ${i + 1 < all.length ? "" : "disabled"}>▶</button></div>
    <textarea id="ch-edit-text" rows="2" placeholder="${esc(t("cm_edit_empty"))}">${esc(c.broken || c.name)}</textarea>
    <div class="hint">${esc(t("cm_edit_hint"))}</div>
    ${pic ? `<div id="ch-edit-pic"><span>${esc(t("cm_edit_pic"))}</span><div class="ch-edit-screen" id="ch-edit-screen"><img id="ch-edit-img" alt=""></div>
      <input type="range" id="ch-edit-at" min="${from}" max="${Math.max(from, till)}" step="any" value="${at}" aria-label="${esc(t("cm_edit_pic"))}">
      <div class="row pic-row">${[[-3, "◀ 3s"], [3, "3s ▶"], [-1, "−1s"], [1, "+1s"], [-1 / fps, "◀"], [1 / fps, "▶"]].map(([d, l]) => `<button class="small shrink" data-pic-step="${d}" title="${esc(t(Math.abs(d) < 1 ? "pic_step_frame" : "pic_step_second", { n: Math.abs(d) }))}">${LANG === "ja" ? l.replace("s", "秒") : l}</button>`).join("")}</div>
      <div class="row pic-row"><button class="small shrink" id="ch-edit-play" title="${esc(t("pic_play_hint"))}">▶</button><input class="mono" id="ch-edit-time" title="${esc(t("pic_time_hint"))}" aria-label="${esc(t("pic_time_hint"))}"><button class="small shrink" id="ch-edit-auto">${esc(t("pic_auto"))}</button></div>
      <div class="row pic-row"><button class="small shrink" id="ch-edit-bright" title="${esc(t("pic_bright_hint"))}">${esc(t("pic_bright"))}</button></div>${ti.auto_chapter_menu ? `<button class="small shrink" id="ch-edit-all" title="${esc(t("pic_all_hint"))}">${esc(t("pic_all"))}</button>` : ""}</div>` : ""}
    <label class="check" id="ch-edit-follow" hidden><input type="checkbox" id="ch-edit-numbers"> <span></span></label>
    <div class="row"><button class="small shrink" id="ch-edit-no">${esc(t("cancel"))}</button><button class="small primary shrink" id="ch-edit-ok">${esc(t("ok"))}</button></div>`;
  document.body.appendChild(box);
  // (under it, or over it where there is no room under)
  const under = r.bottom + 4 + box.offsetHeight <= innerHeight;
  box.style.left = Math.max(4, Math.min(r.left, innerWidth - box.offsetWidth - 4)) + "px";
  box.style.top = Math.max(4, under ? r.bottom + 4 : r.top - box.offsetHeight - 4) + "px";
  const text = $("#ch-edit-text");
  if (pic) {
    const show = (wait) => {
      $("#ch-edit-at").value = at; $("#ch-edit-time").value = fmtTime(at); $("#ch-edit-auto").disabled = poster == null;
      clearTimeout(timer);
      timer = setTimeout(() => { const f = frameAt(ti, at), img = $("#ch-edit-img"); if (img && f) img.src = imgUrl("frame", { path: f.path, t: f.t.toFixed(3), w: 320 }); }, wait);
    };
    const go = (x) => { stopVideo(); at = Math.round(Math.max(from, Math.min(till, x)) * 1000) / 1000; poster = at; show(150); };
    $("#ch-edit-at").oninput = (e) => go(Number(e.target.value));
    box.querySelectorAll("[data-pic-step]").forEach((b) => (b.onclick = () => go(at + Number(b.dataset.picStep))));
    $("#ch-edit-auto").onclick = () => { stopVideo(); poster = null; at = auto; show(0); };
    $("#ch-edit-bright").onclick = async (e) => {
      const b = e.currentTarget, was = at;
      stopVideo(); b.disabled = true;
      const x = await brighterAt(ti, at, till, () => box.isConnected && at === was);
      b.disabled = false;
      if (!box.isConnected || at !== was) return;
      if (x == null) b.textContent = t("pic_bright_none"); else go(x);
    };
    // (a time typed: 1:23:45.6, 3:05 or seconds; anything else is put back)
    readTime = () => {
      const v = $("#ch-edit-time").value.normalize("NFKC").trim(), x = v ? parseTime(v) : NaN;
      if (v === fmtTime(at)) return;
      if (Number.isFinite(x)) go(x); else show(0);
    };
    $("#ch-edit-time").onchange = () => readTime();
    // the recording played here; the picture is where it is stopped (§455)
    const btn = $("#ch-edit-play"), label = (on) => { btn.textContent = on ? "❚❚" : "▶"; };
    stopVideo = () => {
      asked++; btn.disabled = false; label(false);
      if (!video) return;
      video.pause(); video.remove(); video = null;
    };
    btn.onclick = async () => {
      if (video) { const x = where(); go(x); return; }
      const mine = ++asked, f = frameAt(ti, at >= till - 0.05 ? from : at), start = at >= till - 0.05 ? from : at;
      if (!f) return;
      btn.disabled = true;
      try {
        const format = await proxyReady(f.path, () => box.isConnected && asked === mine, (p) => { btn.textContent = `${p}%`; });
        if (!format) return;
        const v = document.createElement("video");
        v.playsInline = true; v.src = imgUrl("proxy", { path: f.path, format }); v.currentTime = f.t;
        where = () => start + Math.max(0, v.currentTime - f.t);
        v.ontimeupdate = () => {
          if (video !== v) return;
          if (where() >= till) { go(till); return; }
          $("#ch-edit-at").value = where(); $("#ch-edit-time").value = fmtTime(where());
        };
        v.onended = () => { if (video === v) go(where()); };
        v.onerror = () => { if (video === v) { stopVideo(); alert(t("play_err")); } };
        video = v; $("#ch-edit-screen").appendChild(v); label(true);
        await v.play();
      } catch (e) { if (asked === mine) { stopVideo(); if (e.name !== "AbortError") alert(errText(e)); } }
      finally { if (asked === mine) btn.disabled = false; }
    };
    show(0);
  }
  const close = () => { stopVideo(); clearTimeout(timer); closeChapterEdit = null; document.removeEventListener("pointerdown", outside, true); box.remove(); };
  // (the numbers after it: moved up when its own number is taken there, offered when a gap is left)
  let follow = [], touched = false;
  const numbers = () => {
    const list = chapterEntries(P().titles.find((x) => x.id === tid));
    follow = followNumbers(list, i, text.value);
    $("#ch-edit-follow").hidden = !follow.length;
    if (!follow.length) return;
    const a = follow[0];
    $("#ch-edit-follow span").textContent = numbersText(follow);
    if (!touched) $("#ch-edit-numbers").checked = text.value.trim() !== written && nameNumber(a.name).n > Number(a.from.normalize("NFKC"));
  };
  $("#ch-edit-numbers").onchange = () => { touched = true; };
  text.oninput = numbers; numbers();
  const save = async () => {
    // (playing: the picture is the one in view; a time typed and not yet entered counts)
    if (video) { const x = Math.round(Math.max(from, Math.min(till, where())) * 1000) / 1000; stopVideo(); poster = x; } else readTime();
    const v = text.value, more = follow.length && $("#ch-edit-numbers").checked ? follow : [];
    close();
    if (v.trim() !== written || more.length || poster !== c.poster) await renameChapter(tid, i, v, more, poster);
    // (a poster chosen before the menus followed it: OK puts it on the button; §454)
    const on = (p) => button && (p.menus || []).find((x) => x.id === button.menu)?.buttons?.find((x) => x.id === button.id)?.thumbnail;
    if (poster != null && on(P()) && Math.abs(parseTime(on(P()).time ?? -1) - poster) > 0.0005) commit((p) => { on(p).time = poster; });
  };
  // (on to another chapter, this one kept: ◀ ▶, or its picture pressed; §455)
  const go = async (k, at) => {
    const time = all[k].time;
    await save();
    const k2 = chapterEntries(P().titles.find((x) => x.id === tid) || {}).findIndex((x) => Math.abs(x.time - time) < 0.0005);
    if (k2 >= 0) editChapterLabel(tid, k2, { getBoundingClientRect: () => at });
  };
  const outside = (e) => {
    if (box.contains(e.target)) return;
    const other = e.target.closest?.("[data-spot]");
    if (!other || !all[Number(other.dataset.spot)]) { save(); return; }
    e.preventDefault(); e.stopPropagation();
    go(Number(other.dataset.spot), other.getBoundingClientRect());
  };
  box.querySelectorAll("[data-ch-go]").forEach((b) => (b.onclick = () => go(i + Number(b.dataset.chGo), r)));
  closeChapterEdit = close;
  document.addEventListener("pointerdown", outside, true);
  $("#ch-edit-no").onclick = close; $("#ch-edit-ok").onclick = save;
  // (every thumbnail that is automatic, moved at once: the chapter menu's own setting; §455)
  if ($("#ch-edit-all")) $("#ch-edit-all").onclick = async () => {
    await save(); await chapterMenuSettings(tid);
    const f = $("#inspector [data-cmf=thumbnail_offset]");
    f?.scrollIntoView({ block: "center" }); f?.focus();
  };
  box.onkeydown = (e) => {
    e.stopPropagation();
    if (e.isComposing) return;
    if (e.key === "Escape") { e.preventDefault(); close(); }
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); save(); }
  };
  text.focus(); text.select();
}
let closeChapterEdit = null;
// the pages of a chapter menu, turned where it is shown (§455)
function chapterPagesHtml(gen) {
  const pages = generatedMenus().filter((g) => g.title === gen.title), k = pages.findIndex((g) => g.id === gen.id);
  return pages.length < 2 ? "" : ` <button class="small shrink" data-cm-page="${esc(pages[k - 1]?.id || "")}" title="${esc(t("cm_page_prev"))}" ${k ? "" : "disabled"}>◀</button>
    <span class="shrink mono" id="cm-page">${k + 1} / ${pages.length}</span> <button class="small shrink" data-cm-page="${esc(pages[k + 1]?.id || "")}" title="${esc(t("cm_page_next"))}" ${k + 1 < pages.length ? "" : "disabled"}>▶</button>`;
}
// The chapter menu's own words (heading, BACK, PREV, NEXT), typed where they are (§455)
function editMenuWord(tid, key, label, given, spot) {
  closeChapterEdit?.();
  const cmOf = (ti) => (typeof ti.auto_chapter_menu === "object" ? ti.auto_chapter_menu : {});
  const was = cmOf(P().titles.find((x) => x.id === tid))[key] || "", r = spot.getBoundingClientRect(), box = document.createElement("div");
  box.id = "ch-edit"; box.className = "ch-edit"; box.setAttribute("role", "dialog"); box.setAttribute("aria-labelledby", "ch-edit-head");
  box.innerHTML = `<label id="ch-edit-head" for="ch-edit-text">${esc(label)}</label><input id="ch-edit-text" value="${esc(was)}" placeholder="${esc(given)}">
    <div class="row"><button class="small shrink" id="ch-edit-more">${esc(t("cm_open_settings"))}</button><button class="small shrink" id="ch-edit-no">${esc(t("cancel"))}</button><button class="small primary shrink" id="ch-edit-ok">${esc(t("ok"))}</button></div>`;
  document.body.appendChild(box);
  box.style.left = Math.max(4, Math.min(r.left, innerWidth - box.offsetWidth - 4)) + "px";
  box.style.top = Math.max(4, r.bottom + 4 + box.offsetHeight <= innerHeight ? r.bottom + 4 : r.top - box.offsetHeight - 4) + "px";
  const text = $("#ch-edit-text");
  const close = () => { closeChapterEdit = null; document.removeEventListener("pointerdown", outside, true); box.remove(); };
  const save = () => {
    const v = text.value.trim();
    close();
    if (v !== was) commit((p) => {
      const x = p.titles.find((y) => y.id === tid);
      x.auto_chapter_menu = { ...cmOf(x) };
      if (v) x.auto_chapter_menu[key] = v; else delete x.auto_chapter_menu[key];
    });
  };
  const outside = (e) => { if (!box.contains(e.target)) save(); };
  closeChapterEdit = close;
  document.addEventListener("pointerdown", outside, true);
  $("#ch-edit-no").onclick = close; $("#ch-edit-ok").onclick = save;
  $("#ch-edit-more").onclick = () => { save(); chapterMenuSettings(tid); };
  box.onkeydown = (e) => {
    e.stopPropagation();
    if (e.isComposing) return;
    if (e.key === "Escape") { e.preventDefault(); close(); }
    if (e.key === "Enter" && e.target === text) { e.preventDefault(); save(); }
  };
  text.focus(); text.select();
}
// the chapter whose picture the chosen button of a menu shows: {tid, i} (§454)
function chapterPicture() {
  const b = S.sel.view === "menu" && S.element?.kind === "button" && S.sels.length < 2 ? curMenu()?.buttons?.[S.element.i] : null;
  const m = b?.thumbnail && /^chapter:(.+):(\d+)$/.exec(b.action || "");
  const ti = m && P().titles.find((x) => x.id === m[1]);
  return ti && chapterEntries(ti)[Number(m[2]) - 1] ? { tid: ti.id, i: Number(m[2]) - 1 } : null;
}
function editChapterPicture() {
  const c = chapterPicture();
  if (c) editChapterLabel(c.tid, c.i, $(`.stage .el[data-kind="button"][data-i="${S.element.i}"]`) || $("#stage"), { menu: curMenu().id, id: curMenu().buttons[S.element.i].id });
}
// ---------------------------------------------------------------- start and end (§205)
// A title of one recording keeps the part from its start to its end (`in`,
// `out`: the recording's times); a title made of clips sets the in or out of
// the clip at the playhead. The preview shows the whole recording, the part
// left out shaded.
const trimmable = (ti) => !!ti && !!ti.source && !ti.clips && !ti.slideshow && mediaOf("video").includes(ti.source);
const trimOf = (ti) => ({ a: ti.in != null ? parseTime(ti.in) : 0, b: ti.out != null ? parseTime(ti.out) : null });
// chapters outside the kept part (the build drops them; the one playing at the start moves to it)
function trimDropped(ti) {
  if (!trimmable(ti) || (ti.in == null && ti.out == null)) return 0;
  const { a, b } = trimOf(ti), cs = chapterEntries(ti);
  const before = cs.filter((c) => c.time < a - 1e-6), at = cs.some((c) => Math.abs(c.time - a) <= 1e-6);
  const gone = before.filter((c, i) => (at || i < before.length - 1) && (c.time > 1e-6 || c.name));
  return gone.length + (b != null ? cs.filter((c) => c.time >= b - 1e-6).length : 0);
}
function trimShades(ti, dur, unit, pps) {
  if (!trimmable(ti) || !dur || (ti.in == null && ti.out == null)) return "";
  const { a, b } = trimOf(ti), at = (x) => (unit === "%" ? `${(x / dur) * 100}%` : `${x * pps}px`);
  return (a > 0 ? `<div class="trim-shade" data-trim="in" style="left:0;width:${at(Math.min(a, dur))}" title="${esc(t("trim_start"))} ${fmtTime(a)}"></div>` : "")
    + (b != null && b < dur ? `<div class="trim-shade" data-trim="out" style="left:${at(b)};width:${at(dur - b)}" title="${esc(t("trim_end"))} ${fmtTime(b)}"></div>` : "");
}
function trimHtml(ti) {
  const clipsHere = !!ti.clips && !ti.slideshow;
  if (!trimmable(ti) && !clipsHere) return "";
  const n = trimDropped(ti);
  return `<div class="trim-box"><h3>${t("trim")}</h3><div class="row trim-row">
    ${clipsHere ? "" : `<label>${t("trim_start")} <input id="trim-in" class="mono shrink" style="width:110px" value="${esc(ti.in != null ? fmtTime(parseTime(ti.in)) : "")}" placeholder="00:00:00.000"></label>`}
    <button class="small" id="trim-in-here">${t("set_start_here")}</button>
    ${clipsHere ? "" : `<label>${t("trim_end")} <input id="trim-out" class="mono shrink" style="width:110px" value="${esc(ti.out != null ? fmtTime(parseTime(ti.out)) : "")}" placeholder="${esc(t("clip_end"))}"></label>`}
    <button class="small" id="trim-out-here">${t("set_end_here")}</button>
    ${!clipsHere && (ti.in != null || ti.out != null) ? `<button class="small" id="trim-clear">${t("trim_clear")}</button>` : ""}</div>
    <div class="hint">${esc(t(clipsHere ? "trim_clip_hint" : "trim_hint"))}</div>
    ${n ? `<div class="hint warn" id="trim-dropped">${esc(t("trim_dropped", { n }))}</div>` : ""}</div>`;
}
// set the start ("in") or end ("out") at `time` (a time in the title's
// preview; null: none). Refused (said) when the end would not be after the start.
function setTrim(ti, which, time) {
  if (ti.clips) {
    const join = clipJoinNow(ti);
    if (!join || time == null) return false;
    const i = Math.max(0, join.clips.findIndex((j, k) => time < j.start + j.duration || k === join.clips.length - 1));
    const c = ti.clips[i];
    if (isStill(c)) { alert(t("trim_still")); return false; }   // (said, not silent: §271)
    const at = (c.in != null ? parseTime(c.in) : 0) + Math.max(0, time - join.clips[i].start);
    const a = which === "in" ? at : (c.in != null ? parseTime(c.in) : 0), b = which === "out" ? at : (c.out != null ? parseTime(c.out) : null);
    if (b != null && b <= a) { alert(t("trim_order")); return false; }
    commit((p) => { p.titles.find((y) => y.id === ti.id).clips[i][which] = fmtTime(at); });
    return true;
  }
  const { a, b } = trimOf(ti), na = which === "in" ? time ?? 0 : a, nb = which === "out" ? time : b;
  if (nb != null && nb <= na) { alert(t("trim_order")); return false; }
  commit((p) => {
    const x = p.titles.find((y) => y.id === ti.id);
    if (time == null || (which === "in" && time <= 0)) delete x[which]; else x[which] = fmtTime(time);
  });
  return true;
}
function bindTrim(m, ti, now) {
  const here = (which) => () => setTrim(ti, which, now());
  const b1 = m.querySelector("#trim-in-here"), b2 = m.querySelector("#trim-out-here");
  if (b1) b1.onclick = here("in");
  if (b2) b2.onclick = here("out");
  for (const which of ["in", "out"]) {
    const inp = m.querySelector(`#trim-${which}`);
    if (!inp) continue;
    inp.onchange = () => {
      const v = inp.value.trim();
      let x = null;
      if (v) { try { x = parseTime(v); } catch (e) { x = NaN; } }
      if (v && !Number.isFinite(x)) { alert(t("trim_bad_time")); renderMain(); return; }
      if (!setTrim(ti, which, x)) renderMain();
    };
  }
  const clr = m.querySelector("#trim-clear");
  if (clr) clr.onclick = () => commit((p) => { const x = p.titles.find((y) => y.id === ti.id); delete x.in; delete x.out; });
}

// ---------------------------------------------------------------- subtitle editor
async function renderSubEditor(ti, playhead, seek) {
  const box = $("#sub-editor");
  if (!box) return;
  const tracks = ti.subtitles || [];
  S.subTrack = Math.min(S.subTrack || 0, Math.max(0, tracks.length - 1));
  const head = `<h3>${t("subtitle_editor")}</h3>
    <div class="row">${tracks.length ? selectHtml("subtrack", tracks.map((x, i) => [String(i), `${i + 1}: ${x.file.replace(/^media\//, "")}${x.lang ? " (" + x.lang + ")" : ""}`]), String(S.subTrack), 'id="sub-track"') : `<span class="hint">${esc(t("no_sub_tracks"))}</span>`}
      <button class="small shrink" id="sub-new">${t("new_srt")}</button></div>`;
  if (!tracks.length) { box.innerHTML = head; bindNew(); return; }
  const path = tracks[S.subTrack].file, offset = tracks[S.subTrack].offset ?? "";
  let data, failed;
  try { data = await api("/api/subtitles?" + new URLSearchParams({ path, offset })); }
  catch (e) { failed = e; }
  // (the page may have been drawn again while the cues were read: a
  // chapter's name changed, say. This editor's box is then gone and the
  // new one is filled by its own call; DECISIONS §197)
  if (!box.isConnected) return;
  if (failed) { box.innerHTML = head + `<div class="hint">${esc(errText(failed))}</div>`; bindNew(); return; }
  const cues = data.cues;
  box.innerHTML = head + (data.editable ? "" : `<div class="hint">${esc(t("sub_readonly"))} <button class="small" id="sub-convert">${t("convert_srt")}</button></div>`) +
    `<table class="cues"><tbody>${cues.map((c, i) => `<tr data-cue="${i}">
      <td><input class="mono" data-f="start" value="${fmtTime(c.start)}" ${data.editable ? "" : "disabled"}></td>
      <td><input class="mono" data-f="end" value="${fmtTime(c.end)}" ${data.editable ? "" : "disabled"}></td>
      <td style="width:100%"><textarea data-f="text" rows="${Math.max(1, c.text.split("\n").length)}" ${data.editable ? "" : "disabled"}>${esc(c.image ? "▣ " + c.image.split("/").pop() : c.text)}</textarea></td>
      <td>${selectHtml("pos", [["", t("sub_track_pos")], ["top", t("sub_top")], ["bottom", t("sub_bottom")]], c.position || "", `data-f="position" ${data.editable ? "" : "disabled"}`)}</td>
      <td><button class="small" data-go="${i}" title="${esc(t("playhead"))}">▶</button>${data.editable ? `<button class="small danger" data-delcue="${i}">✕</button>` : ""}</td></tr>`).join("")}</tbody></table>
    ${data.editable ? `<button class="small" id="sub-add">${t("add_cue")}</button>` : ""}`;
  const save = async (list, inp) => {
    // (a time that is not a time, or a cue ending before it starts, is not
    // saved: said under the field, which keeps what was typed to be put
    // right, the file left as it was; §330)
    const bad = list.findIndex((c) => !(Number.isFinite(c.start) && Number.isFinite(c.end) && c.end > c.start && c.start >= 0));
    if (bad >= 0) {
      if (inp) { refuseField(inp, t("cue_bad_time", { n: bad + 1 })); inp.focus(); return; }
      alert(t("cue_bad_time", { n: bad + 1 }));
    } else {
      try { await api("/api/subtitles?" + new URLSearchParams({ path }), { method: "PUT", body: { cues: list } }); }
      catch (e) { alert(errText(e)); }
    }
    renderSubEditor(ti, playhead, seek);
  };
  box.querySelectorAll("[data-go]").forEach((b) => (b.onclick = () => seek(cues[Number(b.dataset.go)].start)));
  if (data.editable) {
    box.querySelectorAll("tr[data-cue]").forEach((row) => row.querySelectorAll("[data-f]").forEach((inp) => (inp.onchange = () => {
      const c = cues[Number(row.dataset.cue)], f = inp.dataset.f;
      if (f === "start" || f === "end") c[f] = parseTime(inp.value); else c[f] = inp.value || null;
      save(cues, inp);
    })));
    // (the file is written at once, outside Undo: asked first; §330)
    box.querySelectorAll("[data-delcue]").forEach((b) => (b.onclick = () => {
      const k = Number(b.dataset.delcue);
      if (!confirm(t("confirm_del_cue", { n: k + 1, x: (cues[k].text || "").split("\n")[0] }))) return;
      cues.splice(k, 1); save(cues);
    }));
    $("#sub-add", box).onclick = () => { const st = playhead(); cues.push({ start: st, end: st + 2, text: t("new_cue_text") }); save(cues); };
  } else {
    $("#sub-convert", box).onclick = async () => {
      // (to a file of its own when the name is taken, never over the file
      // this track reads: another track may read it too, and Undo gives the
      // track that file and its offset back; DECISIONS §259)
      const base = path.replace(/\.[^.]+$/, ""), used = new Set(S.media.map((x) => x.path));
      let name = base + ".srt";
      for (let n = 2; used.has(name); n++) name = `${base}-${n}.srt`;
      // (a file that cannot be written is said, and the track stays as it was; §272)
      try { await api("/api/subtitles?" + new URLSearchParams({ path: name }), { method: "PUT", body: { cues } }); }
      catch (e) { alert(errText(e)); return; }
      await refreshMedia();
      // (written as the title shows them: the offset is in the times now)
      commit((p) => { const st = p.titles.find((x) => x.id === ti.id).subtitles[S.subTrack]; st.file = name; delete st.offset; });
    };
  }
  $("#sub-track", box).onchange = (e) => { S.subTrack = Number(e.target.value); renderSubEditor(ti, playhead, seek); };
  bindNew();
  function bindNew() {
    $("#sub-new", box).onclick = async () => {
      const used = new Set(S.media.map((x) => x.path));
      let n = 1, name;
      do { name = `media/${ti.id}-${n++}.srt`; } while (used.has(name));
      try { await api("/api/subtitles?" + new URLSearchParams({ path: name }), { method: "PUT", body: { cues: [] } }); }
      catch (e) { alert(errText(e)); return; }
      await refreshMedia();
      commit((p) => { const x = p.titles.find((y) => y.id === ti.id); (x.subtitles = x.subtitles || []).push({ file: name }); });
      S.subTrack = (ti.subtitles || []).length;
    };
  }
}

// ---------------------------------------------------------------- slideshows
function addSlideshow() {
  const images = mediaOf("image");
  if (!images.length) { openModal(`<h2>${t("add_slideshow")}</h2><p>${esc(t("slideshow_need_images"))}</p>`); return; }
  // (one picture: nothing to choose or order; §256)
  if (images.length === 1) { newSlideshow(images); return; }
  slideshowPickBox(images);
}
// ---------------------------------------------------------------- encode presets
// A title's encode settings kept under a name in the user's library, for any
// title of any project, exported and imported as a file (DECISIONS §255;
// encodepresets.py holds the keys and checks them).
const EP_KEYS = ["video_bitrate", "scan", "fit", "tone_map"];
const EP_AUDIO_KEYS = ["codec", "bitrate", "channels", "passthrough", "lpcm_bits", "dither", "loudness"];
// a preset given to a title: its settings replace the title's, the rest stays;
// what cannot apply to the title is left out (a picture copied as it is has no
// bitrate or scan, a slideshow its own fit), and copied sound is not levelled (§206)
function applyEncodePreset(x, st) {
  for (const k of EP_KEYS) delete x[k];
  for (const k of EP_KEYS) if (st[k] !== undefined) x[k] = st[k];
  if (x.transcode === false) { delete x.video_bitrate; delete x.scan; }
  if (x.slideshow || x.transcode === false) delete x.fit;
  const a = { ...(x.audio || {}) };
  for (const k of EP_AUDIO_KEYS) delete a[k];
  Object.assign(a, st.audio || {});
  if (a.codec === "dts" || a.passthrough) { delete a.delay_ms; delete a.gain_db; delete a.loudness; }
  if (Object.keys(a).length) x.audio = a; else delete x.audio;
}
function encodePresetSummary(st) {
  const a = st.audio || {}, parts = [];
  if (st.video_bitrate) parts.push(`${t("video_bitrate")} ${String(st.video_bitrate).replace(/M$/, " Mbit/s")}`);
  if (st.scan) parts.push(`${t("scan")} ${st.scan}`);
  if (st.fit) parts.push(t(st.fit === "fill" ? "fit_fill" : "fit_fit"));
  if (Object.keys(a).length) parts.push([{ ac3: "AC-3", lpcm: "LPCM", dts: "DTS" }[a.codec || "ac3"], a.bitrate, a.channels === 6 ? t("surround") : a.channels === 2 ? t("stereo") : "",
    a.lpcm_bits ? `${a.lpcm_bits} bit` : "", a.loudness != null ? `${a.loudness} LUFS` : "", a.passthrough ? t("passthrough") : ""].filter(Boolean).join(" "));
  return parts.join(" · ") || t("ep_defaults");
}
async function encodePresetsBox(titleId) {
  const late = dialogLate();
  let presets = [];
  try { presets = (await api("/api/encode_presets")).presets; } catch (e) { alert(errText(e)); return; }
  if (late()) return;
  const ti = (P().titles || []).find((x) => x.id === titleId);
  if (!ti) return;
  const draw = (note = "") => {
    openModal(`<h2>${t("ep_title")}</h2><p class="hint">${esc(t("ep_hint"))}</p>
      <div class="ep-list" id="ep-list">${presets.length ? presets.map((pr, i) => `<div class="ep-row" data-ep="${i}">
        <span class="ep-name"><b>${esc(pr.name)}</b><br><span class="hint">${esc(encodePresetSummary(pr.settings))}</span></span>
        <button class="small" data-ep-apply>${t("ep_apply")}</button><button class="small" data-ep-all>${t("ep_apply_all")}</button>
        <button class="small" data-ep-export>${t("ep_export")}</button><button class="small danger" data-ep-del title="${esc(t("ep_delete"))}">✕</button></div>`).join("")
        : `<p class="hint" id="ep-none">${esc(t("ep_none"))}</p>`}</div>
      ${note ? `<p class="hint" id="ep-note">${esc(note)}</p>` : ""}
      <label class="field"><span>${t("ep_save_as")}</span><span class="row" data-nobind><input id="ep-name" value="${esc(t("ep_default_name"))}"><button class="small shrink" id="ep-save">${t("ep_save")}</button></span></label>
      <div class="dlg-buttons"><button id="ep-import">${t("ep_import")}</button><input type="file" id="ep-file" accept=".json,application/json" hidden><span class="spacer"></span><button class="primary" id="ep-close">${t("ep_close")}</button></div>`);
    const m = $("#modal");
    m.querySelectorAll("[data-ep]").forEach((row) => {
      const pr = presets[Number(row.dataset.ep)];
      row.querySelector("[data-ep-apply]").onclick = () => {
        commit((p) => { const x = p.titles.find((y) => y.id === titleId); if (x) applyEncodePreset(x, pr.settings); });
        closeModal();
      };
      row.querySelector("[data-ep-all]").onclick = () => {
        let n = 0;
        commit((p) => { for (const x of p.titles || []) { applyEncodePreset(x, pr.settings); n++; } });
        draw(t("ep_applied", { n }));
      };
      row.querySelector("[data-ep-export]").onclick = () => exportFile({ kind: "encode_preset", preset: pr.id });
      row.querySelector("[data-ep-del]").onclick = async () => {
        if (!confirm(t("ep_delete_ask", { name: pr.name }))) return;
        try { presets = (await api("/api/delete_encode_preset", { method: "POST", body: { preset: pr.id } })).presets; draw(); } catch (e) { alert(errText(e)); }
      };
    });
    $("#ep-save").onclick = async () => {
      const name = $("#ep-name").value.trim();
      if (!name) return;
      const now = (P().titles || []).find((x) => x.id === titleId);
      try { presets = (await api("/api/save_encode_preset", { method: "POST", body: { name, title: now } })).presets; draw(); } catch (e) { alert(errText(e)); }
    };
    $("#ep-import").onclick = () => $("#ep-file").click();
    $("#ep-file").onchange = async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      try { presets = (await api("/api/import_encode_preset", { method: "POST", body: { text: await f.text() } })).presets; draw(); } catch (err) { alert(errText(err)); }
    };
    $("#ep-close").onclick = closeModal;
  };
  draw();
}
// the pictures of a new slideshow, chosen and put in order: each click adds a
// picture at the end, a second click leaves it out (DECISIONS §256). All of
// them, in Media's order, are chosen to begin with, so OK alone makes what
// + Slideshow made before.
function slideshowPickBox(images) {
  let order = [...images];
  const base = (x) => x.replace(/^media\//, "");
  openModal(`<h2>${t("ss_pick_title")}</h2><p class="hint">${esc(t("ss_pick_hint"))}</p>
    <div class="row" data-nobind><button class="small" id="ss-pick-all">${t("ss_pick_all")}</button><button class="small" id="ss-pick-none">${t("ss_pick_none")}</button></div>
    <div class="lib-grid ss-pick-grid" id="ss-pick-grid">${images.map((x, i) => `<button class="lib-item ss-pick" data-pick="${i}" aria-pressed="true" title="${esc(base(x))}">
      <img src="${imgUrl("file", { path: x })}" alt=""><span class="ss-pick-n"></span><span class="ss-pick-name">${esc(base(x))}</span></button>`).join("")}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="ss-pick-cancel">${t("cancel")}</button><button class="primary" id="ss-pick-ok"></button></div>`);
  const update = () => {
    $("#modal").querySelectorAll("[data-pick]").forEach((b) => {
      const at = order.indexOf(images[Number(b.dataset.pick)]);
      b.setAttribute("aria-pressed", at >= 0 ? "true" : "false");
      b.querySelector(".ss-pick-n").textContent = at >= 0 ? String(at + 1) : "";
    });
    $("#ss-pick-ok").textContent = t("ss_pick_make", { n: order.length });
    $("#ss-pick-ok").disabled = !order.length;
  };
  $("#modal").querySelectorAll("[data-pick]").forEach((b) => (b.onclick = () => {
    const x = images[Number(b.dataset.pick)];
    order = order.includes(x) ? order.filter((y) => y !== x) : [...order, x];
    update();
  }));
  $("#ss-pick-all").onclick = () => { order = [...images].sort((a, b) => base(a).localeCompare(base(b), undefined, { numeric: true })); update(); };
  $("#ss-pick-none").onclick = () => { order = []; update(); };
  $("#ss-pick-cancel").onclick = closeModal;
  $("#ss-pick-ok").onclick = () => { if (!order.length) return; closeModal(); newSlideshow(order); };
  update();
}
const TRANSITION_KINDS = ["dissolve", "fadeblack", "fadewhite", "wipeleft", "wiperight", "wipeup", "wipedown", "slideleft", "slideright", "slideup", "slidedown", "circleopen", "circleclose", "radial", "pixelize"];
const transitionOptions = () => [["crossfade", t("crossfade")], ...TRANSITION_KINDS.map((k) => [k, t("tr_" + k)]), ["random", t("tr_random")], ["none", t("cut")]];
// a picture's own pan and zoom as the card's choice ("" : the slideshow's; §338)
function slidePz(s) {
  if (s.pan_zoom === undefined) return "";
  if (s.pan_zoom === false) return "off";
  return (typeof s.pan_zoom === "object" && ["in", "out"].includes(s.pan_zoom.direction)) ? s.pan_zoom.direction : "on";
}
function renderSlideshow(m, ti) {
  const sh = ti.slideshow, slides = sh.slides || [];
  const music = sh.audio ? (Array.isArray(sh.audio) ? sh.audio : [sh.audio]) : [];
  const manual = sh.advance === "manual";
  const total = slides.reduce((a, s) => a + (s.duration || 5), 0);
  m.innerHTML = `<div class="card">
    <div class="row"><h2 class="shrink">${esc(ti.name || ti.id)}</h2><span class="muted">${esc(t("slideshow"))} · ${slides.length} · ${total.toFixed(1)}s</span></div>
    <div class="viewer" id="ss-viewer" style="aspect-ratio:${(ti.aspect || P().disc.aspect).replace(":", " / ")}">
      <video id="player" playsinline controls hidden></video><span class="proxy-msg" id="proxy-msg" hidden></span>
      <span class="hint" id="ss-hint">${esc(t("slideshow_preview_hint"))}</span></div>
    <div class="transport"><button id="ss-play" class="primary">▶ ${t("render_play")}</button></div>
    <div class="slides">${slides.map((s, i) => `<div class="slide" data-slide="${i}">
        <img src="${imgUrl("file", { path: s.image })}" alt="">
        <div class="row" ${manual ? 'style="display:none"' : ""}><input type="number" min="0.5" step="0.5" data-f="duration" value="${s.duration || 5}" title="${esc(t("seconds"))} (${esc(t("slide_secs_hint"))})"> s${slides.length > 1 ? ` <button class="small" data-sdall title="${esc(t("slide_secs_all_hint"))}">${t("apply_all_short")}</button>` : ""} <span class="muted" data-fitted></span></div>
        <div class="row">${selectHtml("sfit", [["", t("fit_own")], ["fit", t("fit_fit")], ["fill", t("fit_fill")]], s.fit || "", `data-f="fit" title="${esc(t("fit"))}"`)}</div>
        ${manual ? "" : `<div class="row">${selectHtml("spz", [["", t("pz_own")], ["on", t("pz_on")], ["in", t("pz_in_pic")], ["out", t("pz_out_pic")], ["off", t("pz_off")]], slidePz(s), `data-f="pan_zoom" title="${esc(t("pan_zoom"))}"`)}</div>`}
        ${i + 1 < slides.length && !manual ? `<div class="row">${selectHtml("str", [["", t("tr_own")], ...transitionOptions()], s.transition || "", `data-f="transition" title="${esc(t("tr_next"))}"`)}</div>` : ""}
        <div class="row"><button class="small" data-mv="-1" ${i ? "" : "disabled"}>◀</button><button class="small" data-mv="1" ${i + 1 < slides.length ? "" : "disabled"}>▶</button><button class="small danger" data-rm ${slides.length > 1 ? "" : "disabled"}>✕</button></div></div>`).join("")}
      <div class="slide add">${selectHtml("addimg", [["", t("ss_add_picture")], ...mediaOf("image").map((x) => [x, x.replace(/^media\//, "")])], "", 'id="ss-add"')}</div></div>
    <label style="display:block;margin-top:12px"><input type="checkbox" id="ss-manual" ${manual ? "checked" : ""}> ${t("advance_manual")}</label>
    ${manual ? `<label class="field" title="${esc(t("manual_seconds_hint"))}"><span>${t("manual_seconds")}</span><input type="number" id="ss-manual-s" min="0.5" step="0.5" style="width:90px" value="${sh.manual_seconds ?? ""}" placeholder="1"></label>` : ""}
    <div class="grid2" style="margin-top:12px${manual ? ";display:none" : ""}">
      <label class="field"><span>${t("ss_transition")}</span>${selectHtml("transition", transitionOptions(), sh.transition || "crossfade", 'id="ss-tr"')}</label>
      <label class="field"><span>${t("transition_duration")}</span><input type="number" id="ss-td" min="0.1" step="0.1" value="${sh.transition_duration || 1}"><div class="hint">${esc(t("ss_td_hint"))}</div></label>
      <div class="field"><span>${t("music")}</span><div>${music.map((x, i) => `<div class="row ss-music"><span class="mono">${esc(x.replace(/^media\//, ""))}</span><span class="spacer"></span><button class="small danger" data-rmmusic="${i}">✕</button></div>`).join("")}
        ${selectHtml("addmusic", [["", t("add_music")], ...mediaOf("audio").map((x) => [x, x.replace(/^media\//, "")])], "", 'id="ss-audio"')}
        <label><input type="checkbox" id="ss-fitaudio" ${sh.fit_to_audio ? "checked" : ""} ${music.length ? "" : "disabled"}> ${t("fit_to_music")}</label>
        <label class="row" title="${esc(t("audio_fade_hint"))}">${t("audio_fade")} <input type="number" id="ss-afade" min="0" step="0.5" style="width:70px" value="${sh.audio_fade ?? ""}" placeholder="2" ${music.length ? "" : "disabled"}> s</label></div></div>
      <label class="field"><span></span><span><label><input type="checkbox" id="ss-pz" ${sh.pan_zoom ? "checked" : ""}> ${t("pan_zoom")}</label>
        ${sh.pan_zoom ? `<span class="row">${t("pz_amount")} <input type="number" id="ss-pza" min="0.1" max="900" step="1" style="width:60px" title="${esc(t("pz_amount_hint"))}" value="${typeof sh.pan_zoom === "object" && sh.pan_zoom.amount != null ? Math.round(sh.pan_zoom.amount * 1000) / 10 : ""}" placeholder="10"> % ${selectHtml("pzd", [["alternate", t("pz_alternate")], ["in", t("pz_in")], ["out", t("pz_out")]], (typeof sh.pan_zoom === "object" && sh.pan_zoom.direction) || "alternate", 'id="ss-pzd"')}</span>` : ""}</span></label>
      <label class="field"><span>${t("fit")}</span>${selectHtml("fit", [["fit", t("fit_fit")], ["fill", t("fit_fill")]], sh.fit || "fit", 'id="ss-fit"')}</label>
    </div>
    <div class="hint">${esc(t("slideshow_chapters"))}</div></div>`;
  const edit = (fn) => commit((p) => { fn(p.titles.find((x) => x.id === ti.id).slideshow); });
  m.querySelectorAll("[data-slide]").forEach((card) => {
    const i = Number(card.dataset.slide);
    // (0.5 s or more, as the schema; 5, the default, leaves no key; §274, §317)
    card.querySelector("[data-f=duration]").onchange = (e) => edit((x) => { const v = Number(e.target.value.normalize("NFKC")); if (e.target.value.trim() !== "" && Number.isFinite(v) && Math.max(0.5, v) !== 5) x.slides[i].duration = Math.max(0.5, v); else delete x.slides[i].duration; });
    card.querySelector("[data-f=fit]").onchange = (e) => edit((x) => { if (e.target.value) x.slides[i].fit = e.target.value; else delete x.slides[i].fit; });
    // these seconds for every picture, in one step (#237, §338)
    const sdall = card.querySelector("[data-sdall]");
    if (sdall) sdall.onclick = () => edit((x) => { const d = x.slides[i].duration; for (const sl of x.slides) { if (d != null) sl.duration = d; else delete sl.duration; } });
    // this picture's own pan and zoom, or the slideshow's (#247, §338)
    const pz = card.querySelector("[data-f=pan_zoom]");
    if (pz) pz.onchange = (e) => edit((x) => {
      const v = e.target.value, sl = x.slides[i];
      if (!v) delete sl.pan_zoom;
      else sl.pan_zoom = v === "off" ? false : v === "on" ? true : { direction: v };
    });
    const tr = card.querySelector("[data-f=transition]");
    if (tr) tr.onchange = (e) => edit((x) => { if (e.target.value) x.slides[i].transition = e.target.value; else delete x.slides[i].transition; });
    card.querySelectorAll("[data-mv]").forEach((b) => (b.onclick = () => edit((x) => { const j = i + Number(b.dataset.mv); [x.slides[i], x.slides[j]] = [x.slides[j], x.slides[i]]; })));
    card.querySelector("[data-rm]").onclick = () => edit((x) => { x.slides.splice(i, 1); });
  });
  dragReorder([...m.querySelectorAll("[data-slide]")].map((el) => ({ el, at: Number(el.dataset.slide) })),
    (a, b) => edit((x) => spliceMove(x.slides, a, b)));
  $("#ss-add").onchange = (e) => { if (e.target.value) edit((x) => { x.slides.push({ image: e.target.value }); }); };
  $("#ss-tr").onchange = (e) => edit((x) => { if (e.target.value === "crossfade") delete x.transition; else x.transition = e.target.value; });
  // (0.1 s or more, shorter than every picture (the check says when not);
  // 1, the default, leaves no key; §274, §317)
  $("#ss-td").onchange = (e) => edit((x) => { const v = Number(e.target.value.normalize("NFKC")); if (e.target.value.trim() !== "" && Number.isFinite(v) && Math.max(0.1, v) !== 1) x.transition_duration = Math.max(0.1, v); else delete x.transition_duration; });
  // one file stays a string; several are a list, played one after another
  const setMusic = (x, list) => {
    // (the fade goes with the last music: its field is greyed then; §275)
    if (!list.length) { delete x.audio; delete x.fit_to_audio; delete x.audio_fade; } else x.audio = list.length === 1 ? list[0] : list;
  };
  $("#ss-audio").onchange = (e) => { if (e.target.value) edit((x) => setMusic(x, [...music, e.target.value])); };
  m.querySelectorAll("[data-rmmusic]").forEach((b) => (b.onclick = () => edit((x) => setMusic(x, music.filter((_, i) => i !== Number(b.dataset.rmmusic))))));
  // by hand: a still per picture, so no timing, transitions or music
  $("#ss-manual").onchange = (e) => {
    // (what ticking it takes away is named first, a slide's own pan & zoom
    // too; Undo brings it back; §330, §384)
    if (e.target.checked) {
      const gone = [sh.audio ? t("music") : "", sh.transition || slides.some((s) => s.transition) ? t("fx_transitions") : "",
        slides.some((s) => s.duration != null) ? t("fx_seconds") : "", sh.pan_zoom || slides.some((s) => s.pan_zoom != null) ? t("fx_pan_zoom") : ""].filter(Boolean);
      if (gone.length && !confirm(t("confirm_manual", { what: gone.join(t("nl_fx_sep")) }))) { e.target.checked = false; return; }
    }
    manualOn(e);
  };
  const manualOn = (e) => edit((x) => {
    if (!e.target.checked) { delete x.advance; delete x.manual_seconds; return; }
    x.advance = "manual";
    for (const k of ["transition", "transition_duration", "audio", "fit_to_audio", "pan_zoom", "audio_fade"]) delete x[k];
    for (const s of x.slides) { delete s.duration; delete s.transition; delete s.pan_zoom; }
  });
  // (how long each picture plays before it is held, 0.5 s or more; empty: 1; §165, §317)
  if ($("#ss-manual-s")) $("#ss-manual-s").onchange = (e) => edit((x) => {
    const v = Number(e.target.value.normalize("NFKC"));
    if (e.target.value.trim() === "" || !Number.isFinite(v)) delete x.manual_seconds; else x.manual_seconds = Math.max(0.5, v);
  });
  $("#ss-fitaudio").onchange = (e) => edit((x) => { if (e.target.checked) x.fit_to_audio = true; else delete x.fit_to_audio; });
  $("#ss-pz").onchange = (e) => edit((x) => { if (e.target.checked) x.pan_zoom = true; else delete x.pan_zoom; });
  // (how far and which way it zooms; both as made is true again; §160)
  const setPz = () => edit((x) => {
    const pct = Number(($("#ss-pza").value || "").normalize("NFKC")), dir = $("#ss-pzd").value, o = {};
    if ($("#ss-pza").value.trim() !== "" && Number.isFinite(pct)) o.amount = Math.min(9, Math.max(0.001, Math.round(pct * 10) / 1000));   // (0.1 to 900 %; §317)
    if (dir !== "alternate") o.direction = dir;
    x.pan_zoom = Object.keys(o).length ? o : true;
  });
  if ($("#ss-pza")) { $("#ss-pza").onchange = setPz; $("#ss-pzd").onchange = setPz; }
  $("#ss-afade").onchange = (e) => edit((x) => {
    const v = Number(e.target.value.normalize("NFKC"));
    if (e.target.value.trim() === "" || !Number.isFinite(v)) delete x.audio_fade; else x.audio_fade = Math.max(0, v);   // (a quarter of the show at most, when made; §317)
  });
  $("#ss-fit").onchange = (e) => edit((x) => { if (e.target.value === "fill") x.fit = "fill"; else delete x.fit; });
  $("#ss-play").onclick = async () => {
    const btn = $("#ss-play"), msg = $("#proxy-msg"), video = $("#player");
    // (the title left, or another shown, while it renders or waits: it stops
    // there, as a title's Play does, and touches nothing of the page; §281)
    const here = () => S.sel.view === "title" && S.sel.id === ti.id && document.body.contains(video);
    btn.disabled = true; msg.hidden = false; msg.textContent = btn.title = t("rendering");
    try {
      await save();
      // rendered as a job: its progress and Cancel in the status bar (§281);
      // while another job runs, here as before
      if (!busyKind()) {
        const job = await api("/api/slideshows", { method: "POST", body: { titles: [ti.id] } });
        const end = await followTranscode(job.job, "slideshows");
        if (!here()) return;
        if (!end.ok) { msg.textContent = end.error || t("build_cancelled"); return; }
      }
      const r = await api("/api/slideshow", { method: "POST", body: { title: ti.id, project: S.project } });
      if (!here()) return;
      // fitted to the music: the seconds each picture got
      if (sh.fit_to_audio) (r.durations || []).forEach((d, i) => {
        const el = m.querySelector(`[data-slide="${i}"] [data-fitted]`);
        if (el) el.textContent = t("fitted_to", { d: `${d.toFixed(1)} s` });
      });
      const format = video.canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"') ? "mp4" : "webm";
      for (;;) {
        const st = await api("/api/proxy?" + new URLSearchParams({ path: r.path, format }), { method: "POST" });
        if (!here()) return;
        if (st.state === "ready") break;
        if (st.state === "error") throw new Error(st.error || t("play_err"));
        msg.textContent = btn.title = t("preparing", { p: Math.round(st.fraction * 100) });
        await new Promise((res) => setTimeout(res, 500));
        if (!here()) return;
      }
      msg.hidden = true; $("#ss-hint").hidden = true;
      video.src = imgUrl("proxy", { path: r.path, format }); video.hidden = false;
      video.play().catch(() => {});
    } catch (e) { if (here()) msg.textContent = errText(e); }
    finally { btn.disabled = false; btn.removeAttribute("title"); }
  };
}

// ---------------------------------------------------------------- flowchart
// a name cut to the pixels of its box (Japanese is twice as wide as Latin)
function flowFit(text, room) {
  const w = (c) => (c.codePointAt(0) > 0x2e7f ? 12.5 : 7);
  let sum = 0, out = "";
  for (const c of text) { sum += w(c); if (sum > room - 8 && out.length < text.length - 1) return out + "…"; out += c; }
  return out;
}
async function renderFlow(m) {
  // (drawn again after an edit: the flowchart stays scrolled where it was)
  const was = $("#flow"), scroll = was ? [was.scrollLeft, was.scrollTop] : null;
  const placed = P().flowchart?.positions || {};
  m.innerHTML = `<div class="card"><h2>${t("flowchart")}</h2><div class="hint">${esc(t("flow_link_hint"))} ${esc(t("flow_move_hint", { k: IS_MAC ? "⌥" : "Alt" }))}</div>
    <div class="row" style="margin:6px 0"><button class="small shrink" id="flow-reset" ${Object.keys(placed).length ? "" : "disabled"}>${t("flow_reset")}</button>${Object.keys(menuPages()).length ? `<label class="shrink"><input type="checkbox" id="flow-pages" ${S.flowPages ? "checked" : ""}> ${esc(t("flow_pages"))}</label>` : ""}</div><div id="flow" class="flow"><span class="hint">…</span></div><div id="flow-notes"></div></div>`;
  let r;
  try { r = await api("/api/graph", { method: "POST", body: { project: S.project } }); }
  catch (e) { const f = $("#flow"); if (f) f.innerHTML = `<div class="hint">${esc(errText(e))}</div>`; return; }
  if (S.sel.view !== "flow") return;
  // a menu made in pages is one box, and links that go the same way are one
  // line with their number, unless each page is asked for (§446)
  const group = S.flowPages ? {} : menuPages(), rep = (id) => (id.startsWith("menu:") && group[id.slice(5)] ? `menu:${group[id.slice(5)]}` : id);
  const pagesIn = (n) => (n.kind === "menu" && group[n.id.slice(5)] ? menuGroup(n.id.slice(5)) : []);
  const nodes = r.graph.nodes.filter((n) => rep(n.id) === n.id);
  if (nodes.length < r.graph.nodes.length) {            // (the rows close up)
    const rows = {};
    for (const n of nodes) n.row = rows[n.col] = (rows[n.col] ?? -1) + 1;
  }
  const lines = {};
  for (const e of r.graph.edges) {
    const from = rep(e.from), to = rep(e.to);
    if (from === to && e.from !== e.to) continue;       // (a page to the next)
    const k = [from, to, e.kind, e.transition ? 1 : 0].join(" ");
    (lines[k] ||= { ...e, from, to, all: [] }).all.push(e);
  }
  const edges = Object.values(lines);
  // each item is a card: its picture, its name under it; a menu also lists
  // its buttons under an orange band. First play is the disc itself.
  const W = 132, H = 74, CW = 200, RH = 150, PAD = 24;
  const pos = {};
  // items nothing leads to go in their own row at the bottom, as unused
  const unused = new Set((r.unused || []).filter((id) => { const l = r.graph.nodes.filter((n) => rep(n.id) === rep(id)); return l.every((n) => r.unused.includes(n.id)); }).map(rep));
  const used = nodes.filter((n) => !unused.has(n.id));
  used.forEach((n) => (pos[n.id] = { x: PAD + n.col * CW, y: PAD + n.row * RH }));
  const usedRows = used.length ? Math.max(...used.map((n) => n.row)) + 1 : 0;
  const spareY = PAD + usedRows * RH + (unused.size ? 40 : 0);
  nodes.filter((n) => unused.has(n.id)).forEach((n, k) => (pos[n.id] = { x: PAD + k * CW, y: spareY }));
  // a box moved by hand stays where it was put (flowchart.positions; §350)
  nodes.forEach((n) => { const at = placed[n.id]; if (Array.isArray(at)) pos[n.id] = { x: at[0], y: at[1] }; });
  const far = (k) => Math.max(...nodes.filter((n) => Array.isArray(placed[n.id])).map((n) => pos[n.id][k]));
  const width = Math.max(PAD * 2 + Math.max(...used.map((n) => n.col + 1), unused.size, 1) * CW, far("x") + CW + PAD);
  const height = Math.max((unused.size ? spareY + RH : PAD + usedRows * RH) + PAD, far("y") + RH + PAD);
  const level = {};
  r.notes.forEach((x) => { const at = rep(x.path); if (x.level === "warning" || !level[at]) level[at] = x.level; });
  const label = (n) => ({ first_play: t("fp"), title_key: t("title_key_node"), stop: t("stop_node"), playall: t("play_all"), last_menu: t("last_menu") }[n.kind]
    || (pagesIn(n).length > 1 ? groupName(n.id.slice(5)) : n.kind === "menu" && n.generated ? menuName(n.id.slice(5)) : n.label));
  // an arrow's tooltip in words, names not ids (§199)
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const nodeText = (id) => (byId[id] ? label(byId[id]) : id);
  const edgeText = (e) => (e.label || "").split(" · ").map((x) => {
    let m;
    if (e.kind === "menu_key" && x === "Menu key") return t("menu_key_edge");
    if (e.kind === "playall" && x === "play all") return t("play_all");
    if (x === "resume") return t("resume");
    if ((m = /^ch (\d+)(?:-(\d+))?$/.exec(x))) return m[2] ? t("edge_chapters", { a: m[1], b: m[2] }) : t("edge_chapter", { n: m[1] });
    if ((m = /^after (\d+) plays?$/.exec(x))) return t("edge_after", { n: m[1] });
    if ((m = /^override \(([^/]+)\/(.+)\)$/.exec(x))) return t("edge_override", { m: menuName(m[1]), b: m[2] });
    if ((m = /^script (.+)$/.exec(x))) return t("simlog_script", { s: m[1] });
    if (e.kind === "button" && e.from.startsWith("menu:")) {
      const b = (P().menus || []).find((y) => "menu:" + y.id === e.from)?.buttons?.find((y) => y.id === x);
      if (b) return b.label || b.id;
    }
    return x;
  }).join(" · ");
  const sub = (n) => n.kind === "menu" ? `${t("menu")} · ${n.buttons}` : n.kind === "title" ? `${t("title")} ${n.number} · ${n.chapters} ch${n.angles > 1 ? " · " + t("n_angles", { n: n.angles }) : ""}` : n.kind === "playlist" ? `${t("playlist")} · ${n.items}` : "";
  const thumb = (n) => {
    const [kind, ...rest] = n.id.split(":"), id = rest.join(":");
    if (kind === "menu") {
      const mm = (P().menus || []).find((x) => x.id === id);
      if (mm?.background) return imgUrl("file", { path: mm.background });
      if (mm?.background_video) return imgUrl("frame", { path: mm.background_video, t: 0, w: 160 });
      // a generated chapter menu: its title's picture
      const g = !mm && generatedMenus().find((x) => x.id === id), gt = g && (P().titles || []).find((x) => x.id === g.title);
      if (gt?.source && !gt.slideshow) return imgUrl("frame", { path: gt.source, t: 1, w: 160 });
    }
    if (kind === "title") {
      const ti = (P().titles || []).find((x) => x.id === id);
      if (ti?.source && !ti.slideshow) return imgUrl("frame", { path: ti.source, t: 1, w: 160 });
    }
    return "";
  };
  const buttonsOf = (n) => n.kind !== "menu" ? [] : ((P().menus || []).find((x) => "menu:" + x.id === n.id)?.buttons || []).map((b, i) => ({ b, i })).filter((x) => !x.b.hidden).map((x) => ({ label: x.b.label || x.b.id, i: x.i }));
  const card = (n) => {
    if (n.kind === "first_play") {
      return `<circle cx="${W / 2}" cy="${H / 2 - 2}" r="30" class="disc-ico"/><circle cx="${W / 2}" cy="${H / 2 - 2}" r="8" class="disc-hole"/>
        <rect class="lbl" y="${H}" width="${W}" height="18" rx="2"/><text x="6" y="${H + 13}" class="nl">${esc((P().disc.label || label(n)).slice(0, 20))}</text>`;
    }
    const src = thumb(n), bs = buttonsOf(n);
    const pic = src ? `<image href="${esc(src)}" x="3" y="3" width="${W - 6}" height="${H - 6}" preserveAspectRatio="xMidYMid slice"/>`
      : `<text x="${W / 2}" y="${H / 2 + 6}" text-anchor="middle" class="ph">${esc({ title_key: "TITLE", playall: "▶▶", stop: "■", playlist: "≡" }[n.kind] || "")}</text>`;
    const np = pagesIn(n).length;
    return `${np > 1 ? `<rect class="page-behind" x="8" y="-8" width="${W}" height="${H}" rx="2"/><rect class="page-behind" x="4" y="-4" width="${W}" height="${H}" rx="2"/>` : ""}<rect width="${W}" height="${H}" rx="2"/>${pic}${np > 1 ? `<rect class="page-n" x="${W - 58}" y="4" width="54" height="16" rx="8"/><text x="${W - 31}" y="16" text-anchor="middle" class="nb">${esc(t("flow_n_pages", { n: np }))}</text>` : ""}
      <rect class="lbl" y="${H}" width="${W}" height="18" rx="2"/><text x="6" y="${H + 13}" class="nl">${esc(flowFit(label(n), W - 12))}<title>${esc(label(n))}</title></text>
      ${n.kind === "title" || n.kind === "playlist" ? `<text x="6" y="${H + 30}" class="ns">${esc(sub(n))}</text>` : ""}
      ${bs.length ? `<rect class="band" y="${H + 18}" width="${W}" height="4"/>${bs.slice(0, 4).map((b, k) => `<g class="bro" data-btn="${b.i}"><rect class="brow" y="${H + 22 + k * 15}" width="${W}" height="15"/><text x="8" y="${H + 33 + k * 15}" class="nb">${esc(String(b.label).slice(0, 20))}</text></g>`).join("")}${bs.length > 4 ? `<text x="8" y="${H + 33 + 4 * 15}" class="nb">…</text>` : ""}` : ""}`;
  };
  const path = (e, k) => {
    const a = pos[e.from], b = pos[e.to];
    if (!a || !b) return "";
    let x1 = a.x + W, y1 = a.y + H / 2, x2 = b.x, y2 = b.y + H / 2;
    const off = (k % 5) * 3 - 6;
    if (b.x === a.x) {          // same column: bulge out to the right
      x1 = a.x + W; x2 = b.x + W;
      const out = x1 + 22 + (k % 4) * 7;
      return `M${x1},${y1 + off} C${out},${y1 + off} ${out},${y2 + off} ${x2 + 2},${y2 + off}`;
    }
    if (b.x < a.x) {            // backwards: loop below
      x1 = a.x + W / 2 + off; y1 = a.y + H; x2 = b.x + W / 2 + off; y2 = b.y + H;
      const dip = Math.max(y1, y2) + 24 + (k % 4) * 6;
      return `M${x1},${y1} C${x1},${dip} ${x2},${dip} ${x2},${y2}`;
    }
    const mx = (x1 + x2) / 2;
    return `M${x1},${y1 + off} C${mx},${y1 + off} ${mx},${y2 + off} ${x2},${y2 + off}`;
  };
  const svg = `<svg class="flow-svg" width="${width}" height="${height + 40}" viewBox="0 0 ${width} ${height + 40}">
    <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="arrowhead"/></marker></defs>
    ${edges.map((e, k) => `<path class="edge ${e.kind}${e.transition ? " via-transition" : ""}" d="${path(e, k)}" data-from="${esc(e.from)}" data-to="${esc(e.to)}" data-links="${e.all.length}" marker-end="url(#arr)"><title>${esc(nodeText(e.from))} → ${esc(nodeText(e.to))}${e.all.length > 1 ? " (" + esc(t("flow_n_links", { n: e.all.length }) + ": " + [...new Set(e.all.slice(0, 12).map(edgeText))].filter(Boolean).join(", ") + (e.all.length > 12 ? "…" : "")) + ")" : e.label ? " (" + esc(edgeText(e)) + ")" : ""}${e.transition ? ` · ${esc(t("transition"))}: ${esc(e.transition)}` : ""}</title></path>`).join("")}
    ${unused.size ? `<line class="unused-line" x1="${PAD}" x2="${width - PAD}" y1="${spareY - 26}" y2="${spareY - 26}"/><text class="unused-label" x="${PAD}" y="${spareY - 8}">${esc(t("unused"))}</text>` : ""}
    ${nodes.map((n) => `<g class="node ${n.kind} ${level[n.id] || ""} ${unused.has(n.id) ? "unused" : ""}" data-node="${esc(n.id)}" transform="translate(${pos[n.id].x},${pos[n.id].y})">
      ${card(n)}</g>`).join("")}
  </svg>`;
  $("#flow").innerHTML = svg;
  // the lines of the box under the pointer stand out
  m.querySelectorAll("#flow g.node[data-node]").forEach((g) => {
    const light = (on) => { $("#flow")?.classList.toggle("lit", on); m.querySelectorAll("#flow path.edge").forEach((x) => x.classList.toggle("on", on && (x.dataset.from === g.dataset.node || x.dataset.to === g.dataset.node))); };
    g.onpointerenter = () => light(true); g.onpointerleave = () => light(false);
  });
  if (scroll) [$("#flow").scrollLeft, $("#flow").scrollTop] = scroll;
  const edgeEls = [...m.querySelectorAll("#flow path.edge")];
  $("#flow-notes").innerHTML = r.notes.length ? `<ul class="issues">${r.notes.filter((x) => rep(x.path) === x.path || !r.notes.some((y) => y.code === x.code && y.path === rep(x.path))).map((x) => `<li class="${x.level}"><span class="path" data-node="${esc(x.path)}" title="${esc(x.path)}">${esc(pathText(x.path))}</span> ${esc(errText(x))}</li>`).join("")}</ul>` : `<div class="hint ok">✓ ${esc(t("nav_ok"))}</div>`;
  const open = (node) => {
    const [kind, ...rest] = node.split(":"), id = rest.join(":");
    if (kind === "menu" || kind === "title" || kind === "playlist") select(kind, id);
    else if (kind === "fp" || kind === "title_key") select("disc");
  };
  m.querySelectorAll("#flow-notes [data-node]").forEach((g) => (g.onclick = () => open(g.dataset.node)));
  // Alt-drag (⌥ on a Mac) moves a box: plain drag already links (below), the way the
  // pick whip works everywhere else, so moving takes the key (§350). Kept in the
  // project on release, one step of Undo; an Alt-click without moving opens it.
  const moveNode = (ev, g) => {
    const id = g.dataset.node, p0 = { ...pos[id] }, x0 = ev.clientX, y0 = ev.clientY;
    let moved = false;
    const stop = () => { window.removeEventListener("pointermove", mv); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", cancel); g.classList.remove("moving"); };
    const place = (x, y) => {
      pos[id] = { x, y };
      g.setAttribute("transform", `translate(${x},${y})`);
      edges.forEach((e, k) => { if ((e.from === id || e.to === id) && edgeEls[k]) edgeEls[k].setAttribute("d", path(e, k)); });
    };
    const mv = (e) => {
      const dx = e.clientX - x0, dy = e.clientY - y0;
      if (!moved && Math.hypot(dx, dy) < 4) return;
      moved = true; g.classList.add("moving");
      place(Math.max(0, Math.round(p0.x + dx)), Math.max(0, Math.round(p0.y + dy)));
    };
    const up = () => {
      stop();
      if (!moved) return open(id);
      const at = [pos[id].x, pos[id].y];
      commit((p) => {
        const ps = ((p.flowchart ||= {}).positions ||= {});
        ps[id] = at;
        // (an item deleted since leaves no place behind)
        for (const k of Object.keys(ps)) if (/^(menu|title|playlist):/.test(k) && !byId[k]) delete ps[k];
      });
    };
    const cancel = () => { stop(); if (moved) place(p0.x, p0.y); };
    window.addEventListener("pointermove", mv); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", cancel);
  };
  if ($("#flow-pages")) $("#flow-pages").onchange = (e) => { S.flowPages = e.target.checked; renderFlow(m); };
  const reset = $("#flow-reset");
  if (reset) reset.onclick = () => commit((p) => { delete p.flowchart; });
  // click opens an item; dragging from it to another item links them (from one of a
  // menu's buttons listed under it: that button)
  m.querySelectorAll("#flow g.node[data-node]").forEach((g) => {
    g.onpointerdown = (ev) => {
      if (secondaryClick(ev)) return;
      ev.preventDefault();                        // (no text selection while dragging)
      if (ev.altKey) return moveNode(ev, g);
      const x0 = ev.clientX, y0 = ev.clientY, src = g.dataset.node, row = ev.target.closest("[data-btn]");
      const move = (e) => {
        if (Math.hypot(e.clientX - x0, e.clientY - y0) < 6) return;
        window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
        startWhip(e, (action) => flowLink(src, action, e, row ? Number(row.dataset.btn) : null), row || g);
      };
      const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); open(src); };
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
    };
  });
  // a title, menu or playlist dragged in from the Project panel, as in the classic apps: onto
  // the disc it plays first, onto a title or playlist it follows it, onto one of a menu's
  // buttons that button plays it, onto a menu a new button does; onto empty space nothing
  const flow = $("#flow"), isLink = (e) => [...(e.dataTransfer?.types || [])].includes(LINK_TYPE);
  const clear = () => flow.querySelectorAll(".drop-target").forEach((x) => x.classList.remove("drop-target"));
  flow.ondragover = (e) => {
    if (!isLink(e)) return;
    clear();
    const at = e.target.closest?.("[data-btn]") || e.target.closest?.("g.node[data-node]");
    if (!at) return;
    e.preventDefault(); e.dataTransfer.dropEffect = "link";
    at.classList.add("drop-target");
  };
  flow.ondragleave = (e) => { if (!flow.contains(e.relatedTarget)) clear(); };
  flow.ondrop = (e) => {
    if (!isLink(e)) return;
    e.preventDefault(); clear();
    const node = e.target.closest?.("g.node[data-node]"), row = e.target.closest?.("[data-btn]");
    if (node) flowDrop(node.dataset.node, row ? Number(row.dataset.btn) : null, e.dataTransfer.getData(LINK_TYPE));
  };
}
function flowDrop(target, btn, action) {
  const [kind, ...rest] = target.split(":"), id = rest.join(":");
  if (target === action) return;
  if (kind !== "menu") return flowLink(target, action);
  const menu = (P().menus || []).find((x) => x.id === id);
  if (!menu || action === target) return;
  if (btn != null) return flowLink(target, action, null, btn);
  commit((p) => {                                 // a new button under the last one
    const mm = p.menus.find((x) => x.id === id), last = mm.buttons[mm.buttons.length - 1];
    const bid = uniqueId(action.split(":")[1].replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 30) + "_btn", mm.buttons.map((b) => b.id));
    mm.buttons.push({ id: bid, label: linkLabel(action), x: last?.x ?? 120, y: Math.min(discH() - 40, (last?.y ?? 160) + 60), action, ...(last?.page != null ? { page: last.page } : {}) });
  });
}

// a link made in the flowchart: from first play, the Title key, a title's or
// playlist's end, or a menu button (asked) to the dropped item
function flowLink(src, action, ev, btn = null) {
  const [kind, ...rest] = src.split(":"), id = rest.join(":");
  if (src === action) return;
  if (kind === "fp") return commit((p) => { p.disc.first_play = action; });
  if (kind === "title_key") return commit((p) => { p.disc.title_key = action; });
  if (kind === "title") return commit((p) => { p.titles.find((x) => x.id === id).end_action = action; });
  if (kind === "playlist") return commit((p) => { p.playlists.find((x) => x.id === id).end_action = action; });
  if (kind === "menu") {
    const menu = (P().menus || []).find((x) => x.id === id);
    if (!menu || action === `menu:${id}`) return;
    if (btn != null) return commit((p) => { p.menus.find((x) => x.id === id).buttons[btn].action = action; });
    openPopup(ev.clientX, ev.clientY, [{ label: t("pick_button"), disabled: true, run: () => {} }, "-",
      ...menu.buttons.map((b, i) => ({ label: `${i + 1}. ${b.label || b.id} → ${linkLabel(action)}`, run: () => commit((p) => { p.menus.find((x) => x.id === id).buttons[i].action = action; }) }))]);
  }
}

// ---------------------------------------------------------------- disc simulator
const SIM_KEYS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", Enter: "enter", m: "menu", t: "title", n: "next", p: "prev", a: "angle" };
// keys go one after another: each is sent with the state the one before
// it left (a key pressed while the last is still on its way waits).
// ⟲ Restart (simRestart) drops the keys still waiting and the answer on its
// way, so it is not behind them (§289)
function simCall(key, from = null) {
  const gen = S.simGen || 0;
  // (`from`: a key the disc presses by itself, a chapter or a menu played out:
  // dropped when the person's own key came first; §458)
  if (!from) simHold();
  S.simQueue = (S.simQueue || Promise.resolve()).then(() => (gen === (S.simGen || 0) && (!from || S.sim === from) ? simSend(key, gen) : undefined));
  return S.simQueue;
}
// The player stands where the video is: a key is pressed there, not at the
// chapter's start
function simHold() {
  clearTimeout(S.simIdle);
  const v = $("#sim-screen video"), st = S.sim?.state;
  if (!v || st?.domain !== "title" || v.dataset.over) return;
  st.time = Math.round(v.currentTime * 1000) / 1000;
  v.dataset.over = "1"; v.pause();
}
function simRestart() {
  const gen = S.simGen = (S.simGen || 0) + 1;
  clearTimeout(S.simIdle);
  S.sim = null; S.simMenus = {};
  S.simQueue = simSend(undefined, gen);
  return S.simQueue;
}
async function simSend(key, gen) {
  const body = { project: S.project };
  // (a key that takes a moment says so, as inserting the disc does: §289)
  let slow = 0;
  if (!(key && S.sim)) simBusy(t("sim_inserting"));
  else slow = setTimeout(() => simBusy(t("sim_pressing")), 200);
  if (key && S.sim) { body.state = S.sim.state; body.key = key; }
  else if (S.simFrom) { body.from_menu = S.simFrom; S.simFrom = null; }
  let r, err = null;
  try { r = await api("/api/sim", { method: "POST", body }); }
  catch (e) { err = errText(e); }
  clearTimeout(slow);
  if (gen !== (S.simGen || 0)) return;        // (restarted meanwhile)
  if (err === null) { S.sim = r; S.simError = null; } else S.simError = err;
  if (S.sel.view === "sim") renderSimScreen(); else simBusyEnd();
}
// The screen while the player prepares (the disc read, a menu drawn, a
// picture fetched) says what it does, with a moving mark and the seconds
// gone by, instead of a still black screen (DECISIONS §199).
function simBusy(text) {
  const scr = $("#sim-screen");
  if (!scr) return;
  clearInterval(S.simBusyTimer);
  const t0 = Date.now();
  scr.setAttribute("aria-busy", "true");
  scr.querySelector(".sim-busy")?.remove();
  scr.insertAdjacentHTML("beforeend", `<div class="sim-msg sim-busy" id="sim-busy" role="status" aria-live="polite"><span class="spinner" aria-hidden="true"></span><span id="sim-busy-text">${esc(text)}</span><span class="sim-busy-time" id="sim-busy-time"></span></div>`);
  S.simBusyTimer = setInterval(() => {
    const el = $("#sim-busy-time");
    if (!el) return clearInterval(S.simBusyTimer);
    const sec = Math.floor((Date.now() - t0) / 1000);
    if (sec >= 1) el.textContent = t("sim_busy_secs", { s: sec });
  }, 500);
}
function simBusyEnd() {
  clearInterval(S.simBusyTimer);
  const scr = $("#sim-screen");
  if (!scr) return;
  scr.removeAttribute("aria-busy");
  scr.querySelector(".sim-busy")?.remove();
}
async function renderSim(m) {
  const edited = allMenuIds().includes(S.simEdited) ? S.simEdited : null;
  m.innerHTML = `<div class="card sim">
    <div class="row">${edited ? `<button class="small shrink" id="sim-from">${esc(t("sim_from_menu", { m: menuName(edited) }))}</button>` : ""}<span class="spacer"></span><button class="small shrink" id="sim-restart">⟲ ${t("restart")}</button></div>
    <div class="sim-wrap">
      <div class="sim-screen" id="sim-screen" tabindex="0" style="aspect-ratio:${P().disc.aspect.replace(":", " / ")}"></div>
      <div class="remote" id="remote">
        <div class="pad"><span></span><button data-key="up" title="▲">▲</button><span></span>
          <button data-key="left">◀</button><button data-key="enter" class="ok">OK</button><button data-key="right">▶</button>
          <span></span><button data-key="down">▼</button><span></span></div>
        <div class="keys"><button data-key="menu">MENU</button><button data-key="title">TITLE</button></div>
        <div class="keys"><button data-key="prev" title="⏮">⏮</button><button data-key="play" title="${esc(t("sim_video"))}">▶</button><button data-key="next" title="⏭">⏭</button></div>
        <div class="keys"><button data-key="end" title="${esc(t("sim_to_end"))}">⏭⏭</button><button data-key="timeout" title="${esc(t("time_out"))}">⏱</button></div>
        <div class="keys"><button data-key="angle" id="sim-angle" title="${esc(t("sim_angle_key"))}">ANGLE</button></div>
      </div>
    </div>
    <div class="sim-status" id="sim-status"></div></div>`;
  // (▶ in a title plays its video, or pauses it)
  const press = (key) => (key === "play" && S.sim?.state?.domain === "title" && $("#sim-video") ? simVideo(S.sim) : simCall(key));
  m.querySelectorAll("[data-key]").forEach((b) => (b.onclick = () => press(b.dataset.key)));
  // (the menus drawn are drawn again: one that failed is asked for once more; §265)
  $("#sim-restart").onclick = () => { simRestart(); };
  if (edited) $("#sim-from").onclick = () => { S.simFrom = edited; simRestart(); };
  $("#sim-screen").onkeydown = async (e) => {
    // as on a player's remote: 0-9 press the button with that number (with
    // the menu's offset), Home the Title key,
    // Insert the Menu key, End plays to the end
    if (/^[0-9]$/.test(e.key) && (S.sim?.state?.domain === "menu" || S.sim?.title?.buttons?.length)) {
      // (up to two digits, as players take them: the second within a moment)
      e.preventDefault();
      clearTimeout(S.simDigitTimer);
      S.simDigits = (S.simDigits || "") + e.key;
      const go = () => { const n = S.simDigits; S.simDigits = ""; if (n) simCall("number:" + Number(n)); };
      if (S.simDigits.length >= 2) go(); else S.simDigitTimer = setTimeout(go, 700);
      return;
    }
    // (⌘ / Ctrl + ← → previous / next chapter and Space play, as in the classic apps' Project Preview)
    const chap = modKey(e) && { ArrowLeft: "prev", ArrowRight: "next" }[e.key];
    const k = chap || (e.code === "Space" ? "play" : null) || { Home: "title", Insert: "menu", End: "end" }[e.key] || SIM_KEYS[e.key] || SIM_KEYS[e.key.toLowerCase?.()];
    if (k) { e.preventDefault(); press(k); }
  };
  // (a title plays by itself, as on a player, until it is paused; §456)
  S.simPlay = true;
  const fresh = S.simFresh; S.simFresh = false;
  if (fresh || !S.sim || S.simProject !== JSON.stringify(S.project)) { S.simProject = JSON.stringify(S.project); S.sim = null; S.simMenus = {}; await simCall(); }
  else renderSimScreen();
  $("#sim-screen")?.focus();      // (the window may have closed while the player answered)
}
async function simMenu(id) {
  S.simMenus = S.simMenus || {};
  // (a menu that failed is not kept: it is asked for again the next time; §265)
  if (!S.simMenus[id]) {
    const asked = S.simMenus[id] = api("/api/sim_menu", { method: "POST", body: { project: S.project, menu: id } });
    asked.catch(() => { if (S.simMenus[id] === asked) delete S.simMenus[id]; });
  }
  return S.simMenus[id];
}
async function renderSimScreen() {
  const scr = $("#sim-screen"), st = $("#sim-status");
  if (!scr) return;
  if (S.simError) { simBusyEnd(); scr.innerHTML = `<div class="sim-msg">${esc(S.simError)}</div>`; return; }
  const sim = S.sim, s = sim.state;
  const log = `<div class="hint" id="sim-log">${esc((s.log || []).map(simLogText).join(" → "))}</div>`;
  const vars = Object.entries(s.vars || {}).map(([k, v]) => `$${k} = ${v}`).join(", ");
  const flags = [s.audio ? t("audio_n", { n: s.audio }) : "", s.subtitle ? t("sub_n", { n: s.subtitle }) : t("sub_off"),
    s.playall ? t("in_playall") : "", s.playlist ? t("in_playlist") : "", vars ? `${t("sim_vars")}: ${vars}` : ""].filter(Boolean).join(" · ");
  if (s.domain !== "title") S.simPlay = true;
  if (s.domain === "menu") {
    let mm;
    const nameOf = (id) => { const pb = (P().menus || []).find((x) => x.id === s.menu)?.buttons?.find((x) => x.id === id); return pb ? pb.label || pb.id : id; };
    const menuNow = `${t("menu")} ${esc(menuName(s.menu))}${menuName(s.menu) !== s.menu ? ` <span class="mono muted">${esc(s.menu)}</span>` : ""}`;
    st.innerHTML = `<b>${t("now")}:</b> ${menuNow} · ${esc(flags)}${log}`;
    if (!scr.dataset.menu || scr.dataset.menu !== s.menu) { scr.innerHTML = ""; scr.dataset.menu = ""; simBusy(t("sim_drawing_menu", { m: menuName(s.menu) })); }
    try { mm = await simMenu(s.menu); } catch (e) { simBusyEnd(); scr.innerHTML = `<div class="sim-msg">${esc(errText(e))}</div>`; return; }
    if (S.sim !== sim) return;
    simBusyEnd();
    const b = mm.buttons[s.button - 1];
    const [sw, sh] = mm.storage;
    scr.dataset.menu = s.menu;
    scr.innerHTML = `<img class="base" src="${mm.image}" alt="">${b ? `<img class="hl" src="${mm.overlays[b.id]}" alt="">` : ""}
      ${mm.buttons.map((x, i) => `<div class="hit" data-hit="${i + 1}" style="left:${x.rect[0] / sw * 100}%;top:${x.rect[1] / sh * 100}%;width:${(x.rect[2] - x.rect[0]) / sw * 100}%;height:${(x.rect[3] - x.rect[1]) / sh * 100}%" title="${esc(nameOf(x.id))} → ${esc(actionLabel(x.action))}"></div>`).join("")}`;
    scr.querySelectorAll("[data-hit]").forEach((h) => (h.onclick = async () => { await simCall("select:" + h.dataset.hit); simCall("enter"); }));
    const own = (P().menus || []).find((x) => x.id === s.menu);
    // (what the picture here leaves out is said, not left to be wondered at; §458)
    const quiet = own && (own.background_video || own.audio || (own.buttons || []).some((x) => x.thumbnail?.animated)) || generatedMoves(s.menu);
    st.innerHTML = `<b>${t("now")}:</b> ${menuNow} · ${esc(b ? nameOf(b.id) : "—")} · ${esc(flags)}<div class="hint" id="sim-idle"></div>${quiet ? `<div class="hint" id="sim-quiet">${esc(t("sim_quiet"))}</div>` : ""}${log}`;
    simWait(sim, own);
  } else if (s.domain === "title") {
    simBusyEnd();
    scr.dataset.menu = "";
    const ti = sim.title, k = ti.chapter, start = ti.chapters[k - 1] || 0;
    const name = (ti.names || [])[k - 1];
    // the buttons over the title shown now: the selected one lit in its colour
    const [sw, sh] = ti.size || [720, 480];
    // (a title with angles: the one playing, of how many; the Angle key steps through them, §403)
    const angleNow = ti.angles > 1 ? ` · <span class="sim-angle-now">${esc(t("angle_of", { n: ti.angle, m: ti.angles }))}</span>` : "";
    const own = (P().titles || []).find((x) => x.id === ti.id) || {}, still = soundOnly(ti.source) ? own.picture : null;
    const shown = soundOnly(ti.source) ? (still ? imgUrl("file", { path: still }) : "") : imgUrl("frame", { path: ti.frame.path, t: ti.frame.t.toFixed(3), w: 720 });
    scr.innerHTML = `${shown ? `<img class="base" src="${shown}" alt="">` : ""}
      ${simButtonsHtml(ti, sw, sh, s.button)}
      <div class="sim-osd" id="sim-osd">${esc(ti.name)} — ${esc(t("chapter_n", { n: k, m: ti.chapters.length }))}${name ? " · " + esc(name) : ""}${angleNow}</div>`;
    scr.querySelectorAll("[data-hit]").forEach((h) => (h.onclick = async () => { await simCall("select:" + h.dataset.hit); simCall("enter"); }));
    const end = ti.duration || Math.max(...ti.chapters, ...(ti.times || [0])) + 10;
    st.innerHTML = `<b>${t("now")}:</b> ${t("title")} ${esc(ti.name || ti.id)}${ti.name && ti.name !== ti.id ? ` <span class="mono muted">${esc(ti.id)}</span>` : ""} · <span id="sim-chapter">${esc(t("chapter_n", { n: k, m: ti.chapters.length }))}</span>${angleNow} · ${esc(flags)}
      ${ti.times ? `<div class="row sim-seek"><span class="shrink hint">${t("sim_time")}</span><input type="range" id="sim-seek" min="0" max="${end}" step="0.1" value="${ti.time}"><span class="shrink mono">${fmtTime(ti.time)}</span></div>` : ""}
      <div class="row sim-play"><button class="small primary shrink" id="sim-video">▶ ${esc(t("sim_video"))}</button><span class="hint" id="sim-still">${esc(t("sim_still"))}</span></div>
      ${simUnheard(own, s) ? `<div class="hint" id="sim-unheard">${esc(simUnheard(own, s))}</div>` : ""}
      ${log}`;
    $("#sim-video").onclick = () => simVideo(sim);
    if (S.simPlay) simVideo(sim, true);
    // (the picture is fetched: the screen says so until it is there)
    const pic = scr.querySelector("img.base");
    if (pic && !pic.complete && !S.simPlay) { simBusy(t("sim_loading_picture")); pic.onload = pic.onerror = () => { if (S.sim === sim) simBusyEnd(); }; }
    const seekEl = $("#sim-seek");
    if (seekEl) seekEl.onchange = () => simCall("seek:" + seekEl.value);
  } else {
    simBusyEnd();
    scr.innerHTML = `<div class="sim-msg">■ ${esc(t("stopped"))}</div>`;
    st.innerHTML = log;
  }
}

const soundOnly = (path) => mediaOf("audio").includes(path);
// (the app's own chapter menus, with a moving background or music)
const generatedMoves = (id) => {
  const g = generatedMenus().find((x) => x.id === id), cm = g && P().titles.find((x) => x.id === g.title)?.auto_chapter_menu;
  const has = (x) => typeof x === "object" && x && (x.background_video || x.audio);
  return !!g && !!(has(cm) || has(P().disc.chapter_menu));
};
// what of a title is not heard or seen here, as the disc will have it
function simUnheard(ti, s) {
  const track = (ti.audio_tracks || [])[s.audio - 1];
  const other = !soundOnly(ti.source) && track && ((track.source && track.source !== ti.source) || track.stream);
  return [other ? t("sim_no_sound") : "", s.subtitle ? t("sim_no_subs") : ""].filter(Boolean).join(" ");
}
// A menu with a number of plays goes on by itself when they are over, as on
// the disc, whatever keys are pressed in it (§458)
async function simWait(sim, menu) {
  clearTimeout(S.simIdle);
  const s = sim.state, entry = (s.log || []).some((x) => x === `menu ${s.menu}`) || S.simMenuAt?.menu !== s.menu;
  if (entry) S.simMenuAt = { menu: s.menu, at: Date.now() };
  const plays = Number(menu?.loop);
  if (!plays) return;
  const theme = P().disc.theme || {};
  let secs = menu.duration || (!menu.background_video && !menu.audio && theme.menu_duration);
  if (!secs) for (const f of [menu.background_video, menu.audio]) {
    if (!f || secs) continue;
    if (!S.probes[f]) try { await probe(f); } catch (e) { /* its length unknown: as the build does, the next */ }
    secs = S.probes[f]?.duration ? Math.max(1, isBD() ? S.probes[f].duration : Math.min(1800, S.probes[f].duration)) : 0;
  }
  secs = secs || 5;
  const until = S.simMenuAt.at + 1000 * (secs + (plays - 1) * Math.max(0, secs - (menu.loop_point || 0)));
  const tick = () => {
    const box = $("#sim-idle");
    if (S.sim !== sim || !box) return;
    const left = Math.max(0, Math.ceil((until - Date.now()) / 1000));
    box.textContent = t("sim_idle", { s: left, a: actionLabel(menu.end_action || "stop") });
    if (left <= 0) simCall("timeout", sim); else S.simIdle = setTimeout(tick, Math.min(1000, until - Date.now()));
  };
  tick();
}
// A recording's playable copy, made when there is none: its format, or null when
// `here` says it is no longer wanted (§455)
async function proxyReady(path, here, tell) {
  const format = document.createElement("video").canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"') ? "mp4" : "webm";
  for (;;) {
    const st = await api("/api/proxy?" + new URLSearchParams({ path, format }), { method: "POST" });
    if (!here()) return null;
    if (st.state === "ready") return format;
    if (st.state === "error") throw new Error(st.error || t("play_err"));
    tell(Math.round(st.fraction * 100));
    await new Promise((res) => setTimeout(res, 500));
    if (!here()) return null;
  }
}
// The title played in the preview, from where it stands (§453, §458): the small
// copy the Monitor plays too (a title made of clips: the clips joined). It
// plays on over the chapters; where the disc goes elsewhere (the title's end,
// a playlist's item) the player is asked.
async function simVideo(sim, on = false) {
  const scr = $("#sim-screen"), btn = $("#sim-video"), note = $("#sim-still"), ti = sim.title;
  if (!scr || !btn || !ti) return;
  const here = () => S.sim === sim && S.sel.view === "sim" && btn.isConnected;
  const label = (playing) => { btn.textContent = playing ? `❚❚ ${t("pause")}` : `▶ ${t("sim_video")}`; };
  const old = scr.querySelector("video");
  if (old && !on) {
    if (old.muted) { old.muted = false; note.textContent = ""; if (!old.paused) return; }
    if (old.paused) { S.simPlay = true; old.play().catch(() => {}); } else { S.simPlay = false; old.pause(); }
    return;
  }
  if (btn.disabled) return;
  S.simPlay = true; btn.disabled = true;
  try {
    const own = P().titles.find((x) => x.id === ti.id) || {}, s = sim.state, n = ti.chapters.length;
    const start = ti.time ?? (ti.chapters[ti.chapter - 1] || 0);
    let path = ti.frame.path;
    if (own.clips && !(ti.angle > 1)) {
      note.textContent = t("joining");
      path = (await clipJoin(own)).path;
      if (!here()) return;
    }
    if (soundOnly(path)) {
      // (a sound with a picture: the picture for as long as the sound lasts)
      if (!S.probes[path]) await probe(path);
      if (!here()) return;
      note.textContent = t("sim_sound_only");
      S.simIdle = setTimeout(() => { if (here()) { s.chapter = n; simCall("play", sim); } }, 1000 * Math.max(1, (S.probes[path]?.duration || 0) - start));
      return;
    }
    const format = await proxyReady(path, here, (p) => { note.textContent = t("preparing", { p }); });
    if (!format) return;
    note.textContent = "";
    const video = document.createElement("video");
    video.playsInline = true; video.src = imgUrl("proxy", { path, format });
    video.currentTime = start;
    // the disc goes on: a playlist's item, a picture held, the title's end
    const ask = () => { if (!video.dataset.over && here()) { video.dataset.over = "1"; video.pause(); simCall("play", sim); } };
    const held = own.slideshow?.advance === "manual";
    let from = start, passed = 0;
    const on = () => {
      if (video.dataset.over || !here()) return;
      const now = video.currentTime;
      while (ti.chapter < n && now >= ti.chapters[ti.chapter] - 0.02) {
        if (s.playlist && s.item_end === ti.chapter) { ask(); return; }
        if (held && passed !== ti.chapter) { passed = ti.chapter; S.simPlay = false; video.pause(); note.textContent = t("sim_held"); return; }
        from = ti.chapters[ti.chapter]; ti.chapter += 1;
        s.chapter = ti.chapter; s.time = from;
        const osd = $("#sim-osd"), name = (ti.names || [])[ti.chapter - 1];
        if (osd) osd.textContent = `${ti.name} — ${t("chapter_n", { n: ti.chapter, m: n })}${name ? " · " + oneLine(name) : ""}`;
        const line = $("#sim-chapter"); if (line) line.textContent = t("chapter_n", { n: ti.chapter, m: n });
      }
      simTitleButtons(sim, own, now);
    };
    video.ontimeupdate = on;
    video.onended = () => { on(); if (video.dataset.over || !here()) return; if (held) { S.simPlay = false; note.textContent = t("sim_held"); label(false); return; } s.chapter = n; ask(); };
    video.onplay = () => label(true); video.onpause = () => label(false);
    video.onerror = () => { if (here()) { S.simPlay = false; note.textContent = t("play_err"); video.remove(); label(false); } };
    scr.querySelector(".sim-msg")?.remove();
    const pic = scr.querySelector("img.base");
    if (pic) pic.insertAdjacentElement("afterend", video); else scr.prepend(video);
    // (started by no press, where the browser wants one for sound: without sound)
    try { await video.play(); } catch (e) {
      if (e.name !== "NotAllowedError") throw e;
      video.muted = true; note.textContent = t("sim_muted"); await video.play();
    }
  } catch (e) { if (e.name === "AbortError") return; S.simPlay = false; if (here()) note.textContent = errText(e); }
  finally { btn.disabled = false; }
}
const simButtonsHtml = (ti, sw, sh, on) => (ti.buttons || []).map((x, i) => `<div class="hit tbtn-sim" data-hit="${i + 1}" style="left:${x.rect[0] / sw * 100}%;top:${x.rect[1] / sh * 100}%;width:${(x.rect[2] - x.rect[0]) / sw * 100}%;height:${(x.rect[3] - x.rect[1]) / sh * 100}%;${i + 1 === on ? `background:${esc(ti.colors[0])}` : ""}" title="${esc(x.id)} → ${esc(actionLabel(x.action))}"></div>`).join("");
// The buttons over a title come and go as it plays
function simTitleButtons(sim, own, now) {
  const ti = sim.title;
  if (!(own.buttons || []).length) return;
  const up = own.buttons.filter((b) => (b.start != null ? parseTime(b.start) : 0) <= now && (b.end == null || now < parseTime(b.end)));
  if (String(up.map((b) => b.id)) === String((ti.buttons || []).map((b) => b.id))) return;
  sim.state.time = now;
  ti.buttons = up.map((b) => ({ id: b.id, action: b.action, rect: [b.x, b.y, b.x + b.width, b.y + b.height] }));
  drawSimButtons(sim);
}
function drawSimButtons(sim) {
  const scr = $("#sim-screen"), ti = sim.title, [sw, sh] = ti.size || [720, 480], n = (ti.buttons || []).length;
  scr.querySelectorAll(".tbtn-sim").forEach((x) => x.remove());
  scr.insertAdjacentHTML("beforeend", simButtonsHtml(ti, sw, sh, Math.min(sim.state.button, n)));
  scr.querySelectorAll(".tbtn-sim").forEach((h) => (h.onclick = async () => { await simCall("select:" + h.dataset.hit); simCall("enter"); }));
}

// User operations: the remote keys a title or a menu turns off (prohibit)
const UOPS = ["next", "prev", "fast_forward", "rewind", "pause", "stop", "search", "menu", "title", "audio", "subtitle"];
function uopsHtml(obj, kind) {
  const on = new Set(obj.prohibit || []);
  return `<h3>${t("uops")}</h3><div class="hint">${esc(t("uops_hint_" + kind))}</div>
    <div class="uop-grid" data-nobind>${UOPS.map((k) => `<label><input type="checkbox" data-uop="${k}" ${on.has(k) ? "checked" : ""}> ${esc(t("uop_" + k))}</label>`).join("")}</div>
    ${(P()[kind === "title" ? "titles" : "menus"] || []).length > 1 ? `<div class="row"><span class="spacer"></span><button class="small" data-uopall="${kind}">${t(kind === "title" ? "uops_all_titles" : "uops_all_menus")}</button></div>` : ""}`;
}
function bindUops(root, find) {
  // these keys for every title (or every menu), in one step (#245, §338)
  const all = root.querySelector("[data-uopall]");
  if (all) all.onclick = () => {
    const list = all.dataset.uopall === "title" ? "titles" : "menus";
    if (!confirm(t(list === "titles" ? "uops_all_titles_ask" : "uops_all_menus_ask"))) return;
    commit((p) => {
      const keys = find(p).prohibit;
      for (const x of p[list] || []) { if (keys && keys.length) x.prohibit = [...keys]; else delete x.prohibit; }
    });
  };
  root.querySelectorAll("[data-uop]").forEach((c) => (c.onchange = () => commit((p) => {
    const x = find(p), on = new Set(x.prohibit || []);
    if (c.checked) on.add(c.dataset.uop); else on.delete(c.dataset.uop);
    const list = UOPS.filter((k) => on.has(k));
    if (list.length) x.prohibit = list; else delete x.prohibit;
  })));
}
// -- a title's angles: more videos of the same scene, angle 1 being its source
function angleChoices(ti) {
  return mediaOf("video").filter((v) => v !== ti.source);
}
function anglesHtml(ti) {
  const ok = ti.source && !ti.clips && !ti.slideshow && ti.transcode !== false && mediaOf("video").includes(ti.source);
  const angles = ti.angles || [];
  if (!ok && !angles.length) return `<h3>${t("angles")}</h3><div class="hint">${esc(t("angles_none"))}</div>`;
  const vids = angleChoices(ti);
  return `<h3>${t("angles")}</h3>
    <div class="hint">${esc(t("angles_hint"))}</div>
    ${isBD() ? `<div class="hint">${esc(t("angles_bd"))}</div>` : ""}
    ${isBD() && angles.length && ti.remote_menu ? `<div class="hint warn" id="angle-popup">${esc(t("angles_bd_popup"))}</div>` : ""}
    <div class="row" style="margin:6px 0"><span class="shrink hint">${esc(t("angle_n", { n: 1 }))}</span><span class="mono">${esc(ti.source || "")}</span></div>
    ${angles.map((a, i) => `<div class="row" style="margin:6px 0" data-angle="${i}" data-nobind>
      <span class="shrink hint">${esc(t("angle_n", { n: i + 2 }))}</span>
      ${selectHtml("angle", vids.map((v) => [v, v.replace(/^media\//, "")]), a)}
      <button class="small shrink" data-angle-up="${i}" ${i ? "" : "disabled"} title="▲">▲</button>
      <button class="small danger shrink" data-del-angle="${i}">✕</button></div>`).join("")}
    <button class="small" id="add-angle" ${limitAttrs("angles", angles.length, ok && vids.length > 0)}>${t("add_angle")}</button>
    ${limitNote("angles", angles.length)}
    ${full("angles", angles.length) ? "" : !ok ? `<div class="hint" id="angle-why">${esc(t("angles_none"))}</div>`
      : !vids.length ? `<div class="hint" id="angle-why">${esc(t("angles_no_video"))}</div>` : ""}`;
}
function bindAngles(el, find) {
  el.querySelectorAll("[data-angle]").forEach((row) => {
    const i = Number(row.dataset.angle), sel = row.querySelector("select");
    sel.addEventListener("change", () => commit((p) => { find(p).angles[i] = sel.value; }));
  });
  el.querySelectorAll("[data-angle-up]").forEach((b) => (b.onclick = () => commit((p) => {
    const a = find(p).angles, i = Number(b.dataset.angleUp);
    [a[i - 1], a[i]] = [a[i], a[i - 1]];
  })));
  el.querySelectorAll("[data-del-angle]").forEach((b) => (b.onclick = () => commit((p) => {
    const x = find(p); x.angles.splice(Number(b.dataset.delAngle), 1); if (!x.angles.length) delete x.angles;
  })));
  const add = el.querySelector("#add-angle");
  if (add) add.onclick = () => commit((p) => {
    const x = find(p), used = new Set([x.source, ...(x.angles || [])]);
    const next = angleChoices(x).find((v) => !used.has(v)) || angleChoices(x)[0];
    (x.angles = x.angles || []).push(next);
  });
}

// -- buttons over a title (DVD): areas of the picture shown from a start to
// an end (project.TitleButton); the disc lights the area, the video shows them
function titleButtonActions() {
  return actionOptions({ forButton: true, allowLast: true }).filter(([v]) => v !== "resume" && !v.startsWith("page:"));
}
function titleButtonsHtml(ti) {
  const list = ti.buttons || [], subs = (ti.subtitles || []).length > 0, cols = ti.button_colors || {};
  const acts = titleButtonActions();
  return `<h3>${t("tbtn")}</h3>
    <div class="hint">${esc(t("tbtn_hint"))}</div>
    ${subs ? `<div class="hint warn">${esc(t("tbtn_subs"))}</div>` : ""}
    ${isBD() ? `<div class="hint warn">${esc(t("tbtn_bd"))}</div>` : ""}
    ${list.map((b, i) => `<div class="tbtn-row" data-tbtn="${i}" data-nobind>
      <div class="row"><input class="mono shrink" style="width:90px" data-k="id" value="${esc(b.id)}" title="${esc(t("id"))}">
        ${selectHtml("action", acts, b.action)}
        <button class="small danger shrink" data-del-tbtn="${i}">✕</button></div>
      <div class="row"><span class="shrink hint">${t("tbtn_from")}</span><input class="mono" data-k="start" value="${esc(fmtTime(Number(b.start) || 0))}">
        <button class="small shrink" data-here="start" title="${esc(t("tbtn_here"))}">⏱</button>
        <span class="shrink hint">${t("tbtn_to")}</span><input class="mono" data-k="end" value="${b.end == null ? "" : esc(fmtTime(Number(b.end)))}" placeholder="${esc(t("tbtn_to_end"))}">
        <button class="small shrink" data-here="end" title="${esc(t("tbtn_here"))}">⏱</button></div>
      <div class="row">${["x", "y", "width", "height"].map((k) => `<input type="number" min="0" class="shrink" style="width:64px" data-k="${k}" value="${b[k]}" title="${k}">`).join("")}</div></div>`).join("")}
    <button class="small" id="add-tbtn" ${limitAttrs("title_buttons", list.length, !subs && !isBD())}>${t("tbtn_add")}</button>
    ${limitNote("title_buttons", list.length)}
    ${list.length ? `<div class="row" style="margin-top:6px" data-nobind>
      <label class="shrink">${t("tbtn_hl")} <input type="color" data-tbtn-color="highlight" value="${esc((cols.highlight || "#FFD400").slice(0, 7))}"></label>
      <label class="shrink">${t("tbtn_sel")} <input type="color" data-tbtn-color="select" value="${esc((cols.select || "#FF5A00").slice(0, 7))}"></label></div>` : ""}`;
}
function bindTitleButtons(el, find) {
  el.querySelectorAll("[data-tbtn]").forEach((row) => {
    const i = Number(row.dataset.tbtn);
    row.querySelectorAll("[data-k]").forEach((inp) => inp.addEventListener("change", () => {
      // (a time that is not one, or an end not after the start, is refused
      // as the trim's are, and the field shows the time kept; §266)
      const k = inp.dataset.k;
      if (k === "start" || k === "end") {
        const v = inp.value.trim(), x = v ? parseTime(v) : null, b0 = find(P()).buttons[i];
        if (v && !Number.isFinite(x)) { alert(t("trim_bad_time")); renderInspector(); return; }
        const s = k === "start" ? Math.max(0, x || 0) : Number(b0.start) || 0, e = k === "end" ? x : b0.end;
        if (e != null && Number(e) <= s) { alert(t("trim_order")); renderInspector(); return; }
      }
      // (an id refused is said under it, the id kept; §332)
      if (k === "id") {
        const bs = find(P()).buttons, bad = idProblem(inp.value.trim(), bs[i].id, bs.map((b) => b.id));
        if (bad) { refuseField(inp, bad, bs[i].id); return; }
      }
      commit((p) => {
        const b = find(p).buttons[i];
        if (k === "start") b.start = Math.max(0, parseTime(inp.value) || 0);
        else if (k === "end") { if (inp.value.trim()) b.end = parseTime(inp.value); else delete b.end; }
        else if (k === "id") b.id = inp.value.trim();
        else if (k === "action") b.action = inp.value;
        else b[k] = Math.max(k === "width" || k === "height" ? 2 : 0, Math.round(Number(inp.value) || 0));
      });
    }));
    row.querySelectorAll("[data-here]").forEach((h) => (h.onclick = () => commit((p) => {
      const x = find(p), now = Math.round((S.playhead[x.id] || 0) * 1000) / 1000;
      x.buttons[i][h.dataset.here] = now;
    })));
  });
  el.querySelectorAll("[data-del-tbtn]").forEach((b) => (b.onclick = () => commit((p) => {
    const x = find(p); x.buttons.splice(Number(b.dataset.delTbtn), 1);
    if (!x.buttons.length) { delete x.buttons; delete x.button_colors; }
  })));
  el.querySelectorAll("[data-tbtn-color]").forEach((c) => (c.onchange = () => commit((p) => {
    const x = find(p); (x.button_colors = x.button_colors || {})[c.dataset.tbtnColor] = c.value.toUpperCase();
  })));
  const add = el.querySelector("#add-tbtn");
  if (add) add.onclick = () => commit((p) => {
    const x = find(p), list = (x.buttons = x.buttons || []);
    const ids = new Set(list.map((b) => b.id));
    let n = list.length + 1; while (ids.has("b" + n)) n++;
    const start = Math.round((S.playhead[x.id] || 0) * 1000) / 1000;
    const w = 200, h = 60, W = 720, H = P().disc.standard === "PAL" ? 576 : 480;
    const first = titleButtonActions()[0];
    list.push({ id: "b" + n, start, end: start + 5, x: (W - w) / 2, y: H - h - 60, width: w, height: h, action: first ? first[0] : "stop" });
  });
}
// the buttons over a title shown at `time`, as boxes on the picture
// (percentages of the disc's frame); drag to move, the corner to resize
function titleButtonLayer(ti, time) {
  const layer = $("#tbtn-layer");
  if (!layer) return;
  const W = 720, H = P().disc.standard === "PAL" ? 576 : 480;
  const shown = (ti.buttons || []).map((b, i) => [b, i]).filter(([b]) => (Number(b.start) || 0) <= time + 1e-6 && (b.end == null || time < Number(b.end)));
  layer.innerHTML = shown.map(([b, i]) => `<div class="tbtn-box" data-tbox="${i}" title="${esc(b.id)} → ${esc(b.action)}"
    style="left:${b.x / W * 100}%;top:${b.y / H * 100}%;width:${b.width / W * 100}%;height:${b.height / H * 100}%">
    <span class="tbtn-name">${esc(b.id)}</span><i class="tbtn-corner"></i></div>`).join("");
  layer.querySelectorAll("[data-tbox]").forEach((box) => (box.onpointerdown = (e) => {
    e.preventDefault();
    const i = Number(box.dataset.tbox), b = ti.buttons[i], rect = layer.getBoundingClientRect();
    const corner = e.target.classList.contains("tbtn-corner");
    const x0 = e.clientX, y0 = e.clientY, sx = W / rect.width, sy = H / rect.height;
    const from = { x: b.x, y: b.y, width: b.width, height: b.height };
    let to = from;
    box.setPointerCapture(e.pointerId);
    box.onpointermove = (ev) => {
      const dx = Math.round((ev.clientX - x0) * sx), dy = Math.round((ev.clientY - y0) * sy);
      to = corner
        ? { ...from, width: Math.max(2, Math.min(W - from.x, from.width + dx)), height: Math.max(2, Math.min(H - from.y, from.height + dy)) }
        : { ...from, x: Math.max(0, Math.min(W - from.width, from.x + dx)), y: Math.max(0, Math.min(H - from.height, from.y + dy)) };
      Object.assign(box.style, { left: `${to.x / W * 100}%`, top: `${to.y / H * 100}%`, width: `${to.width / W * 100}%`, height: `${to.height / H * 100}%` });
    };
    box.onpointerup = () => {
      box.onpointermove = box.onpointerup = null;
      if (to !== from) commit((p) => Object.assign(p.titles.find((y) => y.id === ti.id).buttons[i], to));
    };
  }));
}

// a title's sound against its picture, louder or quieter, or at a loudness
// (DECISIONS §200); not for sound copied as it is
function soundHtml(audio, own = audio) {
  const copied = audio.passthrough || audio.codec === "dts";
  const off = copied ? "disabled" : "";
  // (the disc gives a loudness: empty follows it, "off" is as recorded, null; §338)
  const dL = P().disc.audio?.loudness;
  const loud = dL != null && !copied ? (own.loudness === null ? "off" : own.loudness == null ? "__none__" : String(own.loudness))
    : audio.loudness == null ? "__none__" : String(audio.loudness);
  const opts = dL != null && !copied ? [["__none__", t("disc_audio_loud_own", { l: dL })], ["off", t("loudness_off")], ["-23", t("loudness_23")], ["-16", t("loudness_16")]]
    : [["__none__", t("loudness_off")], ["-23", t("loudness_23")], ["-16", t("loudness_16")]];
  if (!opts.some(([v]) => v === loud)) opts.push([loud, `${loud} LUFS`]);
  // (any loudness ffmpeg's loudnorm takes, -70 to -5, typed beside the list; §316)
  return `<div class="grid2">
      <label class="field"><span>${t("audio_delay")}</span><input type="number" data-k="audio.delay_ms" id="ti-delay" step="10" style="width:90px" value="${audio.delay_ms ?? ""}" placeholder="0" ${off}></label>
      <label class="field"><span>${t("audio_gain")}</span><input type="number" data-k="audio.gain_db" id="ti-gain" min="-144" max="144" step="0.5" style="width:90px" value="${audio.gain_db ?? ""}" placeholder="0" ${off}></label>
      <label class="field"><span>${t("loudness")}</span><span class="row">${selectHtml("audio.loudness", opts, loud, `id="ti-loud" ${off}`)}<input type="number" data-k="audio.loudness" id="ti-loud-n" class="shrink" min="-70" max="-5" step="0.5" style="width:70px" value="${audio.loudness ?? ""}" aria-label="${esc(t("loudness"))} (${t("loudness_lufs")})" ${off}><span class="shrink">${t("loudness_lufs")}</span></span></label>
    </div>
    <div class="hint">${esc(t(copied ? "sound_copied_hint" : "sound_hint"))}</div>`;
}
// LPCM's bits and dither (DECISIONS §216): auto and triangular leave no key
function lpcmHtml(audio) {
  if (audio.codec !== "lpcm") return "";
  const bits = audio.lpcm_bits == null || audio.lpcm_bits === "auto" ? "" : String(audio.lpcm_bits);
  return `<div class="grid2">
      <label class="field"><span>${t("lpcm_bits")}</span>${selectHtml("audio.lpcm_bits", [["", t("lpcm_bits_auto")], ["16", t("bits_16")], ["24", t("bits_24")]], bits, 'id="ti-lpcm-bits"')}</label>
      <label class="field"><span>${t("dither")}</span>${selectHtml("audio.dither", [["", t("dither_triangular")], ["triangular_hp", t("dither_triangular_hp")], ["shibata", t("dither_shibata")], ["none", t("dither_none")]], audio.dither || "", 'id="ti-dither"')}</label>
    </div>
    <div class="hint">${esc(t("lpcm_hint"))}</div>`;
}
// (the usual speeds, and the project's own when it is another whole number; §315)
const burnSpeedOptions = () => { const own = P()?.disc?.burn_speed, list = [1, 2, 4, 6, 8, 12, 16, 20, 24]; if (Number.isInteger(own) && !list.includes(own)) list.push(own); return [["__none__", t("speed_auto")], ["max", t("speed_max")], ...list.sort((a, b) => a - b).map((n) => [String(n), `${n}×`])]; };

// a title's sound with what the disc's sound gives where the title says
// nothing, as the build reads it (oncemore/project.py title_audio; §338)
function effAudio(ti) {
  const own = ti.audio || {}, d = P().disc.audio || {}, out = { ...own };
  if (own.passthrough || own.codec === "dts") return out;
  if (d.codec && !own.codec && !(d.codec === "lpcm" && (own.channels === 6 || own.bitrate))) out.codec = d.codec;
  if (d.loudness != null && !("loudness" in own)) out.loudness = d.loudness;
  return out;
}
const CM_OWN_KEYS = ["id", "title", "back", "return_to", "thumbnail_offset"];   // (a title's alone: project.py)
const CM_LABEL_KEYS = ["label_format", "label_size", "label_align", "label_frame"];   // (not used with labels off; §389)
// How the selected chapter is shown, one setting for two keys (§393):
// "line" is selection: "line"; the others are label_frame's (the frames),
// which need labels. Shown with labels off too, where the frame round the
// picture and the line are the choices and the others say why they are not.
const CM_SEL_LABELLED = ["even", "fit", "none"];
function cmSelectionValue(cmo, dcm, labels) {
  if ((cmo.selection ?? dcm.selection) === "line") return "line";
  return labels ? (cmo.label_frame || dcm.label_frame || "auto") : "auto";
}
function cmSelectionHtml(cmo, dcm, labels) {
  const v = cmSelectionValue(cmo, dcm, labels);
  const opts = [["auto", t(labels ? "cm_sel_auto" : "cm_sel_picture")], ["even", t("cm_sel_even")], ["fit", t("cm_sel_fit")],
    ["none", t("cm_sel_letters")], ["line", t("cm_sel_line")]];
  const html = `<select id="cm-selection">${opts.map(([k, l]) => {
    const off = !labels && CM_SEL_LABELLED.includes(k);
    return `<option value="${k}" ${k === v ? "selected" : ""} ${off ? "disabled" : ""}>${esc(off ? t("cm_sel_needs_labels", { o: l }) : l)}</option>`;
  }).join("")}</select>`;
  // (a label's frame kept for when the labels are back: said, not lost)
  const kept = !labels && v !== "line" && CM_SEL_LABELLED.includes(cmo.label_frame || dcm.label_frame);
  return `<label class="field"><span>${t("cm_selection")}</span>${html}<div class="hint" id="cm-selection-hint">${esc(t(v === "line" ? "cm_sel_line_hint" : labels ? "cm_sel_hint" : "cm_sel_off_hint"))}</div>${kept ? `<div class="hint" id="cm-selection-kept">${esc(t("cm_sel_kept"))}</div>` : ""}</label>`;
}
function renderTitleInspector(el) {
  const ti = curTitle();
  if (!ti) { el.innerHTML = ""; return; }
  const own = ti.audio || {}, audio = effAudio(ti), dA = P().disc.audio || {};
  const cm = ti.auto_chapter_menu;
  // (the chapter menu's settings, shown with the box unticked too, greyed
  // until it is ticked; §227)
  const cmo = cm && cm !== true ? cm : {};
  // (the title's chapter menu has a look of its own, for Use for every title; §383)
  const cmLook = Object.keys(cmo).some((k) => !CM_OWN_KEYS.includes(k));
  // (the disc's chapter-menu look: what a title's leaves empty; §338)
  const dcm = P().disc.chapter_menu || {};
  // (labels under the pictures, the title's own over the disc's; off, the
  // label settings are greyed: not used; §389)
  const cmLabels = (cmo.labels ?? dcm.labels) !== false;
  const noLabel = (k) => (!cmLabels && CM_LABEL_KEYS.includes(k) ? "disabled" : "");
  const ends = actionOptions({ forButton: false, includeChapters: true, allowPlayAll: true, allowLast: true });
  const langs = [["", "—"], ["ja", "日本語 (ja)"], ["en", "English (en)"], ["fr", "Français (fr)"], ["de", "Deutsch (de)"], ["es", "Español (es)"], ["zh", "中文 (zh)"], ["ko", "한국어 (ko)"]];
  const subs = ti.subtitles || [], tracks = ti.audio_tracks || [];
  const cap = typeof ti.captions === "string" ? { file: ti.captions } : (ti.captions || {});
  el.innerHTML = `<h2>${t("prop_title")}</h2>
    <label class="field"><span>${t("name")}</span><input data-k="name" value="${esc(ti.name || "")}"></label>
    <label class="field"><span>${t("end_action")} ${whipHtml("end_action")}</span>${selectHtml("end_action", [["__none__", autoEndText()], ...ends], ti.end_action || "__none__")}</label>
    <label class="field"><span>${t("id")}</span><input id="ti-id" value="${esc(ti.id)}"><div class="hint">${esc(t("rename_hint"))}</div></label>
    <div class="field"><span>${t("chapter_menu")}</span><div class="row" id="ti-cm-links" data-nobind>
      <button class="small shrink" id="ti-cm-goto" title="${esc(t("cm_goto_hint"))}">${esc(t(cm ? "cm_goto_on" : "cm_goto_off"))}</button>
      ${cm ? `<button class="small shrink" id="ti-cm-open">${esc(t("cm_open"))}</button>` : ""}</div></div>
    ${ti.slideshow || ti.clips ? `<label class="field"><span>${t("source")}</span><div class="hint">${esc(ti.clips ? t("clips_n", { n: ti.clips.length }) : t("slideshow"))}</div></label>`
      : isSlot(ti) ? `<label class="field"><span>${t("source")}</span>${selectHtml("source", [["__none__", t("slot_none")], ...[...mediaOf("video"), ...mediaOf("audio")].map((v) => [v, v])], "__none__", 'class="slot-empty"')}<div class="hint warn">${esc(t("slot_empty"))}: ${esc(t("slot_hint"))}</div></label>`
      : `<label class="field"><span>${t("source")}</span>${selectHtml("source", [...mediaOf("video"), ...mediaOf("audio")].map((v) => [v, v]), ti.source)}</label>`}
    ${mediaOf("audio").includes(ti.source) ? `<label class="field"><span>${t("sound_picture")}</span>${selectHtml("picture", [["__none__", t("black")], ...mediaOf("image").map((v) => [v, v.replace(/^media\//, "")])], ti.picture || "__none__")}<div class="hint">${esc(t("sound_picture_hint"))}</div></label>` : ""}
    <label class="field"><span>${t("aspect")}</span>${selectHtml("aspect", [["__none__", `${t("auto")} (${P().disc.aspect})`], ["16:9", "16:9"], ["4:3", "4:3"]], ti.aspect || "__none__")}</label>
    ${ti.slideshow || ti.clips ? "" : `<label class="field"><span></span><label><input type="checkbox" id="ti-copy" ${ti.transcode === false ? "checked" : ""}> ${t("no_transcode")}</label><div class="hint">${esc(t("no_transcode_hint"))}</div></label>`}
    ${ti.transcode === false ? "" : `<label class="field"><span>${t("scan")}</span>${selectHtml("scan", scanOptions(ti), ti.scan || "__none__")}<div class="hint">${esc(t("scan_hint"))}</div></label>`}
    ${ti.transcode === false || ti.slideshow ? "" : `<label class="field"><span>${t("pic_fit")}</span>${selectHtml("fit", [["__none__", t("fit_fit")], ["fill", t("fit_fill")]], ti.fit || "__none__", 'id="ti-fit"')}<div class="hint">${esc(t("pic_fit_hint"))}</div></label>
    <label class="field"><span>${t("bars_color")}</span><input type="color" id="ti-bars" data-k="background_color" style="width:44px" value="${esc((ti.background_color || "#000000").toLowerCase())}" ${ti.fit === "fill" && !ti.clips ? "disabled" : ""}></label>
    <label class="field"><span></span><label><input type="checkbox" data-k="tone_map" id="ti-tonemap" ${ti.tone_map === false ? "" : "checked"}> ${t("tone_map")}</label><div class="hint">${esc(t("tone_map_hint"))}</div></label>`}
    <label class="field"><span>${t("menu_key")}</span>${selectHtml("remote_menu", [["__none__", t("first_menu")], ...allMenuIds().map((id) => [id, t("menu_item", { m: menuName(id) })])], ti.remote_menu || "__none__")}<div class="hint" ${isBD() ? "" : "hidden"}>${esc(t("menu_key_hint"))}</div></label>
    <h3>${t("audio")}</h3>
    <div class="grid2">
      <label class="field"><span>${t("codec")}</span>${selectHtml("audio.codec", [...(dA.codec ? [["__none__", t("disc_audio_codec_own", { c: dA.codec === "lpcm" ? "LPCM" : "AC-3" })]] : []), ["ac3", "AC-3"], ["lpcm", "LPCM"], ["dts", t("dts_copy")]], own.codec || (dA.codec ? "__none__" : "ac3"))}${audio.codec === "dts" ? `<div class="hint">${esc(t("dts_hint"))}</div>` : ""}</label>
      <label class="field"><span>${t("bitrate")}</span>${selectHtml("audio.bitrate", [["128k", "128k"], ["192k", "192k"], ["224k", "224k"], ["256k", "256k"], ["384k", "384k"], ["448k", "448k"]], audio.bitrate || (audio.channels === 6 ? "448k" : "192k"), audio.codec === "lpcm" || audio.codec === "dts" ? "disabled" : "")}</label>
      <label class="field"><span>${t("channels")}</span>${selectHtml("audio.channels", [["2", t("stereo")], ["6", t("surround")]], String(audio.channels || (audio.codec === "dts" ? 6 : 2)), audio.codec === "lpcm" ? "disabled" : "")}</label>
      <label class="field" ${isBD() ? "hidden" : ""}><span>${t("video_bitrate")}</span>${selectHtml("video_bitrate", [["__none__", t("auto_shared")], ...["1M", "2M", "3M", "4M", "5M", "6M", "7M", "8M"].map((b) => [b, b.replace("M", " Mbit/s")])], ti.video_bitrate || "__none__", ti.transcode === false ? "disabled" : "")}</label>
      <label class="field"><span></span><label title="${esc(t("passthrough_hint"))}"><input type="checkbox" data-k="audio.passthrough" ${audio.passthrough || audio.codec === "dts" ? "checked" : ""} ${audio.codec === "lpcm" || audio.codec === "dts" ? "disabled" : ""}> ${t("passthrough")}</label></label>
    </div>
    ${lpcmHtml(audio)}
    ${soundHtml(audio, own)}
    <div class="row" style="margin:6px 0" data-nobind><button class="small" id="ti-presets" title="${esc(t("ep_open_hint"))}">${t("ep_open")}</button></div>
    ${tracks.length ? "" : `<label class="field"><span>${t("language")}</span>${selectHtml("audio.lang", langs, audio.lang || "")}</label>`}
    <h3>${t("audio_tracks")}</h3>
    <div class="hint">${esc(t("tracks_hint"))}</div>
    ${tracks.map((tr, i) => `<div class="row" style="margin:6px 0" data-track="${i}" data-nobind>
        ${selectHtml("source", [["", ti.source], ...mediaOf("audio").map((a) => [a, a]), ...mediaOf("video").filter((v) => v !== ti.source).map((v) => [v, v])], tr.source || "")}
        <input type="number" min="0" class="shrink" style="width:52px" data-k="stream" value="${tr.stream || 0}" title="${t("stream")}">
        ${selectHtml("lang", langs, tr.lang || "", 'class="shrink" style="width:90px"')}
        <label class="shrink" title="${esc(t("audio_default_hint"))}"><input type="checkbox" data-k="default" ${tr.default ? "checked" : ""}> ${t("audio_default")}</label>
        <button class="small danger shrink" data-del-track="${i}">✕</button></div>`).join("")}
    <button class="small" id="add-track" ${limitAttrs("audio_tracks", tracks.length, !ti.clips)}>${t("add_track")}</button>
    ${limitNote("audio_tracks", tracks.length)}
    ${ti.clips && !full("audio_tracks", tracks.length) ? `<div class="hint" id="track-why">${esc(t("tracks_clips"))}</div>` : ""}
    ${anglesHtml(ti)}
    ${titleButtonsHtml(ti)}
    <h3>${t("subtitles")}</h3>
    ${subs.map((s, i) => `<div class="row" style="margin:6px 0 4px" data-sub="${i}" data-nobind>
        ${selectHtml("file", mediaOf("subtitle").filter((f) => !/\.scc$/i.test(f)).map((f) => [f, f.replace(/^media\//, "")]), s.file)}
        <button class="small danger shrink" data-del-sub="${i}">✕</button></div>
        <div class="row" style="margin:0 0 4px" data-sub="${i}" data-nobind>
        ${selectHtml("lang", langs, s.lang || "", 'class="shrink" style="width:90px"')}
        <label title="${t("default_on")}"><input type="checkbox" data-k="default" ${s.default ? "checked" : ""}> ${t("default_on")}</label>
        <label class="shrink" title="${esc(t("sub_forced_hint"))}"><input type="checkbox" data-k="forced" ${s.forced ? "checked" : ""}> ${t("sub_forced")}</label></div>
        <div class="row" style="margin:0 0 10px" data-sub="${i}" data-nobind>
        ${selectHtml("position", [["bottom", t("sub_bottom")], ["top", t("sub_top")]], s.position || "bottom", 'class="shrink" style="width:90px"')}
        <label class="shrink"><input type="checkbox" data-k="has_color" ${s.color ? "checked" : ""}> ${t("sub_color")}</label>
        <input type="color" class="shrink" style="width:44px" data-k="color" value="${esc(s.color || "#ffffff")}" ${s.color ? "" : "disabled"}></div>
        <div class="row" style="margin:-6px 0 10px" data-sub="${i}" data-nobind><span class="shrink hint">${t("sub_offset")}</span>
        <input class="mono" data-k="offset" value="${esc(s.offset ?? "")}" placeholder="0" title="${esc(t("sub_offset_hint"))}"></div>
        <div class="row" style="margin:-6px 0 10px" data-sub="${i}" data-nobind><span class="shrink hint" title="${esc(t("sub_own_look_hint"))}">${t("sub_own_look")}</span>
        <input type="number" class="shrink" style="width:64px" data-k="style.size" min="2" max="576" value="${s.style?.size ?? ""}" placeholder="${P().disc.subtitle_style?.size ?? (P().disc.standard === "PAL" ? 36 : 30)}" title="${esc(t("size"))}">
        <input type="number" class="shrink" style="width:64px" data-k="style.margin" min="0" max="575" value="${s.style?.margin ?? ""}" placeholder="${P().disc.subtitle_style?.margin ?? (P().disc.standard === "PAL" ? 43 : 36)}" title="${esc(t("sub_margin"))}">
        ${selectHtml("style.align", [["", t("sub_align_disc")], ["center", t("para_center")], ["left", t("para_left")], ["right", t("para_right")]], s.style?.align || "", 'class="shrink"')}</div>`).join("")}
    <button class="small" id="add-sub" ${limitAttrs("subtitles", subs.length, mediaOf("subtitle").length > 0)}>${t("add_sub")}</button>
    ${limitNote("subtitles", subs.length)}
    <h3>${t("captions")}</h3>
    <div class="row" style="margin:6px 0 4px" data-nobind>
      ${selectHtml("captions_file", [["", t("none")], ...mediaOf("subtitle").map((f) => [f, f.replace(/^media\//, "")])], cap.file || "", `id="cc-file" ${P().disc.standard === "PAL" || (isBD() && !cap.file) ? "disabled" : ""}`)}</div>
    ${cap.file ? `<div class="row" style="margin:0 0 4px" data-nobind><span class="shrink hint">${t("sub_offset")}</span>
      <input class="mono" id="cc-offset" value="${esc(cap.offset ?? "")}" placeholder="0" title="${esc(t("sub_offset_hint"))}"></div>` : ""}
    <div class="hint">${esc(t(P().disc.standard === "PAL" ? "cc_pal" : "cc_hint"))}</div>
    ${isBD() ? `<div class="hint warn">${esc(t("cc_bd"))}</div>` : ""}
    <h3 id="cm-head">${t("chapter_menu")}</h3>
    <label><input type="checkbox" id="cm-on" ${cm ? "checked" : ""}> ${t("chapter_menu_on")}</label>
    <fieldset id="cm-settings" class="cm-settings" style="margin-top:8px;border:0;padding:0;min-width:0" data-nobind ${cm ? "" : "disabled"}>${cm ? "" : `<div class="hint" id="cm-off-hint">${esc(t("cm_off_hint"))}</div>`}
      <label class="field" id="cm-per-page"><span>${t("cm_per_page")}</span><input type="number" data-cmn="chapters_per_page" min="1" max="12" step="1" style="width:90px" value="${cmo.chapters_per_page == null ? "" : cmo.chapters_per_page}" placeholder="${dcm.chapters_per_page ?? 6}"></label>
      <label class="field"><span>${t("cm_back_to")}</span>${selectHtml("back", [["__none__", t("auto")], ...actionOptions({ forButton: false, includeChapters: false })], cmo.back || "__none__", 'id="cm-back"')}</label>
      <label class="field"><span>${t("background")}</span>${selectHtml("cmpic", [["__none__", dcm.background ? `${t("auto")} (${dcm.background.split("/").pop()})` : t("none")], ...mediaOf("image").map((v) => [v, v])], cmo.background || "__none__", 'id="cm-bg"')}</label>
      <label class="field"><span>${t("background_color")}</span><span class="row"><input type="color" id="cm-bgc" value="${esc(String(themed(cmo, "background_color", dcm.background_color || "#101820")).slice(0, 7))}"></span></label>
      <label class="field"><span>${t("music")}</span>${selectHtml("cmaudio", [["__none__", dcm.audio ? `${t("auto")} (${dcm.audio.split("/").pop()})` : t("none")], ...mediaOf("audio").map((v) => [v, v])], cmo.audio || "__none__", 'id="cm-audio"')}</label>
      <label class="field"><span>${t("motion_bg")}</span>${selectHtml("cmbg", [["__none__", t("none")], ...mediaOf("video").map((v) => [v, v])], cmo.background_video || "__none__", 'id="cm-bgv"')}</label>
      <label><input type="checkbox" id="cm-anim" ${cmo.animated_thumbnails ? "checked" : ""} ${cmo.background_video ? "" : "disabled"}> ${t("animated_thumbs")}</label>
      ${[["title", "cm_heading", ti.name || ti.id], ["label_format", "cm_label_format", "Chapter {n}"], ["back_label", "cm_back_label", "BACK"],
        ["prev_label", "cm_prev_label", "PREV"], ["next_label", "cm_next_label", "NEXT"]].map(([k, l, ph]) =>
        `<label class="field"><span>${t(l)}</span><input data-cm="${k}" value="${esc(cmo[k] || "")}" placeholder="${esc(dcm[k] || ph)}" ${noLabel(k)}></label>`).join("")}
      <label class="field"><span></span><span><label><input type="checkbox" id="cm-labels" ${cmLabels ? "checked" : ""}> ${t("cm_labels")}</label><div class="hint">${esc(t("cm_labels_hint"))}</div></span></label>
      ${[["label_size", "cm_label_size", (cmo.chapters_per_page ?? dcm.chapters_per_page) > 6 ? 20 : 22, 2], ["nav_size", "cm_nav_size", 26, 2],
        ["heading_size", "cm_heading_size", 32, 2], ["margin", "cm_margin", 84, 0]].map(([k, l, ph, lo, hi]) =>
        `<label class="field"><span>${t(l)}</span><input type="number" data-cmn="${k}" min="${lo}" ${hi ? `max="${hi}"` : ""} step="1" style="width:90px" value="${cmo[k] == null ? "" : cmo[k]}" placeholder="${dcm[k] ?? ph}" ${noLabel(k)}>${k === "label_size" ? `<div class="hint">${esc(t("cm_label_size_hint"))}</div>` : k === "margin" ? `<div class="hint">${esc(t("cm_fit_hint"))}</div>` : ""}</label>`).join("")}
      ${[["thumbnail_offset", "thumb_offset", "cm_thumb_offset_hint", P().disc?.thumbnail_offset ?? 1, 0, null, 0.5],
        ["duration", "cm_duration", "cm_duration_hint", !(cmo.background_video || cmo.audio) && P().disc?.theme?.menu_duration ? P().disc.theme.menu_duration : t("auto"), 1, isBD() ? "" : 1800, 0.1]].map(([k, l, h, ph, lo, hi, st]) =>
        `<label class="field"><span>${t(l)}</span><input type="number" data-cmf="${k}" min="${lo}" ${hi ? `max="${hi}"` : ""} step="${st}" style="width:90px" value="${cmo[k] == null ? "" : cmo[k]}" placeholder="${esc(ph)}">${k === "thumbnail_offset" ? ` <button class="small" id="cm-thumb-disc" title="${esc(t("thumb_disc_goto_hint"))}">${esc(t("thumb_disc_goto"))}</button>` : ""}<div class="hint">${esc(t(h))}</div></label>`).join("")}
      ${[["heading_align", "cm_heading_align", [["left", t("para_left")], ["center", t("para_center")]], "left"],
        ["label_align", "cm_label_align", [["left", t("para_left")], ["center", t("para_center")]], "left"],
        ["thumbnail_mask", "thumb_mask", [["rectangle", t("mask_rect")], ["rounded", t("mask_rounded")], ["ellipse", t("mask_ellipse")]], "rectangle"]].map(([k, l, opts, d0]) =>
        `<label class="field"><span>${t(l)}</span>${selectHtml(k, opts, cmo[k] || dcm[k] || d0, `data-cms="${k}" data-default="${dcm[k] || d0}" ${noLabel(k)}`)}</label>`).join("")}
      ${cmSelectionHtml(cmo, dcm, cmLabels)}
      <div id="cm-colours">${colourSetHtml(cmo, dcm)}</div>
      <label class="field"><span>${t("cm_page_format")}</span><input class="mono" data-cmp="page_format" value="${esc(cmo.page_format ?? "")}" placeholder="  ({p}/{pages})"><div class="hint">${esc(t("cm_page_format_hint"))}</div></label>
      <div class="row"><span class="spacer"></span><button class="small" id="cm-to-disc" title="${esc(t(cmLook ? "cm_to_disc_hint" : "cm_to_disc_none"))}" ${cmLook ? "" : "disabled"}>${t("cm_to_disc")}</button></div>
      <div class="row"><span class="spacer"></span><button class="small" id="cm-convert" title="${esc(t("cm_convert_hint"))}">${t("cm_convert")}</button></div>
      ${Object.keys(dcm).length ? `<div class="hint">${esc(t("cm_disc_note"))}</div>` : ""}</fieldset>
    ${uopsHtml(ti, "title")}
    <h3></h3>${orderHtml(t("order_title"))}
    <h3></h3><button class="danger" id="del-title">${t("delete")}</button>`;
  const find = (p) => p.titles.find((x) => x.id === ti.id);
  // the chapter menu's settings are far down: the button at the top goes there (§199)
  el.querySelector("#ti-cm-goto").onclick = () => {
    const head = el.querySelector("#cm-head");
    head.scrollIntoView({ block: "start", behavior: "smooth" });
    head.classList.remove("flash"); void head.offsetWidth; head.classList.add("flash");
    el.querySelector("#cm-on")?.focus({ preventScroll: true });
  };
  // (the disc's thumbnail offset, from the field that overrides it; §322)
  el.querySelector("#cm-thumb-disc").onclick = (e) => { e.preventDefault(); gotoDiscField("thumbnail_offset"); };
  const cmOpen = el.querySelector("#ti-cm-open");
  if (cmOpen) cmOpen.onclick = () => { const g = generatedMenus().find((x) => x.title === ti.id); if (g) select("menu", g.id); };
  bindFields(el, find, {
    numeric: ["audio.channels", "audio.delay_ms", "audio.gain_db", "audio.lpcm_bits"],
    onAfter: (p, key, val) => {   // LPCM is stereo only; 2 (DTS: 6) is the default anyway
      const a = find(p).audio;
      // (the sound's own settings: in their ranges, 0 and "as recorded"
      // leave no key; DECISIONS §200)
      const inRange = (v, lo, hi, whole) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, whole ? Math.round(v) : v)) : undefined);
      // (a delay of any whole ms, a gain -144 to 144 dB, a loudness -70 to
      // -5 LUFS, what loudnorm takes; the hint says so; §316)
      if (a && key === "audio.delay_ms") { const v = inRange(val, -Infinity, Infinity, true); if (!v) delete a.delay_ms; else a.delay_ms = v; }
      if (a && key === "audio.gain_db") { const v = inRange(val, -144, 144); if (!v) delete a.gain_db; else a.gain_db = Math.round(v * 10) / 10; }
      if (a && key === "audio.loudness" && val === "off") a.loudness = null;      // (as recorded, over the disc's; §338)
      else if (a && key === "audio.loudness" && val !== "__none__" && String(val ?? "").trim() !== "") { const v = inRange(Number(String(val).normalize("NFKC")), -70, -5); if (v === undefined) delete a.loudness; else a.loudness = v; }
      if (a && /^audio\.(delay_ms|gain_db|loudness)$/.test(key) && !Object.keys(a).length) delete find(p).audio;
      if (key === "tone_map") { const x = find(p); if (val) delete x.tone_map; else x.tone_map = false; }
      if (a && (key === "audio.codec" && val === "lpcm" || key === "audio.channels" && val === (a.codec === "dts" ? 6 : 2))) delete a.channels;
      if (a && (key === "audio.codec" && (val === "lpcm" || val === "dts") || key === "audio.passthrough" && !val)) delete a.passthrough;
      if (a && key === "audio.codec" && val === "dts") delete a.bitrate;
      // (LPCM's bits and dither are LPCM's alone: §216)
      if (a && key === "audio.codec" && val !== "lpcm") { delete a.lpcm_bits; delete a.dither; }
      if (a && /^audio\.(lpcm_bits|dither)$/.test(key) && !Object.keys(a).length) delete find(p).audio;
      // (sound copied as it is cannot be moved or levelled, and its fields are
      // then disabled: settings made before would refuse the project; §206)
      if (a && (key === "audio.codec" && val === "dts" || key === "audio.passthrough" && val)) { delete a.delay_ms; delete a.gain_db; delete a.loudness; }
      // (the bars' colour: #RRGGBB, black is the default and leaves no key; §182)
      if (key === "background_color") { const x = find(p); if (/^#000000$/i.test(val)) delete x.background_color; else x.background_color = val.toUpperCase(); }
    },
  });
  // the picture used as it is: nothing about its encoding applies
  const copy = el.querySelector("#ti-copy");
  if (copy) copy.onchange = () => commit((p) => {
    const x = find(p);
    if (copy.checked) { x.transcode = false; delete x.scan; delete x.video_bitrate; } else delete x.transcode;
  });
  el.querySelectorAll("[data-track]").forEach((row) => {
    const i = Number(row.dataset.track);
    row.querySelectorAll("[data-k]").forEach((inp) => inp.addEventListener("change", () => {
      commit((p) => {
        const list = find(p).audio_tracks, tr = list[i], k = inp.dataset.k;
        if (k === "default") {                  // (one per title: the disc starts with it)
          list.forEach((x, j) => { if (j !== i) delete x.default; });
          if (inp.checked) tr.default = true; else delete tr.default;
          return;
        }
        const v = k === "stream" ? Number(inp.value) : inp.value;
        if (v === "" || (k === "stream" && v === 0)) delete tr[k]; else tr[k] = v;
      });
    }));
  });
  el.querySelectorAll("[data-sub]").forEach((row) => {
    const i = Number(row.dataset.sub);
    row.querySelectorAll("[data-k]").forEach((inp) => inp.addEventListener("change", () => {
      commit((p) => {
        const list = find(p).subtitles, k = inp.dataset.k;
        if (k === "default") { list.forEach((s, j) => { if (j !== i) delete s.default; }); if (inp.checked) list[i].default = true; else delete list[i].default; }
        else if (k === "forced") { if (inp.checked) list[i].forced = true; else delete list[i].forced; }
        else if (k === "has_color") { if (inp.checked) list[i].color = "#FFFF00"; else delete list[i].color; }
        else if (k === "color") list[i].color = inp.value.toUpperCase();
        else if (k === "position" && inp.value === "bottom") delete list[i].position;
        // (the track's own size, margin and alignment over the disc's; empty: the disc's; §338)
        else if (k.startsWith("style.")) {
          const st = { ...(list[i].style || {}) }, f = k.slice(6), v = Number(inp.value.normalize("NFKC"));
          if (f === "align") { if (inp.value) st.align = inp.value; else delete st.align; }
          else if (inp.value.trim() === "" || !Number.isFinite(v)) delete st[f];
          else st[f] = Math.min(Number(inp.max), Math.max(Number(inp.min), Math.round(v)));
          if (Object.keys(st).length) list[i].style = st; else delete list[i].style;
        }
        else if (inp.value) list[i][k] = inp.value; else delete list[i][k];
      });
    }));
  });
  el.querySelectorAll("[data-del-track]").forEach((b) => (b.onclick = () => commit((p) => {
    const x = find(p); x.audio_tracks.splice(Number(b.dataset.delTrack), 1); if (!x.audio_tracks.length) delete x.audio_tracks;
  })));
  el.querySelectorAll("[data-del-sub]").forEach((b) => (b.onclick = () => commit((p) => {
    const x = find(p); x.subtitles.splice(Number(b.dataset.delSub), 1); if (!x.subtitles.length) delete x.subtitles;
  })));
  $("#add-track").onclick = () => { if (!refuseAtLimit("audio_tracks", (find(P()).audio_tracks || []).length)) commit((p) => { const x = find(p); x.audio_tracks = x.audio_tracks || [{}]; x.audio_tracks.push({}); }); };
  $("#ti-presets").onclick = () => encodePresetsBox(ti.id);
  bindAngles(el, find);
  bindTitleButtons(el, find);
  $("#add-sub").onclick = () => { if (!refuseAtLimit("subtitles", (find(P()).subtitles || []).length)) commit((p) => { const x = find(p); (x.subtitles = x.subtitles || []).push({ file: mediaOf("subtitle").find((f) => !/\.scc$/i.test(f)) }); }); };
  // closed captions: a file, or {file, offset}
  const ccSet = () => commit((p) => {
    const x = find(p), file = $("#cc-file").value, off = $("#cc-offset")?.value.trim();
    if (!file) delete x.captions;
    else x.captions = off ? { file, offset: off } : file;
  });
  $("#cc-file").onchange = ccSet;
  if ($("#cc-offset")) $("#cc-offset").onchange = ccSet;
  $("#cm-on").onchange = (e) => commit((p) => { const x = find(p); if (e.target.checked) x.auto_chapter_menu = true; else delete x.auto_chapter_menu; });
  const cmSet = (key, val) => commit((p) => {
    const x = find(p), spec = x.auto_chapter_menu === true ? {} : x.auto_chapter_menu;
    for (const [k, v] of typeof key === "object" ? Object.entries(key) : [[key, val]])
      if (v === undefined || v === false) delete spec[k]; else spec[k] = v;
    if (key === "background_video" && val === undefined) delete spec.animated_thumbnails;
    x.auto_chapter_menu = Object.keys(spec).length ? spec : true;
  });
  // these settings as every title's chapter menu's: kept on the disc, left
  // out of this title (what names this title's menu stays here; #235, §338).
  // What the title shows is the disc's settings with its own over them, so
  // its own go over the disc's, and the disc's others stay (§383).
  if ($("#cm-to-disc")) $("#cm-to-disc").onclick = () => {
    if (!confirm(t("cm_to_disc_ask"))) return;
    commit((p) => {
      const x = find(p), spec = x.auto_chapter_menu === true ? {} : { ...x.auto_chapter_menu }, look = {}, own = {};
      for (const [k, v] of Object.entries(spec)) (CM_OWN_KEYS.includes(k) ? own : look)[k] = v;
      if (!Object.keys(look).length) return;
      p.disc.chapter_menu = { ...(p.disc.chapter_menu || {}), ...look };
      x.auto_chapter_menu = Object.keys(own).length ? own : true;
    });
  };
  // the generated menu as ordinary menus to edit one by one (#233, §368):
  // asked first, as they no longer follow the chapters; one Undo takes it back
  if ($("#cm-colours")) bindColourSet($("#cm-colours"), null, (k, v) => cmSet(k, v));
  if ($("#cm-convert")) $("#cm-convert").onclick = () => convertChapterMenu(ti.id);
  // (a picture chosen while a video plays behind it would never be seen; §458)
  if ($("#cm-bg")) $("#cm-bg").onchange = (e) => {
    const v = e.target.value === "__none__" ? undefined : e.target.value;
    if (v && cmo.background_video) { cmSet({ background: v, background_video: undefined, animated_thumbnails: undefined }); sayNote(t("bg_video_off")); } else cmSet("background", v);
  };
  if ($("#cm-bgc")) $("#cm-bgc").onchange = (e) => cmSet("background_color", e.target.value.toUpperCase());
  if ($("#cm-audio")) $("#cm-audio").onchange = (e) => cmSet("audio", e.target.value === "__none__" ? undefined : e.target.value);
  if ($("#cm-bgv")) $("#cm-bgv").onchange = (e) => cmSet("background_video", e.target.value === "__none__" ? undefined : e.target.value);
  // (labels on or off: no key for the disc's, else the title's own; §389)
  if ($("#cm-labels")) $("#cm-labels").onchange = (e) => commit((p) => {
    const x = find(p), spec = x.auto_chapter_menu === true ? {} : x.auto_chapter_menu;
    if (e.target.checked === ((p.disc.chapter_menu || {}).labels !== false)) delete spec.labels; else spec.labels = e.target.checked;
    x.auto_chapter_menu = Object.keys(spec).length ? spec : true;
  });
  if ($("#cm-anim")) $("#cm-anim").onchange = (e) => cmSet("animated_thumbnails", e.target.checked || undefined);
  el.querySelectorAll("[data-cm]").forEach((inp) => (inp.onchange = () => cmSet(inp.dataset.cm, inp.value.trim() || undefined)));
  // (a number in its range, or left empty for the default; DECISIONS
  // §157; one brought into it is said; a field with no max has no ceiling,
  // the check says what does not fit; §310)
  const lim = (inp) => [Number(inp.min), inp.max === "" ? undefined : Number(inp.max)];
  el.querySelectorAll("[data-cmn]").forEach((inp) => (inp.onchange = () => {
    const v = inp.value.trim() === "" ? undefined : Math.round(Number(inp.value.normalize("NFKC")));
    cmSet(inp.dataset.cmn, v === undefined ? undefined : clampSay(v, ...lim(inp), true, fieldName(inp)));
  }));
  // (a number with fractions in its range, or empty for the disc's or
  // the theme's; the layout's choices, the default left out; DECISIONS §181)
  el.querySelectorAll("[data-cmf]").forEach((inp) => (inp.onchange = () => {
    const v = inp.value.trim() === "" ? undefined : Number(inp.value.normalize("NFKC"));
    cmSet(inp.dataset.cmf, v === undefined ? undefined : clampSay(v, ...lim(inp), false, fieldName(inp)));
  }));
  el.querySelectorAll("[data-cms]").forEach((sel) => (sel.onchange = () => cmSet(sel.dataset.cms, sel.value === sel.dataset.default ? undefined : sel.value)));
  // (how the selected chapter is shown: the line is selection's, the frames
  // label_frame's; what is the disc's leaves no key; §393)
  if ($("#cm-selection")) $("#cm-selection").onchange = (e) => commit((p) => {
    const x = find(p), spec = x.auto_chapter_menu === true ? {} : x.auto_chapter_menu, d = p.disc.chapter_menu || {};
    const v = e.target.value, line = v === "line";
    if (line === (d.selection === "line")) delete spec.selection; else spec.selection = line ? "line" : "frame";
    if (!line && cmLabels) {
      // (Automatic is no key: label_frame has no value for it)
      if (v === "auto" || v === (d.label_frame || "auto")) delete spec.label_frame; else spec.label_frame = v;
    }
    x.auto_chapter_menu = Object.keys(spec).length ? spec : true;
  });
  // (the page number: spaces kept; {p} and {pages} and no other {...})
  el.querySelectorAll("[data-cmp]").forEach((inp) => (inp.onchange = () => {
    const v = inp.value;
    if (!pageFormatOk(v)) { refuseField(inp, t("cm_page_format_bad"), cmo.page_format ?? ""); return; }      // (§332)
    cmSet("page_format", v === "" ? undefined : v);
  }));
  const back = $("#cm-back");
  if (back) back.addEventListener("change", () => {
    commit((p) => {
      const x = find(p); let spec = x.auto_chapter_menu === true ? {} : x.auto_chapter_menu;
      if (back.value === "__none__") delete spec.back; else spec.back = back.value;
      x.auto_chapter_menu = Object.keys(spec).length ? spec : true;
    });
  });
  $("#ti-id").onchange = (e) => {
    const nid = e.target.value.trim(), bad = idProblem(nid, ti.id, P().titles.map((x) => x.id));
    if (bad) { refuseField(e.target, bad, ti.id); return; }      // (§332)
    if (nid === ti.id) { e.target.value = ti.id; return; }
    const old = ti.id;
    commit((p) => { renameRefs(p, "title", old, nid); find(p).id = nid; });
    renameState("title", old, nid); S.sel.id = nid; renderAll();
  };
  bindUops(el, find);
  bindOrder(el, "titles", ti.id);
  $("#del-title").onclick = () => deleteItem("title", ti.id);
}

// ---------------------------------------------------------------- menus
const curMenu = () => (P().menus || []).find((x) => x.id === S.sel.id);
async function addMenu() {
  const late = dialogLate();
  if (refuseAtLimit("menus", (P().menus || []).length)) return;
  let list = [];
  try { list = (await api("/api/templates")).templates; } catch (e) { list = []; }
  if (late()) return;
  openModal(`<h2>${t("new_menu")}</h2><div class="hint">${esc(t("template_hint"))}</div>
    <div class="template-list"><button class="template" data-template="">${esc(t("blank_menu"))}</button>
    ${list.map((x) => `<button class="template" data-template="${esc(x.id)}">${esc(x[LANG] || x.en)}</button>`).join("")}</div>
    <h3>${t("import_psd")}</h3><div class="hint">${esc(t("import_psd_hint"))}</div>
    ${mediaOf("design").length ? `<div class="row" style="margin-top:8px">${selectHtml("psd", mediaOf("design").map((x) => [x, x.replace(/^media\//, "")]), mediaOf("design")[0], 'id="psd-file"')}
      <button class="primary shrink" id="psd-go">${t("import")}</button></div>` : `<div class="hint">${esc(t("no_psd"))}</div>`}`);
  if ($("#psd-go")) $("#psd-go").onclick = () => {
    const path = $("#psd-file").value;
    const id = uniqueId(path.replace(/^.*\//, "").replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9_-]+/g, "_").toLowerCase() || "menu", allMenuIds());
    closeModal(); importPsd(path, id);
  };
  document.querySelectorAll("[data-template]").forEach((b) => (b.onclick = async () => {
    closeModal();
    const id = uniqueId(b.dataset.template || "menu", allMenuIds());
    if (!b.dataset.template) return addBlankMenu(id);
    const first = (P().menus || [])[0];
    let r;
    try { r = await api("/api/template", { method: "POST", body: { template: b.dataset.template, id, project: S.project, back: first ? `menu:${first.id}` : null } }); }
    catch (e) { alert(errText(e)); return; }
    commit((p) => { (p.menus = p.menus || []).push(r.menu); });
    select("menu", id);
  }));
}
async function importPsd(path, id) {
  openModal(`<h2>${t("import_psd")}</h2><p class="hint">${esc(t("importing"))}</p>`);
  const asked = askedNow();
  let r;
  try { r = await api("/api/import_psd", { method: "POST", body: { path, menu: id, project: S.project } }); }
  catch (e) { openModal(`<h2>${t("import_psd")}</h2><p>${esc(errText(e))}</p>`); return; }
  if (S.dir !== asked.dir) { sayNote(t("answer_other")); return; }
  S.media = r.media;
  commit((p) => {
    p.menus = p.menus || [];
    const i = p.menus.findIndex((x) => x.id === id);
    if (i >= 0) p.menus[i] = r.menu; else p.menus.push(r.menu);
  });
  S.preview = null;
  select("menu", id);
  openModal(`<h2>${t("import_psd")}</h2><p>${esc(t("imported_n", { n: r.menu.buttons.length }))}</p>
    ${r.notes.length ? `<ul class="issues">${r.notes.map((x) => `<li class="${x.level}">${esc(x.message)}</li>`).join("")}</ul>` : ""}
    <p class="hint">${esc(t("psd_actions_hint"))}</p>`);
}
function addBlankMenu(id) {
  const first = (P().titles || [])[0];
  commit((p) => {
    (p.menus = p.menus || []).push({ id, background_color: "#101820", texts: [{ text: "MY DISC", x: 80, y: 60, size: 48 }],
      buttons: [{ id: "play", label: "PLAY", x: 80, y: 200, action: first ? `title:${first.id}` : "stop" }] });
  });
  select("menu", id);
}
// ---------------------------------------------------------------- playlists
const curPlaylist = () => (P().playlists || []).find((x) => x.id === S.sel.id);
function addPlaylist() {
  if (refuseAtLimit("playlists", (P().playlists || []).length)) return;
  const id = uniqueId("playlist", (P().playlists || []).map((x) => x.id));
  const first = (P().titles || [])[0];
  if (!first) return;
  commit((p) => { (p.playlists = p.playlists || []).push({ id, name: id, items: [first.id] }); });
  select("playlist", id);
}
function parseItem(s) {
  const m = /^(.+?)(?::(\d+)(?:-(\d+))?)?$/.exec(s);
  return { tid: m[1], a: m[2] ? Number(m[2]) : 1, b: m[2] ? Number(m[3] || m[2]) : 0 };   // b 0 = to the end
}
function itemString(tid, a, b, n) {
  if (a <= 1 && (b === 0 || b >= n)) return tid;
  if (b === 0 || b >= n) return `${tid}:${a}-${n}`;
  return a === b ? `${tid}:${a}` : `${tid}:${a}-${b}`;
}
function renderPlaylist(m) {
  const pl = curPlaylist();
  if (!pl) return select("disc");
  const titles = P().titles || [];
  const ends = actionOptions({ forButton: false, includeChapters: true, allowPlayAll: true, allowLast: true });
  m.innerHTML = `<div class="card" style="max-width:760px"><h2>${esc(pl.name || pl.id)}</h2>
    <label class="field"><span>${t("name")}</span><input data-k="name" value="${esc(pl.name || "")}"></label>
    <h3>${t("items")}</h3>
    ${pl.items.map((s, i) => {
      const it = parseItem(s), ti = titles.find((x) => x.id === it.tid), n = ti ? chaptersOf(ti).length : 1;
      const chs = Array.from({ length: n }, (_, k) => [String(k + 1), String(k + 1)]);
      return `<div class="row" style="margin:6px 0" data-item="${i}" data-nobind>
        <span class="n shrink" style="width:22px">${i + 1}</span>
        ${selectHtml("tid", titles.map((x) => [x.id, x.name || x.id]), it.tid)}
        <label class="shrink">${t("from_chapter")} ${selectHtml("a", chs, String(it.a), 'class="shrink"')}</label>
        <label class="shrink">${t("to_chapter")} ${selectHtml("b", [["0", t("to_end")], ...chs], String(it.b && it.b < n ? it.b : 0), 'class="shrink"')}</label>
        <button class="small shrink" data-item-move="-1" ${i ? "" : "disabled"}>▲</button>
        <button class="small shrink" data-item-move="1" ${i + 1 < pl.items.length ? "" : "disabled"}>▼</button>
        <button class="small danger shrink" data-item-del ${pl.items.length > 1 ? "" : "disabled"}>✕</button></div>`;
    }).join("")}
    <button class="small" id="add-item" ${titles.length ? "" : "disabled"}>${t("add_item")}</button>
    <label class="field" style="margin-top:12px"><span>${t("playlist_order")}</span>${selectHtml("order", [["sequential", t("order_sequential")], ...["random", "shuffle"].map((o) => [o, isBD() ? t("order_" + o) : t("order_dvd", { o: t("order_" + o) })])], pl.order || "sequential")}<div class="hint">${esc(t("order_hint"))}</div></label>
    <label class="field"><span>${t("playlist_end")}</span>${selectHtml("end_action", ends, pl.end_action || "stop")}</label>
    <h3></h3><button class="danger" id="del-playlist">${t("delete")}</button></div>`;
  const find = (p) => p.playlists.find((x) => x.id === pl.id);
  bindFields(m, find, { onAfter: (p, key, val) => {
    if (key === "end_action" && val === "stop") delete find(p).end_action;
    if (key === "order" && val === "sequential") delete find(p).order;
  } });
  m.querySelectorAll("[data-item]").forEach((row) => {
    const i = Number(row.dataset.item);
    const save = () => commit((p) => {
      const tid = row.querySelector("[data-k=tid]").value, ti = p.titles.find((x) => x.id === tid);
      const n = ti ? chaptersOf(ti).length : 1;
      let a = Number(row.querySelector("[data-k=a]").value), b = Number(row.querySelector("[data-k=b]").value);
      if (tid !== parseItem(pl.items[i]).tid) { a = 1; b = 0; }
      if (a > n) a = 1;
      if (b && b < a) b = a;
      find(p).items[i] = itemString(tid, a, b > n ? 0 : b, n);
    });
    row.querySelectorAll("select").forEach((sel) => (sel.onchange = save));
    row.querySelectorAll("[data-item-move]").forEach((b) => (b.onclick = () => commit((p) => {
      const l = find(p).items, j = i + Number(b.dataset.itemMove); [l[i], l[j]] = [l[j], l[i]];
    })));
    row.querySelector("[data-item-del]").onclick = () => commit((p) => { find(p).items.splice(i, 1); });
  });
  dragReorder([...m.querySelectorAll("[data-item]")].map((el) => ({ el, at: Number(el.dataset.item) })),
    (a, b) => commit((p) => spliceMove(find(p).items, a, b)));
  // (a project with no title left, written by hand: nothing to add; §275)
  $("#add-item").onclick = () => { if (titles.length) commit((p) => { find(p).items.push(titles[0].id); }); };
  $("#del-playlist").onclick = () => deleteItem("playlist", pl.id);
}

function renderMenu(m) {
  const menu = curMenu();
  const gen = generatedMenus().find((g) => g.id === S.sel.id);
  if (!menu && !gen) return select("disc");
  const H = discH(), DW = displayW();
  const avail = Math.max(320, Math.min(m.clientWidth - 96, 1000));
  // zoom: fit the viewer, or a fixed size (100% = the menu as a TV shows it)
  const scale = S.menuZoom ? S.menuZoom : avail / DW, sx = DW / 720;
  const w = Math.round(DW * scale), h = Math.round(H * scale);
  if (gen) {
    const ti = P().titles.find((x) => x.id === gen.title);
    m.innerHTML = `<div class="card"><div class="hint" title="${esc(t("generated_menu", { t: ti?.name || gen.title }))}">${esc(t("generated_menu", { t: shortName(ti?.name || gen.title) }))}
      <button class="small" id="go-title">${t("cm_open_settings")}</button>${chapterPagesHtml(gen)}</div><div class="hint" id="cm-edit-tip">${esc(t("cm_edit_tip"))}</div></div>
      <div class="stage-wrap"><div class="stage" style="width:${w}px;height:${h}px" id="stage"></div></div>`;
    $("#go-title").onclick = () => chapterMenuSettings(gen.title);
    m.querySelectorAll("[data-cm-page]").forEach((b) => (b.onclick = () => select("menu", b.dataset.cmPage)));
    // (the picture there was stays until the new one is drawn)
    if (S.genShown?.id === gen.id) { $("#stage").innerHTML = `<img class="exact" src="${S.genShown.image}" alt="">`; drawChapterSpots(); }
    requestPreview(gen.id, null, true);
    return;
  }
  let bg = "";
  if (menu.background_video) bg = `<img class="bg" src="${adjustedUrl(menu.background_video, menu.background_adjust, 960, true)}" alt="">`;
  else if (menu.background) bg = `<img class="bg" src="${adjustedUrl(menu.background, menu.background_adjust, 960)}" alt="">`;
  const defSize = themed(menu, "font_size", 32), defColor = themed(menu, "text_color", "#FFFFFF"), hiColor = themed(menu, "highlight_color", "#FFD400");
  const styleOf = (x) => ({ font: x.font, outline: x.outline, outline_width: x.outline_width || 2, shadow: x.shadow, shadow_offset: x.shadow_offset || 3,
    bold: !!x.bold, italic: !!x.italic, tracking: x.letter_spacing || 0, kerning: x.kerning !== false });
  const els = [
    ...(menu.shapes || []).map((x, i) => ({ kind: "shape", i, x: x.x, y: x.y, w: x.w, h: x.h, color: x.color || "#00000080", ...turnOf(x) })),
    ...(menu.images || []).map((x, i) => ({ kind: "image", i, x: x.x, y: x.y, w: x.w, h: x.h, file: x.file, adjust: x.adjust, opacity: x.opacity ?? 1, ...turnOf(x) })),
    ...(menu.texts || []).map((x, i) => ({ kind: "text", i, x: x.x, y: x.y, size: x.size || defSize, color: x.color || defColor, label: x.text, align: x.align, ls: x.line_spacing || 0,
      boxW: x.width, boxH: x.height, vertical: !!x.vertical, under: !!x.underline, strike: !!x.strikethrough, ...styleOf(x), ...turnOf(x) })),
    ...(menu.buttons || []).map((b, i) => ({ kind: "button", i, x: b.x, y: b.y, size: b.size || defSize, color: b.color || defColor, label: b.label || "", image: b.image, width: b.width, hl: !b.label && !b.image ? b.highlight_image : null, ...styleOf(b), ...turnOf(b) })),
  ].filter((e) => !menu[KIND_LIST[e.kind]][e.i].hidden && onPage(menu, menu[KIND_LIST[e.kind]][e.i]));   // (switched off in Layers; another page)
  // selection: S.sels (all selected), S.element (the one the inspector shows)
  if (!S.element) S.sels = [];
  else if (!(S.sels || []).some((x) => x.kind === S.element.kind && x.i === S.element.i)) S.sels = [S.element];
  const isSel = (e) => S.sels.some((x) => x.kind === e.kind && x.i === e.i);
  const shownBtns = (menu.buttons || []).map((b, i) => i).filter((i) => onPage(menu, menu.buttons[i]));
  const defBtn = (menu.buttons || []).findIndex((b) => b.id === menu.default_button);
  const firstBtn = shownBtns.includes(defBtn) ? defBtn : (shownBtns[0] ?? 0);
  const pg = curPage(menu), npg = pagesOf(menu);
  for (const e of els) if (e.font) loadFont(e.font);
  const css = (e) => {
    let st = `left:${e.x * sx * scale}px;top:${e.y * scale}px;${turnCss(e.rot, e.flip)}`;
    if (e.kind === "shape") return st + `width:${e.w * sx * scale}px;height:${e.h * scale}px;background:${cssColor(e.color)}`;
    if (e.kind === "image") return st + `width:${e.w * sx * scale}px;height:${e.h * scale}px;opacity:${e.opacity}`;
    st += `font-size:${e.size * scale}px;color:${esc(e.kind === "button" && e.i === firstBtn ? hiColor : e.color)};`;
    const faced = (e.bold || e.italic) ? faceFile(e.font, e.bold, e.italic) : null;
    if (faced) { loadFont(faced); st += `font-family:${fontFamily(faced)},sans-serif;`; }
    else {
      if (e.font) st += `font-family:${fontFamily(e.font)},sans-serif;`;
      if (e.bold) st += "font-weight:bold;";
      if (e.italic) st += "font-style:italic;";
    }
    if (e.tracking) st += `letter-spacing:${e.tracking * scale}px;`;
    if (!e.kerning) st += "font-kerning:none;";
    if (e.align) st += `text-align:${e.align};`;
    if (e.ls) st += `line-height:calc(1em + ${e.ls * scale}px);`;
    // (laid out as the disc draws it, DECISIONS §103: columns right to left,
    // lines broken in a box with the strict Japanese rules)
    if (e.vertical) st += "writing-mode:vertical-rl;text-orientation:upright;";
    if (e.vertical ? e.boxH : e.boxW) st += (e.vertical ? `height:${e.boxH * scale}px;` : `width:${e.boxW * sx * scale}px;`) + "white-space:pre-wrap;line-break:strict;overflow-wrap:anywhere;";
    if (e.under || e.strike) st += `text-decoration-line:${[e.under ? "underline" : "", e.strike ? "line-through" : ""].join(" ").trim()};text-underline-position:right;`;
    const sh = [];
    if (e.outline) { const o = Math.max(1, e.outline_width * scale); for (const [dx, dy] of [[o, 0], [-o, 0], [0, o], [0, -o], [o, o], [-o, -o], [o, -o], [-o, o]]) sh.push(`${dx}px ${dy}px 0 ${cssColor(e.outline)}`); }
    if (e.shadow) sh.push(`${e.shadow_offset * scale}px ${e.shadow_offset * scale}px 0 ${cssColor(e.shadow)}`);
    if (sh.length) st += `text-shadow:${sh.join(",")};`;
    return st;
  };
  const tool = S.tool || "select";
  const zoomSel = selectHtml("zoom", [["fit", t("zoom_fit")], ["0.5", "50%"], ["1", "100%"], ["1.5", "150%"], ["2", "200%"], ["3", "300%"]], S.menuZoom ? String(S.menuZoom) : "fit", 'id="zoom" class="shrink" title="' + esc(t("zoom_hint")) + '"');
  m.innerHTML = `<div class="menu-viewer">
    <div class="viewer-main">
    ${S.psdChanged === menu.id ? `<div class="notice" id="psd-changed">${esc(t("psd_changed"))} <button class="small" id="psd-reimport">${t("reimport")}</button></div>` : ""}
    ${S.sels.length > 1 ? `<div class="stage-tools align-tools">${t("align")}:
      ${[["left", "⇤"], ["hcenter", "↔"], ["right", "⇥"], ["top", "⤒"], ["vcenter", "↕"], ["bottom", "⤓"]].map(([k, i]) => `<button class="small" data-align="${k}" title="${esc(t("align_" + k))}">${i}</button>`).join("")}
      ${S.sels.length > 2 ? `<button class="small" data-distribute="h" title="${esc(t("distribute_h"))}">⇹</button><button class="small" data-distribute="v" title="${esc(t("distribute_v"))}">⇳</button>` : ""}
      <span class="hint">${esc(t("n_selected", { n: S.sels.length }))}</span></div>` : ""}
    <div class="stage-wrap"><div class="stage" id="stage" tabindex="0" style="width:${w}px;height:${h}px;background:${esc(cssColor(themed(menu, "background_color", "#000000")))}">
      ${bg}
      ${S.showGuides === false ? "" : guidesHtml(menu, scale, sx, "uguide")}
      ${S.showSafe ? `<div class="safe" style="left:${w * 0.05}px;top:${h * 0.05}px;width:${w * 0.9}px;height:${h * 0.9}px"></div>` : ""}
      ${(menu.buttons || []).filter((b) => b.thumbnail && !b.hidden && onPage(menu, b)).map((b) => {
        const th = b.thumbnail, src = thumbSrc(b);
        // (its shape: CSS rounds or cuts it as the disc does)
        const mi = th.mask_image ? `url('${imgUrl("file", { path: th.mask_image })}')` : "";
        const shape = th.mask_image ? `-webkit-mask:${mi} 0 0/100% 100% no-repeat;mask:${mi} 0 0/100% 100% no-repeat;`
          : th.mask === "ellipse" ? "border-radius:50%;" : th.mask === "rounded" ? `border-radius:${Math.round(Math.min(th.w * sx, th.h) * 0.15 * scale)}px;` : "";
        return `<div class="thumb-pv" style="left:${th.x * sx * scale}px;top:${th.y * scale}px;width:${th.w * sx * scale}px;height:${th.h * scale}px;${shape}">${src ? `<img src="${src}" alt="" draggable="false">` : ""}</div>`;
      }).join("")}
      ${els.filter((e) => e.kind === "button" && menu.buttons[e.i].highlight_area).map((e) => {
        const a = menu.buttons[e.i].highlight_area, on = isSel(e) && S.sels.length === 1, hc = cssColor(hiColor);
        const lit = e.i === firstBtn ? (a.filled === false ? `border-color:${hc};border-style:solid;border-width:${Math.max(1, 3 * scale)}px;` : `background:${hc};opacity:.45;`) : "";
        return `<div class="hl-area ${a.form === "ellipse" ? "ellipse" : ""} ${on ? "on" : ""}" data-hl="${e.i}" title="${esc(t("hl_drawn"))}"
          style="left:${a.x * sx * scale}px;top:${a.y * scale}px;width:${a.w * sx * scale}px;height:${a.h * scale}px;${lit}">${on ? `<span class="hl-grip"></span>` : ""}</div>`;
      }).join("")}
      ${els.map((e) => `<div class="el ${e.kind} ${isSel(e) ? "selected" : ""} ${e.kind === "button" && e.i === firstBtn ? "highlight" : ""}"
          data-kind="${e.kind}" data-i="${e.i}" style="${css(e)}">${e.kind === "shape" ? "" : e.kind === "image"
            ? `<img src="${adjustedUrl(e.file, e.adjust, 720)}" alt="" draggable="false" style="display:block;width:100%;height:100%">`
            : e.hl
            ? `<img class="area" src="${imgUrl("file", { path: e.hl })}" alt="" draggable="false" style="display:block;width:${(e.width || 160) * sx * scale}px;${e.i === firstBtn ? `filter:drop-shadow(0 0 0 ${esc(cssColor(hiColor))});opacity:.9` : "opacity:.35"}">`
            : e.image
            ? `<img src="${imgUrl("file", { path: e.image })}" alt="${esc(e.label)}" draggable="false" style="display:block;width:${(e.width || 160) * sx * scale}px${e.i === firstBtn ? `;outline:2px solid ${esc(cssColor(hiColor))}` : ""}">`
            : esc(e.label)}</div>`).join("")}
      <div class="guide gx" hidden></div><div class="guide gy" hidden></div>
      ${S.showGuides === false ? "" : guidesHtml(menu, scale, sx, "uline")}
    </div></div>
    <div class="viewer-bar">
      <span class="seg pages" title="${esc(t("pages_hint"))}"><span class="seg-label">${t("pages")}</span>${Array.from({ length: npg }, (_, i) => `<button class="small ${pg === i + 1 ? "on" : ""}" data-page="${i + 1}">${i + 1}</button>`).join("")}<button class="small" id="add-page" title="${esc(t("cmd_add_page"))}">+</button></span>
      ${zoomSel}
      <label title="${esc(t("safe_hint"))}"><input type="checkbox" id="safe" ${S.showSafe ? "checked" : ""}> ${t("safe_area")}</label>
      <label title="${esc(t("routing_hint"))}"><input type="checkbox" id="routing" ${S.showRouting ? "checked" : ""}> ${t("routing")}</label>
      <label><input type="checkbox" id="snap" ${S.snap === false ? "" : "checked"}> ${t("snap")}</label>
      <label title="${esc(t("guide_hint"))}"><input type="checkbox" id="show-guides" ${S.showGuides === false ? "" : "checked"}> ${t("guides")}</label>
      <button class="small" id="new-guide" title="${esc(t("cmd_new_guide"))}">${t("new_guide")}</button>
      <span class="seg" title="${esc(t("subpictures_hint"))}"><span class="seg-label">${t("subpictures")}</span>${[["normal", "sp_normal"], ["highlight", "sp_selected"], ["select", "sp_activated"]].map(([k, l]) => `<button class="small ${S.spView === k ? "on" : ""}" data-sp="${k}">${t(l)}</button>`).join("")}</span>
      <span class="spacer"></span>
      <button id="exact" class="small ${S.preview && !S.spView || S.previewBusy ? "" : "primary"}">${esc(exactLabel())}</button>
    </div>
    <div class="hint" style="text-align:center;margin-top:6px">${w}×${h} · 720×${H} ${esc(t(isBD() ? "menu_px_bd" : "menu_px"))} · ${esc(P().disc.aspect)} · ${esc(t("stage_keys"))}</div>
    <div class="hint" style="text-align:center">${esc(t("link_hint"))}</div>
    </div></div>`;
  if ($("#psd-reimport")) $("#psd-reimport").onclick = () => { S.psdChanged = null; importPsd(menu.psd, menu.id); };
  m.querySelectorAll("[data-page]").forEach((b) => (b.onclick = () => showPage(menu, Number(b.dataset.page))));
  $("#add-page").onclick = addPage;
  const stage = $("#stage");
  // the selected button's drawn highlight: drag it to move it, its corner to resize it
  stage.querySelectorAll(".hl-area.on").forEach((node) => node.addEventListener("pointerdown", (ev) => {
    if (secondaryClick(ev)) return;
    ev.preventDefault(); ev.stopPropagation();
    const i = Number(node.dataset.hl), a0 = { ...menu.buttons[i].highlight_area };
    const grip = ev.target.classList.contains("hl-grip"), x0 = ev.clientX, y0 = ev.clientY;
    let a = a0;
    node.setPointerCapture(ev.pointerId);
    const move = (e2) => {
      const dx = Math.round((e2.clientX - x0) / scale / sx), dy = Math.round((e2.clientY - y0) / scale);
      a = grip ? { ...a0, w: Math.max(4, Math.min(720 - a0.x, a0.w + dx)), h: Math.max(4, Math.min(H - a0.y, a0.h + dy)) }
        : { ...a0, x: Math.max(0, Math.min(720 - a0.w, a0.x + dx)), y: Math.max(0, Math.min(H - a0.h, a0.y + dy)) };
      Object.assign(node.style, { left: a.x * sx * scale + "px", top: a.y * scale + "px", width: a.w * sx * scale + "px", height: a.h * scale + "px" });
    };
    const up = () => {
      node.removeEventListener("pointermove", move); node.removeEventListener("pointerup", up);
      if (a !== a0) commit((p) => Object.assign(p.menus.find((x) => x.id === menu.id).buttons[i].highlight_area, { x: a.x, y: a.y, w: a.w, h: a.h }));
    };
    node.addEventListener("pointermove", move); node.addEventListener("pointerup", up);
  }));
  const nodeOf = (k) => stage.querySelector(`.el[data-kind="${k.kind}"][data-i="${k.i}"]`);
  // element boxes on the 720-wide grid (texts measured from the page)
  const box = (k) => {
    const n = nodeOf(k), e = els.find((x) => x.kind === k.kind && x.i === k.i);
    const sized = e.kind === "shape" || e.kind === "image";
    const bw = sized ? e.w : n.offsetWidth / scale / sx, bh = sized ? e.h : n.offsetHeight / scale;
    return { x: e.x, y: e.y, w: bw, h: bh };
  };
  const listOf = elementList;
  // double-click a text or a button's words to type them in place; Esc (or a click elsewhere)
  // ends it, as in the classic apps
  stage.addEventListener("dblclick", (ev) => {
    const node = ev.target.closest?.(".el[data-kind]");
    if (!node || tool !== "select" || node.isContentEditable) return;
    const k = { kind: node.dataset.kind, i: Number(node.dataset.i) }, e = els.find((x) => x.kind === k.kind && x.i === k.i);
    if (!e || !(k.kind === "text" || (k.kind === "button" && !e.image && !e.hl))) return;
    ev.preventDefault();
    const was = e.label;
    // (an engine without "plaintext-only" refuses it with an error: plain
    // "true" then, the words still read back as text; §273)
    try { node.contentEditable = "plaintext-only"; } catch (e2) { node.contentEditable = "true"; }
    node.classList.add("editing"); node.focus();
    getSelection().selectAllChildren(node);
    node.onkeydown = (e2) => {
      e2.stopPropagation();
      // (not while a Japanese input method is still turning the keys into words)
      if (imeComposing(e2)) return;
      if (e2.key === "Escape" || (e2.key === "Enter" && k.kind === "button")) { e2.preventDefault(); node.blur(); }
    };
    node.onblur = () => {
      node.onblur = node.onkeydown = null; node.contentEditable = "false"; node.classList.remove("editing");
      const v = node.innerText.replace(/\n+$/, "");
      if (v === was || !v.trim()) { renderMain(); return; }
      commit((p) => { const it = listOf(p.menus.find((x) => x.id === menu.id), k.kind)[k.i]; if (k.kind === "text") it.text = v; else it.label = v; });
    };
  });
  stage.querySelectorAll(".el").forEach((node) => {
    node.addEventListener("pointerdown", (ev) => {
      if (node.isContentEditable) return;      // (typing in it: the caret, not a drag)
      ev.preventDefault();
      stage.focus();
      const k = { kind: node.dataset.kind, i: Number(node.dataset.i) };
      if (secondaryClick(ev)) return;          // (its shortcut menu selects it)
      // Shift / ⌘ / Ctrl-click adds it to the selection, or takes it out if it was in (on a click,
      // not a drag); a drag moves the selection, Shift-drag in a straight line, as in the classic apps
      const add = addsToSelection(ev), unpick = add && isSel(k);
      const changedSel = !isSel(k);          // (the align bar and the resize handles follow the selection)
      if (!isSel(k)) S.sels = add ? [...S.sels, k] : [k];
      S.element = k;
      if (S.selectedMedia) { S.selectedMedia = null; renderSidebar(); }   // (Delete is for the element now)
      stage.querySelectorAll(".el.selected").forEach((n) => n.classList.remove("selected"));
      S.sels.forEach((x) => nodeOf(x)?.classList.add("selected"));
      renderInspector();
      if (tool === "rotate") return rotateDrag(ev, node, menu, S.sels.map((x) => ({ k: x, node: nodeOf(x) })));
      // drag every selected element; snap the grabbed one to the others' edges / centres
      const group = S.sels.map((x) => ({ k: x, b: box(x), node: nodeOf(x) }));
      const me = group.find((g) => g.k.kind === k.kind && g.k.i === k.i).b;
      const others = els.filter((e) => !isSel(e)).map((e) => box(e));
      // snap lines: the other objects and the safe area (Snap), the guides (Snap to guides)
      const objs = S.snap !== false, gd = S.snapGuides !== false ? (menu.guides || {}) : {};
      const vx = [...(objs ? [0, 360, 720, 36, 684, ...others.flatMap((o) => [o.x, o.x + o.w / 2, o.x + o.w])] : []), ...(gd.vertical || [])];
      const vy = [...(objs ? [0, H / 2, H, H * 0.05, H * 0.95, ...others.flatMap((o) => [o.y, o.y + o.h / 2, o.y + o.h])] : []), ...(gd.horizontal || [])];
      const gx = stage.querySelector(".gx"), gy = stage.querySelector(".gy");
      const startX = ev.clientX, startY = ev.clientY;
      // Alt (⌥)-drag leaves the objects where they are and drops copies, as in the classic apps
      const copy = ev.altKey;
      if (copy) stage.style.cursor = "copy";
      let dx = 0, dy = 0;
      node.setPointerCapture(ev.pointerId);
      const snapTo = (pos, size, lines) => {
        let best = null;
        for (const [off] of [[0], [size / 2], [size]]) for (const l of lines) {
          const d = l - (pos + off);
          if (Math.abs(d) <= 6 && (!best || Math.abs(d) < Math.abs(best.d))) best = { d, l };
        }
        return best;
      };
      const move = (e2) => {
        dx = Math.round((e2.clientX - startX) / scale / sx); dy = Math.round((e2.clientY - startY) / scale);
        let freeX = true, freeY = true;
        if (e2.shiftKey) {                    // Shift: across, down or at 45° only (snapping only along the line)
          const len = Math.hypot(dx * sx, dy), a = Math.round(Math.atan2(dy, dx * sx) / (Math.PI / 4)) * (Math.PI / 4);
          dx = Math.round(len * Math.cos(a) / sx); dy = Math.round(len * Math.sin(a));
          freeX = !dy; freeY = !dx;
        }
        gx.hidden = gy.hidden = true;
        if (!modKey(e2)) {                    // (⌘ / Ctrl held: no snapping)
          const sxp = freeX && snapTo(me.x + dx, me.w, vx), syp = freeY && snapTo(me.y + dy, me.h, vy);
          if (sxp) { dx += Math.round(sxp.d); gx.hidden = false; gx.style.left = sxp.l * sx * scale + "px"; }
          if (syp) { dy += Math.round(syp.d); gy.hidden = false; gy.style.top = syp.l * scale + "px"; }
        }
        for (const g of group) {
          const nx = Math.max(0, Math.min(719, g.b.x + dx)), ny = Math.max(0, Math.min(H - 1, g.b.y + dy));
          g.node.style.left = nx * sx * scale + "px"; g.node.style.top = ny * scale + "px";
        }
      };
      const up = () => {
        node.removeEventListener("pointermove", move); node.removeEventListener("pointerup", up);
        gx.hidden = gy.hidden = true; stage.style.cursor = "";
        if (copy && (dx || dy)) return commit((p) => {
          const mm = p.menus.find((x) => x.id === menu.id), added = [];
          for (const g of group) {
            const list = listOf(mm, g.k.kind), it = list[g.k.i], c = JSON.parse(JSON.stringify(it));
            c.x = Math.max(0, Math.min(719, Math.round(g.b.x + dx))); c.y = Math.max(0, Math.min(H - 1, Math.round(g.b.y + dy)));
            moveArea(c, it.x, it.y);
            if (g.k.kind === "button") { c.id = uniqueId(c.id.replace(/\d+$/, "") || "button", mm.buttons.map((b) => b.id)); delete c.nav; }
            list.push(c); added.push({ kind: g.k.kind, i: list.length - 1 });
          }
          S.sels = added; S.element = added[added.length - 1];
        });
        if (!dx && !dy && unpick) {
          S.sels = S.sels.filter((x) => !(x.kind === k.kind && x.i === k.i)); S.element = S.sels[S.sels.length - 1] || null;
          renderMain(); renderInspector(); return;
        }
        if (!dx && !dy && !add && S.sels.length > 1) { S.sels = [k]; S.element = k; renderMain(); renderInspector(); return; }
        if (!dx && !dy && changedSel) { renderMain(); return; }
        if (dx || dy) commit((p) => {
          const mm = p.menus.find((x) => x.id === menu.id);
          for (const g of group) {
            const it = listOf(mm, g.k.kind)[g.k.i];
            const ox = it.x, oy = it.y;
            it.x = Math.max(0, Math.min(719, Math.round(g.b.x + dx))); it.y = Math.max(0, Math.min(H - 1, Math.round(g.b.y + dy)));
            moveArea(it, ox, oy);
          }
        });
      };
      node.addEventListener("pointermove", move); node.addEventListener("pointerup", up);
    });
  });
  // a single selected object gets handles: drag one to resize it, with Shift keeping its
  // proportions and Alt (⌥) from its centre, as in the classic apps. A text or a button is
  // scaled by its corners only: its type size (a picture button: its width) follows
  const one = S.sels.length === 1 ? els.find((e) => e.kind === S.sels[0].kind && e.i === S.sels[0].i) : null;
  if (one && !one.rot && tool === "select" && nodeOf(one)) {
    const node = nodeOf(one), rz = document.createElement("div"), sized = one.kind === "shape" || one.kind === "image";
    const bx = box(one);
    rz.className = "rz";
    Object.assign(rz.style, { left: bx.x * sx * scale + "px", top: bx.y * scale + "px", width: bx.w * sx * scale + "px", height: bx.h * scale + "px" });
    rz.innerHTML = (sized ? ["nw", "n", "ne", "e", "se", "s", "sw", "w"] : ["nw", "ne", "se", "sw"]).map((h) => `<span class="rz-h" data-h="${h}"></span>`).join("");
    stage.appendChild(rz);
    rz.querySelectorAll(".rz-h").forEach((hd) => hd.addEventListener("pointerdown", (ev) => {
      if (secondaryClick(ev)) return;
      ev.preventDefault(); ev.stopPropagation();
      const h = hd.dataset.h, b0 = { ...bx }, x0 = ev.clientX, y0 = ev.clientY;
      const sxDir = h.includes("w") ? -1 : h.includes("e") ? 1 : 0, syDir = h.includes("n") ? -1 : h.includes("s") ? 1 : 0;
      let b = b0;
      hd.setPointerCapture(ev.pointerId);
      hd.onpointermove = (e2) => {
        const dx = (e2.clientX - x0) / scale / sx, dy = (e2.clientY - y0) / scale, k = e2.altKey ? 2 : 1;
        let w = b0.w + sxDir * dx * k, hh = b0.h + syDir * dy * k;
        if (e2.shiftKey || !sized) {          // keep the proportions (from the side dragged most)
          const f = !sxDir ? hh / b0.h : !syDir ? w / b0.w : Math.max(w / b0.w, hh / b0.h);
          w = b0.w * f; hh = b0.h * f;
        }
        w = Math.max(2, Math.round(w)); hh = Math.max(2, Math.round(hh));
        // the opposite side stays put, or with Alt the centre
        const x = e2.altKey || (!sxDir && e2.shiftKey) ? b0.x + (b0.w - w) / 2 : sxDir < 0 ? b0.x + b0.w - w : b0.x;
        const y = e2.altKey || (!syDir && e2.shiftKey) ? b0.y + (b0.h - hh) / 2 : syDir < 0 ? b0.y + b0.h - hh : b0.y;
        b = { x: Math.round(x), y: Math.round(y), w, h: hh };
        Object.assign(rz.style, { left: b.x * sx * scale + "px", top: b.y * scale + "px", width: b.w * sx * scale + "px", height: b.h * scale + "px" });
        if (sized) Object.assign(node.style, { left: b.x * sx * scale + "px", top: b.y * scale + "px", width: b.w * sx * scale + "px", height: b.h * scale + "px" });
        else Object.assign(node.style, { left: b.x * sx * scale + "px", top: b.y * scale + "px", transformOrigin: "0 0", transform: `scale(${b.w / b0.w})` });
      };
      hd.onpointerup = () => {
        hd.onpointermove = hd.onpointerup = null;
        if (b === b0) return;
        commit((p) => {
          const it = listOf(p.menus.find((x) => x.id === menu.id), one.kind)[one.i];
          if (sized) return Object.assign(it, b);
          const f = b.w / b0.w;
          it.x = b.x; it.y = b.y;
          if (one.kind === "button" && (one.image || one.hl)) it.width = Math.max(8, Math.round((one.width || 160) * f));
          else it.size = Math.max(8, Math.round(one.size * f));
        });
      };
    }));
  }
  stage.addEventListener("pointerdown", (ev) => {
    if (secondaryClick(ev)) return;
    const empty = ev.target === stage || ev.target.classList.contains("bg");
    const r = stage.getBoundingClientRect();
    const px = Math.round((ev.clientX - r.left) / scale / sx), py = Math.round((ev.clientY - r.top) / scale);
    if ((S.tool || "select") === "zoom") {
      const steps = [0.5, 1, 1.5, 2, 3], cur = S.menuZoom || scale;
      S.menuZoom = ev.altKey ? (steps.filter((z) => z < cur - 0.01).pop() || 0.5) : (steps.find((z) => z > cur + 0.01) || 3);
      renderMain();
      return;
    }
    if (S.tool === "text" && empty) {
      S.tool = "select";                    // one text per click, as with a text tool
      commit((p) => {
        const mm = p.menus.find((x) => x.id === menu.id);
        (mm.texts = mm.texts || []).push({ text: "TEXT", x: Math.max(0, Math.min(700, px)), y: Math.max(0, Math.min(H - 20, py)), ...newOnPage(menu) });
        S.element = { kind: "text", i: mm.texts.length - 1 }; S.sels = [S.element];
      });
      setTimeout(() => { const f = $("#inspector [data-k=text]"); if (f) { f.focus(); f.select?.(); } }, 0);
      return;
    }
    if (!empty) return;
    // drag a box around objects to select them (Shift / ⌘ / Ctrl: add to the selection); a click clears it
    ev.preventDefault();                  // (not the browser's own drag of the background picture)
    const add = addsToSelection(ev), before = add ? [...S.sels] : [];
    const mq = document.createElement("div"), x0 = ev.clientX, y0 = ev.clientY;
    mq.className = "marquee"; stage.appendChild(mq);
    let moved = false;
    stage.setPointerCapture(ev.pointerId);
    const rect = (e2) => ({ l: Math.min(x0, e2.clientX), t: Math.min(y0, e2.clientY), r: Math.max(x0, e2.clientX), b: Math.max(y0, e2.clientY) });
    const mv = (e2) => {
      const q = rect(e2);
      moved = moved || Math.hypot(e2.clientX - x0, e2.clientY - y0) > 3;
      Object.assign(mq.style, { left: q.l - r.left + "px", top: q.t - r.top + "px", width: q.r - q.l + "px", height: q.b - q.t + "px" });
    };
    const upm = (e2) => {
      stage.removeEventListener("pointermove", mv); stage.removeEventListener("pointerup", upm);
      mq.remove();
      if (!moved) { if (!add) { S.element = null; S.sels = []; renderMain(); renderInspector(); } return; }
      const q = rect(e2), g = { x0: (q.l - r.left) / scale / sx, x1: (q.r - r.left) / scale / sx, y0: (q.t - r.top) / scale, y1: (q.b - r.top) / scale };
      const hits = els.filter((e) => { const b = box(e); return b.x < g.x1 && b.x + b.w > g.x0 && b.y < g.y1 && b.y + b.h > g.y0; })
        .filter((e) => !before.some((x) => x.kind === e.kind && x.i === e.i)).map((e) => ({ kind: e.kind, i: e.i }));
      S.sels = [...before, ...hits]; S.element = S.sels[S.sels.length - 1] || null;
      renderMain(); renderInspector();
    };
    stage.addEventListener("pointermove", mv); stage.addEventListener("pointerup", upm);
  });
  // align / distribute the selection (also Object > Align and Distribute)
  const arrange = (fn) => commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    const items = S.sels.map((k) => ({ k, b: box(k), it: listOf(mm, k.kind)[k.i] }));
    const was = items.map((x) => [x.it.x, x.it.y]);
    fn(items);
    items.forEach((x, j) => { x.it.x = Math.max(0, Math.min(719, Math.round(x.it.x))); x.it.y = Math.max(0, Math.min(H - 1, Math.round(x.it.y))); moveArea(x.it, ...was[j]); });
  });
  S.stageOps = {
    menu: menu.id,
    align: (a) => arrange((items) => alignItems(items, a, H)),
    distribute: (d) => arrange((items) => distributeItems(items, d === "h")),
  };
  m.querySelectorAll("[data-align]").forEach((b) => (b.onclick = () => S.stageOps.align(b.dataset.align)));
  m.querySelectorAll("[data-distribute]").forEach((b) => (b.onclick = () => S.stageOps.distribute(b.dataset.distribute)));
  $("#safe").onchange = (e) => { S.showSafe = e.target.checked; renderMain(); };
  $("#snap").onchange = (e) => { S.snap = e.target.checked; };
  $("#show-guides").onchange = (e) => { S.showGuides = e.target.checked; renderMain(); };
  $("#new-guide").onclick = newGuideBox;
  bindGuides(stage, menu, scale, sx);
  $("#routing").onchange = (e) => { S.showRouting = e.target.checked; renderMain(); };
  if (S.showRouting) drawRouting(stage, menu, scale, sx);
  bindLinkDrop(stage, menu, scale, sx);
  $("#zoom").onchange = (e) => { S.menuZoom = e.target.value === "fit" ? null : Number(e.target.value); renderMain(); };
  m.querySelectorAll("[data-sp]").forEach((b) => (b.onclick = () => {
    if (S.spView === b.dataset.sp) { S.spView = null; S.preview = null; renderMain(); return; }
    S.spView = b.dataset.sp; S.preview = null;
    requestPreview(pageId(menu), null, false, { every: true, state: b.dataset.sp });
    renderMain();
  }));
  $("#exact").onclick = () => { if (S.previewBusy) return stopPreview(); S.spView = null; if (S.preview) { S.preview = null; renderMain(); } else requestPreview(pageId(menu), S.element && S.element.kind === "button" ? menu.buttons[S.element.i].id : null); };
  if (S.preview && S.previewFor === pageId(menu)) drawPreview();
  stage.classList.toggle("tool-text", tool === "text");
  stage.classList.toggle("tool-zoom", tool === "zoom");
  stage.classList.toggle("tool-rotate", tool === "rotate");
  checkOverlaps(stage, menu, scale, sx);
}
// -- rotate and flip --------------------------------------------------------------
// An object's rotation (degrees clockwise about its centre) and flip (made
// first) as the project keeps them; the stage shows them with a CSS
// transform, the disc renderer draws them the same way.
const turnOf = (x) => ({ rot: Number(x.rotate) || 0, flip: x.flip || null });
const flipBits = (f) => ({ h: f === "horizontal" || f === "both", v: f === "vertical" || f === "both" });
const flipName = (h, v) => (h && v ? "both" : h ? "horizontal" : v ? "vertical" : null);
function turnCss(rot, flip) {
  if (!rot && !flip) return "";
  const b = flipBits(flip);
  return `transform:rotate(${rot}deg) scale(${b.h ? -1 : 1},${b.v ? -1 : 1});transform-origin:50% 50%;`;
}
function setTurn(o, rot, flip) {
  const r = Math.round(((Number(rot) % 360) + 360) % 360 * 10) / 10;
  if (r) o.rotate = r; else delete o.rotate;
  if (flip) o.flip = flip; else delete o.flip;
}
// Object > Rotate: turn every selected object by `deg`
function turnElements(deg) {
  const ks = selElements(), id = S.sel.id;
  commit((p) => {
    const mm = p.menus.find((x) => x.id === id);
    for (const k of ks) { const o = elementList(mm, k.kind)[k.i]; setTurn(o, (Number(o.rotate) || 0) + deg, o.flip); }
  });
}
// Object > Flip: mirrored on the screen's axis; as the flip is made before
// the turn, a turned object flipped this way also turns the other way
function flipElements(axis) {
  const ks = selElements(), id = S.sel.id;
  commit((p) => {
    const mm = p.menus.find((x) => x.id === id);
    for (const k of ks) {
      const o = elementList(mm, k.kind)[k.i], b = flipBits(o.flip);
      b[axis] = !b[axis];
      setTurn(o, -(Number(o.rotate) || 0), flipName(b.h, b.v));
    }
  });
}
// the Rotate tool: drag around the objects' centres (Shift: 45° steps)
function rotateDrag(ev, node, menu, group) {
  const r = node.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  const angle = (e) => Math.atan2(e.clientY - cy, e.clientX - cx) * 180 / Math.PI;
  const start = angle(ev), list = (k) => elementList(menu, k.kind)[k.i];
  const base = group.map((g) => ({ ...g, rot: Number(list(g.k).rotate) || 0, flip: list(g.k).flip }));
  let delta = 0;
  node.setPointerCapture(ev.pointerId);
  const move = (e) => {
    delta = angle(e) - start;
    for (const g of base) {
      let a = g.rot + delta;
      if (e.shiftKey) a = Math.round(a / 45) * 45;
      g.now = a;
      const keep = g.node.style.cssText.replace(/transform[^;]*;/g, "");
      g.node.style.cssText = keep + turnCss(a, g.flip);
    }
  };
  const up = () => {
    node.removeEventListener("pointermove", move); node.removeEventListener("pointerup", up);
    if (!delta) return;
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      for (const g of base) { const o = elementList(mm, g.k.kind)[g.k.i]; setTurn(o, g.now ?? g.rot, o.flip); }
    });
  };
  node.addEventListener("pointermove", move); node.addEventListener("pointerup", up);
}
// an object coming in (animate): pictures move, grow and fade in; texts move and fade in
function animateHtml(it, kind) {
  const a = it.animate;
  return `<h3>${t("animate")}</h3><div data-nobind data-animate>
    <label class="field"><span></span><label><input type="checkbox" data-anim-on ${a ? "checked" : ""}> ${t("anim_on")}</label></label>
    ${a ? `<label class="field"><span></span><label><input type="checkbox" data-anim-keys ${a.keys ? "checked" : ""}> ${t("anim_keys")}</label></label>` : ""}
    ${a && a.keys ? `<label class="field"><span>${t("anim_keys_list")}</span><textarea data-anim="keys" rows="${Math.min(8, a.keys.length + 1)}" class="mono">${esc(a.keys.map((k) => [k.t ?? 0, k.dx ?? 0, k.dy ?? 0, k.opacity ?? 1].join(" ")).join("\n"))}</textarea><div class="hint">${esc(t("anim_keys_hint"))}</div></label>` : ""}
    ${a && !a.keys ? `<div class="grid2">
      <label class="field"><span>${t("anim_start")}</span><input type="number" data-anim="start" min="0" max="1800" step="0.1" value="${a.start ?? 0}"></label>
      <label class="field"><span>${t("anim_duration")}</span><input type="number" data-anim="duration" min="0.1" max="1800" step="0.1" value="${a.duration ?? 1}"></label>
      <label class="field"><span>${t("anim_dx")}</span><input type="number" data-anim="dx" min="-1920" max="1920" value="${a.dx ?? 0}"></label>
      <label class="field"><span>${t("anim_dy")}</span><input type="number" data-anim="dy" min="-1080" max="1080" value="${a.dy ?? 0}"></label>
      ${kind === "image" ? `<label class="field"><span>${t("anim_scale")}</span><input type="number" data-anim="scale" min="0.01" max="100" step="any" value="${+((a.scale ?? 1) * 100).toFixed(2)}"></label>` : ""}
      <label class="field"><span></span><label><input type="checkbox" data-anim="fade" ${a.fade ? "checked" : ""}> ${t("anim_fade")}</label></label>
    </div><div class="hint">${esc(t("anim_hint"))}</div>` : ""}</div>`;
}
function bindAnimate(el, find) {
  const box = el.querySelector("[data-animate]");
  if (!box) return;
  box.querySelector("[data-anim-on]").onchange = (e) => commit((p) => {
    const o = find(p);
    if (e.target.checked) o.animate = { start: 0, duration: 1, dy: 40, fade: true }; else delete o.animate;
  });
  const keysBox = box.querySelector("[data-anim-keys]");
  if (keysBox) keysBox.onchange = (e) => commit((p) => {
    const o = find(p), a = o.animate;
    // (from coming in to key frames and back: where it starts, and where it rests)
    if (e.target.checked) o.animate = { keys: [{ t: a.start ?? 0, dx: a.dx ?? 0, dy: a.dy ?? 0, opacity: a.fade ? 0 : 1 }, { t: (a.start ?? 0) + (a.duration ?? 1) }] };
    else { const k = a.keys[0]; o.animate = { start: k.t, duration: Math.max(0.1, a.keys[a.keys.length - 1].t - k.t), dx: k.dx || 0, dy: k.dy || 0, fade: (k.opacity ?? 1) < 1 }; }
  });
  box.querySelectorAll("[data-anim]").forEach((inp) => (inp.onchange = () => commit((p) => {
    const a = find(p).animate, k = inp.dataset.anim;
    if (k === "keys") {
      // one key frame a line: time, x away, y away, opacity (0 to 1)
      const inRange = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
      const keys = [];
      for (const line of inp.value.split("\n")) {
        const v = line.trim().split(/[\s,]+/).map(Number);
        if (!line.trim() || v.some((n) => Number.isNaN(n))) continue;
        const key = { t: inRange(v[0], 0, 1800) };
        if (v[1]) key.dx = Math.round(inRange(v[1], -1920, 1920));
        if (v[2]) key.dy = Math.round(inRange(v[2], -1080, 1080));
        if (v.length > 3 && v[3] !== 1) key.opacity = inRange(v[3], 0, 1);
        keys.push(key);
      }
      keys.sort((x, y) => x.t - y.t);
      // (98 at most: ffmpeg's expressions nest a level a key; said; §310)
      if (keys.length > 98) { sayRange(t("anim_keys_list"), keys.length, 2, 98, 98); keys.length = 98; }
      if (keys.length >= 2 && keys.every((x, i) => !i || x.t > keys[i - 1].t)) a.keys = keys;
      return;
    }
    if (k === "fade") { if (inp.checked) a.fade = true; else delete a.fade; return; }
    const raw = Number(inp.value);
    if (inp.value === "" || Number.isNaN(raw)) return;
    // (what the project takes, said when brought into it: a start 0 to
    // 1800 s, a length 0.1 to 1800 s, a picture from 0.01 % of its size; §310)
    const [lo, hi] = { start: [0, 1800], duration: [0.1, 1800], dx: [-1920, 1920], dy: [-1080, 1080], scale: [0.01, 100] }[k] || [-Infinity, Infinity];
    const v = clampSay(raw, lo, hi, k === "dx" || k === "dy", fieldName(inp));
    if (k === "scale") { if (v >= 100) delete a.scale; else a.scale = v / 100; return; }
    if ((k === "dx" || k === "dy") && !v) delete a[k]; else a[k] = v;
  })));
}
function transformHtml(it, kind) {
  return `<h3>${t("transform")}</h3><div class="grid2" data-nobind>
    <label class="field"><span>${t("rotation")}</span><input type="number" id="tf-rot" min="-360" max="360" step="1" value="${Number(it.rotate) || 0}"></label>
    <label class="field"><span>${t("flip")}</span>${selectHtml("tf-flip", [["__none__", t("flip_none")], ["horizontal", t("flip_horizontal")], ["vertical", t("flip_vertical")], ["both", t("flip_both")]], it.flip || "__none__", 'id="tf-flip"')}</label>
  </div>${kind === "button" && it.thumbnail ? `<div class="hint">${esc(t("transform_thumb_hint"))}</div>` : ""}`;
}
function bindTransform(el, get) {
  const set = () => commit((p) => { const f = $("#tf-flip").value; setTurn(get(p), $("#tf-rot").value, f === "__none__" ? null : f); });
  if ($("#tf-rot")) { $("#tf-rot").onchange = set; $("#tf-flip").onchange = set; }
}
// -- guides --------------------------------------------------------------------
// Lines at pixel positions of the menu (on its 720-wide grid) for placing
// objects: kept with the menu (menus[].guides), never on the disc.
const guideCount = (m) => ((m?.guides?.horizontal || []).length + (m?.guides?.vertical || []).length);
// Each guide is drawn twice: the line over everything (it takes no clicks),
// and a band to grab it under the objects, so an object on a guide is still
// picked where it covers it, and the guide wherever it shows.
function guidesHtml(menu, scale, sx, part) {
  const g = menu.guides || {}, lock = S.lockGuides ? " locked" : "";
  const tip = (k, v) => (part === "uguide" ? ` title="${esc(t(k === "horizontal" ? "guide_horizontal" : "guide_vertical"))} ${v}"` : "");
  return [...(g.horizontal || []).map((y, i) => `<div class="${part} h${lock}" data-g="horizontal" data-gi="${i}" style="top:${y * scale}px"${tip("horizontal", y)}></div>`),
    ...(g.vertical || []).map((x, i) => `<div class="${part} v${lock}" data-g="vertical" data-gi="${i}" style="left:${x * sx * scale}px"${tip("vertical", x)}></div>`)].join("");
}
function setGuides(p, id, fn) {
  const mm = p.menus.find((x) => x.id === id), g = mm.guides || {};
  const out = { horizontal: [...(g.horizontal || [])], vertical: [...(g.vertical || [])] };
  fn(out);
  for (const k of ["horizontal", "vertical"]) { out[k] = [...new Set(out[k])].sort((a, b) => a - b); if (!out[k].length) delete out[k]; }
  if (Object.keys(out).length) mm.guides = out; else delete mm.guides;
}
// drag a guide to move it, off the menu to remove it (not while locked)
function bindGuides(stage, menu, scale, sx) {
  const H = discH();
  stage.querySelectorAll(".uguide").forEach((node) => node.addEventListener("pointerdown", (ev) => {
    if (secondaryClick(ev) || S.lockGuides || (S.tool || "select") !== "select") return;
    ev.preventDefault(); ev.stopPropagation();
    const kind = node.dataset.g, i = Number(node.dataset.gi), r = stage.getBoundingClientRect();
    const line = stage.querySelector(`.uline[data-g="${kind}"][data-gi="${i}"]`), both = [node, line].filter(Boolean);
    const pos = (e) => (kind === "horizontal" ? (e.clientY - r.top) / scale : (e.clientX - r.left) / scale / sx);
    const max = kind === "horizontal" ? H : 720, from = menu.guides[kind][i], grab = pos(ev);
    let now = null;
    node.setPointerCapture(ev.pointerId);
    const move = (e) => {
      now = Math.round(from + pos(e) - grab);
      const off = now < 0 || now > max;
      for (const n of both) {
        n.classList.toggle("leaving", off);
        if (kind === "horizontal") n.style.top = Math.max(0, Math.min(H, now)) * scale + "px";
        else n.style.left = Math.max(0, Math.min(720, now)) * sx * scale + "px";
      }
    };
    const up = () => {
      node.removeEventListener("pointermove", move); node.removeEventListener("pointerup", up);
      if (now === null) return;
      commit((p) => setGuides(p, menu.id, (g) => { g[kind].splice(i, 1); if (now >= 0 && now <= max) g[kind].push(now); }));
    };
    node.addEventListener("pointermove", move); node.addEventListener("pointerup", up);
  }));
}
function clearGuides() {
  const id = S.sel.id;
  commit((p) => setGuides(p, id, (g) => { g.horizontal = []; g.vertical = []; }));
}
// View > New Guide: its direction and its position in pixels
function newGuideBox() {
  const id = S.sel.id, H = discH();
  openModal(`<h2>${t("new_guide")}</h2><div class="hint">${esc(t("guide_hint"))}</div>
    <label class="field"><span></span><label><input type="radio" name="gdir" value="horizontal" checked> ${t("guide_horizontal")}</label>
      <label><input type="radio" name="gdir" value="vertical"> ${t("guide_vertical")}</label></label>
    <label class="field"><span>${t("guide_position")}</span><input type="number" id="g-pos" min="0" max="720" value="${Math.round(H / 2)}"></label>
    <div class="actions"><button id="m-cancel">${t("cancel")}</button><button class="primary" id="m-ok">${t("ok")}</button></div>`);
  $("#m-cancel").onclick = closeModal;
  $("#m-ok").onclick = () => {
    const kind = $("input[name=gdir]:checked").value, max = kind === "horizontal" ? H : 720;
    const v = Math.max(0, Math.min(max, Math.round(Number($("#g-pos").value) || 0)));
    closeModal();
    S.showGuides = true;
    commit((p) => setGuides(p, id, (g) => g[kind].push(v)));
  };
  setTimeout(() => $("#g-pos")?.select(), 0);
}
// The menu's colour set: the buttons' subpicture colours in the three states
// a player shows (Normal = not selected, optional; Selected; Activated), each
// with an opacity (a DVD has 16 levels). Stored as #RRGGBB or #RRGGBBAA.
const COLOUR_SET = [["normal_color", "cs_normal", null], ["highlight_color", "highlight", "#FFD400"], ["select_color", "select_color", "#FF5A00"]];
const splitColour = (v, def) => {
  const s = String(v || def || "#FFFFFF").replace("#", "");
  return { rgb: "#" + s.slice(0, 6).toLowerCase(), pct: s.length === 8 ? Math.round(parseInt(s.slice(6), 16) / 255 * 100) : 100 };
};
const joinColour = (rgb, pct) => rgb.toUpperCase() + (pct >= 100 ? "" : Math.round(pct / 100 * 255).toString(16).padStart(2, "0").toUpperCase());
// a menu's look as the disc gets it (project.themed): the menu's own value,
// else the disc theme's, else the built-in one (DECISIONS §163)
function themed(menu, key, builtIn) {
  const own = menu?.[key], th = P()?.disc?.theme || {};
  return own != null && own !== "" ? own : th[key] != null && th[key] !== "" ? th[key] : builtIn;
}
// (`base`: what a chapter menu takes from the disc's settings before the theme)
function colourSetHtml(menu, base) {
  return `<h3>${t("colour_set")}</h3>${COLOUR_SET.map(([k, l, d0]) => {
    const def = d0 && (base?.[k] || themed(null, k, d0));
    const on = def || menu[k], c = splitColour(menu[k], def || "#FFFFFF66");
    return `<label class="field" data-nobind><span>${t(l)}</span><div class="row cset">
      ${def ? "" : `<input type="checkbox" class="shrink" data-cs-on="${k}" ${menu[k] ? "checked" : ""} title="${esc(t("cs_normal_hint"))}">`}
      <input type="color" class="shrink" data-cs="${k}" value="${c.rgb}" ${on ? "" : "disabled"}>
      <input type="range" min="0" max="100" step="1" data-cs-a="${k}" value="${c.pct}" ${on ? "" : "disabled"} title="${esc(t("opacity"))}">
      <span class="shrink pct mono" data-cs-p="${k}">${c.pct}%</span></div></label>`;
  }).join("")}<div class="hint">${esc(t("cs_hint"))}${isBD() ? "" : " " + esc(t("cs_dvd"))}</div>`;
}
function bindColourSet(root, menu, set) {
  const write = (k) => {
    const on = root.querySelector(`[data-cs-on="${k}"]`);
    const rgb = root.querySelector(`[data-cs="${k}"]`).value, pct = Number(root.querySelector(`[data-cs-a="${k}"]`).value);
    const v = on && !on.checked ? undefined : joinColour(rgb, pct);
    if (set) { set(k, v); return; }
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      if (v === undefined) delete mm[k]; else mm[k] = v;
    });
    S.preview = null; renderMain();
  };
  root.querySelectorAll("[data-cs]").forEach((x) => (x.onchange = () => write(x.dataset.cs)));
  root.querySelectorAll("[data-cs-a]").forEach((x) => {
    x.oninput = () => { root.querySelector(`[data-cs-p="${x.dataset.csA}"]`).textContent = `${x.value}%`; };
    x.onchange = () => write(x.dataset.csA);
  });
  root.querySelectorAll("[data-cs-on]").forEach((x) => (x.onchange = () => write(x.dataset.csOn)));
}
// Align: to each other, or one element alone to the safe area (the dashed
// frame, 5% in from the edges)
function alignItems(items, a, H) {
  const alone = items.length === 1;
  const L = alone ? 36 : Math.min(...items.map((x) => x.b.x)), R = alone ? 684 : Math.max(...items.map((x) => x.b.x + x.b.w));
  const T = alone ? Math.round(H * 0.05) : Math.min(...items.map((x) => x.b.y)), B = alone ? Math.round(H * 0.95) : Math.max(...items.map((x) => x.b.y + x.b.h));
  for (const x of items) {
    if (a === "left") x.it.x = L;
    if (a === "right") x.it.x = R - x.b.w;
    if (a === "hcenter") x.it.x = (L + R) / 2 - x.b.w / 2;
    if (a === "top") x.it.y = T;
    if (a === "bottom") x.it.y = B - x.b.h;
    if (a === "vcenter") x.it.y = (T + B) / 2 - x.b.h / 2;
  }
}
function distributeItems(items, hz) {
  const pos = (x) => (hz ? x.b.x : x.b.y), size = (x) => (hz ? x.b.w : x.b.h);
  items.sort((p, q) => pos(p) - pos(q));
  const first = items[0], last = items[items.length - 1];
  const gap = (pos(last) + size(last) - pos(first) - items.reduce((s, x) => s + size(x), 0)) / (items.length - 1);
  let at = pos(first);
  for (const x of items) { if (hz) x.it.x = at; else x.it.y = at; at += size(x) + gap; }
}
// new button / rectangle on the open menu (Tools panel)
function addMenuButton() {
  const menu = curMenu();
  if (!menu || refuseAtLimit("menu_buttons", menu.buttons.length)) return;
  const H = discH();
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    const id = uniqueId("button", mm.buttons.map((b) => b.id));
    const last = mm.buttons.filter((b) => onPage(menu, b)).pop();      // (of the page shown)
    mm.buttons.push({ id, label: "BUTTON", x: last ? last.x : 80, y: last ? Math.min(H - 40, last.y + 60) : 200, action: "stop", ...newOnPage(menu) });
    S.element = { kind: "button", i: mm.buttons.length - 1 }; S.sels = [S.element];
  });
}
function addMenuShape() {
  const menu = curMenu();
  if (!menu) return;
  const H = discH();
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    (mm.shapes = mm.shapes || []).push({ x: 60, y: Math.round(H * 0.7), w: 600, h: 60, color: "#00000080", ...newOnPage(menu) });
    S.element = { kind: "shape", i: mm.shapes.length - 1 }; S.sels = [S.element];
  });
}
// a picture on the menu: its natural size (square pixels), at most half the frame
function pickMenuPicture() {
  const imgs = mediaOf("image");
  if (!imgs.length) return alert(t("pick_picture"));
  openModal(`<h2>${t("add_picture")}</h2><p class="hint">${esc(t("picture_hint"))}</p>
    <div class="lib-grid">${imgs.map((x) => `<button class="lib-item" data-pic="${esc(x)}"><img src="${imgUrl("file", { path: x })}" alt=""><span>${esc(x.replace(/^media\//, ""))}</span></button>`).join("")}</div>`);
  document.querySelectorAll("[data-pic]").forEach((b) => (b.onclick = () => { closeModal(); placeMenuPicture(b.dataset.pic); }));
}
function placeMenuPicture(path, at) {      // (at: {x, y} on the 720-wide grid, else centred)
  const menu = curMenu();
  if (!menu) return;
  const H = discH(), sx = displayW() / 720, im = new Image();
  im.onload = () => {
    let w = im.naturalWidth / sx, h = im.naturalHeight;
    const k = Math.min(1, 360 / w, (H / 2) / h);
    w = Math.max(1, Math.round(w * k)); h = Math.max(1, Math.round(h * k));
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      const x = at ? Math.max(0, Math.min(720 - w, Math.round(at.x - w / 2))) : Math.round((720 - w) / 2);
      const y = at ? Math.max(0, Math.min(H - h, Math.round(at.y - h / 2))) : Math.round((H - h) / 2);
      (mm.images = mm.images || []).push({ file: path, x, y, w, h, ...newOnPage(menu) });
      S.element = { kind: "image", i: mm.images.length - 1 }; S.sels = [S.element];
    });
  };
  im.src = imgUrl("file", { path });
}
// keyboard editing on the menu stage: arrows nudge (Shift: 10 px), Delete,
// Cmd/Ctrl+D duplicate, Cmd/Ctrl+C / V copy and paste
function stageKeys(ev) {
  if (S.element && !S.sels?.length) S.sels = [S.element];
  if (S.sel.view !== "menu" || !S.sels?.length || ev.target.closest?.("input, textarea, select")) return;
  const menu = curMenu();
  if (!menu) return;
  const mod = modKey(ev), H = discH();
  const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  if (arrows[ev.key] && !mod) {
    ev.preventDefault();
    const [ax, ay] = arrows[ev.key], n = ev.shiftKey ? 10 : 1;
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      for (const k of S.sels) {
        const it = elementList(mm, k.kind)[k.i], ox = it.x, oy = it.y;
        it.x = Math.max(0, Math.min(719, it.x + ax * n)); it.y = Math.max(0, Math.min(H - 1, it.y + ay * n));
        moveArea(it, ox, oy);
      }
    });
  } else if ((ev.key === "Delete" || ev.key === "Backspace") && !mod) {
    ev.preventDefault();
    deleteElements();
  } else if (mod && (ev.key === "c" || ev.key === "C")) {
    copyElements();
  } else if (mod && (ev.key === "d" || ev.key === "D" || ev.key === "v" || ev.key === "V")) {
    if (duplicateElements(ev.key.toLowerCase() === "v")) ev.preventDefault();
  }
}
// the selected elements of the menu being edited (stage, layers, menu bar)
const KIND_LIST = { button: "buttons", text: "texts", shape: "shapes", image: "images" };
const elementList = (mm, kind) => (mm[KIND_LIST[kind]] = mm[KIND_LIST[kind]] || []);
const hasElements = () => S.sel.view === "menu" && !!curMenu() && !!(S.sels?.length || S.element);
function deleteElements() {
  const menu = curMenu();
  if (!menu || !hasElements()) return false;
  const sels = S.sels?.length ? S.sels : [S.element];
  // (the menu's last button stays, and that is said, not passed over; §331)
  const kept = sels.filter((k) => k.kind === "button").length >= (menu.buttons || []).length;
  if (kept) sayNote(t("why_last_button"));
  if (kept && sels.every((k) => k.kind === "button")) return true;
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    for (const k of [...sels].sort((a, b) => b.i - a.i)) {
      const l = elementList(mm, k.kind);
      if (k.kind === "button" && l.length <= 1) continue;     // a menu keeps one button
      l.splice(k.i, 1);
    }
    S.element = null; S.sels = [];
  });
  return true;
}
function copyElements() {
  const menu = curMenu();
  if (!menu || !hasElements()) return false;
  const sels = S.sels?.length ? S.sels : [S.element];
  S.clip = sels.map((k) => ({ kind: k.kind, it: JSON.parse(JSON.stringify(elementList(menu, k.kind)[k.i])) }));
  return true;
}
function duplicateElements(fromClipboard) {
  const menu = curMenu();
  if (!menu) return false;
  const sels = S.sels?.length ? S.sels : S.element ? [S.element] : [];
  const src = fromClipboard ? S.clip : sels.map((k) => ({ kind: k.kind, it: elementList(menu, k.kind)[k.i] }));
  if (!src?.length) return false;
  const H = discH();
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id), added = [];
    for (const { kind, it } of src) {
      const c = JSON.parse(JSON.stringify(it));
      const ox = c.x, oy = c.y;
      c.x = Math.min(719, c.x + 12); c.y = Math.min(H - 1, c.y + 12);
      moveArea(c, ox, oy);
      if (kind === "button") { c.id = uniqueId(c.id.replace(/\d+$/, "") || "button", mm.buttons.map((b) => b.id)); delete c.nav; }
      if (pagesOf(mm) < 2) delete c.page; else if (c.page) c.page = curPage(menu);   // (pasted on the page shown)
      const l = elementList(mm, kind); l.push(c); added.push({ kind, i: l.length - 1 });
    }
    S.sels = added; S.element = added[added.length - 1];
  });
  if (src.length === 1 && src[0].kind === "button") sayNote(t("copy_same_link"));
  return true;
}
// menu fonts in the editor: load the element's font file so the stage looks right
const loadedFonts = new Set();
// (single quotes: it goes into style="..." attributes)
const fontFamily = (path) => `'om-${path.replace(/[^A-Za-z0-9]/g, "_")}'`;
// the faces of a font's family (bold, italic): asked of the server once per font
const fontFaceCache = new Map();
function fontFaces(path) {
  const key = path || "";
  if (!fontFaceCache.has(key)) {
    fontFaceCache.set(key, api("/api/font_faces" + (path ? "?path=" + encodeURIComponent(path) : ""))
      .then((f) => { fontFaceCache.set(key, f); return f; })
      .catch(() => { fontFaceCache.set(key, null); return null; }));
  }
  return Promise.resolve(fontFaceCache.get(key));
}
// the project file of a bold / italic face, once known (null: the browser makes one up);
// the stage is drawn again when it turns out there is one
function faceFile(path, bold, italic) {
  const f = fontFaceCache.get(path || "");
  if (f === undefined) {
    fontFaces(path).then((got) => { if (got && Object.values(got.faces).some((x) => x.path) && S.sel.view === "menu") renderMain(); });
    return null;
  }
  if (!f || typeof f.then === "function") return null;
  const face = f.faces[bold && italic ? "bold_italic" : bold ? "bold" : "italic"];
  return face && face.path;
}
function loadFont(path) {
  if (loadedFonts.has(path) || typeof FontFace === "undefined") return;
  loadedFonts.add(path);
  new FontFace(fontFamily(path).slice(1, -1), `url(${imgUrl("file", { path })})`).load()
    .then((f) => { document.fonts.add(f); if (S.sel.view === "menu") renderMain(); }).catch(() => {});
}
function cssColor(c) {
  if (!c) return "transparent";
  const m = /^#([0-9a-f]{6})([0-9a-f]{2})?$/i.exec(c);
  if (!m) return c;
  const n = parseInt(m[1], 16), a = m[2] ? parseInt(m[2], 16) / 255 : 1;
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a.toFixed(3)})`;
}
async function requestPreview(menuId, button, generated = false, opts = null) {
  stopPreview();               // (the one asked before is not wanted now)
  const stage = $("#stage");
  if (stage) stage.style.opacity = 0.6;
  // (an answer is shown only on the menu, or page, it was asked for, and
  // only when no later one was asked for: §265)
  const ask = S.previewAsk = (S.previewAsk || 0) + 1;
  const still = () => ask === S.previewAsk && S.sel.view === "menu"
    && (generated ? S.sel.id === menuId : !!curMenu() && pageId(curMenu()) === menuId);
  // (while it renders, the Show as on the disc button says for how long and
  // stops it, on the server too; going elsewhere stops it as well: §289)
  const busy = S.previewBusy = { ask, still, t0: Date.now(), id: `pv-${ask}-${Math.random().toString(36).slice(2, 8)}` };
  busy.timer = setInterval(() => { if (!still()) stopPreview(); else showPreviewBusy(); }, 500);
  showPreviewBusy();
  const late = dialogLate();
  try {
    const r = await api("/api/preview", { method: "POST", body: { project: S.project, menu: menuId, button, ...(opts || { outline: true }), stop_id: busy.id } });
    if (!still()) return;
    S.preview = r; S.previewFor = menuId;
    drawPreview(generated);
    if (generated) { S.genShown = { id: menuId, image: r.image, buttons: r.buttons }; drawChapterSpots(); }
  } catch (e) {
    if (!still()) return;
    if (late() && !$("#modal").hidden) return sayNote(t("preview_err"));      // (another dialog is in use; §462)
    if (e.data?.issues?.length) showIssues(e.data.issues, t("preview_err")); else openModal(`<h2>${t("preview_err")}</h2><pre class="log">${esc(errText(e) + "\n" + (e.data?.output || ""))}</pre>`);
  } finally {
    if (S.previewBusy === busy) { clearInterval(busy.timer); S.previewBusy = null; showPreviewBusy(); }
    if ($("#stage") && ask === S.previewAsk) $("#stage").style.opacity = 1;
  }
}
// the Show as on the disc button's words: Stop with the seconds while one renders
function exactLabel() {
  const b = S.previewBusy;
  if (b) return t("preview_stop", { s: Math.floor((Date.now() - b.t0) / 1000) });
  return S.preview && !S.spView ? t("hide_preview") : t("exact_preview");
}
function showPreviewBusy() {
  const ex = $("#exact");
  if (!ex) return;
  ex.textContent = exactLabel();
  ex.classList.toggle("primary", !(S.preview && !S.spView) && !S.previewBusy);
  ex.setAttribute("aria-busy", S.previewBusy ? "true" : "false");
}
// the preview rendering is not wanted: its answer is dropped and the server
// stops making it (§289)
function stopPreview() {
  const b = S.previewBusy;
  if (!b) return;
  clearInterval(b.timer);
  S.previewBusy = null;
  if (b.ask === S.previewAsk) S.previewAsk++;
  api("/api/stop", { method: "POST", body: { stop_id: b.id } }).catch(() => {});
  if ($("#stage")) $("#stage").style.opacity = 1;
  showPreviewBusy();
}
function drawPreview() {
  const stage = $("#stage");
  if (!stage || !S.preview) return;
  stage.querySelectorAll(".exact").forEach((n) => n.remove());
  const img = document.createElement("img");
  img.className = "exact"; img.src = S.preview.image; img.alt = "";
  stage.appendChild(img);
  const ex = $("#exact"); if (ex && !S.spView) { ex.textContent = t("hide_preview"); ex.classList.remove("primary"); }
}

// "Automatic", with where it goes: the menu the disc starts with, else its first
function autoEndText() {
  const fp = /^menu:([^:]+)/.exec(P().disc?.first_play || "")?.[1] || (P().menus || [])[0]?.id;
  return `${t("auto")} (${fp ? t("menu_item", { m: menuName(fp) }) : t("stop")})`;
}
// what can be done with a chapter menu the app makes: in Properties and in
// the right-click menu of its row (§451)
function autoMenuActions(tid) {
  return [
    { label: t("cm_open_settings"), run: () => chapterMenuSettings(tid) },
    { label: t("cm_convert"), run: () => convertChapterMenu(tid) },
    { label: t("cm_stop_making"), danger: true, run: () => {
      const gone = new Set(generatedMenus().filter((g) => g.title === tid).map((g) => `menu:${g.id}`));
      const change = (p) => { delete p.titles.find((x) => x.id === tid).auto_chapter_menu; dropRefs(p, gone, null); };
      const fx = linkEffects(change);
      if (!confirm(t("cm_stop_ask", { t: titleName(tid) }) + (fx.links.length ? "\n\n" + t("fx_stop", { where: fx.links.join(t("nl_fx_sep")) }) : ""))) return;
      commit(change); select("title", tid);
    } },
  ];
}
// (a moment later, the title's properties drawn by then: await it before going on there)
async function chapterMenuSettings(tid) { S.activeFrame = "props"; select("title", tid); await null; $("#ti-cm-goto")?.click(); }
function renderMenuInspector(el) {
  const menu = curMenu(), auto = !menu && generatedMenus().find((g) => g.id === S.sel.id);
  if (auto) {
    el.innerHTML = `<h2>${esc(menuName(auto.id))}</h2><div class="hint">${esc(t("auto_menu_hint", { t: titleName(auto.title) }))}</div>
      <div class="auto-menu">${autoMenuActions(auto.title).map((x, i) => `<button data-auto="${i}" ${x.danger ? 'class="danger"' : ""}>${esc(x.label)}</button>`).join("")}</div>`;
    el.querySelectorAll("[data-auto]").forEach((b) => (b.onclick = autoMenuActions(auto.title)[Number(b.dataset.auto)].run));
    return;
  }
  if (!menu) { el.innerHTML = ""; return; }
  const sel = S.element;
  const find = (p) => p.menus.find((x) => x.id === menu.id);
  if (sel && S.sels?.length > 1) {
    // the lettering of every text and text button selected, in one step (#232, §338)
    const lettered = S.sels.filter((x) => { const it = (menu[KIND_LIST[x.kind]] || [])[x.i]; return it && (x.kind === "text" || (x.kind === "button" && !it.image)); });
    const its = lettered.map((x) => menu[KIND_LIST[x.kind]][x.i]);
    const same = (k) => (its.every((it) => (it[k] ?? null) === (its[0][k] ?? null)) ? its[0][k] : undefined);
    const fonts = [["__none__", t("disc_font")], ...mediaOf("font").map((x) => [x, x.replace(/^media\//, "")])];
    const size = same("size"), color = same("color"), font = same("font");
    el.innerHTML = `<h2>${esc(t("n_selected", { n: S.sels.length }))}</h2><div class="hint">${esc(t("multi_hint"))}</div>
      ${its.length ? `<h3>${t("text_style")}</h3><div class="hint">${esc(t("multi_style_hint", { n: its.length }))}</div>
      <div class="grid2" data-nobind>
        <label class="field"><span>${t("size")}</span><input type="number" id="ms-size" min="2" max="576" value="${size ?? ""}" placeholder="${size === undefined ? esc(t("multi_mixed")) : themed(menu, "font_size", 32)}"></label>
        <label class="field"><span>${t("color")}</span><input type="color" id="ms-color" value="${esc(String(color || themed(menu, "text_color", "#FFFFFF")).slice(0, 7))}"></label>
      </div>
      <label class="field" data-nobind><span>${t("font")}</span>${selectHtml("ms-font", font === undefined && its.some((it) => it.font) ? [["", t("multi_mixed")], ...fonts] : fonts, font === undefined && its.some((it) => it.font) ? "" : font || "__none__", 'id="ms-font"')}</label>` : ""}`;
    const each = (fn) => commit((p) => { const mm = find(p); for (const x of lettered) fn(mm[KIND_LIST[x.kind]][x.i]); });
    if ($("#ms-size")) {
      $("#ms-size").onchange = (e) => {
        const v = Number(e.target.value.normalize("NFKC"));
        each((o) => { if (e.target.value.trim() === "" || !Number.isFinite(v)) delete o.size; else o.size = Math.min(576, Math.max(2, Math.round(v))); });
      };
      $("#ms-color").onchange = (e) => each((o) => { o.color = e.target.value.toUpperCase(); });
      $("#ms-font").onchange = (e) => { const v = e.target.value; if (v) each((o) => { if (v === "__none__") delete o.font; else o.font = v; }); };
    }
    return;
  }
  if (sel && sel.kind === "image") {
    const it = (menu.images || [])[sel.i];
    if (!it) { S.element = null; return renderMenuInspector(el); }
    el.innerHTML = `<h2>${t("picture")}</h2><div class="hint">${esc(t("picture_hint"))}</div>
      <label class="field"><span>${t("file")}</span>${selectHtml("file", mediaOf("image").map((x) => [x, x.replace(/^media\//, "")]), it.file, 'data-k="file"')}</label>
      <div class="grid2">
        <label class="field"><span>X</span><input type="number" data-k="x" min="0" max="719" value="${it.x}"></label>
        <label class="field"><span>Y</span><input type="number" data-k="y" min="0" max="${discH() - 1}" value="${it.y}"></label>
        <label class="field"><span>${t("width")}</span><input type="number" id="pic-w" min="1" max="720" value="${it.w}" data-nobind></label>
        <label class="field"><span>${t("height")}</span><input type="number" id="pic-h" min="1" max="${discH()}" value="${it.h}" data-nobind></label>
      </div>
      <label class="field" data-nobind><span></span><label><input type="checkbox" id="pic-ratio" ${S.picFree ? "" : "checked"}> ${t("keep_ratio")}</label></label>
      <label class="field" data-nobind><span>${t("opacity")}</span><input type="range" id="pic-a" min="0" max="100" value="${Math.round((it.opacity ?? 1) * 100)}"></label>
      ${adjustHtml(it.adjust)}
      ${animateHtml(it, "image")}
      ${pageHtml(menu, it)}${transformHtml(it, "image")}
      <button class="danger" id="del-el">${t("delete")}</button>`;
    bindFields(el, (p) => find(p).images[sel.i], { numeric: ["x", "y"] });
    bindTransform(el, (p) => find(p).images[sel.i]);
    bindAnimate(el, (p) => find(p).images[sel.i]);
    bindAdjust(el, (p) => find(p).images[sel.i], "adjust");
    bindPage(el, (p) => find(p).images[sel.i]);
    const resize = (which) => commit((p) => {
      const x = find(p).images[sel.i], ratio = x.h / x.w;
      const v = Math.max(1, Math.round(Number($(which === "w" ? "#pic-w" : "#pic-h").value) || 1));
      if (which === "w") { x.w = Math.min(720, v); if ($("#pic-ratio").checked) x.h = Math.max(1, Math.min(discH(), Math.round(x.w * ratio))); }
      else { x.h = Math.min(discH(), v); if ($("#pic-ratio").checked) x.w = Math.max(1, Math.min(720, Math.round(x.h / ratio))); }
    });
    $("#pic-w").onchange = () => resize("w"); $("#pic-h").onchange = () => resize("h");
    $("#pic-ratio").onchange = (e) => (S.picFree = !e.target.checked);
    $("#pic-a").onchange = (e) => commit((p) => { const x = find(p).images[sel.i], v = Number(e.target.value) / 100; if (v >= 1) delete x.opacity; else x.opacity = v; });
    $("#del-el").onclick = () => { commit((p) => { find(p).images.splice(sel.i, 1); if (!find(p).images.length) delete find(p).images; }); S.element = null; S.sels = []; renderAll(); };
    return;
  }
  if (sel && sel.kind === "shape") {
    const it = (menu.shapes || [])[sel.i];
    if (!it) { S.element = null; return renderMenuInspector(el); }
    const c = it.color || "#00000080";
    el.innerHTML = `<h2>${t("shape")}</h2>
      <div class="grid2">
        <label class="field"><span>X</span><input type="number" data-k="x" min="0" max="719" value="${it.x}"></label>
        <label class="field"><span>Y</span><input type="number" data-k="y" min="0" max="${discH() - 1}" value="${it.y}"></label>
        <label class="field"><span>${t("width")}</span><input type="number" data-k="w" min="1" max="720" value="${it.w}"></label>
        <label class="field"><span>${t("height")}</span><input type="number" data-k="h" min="1" max="${discH()}" value="${it.h}"></label>
      </div>
      <div class="grid2" data-nobind>
        <label class="field"><span>${t("fill")}</span><input type="color" id="shape-rgb" value="${esc(c.slice(0, 7))}"></label>
        <label class="field"><span>${t("opacity")}</span><input type="range" id="shape-a" min="0" max="255" value="${c.length > 7 ? parseInt(c.slice(7), 16) : 255}"></label>
      </div>
      ${pageHtml(menu, it)}${transformHtml(it, "shape")}
      <button class="danger" id="del-el">${t("delete")}</button>`;
    bindFields(el, (p) => find(p).shapes[sel.i], { numeric: ["x", "y", "w", "h"] });
    bindTransform(el, (p) => find(p).shapes[sel.i]);
    bindPage(el, (p) => find(p).shapes[sel.i]);
    const setColor = () => commit((p) => {
      const a = Number($("#shape-a").value);
      find(p).shapes[sel.i].color = $("#shape-rgb").value.toUpperCase() + (a >= 255 ? "" : a.toString(16).padStart(2, "0").toUpperCase());
    });
    $("#shape-rgb").onchange = setColor; $("#shape-a").onchange = setColor;
    $("#del-el").onclick = () => { commit((p) => { find(p).shapes.splice(sel.i, 1); if (!find(p).shapes.length) delete find(p).shapes; }); S.element = null; S.sels = []; renderAll(); };
    return;
  }
  if (sel) {
    const list = sel.kind === "button" ? menu.buttons : menu.texts || [];
    const it = list[sel.i];
    if (!it) { S.element = null; return renderMenuInspector(el); }
    const fonts = [["__none__", t("disc_font")], ...mediaOf("font").map((x) => [x, x.replace(/^media\//, "")])];
    // (on a menu with pages: the buttons on its page, or on every page)
    const btnIds = [["__none__", t("nav_auto")], ...menu.buttons.filter((b) => b !== it && (!b.page || b.page === it.page)).map((b) => [b.id, `${b.id} (${b.label || b.image})`])];
    const numbered = menu.buttons.map((b, i) => [b, i]).filter(([b]) => onPage(menu, b));
    const isImage = sel.kind === "button" && it.image;
    el.innerHTML = `<h2>${sel.kind === "button" ? t("button") : t("text")}</h2>
      ${sel.kind === "button" ? `<label class="field"><span>${t("text")}</span><input data-k="label" value="${esc(String(it.label ?? "").replace(/\n/g, " "))}"></label>
        <label class="field"><span>${t("action")} ${whipHtml("action")}</span>${selectHtml("action", actionOptions(), it.action)}${it.action === "stop" ? `<div class="hint warn" id="link-none">${esc(t("link_none"))}</div>` : ""}</label>
        ${/^(title|chapter):/.test(it.action || "") ? `<label class="field"><span>${t("override")}</span>${selectHtml("override", [["__none__", t("override_none")], ...actionOptions({ forButton: false, includeChapters: true, allowPlayAll: true, allowLast: true, allowScripts: false })], it.override || "__none__")}<div class="hint">${esc(t("override_hint"))}</div></label>` : ""}
        ${TRANSITION_RE.test(it.action || "") ? `<label class="field"><span>${t("transition")}</span>${selectHtml("transition", [["__none__", t("none")], ...mediaOf("video").map((x) => [x, x])], it.transition || "__none__")}<div class="hint">${esc(t("transition_hint"))}</div></label>` : ""}
        ${TRANSITION_RE.test(it.action || "") && !it.transition ? `<div class="grid2"><label class="field"><span>${t("transition_effect")}</span>${selectHtml("transition_effect", [["__none__", t("none")], ["crossfade", t("crossfade")], ...TRANSITION_KINDS.map((k) => [k, t("tr_" + k)])], it.transition_effect || "__none__")}</label>
          ${it.transition_effect ? `<label class="field"><span>${t("transition_duration")}</span><input type="number" data-k="transition_duration" min="0.2" ${isBD() ? "" : 'max="1800"'} step="0.1" value="${it.transition_duration ?? 1}"></label>` : ""}</div><div class="hint">${esc(t("transition_effect_hint"))}</div>` : ""}
        ${streamsHtml(it)}
        <label class="field"><span></span><label><input type="checkbox" data-k="auto_activate" ${it.auto_activate ? "checked" : ""}> ${t("auto_activate")}</label></label>
        <label class="field" data-nobind><span>${t("image")}</span>${selectHtml("image", [["__none__", t("none")], ...mediaOf("image").map((x) => [x, x])], it.image || "__none__")}
          <div class="hint">${esc(t("image_hint"))}</div></label>`
        : `<label class="field"><span>${t("text")}</span><textarea data-k="text" id="text-body" rows="${Math.min(8, Math.max(2, String(it.text).split("\n").length))}">${esc(it.text)}</textarea></label>`}
      <div class="grid2">
        <label class="field"><span>X</span><input type="number" data-k="x" min="0" max="719" value="${it.x}"></label>
        <label class="field"><span>Y</span><input type="number" data-k="y" min="0" max="${discH() - 1}" value="${it.y}"></label>
        ${isImage ? `<label class="field"><span>${t("width")}</span><input type="number" data-k="width" min="1" max="720" value="${it.width || ""}" placeholder="${t("auto")}"></label>`
        : `<label class="field"><span>${t("size")}</span><input type="number" data-k="size" min="2" max="576" value="${it.size || ""}" placeholder="${themed(menu, "font_size", 32)}"><div class="hint">${esc(t("size_hint"))}</div></label>
        <label class="field"><span>${t("color")}</span><input type="color" data-k="color" value="${esc(String(it.color || themed(menu, "text_color", "#FFFFFF")).slice(0, 7))}"></label>`}
      </div>
      ${sel.kind === "button" ? `<div id="btn-colours">${colourSetHtml(menu)}<div class="hint">${esc(t("cs_all_buttons"))}</div></div>` : ""}
      ${sel.kind === "text" ? `<h3>${t("paragraph")}</h3><div class="grid2">
        <label class="field"><span>${t("para_align")}</span>${selectHtml("align", [["left", t("para_left")], ["center", t("para_center")], ["right", t("para_right")]], it.align || "left")}</label>
        <label class="field"><span>${t("line_spacing")}</span><input type="number" data-k="line_spacing" min="-576" max="576" value="${it.line_spacing || 0}"></label>
        <label class="field"><span>${t(it.vertical ? "box_height" : "box_width")}</span><input type="number" data-k="${it.vertical ? "height" : "width"}" id="text-box" min="1" max="${it.vertical ? 576 : 720}" value="${(it.vertical ? it.height : it.width) || ""}" placeholder="${t("box_none")}"></label>
        <label class="field"><span></span><span class="row">
          <label><input type="checkbox" data-k="vertical" ${it.vertical ? "checked" : ""}> ${t("vertical_text")}</label></span></label>
        <label class="field"><span></span><span class="row">
          <label><input type="checkbox" data-k="underline" ${it.underline ? "checked" : ""}> <u>${t("underline")}</u></label>
          <label><input type="checkbox" data-k="strikethrough" ${it.strikethrough ? "checked" : ""}> <s>${t("strikethrough")}</s></label></span></label>
      </div><div class="hint">${esc(t("paragraph_hint"))} ${esc(t("box_hint"))}</div>` : ""}
      ${isImage ? "" : `<h3>${t("text_style")}</h3>
      <label class="field"><span>${t("font")}</span>${selectHtml("font", fonts, it.font || "__none__")}<div class="hint">${esc(t("font_hint"))}</div></label>
      <div class="grid2" data-nobind>
        <label class="field"><span><input type="checkbox" id="st-outline" ${it.outline ? "checked" : ""}> ${t("outline")}</span>
          <span class="row"><input type="color" id="st-outline-c" value="${esc((it.outline || "#000000").slice(0, 7))}"><input type="number" id="st-outline-w" min="1" max="150" value="${it.outline_width || 2}" style="width:56px"></span></label>
        <label class="field"><span><input type="checkbox" id="st-shadow" ${it.shadow ? "checked" : ""}> ${t("shadow")}</span>
          <span class="row"><input type="color" id="st-shadow-c" value="${esc((it.shadow || "#000000").slice(0, 7))}"><input type="number" id="st-shadow-o" min="0" max="720" value="${it.shadow_offset ?? 3}" style="width:56px"></span></label>
      </div>
      <div class="grid2" data-nobind>
        <label class="field"><span></span><span class="row">
          <label><input type="checkbox" id="st-bold" ${it.bold ? "checked" : ""}> <b>${t("bold")}</b></label>
          <label><input type="checkbox" id="st-italic" ${it.italic ? "checked" : ""}> <i>${t("italic")}</i></label></span></label>
        <label class="field"><span>${t("letter_spacing")}</span><input type="number" id="st-tracking" min="-720" max="720" value="${it.letter_spacing || 0}"></label>
      </div><div class="hint">${esc(t("style_hint"))}</div>
      <label class="field" data-nobind><span></span><label><input type="checkbox" id="st-kerning" ${it.kerning === false ? "" : "checked"}> ${t("kerning")}</label></label>
      <div class="hint">${esc(t("faces_hint"))}</div>`}
      ${sel.kind === "button" && /^(title|chapter):/.test(it.action || "") ? `<h3>${t("thumb_section")}</h3><div data-nobind>
        ${chapterPicture() ? `<button class="small primary" id="th-edit">${esc(t("cm_edit_label"))}</button>` : ""}
        <label class="field"><span></span><label><input type="checkbox" id="th-on" ${it.thumbnail ? "checked" : ""}> ${t("thumb_on")}</label></label>
        ${it.thumbnail ? `<div class="grid2">${["x", "y", "w", "h"].map((k) =>
          `<label class="field"><span>${k === "w" ? t("width") : k === "h" ? t("height") : k.toUpperCase()}</span><input type="number" data-th="${k}" min="${k === "w" || k === "h" ? 1 : 0}" max="${k === "y" || k === "h" ? discH() : 720}" value="${it.thumbnail[k]}"></label>`).join("")}
          <label class="field"><span>${t("thumb_time")}</span><input type="number" data-th="time" min="0" step="0.1" value="${it.thumbnail.time ?? ""}" placeholder="${it.thumbnail.offset ?? P().disc?.thumbnail_offset ?? 1}"></label></div><div class="hint">${esc(t("thumb_size_hint"))}</div>
          <label class="field"><span></span><label><input type="checkbox" id="th-anim" ${it.thumbnail.animated ? "checked" : ""} ${menu.background_video ? "" : "disabled"}> ${t("thumb_anim")}</label></label>
          <label class="field"><span>${t("thumb_mask")}</span>${selectHtml("th-mask", [["rectangle", t("mask_rect")], ["rounded", t("mask_rounded")], ["ellipse", t("mask_ellipse")], ...(it.thumbnail.animated || !mediaOf("image").length ? [] : [["picture", t("mask_picture")]])], it.thumbnail.mask_image ? "picture" : it.thumbnail.mask || "rectangle", 'id="th-mask"')}</label>
          ${it.thumbnail.mask_image !== undefined ? `<label class="field"><span>${t("thumb_mask_image")}</span>${selectHtml("th-mask-image", [["__none__", t("none")], ...mediaOf("image").map((x) => [x, x.replace(/^media\//, "")])], it.thumbnail.mask_image || "__none__", 'id="th-mask-image"')}<div class="hint">${esc(t("thumb_mask_hint"))}</div></label>` : ""}` : ""}</div>` : ""}
      ${sel.kind === "button" ? highlightHtml(it) : ""}
      ${sel.kind === "button" ? `<label class="field"><span>${t("highlight_image")}</span>${selectHtml("highlight_image", [["__none__", t("auto")], ...mediaOf("image").map((x) => [x, x])], it.highlight_image || "__none__")}<div class="hint">${esc(t("highlight_image_hint"))}</div></label>` : ""}
      ${sel.kind === "button" ? `<label class="field" data-nobind><span>${t("button_number")}</span>${selectHtml("number", numbered.map(([, i], k) => [String(i), menu.button_offset ? t("number_on_remote", { n: k + 1, k: k + 1 + menu.button_offset }) : String(k + 1)]), String(sel.i), 'id="btn-number"')}<div class="hint">${esc(t("button_number_hint"))}</div></label>
        <h3>${t("nav")}</h3><div class="grid2">${["up", "down", "left", "right"].map((d) =>
        `<label class="field"><span>${t("dir_" + d)}</span>${selectHtml("nav." + d, btnIds, (it.nav || {})[d] || "__none__")}</label>`).join("")}</div>` : ""}
      ${sel.kind === "text" ? animateHtml(it, "text") : ""}
      ${pageHtml(menu, it)}${transformHtml(it, sel.kind)}
      <button class="danger" id="del-el">${t("delete")}</button>`;
    bindTransform(el, (p) => (sel.kind === "button" ? find(p).buttons : find(p).texts)[sel.i]);
    if (sel.kind === "text") bindAnimate(el, (p) => find(p).texts[sel.i]);
    bindPage(el, (p) => (sel.kind === "button" ? find(p).buttons : find(p).texts)[sel.i]);
    if ($("#btn-colours")) bindColourSet($("#btn-colours"), menu);
    // Number: the button moves to that place; the others close up
    if ($("#btn-number")) $("#btn-number").onchange = (e) => {
      const to = Number(e.target.value);
      commit((p) => { const list = find(p).buttons, [b] = list.splice(sel.i, 1); list.splice(to, 0, b); });
      S.element = { kind: "button", i: to }; S.sels = [S.element];
      renderMain(); renderInspector();
    };
    const at = { x: it.x, y: it.y };       // (where it was: a drawn highlight moves with it)
    bindFields(el, (p) => (sel.kind === "button" ? find(p).buttons : find(p).texts)[sel.i], {
      numeric: ["x", "y", "size", "width", "height", "audio", "subtitle", "line_spacing", "transition_duration"],
      onAfter: (p, key) => {
        const o = (sel.kind === "button" ? find(p).buttons : find(p).texts)[sel.i];
        for (const k of ["vertical", "underline", "strikethrough"]) if (key === k && !o[k]) delete o[k];
        if (key === "vertical") { delete o.width; delete o.height; }   // (the box runs the other way)
        if (key === "align" && o.align === "left") delete o.align;
        // (what the project takes, said when brought into it: the frame's
        // place, a size 2 to 576, a box or a picture 1 px or more; §310)
        const lim = { x: [0, 719], y: [0, 575], size: [2, 576], line_spacing: [-576, 576],
          width: [1, 720], height: [1, 576] }[key];
        if (lim && o[key] !== undefined) o[key] = clampSay(o[key], ...lim, true, fieldName(el.querySelector(`[data-k="${key}"]`)));
        if (key === "line_spacing" && !o.line_spacing) delete o.line_spacing;
        if (o.nav && !Object.keys(o.nav).length) delete o.nav;
        if (key === "x" || key === "y") moveArea(o, at.x, at.y);
        if (key === "highlight") setHighlight(o, o.highlight, sel.i);
        if (key === "highlight_image" && o.highlight_image) { delete o.highlight_area; if (o.highlight === "drawn") delete o.highlight; }
        if (key === "auto_activate" && !o.auto_activate) delete o.auto_activate;
        if (key === "action" && !/^(title|chapter):/.test(o.action)) { delete o.thumbnail; delete o.override; }   // need a title / chapter
        if (key === "action" && /^(audio|subtitle):/.test(o.action)) { delete o.audio; delete o.subtitle; }      // already a switch
        if (key === "action" && !TRANSITION_RE.test(o.action)) { delete o.transition; delete o.transition_effect; }   // nothing to lead into
        if (key === "transition" && o.transition) delete o.transition_effect;                                    // a video instead
        if (!o.transition_effect || (key === "transition_duration" && o.transition_duration === 1)) delete o.transition_duration;
        if (key === "transition_duration" && Number.isFinite(o.transition_duration)) o.transition_duration = Math.min(isBD() ? Infinity : 1800, Math.max(0.2, o.transition_duration));   // (as a menu's length; §317)
      },
    });
    // a drawn highlight: its form, filled or not, where it is
    el.querySelectorAll("[data-hla]").forEach((inp) => (inp.onchange = () => commit((p) => {
      const a = find(p).buttons[sel.i].highlight_area, k = inp.dataset.hla;
      if (!a) return;
      if (k === "form") { if (inp.value === "ellipse") a.form = "ellipse"; else delete a.form; }
      else if (k === "filled") { if (inp.checked) delete a.filled; else a.filled = false; }
      else if (inp.value !== "") a[k] = Math.max(k === "w" || k === "h" ? 4 : 0, Math.round(Number(inp.value)));
    })));
    const thSet = (fn) => commit((p) => { const o = find(p).buttons[sel.i]; fn(o); });
    if ($("#th-edit")) $("#th-edit").onclick = editChapterPicture;
    if ($("#th-on")) $("#th-on").onchange = (e) => thSet((o) => {
      if (!e.target.checked) { delete o.thumbnail; return; }
      const w = 144, h = Math.round(w * (P().disc.aspect === "4:3" ? 3 / 4 : 9 / 16) * discH() / 480);
      o.thumbnail = { x: Math.min(o.x, 720 - w), y: Math.max(0, Math.min(o.y - h - 8, discH() - h)), w, h };
    });
    el.querySelectorAll("[data-th]").forEach((inp) => (inp.onchange = () => thSet((o) => {
      const k = inp.dataset.th, raw = inp.value === "" ? undefined : Number(inp.value);
      // (the rectangle the project takes, said when brought into it; §310)
      const lim = { x: [0, 719], y: [0, 575], w: [1, 720], h: [1, 576] }[k];
      const v = lim && raw !== undefined ? clampSay(raw, ...lim, true, fieldName(inp)) : raw === undefined || Number.isFinite(raw) ? raw : undefined;
      if (v === undefined && k === "time") delete o.thumbnail.time; else if (v !== undefined) o.thumbnail[k] = k === "time" ? Math.max(0, v) : v;
    })));
    if ($("#th-anim")) $("#th-anim").onchange = (e) => thSet((o) => {
      if (e.target.checked) { o.thumbnail.animated = true; delete o.thumbnail.mask_image; } else delete o.thumbnail.animated;
    });
    if ($("#th-mask")) $("#th-mask").onchange = (e) => thSet((o) => {
      const v = e.target.value, th = o.thumbnail;
      delete th.mask; delete th.mask_image;
      if (v === "rounded" || v === "ellipse") th.mask = v;
      if (v === "picture") th.mask_image = mediaOf("image")[0];
    });
    if ($("#th-mask-image")) $("#th-mask-image").onchange = (e) => thSet((o) => {
      if (e.target.value === "__none__") delete o.thumbnail.mask_image; else o.thumbnail.mask_image = e.target.value;
    });
    // outline / shadow: checkbox + colour + size
    const style = () => commit((p) => {
      const o = (sel.kind === "button" ? find(p).buttons : find(p).texts)[sel.i];
      for (const [k, cb, col, num, nk, def] of [["outline", "#st-outline", "#st-outline-c", "#st-outline-w", "outline_width", 2],
        ["shadow", "#st-shadow", "#st-shadow-c", "#st-shadow-o", "shadow_offset", 3]]) {
        if ($(cb).checked) {
          o[k] = $(col).value.toUpperCase() + (k === "shadow" ? "B0" : "");
          // (an outline 1 to 150 px, a shadow 0 to 720 px: 0 is right under
          // the letters; said when brought into it; §310)
          const raw = $(num).value === "" ? def : Number($(num).value);
          const n = clampSay(raw, k === "shadow" ? 0 : 1, k === "shadow" ? 720 : 150, true, t(k)) ?? def;
          if (n !== def) o[nk] = n; else delete o[nk];
        } else { delete o[k]; delete o[nk]; }
      }
    });
    el.querySelectorAll("#st-outline, #st-outline-c, #st-outline-w, #st-shadow, #st-shadow-c, #st-shadow-o").forEach((x) => (x.onchange = style));
    // bold / italic (the faces the family has), letter spacing, kerning
    const face = () => commit((p) => {
      const o = (sel.kind === "button" ? find(p).buttons : find(p).texts)[sel.i];
      for (const [k, id] of [["bold", "#st-bold"], ["italic", "#st-italic"]]) { if ($(id).checked) o[k] = true; else delete o[k]; }
      const ls = clampSay(Number($("#st-tracking").value) || 0, -720, 720, true, t("letter_spacing"));
      if (ls) o.letter_spacing = ls; else delete o.letter_spacing;
      if ($("#st-kerning").checked) delete o.kerning; else o.kerning = false;
    });
    el.querySelectorAll("#st-bold, #st-italic, #st-tracking, #st-kerning").forEach((x) => (x.onchange = face));
    if ($("#st-bold")) fontFaces(it.font).then((f) => {
      for (const [k, id] of [["bold", "#st-bold"], ["italic", "#st-italic"]]) {
        const box = $(id);
        if (!box || !f) continue;
        const has = f.faces[k] && (k !== "bold" || !it.italic || f.faces.bold_italic) && (k !== "italic" || !it.bold || f.faces.bold_italic);
        if (!has && !box.checked) { box.disabled = true; box.parentElement.title = t("no_face"); }
      }
    });
    // picking an image: start at a width that keeps the whole picture on screen
    const imgSel = el.querySelector("select[data-k=image]");
    if (imgSel) imgSel.addEventListener("change", async () => {
      const path = imgSel.value === "__none__" ? null : imgSel.value;
      let width = null;
      if (path) {
        const info = await probe(path), sx = displayW() / 720;
        const nw = info.width || 160, nh = info.height || 160;
        width = Math.round(Math.max(8, Math.min(nw / sx, 160, 720 - it.x, Math.floor((discH() - it.y) * nw / nh / sx) - 1)));
      }
      commit((p) => {
        const o = find(p).buttons[sel.i];
        if (path) { o.image = path; o.width = width; }
        else { delete o.image; delete o.width; delete o.highlight; if (!o.label) o.label = "BUTTON"; }
      });
    });
    $("#del-el").onclick = () => {
      if (sel.kind === "button" && menu.buttons.length <= 1) { sayNote(t("why_last_button")); return; }      // (§331)
      commit((p) => { (sel.kind === "button" ? find(p).buttons : find(p).texts).splice(sel.i, 1); });
      S.element = null; renderAll();
    };
    return;
  }
  const namesTi = namesTitleOf(menu);
  const none = [["__none__", t("none")]];
  // (a menu that holds its picture has no loop point or fade-out: those
  // fields are greyed while it does, with the reason; one that still holds
  // a value stays open to clear it, and the clash is said under the box; §333)
  const stillClash = menu.still ? ["loop_point", "fade_out", "buttons_at_loop"].filter((k) => menu[k]).map((k) => t("nl_fx_page", { id: t(k) })) : [];
  const stillOff = (k) => (menu.still && !menu[k] ? `disabled title="${esc(t("still_off_hint"))}"` : "");
  el.innerHTML = `<h2>${t("prop_menu")}</h2><div class="hint">${esc(t("nothing_selected"))}</div>
    ${namesTi ? `${namesStaleHtml(namesTi.id)}<button class="small" id="names-remake" title="${esc(t("names_remake_hint"))}">${esc(t("names_remake"))}</button>` : ""}<h3></h3>
    <label class="field"><span>${t("id")}</span><input id="menu-id" value="${esc(menu.id)}"></label>
    <label class="field"><span>${t("background")}</span>${selectHtml("background", [...none, ...mediaOf("image").map((x) => [x, x])], menu.background || "__none__")}</label>
    <label class="field"><span>${t("background_video")}</span>${selectHtml("background_video", [...none, ...mediaOf("video").map((x) => [x, x])], menu.background_video || "__none__")}</label>
    ${menu.background || menu.background_video ? `<div id="bg-adjust">${adjustHtml(menu.background_adjust)}</div>` : ""}
    <div class="grid2">
      <label class="field"><span>${t("background_color")}</span><input type="color" data-k="background_color" value="${esc(String(themed(menu, "background_color", "#000000")).slice(0, 7))}"></label>
      <label class="field"><span>${t("text_color")}</span><input type="color" data-k="text_color" value="${esc(String(themed(menu, "text_color", "#FFFFFF")).slice(0, 7))}"></label>
      <label class="field"><span>${t("font_size")}</span><input type="number" data-k="font_size" min="2" max="576" value="${menu.font_size || ""}" placeholder="${themed(null, "font_size", 32)}"><div class="hint">${esc(t("size_hint"))}</div></label>
      <label class="field"><span>${t("duration")}</span><input type="number" data-k="duration" min="1" ${isBD() ? "" : 'max="1800"'} step="0.1" value="${menu.duration || ""}" placeholder="${!menu.background_video && !menu.audio && P().disc?.theme?.menu_duration ? P().disc.theme.menu_duration : t("auto")}"><div class="hint">${esc(t("duration_hint"))}</div></label>
    </div>
    <label class="field"><span>${t("music")}</span>${selectHtml("audio", [...none, ...mediaOf("audio").map((x) => [x, x])], menu.audio || "__none__")}</label>
    ${colourSetHtml(menu)}
    <label class="field"><span>${t("highlight_width")}</span><input type="number" data-k="highlight_width" min="1" max="576" step="1" style="width:90px" value="${menu.highlight_width ?? ""}" placeholder="${themed(null, "highlight_width", 3)}"><div class="hint">${esc(t("highlight_width_menu_hint"))}</div></label>
    <label class="field"><span>${t("highlight_style")}</span>${selectHtml("highlight_style", [["__none__", P().disc.theme?.highlight_style ? t("hl_menu_theme", { k: t("hl_" + P().disc.theme.highlight_style) }) : t("hl_auto")], ...["underline", "shape", "frame"].map((k) => [k, t("hl_" + k)])], menu.highlight_style || "__none__", 'id="menu-hl"')}<div class="hint">${esc(t("hl_menu_hint"))}</div></label>
    <h3>${t("playback")}</h3>
    <label class="field"><span>${t("loop")}</span>${selectHtml("loop", [["forever", t("loop_forever")], ...[1, 2, 3, 5, 10].map((n) => [String(n), t("loop_n", { n })])], String(menu.loop || "forever"))}</label>
    ${menu.loop && menu.loop !== "forever" ? `<label class="field"><span>${t("menu_end")}</span>${selectHtml("end_action", actionOptions({ forButton: false, includeChapters: true, allowPlayAll: true }), menu.end_action || "stop")}${menu.end_action ? "" : `<div class="hint warn" id="menu-end-unset">${esc(t("menu_end_unset"))}</div>`}</label>` : ""}
    <div class="grid2">
      <label class="field"><span>${t("loop_point")}</span><input type="number" data-k="loop_point" min="0" step="0.1" value="${menu.loop_point ?? ""}" placeholder="0" ${stillOff("loop_point")}></label>
      <label class="field"><span>${t("fade_in")}</span><input type="number" data-k="fade_in" min="0" step="0.1" value="${menu.fade_in ?? ""}" placeholder="0"></label>
      <label class="field"><span>${t("fade_out")}</span><input type="number" data-k="fade_out" min="0" step="0.1" value="${menu.fade_out ?? ""}" placeholder="0" ${stillOff("fade_out")}><div class="hint">${esc(t("menu_fade_hint"))}</div></label>
    </div>
    ${menu.loop_point || menu.fade_in ? `<label class="field"><span></span><label><input type="checkbox" id="btn-at-loop" ${menu.buttons_at_loop ? "checked" : ""}> ${t("buttons_at_loop")}</label></label>` : ""}
    <label class="field"><span></span><label><input type="checkbox" data-k="still" ${menu.still ? "checked" : ""}> ${t("menu_still")}</label><div class="hint">${esc(t("menu_still_hint"))}</div>${stillClash.length ? `<div class="hint warn" id="still-clash">${esc(t("err_still_moving", { what: stillClash.join(t("nl_fx_sep")) }))}</div>` : ""}</label>
    ${(P().titles || []).some((ti) => ti.remote_menu === menu.id) ? `<label class="field"><span>${t("popup_shows")}</span>${selectHtml("popup_shows", [["__none__", t("popup_buttons")], ["all", t("popup_all")]], menu.popup_shows || "__none__")}<div class="hint">${esc(t("popup_shows_hint"))}</div></label>` : ""}
    ${isBD() ? "" : `<label class="field"><span>${t("return_to")}</span>${selectHtml("return_to", [...none, ...allMenuIds().filter((id) => id !== menu.id).map((id) => [id, t("menu_item", { m: menuName(id) })])], menu.return_to || "__none__")}<div class="hint">${esc(t("return_to_hint"))}</div></label>`}
    ${menu.psd ? `<label class="field"><span>Photoshop</span><div class="row"><span class="mono shrink" style="overflow:hidden;text-overflow:ellipsis">${esc(menu.psd)}</span><button class="small shrink" id="psd-edit">${t("cmd_edit_psd")}</button><button class="small shrink" id="psd-again">${t("reimport")}</button></div><div class="hint">${esc(t("reimport_hint"))}</div></label>` : ""}
    <label class="field"><span>${t("default_button")}</span>${selectHtml("default_button", [["__none__", t("auto")], ...(menu.buttons || []).map((b) => [b.id, `${b.id} (${b.label || b.image || ""})`])], menu.default_button || "__none__")}</label>
    <label class="field"><span></span><label><input type="checkbox" id="remember-btn" ${menu.remember_button === false ? "" : "checked"}> ${t("remember_button")}</label></label>
    <label class="field"><span>${t("button_offset")}</span><input type="number" data-k="button_offset" min="0" max="${offsetMax(menu)}" value="${menu.button_offset || ""}" placeholder="0"><div class="hint">${esc(t("button_offset_hint"))}</div></label>
    ${uopsHtml(menu, "menu")}
    ${orderHtml(t("order_menu"))}
    <h3></h3><button class="danger" id="del-menu">${t("delete")}</button>`;
  bindFields(el, find, {
    numeric: ["font_size", "duration", "loop_point", "fade_in", "fade_out", "button_offset", "highlight_width"],
    onAfter: (p, key, val) => {
      const mm = find(p);
      // (a number in its range, emptied for the default: a length from 1 s
      // (1800 s at most on a DVD), a fade-out from 0 (the build checks it
      // against the length); DECISIONS §181, §317)
      const inRange = (v, lo, hi, whole) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, whole ? Math.round(v) : v)) : undefined);
      for (const [k, lo, hi, whole] of [["duration", 1, isBD() ? Infinity : 1800], ["fade_out", 0, Infinity]]) {
        if (key !== k) continue;
        const n = inRange(val, lo, hi, whole);
        if (n === undefined || (k === "fade_out" && !n)) delete mm[k]; else mm[k] = n;
      }
      // (a size 2 to 576, a highlight 1 to 576 px, an offset that keeps the
      // last button's number at 99 or under: said when brought into it; §310)
      if (key === "font_size" || key === "highlight_width" || key === "button_offset") {
        const [lo, hi] = key === "font_size" ? [2, 576] : key === "highlight_width" ? [1, 576] : [0, offsetMax(mm)];
        const n = clampSay(val, lo, hi, true, fieldName(el.querySelector(`[data-k="${key}"]`)));
        if (n === undefined) delete mm[key]; else mm[key] = n;
      }
      if (key === "button_offset" && !mm.button_offset) delete mm.button_offset;
      if (key === "still" && !val) delete mm.still;
      if (key === "background" && mm.background && mm.background_video) { delete mm.background_video; sayNote(t("bg_video_off")); }
      if (key === "loop") { if (val === "forever") { delete mm.loop; delete mm.end_action; } else mm.loop = Number(val); }
      // (a loop point from 0, a fade-in from 0, as the fade-out; §274, §317)
      if (key === "loop_point" && Number.isFinite(val)) mm.loop_point = Math.max(0, val);
      if (key === "fade_in" && Number.isFinite(val)) mm.fade_in = inRange(val, 0, Infinity);
      if (key === "loop_point" && !mm.loop_point) { delete mm.loop_point; if (!mm.fade_in) delete mm.buttons_at_loop; }
      if (key === "fade_in" && !mm.fade_in) { delete mm.fade_in; if (!mm.loop_point) delete mm.buttons_at_loop; }
    },
  });
  if ($("#psd-again")) $("#psd-again").onclick = () => { S.psdChanged = null; importPsd(menu.psd, menu.id); };
  if ($("#psd-edit")) $("#psd-edit").onclick = editPsd;
  bindColourSet(el, menu);
  if ($("#btn-at-loop")) $("#btn-at-loop").onchange = (e) => commit((p) => { const mm = find(p); if (e.target.checked) mm.buttons_at_loop = true; else delete mm.buttons_at_loop; });
  $("#remember-btn").onchange = (e) => commit((p) => { const mm = find(p); if (e.target.checked) delete mm.remember_button; else mm.remember_button = false; });
  bindUops(el, find);
  bindAdjust(el, find, "background_adjust");
  bindOrder(el, "menus", menu.id);
  if (namesTi) { bindNamesStale(namesTi.id); $("#names-remake").onclick = () => remakeNames(namesTi.id); }
  $("#menu-id").onchange = (e) => {
    const nid = e.target.value.trim(), bad = idProblem(nid, menu.id, allMenuIds());
    if (bad) { refuseField(e.target, bad, menu.id); return; }      // (§332)
    if (nid === menu.id) { e.target.value = menu.id; return; }
    const old = menu.id;
    commit((p) => { renameRefs(p, "menu", old, nid); find(p).id = nid; });
    renameState("menu", old, nid); S.sel.id = nid; renderAll();
  };
  $("#del-menu").onclick = () => deleteItem("menu", menu.id);
}

// ---------------------------------------------------------------- media inspector
// the media chosen in the Project panel, in the order clicked (one unless
// Cmd/Ctrl-clicked); joinChoice: those that are videos
function mediaChoice() {
  if (!S.selectedMedia) return [];
  const list = (S.mediaSels || []).filter((x) => S.media.some((m) => m.path === x));
  return list.includes(S.selectedMedia) ? list : [S.selectedMedia];
}
const joinChoice = () => mediaChoice().filter((x) => mediaOf("video").includes(x));
// Timeline > Join files into one title: the chosen videos, in the order
// chosen, as the clips of a new title; the server says which are converted
// (another size or frame rate than the first) or silent
// (the order can be changed in the dialog: ▲ moves a file up, and the
// dialog asks again for that order; §326)
async function joinFilesBox(order, typed) {
  const late = dialogLate();
  const paths = Array.isArray(order) ? order : joinChoice();
  if (paths.length < 2) return;
  let r;
  try { r = await api("/api/join", { method: "POST", body: { paths } }); } catch (e) { alert(errText(e)); return; }
  if (late()) return;
  const name = (x) => x.replace(/^media\//, "");
  const note = (n) => t(n.code, { file: name(n.file), size: (n.size || "").replace("x", "×"), fps: n.fps ?? "?", to_size: (n.to_size || "").replace("x", "×"), to_fps: n.to_fps ?? "?" });
  openModal(`<h2>${t("cmd_join_files")}</h2><div class="hint">${esc(t("join_hint"))}</div>
    <ol class="join-list">${paths.map((x, i) => `<li class="mono">${esc(name(x))} <button class="small" data-join-up="${i}" ${i ? "" : "disabled"} title="${esc(t("join_up"))}" aria-label="${esc(t("join_up"))}">▲</button></li>`).join("")}</ol>
    ${r.notes.length ? `<ul class="join-notes">${r.notes.map((n) => `<li class="hint ${n.code === "join_no_video" ? "warn" : ""}" data-note="${esc(n.code)}">${esc(note(n))}</li>`).join("")}</ul>` : `<div class="hint" data-note="none">${esc(t("join_same"))}</div>`}
    <label class="field"><span>${t("name")}</span><input id="join-name" value="${esc(typed ?? name(paths[0]).replace(/\.[^.]+$/, ""))}"></label>
    <div class="dlg-buttons"><span class="spacer"></span><button id="join-ok" class="primary" ${r.ok ? "" : "disabled"}>OK</button></div>`);
  document.querySelectorAll("[data-join-up]").forEach((b) => (b.onclick = () => {
    const i = Number(b.dataset.joinUp), next = paths.slice();
    [next[i - 1], next[i]] = [next[i], next[i - 1]];
    joinFilesBox(next, $("#join-name").value);
  }));
  $("#join-ok").onclick = () => {
    const title = $("#join-name").value.trim();
    closeModal();
    let id;
    commit((p) => {
      id = uniqueId("t", (p.titles || []).map((x) => x.id));
      (p.titles = p.titles || []).push({ id, name: title || id, clips: r.clips.map((c) => ({ source: c.source })) });
    });
    S.selectedMedia = null; S.mediaSels = [];
    select("title", id);
  };
}
async function renderMediaInspector(el) {
  const several = mediaChoice();
  if (several.length > 1) {
    const vids = joinChoice();
    el.innerHTML = `<h2>${esc(t("n_files", { n: several.length }))}</h2><ol class="join-list">${several.map((x) => `<li class="mono">${esc(x.replace(/^media\//, ""))}</li>`).join("")}</ol>
      <button class="primary" id="join-files" ${vids.length >= 2 ? "" : "disabled"}>${t("cmd_join_files")}</button><div class="hint">${esc(t("join_hint"))}</div>
      <button id="each-title" ${vids.length ? "" : "disabled"}>${t("add_each_title")}</button>`;
    $("#join-files", el).onclick = joinFilesBox;
    $("#each-title", el).onclick = addEachAsTitle;
    return;
  }
  const path = S.selectedMedia, item = S.media.find((m) => m.path === path);
  if (!item) { S.selectedMedia = null; return renderInspector(); }
  let info = "";
  if (item.kind === "video" || item.kind === "audio") {
    const pr = await probe(path);
    if (S.selectedMedia !== path) return;
    info = pr?.error ? esc(pr.error) : `${pr.duration ? pr.duration.toFixed(2) + " s" : ""} ${pr.width ? `· ${pr.width}×${pr.height}` : ""} ${pr.has_audio ? "· ♪" : ""}`;
  }
  const preview = item.kind === "image" ? `<img src="${imgUrl("file", { path })}" style="width:100%;border-radius:6px">`
    : item.kind === "video" ? `<img src="${imgUrl("frame", { path, t: 1, w: 480 })}" style="width:100%;border-radius:6px">` : "";
  const menu = S.sel.view === "menu" ? curMenu() : null;
  const actions = [];
  if (item.kind === "video") {
    actions.push(`<button class="primary" data-act="title">${t("add_as_title")}</button>`);
    if (menu) actions.push(`<button data-act="vbg">${t("use_as_video_bg")}</button>`);
  }
  if (item.kind === "image") {
    if (menu) actions.push(`<button class="primary" data-act="bg">${t("use_as_bg")}</button>`, `<button data-act="pic">${t("place_on_menu")}</button>`);
    actions.push(`<button data-act="newmenu">${t("new_menu_with_bg")}</button>`);
  }
  if (item.kind === "audio") actions.push(`<button ${menu ? "" : 'class="primary"'} data-act="title">${t("add_as_title")}</button>`);
  if (item.kind === "audio" && menu) actions.push(`<button data-act="music">${t("use_as_music")}</button>`);
  if (item.kind === "design") actions.push(`<button class="primary" data-act="psd">${t("make_menu_from_psd")}</button><div class="hint">${esc(t("import_psd_hint"))}</div>`);
  if (item.kind === "subtitle" && (P().titles || []).length)
    actions.push(`<div class="hint">${t("add_sub_to")}</div>${(P().titles).map((x) => `<button data-act="sub" data-title="${esc(x.id)}">${esc(x.name || x.id)}</button>`).join(" ")}`);
  el.innerHTML = `<h2 style="word-break:break-all">${esc(path)}</h2>${preview}<p class="hint">${esc(item.kind)} · ${fmtBytes(item.bytes)} ${info}</p>
    <div style="display:flex;flex-direction:column;gap:8px">${actions.join("")}</div>`;
  el.querySelectorAll("[data-act]").forEach((b) => (b.onclick = () => mediaAction(b.dataset.act, path, b.dataset.title)));
}
// a title of a video or sound file (the project `p` being changed); returns its id
function addTitleFrom(p, path) {
  const id = uniqueId("t", (p.titles || []).map((x) => x.id));
  (p.titles = p.titles || []).push({ id, name: path.split("/").pop().replace(/\.[^.]+$/, ""), source: path, chapters: ["00:00:00"] });
  return id;
}
// chapter markers the file brings with it become the title's chapters
function takeSourceChapters(id) {
  const ti = (P().titles || []).find((x) => x.id === id);
  if (!ti) return;
  probe(ti.source).then(() => {
    const cur = (P().titles || []).find((x) => x.id === id), list = cur && sourceChapters(cur);
    if (cur && list.length > 1 && (cur.chapters || []).length === 1) commit((p) => setChapters(p.titles.find((x) => x.id === id), list));
  });
}
// Add each as a title: one title per chosen video, in the order chosen, in one step (#238, §338)
function addEachAsTitle() {
  const paths = joinChoice(), n = (P().titles || []).length;
  if (!paths.length) return;
  if (n + paths.length > limitOf("titles")) { alert(limitText("titles")); return; }
  const ids = [];
  commit((p) => { for (const path of paths) ids.push(addTitleFrom(p, path)); });
  ids.forEach(takeSourceChapters);
  S.selectedMedia = null; S.mediaSels = [];
  select("title", ids[0]);
}
function mediaAction(act, path, titleId) {
  const name = path.split("/").pop().replace(/\.[^.]+$/, "");
  if (act === "psd") return importPsd(path, uniqueId(name.replace(/[^A-Za-z0-9_-]+/g, "_").toLowerCase() || "menu", allMenuIds()));
  if (act === "title") {
    // (a template's title waits for its video: offered first; §458)
    const empty = (P().titles || []).find(isSlot);
    if (empty && confirm(t("slot_offer", { t: titleName(empty.id) }))) { S.selectedMedia = null; fillSlot(empty.id, path); return; }
    if (refuseAtLimit("titles", (P().titles || []).length)) return;
    let id;
    commit((p) => { id = addTitleFrom(p, path); });
    takeSourceChapters(id);
    S.selectedMedia = null; return select("title", id);
  }
  if (act === "pic") { S.selectedMedia = null; return placeMenuPicture(path); }
  if (act === "newmenu") {
    addBlankMenu(uniqueId("menu", allMenuIds())); const mid = S.sel.id;
    commit((p) => { p.menus.find((x) => x.id === mid).background = path; });
    S.selectedMedia = null; return renderAll();
  }
  const mid = S.sel.id;
  commit((p) => {
    const mm = (p.menus || []).find((x) => x.id === mid);
    if (act === "bg") { mm.background = path; delete mm.background_video; }
    if (act === "vbg") mm.background_video = path;
    if (act === "music") mm.audio = path;
    if (act === "sub") { const ti = p.titles.find((x) => x.id === titleId); (ti.subtitles = ti.subtitles || []).push({ file: path }); }
  });
  S.selectedMedia = null; renderAll();
}

// ---------------------------------------------------------------- uploads
function pickFiles() {
  const inp = document.createElement("input");
  inp.type = "file"; inp.multiple = true;
  inp.onchange = () => uploadFiles([...inp.files]);
  inp.click();
}
// (resolves to the project paths of the files that arrived)
function uploadFiles(files) {
  return Promise.all(files.map((f) => new Promise((resolve) => {
    S.uploads[f.name] = 0; renderSidebar();
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload?" + new URLSearchParams({ name: f.name }));
    xhr.setRequestHeader("X-Oncemore-Token", S.token);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) { S.uploads[f.name] = Math.round((e.loaded / e.total) * 100); renderSidebar(); } };
    xhr.onload = () => {
      delete S.uploads[f.name];
      try {
        const r = JSON.parse(xhr.responseText);
        if (xhr.status === 200) {
          S.media = r.media; S.selectedMedia = r.path;
          const old = "media/" + f.name, n = r.path !== old && assetRefs().get(old);
          // (the very same file again is nothing to ask about)
          const size = (x) => r.media.find((m) => m.path === x)?.bytes;
          if (n && size(old) !== undefined && size(old) !== size(r.path) && confirm(t("same_name_ask", { name: f.name, now: r.path.replace(/^media\//, "") }))) {
            commit((p) => replaceAssetRefs(p, old, r.path)); S.probes = {}; refreshEncodeStatus();
          }
          if (S.psdAfterUpload?.delete(f.name)) mediaAction("psd", r.path);
          resolve(r.path);
        }
        else { S.psdAfterUpload?.delete(f.name); alert(errText(r)); resolve(null); }
      } catch (e) { S.psdAfterUpload?.delete(f.name); alert(xhr.statusText); resolve(null); }
      renderSidebar(); renderInspector();
    };
    xhr.onerror = () => { delete S.uploads[f.name]; S.psdAfterUpload?.delete(f.name); renderSidebar(); resolve(null); };
    xhr.send(f);
  }))).then((paths) => paths.filter(Boolean));
}
// File > Import as …: choose files, bring them into the project, then use them
function pickUpload(accept, multiple, then) {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = accept; inp.multiple = multiple;
  inp.onchange = async () => { const paths = await uploadFiles([...inp.files]); if (paths.length) then(paths); };
  inp.click();
}
let dragDepth = 0;
window.addEventListener("dragenter", (e) => { if (P() && e.dataTransfer?.types?.includes("Files")) { dragDepth++; $("#drop-overlay").hidden = false; } });
window.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("#drop-overlay").hidden = true; } });
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => {
  e.preventDefault(); dragDepth = 0; $("#drop-overlay").hidden = true;
  // (recordings dropped on the New project dialog: Quick disc with them; §301)
  if (!P() && S.dir && $("#modal").hidden && [...(e.dataTransfer?.files || [])].some((f) => QD_VIDEO.test(f.name))) return quickDiscBox(e.dataTransfer.files);
  if (!P() || !e.dataTransfer?.files?.length) return;
  // a layered Photoshop file dropped in becomes a menu, as in the classic apps; with Alt (⌥) it is just a picture
  const files = [...e.dataTransfer.files];
  // (added to those still on their way: a second drop keeps the first's; §275)
  if (!e.altKey) S.psdAfterUpload = new Set([...(S.psdAfterUpload || []), ...files.filter((f) => /\.ps[db]$/i.test(f.name)).map((f) => f.name)]);
  uploadFiles(files);
});

// ---------------------------------------------------------------- check & build
// what Build makes: the format chosen in the Build panel, else the project's authoring mode
function buildFormat() { return S.buildFormat || P()?.disc?.format || "dvd"; }
// a title's scan choices: a Blu-ray keeps no fields (interlaced becomes frames), so
// it offers that choice only when the title already has it
function scanOptions(ti) {
  return [["__none__", t("scan_auto")], ["progressive", t("scan_progressive")],
    ...(!isBD() || ti.scan === "interlaced" ? [["interlaced", t("scan_interlaced")]] : []),
    ...(P().disc.standard === "NTSC" ? [["pulldown", t("scan_pulldown")], ["ivtc", t("scan_ivtc")]] : [])];
}
// the project is made for a Blu-ray (its authoring mode): DVD-only settings say so
function isBD() { return P()?.disc?.format === "bluray"; }
// The most of each a project may have (the schema's maxItems, from the
// server: one number for the Add buttons and the check; §254): `full(k, n)`
// is true once `n` reach it, and an Add button there is disabled and says
// so (`limitAttrs`, `limitNote`); a way in without its button says it too.
function limitOf(k) {
  const l = S.limits && S.limits[isBD() ? "bluray" : "dvd"];
  return l && Number.isFinite(l[k]) ? l[k] : Infinity;
}
function full(k, n) { return n >= limitOf(k); }
function limitText(k) { return t("limit_reached", { n: limitOf(k) }); }
function limitAttrs(k, n, enabled = true) {
  return full(k, n) ? `disabled data-limit="${k}" title="${esc(limitText(k))}"` : enabled ? "" : "disabled";
}
function limitNote(k, n) { return full(k, n) ? `<div class="hint warn" data-limit-note="${k}">${esc(limitText(k))}</div>` : ""; }
function refuseAtLimit(k, n) {
  if (!full(k, n)) return false;
  alert(limitText(k));
  return true;
}
async function runCheck() {
  const late = dialogLate();
  // (the server checks the project saved: never an older file than the page shows)
  if (!(await savedOrSay())) return;
  if (late()) return;
  // (Cancel, ✕ or Esc: the check is stopped on the server and its answer
  // dropped, no dialog of its own coming back later; §289)
  openModal(`<h2>${t("check")}</h2><p class="muted">${esc(t("checking_wait"))}</p>
    <div class="dlg-buttons"><span class="spacer"></span><button id="check-cancel">${esc(t("cancel"))}</button></div>`);
  const stopId = `ck-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  let gone = false;
  S.onModalGone = () => { gone = true; api("/api/stop", { method: "POST", body: { stop_id: stopId } }).catch(() => {}); };
  $("#check-cancel").onclick = closeModal;
  const fmt = buildFormat();       // (checked as it is built: DVD, Blu-ray or the web version)
  try {
    const checked = JSON.stringify(S.project);
    let r;
    try { r = await api("/api/validate", { method: "POST", body: { format: fmt, stop_id: stopId } }); }
    catch (e) { if (gone) return; throw e; }
    if (gone) return;
    S.onModalGone = null;
    const s = r.summary;
    S.checkedProject = checked;           // (the next step is Build until the project changes: §199)
    if (S.leftTab !== "build") renderSidebar();
    renderAssist();
    openModal(`<h2>✓ ${t("check_ok")}</h2>
      <p>${t("estimated")}: <b>${fmtBytes(s.estimated_bytes)}</b> ${t("of")} ${fmtBytes(s.capacity_bytes)}</p>
      ${budgetHtml(s)}
      <p>${t(fmt === "dvd" ? "video_avg" : "video_peak")}: <b>${(s.video_bps / 1e6).toFixed(2)} Mbit/s</b></p>
      ${s.warnings.length ? `<h3>${t("warnings")}</h3><ul class="issues">${s.warnings.map((w) => `<li>${esc(warnText(w, s.warning_codes))}</li>`).join("")}</ul>` : ""}
      <div class="dlg-buttons"><span class="hint">${esc(t("next_build"))}</span><span class="spacer"></span>${fmt === "dvd" && (Object.values(s.warning_codes || {}).some((c) => /^low_rate/.test(c.code)) || (s.warnings || []).some((w) => VERY_LOW_RE.test(w))) ? splitButtonHtml() : ""}${S.leftTab === "build" ? "" : `<button id="check-build" class="primary">${esc(t("build"))}</button>`}</div>`);
    const go = $("#check-build");
    if (go) go.onclick = () => { closeModal(); runCommand("ws_build"); };
    bindSplitButton();
  } catch (e) {
    S.onModalGone = null;
    // (a size that does not fit comes with an empty list of issues: its own
    // message is said, not "0 problems"; §305)
    if (e.data?.issues?.length) showIssues(e.data.issues);
    else {
      // (a DVD too full for one disc: it can be made into two; §305)
      const full = fmt === "dvd" && ["not_fit", "not_fit_full", "estimate_too_big"].includes(errFields(e).code);
      openModal(`<h2>${esc(errText(e))}</h2>${hintText(e) ? `<p class="hint">${esc(hintText(e))}</p>` : ""}${full ? `<div class="dlg-buttons"><span class="spacer"></span>${splitButtonHtml()}</div>` : ""}`);
      bindSplitButton();
    }
  }
}
// Split into two discs (§305): offered where the check says the DVD is too
// full (or its picture too thin); two projects beside this one, which stays
function splitButtonHtml() { return `<button id="split-disc" title="${esc(t("split_disc_hint"))}">${esc(t("split_disc"))}</button>`; }
function bindSplitButton() { const b = $("#split-disc"); if (b) b.onclick = () => splitDisc(); }
async function splitDisc() {
  const late = dialogLate();
  if (!(await savedOrSay())) return;
  if (late()) return;
  openModal(`<h2>${esc(t("split_disc").replace(/…$/, ""))}</h2><p>${esc(t("split_ask"))}</p>
    <div class="dlg-buttons"><span class="spacer"></span><button id="split-cancel">${esc(t("cancel"))}</button><button id="split-go" class="primary">${esc(t("split_go"))}</button></div>`);
  $("#split-cancel").onclick = closeModal;
  $("#split-go").onclick = async () => {
    const go = $("#split-go");
    go.disabled = true; go.textContent = t("split_working");
    try {
      const r = await api("/api/split_disc", { method: "POST", body: { texts: { next: t("split_next"), prev: t("split_prev"), back: t("split_back") } } });
      const c = r.cut;
      const where = c.kind === "title" ? t("split_where_title", { title: c.after }) : t("split_where_chapter", { title: c.title, time: fmtTime(c.at, false) });
      openModal(`<h2>✓ ${esc(t("split_done"))}</h2><p>${esc(where)}</p>
        <ul class="split-discs">${r.discs.map((d, i) => `<li><b>${esc(t("split_disc_n", { n: i + 1 }))}</b> <span class="mono">${esc(d.folder)}</span><br><span class="muted">${esc(d.titles.join(", "))} · ${fmtBytes(d.estimated_bytes)} ${t("of")} ${fmtBytes(d.capacity_bytes)} · ${(d.video_bps / 1e6).toFixed(2)} Mbit/s</span></li>`).join("")}</ul>
        ${r.notes.length ? `<h3>${t("warnings")}</h3><ul class="issues">${r.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
        <div class="dlg-buttons"><span class="spacer"></span>${r.discs.map((d, i) => `<button class="split-open" data-i="${i}">${esc(t("split_open", { n: i + 1 }))}</button>`).join("")}<button id="split-close" class="primary">${esc(t("ok"))}</button></div>`);
      $("#split-close").onclick = closeModal;
      for (const b of document.querySelectorAll(".split-open")) b.onclick = async () => {
        if (!(await leaveProjectOk())) return;
        try { closeModal(); projectSwitched(await api("/api/switch", { method: "POST", body: { path: r.discs[+b.dataset.i].folder } })); } catch (e) { alert(errText(e)); }
      };
    } catch (e) {
      openModal(`<h2>${esc(errText(e))}</h2><p class="hint">${esc(t("split_nothing"))}</p>`);
    }
  };
}
// the bit budget: a bar of the whole disc (each title, the menus, the disc's
// own files, what is left) and each title's rates and size, before encoding
function budgetHtml(s) {
  const b = s.budget, cap = b.capacity, pct = (n) => (n / cap) * 100;
  const parts = [...b.titles.map((x, i) => ({ cls: `title${i % 2 ? " alt" : ""}`, bytes: x.bytes, name: x.name || x.id })),
    { cls: "menus", bytes: b.menus, name: t("budget_menus") }, { cls: "other", bytes: b.other, name: t("budget_other") }];
  const info = Object.fromEntries(s.titles.map((x) => [x.id, x]));
  const row = (name, len, video, audio, bytes, extra = "") => `<tr><td>${esc(name)}</td><td>${len}</td><td>${video}</td><td>${audio}</td><td>${fmtBytes(bytes)}</td><td>${pct(bytes).toFixed(1)}%</td>${extra}</tr>`;
  return `<div class="budget" id="budget" role="img" aria-label="${esc(t("budget"))}">${parts.filter((x) => x.bytes > 0).map((x) =>
    `<div class="seg ${x.cls}" style="width:${pct(x.bytes)}%" title="${esc(x.name)} · ${fmtBytes(x.bytes)}"></div>`).join("")}</div>
    ${rateTimelineHtml(s)}
    <table class="budget-table mono"><tr><th>${t("col_name")}</th><th>${t("col_length")}</th><th>${t("budget_video")}</th><th>${t("budget_audio")}</th><th>${t("budget_size")}</th><th>${t("budget_share")}</th><th></th></tr>
      ${b.titles.map((x) => row(x.name || x.id, `${x.seconds.toFixed(1)}s`, `${(x.video_bps / 1e6).toFixed(2)}`, `${Math.round(x.audio_bps / 1000)}k`, x.bytes,
        `<td class="muted">${info[x.id] ? `${info[x.id].chapters.length} ch · ${esc(info[x.id].audio)}` : ""}</td>`)).join("")}
      ${b.menus ? row(t("budget_menus"), "", "", "", b.menus) : ""}
      ${b.other ? row(t("budget_other"), "", "", "", b.other) : ""}
      ${row(t("budget_free"), "", "", "", b.free)}</table>`;
}
// the planned rates over time (§250): the titles one after another, each as
// wide as it lasts and as high as its video rate with its sound on top, its
// chapters ticked below; the dashed line is the disc's video rate
function rateTimelineHtml(s) {
  const ts = s.budget.titles, total = ts.reduce((a, x) => Math.max(a, (x.start ?? 0) + x.seconds), 0);
  if (!(total > 0)) return "";
  const W = 1000, H = 120, top = Math.max(...ts.map((x) => x.video_bps + x.audio_bps), s.video_bps) * 1.15;
  const X = (sec) => (sec / total) * W, Y = (bps) => H - (bps / top) * H;
  const info = Object.fromEntries(s.titles.map((x) => [x.id, x]));
  const bars = ts.map((x, i) => {
    const x0 = X(x.start ?? 0), w = Math.max(1, X(x.seconds)), tip = `${x.name || x.id} · ${fmtTime(x.seconds, false)} · ${(x.video_bps / 1e6).toFixed(2)} + ${Math.round(x.audio_bps / 1000)}k`;
    const ticks = ((info[x.id] || {}).chapters || []).filter((c) => c > 0 && c < x.seconds).map((c) => `<line class="rt-ch" x1="${(x0 + X(c)).toFixed(1)}" x2="${(x0 + X(c)).toFixed(1)}" y1="${H}" y2="${H + 6}"/>`).join("");
    return `<g class="rt-title${i % 2 ? " alt" : ""}" data-rt="${esc(x.id)}"><title>${esc(tip)}</title>
      <rect class="rt-video" x="${x0.toFixed(1)}" y="${Y(x.video_bps).toFixed(1)}" width="${w.toFixed(1)}" height="${(H - Y(x.video_bps)).toFixed(1)}"/>
      <rect class="rt-audio" x="${x0.toFixed(1)}" y="${Y(x.video_bps + x.audio_bps).toFixed(1)}" width="${w.toFixed(1)}" height="${(Y(x.video_bps) - Y(x.video_bps + x.audio_bps)).toFixed(1)}"/>${ticks}</g>`;
  }).join("");
  return `<div class="rate-timeline"><div class="muted">${esc(t("rt_heading"))}</div>
    <svg id="rate-timeline" viewBox="0 -2 ${W} ${H + 10}" preserveAspectRatio="none" role="img" aria-label="${esc(t("rt_heading"))}">${bars}
      <line class="rt-avg" x1="0" x2="${W}" y1="${Y(s.video_bps).toFixed(1)}" y2="${Y(s.video_bps).toFixed(1)}"/></svg>
    <div class="rt-axis mono muted"><span>0:00:00</span><span>${esc(t("rt_scale", { m: (top / 1e6).toFixed(1) }))}</span><span>${fmtTime(total, false)}</span></div></div>`;
}
// (jobOnly: a job's progress, from its polling: only the buttons at the top
// and the job's cards are drawn again, so what is being typed or chosen in
// the panel meanwhile stays; DECISIONS §260)
function renderBuild(m, jobOnly = false) {
  const job = S.job;
  const evs = S.jobEvents;
  const steps = [], progress = {}, details = {};
  for (const e of evs) {
    if (e.event === "step") steps.push(e);
    if (e.event === "progress") { progress[`${e.step}:${e.item ?? ""}`] = e.fraction; details[`${e.step}:${e.item ?? ""}`] = e; }
  }
  const result = evs.find((e) => e.event === "result"), error = evs.find((e) => e.event === "error");
  const logs = evs.filter((e) => e.event === "log").map((e) => `${e.level === "warn" ? "⚠ " : ""}${e.message}`);
  const d = P().disc, fmt = buildFormat(), kind = S.buildKind || "iso";
  const topHtml = `<button id="btn-check">${esc(t("check_project"))}</button><span class="spacer"></span>
      <button class="primary build-go" id="start" ${job && !job.done ? "disabled" : ""}>${job && !job.done ? t("building") : t("build")}</button>
      ${job && !job.done && (job.pausable || job.paused) && steps.at(-1)?.step !== "burn" ? `<button id="pause-job" ${job.cancelling ? "disabled" : ""}>${t(job.paused ? "resume_job" : "pause_job")}</button>` : ""}
      ${job && !job.done ? `<button id="cancel-job" ${job.cancelling ? "disabled" : ""}>${t(job.cancelling ? "cancelling" : "cancel_job")}</button>` : ""}
      <button id="queue-add" title="${esc(t("queue_add_hint"))}" ${kind === "disc" && fmt !== "web" && fmt !== "mp4" ? "disabled" : ""}>${t("queue_add")}</button>`;
  // (what came last is on top: a disc of many titles has more steps than the panel shows; §459)
  const jobHtml = `${job && !job.done && job.lost ? `<p class="hint warn" id="job-lost">${esc(t("job_lost"))}</p>` : ""}${result ? `<div class="card result-ok" style="max-width:720px"><h2>✓ ${t("build_done")}</h2>
      ${job?.of && job.of !== JSON.stringify(S.project) ? `<p class="hint warn" id="result-older">${esc(t("result_older"))}</p>` : ""}
      <p class="mono">${esc(result.index || result.mp4 || result.iso || result.video_ts || result.bdmv)}</p><p>${fmtBytes(result.iso_bytes || result.bytes)}</p>
      ${result.burned ? `<p>✓ ${t("burned")}</p>` : ""}
      <button id="reveal">${t(S.platform === "darwin" ? "reveal" : "reveal_other")}</button>
      ${result.warnings?.length ? `<h3>${t("warnings")}</h3><ul class="issues">${result.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}</div>` : ""}
  ${error ? `<div class="card result-err" style="max-width:720px"><h2 id="build-error-head">✕ ${t(error.cancelled ? "build_cancelled" : error.code === "burn_failed" ? "bi_failed" : "build_failed")}</h2>${error.cancelled && errFields(error).message === "Stopped" ? "" : `<p id="build-error">${esc(jobError(error))}</p>`}
      ${jobHint(error) ? `<p class="hint" id="build-error-hint">${esc(jobHint(error))}</p>` : ""}
      ${error.issues ? `<ul class="issues">${error.issues.map((i) => `<li><span class="path" title="${esc(i.path)}">${esc(pathText(i.path))}</span> ${esc(errText(i))}</li>`).join("")}</ul>` : ""}
      ${error.output ? `<pre class="log">${esc(error.output)}</pre>` : ""}</div>` : ""}
  ${steps.length ? `<div class="card" style="max-width:720px">${job ? `<p class="hint" id="job-times">${esc(jobTimes(job))}</p>` : ""}<ul class="steps">${steps.map((s, i) => {
    const f = progress[`${s.step}:${s.item ?? ""}`];
    // (the step a job failed or was stopped in is not done: ✕ at its last progress; §266)
    const failed = i === steps.length - 1 && !!job && job.done && (job.ok === false || !!error);
    const done = !failed && (i < steps.length - 1 || (job && job.done));
    // (a burner that says nothing of its progress: "…" and the time gone by; §188)
    const unknown = !done && !failed && f === undefined && ["burn", "wait"].includes(s.step);
    const pct = done ? 100 : f !== undefined ? Math.round(f * 100) : unknown ? 100 : 0;
    // (a title or menu by its name; the engine's own words, with the id, are the tooltip: §199)
    const item = s.item == null ? "" : s.step === "encode" ? titleName(s.item) : s.step === "menu" ? menuName(s.item) : s.item;
    const label = I18N.en["step_" + s.step] ? t("step_" + s.step, { i: item }) : s.message;
    // (a burn: the writer's speed and buffers when it says them, and the average rate; §257)
    const more = !done && !failed && s.step === "burn" ? burnDetailText(details[`${s.step}:${s.item ?? ""}`]) : "";
    return `<li${failed ? ' class="step-failed"' : ""}><div class="label"><span title="${esc(s.message)}">${esc(label)}</span><span class="muted">${failed ? "✕" : done ? "✓" : unknown ? "…" : pct + "%"}</span></div><div class="progress"><div style="width:${pct}%"></div></div>${more ? `<div class="hint burn-detail">${esc(more)}</div>` : ""}</li>`;
  }).reverse().join("")}</ul></div>` : ""}
  ${logs.length ? `<div class="card" style="max-width:720px"><div class="log">${esc(logs.join("\n"))}</div></div>` : ""}`;
  const bindJob = () => {
    $("#start").onclick = startBuild;
    $("#queue-add").onclick = () => queueAdd(null).catch((e) => alert(errText(e)));
    if ($("#cancel-job")) $("#cancel-job").onclick = async () => {
      if (await cancelJob(steps.at(-1)?.step === "burn") && S.job) { S.job.cancelling = true; renderSidebar(); }
    };
    if ($("#pause-job")) $("#pause-job").onclick = async () => {
      const r = await pauseJob(!S.job.paused);
      if (r != null && S.job) { S.job.paused = r; renderSidebar(); }
    };
    $("#btn-check").onclick = runCheck;
    const rv = $("#reveal");
    if (rv) rv.onclick = () => api("/api/reveal", { method: "POST", body: { path: relPath(result.index || result.mp4 || result.iso || result.video_ts || result.bdmv) } }).catch((e) => alert(errText(e)));
  };
  const top = m.querySelector(".build-top"), jobBox = m.querySelector("#build-job");
  if (jobOnly && top && jobBox) { top.innerHTML = topHtml; jobBox.innerHTML = jobHtml; bindJob(); return; }
  m.innerHTML = `<div class="build-panel">
    <div class="build-top">${topHtml}</div>
    <div id="build-job">${jobHtml}</div>
    ${kind === "disc" && fmt !== "web" && fmt !== "mp4" ? `<div class="hint" id="burn-no-pause">${esc(t("burn_no_pause"))}</div>` : ""}
    <fieldset class="group"><legend>${t("build_format")}</legend>
      <label class="frow"><span class="fl">${t("build_format")}</span><select id="bformat">
        <option value="dvd" ${fmt === "dvd" ? "selected" : ""}>${t("format_dvd")}</option>
        <option value="bluray" ${fmt === "bluray" ? "selected" : ""}>${t("format_bluray")}</option>
        <option value="web" ${fmt === "web" ? "selected" : ""}>${t("format_web")}</option>
        <option value="mp4" ${fmt === "mp4" ? "selected" : ""}>${t("format_mp4")}</option></select></label>
      ${fmt === "mp4" ? `<div class="frow"><span class="fl"></span><span class="hint">${esc(t("mp4_note"))}</span></div>` : ""}
      ${fmt === "web" ? `<div class="frow"><span class="fl"></span><span class="hint">${esc(t("web_note"))}</span></div>
      <label class="frow"><span class="fl">${t("web_height")}</span><select id="webheight">
        ${[480, 720, 1080].map((v) => `<option value="${v}" ${(d.web?.height || 720) === v ? "selected" : ""}>${v}p</option>`).join("")}</select></label>
      <label class="frow"><span class="fl">${t("web_quality")}</span><input type="number" id="webquality" min="1" max="51" step="1" style="width:90px" value="${d.web?.quality ?? ""}" placeholder="21"></label>
      <label class="frow"><span class="fl">${t("web_audio")}</span><select id="webaudio">
        ${["96k", "128k", "160k", "192k", "256k", "320k"].map((v) => `<option ${(d.web?.audio_bitrate || "160k") === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <div class="frow"><span class="fl"></span><span class="hint">${esc(t("web_settings_hint"))}</span></div>` : ""}
      ${fmt === "bluray" ? `<label class="frow"><span class="fl">${t("bd_size")}</span><select id="bdsize">
        ${["BD25", "BD50"].map((v) => `<option ${(d.bluray?.target || "BD25") === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="frow"><span class="fl">${t("bd_picture")}</span><select id="bdvideo">
        ${[["1080", t("bd_1080")], ["720", t("bd_720")]].map(([v, l]) => `<option value="${v}" ${(d.bluray?.video || "1080") === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
      <div class="frow"><span class="fl"></span><span class="hint">${esc(t("bd_note"))}</span></div>` : ""}</fieldset>
    <fieldset class="group"><legend>${t("output")}</legend>
      ${fmt === "mp4" ? `<label class="frow"><span class="fl"></span><span><input type="radio" name="mp4kind" value="titles" ${S.mp4Joined ? "" : "checked"}> ${t("mp4_titles")}</span></label>
      <label class="frow"><span class="fl"></span><span><input type="radio" name="mp4kind" value="joined" ${S.mp4Joined ? "checked" : ""}> ${t("mp4_joined")}</span></label>`
      : fmt === "web" ? `<div class="frow"><span class="fl"></span><span>${t("build_web_folder")}</span></div>` : `
      <label class="frow"><span class="fl"></span><span><input type="radio" name="kind" value="iso" ${kind === "iso" ? "checked" : ""}> ${t("build_iso")}</span></label>
      <label class="frow"><span class="fl"></span><span><input type="radio" name="kind" value="folder" ${kind === "folder" ? "checked" : ""}> ${t(fmt === "bluray" ? "build_bdmv" : "build_folder")}</span></label>
      <label class="frow"><span class="fl"></span><span><input type="radio" name="kind" value="disc" ${kind === "disc" ? "checked" : ""}> ${t(fmt === "bluray" ? "build_bd_disc" : "build_disc")}</span></label>`}
      ${kind === "disc" && fmt !== "web" && fmt !== "mp4" ? `<label class="frow"><span class="fl">${t("burn_speed")}</span>${selectHtml("burn_speed", burnSpeedOptions(), String(d.burn_speed ?? "__none__"), 'id="burnspeed"')}</label>
      <div class="frow"><span class="fl"></span><span class="hint">${esc(t("burn_speed_hint"))}</span></div>` : ""}
      ${kind === "disc" && fmt !== "web" && fmt !== "mp4" ? `<div class="frow"><span class="fl">${t("recorder")}</span>${driveFieldHtml("recorder", false)}</div>
      <div class="frow"><span class="fl"></span><span class="hint">${esc(t("recorder_hint"))}</span></div>` : ""}
      <label class="frow"><span class="fl">${t("output_folder")}</span><input class="mono" id="outfolder" value="${esc(d.output_folder || "")}" placeholder="output" title="${esc(t("output_folder_hint"))}"></label>
      <div class="frow"><span class="fl"></span><span class="hint mono" id="outpath">${esc(outputDir())}</span></div></fieldset>
    <fieldset class="group"><legend>${t("settings")}</legend>
      <label class="frow"><span class="fl"></span><span><input type="checkbox" id="fast" ${S.buildFast ? "checked" : ""}> ${t("fast")}</span></label>
      <label class="frow"><span class="fl"></span><span><input type="checkbox" id="nocache" ${S.buildNoCache ? "checked" : ""}> ${t("no_cache")}</span></label>
      <div class="frow"><span class="fl"></span><span class="hint" id="fast-hint">${esc(t("fast_cache_hint"))}</span></div>
      <label class="frow"><span class="fl">${t("start_at")}</span><input type="time" id="build-at" value="${esc(S.buildAt || "")}"></label>
      <div class="frow"><span class="fl"></span><span class="hint">${esc(t("start_at_hint"))}</span></div></fieldset>
    <fieldset class="group"><legend>${t("disc_info")}</legend>
      <div class="frow"><span class="fl">${t("label")}</span><span>${esc(d.label)}</span></div>
      <div class="frow"><span class="fl">${t("standard")}</span><span>${esc(d.standard)} · ${esc(d.aspect)} · ${esc(fmt === "bluray" ? `${d.bluray?.target || "BD25"} · ${d.bluray?.video === "720" ? "1280×720" : "1920×1080"}` : fmt === "web" ? t("format_web") : fmt === "mp4" ? t("format_mp4") : d.target || "DVD5")}</span></div></fieldset>
  </div>
  <div class="card queue-card" id="queue-box" style="max-width:720px">${queueHtml()}</div>`;
  m.querySelectorAll("input[name=kind]").forEach((r) => (r.onchange = () => { S.buildKind = r.value; renderSidebar(); }));
  $("#bformat").onchange = (e) => { S.buildFormat = e.target.value; renderSidebar(); };
  // (each setting kept apart: BD25 and 1080 are the defaults and leave no key)
  const setBluray = (key, value, dflt) => commit(() => {
    const b = { ...(d.bluray || {}) };
    if (value === dflt) delete b[key]; else b[key] = value;
    if (Object.keys(b).length) d.bluray = b; else delete d.bluray;
  });
  if ($("#bdsize")) $("#bdsize").onchange = (e) => setBluray("target", e.target.value, "BD25");
  if ($("#bdvideo")) $("#bdvideo").onchange = (e) => setBluray("video", e.target.value, "1080");
  // the web version's settings, kept apart in the same way (720, 21 and 160k leave no key; §182)
  const setWeb = (key, value, dflt) => commit(() => {
    const w = { ...(d.web || {}) };
    if (value === dflt || value === undefined) delete w[key]; else w[key] = value;
    if (Object.keys(w).length) d.web = w; else delete d.web;
  });
  if ($("#webheight")) $("#webheight").onchange = (e) => setWeb("height", Number(e.target.value), 720);
  if ($("#webquality")) $("#webquality").onchange = (e) => {
    const v = Number(e.target.value);
    setWeb("quality", e.target.value.trim() === "" || !Number.isFinite(v) ? undefined : Math.min(51, Math.max(1, Math.round(v))), 21);   // (1 to 51; §315)
  };
  if ($("#webaudio")) $("#webaudio").onchange = (e) => setWeb("audio_bitrate", e.target.value, "160k");
  if ($("#recorder")) bindDriveField("recorder", () => { if (S.leftTab === "build") renderSidebar(); });
  // (the output folder and the burn speed are the disc's: saved with it; §200)
  $("#outfolder").onchange = (e) => commit(() => { const v = e.target.value.trim(); if (!v || v === "output") delete d.output_folder; else d.output_folder = v; });
  if ($("#burnspeed")) $("#burnspeed").onchange = (e) => commit(() => { const v = e.target.value; if (v === "__none__") delete d.burn_speed; else d.burn_speed = v === "max" ? "max" : Number(v); });
  m.querySelectorAll("input[name=mp4kind]").forEach((r) => (r.onchange = () => { S.mp4Joined = r.value === "joined"; }));
  $("#fast").onchange = (e) => (S.buildFast = e.target.checked);
  $("#nocache").onchange = (e) => (S.buildNoCache = e.target.checked);
  $("#build-at").onchange = (e) => (S.buildAt = e.target.value);     // (this start only, not saved: §233)
  bindQueue();
  bindJob();
}
// where the builds go: the disc's output folder (relative to the project, or a full path; §200)
function outputDir() {
  const f = P()?.disc?.output_folder || "output";
  return /^([\/]|[A-Za-z]:)/.test(f) || f.startsWith("~") ? f : `${S.dir}/${f}`;
}
// (inside the project folder only: a sibling folder "proj-out" is not "proj"; §275)
const relPath = (abs) => abs.startsWith(S.dir + "/") ? abs.slice(S.dir.length + 1) : abs;
async function startBuild() {
  // (a second click before the server has answered starts nothing; §263)
  if (S.buildStarting) return;
  // (said before hours of encoding, not after; §459)
  if (S.buildKind === "disc" && ["dvd", "bluray"].includes(buildFormat()) && !S.recorder && S.drives && !S.drives.length) {
    if (!confirm(t("no_burner_ask"))) return;
    S.buildKind = "iso"; renderSidebar();
  }
  S.buildStarting = true;
  if ($("#start")) $("#start").disabled = true;
  askToNotify();
  try {
    // (built, and burned, from the project saved: a save that fails stops it)
    if (!(await savedOrSay())) return;
    const r = await api("/api/build", { method: "POST", body: { format: buildFormat(), kind: S.buildKind || "iso", fast: !!S.buildFast, no_cache: !!S.buildNoCache, device: S.recorder || undefined, joined: buildFormat() === "mp4" && !!S.mp4Joined, at: S.buildAt || undefined } });
    S.buildAt = "";
    S.job = { id: r.job, done: false, of: JSON.stringify(S.project) }; S.jobEvents = []; S.jobNext = 0;
    pollJob();
  } catch (e) { alert(errText(e)); }
  finally { S.buildStarting = false; if (S.leftTab === "build") renderSidebar(); }
}
// a job the server cannot be reached about this many times in a row is said
// to be out of reach (not failed: it may still be running), and then asked
// about every JOB_LOST_POLL ms until the server answers again (§334)
const JOB_MISSES = 30, JOB_LOST_POLL = 5000;
// a long job's clock (§188): the time gone by, and the server's estimate of
// the time left once it can be trusted (null before)
function fmtClock(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(sec % 60)}` : `${m}:${two(sec % 60)}`;
}
// what a burn's progress event says besides its fraction (DECISIONS §257):
// only what the writer printed (growisofs: speed, written, its buffer and the
// drive's), and the average rate since it started, which oncemore works out
function burnDetailText(ev) {
  const d = ev?.detail;
  if (!d) return "";
  const parts = [];
  if (d.speed != null) parts.push(t("wd_speed", { x: d.speed }));
  if (d.rate) parts.push(t("wd_average", { r: fmtBytes(d.rate) }));
  if (d.ring_buffer != null) parts.push(t("wd_buffer", { p: Math.round(d.ring_buffer) }));
  if (d.unit_buffer != null) parts.push(t("wd_drive_buffer", { p: Math.round(d.unit_buffer) }));
  if (d.written != null && d.total) parts.push(t("wd_written", { a: fmtBytes(d.written), b: fmtBytes(d.total) }));
  return parts.join(" · ");
}
function jobTimes(j) {
  if (!j || j.elapsed == null) return "";
  const parts = [t("job_elapsed", { t: fmtClock(j.elapsed) })];
  if (j.paused && !j.done) return [t("job_paused"), ...parts].join(" · ");
  if (j.remaining != null && !j.done) parts.push(j.remaining < 60 ? t("job_left_less") : t("job_left_min", { n: Math.ceil(j.remaining / 60) }));
  return parts.join(" · ");
}
// asked or said while a job runs, in the page and not in the browser's own
// dialog, which stops the page until it is answered: the job's progress
// goes on being shown, and the copy after a burn starts by itself (§293).
// Resolves true for `yes`; Esc or the other button, false. (one at a time:
// a second one answers the first with false)
function jobAsk(text, yes, no) {
  document.querySelector(".job-ask")?.answer(false);
  const box = document.createElement("div");
  box.className = "job-ask"; box.setAttribute("role", "alertdialog"); box.setAttribute("aria-modal", "false");
  box.innerHTML = `<p class="job-ask-text">${esc(text)}</p><div class="dlg-buttons"><span class="spacer"></span>${no ? `<button id="job-ask-no">${esc(no)}</button>` : ""}<button class="primary" id="job-ask-yes">${esc(yes)}</button></div>`;
  document.body.append(box);
  return new Promise((done) => {
    box.answer = (v) => { box.remove(); done(v); };
    box.querySelector("#job-ask-yes").onclick = () => box.answer(true);
    if (no) box.querySelector("#job-ask-no").onclick = () => box.answer(false);
    box.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); box.answer(false); } };
    (box.querySelector("#job-ask-no") || box.querySelector("#job-ask-yes")).focus({ preventScroll: true });
  });
}
const jobSay = (text) => jobAsk(text, t("ok"));
const jobAskStop = (burning) => jobAsk(t(burning ? "cancel_burn_confirm" : "cancel_confirm"), t("job_ask_stop"), t("job_ask_keep"));
// Cancel (a build, a transcode, a burn), after asking
async function cancelJob(burning, id) {
  if (!(await jobAskStop(burning))) return false;
  // (a burn among several names its job: §232)
  try { await api("/api/job/cancel", { method: "POST", body: id ? { job: id } : {} }); return true; }
  catch (e) { jobSay(e.message); return false; }
}
// Pause / Resume (a build or a transcode; never a burn: §236)
async function pauseJob(pause) {
  try { return (await api("/api/job/pause", { method: "POST", body: { pause } })).paused; }
  catch (e) { jobSay(errText(e)); return null; }
}
// a job's hint: a burn's, by what went wrong (burn.py's PROBLEMS); else its code's
function jobHint(e) {
  if (e.problem && I18N.en["bp_" + e.problem]) return t("bp_" + e.problem);
  return hintText(e);
}
// a job's error in the page's language where it has one
function jobError(e) {
  if (e.problem === "no_space") return t("no_space", { need: fmtBytes(e.needed), free: fmtBytes(e.free), folder: e.folder });
  if (e.problem === "burn_stopped") return t("bp_burn_stopped");
  return errText(e);
}
async function pollJob() {
  if (!S.job) return;
  try {
    const r = await api(`/api/jobs/${S.job.id}?since=${S.jobNext}`);
    S.jobEvents.push(...r.events); S.jobNext = r.next; S.job.done = r.done; S.job.ok = r.ok;
    Object.assign(S.job, { elapsed: r.elapsed, remaining: r.remaining, cancelling: r.cancelling, paused: r.paused, pausable: r.pausable });
    S.job.misses = 0; S.job.lost = false;
    if (r.done) jobEnded("build", r.ok, S.jobEvents.find((x) => x.event === "error")?.message);
  } catch (e) {
    console.error(e);
    // (the job gone ends it; a server not answering is not a failed build:
    // after JOB_MISSES the panel says so and keeps asking, more slowly; §334)
    if (e.status === 404) {
      S.jobEvents.push({ event: "error", message: errText(e) });
      S.job.done = true; S.job.ok = false;
      jobEnded("build", false, e.message);
    } else if ((S.job.misses = (S.job.misses || 0) + 1) > JOB_MISSES) S.job.lost = true;
  }
  if (S.leftTab === "build" && P()) renderBuild($("#sidebar"), true);
  if (!S.job.done) setTimeout(pollJob, S.job.lost ? JOB_LOST_POLL : S.job.misses ? 1000 : 500);
}

// ---------------------------------------------------------------- the queue
// Build > Add to queue (DECISIONS §237): builds of this project or others,
// kept by the server and run one after another; the page follows them (and
// picks them up again when it is opened again) and says when each ends
S.queue = []; S.queueShown = 0; S.queueSeen = null; S.queueTimer = null;
async function queueAdd(path) {
  askToNotify();
  const fmt = buildFormat(), kind = S.buildKind === "folder" ? "folder" : "iso";
  if (!path && !(await savedOrSay())) return;
  const body = path ? { path, kind } : { kind, format: fmt, fast: !!S.buildFast, no_cache: !!S.buildNoCache, joined: fmt === "mp4" && !!S.mp4Joined };
  if (path) Object.assign(body, { fast: !!S.buildFast, no_cache: !!S.buildNoCache });
  const r = await api("/api/queue", { method: "POST", body });
  queueShow(r.queue);
}
function queueBusy() { return (S.queue || []).some((e) => e.state === "waiting" || e.state === "running"); }
// the queue as the server has it: each build that has ended since it was
// last read is told once (the first read only takes note of them)
function queueShow(q) {
  S.queueShown++;
  const first = S.queueSeen === null;
  S.queueSeen = S.queueSeen || new Set();
  for (const e of q) {
    if (["done", "failed", "cancelled"].includes(e.state) && !S.queueSeen.has(e.id)) {
      S.queueSeen.add(e.id);
      if (!first && e.state !== "cancelled") queueEnded(e);
    }
  }
  S.queue = q;
  const box = $("#queue-box");
  if (box && S.leftTab === "build") { box.innerHTML = queueHtml(); bindQueue(); }
  syncBusy();
  clearTimeout(S.queueTimer); S.queueTimer = null;
  if (queueBusy()) S.queueTimer = setTimeout(loadQueue, 1000);
}
async function loadQueue() {
  // (an answer asked for before a newer list was shown says nothing any more:
  // it took a build just added off the page; §460)
  const asked = S.queueShown;
  try { const q = (await api("/api/queue")).queue; if (asked === S.queueShown) queueShow(q); }
  catch (e) { console.error(e); clearTimeout(S.queueTimer); S.queueTimer = setTimeout(loadQueue, 3000); }
}
function queueEnded(e) {
  syncBusy();
  const title = t(`ended_queue_${e.state === "done" ? "ok" : "fail"}`);
  const body = e.state === "done" ? e.name : `${e.name}: ${String(e.code && I18N.en["err_" + e.code] ? errText(e) : e.error || "").slice(0, 200)}`;
  const app = window.webkit?.messageHandlers?.oncemoreNotify;
  if (app) { app.postMessage(JSON.stringify({ title, body })); return; }
  if (!document.hidden && document.hasFocus()) return;
  try { if (window.Notification && Notification.permission === "granted") new Notification(title, { body }); } catch (err) { /* not offered */ }
}
function queueHtml() {
  const q = S.queue || [];
  const waiting = q.filter((e) => e.state === "waiting");
  const what = (e) => `${t("format_" + e.format)} · ${t(e.kind === "folder" ? "queue_folder" : "queue_iso")}${e.fast ? ` · ${t("queue_fast")}` : ""}`;
  const row = (e) => {
    const w = waiting.indexOf(e);
    let status = esc(t("queue_" + e.state)), tools = "";
    if (e.state === "running") {
      const step = e.step ? (I18N.en["step_" + e.step.step] ? t("step_" + e.step.step, { i: e.step.item ?? "" }) : e.step.message) : "";
      status += ` · ${esc(step)}${e.fraction != null ? ` ${Math.round(e.fraction * 100)}%` : ""}${e.elapsed != null ? ` · ${esc(jobTimes(e))}` : ""}`;
      tools = `<button class="small" data-q-cancel="${esc(e.id)}" ${e.cancelling ? "disabled" : ""}>${t(e.cancelling ? "cancelling" : "cancel_job")}</button>`;
    } else if (e.state === "waiting") {
      tools = `<button class="small" data-q-up="${esc(e.id)}" title="${esc(t("queue_up"))}" aria-label="${esc(t("queue_up"))}" ${w === 0 ? "disabled" : ""}>↑</button>
        <button class="small" data-q-down="${esc(e.id)}" title="${esc(t("queue_down"))}" aria-label="${esc(t("queue_down"))}" ${w === waiting.length - 1 ? "disabled" : ""}>↓</button>
        <button class="small" data-q-remove="${esc(e.id)}" title="${esc(t("queue_remove"))}" aria-label="${esc(t("queue_remove"))}">×</button>`;
    } else {
      status = `${e.state === "done" ? "✓" : "✕"} ${status}`;
      tools = `<button class="small" data-q-remove="${esc(e.id)}" title="${esc(t("queue_remove"))}" aria-label="${esc(t("queue_remove"))}">×</button>`;
    }
    const detail = e.state === "done" ? e.output || "" : ["failed", "cancelled"].includes(e.state) ? (e.code && I18N.en["err_" + e.code] ? errText(e) : e.error || "") : "";
    return `<li class="queue-item q-${e.state}" data-q="${esc(e.id)}"><div class="label"><span><b>${esc(e.name)}</b> <span class="muted">${esc(what(e))}</span></span><span class="row">${tools}</span></div>
      <div class="hint mono" title="${esc(e.dir)}">${esc(e.dir)}</div><div class="hint q-status">${status}</div>${detail ? `<div class="hint mono q-detail">${esc(detail)}</div>` : ""}</li>`;
  };
  return `<h3>${t("queue")}</h3>
    ${q.length ? `<ul class="steps queue-list">${q.map(row).join("")}</ul>` : `<p class="hint">${esc(t("queue_empty"))}</p>`}
    <div class="row"><button class="small" id="queue-other">${t("queue_other")}</button>
      ${q.some((e) => !["waiting", "running"].includes(e.state)) ? `<button class="small" id="queue-clear">${t("queue_clear")}</button>` : ""}</div>
    <p class="hint">${esc(t("queue_add_hint"))}</p>`;
}
function bindQueue() {
  const box = $("#queue-box");
  if (!box) return;
  const post = (what, body) => api(`/api/queue_${what}`, { method: "POST", body }).then((r) => queueShow(r.queue)).catch((e) => alert(errText(e)));
  box.querySelectorAll("[data-q-up]").forEach((b) => (b.onclick = () => post("move", { id: b.dataset.qUp, step: -1 })));
  box.querySelectorAll("[data-q-down]").forEach((b) => (b.onclick = () => post("move", { id: b.dataset.qDown, step: 1 })));
  box.querySelectorAll("[data-q-remove]").forEach((b) => (b.onclick = () => post("remove", { id: b.dataset.qRemove })));
  box.querySelectorAll("[data-q-cancel]").forEach((b) => (b.onclick = async () => { if (await jobAskStop(false)) post("cancel", { id: b.dataset.qCancel }); }));
  if ($("#queue-other")) $("#queue-other").onclick = () => folderBox("queue");
  if ($("#queue-clear")) $("#queue-clear").onclick = () => post("clear", {});
}

// ---------------------------------------------------------------- workspace
// Project | editor (+ Timeline) | Properties (+ Layers); see docs/DESIGN.md
const WORKSPACES = [["author", "ws_default"], ["flow", "flowchart"], ["sim", "project_preview"], ["build", "build"]];
const workspaceOf = (view) => (["flow", "sim", "build"].includes(view) ? view : "author");
// The app's preferences: kept by the server too (GET/POST /api/prefs, in the
// user's config folder), as the Mac app's page has a new address each launch
// and the browser's storage is kept per address; read from there at start,
// written to both (DECISIONS §187)
const PREF_KEYS = ["lang", "theme", "brightness", "skin", "left-w", "right-w", "timeline-h", "assistant"];
let PREFS = null;          // (the server's, once read)
const store = { get(k, d) {
    if (PREFS && k in PREFS) return PREFS[k];
    try { const v = localStorage.getItem("oncemore." + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem("oncemore." + k, JSON.stringify(v)); } catch (e) { /* private mode */ } prefSave(k, v); } };
const prefWaiting = {};
// the preferences the server has not taken yet, by name, in the browser's
// storage: at the next start, the browser's value of each wins over the
// server's older one and is sent again (§279)
const PREF_UNSENT = "oncemore.prefs-unsent";
function prefUnsent(add, done) {
  try {
    let keys = JSON.parse(localStorage.getItem(PREF_UNSENT) || "[]");
    if (!Array.isArray(keys)) keys = [];
    keys = [...new Set([...keys.filter((k) => !(done || []).includes(k)), ...(add || [])])];
    if (keys.length) localStorage.setItem(PREF_UNSENT, JSON.stringify(keys)); else localStorage.removeItem(PREF_UNSENT);
    return keys;
  } catch (e) { return []; }
}
function prefSave(k, v) {
  if (PREFS) { if (v == null) delete PREFS[k]; else PREFS[k] = v; }
  prefWaiting[k] = v ?? null;
  prefUnsent([k]);
  clearTimeout(S.prefTimer);
  S.prefTimer = setTimeout(prefFlush, 250);
}
// what is waiting, sent now (the page going: in a request the browser
// finishes after it, as the project's save is; §279)
function prefFlush() {
  clearTimeout(S.prefTimer); S.prefTimer = null;
  const body = Object.assign({}, prefWaiting);
  for (const x of Object.keys(prefWaiting)) delete prefWaiting[x];
  if (!S.token || !Object.keys(body).length) return Promise.resolve();
  return api("/api/prefs", { method: "POST", body, keepalive: true })
    .then(() => { prefUnsent([], Object.keys(body).filter((k) => !(k in prefWaiting))); })
    .catch(() => { /* an older engine, or not taken: the browser's storage keeps it */ });
}
window.addEventListener("pagehide", prefFlush);
function setLang(lang) {
  LANG = lang;
  try { localStorage.setItem("oncemore.lang", LANG); } catch (e) { /* storage blocked */ }
  prefSave("lang", LANG);
}
// at start: the server's preferences (what only this browser has is handed over)
async function loadPrefs() {
  let got;
  try { got = await api("/api/prefs"); } catch (e) { return; }
  PREFS = got && typeof got === "object" ? got : {};
  const missing = {}, unsent = prefUnsent();
  for (const k of PREF_KEYS) {
    if (k in PREFS && !unsent.includes(k)) continue;
    let v = null;
    try { v = localStorage.getItem("oncemore." + k); } catch (e) { /* storage blocked */ }
    if (v == null) continue;
    if (k === "lang") PREFS[k] = missing[k] = v;
    else try { PREFS[k] = missing[k] = JSON.parse(v); } catch (e) { /* not ours */ }
    if (PREFS[k] === null) delete PREFS[k];      // (one put back to its default)
  }
  if (Object.keys(missing).length) api("/api/prefs", { method: "POST", body: missing }).then(() => prefUnsent([], [...unsent, ...Object.keys(missing)])).catch(() => {});
  else if (unsent.length) prefUnsent([], unsent);
  if (typeof PREFS.lang === "string" && I18N[PREFS.lang]) LANG = PREFS.lang;
  applyTheme(); applyBrightness(); initSplitters();
}

// Window > Workspace, and the Workspace menu at the right of the Tools panel
function renderWorkspaces() {
  const ws = $("#workspaces");
  ws.disabled = !P();
  const cur = S.leftTab === "build" ? "build" : workspaceOf(S.sel.view);
  ws.innerHTML = WORKSPACES.map(([k, l]) => `<option value="${k}" data-ws="${k}" ${cur === k ? "selected" : ""}>${esc(t(l))}</option>`).join("");
  ws.onchange = () => WS(ws.value)();
}
// a tab strip of a frame: a grip, the tabs (the front one with its close
// box), then the panel menu on the right
const tabStrip = (tabs, cur, attr) => `<span class="grip" aria-hidden="true"></span><div class="tabs">${tabs.map(([k, l]) => `<button class="tab ${cur === k ? "active" : ""}" ${attr}="${k}">${esc(l)}</button>`).join("")}</div><span class="spacer"></span>`;
function renderLeft() {
  const tab = S.leftTab || "project";
  $("#left-tabs").innerHTML = P() ? tabStrip([["project", t("project")], ["menus", t("menus")], ["timelines", t("timelines")], ["build", t("build")]], tab, "data-lt") : "";
  $("#left-tabs").querySelectorAll("[data-lt]").forEach((b) => (b.onclick = () => { S.leftTab = b.dataset.lt; renderLeft(); renderWorkspaces(); }));
  renderSidebar();
}
// The viewer frame: Monitor (the open timeline), the Menu Viewer (named after
// the open menu), the open chapter playlist and the Flowchart. The Project
// Preview opens in a window of its own; Build is a panel in the Project frame.
function renderCenterHead() {
  const h = $("#center-head"), v = S.sel.view;
  if (!P()) { h.innerHTML = ""; return; }
  const ti = S.lastTitle && (P().titles || []).find((x) => x.id === S.lastTitle);
  const mn = S.lastMenu && ((P().menus || []).some((x) => x.id === S.lastMenu) || generatedMenus().some((g) => g.id === S.lastMenu)) ? S.lastMenu : null;
  const pl = S.lastPlaylist && (P().playlists || []).some((x) => x.id === S.lastPlaylist) ? S.lastPlaylist : null;
  const cur = v === "menu" ? "menu" : v === "flow" ? "flow" : v === "playlist" ? "playlist" : "monitor";
  const tab = (k, label, attrs) => `<button class="tab vtab ${cur === k ? "active" : ""}" ${attrs}>${esc(label)}</button>`;
  h.innerHTML = `<span class="grip" aria-hidden="true"></span><div class="tabs">
    ${tab("monitor", ti ? `${t("monitor")}` : t("monitor"), 'data-ctab="monitor"')}
    ${tab("menu", mn ? `${t("menu")}: ${mn}` : t(allMenuIds().length ? "menu_none_open" : "no_menus"), `data-ctab="menu" ${allMenuIds().length ? "" : "disabled"}`)}
    ${pl ? tab("playlist", `${t("playlist")}: ${pl}`, 'data-ctab="playlist"') : ""}
    ${tab("flow", t("flowchart"), 'data-view="flow" data-id="" data-ctab="flow"').replace('class="tab vtab', 'class="tab nav-item vtab')}
    </div><span class="spacer"></span>`;
  h.querySelectorAll("[data-ctab]").forEach((b) => (b.onclick = () => {
    const k = b.dataset.ctab;
    if (k === "monitor") { if (ti) select("title", ti.id); else select("disc"); }
    else if (k === "menu" && (mn || allMenuIds().length)) select("menu", mn || allMenuIds()[0]);
    else if (k === "playlist" && pl) select("playlist", pl);
    else if (k === "flow") select("flow");
  }));
}

// -- library: templates, backgrounds, text styles, Photoshop designs
const TEXT_STYLES = [
  ["plain", {}], ["outline", { outline: "#000000", outline_width: 3 }], ["shadow", { shadow: "#000000AA", shadow_offset: 3 }],
  ["outline_shadow", { outline: "#000000", outline_width: 2, shadow: "#00000088", shadow_offset: 4 }],
];
async function renderLibrary() {
  const el = $("#library");
  if (!S.templates) { try { S.templates = (await api("/api/templates")).templates; } catch (e) { S.templates = []; } }
  if (!S.userTemplates) { try { S.userTemplates = (await api("/api/user_templates")).templates; } catch (e) { S.userTemplates = []; } }
  if (!S.userStyles) { try { S.userStyles = (await api("/api/user_styles")).styles; } catch (e) { S.userStyles = []; } }
  if (!S.projectTemplates) { try { S.projectTemplates = (await api("/api/project_templates")).templates; } catch (e) { S.projectTemplates = []; } }
  if ((S.rightTab || "layers") !== "library") return;
  const menu = S.sel.view === "menu" ? curMenu() : null;
  const sels = menu ? (S.sels || []).filter((x) => x.kind !== "shape" && x.kind !== "image") : [];
  // (my styles: texts, buttons and shapes; a shape takes the colour)
  const anyEl = menu ? (S.sels || []).filter((x) => x.kind !== "image") : [];
  el.innerHTML = `
    <div class="lib-section"><h4>${t("lib_templates")}</h4><div class="lib-grid">
      ${S.templates.map((x) => `<button class="lib-item" data-tpl="${esc(x.id)}" title="${esc(x[LANG] || x.en)}"><b>${esc((x[LANG] || x.en).split(/ [—-] /)[0])}</b><span class="hint">${esc((x[LANG] || x.en).split(/ [—-] /)[1] || "")}</span></button>`).join("")}
    </div></div>
    <div class="lib-section"><h4>${t("lib_my_templates")}</h4>${S.userTemplates.length ? `<div class="lib-grid">
      ${S.userTemplates.map((x) => `<div class="lib-item utpl"><button class="lib-use" data-utpl="${esc(x.id)}" title="${esc(t("utpl_use"))}"><b>${esc(x.name)}</b><span class="hint">${esc(t("n_buttons", { n: x.buttons }))}</span></button><button class="small danger" data-utpl-del="${esc(x.id)}" title="${esc(t("delete"))}">✕</button></div>`).join("")}</div>`
      : `<div class="hint">${esc(t("utpl_none"))}</div>`}</div>
    <div class="lib-section"><h4>${t("lib_project_templates")}</h4>${S.projectTemplates.length ? `<div class="lib-grid">
      ${S.projectTemplates.map((x) => `<div class="lib-item utpl"><span class="lib-use" title="${esc(x.titles.map((y) => y.name).join(", "))}"><b>${esc(x.name)}</b><span class="hint">${esc(t("ptpl_titles", { n: x.titles.length }))}</span></span><button class="small" data-ptpl-ren="${esc(x.id)}" title="${esc(t("ptpl_rename"))}">✎</button><button class="small danger" data-ptpl-del="${esc(x.id)}" title="${esc(t("delete"))}">✕</button></div>`).join("")}</div>`
      : `<div class="hint">${esc(t("ptpl_none"))}</div>`}</div>
    <div class="lib-section"><h4>${t("lib_backgrounds")}</h4>${mediaOf("image").length ? `<div class="lib-grid">
      ${mediaOf("image").map((x) => `<button class="lib-item" data-bg="${esc(x)}" title="${esc(menu ? t("use_as_bg") : t("new_menu_with_bg"))}"><img src="${imgUrl("file", { path: x })}" alt=""><span>${esc(x.replace(/^media\//, ""))}</span></button>`).join("")}</div>`
      : `<div class="hint">${esc(t("add_files"))}</div>`}</div>
    <div class="lib-section"><h4>${t("lib_text_styles")}</h4><div class="lib-grid">
      ${TEXT_STYLES.map(([k, st]) => `<button class="lib-item" data-style="${k}" ${sels.length ? "" : "disabled"} title="${esc(t("lib_style_hint"))}"><span class="sw" style="color:var(--c-on-picture);${st.outline ? `text-shadow:1px 1px 0 #000,-1px -1px 0 #000,1px -1px 0 #000,-1px 1px 0 #000${st.shadow ? ",3px 3px 0 rgba(0,0,0,.6)" : ""}` : st.shadow ? "text-shadow:3px 3px 0 rgba(0,0,0,.7)" : ""}">Aa</span><span>${esc(t("style_" + k))}</span></button>`).join("")}
    </div>${sels.length ? "" : `<div class="hint">${esc(t("lib_style_hint"))}</div>`}</div>
    <div class="lib-section"><h4>${t("lib_my_styles")}</h4>${S.userStyles.length ? `<div class="lib-grid">
      ${S.userStyles.map((x) => `<div class="lib-item utpl"><button class="lib-use" data-ustyle="${esc(x.id)}" ${anyEl.length ? "" : "disabled"} title="${esc(t("ustyle_use"))}"><span class="sw" style="color:${esc(x.props.color || "var(--c-on-picture)")};${x.props.outline ? "text-shadow:1px 1px 0 " + esc(x.props.outline) + ",-1px -1px 0 " + esc(x.props.outline) : ""}">Aa</span><span>${esc(x.name)}</span></button><button class="small danger" data-ustyle-del="${esc(x.id)}" title="${esc(t("delete"))}">✕</button></div>`).join("")}</div>`
      : `<div class="hint">${esc(t("ustyle_none"))}</div>`}
      <button class="small" id="save-style" ${anyEl.length === 1 ? "" : "disabled"} title="${esc(t("ustyle_save_hint"))}">${t("ustyle_save")}</button></div>
    <div class="lib-section"><h4>Photoshop</h4>${mediaOf("design").length ? `<div class="lib-grid">${mediaOf("design").map((x) => `<button class="lib-item" data-psd="${esc(x)}"><b>PSD</b><span>${esc(x.replace(/^media\//, ""))}</span></button>`).join("")}</div>` : `<div class="hint">${esc(t("no_psd"))}</div>`}</div>`;
  el.querySelectorAll("[data-tpl]").forEach((b) => (b.onclick = async () => {
    const id = uniqueId(b.dataset.tpl, allMenuIds()), first = (P().menus || [])[0];
    let r;
    try { r = await api("/api/template", { method: "POST", body: { template: b.dataset.tpl, id, project: S.project, back: first ? `menu:${first.id}` : null } }); }
    catch (e) { alert(errText(e)); return; }
    commit((p) => { (p.menus = p.menus || []).push(r.menu); });
    select("menu", id);
  }));
  el.querySelectorAll("[data-bg]").forEach((b) => (b.onclick = () => mediaAction(menu ? "bg" : "newmenu", b.dataset.bg)));
  el.querySelectorAll("[data-utpl]").forEach((b) => (b.onclick = () => applyUserTemplate(b.dataset.utpl)));
  el.querySelectorAll("[data-utpl-del]").forEach((b) => (b.onclick = async () => {
    const x = S.userTemplates.find((y) => y.id === b.dataset.utplDel);
    if (!x || !confirm(t("confirm_delete", { x: x.name }))) return;
    try { S.userTemplates = (await api("/api/delete_template", { method: "POST", body: { template: x.id } })).templates; } catch (err) { alert(errText(err)); }
    renderLibrary();
  }));
  el.querySelectorAll("[data-ptpl-ren]").forEach((b) => (b.onclick = async () => {
    const x = S.projectTemplates.find((y) => y.id === b.dataset.ptplRen);
    const name = x && prompt(t("ptpl_new_name", { x: x.name }), x.name);
    if (!name || !name.trim()) return;
    try { S.projectTemplates = (await api("/api/rename_project_template", { method: "POST", body: { template: x.id, name } })).templates; } catch (err) { alert(errText(err)); }
    renderLibrary();
  }));
  el.querySelectorAll("[data-ptpl-del]").forEach((b) => (b.onclick = async () => {
    const x = S.projectTemplates.find((y) => y.id === b.dataset.ptplDel);
    if (!x || !confirm(t("confirm_delete", { x: x.name }))) return;
    try { S.projectTemplates = (await api("/api/delete_project_template", { method: "POST", body: { template: x.id } })).templates; } catch (err) { alert(errText(err)); }
    renderLibrary();
  }));
  el.querySelectorAll("[data-psd]").forEach((b) => (b.onclick = () => mediaAction("psd", b.dataset.psd)));
  el.querySelectorAll("[data-ustyle]").forEach((b) => (b.onclick = async () => {
    let r;
    try { r = await api("/api/apply_style", { method: "POST", body: { style: b.dataset.ustyle } }); } catch (err) { alert(errText(err)); return; }
    S.media = r.media;
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      for (const k of anyEl) {
        const it = mm[KIND_LIST[k.kind]][k.i];
        if (k.kind === "shape") { if (r.props.color) it.color = r.props.color; continue; }
        for (const f of ["font", "size", "color", "outline", "outline_width", "shadow", "shadow_offset", "bold", "italic", "letter_spacing", "kerning"]) delete it[f];
        Object.assign(it, r.props);
      }
    });
    S.preview = null; renderMain(); renderInspector();
  }));
  el.querySelectorAll("[data-ustyle-del]").forEach((b) => (b.onclick = async () => {
    const x = S.userStyles.find((y) => y.id === b.dataset.ustyleDel);
    if (!x || !confirm(t("confirm_delete", { x: x.name }))) return;
    try { S.userStyles = (await api("/api/delete_style", { method: "POST", body: { style: x.id } })).styles; } catch (err) { alert(errText(err)); }
    renderLibrary();
  }));
  const save = el.querySelector("#save-style");
  if (save) save.onclick = async () => {
    const k = anyEl[0], it = menu[KIND_LIST[k.kind]][k.i];
    const name = prompt(t("ustyle_name"), it.label || it.text || t("ustyle_default_name"));
    if (!name) return;
    try { S.userStyles = (await api("/api/save_style", { method: "POST", body: { name, props: it } })).styles; } catch (err) { alert(errText(err)); }
    renderLibrary();
  };
  el.querySelectorAll("[data-style]").forEach((b) => (b.onclick = () => {
    const st = TEXT_STYLES.find((x) => x[0] === b.dataset.style)[1];
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      for (const k of sels) {
        const it = (k.kind === "button" ? mm.buttons : mm.texts)[k.i];
        for (const f of ["outline", "outline_width", "shadow", "shadow_offset"]) delete it[f];
        Object.assign(it, st);
      }
    });
    S.preview = null; renderMain(); renderInspector();
  }));
}

// -- layers: every element of the menu, top first, synced with the stage selection
function renderLayers() {
  const panel = $("#p-layers"), body = $("#layers"), lib = $("#library");
  panel.hidden = !P();
  if (!P()) return;
  // Layers and Library share a frame, as tabs
  const tab = S.rightTab || "layers";
  $("#layers-head").innerHTML = tabStrip([["layers", t("layers")], ["library", t("library")]], tab, "data-lt");
  $("#layers-head").querySelectorAll("[data-lt]").forEach((b) => (b.onclick = () => { S.rightTab = b.dataset.lt; renderLayers(); }));
  body.hidden = tab !== "layers"; lib.hidden = tab !== "library";
  if (tab === "library") { renderLibrary(); return; }
  const menu = S.sel.view === "menu" ? curMenu() : null;
  if (!menu) { body.innerHTML = `<div class="hint" style="padding:8px">${esc(t("layers_hint"))}</div>`; return; }
  const sel = (k, i) => (S.sels || []).some((x) => x.kind === k && x.i === i) || (S.element && S.element.kind === k && S.element.i === i);
  const listOfKind = (k) => menu[KIND_LIST[k]] || [];
  // ▲▼ step to the next one of its kind on the page shown, not one on another page (§275)
  const step = (k, i, d) => { const l = listOfKind(k); for (let j = i + d; j >= 0 && j < l.length; j += d) if (onPage(menu, l[j])) return j; return -1; };
  const row = (k, i, ico, name, to, n) => `<div class="layer-row ${sel(k, i) ? "selected" : ""} ${listOfKind(k)[i].hidden ? "off" : ""}" data-lk="${k}" data-li="${i}">
      <button class="eye" data-leye title="${esc(t(listOfKind(k)[i].hidden ? "layer_show" : "layer_hide"))}">${listOfKind(k)[i].hidden ? ICONS.eyeOff : ICONS.eye}</button>
      <span class="ico">${ico}</span><span class="nm">${esc(name)}</span>${to ? `<span class="to">${esc(to)}</span>` : ""}
      <span class="ops"><button class="small" data-lmove="-1" ${step(k, i, -1) >= 0 ? "" : "disabled"} title="▲">▲</button><button class="small" data-lmove="1" ${step(k, i, 1) >= 0 ? "" : "disabled"} title="▼">▼</button><button class="small danger" data-ldel title="${esc(t("delete"))}">✕</button></span></div>`;
  const bs = menu.buttons || [], ts = menu.texts || [], ss = menu.shapes || [], ims = menu.images || [];
  // (a menu with pages: the objects of the page shown, those on every page marked)
  const paged = pagesOf(menu) > 1, every = (x) => (paged && !x.page ? ` · ${t("page_all")}` : "");
  const rows = (list, fn) => list.map((x, i) => (onPage(menu, x) ? fn(x, i) : "")).join("");
  const count = (list) => list.filter((x) => onPage(menu, x)).length;
  // Show all / Hide others: the eyes of the page shown in one step (#250, §338)
  const onThis = [];
  for (const k of ["button", "text", "image", "shape"]) listOfKind(k).forEach((x, i) => { if (onPage(menu, x)) onThis.push([k, i, x]); });
  const anyHidden = onThis.some(([, , x]) => x.hidden), anyOther = onThis.some(([k, i, x]) => !x.hidden && !sel(k, i));
  const picked = onThis.some(([k, i]) => sel(k, i));
  body.innerHTML = `<div class="layer-bulk"><button class="small" id="layers-show-all" ${anyHidden ? "" : "disabled"}>${esc(t("layers_show_all"))}</button> <button class="small" id="layers-hide-others" ${picked && anyOther ? "" : "disabled"}>${esc(t("layers_hide_others"))}</button></div>
    ${paged ? `<div class="layer-group">${esc(t("page_of", { n: curPage(menu), m: pagesOf(menu) }))}</div>` : ""}
    <div class="layer-group">${t("buttons")} (${count(bs)})</div>${rows(bs, (b, i) => row("button", i, b.image ? "▣" : b.label ? "◉" : "⬚", (b.label || b.id) + every(b), linkName(b.action), bs.length))}
    ${count(ts) ? `<div class="layer-group">${t("texts")} (${count(ts)})</div>${rows(ts, (x, i) => row("text", i, "T", x.text + every(x), "", ts.length))}` : ""}
    ${count(ims) ? `<div class="layer-group">${t("pictures")} (${count(ims)})</div>${rows(ims, (x, i) => row("image", i, "▨", x.file.replace(/^media\//, "") + every(x), "", ims.length))}` : ""}
    ${count(ss) ? `<div class="layer-group">${t("shapes")} (${count(ss)})</div>${rows(ss, (x, i) => row("shape", i, "■", `${t("rectangle")} ${i + 1}` + every(x), "", ss.length))}` : ""}
    <div class="layer-group">${t("background")}</div><div class="layer-row"><span class="ico">▤</span><span class="nm">${esc(menu.background_video || menu.background || themed(menu, "background_color", "#000000"))}</span></div>`;
  const list = elementList;
  const bulkEye = (hide) => {
    commit((p) => {
      const m = p.menus.find((x) => x.id === menu.id);
      for (const [k, i] of onThis) {
        const it = list(m, k)[i];
        if (!hide) delete it.hidden;
        else if (!sel(k, i)) it.hidden = true;
      }
    });
    if (!hide) { S.element = null; S.sels = []; }
    S.preview = null; renderMain(); renderInspector();
  };
  $("#layers-show-all").onclick = () => bulkEye(false);
  $("#layers-hide-others").onclick = () => bulkEye(true);
  // drag a layer up or down among its kind (its place in front of or behind the others)
  for (const kind of ["button", "text", "image", "shape"]) {
    dragReorder([...body.querySelectorAll(`.layer-row[data-lk="${kind}"]`)].map((el) => ({ el, at: Number(el.dataset.li) })), (a, b) => {
      commit((p) => spliceMove(list(p.menus.find((x) => x.id === menu.id), kind), a, b));
      S.element = { kind, i: b }; S.sels = [S.element]; S.preview = null; renderMain(); renderInspector();
    });
  }
  body.querySelectorAll(".layer-row[data-lk]").forEach((r) => {
    const k = r.dataset.lk, i = Number(r.dataset.li);
    r.onclick = (e) => {
      if (e.target.closest("button")) return;
      const key = { kind: k, i };
      // (Shift / ⌘ / Ctrl-click: added, or taken out if it was in, as on the menu; §279)
      const others = (S.sels || []).filter((x) => !(x.kind === k && x.i === i));
      const out = addsToSelection(e) && others.length < (S.sels || []).length;
      S.sels = !addsToSelection(e) ? [key] : out ? others : [...others, key];
      S.element = out ? S.sels.at(-1) || null : key; S.selectedMedia = null;
      renderMain(); renderInspector();
    };
    r.querySelectorAll("[data-lmove]").forEach((b) => (b.onclick = () => {
      const j = step(k, i, Number(b.dataset.lmove));
      if (j < 0) return;
      commit((p) => spliceMove(list(p.menus.find((x) => x.id === menu.id), k), i, j));
      S.element = { kind: k, i: j }; S.sels = [S.element]; S.preview = null; renderMain(); renderInspector();
    }));
    r.querySelector("[data-leye]").onclick = (ev) => {
      ev.stopPropagation();
      commit((p) => { const it = list(p.menus.find((x) => x.id === menu.id), k)[i]; if (it.hidden) delete it.hidden; else it.hidden = true; });
      S.element = null; S.sels = []; S.preview = null; renderMain(); renderInspector();
    };
    // (as Delete: a menu keeps one button, which is said; what goes is said
    // with the way back, Undo; §331)
    r.querySelector("[data-ldel]").onclick = () => {
      if (k === "button" && (menu.buttons || []).length <= 1) { sayNote(t("why_last_button")); return; }
      commit((p) => { list(p.menus.find((x) => x.id === menu.id), k).splice(i, 1); });
      S.element = null; S.sels = []; S.preview = null; renderMain(); renderInspector();
      sayNote(t("deleted_undo", { n: 1 }));
    };
  });
}

// -- timeline: ruler, picture, chapters, audio and subtitle tracks of a title
function tlPlayhead(time) {
  const ph = $("#tl-playhead");
  if (ph && S.tl) ph.style.left = `${S.tl.x0 + time * S.tl.pps}px`;
}
async function renderTimeline() {
  const panel = $("#p-timeline"), split = $("#tl-splitter");
  // the open timeline, or the one opened last while a menu or the flowchart is in front
  const tlOf = () => { const id = S.sel.view === "title" ? S.sel.id : S.lastTitle; return P() && id ? (P().titles || []).find((x) => x.id === id) : null; };
  const ti = tlOf();
  const show = !!(ti && (ti.source || ti.clips) && !ti.slideshow);
  panel.hidden = split.hidden = !P();
  if (!show) {
    // the Timeline panel stays in its place, empty, as long as no timeline is open
    S.tl = null;
    if (!P()) return;
    $("#tl-head").innerHTML = `<span class="grip" aria-hidden="true"></span><div class="tabs"><button class="tab active" disabled>${esc(t("no_timelines"))}</button></div><span class="spacer"></span>`;
    $("#tl").innerHTML = `<div class="tl-empty"><div class="tl-row"><span class="tl-label tl-tcs"><span>${esc(t("timeline"))}:</span><span>${esc(t("tc_source"))}:</span></span><div class="tl-track tl-ruler"></div></div></div>`;
    return;
  }
  // (a join or a video that fails: the panel says why, not the timeline
  // drawn before or one of 0 seconds; §264)
  const failed = (msg) => {
    S.tl = null;
    $("#tl-head").innerHTML = `<span class="grip" aria-hidden="true"></span><div class="tabs"><button class="tab active" disabled>${esc(ti.name || ti.id)}</button></div><span class="spacer"></span>`;
    $("#tl").innerHTML = `<div class="tl-empty"><div class="hint warn" id="tl-error">${esc(msg)}</div></div>`;
  };
  let src = ti.source, join = null;
  if (ti.clips) {
    try { join = await clipJoin(ti); } catch (e) { if (tlOf() === ti) failed(errText(e)); return; }
    src = join.path;
  }
  const info = await probe(src);
  // (another title since, or this one of other files: that edit draws it again)
  if (tlOf() !== ti || !!ti.clips !== !!join || (!join && ti.source !== src)) return;
  if (info?.error) return failed(t("probe_failed", { f: src.replace(/^media\//, "") }) + " " + info.error);
  const dur = join ? join.duration : info?.duration || 0;
  const zoom = S.tlZoom || 1;
  $("#tl-head").innerHTML = `<span class="grip" aria-hidden="true"></span><div class="tabs"><button class="tab active" id="tl-pick" title="${esc(t("timelines"))}">${esc(ti.name || ti.id)}<span class="dd" aria-hidden="true">▾</span></button></div>
    <span class="spacer"></span>
    <button class="tlz" id="tl-out" title="${esc(t("zoom_hint"))}">${ICONS.mtnS}</button><button class="tlz" id="tl-in" title="${esc(t("zoom_hint"))}">${ICONS.mtnL}</button>`;
  // the tab's ▾: the other timelines (titles) to open
  $("#tl-pick").onclick = (e) => {
    e.stopPropagation();                 // (a click elsewhere closes popups)
    const r = e.currentTarget.getBoundingClientRect();
    openPopup(r.left, r.bottom, (P().titles || []).map((x) => ({ label: x.name || x.id, checkable: true,
      checked: x.id === ti.id, run: () => select("title", x.id) })));
  };
  $("#tl-out").onclick = () => { S.tlZoom = Math.max(1, zoom / 2); renderTimeline(); };
  $("#tl-in").onclick = () => { S.tlZoom = Math.min(64, zoom * 2); renderTimeline(); };
  const box = $("#tl"), LABEL = 170;
  const width = Math.max(200, (box.clientWidth || 800) - LABEL - 16) * zoom;
  const pps = dur ? width / dur : 1;
  S.tl = { x0: LABEL, pps, dur };
  const step = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find((s) => s * pps >= 70) || 1200;
  const ticks = [];
  for (let x = 0; x <= dur; x += step) ticks.push(`<span class="tick" style="left:${x * pps}px">${fmtTime(x).replace(/\.\d+$/, "").replace(/^00:/, "")}</span>`);
  const thumbW = 78, nThumb = Math.min(200, Math.ceil(width / thumbW));
  // (asked for as they come into view, not all at once; §286)
  const thumbsOf = (path) => Array.from({ length: nThumb }, (_, k) => `<img loading="lazy" src="${imgUrl("frame", { path, t: Math.min(dur - 0.05, (k + 0.5) * thumbW / pps).toFixed(2), w: 160 })}" style="width:${thumbW}px" alt="">`).join("");
  const thumbs = thumbsOf(src);
  // the title's angles 2, 3, ... under its picture: each video, as long as the title (§403)
  const angleLanes = () => (join ? [] : ti.angles || []).map((a, k) => lane(t("tl_angle", { n: k + 2 }), "video angle",
    `<span class="vname" title="${esc(a)}">${esc(a.replace(/^media\//, ""))}</span>` + thumbsOf(a), "title")).join("");
  const entries = chapterEntries(ti);
  // View > Show chapter names: in the time ruler, for this timeline
  if (chapterNamesOn(ti.id)) ticks.push(...entries.map((c, i) => `<span class="ch-name" style="left:${c.time * pps}px" title="${esc(fmtTime(c.time))}">${esc(c.name || t("chapter_label", { n: i + 1 }))}</span>`));
  const tracks = ti.audio_tracks && ti.audio_tracks.length ? ti.audio_tracks : [{}];
  // (the pictures of the timeline drawn before stop loading: a zoom or
  // another title does not wait behind them; §286)
  box.querySelectorAll(".tl-lane.video img").forEach((im) => im.removeAttribute("src"));
  // the sound drawn under its clip (the waveform is the length of the file)
  const wave = (path, stream, len) => `<img class="tl-wave" alt="" draggable="false" style="width:${len * pps}px" src="${imgUrl("waveform", { path, s: stream, w: Math.round(Math.min(4000, Math.max(64, len * pps))), h: 48 })}">`;
  const subs = ti.subtitles || [];
  const LANE_ICON = { title: ICONS.video, audio: ICONS.audio, chapter: ICONS.addch, subtitle: "≣" };
  const lane = (label, cls, inner, kind = "") => `<div class="tl-row lane-${kind}"><span class="tl-label"><span class="tl-ico">${LANE_ICON[kind] || ""}</span><b>${esc(label)}</b></span><div class="tl-track tl-lane ${cls}" style="width:${width}px">${inner}</div></div>`;
  box.innerHTML = `<div class="tl" style="width:${LABEL + width + 16}px">
    <div class="tl-row tl-top"><span class="tl-label tl-tcs"><span>${esc(t("timeline"))}:<br><b class="tc-amber" id="tl-tc">${fmtTime(S.playhead[ti.id] || 0)}</b></span><span>${esc(t("tc_source"))}:<br><b class="tc-amber">${fmtTime(dur)}</b></span></span><div class="tl-track tl-ruler" id="tl-ruler" style="width:${width}px">${ticks.join("")}</div></div>
    ${lane(t("video"), "video", `<span class="vname">${esc(join ? ti.name || ti.id : (ti.source || "").replace(/^media\//, ""))}</span>` + thumbs + trimShades(ti, dur, "px", pps), "title")}
    ${angleLanes()}
    ${join ? lane(t("clips"), "clips", join.clips.map((c, k) => `<div class="tl-clip clip ${k % 2 ? "alt" : ""}" data-cstart="${c.start}" style="left:${c.start * pps}px;width:${Math.max(3, c.duration * pps)}px" title="${esc(c.source)}">${k + 1} ${esc(c.source.replace(/^media\//, ""))}</div>`).join(""), "title") : ""}
    ${lane(t("chapters"), "chapters", entries.map((c, i) => `<div class="tl-chapter ${i ? "" : "first"}" data-tlch="${i}" data-link="chapter:${esc(ti.id)}:${i + 1}" style="left:${c.time * pps}px" title="${esc(fmtTime(c.time))}"><span title="${esc(`${fmtTime(c.time)} ${c.name}\n${t("tl_edit_name")}`)}">${i + 1}${c.name ? " " + esc(c.name) : ""}</span></div>`).join(""), "chapter")}
    ${join ? lane(t("audio"), "", wave(join.path, 0, dur) + join.clips.map((c) => `<div class="tl-clip audio" style="left:${c.start * pps}px;width:${Math.max(3, c.duration * pps)}px">${esc(c.source.replace(/^media\//, ""))}</div>`).join(""), "audio")
      : tracks.map((a, k) => lane(`${t("audio")} ${k + 1}${a.lang ? " · " + a.lang : ""}`, "", wave(a.source || ti.source, a.stream || 0, dur) + `<div class="tl-clip audio" style="left:0;width:${dur * pps}px">${esc((a.source || ti.source).replace(/^media\//, ""))}${a.stream ? " #" + a.stream : ""}</div>`, "audio")).join("")}
    ${subs.map((s, k) => lane(`${t("subtitles")} ${k + 1}${s.lang ? " · " + s.lang : ""}`, "", `<span class="hint" data-subk="${k}"></span>`, "subtitle")).join("")}
    <div class="tl-playhead" id="tl-playhead"></div></div>`;
  tlPlayhead(S.playhead[ti.id] || 0);
  const at = (ev, el) => Math.max(0, Math.min(dur, (ev.clientX - el.getBoundingClientRect().left) / pps));
  const seek = (time) => (S.titleSeek ? S.titleSeek(time) : (S.playhead[ti.id] = time, tlPlayhead(time)));
  // click in the ruler or the picture to put the current-time indicator there, drag to scrub
  const scrubFrom = (el) => (ev) => {
    if (secondaryClick(ev)) return;
    ev.preventDefault();
    seek(at(ev, el));
    el.setPointerCapture(ev.pointerId);
    el.onpointermove = (e) => seek(at(e, el));
    el.onpointerup = el.onlostpointercapture = () => { el.onpointermove = el.onpointerup = el.onlostpointercapture = null; };
  };
  $("#tl-ruler").onpointerdown = scrubFrom($("#tl-ruler"));
  box.querySelector(".tl-lane.video").onpointerdown = scrubFrom(box.querySelector(".tl-lane.video"));
  box.querySelectorAll(".tl-clip.clip").forEach((c) => (c.onclick = () => seek(Number(c.dataset.cstart))));
  box.querySelectorAll(".tl-wave").forEach((img) => (img.onerror = () => img.remove()));     // no sound
  // drag a chapter mark (not the first) to move it, frame-accurately
  const fps = (() => { const [a, b] = String(info.fps || "30").split(/[/:]/).map(Number); return b ? a / b : a || 30; })();
  S.tl.fps = fps;
  // the wheel scrolls the timeline; with ⌘ / Ctrl it moves the current-time indicator a frame
  box.onwheel = (ev) => {
    if (modKey(ev)) {
      ev.preventDefault();
      const now = S.playhead[ti.id] || 0, d = Math.sign(ev.deltaY || ev.deltaX);
      if (d) seek(Math.round((now + d / fps) * fps) / fps);
    } else if (!ev.shiftKey && !ev.deltaX && box.scrollWidth > box.clientWidth) {
      ev.preventDefault(); box.scrollLeft += ev.deltaY;
    }
  };
  // (the whole mark is taken: its line, a few pixels either side and its
  // label, by the mouse or a finger; it moves by as much as the pointer did
  // from where it was taken, so taking the label does not jump it; §204)
  box.querySelectorAll(".tl-chapter[data-tlch]").forEach((mk) => {
    const i = Number(mk.dataset.tlch);
    mk.onpointerdown = (ev) => {
      ev.stopPropagation();
      if (secondaryClick(ev)) return;
      const track = mk.parentElement;
      if (modKey(ev) && ev.altKey) return posterDrag(ev, mk, track, i);
      ev.preventDefault();                   // (no text selection, no scrolling by the finger)
      // (its number and name, pressed and let go: the name and its line break, edited there; §448)
      const named = !!ev.target.closest("span");
      const edit = () => { const el = $(`.tl-chapter[data-tlch="${i}"] span`); if (named && el) editChapterLabel(ti.id, i, el); };
      if (!i) { seek(entries[0].time); if (named) mk.onpointerup = () => { mk.onpointerup = null; edit(); }; return; }
      try { mk.setPointerCapture(ev.pointerId); } catch (e) { /* (a pointer already gone) */ }
      mk.classList.add("dragging");
      let time = entries[i].time;
      const grab = at(ev, track) - time;
      const lo = entries[i - 1].time + 1 / fps, hi = (entries[i + 1]?.time ?? dur) - 1 / fps;
      mk.onpointermove = (e) => { time = Math.round(Math.max(lo, Math.min(hi, at(e, track) - grab)) * fps) / fps; mk.style.left = `${time * pps}px`; };
      // (a touch the system takes back: the mark goes back where it was)
      mk.onpointercancel = () => {
        mk.onpointermove = mk.onpointerup = mk.onpointercancel = null;
        mk.classList.remove("dragging"); mk.style.left = `${entries[i].time * pps}px`;
      };
      mk.onpointerup = () => {
        mk.onpointermove = mk.onpointerup = mk.onpointercancel = null;
        mk.classList.remove("dragging");
        if (Math.abs(time - entries[i].time) < 1e-6) { seek(time); edit(); return; }
        const lost = [];
        commit((p) => { const x = p.titles.find((y) => y.id === ti.id), list = chapterEntries(x); 
          // (a thumbnail that was in its chapter and is now in the one beside it: automatic again; §455)
          const end = (k) => list[k + 1]?.time ?? Infinity, inside = (k) => list[k].poster != null && list[k].poster >= list[k].time - 0.0005 && list[k].poster < end(k) - 0.0005;
          const kept = [i - 1, i].filter(inside);
          list[i].time = time;
          for (const k of kept) if (!inside(k)) { list[k].poster = null; lost.push(k + 1); }
          setChapters(x, list); });
        if (lost.length) sayNote(t("poster_lost", { n: lost.join(", ") }));
        renderMain(); seek(time);
      };
    };
  });
  // ⌘ / Ctrl + Alt-drag from a chapter mark to a frame of that chapter: its poster frame (the
  // thumbnail chapter menus show), as in the classic apps
  function posterDrag(ev, mk, track, i) {
    ev.preventDefault();
    const lo = entries[i].time, hi = Math.max(lo, (entries[i + 1]?.time ?? dur) - 1 / fps);
    const ghost = document.createElement("div");
    ghost.className = "tl-poster-drag"; track.appendChild(ghost);
    let time = entries[i].poster ?? lo;
    const place = (e) => {
      time = Math.round(Math.max(lo, Math.min(hi, at(e, track))) * fps) / fps;
      ghost.style.left = `${time * pps}px`; seek(time);
    };
    place(ev);
    mk.setPointerCapture(ev.pointerId);
    mk.onpointermove = place;
    // (a touch the system takes back: no poster frame, nothing left on the track; §279)
    mk.onpointercancel = () => { mk.onpointermove = mk.onpointerup = mk.onpointercancel = null; ghost.remove(); };
    mk.onpointerup = () => {
      mk.onpointermove = mk.onpointerup = mk.onpointercancel = null; ghost.remove();
      commit((p) => { const x = p.titles.find((y) => y.id === ti.id), list = chapterEntries(x); list[i].poster = time; setChapters(x, list); });
    };
  }
  // subtitle cues as clips
  subs.forEach(async (s, k) => {
    let data;
    try { data = await api("/api/subtitles?" + new URLSearchParams({ path: s.file, offset: s.offset ?? "" })); } catch (e) { return; }
    const host = box.querySelector(`[data-subk="${k}"]`);
    if (!host) return;
    host.outerHTML = data.cues.map((c) => `<div class="tl-clip sub" data-cue="${c.start}" style="left:${c.start * pps}px;width:${Math.max(3, (c.end - c.start) * pps)}px" title="${esc(c.image || c.text)}">${c.image ? "▣ " + esc(c.image.split("/").pop()) : esc(c.text.split("\n")[0])}</div>`).join("");
    box.querySelectorAll(".tl-clip.sub").forEach((c) => (c.onclick = () => seek(Number(c.dataset.cue))));
  });
}

// -- splitters: drag to resize the side panels and the timeline (remembered)
function initSplitters() {
  const root = document.documentElement;
  for (const [k, d] of [["left-w", 250], ["right-w", 310], ["timeline-h", 190]]) {
    const v = store.get(k, null);
    if (v) root.style.setProperty("--" + k, v + "px");
    else root.style.removeProperty("--" + k);
    void d;
  }
  document.querySelectorAll(".splitter").forEach((sp) => {
    sp.onpointerdown = (ev) => {
      if (secondaryClick(ev)) return;
      ev.preventDefault();
      sp.setPointerCapture(ev.pointerId); sp.classList.add("dragging");
      const which = sp.dataset.split;
      const start = { x: ev.clientX, y: ev.clientY,
        v: which === "left" ? $("#p-left").offsetWidth : which === "right" ? $("#p-right").offsetWidth : $("#p-timeline").offsetHeight };
      sp.onpointermove = (e) => {
        let v;
        if (which === "left") { v = Math.max(170, Math.min(520, start.v + e.clientX - start.x)); root.style.setProperty("--left-w", v + "px"); store.set("left-w", v); }
        else if (which === "right") { v = Math.max(240, Math.min(560, start.v - (e.clientX - start.x))); root.style.setProperty("--right-w", v + "px"); store.set("right-w", v); }
        else { v = Math.max(90, Math.min(window.innerHeight * 0.6, start.v - (e.clientY - start.y))); root.style.setProperty("--timeline-h", v + "px"); store.set("timeline-h", v); }
      };
      sp.onpointerup = () => { sp.onpointermove = sp.onpointerup = null; sp.classList.remove("dragging"); if (which !== "timeline" && S.sel.view === "title") renderTimeline(); };
    };
  });
}
function applyBrightness() {
  const b = Number(store.get("brightness", 0)) || 0;
  document.documentElement.style.setProperty("--ui-b", `${b}%`);
}
function preferencesBox() {
  const b = Number(store.get("brightness", 0)) || 0;
  openModal(`<h2>${t("preferences")}</h2><h3>${t("appearance")}</h3>
    <label class="field"><span>${t("brightness")}</span>
      <div class="row"><span class="shrink hint">${t("darker")}</span><input type="range" id="pref-bright" min="-8" max="14" step="1" value="${b}"><span class="shrink hint">${t("lighter")}</span>
      <button class="small shrink" id="pref-bright-def">${t("default")}</button></div>
      <div class="hint">${esc(t("brightness_hint"))}</div></label>
    <label class="field"><span>${t("skin")}</span>${selectHtml("skin", [["modern", t("skin_modern")], ["classic", t("skin_classic")]], store.get("skin", "modern"), 'id="pref-skin"')}<div class="hint">${esc(t("skin_hint"))}</div></label>
    <label class="field"><span>${t("cmd_theme")}</span>${selectHtml("theme", [["auto", t("theme_auto")], ["dark", t("theme_dark")], ["light", t("theme_light")]], store.get("theme", "auto"), 'id="pref-theme"')}</label>
    <label class="field"><span>${t("language")}</span>${selectHtml("lang", [["en", "English"], ["ja", "日本語"]], LANG, 'id="pref-lang"')}</label>
    <h3>${t("media_cache")}</h3>
    <label class="field"><span>${t("cache_folder")}</span>
      <div class="row"><input id="pref-cache" class="mono" placeholder="${esc(t("cache_in_project"))}">
      <button class="small shrink" id="pref-cache-set">${t("cache_use")}</button><button class="small shrink" id="pref-cache-def">${t("cache_in_project_short")}</button></div>
      <div class="hint" id="pref-cache-hint">${esc(t("cache_hint"))}</div></label>
    <label class="field"><span>${t("cache_limit")}</span>
      <div class="row"><input id="pref-cache-limit" type="number" min="0" step="1"><span class="shrink">${t("cache_limit_unit")}</span>
      <button class="small shrink" id="pref-cache-limit-def">${t("default")}</button></div>
      <div class="hint" id="pref-cache-limit-hint"></div></label>
    <h3>${t("jobs_heading")}</h3>
    <label class="field"><span>${t("enc_threads")}</span>
      <div class="row"><input id="pref-threads" type="number" min="0" step="1" placeholder="0"><span class="shrink" id="pref-threads-unit"></span></div>
      <div class="hint">${esc(t("enc_threads_hint"))}</div></label>
    <label class="field"><span></span><label><input type="checkbox" id="pref-low"> ${t("low_priority")}</label><div class="hint">${esc(t("low_priority_hint"))}</div></label>
    <h3>${t("updates_heading")}</h3>
    ${updateAtStartHtml("pref-update-start")}`);
  wireUpdateAtStart("pref-update-start");
  // the media cache: in the project folder, or one folder for every project
  const showCache = (r) => {
    if (!$("#pref-cache")) return;
    $("#pref-cache").value = r.cache_dir || "";
    $("#pref-cache-hint").textContent = `${t("cache_hint")} ${t("cache_now", { p: r.project_cache })}`;
    $("#pref-cache-limit").value = r.cache_limit_gb;
    $("#pref-cache-limit").disabled = !!r.cache_limit_env;
    $("#pref-cache-limit-hint").textContent = t("cache_limit_hint", { n: ((r.encode_cache_bytes || 0) / 1e9).toFixed(1) });
    // (how the jobs share the computer; §236)
    $("#pref-threads").value = r.encoder_threads || "";
    $("#pref-threads").disabled = !!r.threads_env;
    $("#pref-threads-unit").textContent = t("enc_threads_unit", { n: r.cpus || 1 });
    $("#pref-low").checked = !!r.low_priority;
  };
  const putCache = (v) => api("/api/settings", { method: "PUT", body: { cache_dir: v } }).then(showCache).catch((e) => alert(errText(e)));
  api("/api/settings").then(showCache).catch(() => {});
  $("#pref-cache-set").onclick = () => putCache($("#pref-cache").value.trim() || null);
  $("#pref-cache-def").onclick = () => putCache(null);
  const putLimit = (v) => api("/api/settings", { method: "PUT", body: { cache_limit_gb: v } }).then(showCache).catch((e) => alert(errText(e)));
  $("#pref-cache-limit").onchange = (e) => { const v = Number(e.target.value); if (e.target.value !== "" && v >= 0) putLimit(v); };
  $("#pref-cache-limit-def").onclick = () => putLimit(null);
  // (a whole number from 0, empty or 0: no limit; §316)
  $("#pref-threads").onchange = (e) => {
    const v = Number(e.target.value), n = e.target.value.trim() === "" || !Number.isFinite(v) ? 0 : Math.max(0, Math.round(v));
    api("/api/settings", { method: "PUT", body: { encoder_threads: n } }).then(showCache).catch((err) => alert(errText(err)));
  };
  $("#pref-low").onchange = (e) => api("/api/settings", { method: "PUT", body: { low_priority: e.target.checked } }).then(showCache).catch((err) => alert(errText(err)));
  const set = (v) => { store.set("brightness", v); applyBrightness(); };
  $("#pref-bright").oninput = (e) => set(Number(e.target.value));
  $("#pref-bright-def").onclick = () => { $("#pref-bright").value = 0; set(0); };
  $("#pref-lang").onchange = (e) => { setLang(e.target.value); renderAll(); preferencesBox(); };
  $("#pref-theme").onchange = (e) => { store.set("theme", e.target.value); applyTheme(); };
  $("#pref-skin").onchange = (e) => { store.set("skin", e.target.value); applyTheme(); renderAll(); };
}
// the theme: Auto (unset: as the system's Light / Dark appearance), Dark or Light
const SYSTEM_LIGHT = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;
SYSTEM_LIGHT?.addEventListener?.("change", () => applyTheme());
function themeNow() {
  const th = store.get("theme", "auto");
  return th === "light" || th === "dark" ? th : SYSTEM_LIGHT?.matches ? "light" : "dark";
}
function applyTheme() {
  const th = themeNow(), skin = store.get("skin", "modern");
  if (th === "light") document.documentElement.dataset.theme = "light"; else delete document.documentElement.dataset.theme;
  // the skin: Modern (default) or Classic (the classic disc authoring look)
  if (skin === "classic") document.documentElement.dataset.skin = "classic"; else delete document.documentElement.dataset.skin;
}

// ---------------------------------------------------------------- boot
function applyState(r) {
  S.project = r.project; S.dir = r.dir; S.rev = r.rev; S.media = r.media; S.check = r.check;
  S.menuCheck = null; menuCheckLater();
  S.tools = r.tools; S.platform = r.platform; S.version = r.version; S.runningJob = r.job; S.runningJobs = r.jobs;
  S.limits = r.limits || null;
}
async function boot() {
  const m = location.hash.match(/token=([\w-]+)/);
  if (m) { S.token = m[1]; sessionStorage.setItem("oncemore.token", S.token); history.replaceState(null, "", location.pathname); }
  else S.token = sessionStorage.getItem("oncemore.token") || "";
  await loadPrefs();
  try { applyState(await api("/api/state")); refreshEncodeStatus(); loadRecent(); }
  catch (e) { document.body.innerHTML = `<div class="empty"><h2>oncemore</h2><p>${esc(errText(e))}</p><p class="hint">Open the URL printed by <code>oncemore gui</code>.</p></div>`; return; }
  const first = P()?.menus?.[0];
  S.sel = first ? { view: "menu", id: first.id } : { view: "disc" };
  if (first) S.lastMenu = first.id;
  renderAll();
  resumeJob(S.runningJob);
  loadQueue();
  updatesAtStart();
}
// the page was opened (or reloaded) while a build or transcode runs
function resumeJob(job) {
  if (!job || job.queue) return;      // (the queue's builds: followed by loadQueue, §237)
  if (job.kind === "transcode" || job.kind === "slideshows") { if (!S.transcoding) followTranscode(job.id, job.kind); return; }
  if (job.kind === "burn_image") {
    // (every writer burning: several at once are one dialog; §232)
    const all = (S.runningJobs || []).filter((j) => j.kind === "burn_image" && j.path === job.path);
    const [first, ...more] = all.length ? all : [job];
    // (the writers burning are those the dialog names, so another copy goes on their count)
    if (first.device && !S.recorder) { S.recorder = first.device; S.burnAlso = more.map((j) => j.device).filter(Boolean); }
    // (each writer's copies before the burn running and the copies wanted
    // come back with it; an image that cannot be read now: no size made up; §279)
    api("/api/disc_image?" + new URLSearchParams({ path: job.path })).catch(() => ({ path: job.path, bytes: null, kind: null }))
      .then((info) => burnImageRun(info, first.copies || 0, { id: first.id, device: first.device, done: false },
        more.map((j) => ({ id: j.id, device: j.device, done: false, copies: j.copies, target: j.target, test: j.test })),
        { target: first.target, test: first.test }));
    return;
  }
  if (S.job && S.job.id === job.id) return;
  S.job = { id: job.id, done: false }; S.jobEvents = []; S.jobNext = 0;
  pollJob();
}
// ---------------------------------------------------------------- tools (menu viewer)
// Selection (V) selects and moves, Text (T) places a text where you click,
// Zoom (Z) zooms in (Alt / Option: out).
function setTool(tool) {
  S.tool = tool;
  renderToolbar();
  if (S.sel.view === "menu") renderMain();
}
// buttons whose areas overlap cannot both be reached reliably: outlined in red
// (areas measured by the server exactly as the build lays them out)
// The server's layout of a menu's buttons, kept for the last few states of
// the menus (keyed by all of the menu: each edit is a new one), not for every
// state a session went through (§279)
const ROUTING_KEPT = 8;
const routingKey = (menu) => JSON.stringify([menu, curPage(menu), P().disc.standard, P().disc.aspect]);
async function routingOf(menu, k = routingKey(menu)) {
  S.routing = S.routing || {};
  let r = S.routing[k];
  if (!r) r = await api("/api/routing", { method: "POST", body: { project: S.project, menu: pageId(menu) } });
  delete S.routing[k]; S.routing[k] = r;            // (the newest last)
  const keys = Object.keys(S.routing);
  for (const old of keys.slice(0, Math.max(0, keys.length - ROUTING_KEPT))) delete S.routing[old];
  return r;
}
async function checkOverlaps(stage, menu, scale, sx) {
  S.routing = S.routing || {};
  const k = routingKey(menu);
  clearTimeout(S.overlapTimer);
  S.overlapTimer = setTimeout(async () => {
    let r;
    try { r = await routingOf(menu, k); } catch (e) { return; }
    if (!document.body.contains(stage)) return;
    stage.querySelectorAll(".overlap").forEach((n) => n.remove());
    const b = r.buttons;
    const hit = new Set();
    for (let i = 0; i < b.length; i++) for (let j = i + 1; j < b.length; j++) {
      const [a0, a1, a2, a3] = b[i].rect, [b0, b1, b2, b3] = b[j].rect;
      if (a0 < b2 && b0 < a2 && a1 < b3 && b1 < a3) { hit.add(i); hit.add(j); }
    }
    for (const i of hit) {
      const [x0, y0, x1, y1] = b[i].rect, d = document.createElement("div");
      d.className = "overlap"; d.dataset.button = b[i].id; d.title = t("overlap_hint");
      Object.assign(d.style, { left: `${x0 * sx * scale}px`, top: `${y0 * scale}px`, width: `${(x1 - x0) * sx * scale}px`, height: `${(y1 - y0) * scale}px` });
      stage.appendChild(d);
    }
  }, S.routing[k] ? 0 : 500);
}
// The pick whip: drag from the ◎ next to a link in Properties to a title, menu
// or playlist (project panel or flowchart) to set that link.
// Drag a row (by a part that is not a field or a button) to another row's place to move it
// there, as in the classic apps' panels; ▲ / ▼ stay for the keyboard. rows: [{el, at}] in
// order (at: its index in the list); move(from, to) with list indices
function dragReorder(rows, move) {
  const moveBy = (from, to) => { const l = rows.map((r) => r.at); return [l[from], l[to]]; };
  rows.forEach((r, k) => r.el.addEventListener("pointerdown", (ev) => {
    if (secondaryClick(ev) || ev.target.closest("button, input, select, textarea, a, [contenteditable=true]")) return;
    // (text left selected would be dragged by the browser instead of the row)
    const clearSel = () => { const sel = getSelection(); if (sel && !sel.isCollapsed) sel.removeAllRanges(); };
    clearSel();
    const x0 = ev.clientX, y0 = ev.clientY, boxes = rows.map((x) => x.el.getBoundingClientRect());
    let to = k, started = false;
    const near = (e) => {
      let best = k, d0 = Infinity;
      boxes.forEach((b, j) => { const d = Math.hypot(e.clientX - (b.left + b.width / 2), e.clientY - (b.top + b.height / 2)); if (d < d0) { d0 = d; best = j; } });
      return best;
    };
    const mv = (e) => {
      if (!started && Math.hypot(e.clientX - x0, e.clientY - y0) < 6) return;
      if (!started) { started = true; r.el.classList.add("reordering"); r.el.setPointerCapture?.(ev.pointerId); }
      e.preventDefault(); clearSel();       // (a row dragged selects no text on its way)
      rows[to]?.el.classList.remove("reorder-to");
      to = near(e);
      if (to !== k) rows[to].el.classList.add("reorder-to");
    };
    const up = () => {
      window.removeEventListener("pointermove", mv); window.removeEventListener("pointerup", up);
      r.el.classList.remove("reordering"); rows[to]?.el.classList.remove("reorder-to");
      if (!started) return;
      // (the click that ends a drag does not also choose the row)
      r.el.addEventListener("click", (e) => { e.stopImmediatePropagation(); e.preventDefault(); }, { capture: true, once: true });
      if (to !== k) move(...moveBy(k, to));
    };
    window.addEventListener("pointermove", mv); window.addEventListener("pointerup", up);
  }));
}
const spliceMove = (l, from, to) => { const [x] = l.splice(from, 1); l.splice(to, 0, x); };
function startWhip(ev, apply, origin) {
  ev.preventDefault();
  const from = origin.getBoundingClientRect();
  const x0 = from.left + from.width / 2, y0 = from.top + from.height / 2;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "whip-line");
  svg.innerHTML = `<line x1="${x0}" y1="${y0}" x2="${x0}" y2="${y0}"/><circle cx="${x0}" cy="${y0}" r="4"/>`;
  document.body.appendChild(svg);
  const line = svg.querySelector("line"), dot = svg.querySelector("circle");
  const targetAt = (x, y) => {
    const el = document.elementFromPoint(x, y);
    const nav = el?.closest?.(".nav-item[data-view]");
    if (nav && LISTS[nav.dataset.view]) return { el: nav, action: `${nav.dataset.view}:${nav.dataset.id}` };
    const ch = el?.closest?.("[data-link^='chapter:']");          // a chapter row or a chapter marker in the timeline
    if (ch) return { el: ch, action: ch.dataset.link };
    const node = el?.closest?.("[data-node]");
    if (node) {
      const id = node.dataset.node;
      if (id === "playall" || id === "stop") return { el: node, action: id };
      if (/^(title|menu|playlist):/.test(id)) return { el: node, action: id };
    }
    return null;
  };
  let cur = null;
  const move = (e) => {
    line.setAttribute("x2", e.clientX); line.setAttribute("y2", e.clientY);
    dot.setAttribute("cx", e.clientX); dot.setAttribute("cy", e.clientY);
    // near the edge of the flowchart or the project panel: scroll it
    const sc = document.elementFromPoint(e.clientX, e.clientY)?.closest?.("#flow, #sidebar");
    if (sc) {
      const r = sc.getBoundingClientRect();
      if (e.clientX > r.right - 24) sc.scrollLeft += 16; else if (e.clientX < r.left + 24) sc.scrollLeft -= 16;
      if (e.clientY > r.bottom - 24) sc.scrollTop += 16; else if (e.clientY < r.top + 24) sc.scrollTop -= 16;
    }
    const tg = targetAt(e.clientX, e.clientY);
    if (cur?.el !== tg?.el) { cur?.el.classList.remove("whip-target"); tg?.el.classList.add("whip-target"); }
    cur = tg;
  };
  const up = () => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
    svg.remove(); cur?.el.classList.remove("whip-target");
    if (cur) apply(cur.action);
  };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
}
const whipHtml = (key) => `<span class="whip" data-whip="${key}" title="${esc(t("whip_hint"))}" role="button" tabindex="-1">◎</span>`;
// Object menu: stacking order and converting texts and buttons
function arrangeElement(where) {
  const menu = curMenu(), k = S.element;
  if (!menu || !k) return;
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id), l = elementList(mm, k.kind), [it] = l.splice(k.i, 1);
    // (one kind of object stacks over another: pictures over shapes, texts over pictures, buttons on top)
    const to = { front: l.length, back: 0, forward: Math.min(l.length, k.i + 1), backward: Math.max(0, k.i - 1) }[where];
    l.splice(to, 0, it);
    S.element = { kind: k.kind, i: to }; S.sels = [S.element];
  });
}
function convertElement() {
  const menu = curMenu(), k = S.element;
  if (!menu || !k || k.kind === "shape" || k.kind === "image") return;
  commit((p) => {
    const mm = p.menus.find((x) => x.id === menu.id);
    if (k.kind === "text") {
      const [tx] = mm.texts.splice(k.i, 1), { text, ...rest } = tx;
      mm.buttons.push({ ...rest, id: uniqueId("button", mm.buttons.map((b) => b.id)), label: text, action: "stop" });
      S.element = { kind: "button", i: mm.buttons.length - 1 };
    } else {
      const b = mm.buttons[k.i];
      if (mm.buttons.length <= 1 || !b.label) return;           // a menu keeps one button
      mm.buttons.splice(k.i, 1);
      const { id, label, action, nav, auto_activate, image, highlight_image, thumbnail, width, ...rest } = b;
      (mm.texts = mm.texts || []).push({ ...rest, text: label });
      S.element = { kind: "text", i: mm.texts.length - 1 };
    }
    S.sels = [S.element];
  });
}

// ---------------------------------------------------------------- routing and linking
// The remote's arrow keys between the buttons, as the disc will have them
// (computed by the server from the real layout; set ones solid, automatic
// ones dashed).
async function drawRouting(stage, menu, scale, sx) {
  let r;
  try { r = await routingOf(menu); } catch (e) { return; }
  if (!document.body.contains(stage) || stage.querySelector(".routing")) return;
  const byId = Object.fromEntries(r.buttons.map((b) => [b.id, b]));
  const X = (x) => x * sx * scale, Y = (y) => y * scale;
  const edge = (rect, d) => {
    const [x0, y0, x1, y1] = rect, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    return { up: [cx, y0], down: [cx, y1], left: [x0, cy], right: [x1, cy] }[d];
  };
  const back = { up: "down", down: "up", left: "right", right: "left" };
  // up / down (left / right) pairs run side by side instead of on top of each other
  const nudge = { up: [-4, 0], down: [4, 0], left: [0, -4], right: [0, 4] };
  const paths = [];
  for (const b of r.buttons) {
    for (const d of ["up", "down", "left", "right"]) {
      const to = byId[b.nav[d]];
      if (!to || to.id === b.id) continue;
      const vertical = d === "up" || d === "down";
      const [ax, ay] = edge(b.rect, d), [bx, by] = edge(to.rect, back[d]);
      // wrapping round (down from the last button to the first): an arc
      // outside the buttons instead of a line through them
      const wraps = vertical ? (d === "down") !== (by > ay) : (d === "right") !== (bx > ax);
      let path;
      if (wraps) {
        const side = vertical ? (d === "down" ? "right" : "left") : (d === "right" ? "down" : "up");
        const [sx1, sy1] = edge(b.rect, side), [sx2, sy2] = edge(to.rect, side);
        const out = { right: [36, 0], left: [-36, 0], down: [0, 30], up: [0, -30] }[side];
        const x1 = X(sx1), y1 = Y(sy1), x2 = X(sx2), y2 = Y(sy2);
        const far = vertical ? Math.max(x1, x2) * (side === "right") + Math.min(x1, x2) * (side === "left") : 0;
        const c1 = vertical ? [far + out[0], y1] : [x1, (side === "down" ? Math.max(y1, y2) : Math.min(y1, y2)) + out[1]];
        const c2 = vertical ? [far + out[0], y2] : [x2, c1[1]];
        path = `M${x1.toFixed(1)},${y1.toFixed(1)} C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`;
      } else {
        const [nx, ny] = nudge[d];
        const x1 = X(ax) + nx, y1 = Y(ay) + ny, x2 = X(bx) + nx, y2 = Y(by) + ny;
        path = `M${x1.toFixed(1)},${y1.toFixed(1)} L${x2.toFixed(1)},${y2.toFixed(1)}`;
      }
      const manual = (r.manual[b.id] || []).includes(d);
      paths.push(`<path class="${manual ? "manual" : ""} ${wraps ? "wrap" : ""}" data-route="${esc(b.id)}:${d}" d="${path}" marker-end="url(#route-arrow)"><title>${esc(b.id)} ${d} → ${esc(to.id)}</title></path>`,
        `<path class="route-hit" data-hit="${esc(b.id)}:${d}" d="${path}"><title>${esc(b.id)} ${d} → ${esc(to.id)}</title></path>`);
    }
  }
  // each button's number on the remote (its place plus the menu's offset)
  r.buttons.forEach((b, i) => {
    const [x0, y0] = b.rect;
    paths.push(`<g class="bnum" data-bnum="${esc(b.id)}"><circle cx="${X(x0) + 9}" cy="${Y(y0) + 9}" r="9"/><text x="${X(x0) + 9}" y="${Y(y0) + 13}" text-anchor="middle">${i + 1 + (menu.button_offset || 0)}</text></g>`);
  });
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "routing");
  svg.setAttribute("width", stage.clientWidth); svg.setAttribute("height", stage.clientHeight);
  svg.innerHTML = `<defs><marker id="route-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z"/></marker></defs>${paths.join("")}`;
  stage.appendChild(svg);
  // drag an arrow onto the button that key should go to, as in the classic apps (it is then
  // set by you: solid; Properties > Navigation shows it)
  svg.querySelectorAll(".route-hit").forEach((hit) => hit.addEventListener("pointerdown", (ev) => {
    if (secondaryClick(ev)) return;
    ev.preventDefault(); ev.stopPropagation();
    const [bid, d] = hit.dataset.hit.split(":");
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line"), r = stage.getBoundingClientRect();
    line.setAttribute("class", "route-drag"); line.setAttribute("marker-end", "url(#route-arrow)");
    for (const [k, v] of [["x1", ev.clientX - r.left], ["y1", ev.clientY - r.top], ["x2", ev.clientX - r.left], ["y2", ev.clientY - r.top]]) line.setAttribute(k, v);
    svg.appendChild(line);
    let over = null;
    const move = (e) => {
      line.setAttribute("x2", e.clientX - r.left); line.setAttribute("y2", e.clientY - r.top);
      const el = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".stage .el.button");
      if (el !== over) { over?.classList.remove("drop-target"); el?.classList.add("drop-target"); over = el; }
    };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      line.remove(); over?.classList.remove("drop-target");
      const to = over && menu.buttons[Number(over.dataset.i)];
      if (!to || to.id === bid) return;
      commit((p) => { const b = p.menus.find((x) => x.id === menu.id).buttons.find((x) => x.id === bid); b.nav = { ...(b.nav || {}), [d]: to.id }; });
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  }));
}
// Drag a title, menu or playlist from the project panel onto a button to link
// it, or onto an empty part of the menu to make a new button for it.
const LINK_TYPE = "application/x-oncemore-link";
const MEDIA_TYPE = "application/x-oncemore-media";      // an asset of the Project panel being dragged
function bindLinkSources(root) {
  root.querySelectorAll(".nav-item[data-view]").forEach((el) => {
    const kind = el.dataset.view;
    if (!["title", "menu", "playlist"].includes(kind)) return;
    el.draggable = true;
    el.ondragstart = (e) => { e.dataTransfer.setData(LINK_TYPE, `${kind}:${el.dataset.id}`); e.dataTransfer.effectAllowed = "link"; };
  });
  // a chapter (Timelines panel): dropped on a button, the button plays from it
  root.querySelectorAll(".crow[data-link]").forEach((el) => {
    el.draggable = true;
    el.ondragstart = (e) => { e.dataTransfer.setData(LINK_TYPE, el.dataset.link); e.dataTransfer.effectAllowed = "link"; };
  });
}
function linkLabel(action) {
  const [kind, id, n] = action.split(":");
  if (kind === "chapter") {
    const ti = P().titles.find((y) => y.id === id), c = ti && chapterEntries(ti)[Number(n) - 1];
    return (c?.name || t("chapter_label", { n })).toUpperCase();
  }
  if (kind === "title") { const x = P().titles.find((y) => y.id === id); return (x?.name || id).toUpperCase(); }
  if (kind === "playlist") { const x = (P().playlists || []).find((y) => y.id === id); return (x?.name || id).toUpperCase(); }
  return id.toUpperCase();
}
function bindLinkDrop(stage, menu, scale, sx) {
  const isMedia = (e) => [...(e.dataTransfer?.types || [])].includes(MEDIA_TYPE);
  const isLink = (e) => [...(e.dataTransfer?.types || [])].includes(LINK_TYPE) || isMedia(e);
  const clear = () => stage.querySelectorAll(".drop-target").forEach((x) => x.classList.remove("drop-target"));
  stage.addEventListener("dragover", (e) => {
    if (!isLink(e)) return;
    e.preventDefault(); e.dataTransfer.dropEffect = isMedia(e) ? "copy" : "link";
    clear();
    e.target.closest?.(".el.button")?.classList.add("drop-target");
    stage.classList.add("drop-on");
  });
  stage.addEventListener("dragleave", (e) => { if (!stage.contains(e.relatedTarget)) { clear(); stage.classList.remove("drop-on"); } });
  stage.addEventListener("drop", (e) => {
    if (!isLink(e)) return;
    e.preventDefault(); e.stopPropagation();
    clear(); stage.classList.remove("drop-on");
    if (isMedia(e)) return dropMedia(e, stage, menu, scale, sx);
    const action = e.dataTransfer.getData(LINK_TYPE);
    if (action === `menu:${menu.id}`) return;                  // a menu does not link to itself
    const btn = e.target.closest?.(".el.button");
    const rect = stage.getBoundingClientRect();
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      if (btn) { mm.buttons[Number(btn.dataset.i)].action = action; S.element = { kind: "button", i: Number(btn.dataset.i) }; return; }
      const x = Math.max(0, Math.min(700, Math.round((e.clientX - rect.left) / (sx * scale))));
      const y = Math.max(0, Math.min(discH() - 20, Math.round((e.clientY - rect.top) / scale)));
      const id = uniqueId(action.split(":")[1].replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 30) + "_btn", mm.buttons.map((b) => b.id));
      mm.buttons.push({ id, label: linkLabel(action), x, y, action, ...newOnPage(menu) });
      S.element = { kind: "button", i: mm.buttons.length - 1 };
    });
    S.sels = [S.element];
  });
}

// An asset dropped on a menu, as in the classic apps: a video makes a title and
// a button that plays it (on a button: that button plays it); with Alt (⌥) it
// is the menu's motion background instead. A picture is placed where it is
// dropped (with Alt: the background, or on an image button its picture); a
// sound is the menu's music; a layered Photoshop file becomes a menu.
function dropMedia(e, stage, menu, scale, sx) {
  const path = e.dataTransfer.getData(MEDIA_TYPE), item = S.media.find((m) => m.path === path);
  if (!item) return;
  const btn = e.target.closest?.(".el.button"), r = stage.getBoundingClientRect();
  const at = { x: Math.round((e.clientX - r.left) / (sx * scale)), y: Math.round((e.clientY - r.top) / scale) };
  const H = discH(), find = (p) => p.menus.find((x) => x.id === menu.id);
  S.selectedMedia = null;
  if (item.kind === "design") return mediaAction("psd", path);
  if (item.kind === "audio") return commit((p) => { find(p).audio = path; });
  if (item.kind === "image") {
    if (!e.altKey) return placeMenuPicture(path, at);
    return commit((p) => {
      const mm = find(p);
      if (btn && mm.buttons[Number(btn.dataset.i)].image) mm.buttons[Number(btn.dataset.i)].image = path;
      else { mm.background = path; delete mm.background_video; }
    });
  }
  if (item.kind !== "video") return;
  if (e.altKey) return commit((p) => { find(p).background_video = path; });
  let id;
  commit((p) => {
    id = addTitleFrom(p, path);
    const mm = find(p), action = `title:${id}`;
    if (btn) { const i = Number(btn.dataset.i); mm.buttons[i].action = action; S.element = { kind: "button", i }; }
    else {
      const bid = uniqueId(id + "_btn", mm.buttons.map((b) => b.id));
      mm.buttons.push({ id: bid, label: p.titles.find((x) => x.id === id).name.toUpperCase(),
        x: Math.max(0, Math.min(700, at.x)), y: Math.max(0, Math.min(H - 20, at.y)), action, ...newOnPage(menu) });
      S.element = { kind: "button", i: mm.buttons.length - 1 };
    }
    S.sels = [S.element];
  });
  takeSourceChapters(id);
}

// ---------------------------------------------------------------- commands
// Everything the menus can do, in one place: the menu bar (in a browser), the
// Mac app's own menu bar (it calls window.oncemoreCommand), right-click menus
// and keyboard shortcuts all run these. "mod" is ⌘ on a Mac and Ctrl elsewhere.
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
// a right click: the second button, or Control-click on a Mac (a one-button
// mouse; a trackpad's two-finger click comes as the second button). It opens
// the shortcut menu and never starts a drag or changes a selection it is in.
function secondaryClick(ev) { return ev.button === 2 || (IS_MAC && ev.ctrlKey && ev.button === 0); }
// the key that adds to (or takes from) a selection: Shift, and ⌘ on a Mac or Ctrl elsewhere
function addsToSelection(ev) { return ev.shiftKey || (IS_MAC ? ev.metaKey : ev.ctrlKey); }
// the command key of shortcuts: ⌘ on a Mac (Control there is its own key), Ctrl elsewhere
function modKey(ev) { return IS_MAC ? ev.metaKey : ev.ctrlKey || ev.metaKey; }
const IN_APP = /OncemoreApp/.test(navigator.userAgent);
const LISTS = { title: "titles", menu: "menus", playlist: "playlists" };
const hasProject = () => !!P();
const mediaChosen = () => !!S.selectedMedia && S.media.some((m) => m.path === S.selectedMedia);
const editing = () => (["title", "menu", "playlist"].includes(S.sel.view) && (P()[LISTS[S.sel.view]] || []).some((x) => x.id === S.sel.id));
function deleteItem(kind, id) {
  const x = (P()[LISTS[kind]] || []).find((y) => y.id === id);
  if (!x) return;
  // what pointed at it (and at a title's generated chapter menus) stops instead
  const gone = new Set([`${kind}:${id}`, ...(kind === "title" ? generatedMenus().filter((g) => g.title === id).map((g) => `menu:${g.id}`) : [])]);
  const change = (p) => {
    p[LISTS[kind]] = p[LISTS[kind]].filter((y) => y.id !== id);
    if (kind === "playlist" && !p.playlists.length) delete p.playlists;
    dropRefs(p, gone, kind === "title" ? id : null);
  };
  // (what else the delete changes is said in the question; §330)
  const fx = linkEffects(change, [kind === "playlist" ? id : null]);
  const more = [fx.links.length ? t("fx_stop", { where: fx.links.join(t("nl_fx_sep")) }) : "",
    fx.playlists.length ? t("fx_playlists_gone", { where: fx.playlists.join(t("nl_fx_sep")) }) : ""].filter(Boolean);
  if (!confirm(t("confirm_delete", { x: x.name || x.id }) + (more.length ? "\n\n" + more.join("\n") : ""))) return;
  commit(change);
  select("disc");
}
// What a change does to the rest of the project's links, worked out on a
// copy before it is made (§330): the links that now play something else or
// stop (buttons, end actions, the disc's start and title key), and the
// playlists it leaves out (but those in `own`, the one being deleted)
function linkEffects(change, own = []) {
  const before = P(), after = JSON.parse(JSON.stringify(before));
  change(after);
  const links = [], q = (x) => `“${x}”`;
  if ((before.disc.first_play || null) !== (after.disc.first_play || null)) links.push(t("first_play"));
  if ((before.disc.title_key || null) !== (after.disc.title_key || null)) links.push(t("title_key"));
  for (const m of after.menus || []) {
    const was = (before.menus || []).find((y) => y.id === m.id);
    if (!was) continue;
    for (const b of m.buttons || []) {
      const o = (was.buttons || []).find((y) => y.id === b.id);
      if (o && (o.action !== b.action || (o.override || null) !== (b.override || null))) links.push(t("nl_fx_button", { menu: m.name || m.id, button: b.label || b.id }));
    }
    if ((was.end_action || null) !== (m.end_action || null)) links.push(t("fx_end_of", { x: q(m.name || m.id) }));
  }
  for (const k of ["titles", "playlists"]) for (const y of after[k] || []) {
    const was = (before[k] || []).find((z) => z.id === y.id);
    if (was && (was.end_action || null) !== (y.end_action || null)) links.push(t("fx_end_of", { x: q(y.name || y.id) }));
  }
  // (the buttons over a title and the scripts, said as a menu's buttons are; §380)
  for (const y of after.titles || []) {
    const was = (before.titles || []).find((z) => z.id === y.id);
    for (const b of (was && y.buttons) || []) {
      const o = (was.buttons || []).find((z) => z.id === b.id);
      if (o && o.action !== b.action) links.push(t("fx_title_button", { title: y.name || y.id, button: b.id }));
    }
  }
  for (const [k, v] of Object.entries(after.scripts || {}))
    if ((before.scripts || {})[k] !== undefined && before.scripts[k] !== v) links.push(t("fx_script", { id: k }));
  const kept = new Set((after.playlists || []).map((y) => y.id));
  const playlists = (before.playlists || []).filter((y) => !kept.has(y.id) && !own.includes(y.id)).map((y) => t("nl_fx_playlist", { id: y.name || y.id }));
  return { links, playlists };
}
function dropRefs(p, gone, titleId) {
  // (a link to a button of a menu that goes, menu:<id>:<button>, goes with it; §380)
  const dead = (a) => !!a && (gone.has(a) || gone.has(a.replace(/^(menu:[^:]+):.*$/, "$1")) || (titleId && a.startsWith(`chapter:${titleId}:`)));
  // (a script's play of what goes plays stop instead, as a button's link does; §380)
  for (const k of Object.keys(p.scripts || {}))
    p.scripts[k] = p.scripts[k].replace(/\b(?:menu|title|chapter|playlist):[A-Za-z0-9_:-]+/g, (a) => (dead(a) ? "stop" : a));
  if (dead(p.disc.first_play)) delete p.disc.first_play;
  if (dead(p.disc.title_key)) delete p.disc.title_key;
  // (a layer break in the title deleted: the disc chooses one again; §266)
  if (titleId && p.disc.layer_break?.startsWith(titleId + ":")) delete p.disc.layer_break;
  for (const ti of p.titles || []) {
    if (dead(ti.end_action)) ti.end_action = "stop";
    if (ti.remote_menu && dead(`menu:${ti.remote_menu}`)) delete ti.remote_menu;
    if (ti.auto_chapter_menu && typeof ti.auto_chapter_menu === "object" && dead(ti.auto_chapter_menu.back)) delete ti.auto_chapter_menu.back;
    for (const b of ti.buttons || []) if (dead(b.action)) b.action = "stop";
  }
  for (const m of p.menus || []) {
    for (const b of m.buttons || []) {
      if (dead(b.action)) { b.action = "stop"; delete b.override; delete b.transition; delete b.transition_effect; delete b.transition_duration; }
      if (dead(b.override)) delete b.override;
    }
    if (dead(m.end_action)) m.end_action = "stop";
    if (m.return_to && dead(`menu:${m.return_to}`)) delete m.return_to;
  }
  for (const ti of p.titles || [])
    if (ti.auto_chapter_menu?.return_to && dead(`menu:${ti.auto_chapter_menu.return_to}`)) delete ti.auto_chapter_menu.return_to;
  for (const pl of p.playlists || []) {
    if (dead(pl.end_action)) pl.end_action = "stop";
    if (titleId) pl.items = pl.items.filter((it) => it !== titleId && !it.startsWith(titleId + ":"));
  }
  if (p.playlists) p.playlists = p.playlists.filter((pl) => pl.items.length);
  if (p.playlists && !p.playlists.length) delete p.playlists;
}
function duplicateItem(kind, id) {
  const list = P()[LISTS[kind]] || [], i = list.findIndex((y) => y.id === id);
  if (i < 0) return;
  const ids = kind === "menu" ? allMenuIds() : list.map((y) => y.id);
  const nid = uniqueId(`${id.replace(/_copy\d*$/, "")}_copy`, ids);
  commit((p) => {
    const c = JSON.parse(JSON.stringify(p[LISTS[kind]][i]));
    c.id = nid;
    if (c.name) c.name = t("copy_of", { x: c.name });
    if (kind === "title") delete c.auto_chapter_menu;      // its chapter menus would clash
    p[LISTS[kind]].splice(i + 1, 0, c);
  });
  select(kind, nid);
}
function moveItem(kind, id, delta) {
  const list = P()[LISTS[kind]] || [], i = list.findIndex((y) => y.id === id), j = i + delta;
  if (i < 0 || j < 0 || j >= list.length) return;
  commit((p) => { const l = p[LISTS[kind]]; [l[i], l[j]] = [l[j], l[i]]; });
}
// (a title or playlist that ends in Stop, on a disc with a menu: the disc stops after it,
// which is seldom what is wanted; said, the value left as it is: §174)
function setFirstPlay(kind, id) {
  commit((p) => { p.disc.first_play = `${kind}:${id}`; });
  const x = (P()[LISTS[kind]] || []).find((y) => y.id === id);
  const end = x && (kind === "playlist" ? x.end_action || "stop" : x.end_action);
  if (end === "stop" && ((P().menus || []).length || generatedMenus().length)) alert(t("fp_stops", { x: x.name || x.id }));
}
function pickPsd() {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".psd,.psb";
  inp.onchange = () => { if (inp.files[0]) { S.psdAfterUpload = new Set([...(S.psdAfterUpload || []), inp.files[0].name]); uploadFiles([inp.files[0]]); } };
  inp.click();
}
function revealProject() {
  api("/api/reveal", { method: "POST", body: { path: "project.oncemore.json" } }).catch((e) => alert(errText(e)));
}
function aboutBox() {
  openModal(`<h2>oncemore</h2><p>${esc(t("about_text"))}</p><p class="hint">${esc(S.version || "")} · GPL-3.0</p>
    <p>${esc(t("sponsor_text"))}</p><div class="dlg-buttons"><span class="spacer"></span><button id="about-sponsor">${esc(t("cmd_sponsor"))}</button></div>`);
  $("#about-sponsor").onclick = () => openLink(SPONSOR_URL);
}
function shortcutsSheet() {
  const rows = Object.entries(COMMANDS).filter(([, c]) => c.key && !c.app).map(([id, c]) => `<tr><td>${esc(t("cmd_" + id))}</td><td class="mono">${esc(keyLabel(c.key))}</td></tr>`).join("");
  openModal(`<h2>${t("cmd_shortcuts")}</h2><table class="shortcuts">${rows}
    <tr><td>${esc(t("nudge"))}</td><td class="mono">← ↑ → ↓ / ${esc(keyLabel("shift"))}</td></tr></table>`);
}
const WS = (k) => () => {
  if (k === "author") { if (S.leftTab === "build") S.leftTab = "project"; const last = S.lastAuthor || { view: "disc" }; select(last.view, last.id); }
  else select(k);
};
// what a command acts on
const inMenu = () => S.sel.view === "menu" && !!curMenu();
const inTitle = () => S.sel.view === "title" && !!curTitle();
// Why a chapter command is greyed (its tooltip in the menu, the key of what
// is said, or null): no timeline open, a slideshow (its chapters are its
// slides), no recording yet, and with `need`: "length" (the recording's length
// not read yet), "one" (a timeline of clips), "some" (no chapters to clear);
// DECISIONS §193
function whyChapter(need) {
  if (!hasProject()) return "why_no_project";
  if (!inTitle()) return "why_no_timeline";
  const ti = curTitle();
  if (ti.slideshow) return "why_slideshow";
  if (isSlot(ti)) return "why_no_recording";
  if (need === "one" && ti.clips) return "why_clips";
  if (need === "length" && !(titleLength(ti) > 0)) return "why_no_length";
  if (need === "some" && chaptersOf(ti).length <= 1) return "why_no_chapters";
  return null;
}
const oneElement = () => hasElements() && (S.sels?.length || 1) === 1;
const selElements = () => (S.sels?.length ? S.sels : S.element ? [S.element] : []);
const curItem = () => (editing() ? { kind: S.sel.view, id: S.sel.id } : null);
const textField = () => ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName) || !!document.activeElement?.isContentEditable;
const toggle = (key) => () => { S[key] = !S[key]; renderMain(); };
const COMMANDS = {
  // -- File
  new_project: { key: "mod+n", run: () => folderBox("new") },
  quick_disc: { run: () => quickDiscBox() },
  open_project: { key: "mod+o", run: () => folderBox("open") },
  ...Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`recent_${i + 1}`, { run: () => openRecent(S.recent?.[i]), when: () => !!S.recent?.[i]?.exists && S.recent[i].path !== S.dir, label: () => S.recent?.[i]?.name || "" }])),
  save: { key: "mod+s", run: saveNow, when: hasProject },
  save_as: { key: "mod+shift+s", run: () => folderBox("save_as"), when: hasProject },
  revert_backup: { run: backupsBox, when: hasProject },
  save_project_template: { run: saveProjectTemplateBox, when: hasProject },
  import_template: { run: importTemplateBox, when: hasProject },
  import_files: { key: "mod+i", run: pickFiles, when: hasProject },
  link_files: { run: () => linkFilesBox(), when: hasProject },
  import_menu: { run: () => pickUpload(".psd,.psb,.png,.jpg,.jpeg,.bmp,.tif,.tiff,.webp,.gif,.tga", false, ([path]) => importAsMenu(path)), when: hasProject },
  import_psd: { run: pickPsd, when: hasProject },
  import_timeline: { run: () => pickUpload("video/*,audio/*,.mkv,.m2ts,.mts,.vob,.ts,.dv,.ac3,.dts,.m2v,.mp2,.mpa,.wma", true, (paths) => paths.forEach((x) => mediaAction("title", x))), when: hasProject },
  import_slideshow: { run: () => pickUpload("image/*,.tga", true, (paths) => newSlideshow(paths)), when: hasProject },
  import_popup: { run: () => pickUpload(".psd,.psb,.png,.jpg,.jpeg,.bmp,.tif,.tiff,.webp,.gif,.tga", false, ([path]) => importAsMenu(path, popupTitle())), when: () => hasProject() && (P().titles || []).length > 0 },
  replace_asset: { run: () => replaceAssetBox(), when: hasProject },
  remove_unused: { run: () => removeMedia(unusedMedia(), true), when: () => hasProject() && unusedMedia().length > 0 },
  locate_asset: { run: () => replaceAssetBox(missingAssets()[0]), when: () => hasProject() && missingAssets().length > 0 },
  interpret_footage: { run: () => titleFieldsBox("interpret_footage"), when: () => inTitle() && !curTitle().slideshow },
  transcode_title: { run: () => transcode([S.sel.id]), when: () => S.sel.view === "title" && editing() && !S.transcoding },
  transcode_all: { run: () => transcode(null), when: () => hasProject() && (P().titles || []).length > 0 && !S.transcoding },
  transcode_settings: { run: () => titleFieldsBox("transcode_settings"), when: () => inTitle() && !curTitle().slideshow },
  render_slideshows: { run: renderSlideshows, when: () => hasProject() && (P().titles || []).some((x) => x.slideshow) && !S.transcoding },
  project_settings: { run: () => { S.leftTab = S.leftTab === "build" ? "project" : S.leftTab; S.activeFrame = "props"; select("disc"); }, when: hasProject },
  rom_folder: { run: romFilesBox, when: hasProject },
  preview: { key: "shift+space", run: () => { S.simEdited = S.sel.view === "menu" && curMenu() ? S.sel.id : S.sel.view === "sim" ? S.simEdited : null; S.simFresh = S.sel.view !== "sim"; select("sim"); }, when: () => hasProject() && (P().titles || []).length > 0 },
  check: { run: runCheck, when: hasProject },
  build: { key: "mod+b", run: () => select("build"), when: hasProject },
  build_dvd_iso: { run: () => buildAs("dvd", "iso"), when: hasProject },
  build_dvd_folder: { run: () => buildAs("dvd", "folder"), when: hasProject },
  build_dvd_disc: { run: () => buildAs("dvd", "disc"), when: hasProject },
  build_bd_iso: { run: () => buildAs("bluray", "iso"), when: hasProject },
  build_bd_folder: { run: () => buildAs("bluray", "folder"), when: hasProject },
  build_bd_disc: { run: () => buildAs("bluray", "disc"), when: hasProject },
  build_web: { run: () => buildAs("web", "folder"), when: hasProject },
  reveal: { run: revealProject, when: hasProject },
  // (while a burn runs: that burn's dialog again; §260)
  burn_image: { run: () => (burnRunning() ? S.burnImage.show() : burnImageBox()), when: () => !!S.dir },
  // File > Print files: the case insert and the disc label as PDF files in exports/ (§239)
  print_jacket: { run: () => exportFile({ kind: "jacket", project: S.project, paper: paperSize() }), when: hasProject },
  print_label: { run: () => exportFile({ kind: "label", project: S.project, paper: paperSize() }), when: hasProject },
  import_disc: { run: () => importDiscBox(), when: hasProject },
  close_window: { app: true, key: "mod+w" },
  // -- Edit
  undo: { key: "mod+z", run: undo, when: () => S.undo.length > 0 },
  redo: { key: "mod+shift+z", run: redo, when: () => S.redo.length > 0 },
  cut: { key: "mod+x", run: (via) => { copySelection(via); deleteSelection(); }, when: () => hasElements() || (!!curItem() && S.sel.view !== "playlist") },
  copy: { key: "mod+c", run: copySelection, when: () => hasElements() || !!curItem() },
  paste: { key: "mod+v", run: pasteClipboard, when: () => (inMenu() && !!S.clip?.length) || (hasProject() && !!S.clipItem) },
  // (a file chosen in the Project panel's list: taken out of the project, the key too: §174)
  delete: { key: "delete", run: (via) => (mediaChosen() ? removeMedia(mediaChoice()) : hasElements() ? deleteElements() : via !== "key" ? deleteItem(S.sel.view, S.sel.id) : sayNote(t("why_delete_key"))),
    when: () => mediaChosen() || hasElements() || editing() },
  duplicate: { key: "mod+d", run: () => (hasElements() ? duplicateElements(false) : duplicateItem(S.sel.view, S.sel.id)),
    when: () => hasElements() || (editing() && S.sel.view !== "playlist") },
  select_all: { key: "mod+a", run: selectAllElements, when: () => inMenu() && menuElements().length > 0 },
  deselect_all: { key: "mod+shift+a", run: () => { S.element = null; S.sels = []; renderMain(); renderInspector(); }, when: hasElements },
  rename: { run: renameBox, when: () => !!curItem() },
  edit_original: { run: editOriginal, when: () => !!originalFile() },
  edit_psd: { run: editPsd, when: () => S.sel.view === "menu" && !!curMenu()?.psd },
  preferences: { key: "mod+,", run: preferencesBox },
  // -- Object
  align_left: alignCmd("left"), align_hcenter: alignCmd("hcenter"), align_right: alignCmd("right"),
  align_top: alignCmd("top"), align_vcenter: alignCmd("vcenter"), align_bottom: alignCmd("bottom"),
  distribute_h: { run: () => S.stageOps.distribute("h"), when: () => stageReady() && selElements().length > 2 },
  distribute_v: { run: () => S.stageOps.distribute("v"), when: () => stageReady() && selElements().length > 2 },
  bring_front: { key: "mod+shift+]", run: () => arrangeElement("front"), when: oneElement },
  bring_forward: { key: "mod+]", run: () => arrangeElement("forward"), when: oneElement },
  send_backward: { key: "mod+[", run: () => arrangeElement("backward"), when: oneElement },
  send_back: { key: "mod+shift+[", run: () => arrangeElement("back"), when: oneElement },
  convert_button: { run: convertElement, when: () => oneElement() && S.element?.kind === "text" },
  convert_object: { run: convertElement, when: () => oneElement() && S.element?.kind === "button" && curMenu().buttons.length > 1 && !!curMenu().buttons[S.element.i]?.label },
  convert: { run: convertElement, when: () => oneElement() && (S.element?.kind === "text" || S.element?.kind === "button") },
  drop_shadow: { run: dropShadowBox, when: () => hasElements() && selElements().some((k) => k.kind === "text" || k.kind === "button") },
  rotate_180: { run: () => turnElements(180), when: hasElements },
  rotate_cw: { run: () => turnElements(90), when: hasElements },
  rotate_ccw: { run: () => turnElements(-90), when: hasElements },
  flip_h: { run: () => flipElements("h"), when: hasElements },
  flip_v: { run: () => flipElements("v"), when: hasElements },
  // -- Menu
  new_menu: { run: () => addMenu(), when: hasProject },
  chapter_index: { run: chapterIndexBox, when: () => hasProject() && (P().titles || []).length > 0, why: () => "why_no_titles" },
  add_page: { run: addPage, when: inMenu },
  delete_page: { run: deletePage, when: () => inMenu() && pagesOf(curMenu()) > 1 },
  add_button: { run: addMenuButton, when: inMenu },
  add_text: { run: addMenuText, when: inMenu },
  add_rectangle: { run: addMenuShape, when: inMenu },
  add_picture: { run: pickMenuPicture, when: inMenu },
  set_link: { key: "mod+l", run: () => $("#inspector select[data-k=action]")?.focus(), when: () => S.sel.view === "menu" && S.element?.kind === "button" },
  default_button: { run: setDefaultButton, when: () => inMenu() && oneElement() && S.element?.kind === "button" && curMenu().default_button !== curMenu().buttons[S.element.i]?.id },
  colour_set: { run: colourSetBox, when: inMenu },
  save_template: { run: saveTemplateBox, when: inMenu },
  save_menu_file: { run: () => exportFile({ kind: "menu", project: S.project, menu: S.sel.id }), when: inMenu },
  tool_select: { key: "v", run: () => setTool("select"), when: inMenu },
  tool_text: { key: "t", run: () => setTool("text"), when: inMenu },
  tool_zoom: { key: "z", run: () => setTool("zoom"), when: inMenu },
  tool_rotate: { key: "r", run: () => setTool("rotate"), when: inMenu },
  set_first_play: { run: () => setFirstPlay(S.sel.view, S.sel.id), when: () => !!curItem() && P().disc.first_play !== `${S.sel.view}:${S.sel.id}` },
  // -- Timeline
  new_timeline: { run: () => newTitleFromMedia(), when: () => hasProject() && mediaOf("video").length > 0 },
  new_slideshow: { run: () => addSlideshow(), when: hasProject },
  new_playlist: { run: () => addPlaylist(), when: () => hasProject() && (P().titles || []).length > 0 },
  chapter_playlist: { run: chapterPlaylistBox, when: () => hasProject() && (P().titles || []).some((x) => chaptersOf(x).length > 1), why: () => ((P()?.titles || []).length ? "why_no_chaptered" : "why_no_titles") },
  add_audio_track: { run: addAudioTrackBox, when: () => inTitle() && !curTitle().clips && !curTitle().slideshow },
  add_subtitle_track: { run: addSubtitleTrackBox, when: () => inTitle() && mediaOf("subtitle").length > 0 },
  // (an image script comes with its pictures: choose them together)
  import_subtitles: { run: () => pickUpload(".srt,.vtt,.ass,.ssa,.txt,.png,.bmp,.tif,.tiff,.jpg,.jpeg,.webp,.gif,.tga", true, (paths) => {
    const path = paths.find((x) => /\.(srt|vtt|ass|ssa|txt)$/i.test(x));
    if (path) /\.txt$/i.test(path) ? textScriptBox(curTitle().id, path) : addSubtitleTrack(curTitle().id, path);
  }), when: inTitle },
  export_subtitles: { run: () => exportSubtitlesBox("srt"), when: () => inTitle() && (curTitle().subtitles || []).length > 0 },
  export_subtitles_script: { run: () => exportSubtitlesBox("script"), when: () => inTitle() && (curTitle().subtitles || []).length > 0 },
  add_chapter: { key: "*", run: () => $("#add-ch")?.click(), when: () => S.sel.view === "title" && !!$("#add-ch"), why: () => whyChapter() },
  chapters_interval: { run: chaptersAtIntervals, when: () => inTitle() && !curTitle().slideshow && titleLength(curTitle()) > 0, why: () => whyChapter("length") },
  chapters_scenes: { run: chaptersAtScenes, when: () => inTitle() && !curTitle().slideshow && titleLength(curTitle()) > 0, why: () => whyChapter("length") },
  chapters_list: { run: chaptersFromList, when: () => inTitle() && !!curTitle().source && !curTitle().clips && !curTitle().slideshow, why: () => whyChapter("one") },
  chapters_from_source: { run: chaptersFromSource, when: () => inTitle() && !curTitle().slideshow, why: () => whyChapter() },
  import_chapters: { run: importChaptersFile, when: () => inTitle() && !curTitle().slideshow, why: () => whyChapter() },
  export_chapters: { run: exportChaptersBox, when: () => inTitle() && !curTitle().slideshow, why: () => whyChapter() },
  clear_chapters: { run: clearChapters, when: () => inTitle() && chaptersOf(curTitle()).length > 1, why: () => whyChapter("some") },
  trim_start: { run: () => setTrim(curTitle(), "in", S.playhead[curTitle().id] || 0), when: () => inTitle() && (trimmable(curTitle()) || !!curTitle().clips) },
  trim_end: { run: () => setTrim(curTitle(), "out", S.playhead[curTitle().id] || 0), when: () => inTitle() && (trimmable(curTitle()) || !!curTitle().clips) },
  join_files: { run: joinFilesBox, when: () => hasProject() && joinChoice().length >= 2, why: () => (hasProject() ? "why_join" : "why_no_project") },
  set_poster: { run: setPosterFrame, when: () => inTitle() && !curTitle().slideshow, why: () => whyChapter() },
  save_frame: { run: saveFrame, when: () => inTitle() && !curTitle().slideshow && !!frameSource() },
  prev_chapter: { key: "pageup", run: () => jumpChapter(-1), when: () => S.sel.view === "title" && !!S.titleSeek, why: () => whyChapter() },
  next_chapter: { key: "pagedown", run: () => jumpChapter(1), when: () => S.sel.view === "title" && !!S.titleSeek, why: () => whyChapter() },
  play: { key: "space", run: () => $("#play")?.click(), when: () => S.sel.view === "title" && !!$("#play") },
  // one switch for every title's timeline, as the other View switches (#251, §338)
  chapter_names: { run: () => { const id = S.sel.view === "title" ? S.sel.id : S.lastTitle; S.chapterNamesAll = !chapterNamesOn(id); S.chapterNames = {}; renderTimeline(); },
    when: () => !!S.tl, on: () => chapterNamesOn(S.sel.view === "title" ? S.sel.id : S.lastTitle), why: () => whyChapter() },
  // -- View
  zoom_in: { key: "+", run: () => zoomMenu(1), when: inMenu },
  zoom_out: { key: "-", run: () => zoomMenu(-1), when: inMenu },
  zoom_fit: { key: "mod+0", run: () => { S.menuZoom = null; renderMain(); }, when: inMenu, on: () => !S.menuZoom },
  zoom_actual: { run: () => { S.menuZoom = 1; renderMain(); }, when: inMenu, on: () => S.menuZoom === 1 },
  safe_area: { run: toggle("showSafe"), when: () => inMenu() || (S.sel.view === "title" && !!$("#mon-safe")), on: () => !!S.showSafe },
  routing: { run: toggle("showRouting"), when: inMenu, on: () => !!S.showRouting },
  snap: { run: () => { S.snap = S.snap === false; renderMain(); }, when: inMenu, on: () => S.snap !== false },
  show_guides: { key: "mod+;", run: () => { S.showGuides = S.showGuides === false; renderMain(); }, when: inMenu, on: () => S.showGuides !== false },
  lock_guides: { key: "mod+alt+;", run: () => { S.lockGuides = !S.lockGuides; renderMain(); }, when: inMenu, on: () => !!S.lockGuides },
  clear_guides: { run: clearGuides, when: () => inMenu() && guideCount(curMenu()) > 0 },
  new_guide: { run: newGuideBox, when: inMenu },
  snap_guides: { key: "mod+shift+;", run: () => { S.snapGuides = S.snapGuides === false; renderMain(); }, when: inMenu, on: () => S.snapGuides !== false },
  view_normal: spCmd("normal"), view_selected: spCmd("highlight"), view_activated: spCmd("select"),
  exact_preview: { run: () => $("#exact")?.click(), when: () => inMenu() && !!$("#exact"), on: () => !!S.preview && !S.spView && S.previewFor === pageId(curMenu()) },
  // -- Window
  ws_author: { key: "alt+shift+1", run: WS("author"), when: hasProject },
  ws_flow: { key: "alt+shift+2", run: WS("flow"), when: hasProject },
  ws_sim: { key: "alt+shift+3", run: WS("sim"), when: hasProject },
  ws_build: { key: "alt+shift+4", run: WS("build"), when: hasProject },
  reset_workspace: { run: resetWorkspace },
  win_project: { run: () => showLeft("project"), when: hasProject },
  win_menus: { run: () => showLeft("menus"), when: hasProject },
  win_timelines: { run: () => showLeft("timelines"), when: hasProject },
  win_build: { run: () => showLeft("build"), when: hasProject },
  win_monitor: { run: () => { S.activeFrame = "center"; if (S.lastTitle && (P().titles || []).some((x) => x.id === S.lastTitle)) select("title", S.lastTitle); else select("disc"); }, when: hasProject },
  win_flowchart: { run: () => { S.activeFrame = "center"; select("flow"); }, when: hasProject },
  win_properties: { run: () => { S.activeFrame = "props"; markFrame(); }, when: hasProject },
  win_layers: { run: () => showRight("layers"), when: hasProject },
  win_library: { run: () => showRight("library"), when: hasProject },
  theme: { run: toggleTheme },
  language: { run: toggleLang },
  reload: { app: true, key: "mod+r" },
  full_screen: { app: true, key: "mod+ctrl+f" },
  minimize: { app: true, key: "mod+m" },
  zoom_window: { app: true },
  // -- Help
  help: { key: "f1", run: () => openHelp() },
  assistant: { run: () => { store.set("assistant", !assistOn()); renderTips(); }, on: assistOn },
  guide: { key: "shift+f1", run: () => guideBox() },
  shortcuts: { key: "?", run: shortcutsSheet },
  sponsor: { run: () => openLink(SPONSOR_URL) },
  check_updates: { run: checkUpdates },
  about: { run: aboutBox },
};
// The menu bar, in the order disc authoring people know: File, Edit, Object,
// Menu, Timeline, View, Window, Help. [label, items]: an item is a command,
// "-", or [label, items] for a submenu. Commands marked app: true are only in
// the Mac app's own menu bar (it does them itself).
const MENUBAR = [
  ["m_file", ["new_project", "quick_disc", "open_project", ["m_open_recent", "@recent"], "-", "save", "save_as", "revert_backup", "-", "save_project_template", "import_template", "-",
    ["m_import_as", ["import_files", "link_files", "import_menu", "import_timeline", "import_slideshow", "import_popup"]], "import_psd", "import_disc",
    "replace_asset", "locate_asset", "remove_unused", "interpret_footage", "-",
    ["m_transcode", ["transcode_title", "transcode_all", "-", "transcode_settings"]], ["m_render", ["render_slideshows"]], "-",
    "project_settings", "rom_folder", "-", "preview", "check",
    ["m_build", ["build", "-", "build_dvd_iso", "build_dvd_folder", "build_dvd_disc", "-", "build_bd_iso", "build_bd_folder", "build_bd_disc", "-", "build_web"]],
    "burn_image", ["m_print", ["print_jacket", "print_label"]], "-", "reveal", "close_window"]],
  ["m_edit", ["undo", "redo", "-", "cut", "copy", "paste", "delete", "duplicate", "-", "select_all", "deselect_all", "-",
    "rename", "edit_original", "edit_psd", "-", "preferences"]],
  ["m_object", [["m_align", ["align_left", "align_hcenter", "align_right", "-", "align_top", "align_vcenter", "align_bottom"]],
    ["m_distribute", ["distribute_h", "distribute_v"]], ["m_arrange", ["bring_front", "bring_forward", "send_backward", "send_back"]], "-",
    ["m_rotate", ["rotate_180", "rotate_cw", "rotate_ccw"]], "flip_h", "flip_v", "-",
    "convert_button", "convert_object", "-", "drop_shadow"]],
  ["m_menu", ["new_menu", "chapter_index", "add_page", "delete_page", "-", "add_button", "add_text", "add_rectangle", "add_picture", "-", "set_link", "default_button",
    "set_first_play", "-", "colour_set", "save_template", "save_menu_file", "-", ["m_tools", ["tool_select", "tool_rotate", "tool_text", "tool_zoom"]]]],
  ["m_timeline", ["new_timeline", "new_slideshow", "join_files", "new_playlist", "chapter_playlist", "-", "add_audio_track", "add_subtitle_track",
    "import_subtitles", ["m_export_subs", ["export_subtitles", "export_subtitles_script"]], "-", "add_chapter", "chapters_interval", "chapters_scenes", "chapters_list", "chapters_from_source", "import_chapters", "export_chapters", "clear_chapters", "set_poster", "-", "trim_start", "trim_end", "-",
    "save_frame", "-", "prev_chapter", "next_chapter", "play"]],
  ["m_view", ["zoom_in", "zoom_out", "zoom_fit", "zoom_actual", "-", "safe_area", "routing", "snap", "-",
    "show_guides", "lock_guides", "clear_guides", "new_guide", "snap_guides", "-", "chapter_names", "-",
    ["m_highlights", ["view_normal", "view_selected", "view_activated"]], "exact_preview"]],
  ["m_window", [["m_workspace", ["ws_author", "ws_flow", "ws_sim", "ws_build", "-", "reset_workspace"]], "-",
    "win_project", "win_menus", "win_timelines", "win_build", "win_monitor", "win_flowchart", "win_properties", "win_layers", "win_library", "-",
    "theme", "language", "-", "reload", "full_screen", "minimize", "zoom_window"]],
  ["m_help", ["help", "guide", "assistant", "shortcuts", "-", "check_updates", "sponsor", "about"]],
];
const MENU_ROLES = { m_file: "file", m_edit: "edit", m_window: "window", m_help: "help" };
// the menu items as the page shows them (and posts them to the Mac app)
function menuItems(ids) {
  const out = [];
  for (const id of ids) {
    if (id === "-") { if (out.length && out[out.length - 1] !== "-") out.push("-"); continue; }
    if (Array.isArray(id)) {
      const [label, sub] = id, items = sub === "@recent" ? recentItems() : menuItems(sub);
      out.push({ label: t(label), sub: items, disabled: !items.some((x) => x !== "-" && !x.disabled) });
      continue;
    }
    if (COMMANDS[id].app && !IN_APP) continue;
    const it = cmdItem(id);
    it.why = cmdWhy(it);
    out.push(it);
  }
  while (out[out.length - 1] === "-") out.pop();
  return out;
}
function recentItems() {
  // (each opens the project it names, also when the list comes anew while the menu is open; §462)
  const list = (S.recent || []).slice(0, 10).map((r, i) => ({ ...cmdItem(`recent_${i + 1}`), run: () => openRecent(r) }));
  return list.length ? list : [{ label: t("no_recent"), disabled: true, run: () => {} }];
}
// -- the Mac app's menu bar is made from the same list (posted when it changes)
window.oncemoreMenuSpec = () => MENUBAR.map(([label, ids]) => ({ title: t(label), role: MENU_ROLES[label] || "", items: specItems(menuItems(ids)) }));
const specItems = (items) => items.map((x) => (x === "-" ? "-" : { id: x.id || "", label: x.label, key: x.spec || "", disabled: !!x.disabled, checked: !!x.checked, ...(x.why ? { why: x.why } : {}), ...(x.sub ? { sub: specItems(x.sub) } : {}) }));
let lastSpec = "";
function postMenuSpec() {
  const h = window.webkit?.messageHandlers?.oncemoreMenu;
  if (!h) return;
  clearTimeout(S.specTimer);
  S.specTimer = setTimeout(() => {
    const spec = JSON.stringify(window.oncemoreMenuSpec());
    if (spec !== lastSpec) { lastSpec = spec; h.postMessage(spec); }
  }, 120);
}

// -- a long job running (a build, a transcode, a burn): the Mac app asks before
// it quits, closes or opens another project, and keeps the Mac awake; the
// browser asks before the page is left (DECISIONS §187)
function busyKind() {
  if (S.job && !S.job.done) return "build";
  if (S.transcoding && !S.transcoding.done) return S.transcoding.kind || "transcode";
  if (S.burnImage?.lanes?.some((L) => L.job && !L.job.done)) return "burn";
  if (queueBusy()) return "queue";
  return null;
}
// what runs, in a few words in the page's language, or null
window.oncemoreBusy = () => { const k = busyKind(); return k ? t("busy_" + k) : null; };
let lastBusy;
function syncBusy() {
  const text = window.oncemoreBusy();
  if (text === lastBusy) return;
  lastBusy = text;
  window.webkit?.messageHandlers?.oncemoreBusy?.postMessage(JSON.stringify({ busy: !!text, text: text || "", lang: LANG }));
}
setInterval(syncBusy, 1000);
window.addEventListener("beforeunload", (e) => {
  // what is not saved goes out now; a project too large to send past the
  // page's end, or one whose save failed, asks before the page goes
  const unsaved = !saveOnLeave() || (!!S.saveProblem && !!P());
  if (!(window.oncemoreBusy() && !IN_APP) && !unsaved) return;      // (a job: the app asks itself, in its own words)
  e.preventDefault();
  e.returnValue = "";
});
function askToNotify() {
  try { if (!IN_APP && window.Notification && Notification.permission === "default") Notification.requestPermission(); } catch (e) { /* not offered */ }
}
// a long job is over: told when the person is elsewhere (the Mac app: a
// notification and the Dock; the browser: a notification if allowed)
function jobEnded(kind, ok, detail) {
  syncBusy();
  const title = t(`ended_${kind}_${ok ? "ok" : "fail"}`);
  const body = ok ? (P()?.disc?.label || (S.dir || "").split("/").pop() || "") : String(detail || "").slice(0, 240);
  const app = window.webkit?.messageHandlers?.oncemoreNotify;
  if (app) { app.postMessage(JSON.stringify({ title, body })); return; }
  if (!document.hidden && document.hasFocus()) return;
  try { if (window.Notification && Notification.permission === "granted") new Notification(title, { body }); } catch (e) { /* not offered */ }
}

// ---------------------------------------------------------------- File
async function loadRecent() {
  try { S.recent = (await api("/api/recent")).recent; } catch (e) { S.recent = []; }
  postMenuSpec();
}
// after File > Open / New / Save as: another project folder, a fresh start
function projectSwitched(r) {
  clearTimeout(S.saveTimer); S.saveTimer = null;     // (nothing of the project left behind is saved into this one)
  applyState(r);
  S.saveState = "saved"; S.saveProblem = null;
  S.undo = []; S.redo = []; S.probes = {}; S.preview = null; S.encStatus = null; S.job = null; S.jobEvents = [];
  S.buildFormat = null;      // (Build starts on the project's authoring mode)
  S.element = null; S.sels = []; S.clip = null; S.clipItem = null; S.psdWatch = null; S.routing = {};
  // (previews and places that belong to the project left behind)
  S.clipJoins = {}; S.simMenus = {}; S.sim = null; S.pages = {}; S.playhead = {}; S.chapterNames = {};
  S.lastAuthor = S.lastTitle = S.lastMenu = S.lastPlaylist = null; S.titleSeek = null;
  const first = P()?.menus?.[0];
  S.sel = first ? { view: "menu", id: first.id } : { view: "disc" };
  if (first) S.lastMenu = first.id;
  renderAll(); refreshEncodeStatus(); loadRecent();
  window.webkit?.messageHandlers?.oncemoreProject?.postMessage(S.dir);
  const c = S.carry; S.carry = null;
  if (c && P() && c.rev === r.rev && c.project !== JSON.stringify(S.project)) {
    commit((p) => { for (const k of Object.keys(p)) delete p[k]; Object.assign(p, JSON.parse(c.project)); });
    sayNote(t("edits_carried"));
  }
}
async function openRecent(r) {
  if (!r) return;
  if (!(await leaveProjectOk())) return;
  try { projectSwitched(await api("/api/switch", { method: "POST", body: { path: r.path } })); } catch (e) { alert(errText(e)); }
}
// before another project is opened: this one saved, or the person says
// its unsaved changes may go
async function leaveProjectOk() {
  S.carry = null;
  if (!P() || await flushSave()) return true;
  // (its folder moved: the edits go with it to where it is opened; §459)
  if (S.saveProblem?.code === "project_gone") {
    if (!confirm(`${saveProblemText()}\n\n${t("project_gone_leave")}`)) return false;
    S.carry = { rev: S.rev, project: JSON.stringify(S.project) };
    return true;
  }
  return confirm(`${saveProblemText()}\n${t("save_failed_leave")}`);
}
async function saveNow() {
  await save();
}
// File > New project / Open project / Save as: a folder chooser (the page
// cannot use the system's; the Mac app's menu uses its own panels)
async function folderBox(mode, then) {
  const parent = (d) => d.replace(/[\\/][^\\/]*$/, "") || d;
  const start = S.dir ? parent(S.dir) : "";
  const named = mode !== "open" && mode !== "queue";
  // (the dialog is named as its command is: New project, Open project, Save as)
  openModal(`<h2>${t({ new: "cmd_new_project", open: "cmd_open_project" }[mode] || "cmd_" + mode).replace(/…$/, "")}</h2>
    ${named ? `<label class="field"><span>${t("name")}</span><input id="fb-name" value="${esc(mode === "save_as" ? `${S.dir.split(/[\\/]/).pop()} copy` : "My Disc")}"></label>` : ""}
    <label class="field"><span>${t(named ? "location" : "folder")}</span><div class="row"><input id="fb-path" class="mono"><button class="small shrink" id="fb-up" title="${esc(t("fb_up"))}">↑</button><button class="small shrink" id="fb-home">${t("fb_home")}</button></div></label>
    <div class="fb-list" id="fb-list" role="listbox" aria-label="${esc(t("folders"))}"></div>
    <div class="hint">${esc(t("fb_hint_" + mode))}</div>
    <div class="dlg-buttons"><span class="hint" id="fb-err"></span><span class="spacer"></span><button id="fb-ok" class="primary">${t(mode === "open" ? "open" : "ok")}</button></div>`);
  const list = $("#fb-list"), gone = () => !list.isConnected;      // (closed, or another dialog is there; §366)
  let cur = null, asked = 0;
  const show = async (path) => {
    const mine = ++asked;            // (only the folder asked for last is shown)
    const typed = $("#fb-path").value;
    // (cleared when a folder is asked for, not when it comes: an OK pressed in
    // between says why it did nothing, and the answer must not wipe that out)
    $("#fb-err").textContent = "";
    try {
      const r = await api("/api/dirs?" + new URLSearchParams(path ? { path } : {}));
      if (mine !== asked || gone()) return;
      // (a path being typed stays: the folders shown are the old ones until it is entered)
      const field = $("#fb-path");
      cur = r; if (field.value === typed && document.activeElement !== field) field.value = r.path;
      $("#fb-up").disabled = !r.parent; $("#fb-home").onclick = () => show(r.home);
      $("#fb-list").innerHTML = r.dirs.length ? r.dirs.map((d) => `<button class="fb-item ${d.project ? "is-project" : ""}" data-dir="${esc(d.name)}">${d.project ? "◉" : "▸"} ${esc(d.name)}</button>`).join("")
        : `<div class="hint">${esc(t("fb_empty"))}</div>`;
      $("#fb-list").querySelectorAll("[data-dir]").forEach((b) => {
        const full = r.path.replace(/[\\/]$/, "") + "/" + b.dataset.dir;
        b.onclick = () => show(full);
        b.ondblclick = () => { if (mode === "open" || mode === "queue") go(full); };
      });
    } catch (e) { if (mine === asked && !gone()) $("#fb-err").textContent = errText(e); }
  };
  // (said in the dialog, or by itself when it was closed meanwhile)
  const fail = (e) => { if (gone()) alert(errText(e)); else $("#fb-err").textContent = errText(e); };
  $("#fb-path").onchange = () => show($("#fb-path").value.trim());
  $("#fb-up").onclick = () => cur?.parent && show(cur.parent);
  const go = async (path) => {
    if (mode === "queue") {       // (a build of that project, put in the queue: §237)
      try { await queueAdd(path); if (!gone()) closeModal(); } catch (e) { fail(e); }
      return;
    }
    // (Save as writes the project as the page has it into the copy)
    if (mode === "save_as") { if (P()) await flushSave(); } else if (!(await leaveProjectOk())) return;
    try {
      const r = mode === "save_as" ? await api("/api/save_as", { method: "POST", body: { path, project: S.project } })
        : await api("/api/switch", { method: "POST", body: { path, create: mode === "new" } });
      closeModal(); projectSwitched(r);
      if (then) then();         // (File > Quick disc goes on in the new folder)
    } catch (e) { fail(e); }
  };
  $("#fb-ok").onclick = () => {
    const base = ($("#fb-path").value.trim() || cur?.path || "").replace(/[\\/]$/, "");
    const name = named ? $("#fb-name").value.trim().replace(/[\\/]/g, "_") : "";
    if (named && !name) { $("#fb-err").textContent = t("name_empty"); $("#fb-name").focus(); return; }      // (§331)
    go(named ? `${base}/${name}` : base);
  };
  await show(start);
}
// File > Burn disc image: an image made before, burned again and again
// (one copy after another) without building it again. The image is chosen
// as File > Open chooses a folder; output/ first.
async function burnImageBox() {
  const out = `${S.dir}/output`;
  openModal(`<h2>${t("cmd_burn_image").replace(/…$/, "")}</h2>
    <label class="field"><span>${t("folder")}</span><div class="row"><input id="fb-path" class="mono"><button class="small shrink" id="fb-up" title="${esc(t("fb_up"))}">↑</button><button class="small shrink" id="fb-home">${t("fb_home")}</button></div></label>
    <div class="fb-list" id="fb-list" role="listbox" aria-label="${esc(t("folders"))}"></div>
    <div class="hint" id="bi-info"></div>
    <div class="hint">${esc(t("fb_hint_burn"))}</div>
    <div class="dlg-buttons"><span class="hint" id="fb-err"></span><span class="spacer"></span><button id="fb-ok" class="primary" disabled>${t("ok")}</button></div>`);
  let cur = null, asked = 0, chosen = null;
  // (an answer that comes after the dialog was closed, or replaced, writes
  // into nothing: the dialog it was asked for is gone; §366)
  const list = $("#fb-list"), gone = () => !list.isConnected;
  const choose = async (path) => {
    chosen = null; $("#fb-ok").disabled = true;
    try {
      const info = await api("/api/disc_image?" + new URLSearchParams({ path }));
      if (gone()) return;
      chosen = info; $("#fb-ok").disabled = false;
      $("#bi-info").textContent = `${t({ dvd: "bi_dvd", bluray: "bi_bluray" }[info.kind] || "bi_other")} · ${fmtBytes(info.bytes)}`;
    } catch (e) { if (!gone()) $("#fb-err").textContent = errText(e); }
  };
  const show = async (path, fallback) => {
    const mine = ++asked, typed = $("#fb-path").value;    // (a path typed meanwhile stays; §459)
    try {
      const r = await api("/api/dirs?" + new URLSearchParams({ path, files: "iso" }));
      if (mine !== asked || gone()) return;
      cur = r; if ($("#fb-path").value === typed) $("#fb-path").value = r.path; $("#fb-err").textContent = "";
      $("#fb-up").disabled = !r.parent; $("#fb-home").onclick = () => show(r.home);
      const base = r.path.replace(/[\\/]$/, "") + "/";
      $("#fb-list").innerHTML = r.dirs.length || r.files.length
        ? r.dirs.map((d) => `<button class="fb-item" data-dir="${esc(d.name)}">▸ ${esc(d.name)}</button>`).join("")
          + r.files.map((f) => `<button class="fb-item" role="option" aria-selected="false" data-iso="${esc(f.name)}">◎ ${esc(f.name)} <span class="muted">${fmtBytes(f.bytes)}</span></button>`).join("")
        : `<div class="hint">${esc(t("fb_empty_iso"))}</div>`;
      $("#fb-list").querySelectorAll("[data-dir]").forEach((b) => (b.onclick = () => show(base + b.dataset.dir)));
      $("#fb-list").querySelectorAll("[data-iso]").forEach((b) => {
        b.onclick = () => {
          $("#fb-list").querySelectorAll("[data-iso]").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
          choose(base + b.dataset.iso);
        };
        b.ondblclick = async () => { await choose(base + b.dataset.iso); if (chosen) burnImageRun(chosen); };
      });
    } catch (e) {
      if (mine !== asked || gone()) return;
      if (fallback) return show(fallback);
      $("#fb-err").textContent = errText(e);
    }
  };
  $("#fb-path").onchange = () => {
    const v = $("#fb-path").value.trim();
    if (/\.iso$/i.test(v)) choose(v); else show(v);
  };
  $("#fb-up").onclick = () => cur?.parent && show(cur.parent);
  $("#fb-ok").onclick = () => chosen && burnImageRun(chosen);
  await show(out, S.dir);
}
// The drive field (the Build panel's and the burn dialog's): the writers the
// system reports (GET /api/drives; asked once, and again with ↻), the first
// one when none is chosen, and beside it the device field as it was before:
// the list fills it, or a device is typed there ("Other"; DECISIONS §199).
// S.recorder holds the device either way.
function driveFieldHtml(id, busy) {
  const list = S.drives || [], cur = S.recorder || "";
  const other = S.driveOther || (!!cur && !list.some((d) => d.device === cur));
  const off = busy ? "disabled" : "";
  // (the device's own name is typed only for Other…, or with no drive in
  // the list to choose: hidden otherwise; §324)
  const typed = other || !list.length;
  return `<span class="row drive-field">
    <select id="${id}-pick" ${off} aria-label="${esc(t("recorder"))}">
      <option value="" ${!cur && !other ? "selected" : ""}>${esc(t(S.drives == null ? "drive_looking" : list.length ? "drive_first" : "drive_none"))}</option>
      ${list.map((d) => `<option value="${esc(d.device)}" ${d.device === cur && !other ? "selected" : ""} title="${esc(d.device)}">${esc(d.name)}</option>`).join("")}
      <option value="__other__" ${other ? "selected" : ""}>${esc(t("drive_other"))}</option></select>
    <button class="small shrink" id="${id}-scan" ${off} title="${esc(t("drive_rescan"))}" aria-label="${esc(t("drive_rescan"))}">↻</button></span>
    <input id="${id}" class="mono" value="${esc(cur)}" placeholder="${S.platform === "darwin" ? "" : "/dev/sr0"}" aria-label="${esc(t("drive_device"))}" title="${esc(t("drive_device"))}" ${off} ${typed ? "" : "hidden"}>`;
}
function bindDriveField(id, rerender) {
  const pick = $(`#${id}-pick`), inp = $(`#${id}`);
  if (!pick || !inp) return;
  pick.onchange = () => {
    S.driveOther = pick.value === "__other__";
    if (!S.driveOther) S.recorder = inp.value = pick.value;
    inp.hidden = !S.driveOther && !!(S.drives || []).length;
    if (S.driveOther) inp.focus();
  };
  // (the list fills the device field, or a device is typed there)
  // (kept as it is typed: the list of drives can come in and redraw the field meanwhile)
  inp.oninput = inp.onchange = () => {
    S.recorder = inp.value.trim();
    S.driveOther = !!S.recorder && !(S.drives || []).some((d) => d.device === S.recorder);
    pick.value = S.driveOther ? "__other__" : S.recorder;
  };
  // (the list coming in redraws the field: one being typed in keeps its
  // focus and caret, so what is typed next is not lost; §367)
  const redraw = () => {
    const a = document.activeElement, at = a && a.id === id ? [a.selectionStart, a.selectionEnd] : null;
    rerender();
    const n = at && $(`#${id}`);
    if (n && n !== a && !n.hidden) { n.focus({ preventScroll: true }); n.setSelectionRange(...at); }
  };
  const ask = () => api("/api/drives").then((r) => { S.drives = r.drives || []; }).catch(() => { S.drives = []; }).then(redraw);
  $(`#${id}-scan`).onclick = () => { S.drives = null; rerender(); ask(); };
  if (!S.drivesAsked) { S.drivesAsked = true; ask(); }
}
// File > Import > Link a recording: a large file kept where it is (a link to
// it in media/), chosen as a disc image is; the project then needs it there
// (DECISIONS §200)
async function linkFilesBox(start) {
  openModal(`<h2>${t("cmd_link_files").replace(/…$/, "")}</h2>
    <label class="field"><span>${t("folder")}</span><div class="row"><input id="fb-path" class="mono"><button class="small shrink" id="fb-up" title="${esc(t("fb_up"))}">↑</button><button class="small shrink" id="fb-home">${t("fb_home")}</button></div></label>
    <div class="fb-list" id="fb-list" role="listbox" aria-label="${esc(t("folders"))}"></div>
    <div class="hint warn" id="lk-warn">${esc(t("link_warn"))}</div>
    <div class="dlg-buttons"><span class="hint" id="fb-err"></span><span class="spacer"></span><button id="fb-ok" class="primary" disabled>${t("link_ok")}</button></div>`);
  const list = $("#fb-list"), gone = () => !list.isConnected;      // (as folderBox)
  let cur = null, asked = 0, chosen = null;
  const link = async (path) => {
    try {
      const r = await api("/api/link_media", { method: "POST", body: { path } });
      S.media = r.media; S.selectedMedia = r.path; if (!gone()) closeModal(); renderSidebar(); renderInspector();
    } catch (e) { if (gone()) alert(errText(e)); else $("#fb-err").textContent = errText(e); }
  };
  const show = async (path, fallback) => {
    const mine = ++asked, typed = $("#fb-path").value;    // (a path typed meanwhile stays; §459)
    try {
      const r = await api("/api/dirs?" + new URLSearchParams(path ? { path, files: "media" } : { files: "media" }));
      if (mine !== asked || gone()) return;
      cur = r; chosen = null; $("#fb-ok").disabled = true; if ($("#fb-path").value === typed) $("#fb-path").value = r.path; $("#fb-err").textContent = "";
      $("#fb-up").disabled = !r.parent; $("#fb-home").onclick = () => show(r.home);
      const base = r.path.replace(/[\\/]$/, "") + "/";
      $("#fb-list").innerHTML = r.dirs.length || r.files.length
        ? r.dirs.map((d) => `<button class="fb-item" data-dir="${esc(d.name)}">▸ ${esc(d.name)}</button>`).join("")
          + r.files.map((f) => `<button class="fb-item" role="option" aria-selected="false" data-file="${esc(f.name)}">◎ ${esc(f.name)} <span class="muted">${fmtBytes(f.bytes)}</span></button>`).join("")
        : `<div class="hint">${esc(t("fb_empty"))}</div>`;
      $("#fb-list").querySelectorAll("[data-dir]").forEach((b) => (b.onclick = () => show(base + b.dataset.dir)));
      $("#fb-list").querySelectorAll("[data-file]").forEach((b) => {
        b.onclick = () => {
          $("#fb-list").querySelectorAll("[data-file]").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
          chosen = base + b.dataset.file; $("#fb-ok").disabled = false;
        };
        b.ondblclick = () => link(base + b.dataset.file);
      });
    } catch (e) {
      if (mine !== asked || gone()) return;
      if (fallback) return show(fallback);
      $("#fb-err").textContent = errText(e);
    }
  };
  $("#fb-path").onchange = () => show($("#fb-path").value.trim());
  $("#fb-up").onclick = () => cur?.parent && show(cur.parent);
  $("#fb-ok").onclick = () => chosen && link(chosen);
  await show(start || "", S.dir);
}
// the image chosen: the writer, then Burn; after each disc, Burn another copy.
// Each writer burning is a lane with its own job, progress, result and
// Cancel: one, or several when other listed writers are ticked (§232). A
// test write (§231), the copies after the first started by themselves once
// a blank disc is in, and a time to start at (§233) are asked here too.
// (run: a burn picked up again, what it was started with: the copies wanted
// when the next starts by itself, a test write; §279)
function burnLane(device, copies = 0, job = null, run = {}) {
  const L = { device: device || null, copies, job, events: [], next: 0 };
  if (run.test) L.test = true;
  if (run.target != null) Object.assign(L, { auto: true, target: run.target });
  return L;
}
const burnRunning = () => !!S.burnImage?.lanes?.some((L) => L.job && !L.job.done);
function burnImageRun(info, copies = 0, job = null, more = [], run = {}) {
  // (a burn running is shown again, never left behind for another image:
  // its progress, Cancel and end are this dialog's; §260)
  if (!job && burnRunning()) { S.burnImage.show(); return; }
  const B = S.burnImage = { info, lanes: [burnLane(job?.device, copies, job, run), ...more.map((j) => burnLane(j.device, j.copies || 0, j, j))] };
  const kind = t({ dvd: "bi_dvd", bluray: "bi_bluray" }[info.kind] || "bi_other");
  // the hint for what went wrong, in the page's language (burn.py's PROBLEMS)
  const hint = (e) => (e.problem && I18N.en["bp_" + e.problem] ? t("bp_" + e.problem) : e.hint);
  const laneBusy = (L) => L.job && !L.job.done;
  // the writer the drive field names (the first listed when none), and the other listed ones
  const mainDevice = () => S.recorder || (S.drives || [])[0]?.device || "";
  const others = () => (S.drives || []).filter((d) => d.device !== mainDevice());
  const driveName = (dev) => (S.drives || []).find((d) => d.device === dev)?.name || dev || t("drive_first");
  // what a lane says: waiting, burning (with its progress), done, or its error
  const laneHtml = (L, solo) => {
    const busy = laneBusy(L);
    const error = L.events.find((e) => e.event === "error");
    const result = L.events.find((e) => e.event === "result");
    const step = L.events.filter((e) => e.event === "step").at(-1);
    // (the burner's own progress when its output says it, else none: §188)
    const last = L.events.filter((e) => e.event === "progress" && e.step === "burn").at(-1);
    const pct = step?.step === "burn" && last ? Math.round(last.fraction * 100) : null;
    const id = (x) => (solo ? `id="${x}"` : "");
    const doing = step?.step === "wait" ? t("step_wait", { i: step.item }) : step?.step === "wait_disc" ? t("step_wait_disc")
      : t(L.test ? "bi_testing" : "bi_burning");
    return `${busy && L.lost ? `<p class="hint warn" ${id("bi-lost")}>${esc(t("job_lost"))}</p>` : ""}${busy ? `<p ${id("bi-state")} class="bi-lane-state">${esc(doing)}${pct !== null ? ` ${pct}%` : ""}</p><div class="progress"><div style="width:${pct ?? 100}%"></div></div>${pct !== null && burnDetailText(last) ? `<p class="hint burn-detail" ${id("bi-detail")}>${esc(burnDetailText(last))}</p>` : ""}<p class="hint" ${id("job-times")}>${esc(jobTimes(L.job))}</p>` : ""}
      ${L.copies && !busy ? `<p ${id("bi-state")} class="bi-lane-state">✓ ${esc(t(L.copies === 1 ? "bi_done_1" : "bi_done_n", { n: L.copies }))}</p>` : ""}
      ${result && !busy && result.verified ? `<p ${id("bi-verified")} class="bi-verified">✓ ${esc(t("bi_verified"))}</p>` : ""}
      ${result && !busy && result.test ? `<p ${id("bi-tested")} class="bi-tested">✓ ${esc(t("bi_test_done"))}</p>` : ""}
      ${error && !busy ? `<div class="result-err" ${id("bi-error")}><h3>✕ ${t(error.cancelled ? "build_cancelled" : "bi_failed")}</h3><p>${esc(jobError(error))}</p>${hint(error) ? `<p class="hint" ${id("bi-hint")}>${esc(hint(error))}</p>` : ""}${error.log ? `<p class="hint mono">${esc(error.log)}</p>` : ""}${error.output ? `<pre class="log">${esc(error.output)}</pre>` : ""}</div>` : ""}`;
  };
  const render = () => {
    if (S.burnImage !== B || $("#modal").hidden) return;
    const busy = B.lanes.some(laneBusy);
    const solo = B.lanes.length === 1;
    const anyError = B.lanes.some((L) => L.events.some((e) => e.event === "error"));
    const anyCopies = B.lanes.some((L) => L.copies);
    const logs = B.lanes.flatMap((L) => L.events.filter((e) => e.event === "log").map((e) => `${e.level === "warn" ? "⚠ " : ""}${e.message}`));
    const off = busy ? "disabled" : "";
    const also = S.burnAlso || [];
    $("#modal-body").innerHTML = `<h2>${t("cmd_burn_image").replace(/…$/, "")}</h2>
      <div class="field"><span>${t("file")}</span><span class="mono" id="bi-path">${esc(info.path)}</span></div>
      <div class="field"><span></span><span id="bi-kind">${esc(kind)}${info.bytes != null ? ` · ${fmtBytes(info.bytes)}` : ""}</span></div>
      <div class="field"><span>${t("recorder")}</span>${driveFieldHtml("bi-device", busy)}</div>
      ${others().length ? `<div class="field"><span>${t("bi_also")}</span><span id="bi-also">${others().map((d) => `<label class="row"><input type="checkbox" class="bi-also" value="${esc(d.device)}" ${also.includes(d.device) ? "checked" : ""} ${off}> ${esc(d.name)}</label>`).join("")}</span></div>` : ""}
      <label class="field"><span>${t("burn_speed")}</span>${selectHtml("speed", burnSpeedOptions(), String(S.burnSpeed ?? P()?.disc?.burn_speed ?? "__none__"), `id="bi-speed" ${off}`)}</label>
      <div class="hint">${esc(t("bi_hint"))} ${esc(t("burn_speed_hint"))}</div>
      <label class="field"><span></span><span><input type="checkbox" id="bi-test" ${S.burnTest ? "checked" : ""} ${off}> ${esc(t("bi_test"))}</span></label>
      ${S.burnTest ? `<div class="hint" id="bi-test-hint">${esc(t("bi_test_hint"))}</div>` : ""}
      <label class="field"><span></span><span><input type="checkbox" id="bi-auto" ${S.burnAuto ? "checked" : ""} ${S.burnTest ? "disabled" : off}> ${esc(t("bi_auto"))}</span></label>
      ${S.burnAuto && !S.burnTest ? `<label class="field"><span>${t("bi_copies")}</span><input type="number" id="bi-copies" min="1" step="1" style="width:90px" value="${S.burnCopies || 2}" title="${esc(t("copies_hint"))}" ${off}></label>` : ""}
      <label class="field"><span>${t("start_at")}</span><input type="time" id="bi-at" value="${esc(S.burnAt || "")}" ${off}></label>
      <div class="hint">${esc(t("start_at_hint"))}</div>
      ${solo ? laneHtml(B.lanes[0], true)
        : `<div class="bi-lanes" id="bi-lanes">${B.lanes.map((L, i) => `<div class="bi-lane card" data-lane="${i}"><div class="row"><b>${esc(driveName(L.device))}</b><span class="spacer"></span>${laneBusy(L) ? `<button class="small bi-cancel" data-lane="${i}" ${L.job.cancelling ? "disabled" : ""}>${t(L.job.cancelling ? "cancelling" : "cancel_job")}</button>` : ""}</div>${laneHtml(L, false)}</div>`).join("")}</div>`}
      ${logs.length ? `<div class="log">${esc(logs.join("\n"))}</div>` : ""}
      ${busy ? `<p class="hint" id="bi-no-pause">${esc(t("burn_no_pause"))}</p>` : ""}
      <div class="dlg-buttons"><button id="bi-choose" ${off}>${t("bi_choose")}</button><span class="spacer"></span>
        ${busy && solo ? `<button id="cancel-job" ${B.lanes[0].job.cancelling ? "disabled" : ""}>${t(B.lanes[0].job.cancelling ? "cancelling" : "cancel_job")}</button>` : ""}
        <button id="bi-go" class="primary" ${off}>${t(anyError ? "bi_again" : anyCopies ? "bi_another" : "bi_go")}</button></div>`;
    bindDriveField("bi-device", render);
    $("#bi-speed").onchange = (e) => (S.burnSpeed = e.target.value);
    $("#bi-choose").onclick = () => burnImageBox();
    $("#modal-body").querySelectorAll(".bi-also").forEach((c) => (c.onchange = () => {
      S.burnAlso = [...$("#modal-body").querySelectorAll(".bi-also:checked")].map((x) => x.value);
    }));
    $("#bi-test").onchange = (e) => { S.burnTest = e.target.checked; render(); };
    $("#bi-auto").onchange = (e) => { S.burnAuto = e.target.checked; render(); };
    if ($("#bi-copies")) $("#bi-copies").onchange = (e) => (S.burnCopies = Math.max(1, Math.round(Number(e.target.value)) || 2));
    $("#bi-at").onchange = (e) => (S.burnAt = e.target.value);
    const cancel = async (L) => { if (await cancelJob(true, L.job.id)) { L.job.cancelling = true; render(); } };
    if ($("#cancel-job")) $("#cancel-job").onclick = () => cancel(B.lanes[0]);
    $("#modal-body").querySelectorAll(".bi-cancel").forEach((b) => (b.onclick = () => cancel(B.lanes[Number(b.dataset.lane)])));
    // (another copy, or a try again after a failure: with a new blank disc)
    $("#bi-go").onclick = () => { if (!(anyCopies || anyError) || confirm(t("bi_insert"))) startAll(); };
  };
  const poll = async (L) => {
    if (S.burnImage !== B || !L.job) return;
    try {
      const r = await api(`/api/jobs/${L.job.id}?since=${L.next}`);
      L.events.push(...r.events); L.next = r.next; L.job.done = r.done; L.job.ok = r.ok;
      Object.assign(L.job, { elapsed: r.elapsed, remaining: r.remaining, cancelling: r.cancelling });
      L.misses = 0; if (L.lost) { L.lost = false; render(); }
    } catch (e) {
      // (as a build's and a transcode's: the job gone ends it; once is asked
      // again (§259); a server not answering this many times in a row is said,
      // and asked again more slowly: the burn may still be running (§334)
      if (e.status !== 404) {
        if ((L.misses = (L.misses || 0) + 1) > JOB_MISSES && !L.lost) { L.lost = true; render(); }
        setTimeout(() => poll(L), L.lost ? JOB_LOST_POLL : 1000); return;
      }
      L.events.push({ event: "error", message: e.message }); L.job.done = true; L.job.ok = false;
    }
    const result = L.events.find((x) => x.event === "result");
    // (a test write is no copy)
    if (L.job.done && L.job.ok && !result?.test) L.copies += 1;
    if (L.job.done) jobEnded("burn", L.job.ok, L.events.find((x) => x.event === "error")?.message);
    // the next copy by itself: it waits for a blank disc in this writer (§233)
    if (L.job.done && L.job.ok && L.auto && !result?.test && L.copies < L.target) startLane(L, { wait_blank: true });
    render();
    if (!L.job.done) setTimeout(() => poll(L), 700);
  };
  const startLane = async (L, extra = {}) => {
    try {
      const sp = S.burnSpeed ?? $("#bi-speed")?.value;
      const r = await api("/api/burn_image", { method: "POST", body: { path: info.path, device: L.device || undefined, speed: sp && sp !== "__none__" ? sp : undefined, test: L.test || undefined, copies: L.copies || undefined, target: L.auto ? L.target : undefined, ...extra } });
      L.job = { id: r.job, done: false }; L.events = []; L.next = 0; L.misses = 0;
      render(); poll(L);
    } catch (e) {
      L.job = null; L.events = [{ event: "error", message: e.message, hint: e.data?.hint, problem: e.data?.problem }]; render();
    }
  };
  const startAll = async () => {
    // (a second click before the server has answered starts nothing: its
    // refusal would take the lane from the burn that runs; §263)
    if (B.starting) return;
    B.starting = true;
    if ($("#bi-go")) $("#bi-go").disabled = true;
    askToNotify();
    const dev = $("#bi-device")?.value.trim(); if (dev !== undefined) S.recorder = dev;
    const sp = $("#bi-speed")?.value; if (sp !== undefined) S.burnSpeed = sp;
    // (the writers: the drive field's, and the other listed ones ticked; a
    // writer kept from before keeps its count of copies)
    const also = (S.burnAlso || []).filter((d) => others().some((o) => o.device === d));
    const devices = also.length ? [mainDevice(), ...also] : [S.recorder || null];
    B.lanes = devices.map((d) => B.lanes.find((L) => (L.device || null) === (d || null)) || burnLane(d));
    const at = S.burnAt || undefined;
    S.burnAt = "";              // (the time is for this start, not the copies after it)
    const started = B.lanes.map((L) => {
      Object.assign(L, { test: !!S.burnTest, auto: !!S.burnAuto && !S.burnTest, target: (L.copies || 0) + (S.burnCopies || 2) });
      return startLane(L, at ? { at } : {});
    });
    await Promise.all(started);
    B.starting = false;
    render();
  };
  B.show = () => { openModal(""); render(); };
  B.show();
  for (const L of B.lanes) if (L.job) poll(L);
}
function importAsMenu(path, popupFor) {
  const name = path.split("/").pop().replace(/\.[^.]+$/, "");
  const id = uniqueId(name.replace(/[^A-Za-z0-9_-]+/g, "_").toLowerCase().slice(0, 30) || "menu", allMenuIds());
  const done = () => { if (popupFor && allMenuIds().includes(id)) commit((p) => { p.titles.find((x) => x.id === popupFor).remote_menu = id; }); };
  if (/\.(psd|psb)$/i.test(path)) importPsd(path, id).then(done);
  else { mediaAction("newmenu", path); const mid = S.sel.id; if (popupFor) commit((p) => { p.titles.find((x) => x.id === popupFor).remote_menu = mid; }); }
}
// the title a pop-up menu is for: the one open, else the last one opened, else the first
const popupTitle = () => (inTitle() ? S.sel.id : (P().titles || []).some((x) => x.id === S.lastTitle) ? S.lastTitle : P().titles[0].id);
function newSlideshow(images) {
  const id = uniqueId("slides", (P().titles || []).map((x) => x.id));
  commit((p) => { (p.titles = p.titles || []).push({ id, name: t("slideshow"), slideshow: { slides: images.map((image) => ({ image })) } }); });
  select("title", id);
}
const missingAssets = () => { const have = new Set(S.media.map((m) => m.path)); return [...assetRefs().keys()].filter((x) => !have.has(x)); };
// Interpret footage / Transcode settings: the title's own settings in a dialog
function titleFieldsBox(which) {
  const ti = curTitle(), own = ti.audio || {}, audio = effAudio(ti), dA = P().disc.audio || {}, copy = ti.transcode === false;
  const scan = copy ? "" : `<label class="field"><span>${t("scan")}</span>${selectHtml("scan", scanOptions(ti), ti.scan || "__none__")}<div class="hint">${esc(t("scan_hint"))}</div></label>`;
  const body = which === "interpret_footage"
    ? `<label class="field"><span>${t("aspect")}</span>${selectHtml("aspect", [["__none__", `${t("auto")} (${P().disc.aspect})`], ["16:9", "16:9"], ["4:3", "4:3"]], ti.aspect || "__none__")}</label>${scan}`
    : `${ti.clips ? "" : `<label class="field"><span></span><label><input type="checkbox" id="tf-copy" ${copy ? "checked" : ""}> ${t("no_transcode")}</label><div class="hint">${esc(t("no_transcode_hint"))}</div></label>`}
      <label class="field" ${isBD() ? "hidden" : ""}><span>${t("video_bitrate")}</span>${selectHtml("video_bitrate", [["__none__", t("auto_shared")], ...["1M", "2M", "3M", "4M", "5M", "6M", "7M", "8M"].map((b) => [b, b.replace("M", " Mbit/s")])], ti.video_bitrate || "__none__", copy ? "disabled" : "")}</label>
      <label class="field"><span>${t("web_quality_title")}</span><input type="number" id="tf-webq" min="1" max="51" step="1" style="width:90px" value="${ti.web_quality ?? ""}" placeholder="${P().disc.web?.quality ?? 21}"><div class="hint">${esc(t("web_quality_title_hint"))}</div></label>
      <label class="field"><span>${t("codec")}</span>${selectHtml("audio.codec", [...(dA.codec ? [["__none__", t("disc_audio_codec_own", { c: dA.codec === "lpcm" ? "LPCM" : "AC-3" })]] : []), ["ac3", "AC-3"], ["lpcm", "LPCM"], ["dts", t("dts_copy")]], own.codec || (dA.codec ? "__none__" : "ac3"))}${audio.codec === "dts" ? `<div class="hint">${esc(t("dts_hint"))}</div>` : ""}</label>
      <label class="field"><span>${t("bitrate")}</span>${selectHtml("audio.bitrate", [["128k", "128k"], ["192k", "192k"], ["224k", "224k"], ["256k", "256k"], ["384k", "384k"], ["448k", "448k"]], audio.bitrate || (audio.channels === 6 ? "448k" : "192k"), audio.codec === "lpcm" || audio.codec === "dts" ? "disabled" : "")}</label>
      <label class="field"><span>${t("channels")}</span>${selectHtml("audio.channels", [["2", t("stereo")], ["6", t("surround")]], String(audio.channels || (audio.codec === "dts" ? 6 : 2)), audio.codec === "lpcm" ? "disabled" : "")}</label>`;
  openModal(`<h2>${t("cmd_" + which)}</h2><div class="hint">${esc(ti.name || ti.id)}</div>${body}
    <div class="dlg-buttons"><span class="spacer"></span><button id="tf-ok" class="primary">OK</button></div>`);
  const root = $("#modal-body"), id = ti.id, find = (p) => p.titles.find((x) => x.id === id);
  bindFields(root, find, {
    numeric: ["audio.channels"],
    onAfter: (p, key, val) => {
      const a = find(p).audio;
      if (a && (key === "audio.codec" && val === "lpcm" || key === "audio.channels" && val === (a.codec === "dts" ? 6 : 2))) delete a.channels;
      if (a && key === "audio.codec" && (val === "lpcm" || val === "dts")) delete a.passthrough;
      if (a && key === "audio.codec" && val === "dts") delete a.bitrate;
      if (a && key === "audio.codec" && val !== "lpcm") { delete a.lpcm_bits; delete a.dither; }
      if (a && !Object.keys(a).length) delete find(p).audio;
    },
  });
  // the web version's quality of this title, empty: the disc's (#252, §338)
  const wq = $("#tf-webq");
  if (wq) wq.onchange = () => commit((p) => {
    const v = Number(wq.value.normalize("NFKC")), x = find(p);
    if (wq.value.trim() === "" || !Number.isFinite(v)) delete x.web_quality; else x.web_quality = Math.min(51, Math.max(1, Math.round(v)));
  });
  const cp = $("#tf-copy");
  if (cp) cp.onchange = () => { commit((p) => { const x = find(p); if (cp.checked) { x.transcode = false; delete x.scan; delete x.video_bitrate; } else delete x.transcode; }); titleFieldsBox(which); };
  root.querySelector("[data-k='audio.codec']")?.addEventListener("change", () => setTimeout(() => titleFieldsBox(which), 0));
  $("#tf-ok").onclick = closeModal;
}
// File > Render > Slideshows: make every slideshow's video now
async function renderSlideshows() {
  const list = (P().titles || []).filter((x) => x.slideshow);
  // (made from the project saved, as a build is: a save that fails stops it; §279)
  if (!(await savedOrSay())) return;
  // a job, as Transcode is: its progress and Cancel in the status bar, the
  // app free to use meanwhile (§281)
  askToNotify();
  let r;
  try { r = await api("/api/slideshows", { method: "POST", body: {} }); }
  catch (e) { alert(errText(e)); return; }
  const end = await followTranscode(r.job, "slideshows");
  if (!end.ok) return;
  const note = S.pasteNote = t("rendered_n", { n: list.length });
  renderStatus();
  setTimeout(() => { if (S.pasteNote === note) { S.pasteNote = null; renderStatus(); } }, 10000);
}
// File > DVD-ROM content: folders and files put next to VIDEO_TS
async function romFilesBox() {
  const late = dialogLate();
  let dirs = [];
  try { dirs = (await api("/api/dirs?" + new URLSearchParams({ path: S.dir }))).dirs.map((d) => d.name).filter((n) => !["media", "output", "exports"].includes(n)); } catch (e) { dirs = []; }
  if (late()) return;
  const cur = P().disc.rom_files || [];
  openModal(`<h2>${t("cmd_rom_folder")}</h2><div class="hint">${esc(t("rom_hint"))}</div>
    ${dirs.length ? `<div class="fb-list">${dirs.map((d) => `<label class="fb-item"><input type="checkbox" data-rom="${esc(d + "/")}" ${cur.includes(d + "/") || cur.includes(d) ? "checked" : ""}> ${esc(d)}/</label>`).join("")}</div>` : ""}
    <label class="field"><span>${t("rom_files")}</span><textarea id="rom-list" rows="4" class="mono">${esc(cur.join("\n"))}</textarea></label>
    <div class="dlg-buttons"><span class="spacer"></span><button id="rom-ok" class="primary">OK</button></div>`);
  document.querySelectorAll("[data-rom]").forEach((c) => (c.onchange = () => {
    const lines = $("#rom-list").value.split("\n").map((x) => x.trim()).filter(Boolean).filter((x) => x !== c.dataset.rom && x !== c.dataset.rom.slice(0, -1));
    if (c.checked) lines.push(c.dataset.rom);
    $("#rom-list").value = lines.join("\n");
  }));
  $("#rom-ok").onclick = () => {
    const list = $("#rom-list").value.split("\n").map((x) => x.trim()).filter(Boolean);
    closeModal();
    commit((p) => { if (list.length) p.disc.rom_files = list; else delete p.disc.rom_files; });
  };
}
function buildAs(format, kind) { S.buildFormat = format; S.buildKind = kind; select("build"); }

// ---------------------------------------------------------------- Edit
// Cut / Copy / Paste: the selected objects of a menu, else the title, menu or
// playlist selected in the project
function copySelection(via) {
  if (hasElements()) { copyElements(); S.clipItem = null; }
  else {
    const it = curItem();
    if (!it) return;
    S.clipItem = { kind: it.kind, data: clone((P()[LISTS[it.kind]] || []).find((x) => x.id === it.id)) };
    S.clip = null;
  }
  // the system clipboard gets it too, as JSON of its own type, so another
  // project's window can paste it (§205); the page's copy event puts it
  // there itself, a menu bar's Copy asks the browser
  S.clipText = clipPayloadText();
  if (via !== "event" && S.clipText) navigator.clipboard?.writeText(S.clipText).catch(() => {});
}
// Copy and paste between projects (§205): {type, version, from, kind, items}
const CLIP_TYPE = "oncemore/clipboard";
function clipPayloadText() {
  const base = { type: CLIP_TYPE, version: 1, from: S.dir };
  if (S.clip?.length) return JSON.stringify({ ...base, kind: "elements", items: S.clip });
  const c = S.clipItem;
  if (c && (c.kind === "menu" || c.kind === "title") && c.data) return JSON.stringify({ ...base, kind: c.kind, items: [c.data] });
  // (a playlist comes with the titles it plays; §210)
  if (c && c.kind === "playlist" && c.data) {
    const ids = new Set((c.data.items || []).map((x) => String(x).split(":")[0]));
    return JSON.stringify({ ...base, kind: "playlist", items: [c.data], titles: clone((P().titles || []).filter((x) => ids.has(x.id))) });
  }
  return null;
}
// what the system clipboard holds, when it is another project's copy (null: nothing, or this project's own)
function foreignPayload(text) {
  if (!text || text[0] !== "{") return null;
  let pl;
  try { pl = JSON.parse(text); } catch (e) { return null; }
  return pl && pl.type === CLIP_TYPE && pl.from !== S.dir ? pl : null;
}
// another project's menus, titles or menu objects: the server copies their
// files into media/ (recordings linked), renames ids this project has; one Undo takes it back
async function pasteForeign(pl) {
  const menu = pl.kind === "elements" ? (inMenu() ? curMenu() : null) : null;
  if (pl.kind === "elements" && !menu) { alert(t("err_paste_no_menu")); return; }
  const asked = askedNow();
  let r;
  try {
    r = await api("/api/paste", { method: "POST", body: { payload: pl, project: S.project, menu: menu?.id, page: menu ? curPage(menu) : null } });
  } catch (e) { alert(errText(e)); return; }
  if (!putAnswer(asked, r.project, { render: false })) return;
  S.media = r.media || S.media;
  const rep = r.report;
  S.pasteNote = t("pasted_note", { n: rep.added.length, f: rep.files.length, l: rep.linked.length });
  if (pl.kind === "elements") {
    S.sels = rep.added; S.element = rep.added[rep.added.length - 1] || null;
    renderAll();
  } else select(pl.kind, rep.added[0]);
  renderStatus();
  const note = S.pasteNote;
  setTimeout(() => { if (S.pasteNote === note) { S.pasteNote = null; renderStatus(); } }, 10000);
}
// a title's generated chapter menu written into menus[] by the server, laid
// out by the build's own code (DECISIONS §368); the first page is selected
async function convertChapterMenu(tid) {
  const pages = generatedMenus().filter((g) => g.title === tid);
  if (!pages.length || !confirm(t("cm_convert_ask", { t: shortName(titleName(tid)), n: pages.length }))) return;
  const asked = askedNow();
  let r;
  try {
    r = await api("/api/convert_chapter_menu", { method: "POST", body: { project: S.project, title: tid } });
  } catch (e) { alert(errText(e)); return; }
  if (putAnswer(asked, r.project, { render: false })) select("menu", r.menus[0]);
}
function deleteSelection() {
  if (hasElements()) deleteElements();
  else if (curItem()) deleteItem(S.sel.view, S.sel.id);
}
async function pasteClipboard(via) {
  // (the menu bar's Paste: another project's copy is read from the system
  // clipboard where the browser lets the page; Cmd/Ctrl+V and the Mac app's
  // Edit menu come as the page's paste event, which has it)
  if (via !== "event" && navigator.clipboard?.readText) {
    const pl = foreignPayload(await navigator.clipboard.readText().catch(() => null));
    if (pl) return pasteForeign(pl);
  }
  if (inMenu() && S.clip?.length) { duplicateElements(true); return; }
  const c = S.clipItem;
  if (!c) return;
  const list = P()[LISTS[c.kind]] || [], ids = c.kind === "menu" ? allMenuIds() : list.map((y) => y.id);
  const nid = ids.includes(c.data.id) ? uniqueId(`${c.data.id.replace(/_copy\d*$/, "")}_copy`, ids) : c.data.id;
  commit((p) => {
    const x = clone(c.data);
    x.id = nid;
    if (c.kind === "title" && nid !== c.data.id) delete x.auto_chapter_menu;
    (p[LISTS[c.kind]] = p[LISTS[c.kind]] || []).push(x);
  });
  select(c.kind, nid);
}
const menuElements = () => {
  const m = curMenu();
  return m ? Object.entries(KIND_LIST).flatMap(([kind, l]) => (m[l] || []).map((x, i) => ({ kind, i, hidden: x.hidden }))).filter((x) => !x.hidden).map(({ kind, i }) => ({ kind, i })) : [];
};
function selectAllElements() {
  const all = menuElements();
  S.sels = all; S.element = all[all.length - 1] || null;
  renderMain(); renderInspector();
}
// Edit > Rename: a title's or playlist's name and id, a menu's id (what
// points at it follows)
// the page's own notes about an item follow it to its new id
// chapter names on a title's timeline: a title's own switch if it has one, else the View switch (§338)
function chapterNamesOn(id) {
  const own = (S.chapterNames || {})[id];
  return own === undefined ? !!S.chapterNamesAll : !!own;
}
function renameState(kind, id, nid) {
  const last = { title: "lastTitle", menu: "lastMenu", playlist: "lastPlaylist" }[kind];
  if (last && S[last] === id) S[last] = nid;
  if (S.lastAuthor?.view === kind && S.lastAuthor.id === id) S.lastAuthor = { view: kind, id: nid };
  for (const k of ["pages", "playhead", "chapterNames"]) {
    if (S[k] && id in S[k]) { S[k][nid] = S[k][id]; delete S[k][id]; }
  }
}
function renameBox() {
  const { kind, id } = curItem(), x = (P()[LISTS[kind]] || []).find((y) => y.id === id), named = kind !== "menu";
  openModal(`<h2>${t("cmd_rename")}</h2>
    ${named ? `<label class="field"><span>${t("name")}</span><input id="rn-name" value="${esc(x.name || "")}"></label>` : ""}
    <label class="field"><span>${t("id")}</span><input id="rn-id" class="mono" value="${esc(x.id)}"><div class="hint">${esc(t("rename_hint"))}</div></label>
    <div class="dlg-buttons"><span class="hint" id="rn-err"></span><span class="spacer"></span><button id="rn-ok" class="primary">OK</button></div>`);
  (named ? $("#rn-name") : $("#rn-id")).select();
  $("#rn-ok").onclick = () => {
    const nid = $("#rn-id").value.trim(), name = named ? $("#rn-name").value.trim() : null;
    const ids = kind === "menu" ? allMenuIds() : (P()[LISTS[kind]] || []).map((y) => y.id);
    // (said as it is: empty, a character an id cannot have, or taken; nothing changed silently; §332)
    const bad = idProblem(nid, id, ids);
    if (bad) { $("#rn-err").textContent = bad; return; }
    closeModal();
    commit((p) => {
      const y = p[LISTS[kind]].find((z) => z.id === id);
      if (named) { if (name) y.name = name; else delete y.name; }
      if (nid !== id) { renameRefs(p, kind, id, nid); y.id = nid; }
    });
    if (nid !== id) renameState(kind, id, nid);
    S.sel = { view: kind, id: nid }; renderAll();
  };
}
// Edit > Edit original: the file in the program the system opens it with
function originalFile() {
  if (S.selectedMedia && S.sel.view === "disc") return S.selectedMedia;
  if (inTitle()) { const ti = curTitle(); return ti.slideshow ? null : ti.clips ? frameSource()?.path : ti.source; }
  if (inMenu()) {
    const m = curMenu(), k = S.element;
    const it = k ? elementList(m, k.kind)[k.i] : null;
    return it?.file || it?.image || m.psd || m.background || m.background_video || null;
  }
  return null;
}
function editOriginal() {
  api("/api/open", { method: "POST", body: { path: originalFile() } })
    .then((r) => { if (!r.opened) alert(t("open_failed")); }).catch((e) => alert(errText(e)));
}

// ---------------------------------------------------------------- Object
const stageReady = () => inMenu() && S.stageOps?.menu === S.sel.id && !!$("#stage");
function alignCmd(k) { return { run: () => S.stageOps.align(k), when: () => stageReady() && hasElements() }; }
// Object > Drop shadow: the shadow and the outline (stroke) of the selected texts and buttons
function dropShadowBox() {
  const menu = curMenu(), ks = selElements().filter((k) => k.kind === "text" || k.kind === "button");
  const first = elementList(menu, ks[0].kind)[ks[0].i];
  const row = (k, def, w, wdef, wl) => `<label class="field" data-nobind><span>${t(k === "shadow" ? "shadow" : "outline")}</span><div class="row cset">
      <input type="checkbox" class="shrink" id="ds-${k}-on" ${first[k] ? "checked" : ""}>
      <input type="color" class="shrink" id="ds-${k}" value="${esc((first[k] || def).slice(0, 7).toLowerCase())}">
      <input type="number" class="shrink" style="width:64px" min="${k === "shadow" ? 0 : 1}" max="${k === "shadow" ? 720 : 150}" id="ds-${w}" value="${first[w] ?? wdef}" title="${esc(t(wl))}"><span class="hint shrink">px</span></div></label>`;
  openModal(`<h2>${t("cmd_drop_shadow")}</h2><div class="hint">${esc(t("n_selected", { n: ks.length }))}</div>
    ${row("shadow", "#000000", "shadow_offset", 3, "shadow_offset")}${row("outline", "#000000", "outline_width", 2, "outline_width")}
    <div class="hint">${esc(t("style_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="ds-ok" class="primary">OK</button></div>`);
  $("#ds-ok").onclick = () => {
    const v = (id) => $(id).value, on = (id) => $(id).checked;
    closeModal();
    commit((p) => {
      const mm = p.menus.find((x) => x.id === menu.id);
      for (const k of ks) {
        const it = elementList(mm, k.kind)[k.i];
        for (const [a, w, wdef] of [["shadow", "shadow_offset", 3], ["outline", "outline_width", 2]]) {
          if (!on(`#ds-${a}-on`)) { delete it[a]; delete it[w]; continue; }
          it[a] = v(`#ds-${a}`).toUpperCase();
          // (an outline 1 to 150 px, a shadow 0 to 720 px, as the project
          // takes them; said when brought into it; §310)
          const raw = v(`#ds-${w}`) === "" ? wdef : Number(v(`#ds-${w}`));
          const n = clampSay(raw, a === "shadow" ? 0 : 1, a === "shadow" ? 720 : 150, true, t(a)) ?? wdef;
          if (n === wdef) delete it[w]; else it[w] = n;
        }
      }
    });
  };
}

// ---------------------------------------------------------------- Menu
function addMenuText() {
  const H = discH();
  commit((p) => {
    const mm = p.menus.find((x) => x.id === S.sel.id);
    (mm.texts = mm.texts || []).push({ text: "TEXT", x: 80, y: Math.round(H / 2), ...newOnPage(curMenu()) });
    S.element = { kind: "text", i: mm.texts.length - 1 }; S.sels = [S.element];
  });
  setTimeout(() => { const f = $("#inspector [data-k=text]"); if (f) { f.focus(); f.select?.(); } }, 0);
}
function setDefaultButton() {
  const i = S.element.i;
  commit((p) => { const mm = p.menus.find((x) => x.id === S.sel.id); mm.default_button = mm.buttons[i].id; });
}
function colourSetBox() {
  const menu = curMenu();
  openModal(`<h2>${t("cmd_colour_set")}</h2><div class="hint">${esc(menu.id)}</div>${colourSetHtml(menu)}
    <div class="dlg-buttons"><span class="spacer"></span><button id="cs-ok" class="primary">OK</button></div>`);
  bindColourSet($("#modal-body"), menu);
  $("#cs-ok").onclick = closeModal;
}
// the paper the print files are laid out on: Letter where it is the custom
// (the United States, Canada), else A4
function paperSize() {
  return /^en-(US|CA)$|^es-US$|^fr-CA$/.test(navigator.language || "") ? "letter" : "a4";
}
// File > Import from disc (§240): a DVD's titles (a VIDEO_TS folder or an
// .iso) as titles of this project, with their chapters; one undo step
async function importDiscBox() {
  openModal(`<h2>${t("cmd_import_disc").replace(/…$/, "")}</h2>
    <label class="field"><span>${t("folder")}</span><div class="row"><input id="fb-path" class="mono"><button class="small shrink" id="fb-up" title="${esc(t("fb_up"))}">↑</button><button class="small shrink" id="fb-home">${t("fb_home")}</button></div></label>
    <div class="fb-list" id="fb-list" role="listbox" aria-label="${esc(t("folders"))}"></div>
    <div class="field"><span>${t("dk_titles")}</span><div id="dk-titles" class="hint">${esc(t("dk_none"))}</div></div>
    <div class="hint">${esc(t("dk_hint"))}</div>
    <div class="dlg-buttons"><span class="hint" id="fb-err"></span><span class="spacer"></span><button id="fb-ok" class="primary" disabled>${t("dk_ok")}</button></div>`);
  const list = $("#fb-list"), gone = () => !list.isConnected;      // (as folderBox)
  let cur = null, asked = 0, disc = null;
  const look = async (path) => {
    const mine = asked;
    disc = null; $("#fb-ok").disabled = true;
    let r;
    try { r = await api("/api/disc_titles?" + new URLSearchParams({ path })); } catch (e) { r = null; }
    if (mine !== asked || gone()) return;
    if (!r || !r.titles.length) { $("#dk-titles").textContent = t("dk_none"); return; }
    disc = r;
    $("#dk-titles").innerHTML = r.titles.map((x) => `<label><input type="checkbox" data-n="${x.number}" checked> ${esc(t("dk_title", { n: x.number, len: fmtTime(x.duration, false), ch: x.chapters.length, audio: x.audio.map((a) => a.codec || "?").join(", ") || "-" }))}</label>`).join("<br>");
    $("#dk-titles").querySelectorAll("input").forEach((b) => (b.onchange = () => { $("#fb-ok").disabled = !$("#dk-titles").querySelector("input:checked"); }));
    $("#fb-ok").disabled = false;
  };
  const show = async (path, fallback) => {
    const mine = ++asked, typed = $("#fb-path").value;    // (a path typed meanwhile stays; §459)
    try {
      const r = await api("/api/dirs?" + new URLSearchParams(path ? { path, files: "iso" } : { files: "iso" }));
      if (mine !== asked || gone()) return;
      cur = r; if ($("#fb-path").value === typed) $("#fb-path").value = r.path; $("#fb-err").textContent = "";
      $("#fb-up").disabled = !r.parent; $("#fb-home").onclick = () => show(r.home);
      const base = r.path.replace(/[\\/]$/, "") + "/";
      $("#fb-list").innerHTML = r.dirs.length || r.files.length
        ? r.dirs.map((d) => `<button class="fb-item" data-dir="${esc(d.name)}">▸ ${esc(d.name)}</button>`).join("")
          + r.files.map((f) => `<button class="fb-item" role="option" aria-selected="false" data-iso="${esc(f.name)}">◎ ${esc(f.name)} <span class="muted">${fmtBytes(f.bytes)}</span></button>`).join("")
        : `<div class="hint">${esc(t("fb_empty_iso"))}</div>`;
      $("#fb-list").querySelectorAll("[data-dir]").forEach((b) => (b.onclick = () => show(base + b.dataset.dir)));
      $("#fb-list").querySelectorAll("[data-iso]").forEach((b) => {
        b.onclick = () => {
          $("#fb-list").querySelectorAll("[data-iso]").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
          look(base + b.dataset.iso);
        };
      });
      look(r.path);
    } catch (e) {
      if (mine !== asked || gone()) return;
      if (fallback) return show(fallback);
      $("#fb-err").textContent = errText(e);
    }
  };
  $("#fb-path").onchange = () => {
    const v = $("#fb-path").value.trim();
    if (/\.iso$/i.test(v)) { ++asked; look(v); } else show(v);
  };
  $("#fb-up").onclick = () => cur?.parent && show(cur.parent);
  $("#fb-ok").onclick = async () => {
    if (!disc) return;
    const titles = [...$("#dk-titles").querySelectorAll("input:checked")].map((b) => +b.dataset.n);
    $("#fb-ok").disabled = true; $("#fb-err").textContent = t("dk_copying");
    const asked = askedNow();
    let r;
    try { r = await api("/api/import_disc", { method: "POST", body: { path: disc.path, titles, project: S.project } }); }
    catch (e) { if (gone()) alert(errText(e)); else { $("#fb-err").textContent = errText(e); $("#fb-ok").disabled = false; } return; }
    if (!putAnswer(asked, r.project)) return;
    S.media = r.media; renderSidebar();
    if (gone()) return sayNote(t("dk_done"));      // (another dialog is in use)
    openModal(`<h2>${t("dk_done")}</h2>${r.report.titles.map((x) => `<p>${esc(`${x.id} (${x.source}): ${x.encoded ? t("dk_encoded", { why: x.encoded.join("; ") }) : t("dk_as_is")}`)}</p>`).join("")}`);
  };
  await show(S.dir.replace(/[\\/][^\\/]*$/, ""), S.dir);
}
// Save menu as file / Save frame as file / Export subtitles: a file in exports/
// (several bodies: each exported in turn, the files listed together; §338)
async function exportFile(body) {
  openModal(`<h2>${t("export")}</h2><p class="hint">…</p>`);
  const late = dialogLate();
  try {
    const paths = [];
    let r;
    for (const b of Array.isArray(body) ? body : [body]) {
      r = await api("/api/export", { method: "POST", body: b });
      paths.push(r.path);
    }
    S.media = r.media; renderSidebar();
    if (late()) return sayNote(`${t("exported_to")} ${paths.join(", ")}`);
    openModal(`<h2>${t("export")}</h2><p>${esc(t("exported_to"))}</p>${paths.map((x) => `<p class="mono">${esc(x)}</p>`).join("")}
      <div class="dlg-buttons"><span class="spacer"></span><button id="ex-reveal">${t(S.platform === "darwin" ? "reveal" : "reveal_other")}</button></div>`);
    $("#ex-reveal").onclick = () => api("/api/reveal", { method: "POST", body: { path: r.path } }).catch((e) => alert(errText(e)));
  } catch (e) {
    if (late()) return alert(errText(e));
    if (e.data?.issues) showIssues(e.data.issues, t("export"));
    else openModal(`<h2>${t("export")}</h2><p>${esc(errText(e))}</p>${e.data?.output ? `<pre class="log">${esc(e.data.output)}</pre>` : ""}`);
  }
}

// ---------------------------------------------------------------- Timeline
function chapterPlaylistBox() {
  const ts = (P().titles || []).filter((x) => chaptersOf(x).length > 1);
  openModal(`<h2>${t("cmd_chapter_playlist")}</h2>
    <label class="field"><span>${t("title")}</span><select id="cp-title">${ts.map((x) => `<option value="${esc(x.id)}" ${S.lastTitle === x.id ? "selected" : ""}>${esc(x.name || x.id)} (${chaptersOf(x).length})</option>`).join("")}</select></label>
    <div class="hint">${esc(t("chapter_playlist_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="cp-ok" class="primary">OK</button></div>`);
  $("#cp-ok").onclick = () => {
    const ti = P().titles.find((x) => x.id === $("#cp-title").value), n = chaptersOf(ti).length;
    const id = uniqueId(`${ti.id}_chapters`, (P().playlists || []).map((x) => x.id));
    closeModal();
    commit((p) => { (p.playlists = p.playlists || []).push({ id, name: t("chapters_of", { t: ti.name || ti.id }), items: Array.from({ length: n }, (_, i) => `${ti.id}:${i + 1}`) }); });
    select("playlist", id);
  };
}
const LANGS = [["", "—"], ["ja", "日本語 (ja)"], ["en", "English (en)"], ["fr", "Français (fr)"], ["de", "Deutsch (de)"], ["es", "Español (es)"], ["zh", "中文 (zh)"], ["ko", "한국어 (ko)"]];
function addAudioTrackBox() {
  const ti = curTitle();
  openModal(`<h2>${t("cmd_add_audio_track")}</h2><div class="hint">${esc(t("tracks_hint"))}</div>
    <label class="field"><span>${t("source")}</span>${selectHtml("source", [["", `${ti.source} (${t("this_title")})`], ...mediaOf("audio").map((a) => [a, a]), ...mediaOf("video").filter((v) => v !== ti.source).map((v) => [v, v])], "", 'id="at-src"')}</label>
    <label class="field"><span>${t("stream")}</span><span id="at-stream-box"><input type="number" min="0" id="at-stream" value="${(ti.audio_tracks || []).filter((x) => !x.source).length || 0}"></span></label>
    <label class="field"><span>${t("language")}</span>${selectHtml("lang", LANGS, "", 'id="at-lang"')}</label>
    <div class="dlg-buttons"><button id="at-all" disabled>${t("at_add_all")}</button><span class="spacer"></span><button id="at-ok" class="primary">OK</button></div>`);
  const find = (p) => p.titles.find((y) => y.id === ti.id);
  // (the tracks the title has now: none listed is stream 0 of its own video)
  const have = () => (find(P()).audio_tracks || [{}]).map((x) => `${x.source || ""}#${x.stream || 0}`);
  const room = () => limitOf("audio_tracks") - (find(P()).audio_tracks || [{}]).length;
  let streams = [];
  // the source's sound streams, as probed: chosen from a list, not typed (#242, §338)
  const fill = async () => {
    const src = $("#at-src").value, info = await probe(src || ti.source);
    if (!$("#at-src") || $("#at-src").value !== src) return;           // (another source chosen since)
    streams = (info && !info.error && info.audio) || [];
    const box = $("#at-stream-box");
    if (!streams.length) { $("#at-all").disabled = true; box.querySelector("#at-pick")?.remove(); return; }
    const used = have(), first = streams.findIndex((_, k) => !used.includes(`${src}#${k}`));
    // (the number stays, for a stream the probe does not list; the list sets it)
    box.querySelector("#at-pick")?.remove();
    box.insertAdjacentHTML("beforeend", ` ${selectHtml("pick", [["", t("at_stream_pick")], ...streams.map((a, k) => [String(k), t("at_stream_item", { n: k, c: (a.codec || "?").toUpperCase(), ch: a.channels || "?" })
      + (used.includes(`${src}#${k}`) ? ` ${t("at_stream_used")}` : "")])], "", 'id="at-pick"')}`);
    $("#at-pick").onchange = (e) => { if (e.target.value !== "") $("#at-stream").value = e.target.value; };
    $("#at-all").disabled = first < 0;
  };
  $("#at-src").onchange = fill;
  fill();
  $("#at-ok").onclick = () => {
    const tr = {}, src = $("#at-src").value, st = Number($("#at-stream").value) || 0, lang = $("#at-lang").value;
    if (src) tr.source = src;
    if (st) tr.stream = st;
    if (lang) tr.lang = lang;
    closeModal();
    commit((p) => { const x = find(p); x.audio_tracks = x.audio_tracks || [{}]; x.audio_tracks.push(tr); });
  };
  // Add all: every sound stream of the source the title does not have yet
  $("#at-all").onclick = () => {
    const src = $("#at-src").value, used = have(), lang = $("#at-lang").value;
    const add = streams.map((_, k) => k).filter((k) => !used.includes(`${src}#${k}`));
    if (add.length > room()) { alert(limitText("audio_tracks")); return; }
    closeModal();
    commit((p) => {
      const x = find(p);
      x.audio_tracks = x.audio_tracks || [{}];
      for (const k of add) x.audio_tracks.push({ ...(src ? { source: src } : {}), ...(k ? { stream: k } : {}), ...(lang ? { lang } : {}) });
    });
  };
}
function addSubtitleTrack(tid, file, lang, offset) {
  commit((p) => { const x = p.titles.find((y) => y.id === tid); (x.subtitles = x.subtitles || []).push({ file, ...(lang ? { lang } : {}), ...(offset ? { offset } : {}) }); });
}
// Timeline > Import subtitles, a text script: its language, and whether its
// timecode is the title's (absolute) or counted from a start of its own
function textScriptBox(tid, file) {
  openModal(`<h2>${t("script_import")}</h2><div class="hint">${esc(t("script_hint"))}</div>
    <label class="field"><span>${t("file")}</span><span>${esc(file.replace(/^media\//, ""))}</span></label>
    <label class="field"><span>${t("language")}</span>${selectHtml("lang", LANGS, "", 'id="ts-lang"')}</label>
    <label class="field"><span></span><label><input type="radio" name="tsmode" value="abs" checked> ${t("tc_absolute")}</label></label>
    <label class="field"><span></span><span class="row"><label class="shrink"><input type="radio" name="tsmode" value="rel"> ${t("tc_relative")}</label>
      <input id="ts-offset" class="mono" placeholder="${P().disc.standard === "PAL" ? "01:00:00:00" : "01;00;00;00"}" title="${esc(t("sub_offset_hint"))}"></span></label>
    <div class="dlg-buttons"><span class="spacer"></span><button id="ts-ok" class="primary">OK</button></div>`);
  $("#ts-offset").oninput = () => { $("input[name=tsmode][value=rel]").checked = true; };
  $("#ts-ok").onclick = () => {
    const rel = $("input[name=tsmode]:checked").value === "rel", off = $("#ts-offset").value.trim();
    closeModal();
    addSubtitleTrack(tid, file, $("#ts-lang").value, rel && off ? off : null);
  };
}
function addSubtitleTrackBox() {
  const ti = curTitle();
  openModal(`<h2>${t("cmd_add_subtitle_track")}</h2>
    <label class="field"><span>${t("file")}</span>${selectHtml("file", mediaOf("subtitle").map((f) => [f, f.replace(/^media\//, "")]), mediaOf("subtitle")[0], 'id="st-file"')}</label>
    <label class="field"><span>${t("language")}</span>${selectHtml("lang", LANGS, "", 'id="st-lang"')}</label>
    <div class="dlg-buttons"><span class="spacer"></span><button id="st-ok" class="primary">OK</button></div>`);
  $("#st-ok").onclick = () => { const f = $("#st-file").value, l = $("#st-lang").value; closeModal(); addSubtitleTrack(ti.id, f, l); };
}
// Timeline > Export subtitles ▸ SubRip / Text script: a track (asked for
// when the title has several), timed as the title shows it
function exportSubtitlesBox(format) {
  const subs = curTitle().subtitles;
  const body = (s) => ({ kind: "subtitles", path: s.file, offset: s.offset || "", format });
  const go = (s) => exportFile(body(s));
  if (subs.length === 1) return go(subs[0]);
  openModal(`<h2>${t("m_export_subs")}: ${t(format === "script" ? "fmt_script" : "fmt_srt")}</h2><div class="hint">${esc(t("export_subs_hint"))}</div>
    <div style="display:flex;flex-direction:column;gap:6px">${subs.map((s, i) => `<button data-exsub="${i}">${i + 1}. ${esc(s.file.replace(/^media\//, ""))}${s.lang ? ` (${esc(s.lang)})` : ""}</button>`).join("")}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="exsub-all" class="primary">${esc(t("export_all_tracks"))}</button></div>`);
  document.querySelectorAll("[data-exsub]").forEach((b) => (b.onclick = () => go(subs[Number(b.dataset.exsub)])));
  // Export all: every track in one go (#249, §338)
  $("#exsub-all").onclick = () => exportFile(subs.map(body));
}
// (links to its chapters then play the title; playlist items the whole title)
function clearChapters() {
  const tid = S.sel.id, fix = (a) => (a && a.startsWith(`chapter:${tid}:`) ? `title:${tid}` : a);
  const change = (p) => {
    setChapters(p.titles.find((x) => x.id === tid), [{ time: 0, name: "", poster: null }]);
    p.disc.first_play = fix(p.disc.first_play);
    if (p.disc.title_key) p.disc.title_key = fix(p.disc.title_key);
    for (const ti of p.titles || []) {
      if (ti.end_action) ti.end_action = fix(ti.end_action);
      if (ti.auto_chapter_menu && typeof ti.auto_chapter_menu === "object" && ti.auto_chapter_menu.back) ti.auto_chapter_menu.back = fix(ti.auto_chapter_menu.back);
    }
    for (const m of p.menus || []) {
      if (m.end_action) m.end_action = fix(m.end_action);
      for (const b of m.buttons || []) { b.action = fix(b.action); if (b.override) b.override = fix(b.override); }
    }
    for (const pl of p.playlists || []) {
      if (pl.end_action) pl.end_action = fix(pl.end_action);
      pl.items = pl.items.map((it) => (it.startsWith(`${tid}:`) ? tid : it));
    }
  };
  // (the links to its chapters that will play the title from its start are said in the question; §330)
  const fx = linkEffects(change);
  if (!confirm(t("confirm_clear_chapters") + (fx.links.length ? "\n\n" + t("fx_from_start", { where: fx.links.join(t("nl_fx_sep")) }) : ""))) return;
  commit(change);
}
// a chapter taken out, wherever it was asked for: its button on a menu goes, the links follow
function deleteChapter(tid, i) {
  const ti = P().titles.find((x) => x.id === tid), page = S.sel.view === "menu" && generatedMenus().some((g) => g.id === S.sel.id) ? S.sel.id : null;
  const was = nameNumber(chapterEntries(ti)[i].name);
  let gone = 0;
  commit((p) => {
    const x = p.titles.find((y) => y.id === ti.id);
    const list = chapterEntries(x), k = i + 1;
    list.splice(k - 1, 1);
    setChapters(x, list);
    // (its picture on a menu goes with it: it would play another chapter; §458)
    const own = (b) => b.thumbnail && b.action === `chapter:${ti.id}:${k}`;
    for (const mm of p.menus || []) {
      const out = new Set((mm.buttons || []).filter(own).map((b) => b.id));
      if (!out.size) continue;
      gone += out.size;
      mm.buttons = mm.buttons.filter((b) => !own(b));
      if (out.has(mm.default_button)) delete mm.default_button;
      for (const b of mm.buttons) for (const d of Object.keys(b.nav || {})) if (out.has(b.nav[d])) delete b.nav[d];
      dropRefs(p, new Set([...out].map((x) => `menu:${mm.id}:${x}`)), null);
    }
    relinkChapters(p, ti.id, (n) => (n >= k ? Math.max(1, n - 1) : n));
  });
  // (the page of the chapter menu in view was its last: the page before it; §461)
  if (page && !generatedMenus().some((g) => g.id === page)) { const left = generatedMenus().filter((g) => g.title === tid).pop(); if (left) select("menu", left.id); }
  if (gone) sayNote(t("ch_pictures_gone", { n: gone }));
  // (the numbers after it close up when asked; §455)
  if (was) offerNumbers(ti.id, i - 1, String(was.n - 1), was.n + 1);
}
// what can be done with a chapter, by the right button where one is shown: on the
// chapter menu's picture, in the timeline and in the title's list (§461)
function chapterItems(tid, i, el) {
  const ti = P().titles.find((x) => x.id === tid), c = ti && chapterEntries(ti)[i];
  if (!c) return null;
  const go = () => { S.playhead[tid] = c.time; if (S.sel.view === "title" && S.sel.id === tid && S.titleSeek) S.titleSeek(c.time); else select("title", tid); };
  return [{ label: t("cm_edit_label"), run: () => editChapterLabel(tid, i, el.isConnected ? el : $(`[data-spot="${i}"], [data-tlch="${i}"]`) || $("#main")) },
    { label: t("ch_show_time"), run: go },
    ...(c.poster != null ? [{ label: t("ch_poster_auto"), run: () => commit((p) => { const x = p.titles.find((y) => y.id === tid), list = chapterEntries(x); list[i].poster = null; setChapters(x, list); }) }] : []),
    "-", { label: t("del_chapter", { n: i + 1 }), danger: true, disabled: !i, why: i ? "" : t("ch_first_stays"), run: () => deleteChapter(tid, i) }];
}
function chapterAt(target) {
  const spot = target?.closest?.("[data-spot]"), mark = target?.closest?.(".tl-chapter[data-tlch]"), row = target?.closest?.(".chapter-list li");
  const gen = spot && generatedMenus().find((g) => g.id === S.sel.id);
  if (gen) return chapterItems(gen.title, Number(spot.dataset.spot), spot);
  if (mark) { const id = /^chapter:(.+):\d+$/.exec(mark.dataset.link || "")?.[1]; return id ? chapterItems(id, Number(mark.dataset.tlch), mark) : null; }
  return row && curTitle() ? chapterItems(curTitle().id, [...row.parentElement.children].indexOf(row), row) : null;
}
// Set poster frame: the chapter the playhead is in shows this frame in chapter menus
function setPosterFrame() {
  const ti = curTitle(), now = S.playhead[ti.id] || 0, list = chapterEntries(ti);
  let i = 0;
  list.forEach((c, j) => { if (c.time <= now + 1e-6) i = j; });
  list[i].poster = Math.round(now * 1000) / 1000;
  commit((p) => setChapters(p.titles.find((x) => x.id === ti.id), list));
}
// the file and time inside it shown at the playhead (for clips: the clip there)
function frameSource() {
  const ti = curTitle();
  return ti ? frameAt(ti, S.playhead[ti.id] || 0) : null;
}
// the file, and the time inside it, that a title shows at `now`
function frameAt(ti, now) {
  if (!ti.clips) return ti.source && mediaOf("video").includes(ti.source) ? { path: ti.source, t: now } : null;
  const join = clipJoinNow(ti);
  if (!join) return null;
  for (const [i, c] of ti.clips.entries()) {
    const j = join.clips[i];
    if (now < j.start + j.duration || i === ti.clips.length - 1) return isStill(c) ? null : { path: c.source, t: (c.in != null ? parseTime(c.in) : 0) + Math.max(0, now - j.start) };
  }
  return null;
}
function saveFrame() { const f = frameSource(); exportFile({ kind: "frame", path: f.path, t: f.t }); }

// ---------------------------------------------------------------- View, Window, Help
function spCmd(state) {
  return {
    run: () => { S.spView = S.spView === state ? null : state; S.preview = null; if (S.spView) requestPreview(pageId(curMenu()), null, false, { every: true, state }); renderMain(); },
    when: inMenu, on: () => S.spView === state,
  };
}
function resetWorkspace() {
  for (const k of ["left-w", "right-w", "timeline-h"]) {
    try { localStorage.removeItem("oncemore." + k); } catch (e) { /* storage blocked */ }
    prefSave(k, null);
    document.documentElement.style.removeProperty("--" + k);
  }
  if (P()) WS("author")();
}
const SPONSOR_URL = "https://github.com/sponsors/kajisho5";
const RELEASES_URL = "https://github.com/kajisho5/oncemore/releases";
// Help > Check for Updates: oncemore connects to the internet only here, when
// asked (Check), and once at start if the person turned that on; a newer Mac
// app is downloaded to Downloads, checked against the release's SHA-256, and
// shown; nothing is installed (DECISIONS §145, §372)
function updateNotesHtml(notes, open) {
  // (the release's text as plain text: escaped, never read as HTML)
  return notes ? `<details${open ? " open" : ""}><summary>${esc(t("up_whats_new"))}</summary><pre class="log">${esc(notes)}</pre></details>` : "";
}
// the "check at start" checkbox, in this dialog and in Preferences
function updateAtStartHtml(id) {
  return `<label class="field"><span></span><label><input type="checkbox" id="${id}"> ${esc(t("up_at_start"))}</label><div class="hint">${esc(t("up_at_start_hint"))}</div></label>`;
}
function wireUpdateAtStart(id) {
  const box = () => $("#" + id);
  const show = (u) => { if (box()) { box().checked = u.at_start === true; box().disabled = !!u.env; } };
  api("/api/update_prefs").then(show).catch(() => {});
  box().onchange = (e) => api("/api/update_prefs", { method: "POST", body: { at_start: e.target.checked } }).then(show).catch((err) => alert(errText(err)));
}
function checkUpdates() {
  openModal(`<h2>${esc(t("cmd_check_updates").replace(/…$/, ""))}</h2><p>${esc(t("updates_text", { v: S.version || "?" }))}</p>
    ${updateAtStartHtml("up-at-start")}
    <div id="up-result" class="hint"></div>
    <div class="dlg-buttons"><button id="open-releases">${esc(t("open_releases"))}</button><span class="spacer"></span>
      <button id="up-download" hidden>${esc(t("up_download"))}</button><button id="up-check" class="primary">${esc(t("up_check"))}</button></div>`);
  wireUpdateAtStart("up-at-start");
  $("#open-releases").onclick = () => { openLink(RELEASES_URL); closeModal(); };
  const out = (html) => { if ($("#up-result")) $("#up-result").innerHTML = html; };
  $("#up-check").onclick = async () => {
    $("#up-check").disabled = true; out(esc(t("up_checking")));
    try {
      const r = await api("/api/update_check", { method: "POST", body: {} });
      if (!r.newer) { out(esc(t("up_latest", { v: r.current }))); return; }
      out(`<p>${esc(t("up_newer", { v: r.latest, c: r.current }))}</p>` + updateNotesHtml(r.notes, false) +
        (r.asset ? "" : `<p class="mono">${esc(t("up_no_mac", { v: r.latest }))}</p>`));
      if (r.asset) { $("#up-download").hidden = false; $("#up-download").classList.add("primary"); $("#up-check").classList.remove("primary"); }
    } catch (e) { out(esc(errText(e) + (hintText(e) ? " " + hintText(e) : ""))); }
    finally { if ($("#up-check")) $("#up-check").disabled = false; }
  };
  wireUpdateDownload();
}
// Download in a dialog with #up-result and #up-download (Check for Updates,
// and the newer version found at start)
function wireUpdateDownload() {
  const out = (html) => { if ($("#up-result")) $("#up-result").innerHTML = html; };
  $("#up-download").onclick = async () => {
    $("#up-download").disabled = true;
    try {
      await api("/api/update_download", { method: "POST", body: {} });
      for (;;) {
        const st = await api("/api/update_status");
        if (!$("#up-result")) return;
        if (st.state === "running") {
          const pct = st.total ? `${Math.floor(st.received * 100 / st.total)}%` : `${(st.received / 1048576).toFixed(1)} MB`;
          out(esc(t("up_downloading", { name: st.name, pct })));
        } else if (st.state === "done") {
          out(`${esc(t("up_done", { path: st.path }))} <button class="small" id="up-reveal">${esc(t("up_reveal"))}</button>`);
          $("#up-reveal").onclick = () => api("/api/update_reveal", { method: "POST", body: {} }).catch((e) => alert(errText(e)));
          return;
        } else if (st.state === "error") {
          out(esc(errText(st.error) + (st.hint ? " " + st.hint : ""))); $("#up-download").disabled = false; return;
        }
        await new Promise((res) => setTimeout(res, 400));
      }
    } catch (e) { out(esc(errText(e))); if ($("#up-download")) $("#up-download").disabled = false; }
  };
}
// At start (DECISIONS §372): the one question, until it is answered; then,
// if the person said yes, the server's check (once a launch, once a day). A
// newer version, unless skipped, is offered; anything else (none newer, no
// connection) says nothing. Nothing is shown over another dialog: it waits.
function whenNoDialog(fn) {
  if ($("#modal").hidden) fn(); else setTimeout(() => whenNoDialog(fn), 500);
}
async function updatesAtStart() {
  let u;
  try { u = await api("/api/update_prefs"); } catch (e) { return; }
  if (u.at_start == null) { whenNoDialog(askUpdatesAtStart); return; }
  if (u.at_start !== true) return;
  let r;
  try { r = await api("/api/update_start_check", { method: "POST", body: {} }); } catch (e) { return; }
  if (!r.checked || r.failed || !r.newer || r.skipped) return;
  whenNoDialog(() => updateAvailableBox(r));
}
function askUpdatesAtStart() {
  openModal(`<h2>${esc(t("up_ask_title"))}</h2><p>${esc(t("up_ask_text"))}</p>
    <div class="dlg-buttons"><span class="spacer"></span><button id="up-ask-no">${esc(t("up_ask_no"))}</button><button id="up-ask-yes" class="primary">${esc(t("up_ask_yes"))}</button></div>`);
  // (closed without an answer: asked again at the next start, never checked before)
  const answer = (on) => api("/api/update_prefs", { method: "POST", body: { at_start: on } })
    .then(() => { closeModal(); if (on) updatesAtStart(); }).catch((e) => alert(errText(e)));
  $("#up-ask-no").onclick = () => answer(false);
  $("#up-ask-yes").onclick = () => answer(true);
}
function updateAvailableBox(r) {
  openModal(`<h2>${esc(t("up_available", { v: r.latest }))}</h2><p>${esc(t("up_you_have", { c: r.current }))}</p>
    ${updateNotesHtml(r.notes, true)}
    ${r.asset ? "" : `<p class="mono">${esc(t("up_no_mac", { v: r.latest }))}</p>`}
    <div id="up-result" class="hint"></div>
    <div class="dlg-buttons"><button id="up-skip">${esc(t("up_skip"))}</button><span class="spacer"></span>
      <button id="up-later">${esc(t("up_later"))}</button>${r.asset ? `<button id="up-download" class="primary">${esc(t("up_download"))}</button>` : ""}</div>`);
  $("#up-later").onclick = () => closeModal();
  $("#up-skip").onclick = () => api("/api/update_prefs", { method: "POST", body: { skip: r.latest } })
    .then(() => closeModal()).catch((e) => alert(errText(e)));
  if (r.asset) wireUpdateDownload();
}
function openLink(url) {
  if (IN_APP) location.assign(url);              // (the app opens it in the browser)
  else window.open(url, "_blank", "noopener");
}
// Help: the manual (static/manual-<language>.md, served with the app, so it
// reads without a connection) in a window of its own: its contents, a search
// field and the text. F1 opens it at what is being worked on (helpTopic);
// the menu reference is made from the menu bar itself, so it never drifts.
const HELP_CACHE = {};
function helpTopic() {
  if (S.leftTab === "build" || S.sel.view === "build") return "build";
  const v = S.sel.view;
  if (v === "menu") return S.element ? "menu-objects" : "menus";
  if (v === "title") return curTitle()?.slideshow ? "slideshows" : "titles";
  return { playlist: "playlists", flow: "flowchart", sim: "preview", disc: "projects" }[v] || "start";
}
// a small Markdown: headings (## Name {#id}), paragraphs, * and 1. lists,
// > notes, **bold**, *italic*, `code` and [links](#id or https://…);
// everything else is text (escaped)
function helpInline(text) {
  return esc(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^\w*>])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>")    // (Japanese has no space before it)
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, label, href) => `<a href="${href.replace(/"/g, "&quot;")}" ${href.startsWith("#") ? `data-help="${href.slice(1)}"` : 'data-ext="1"'}>${label}</a>`);
}
function helpSections(md) {
  const out = [];
  let sec = null, block = null;
  const flush = () => { if (block && sec) sec.html += block.kind === "p" ? `<p>${helpInline(block.lines.join(" "))}</p>`
    : block.kind === "note" ? `<p class="help-note">${helpInline(block.lines.join(" "))}</p>`
      : `<${block.kind}>${block.items.map((x) => `<li>${helpInline(x.join(" "))}</li>`).join("")}</${block.kind}>`; block = null; };
  for (const raw of md.split("\n")) {
    const line = raw.replace(/\s+$/, "");
    const h = line.match(/^(#{1,3}) (.*?)(?: \{#([\w-]+)\})?$/);
    if (h) {
      flush();
      if (h[1].length <= 2) { sec = { id: h[3] || "intro", title: h[2], level: h[1].length, html: "" }; out.push(sec); }
      else sec.html += `<h3 ${h[3] ? `id="help-${h[3]}" data-anchor="${h[3]}"` : ""}>${helpInline(h[2])}</h3>`;
      continue;
    }
    if (line === "<!-- menu-reference -->") { flush(); sec.html += helpMenuReference(); continue; }
    const li = line.match(/^(\*|\d+\.) (.*)$/);
    if (li) {
      const kind = li[1] === "*" ? "ul" : "ol";
      if (!block || block.kind !== kind) { flush(); block = { kind, items: [] }; }
      block.items.push([li[2]]);
      continue;
    }
    if (!line) { flush(); continue; }
    if (block && (block.kind === "ul" || block.kind === "ol") && /^\s+/.test(raw)) { block.items[block.items.length - 1].push(line.trim()); continue; }
    const note = line.match(/^> (.*)$/);
    if (note) { if (!block || block.kind !== "note") { flush(); block = { kind: "note", lines: [] }; } block.lines.push(note[1]); continue; }
    if (!block || block.kind !== "p") { flush(); block = { kind: "p", lines: [] }; }
    block.lines.push(line.trim());
  }
  flush();
  return out;
}
function helpMenuReference() {
  const items = (list) => list.filter((x) => x !== "-" && x.label && !/^recent_/.test(x.id || "")).map((x) =>
    `<li>${esc(x.label)}${x.key ? ` <span class="help-key">${esc(keyLabel(x.key))}</span>` : ""}${x.sub?.length ? `<ul>${items(x.sub)}</ul>` : ""}</li>`).join("");
  return window.oncemoreMenuSpec().map((m) => `<h3>${esc(m.title)}</h3><ul class="help-ref">${items(m.items)}</ul>`).join("");
}
async function loadHelp() {
  const lang = LANG === "ja" ? "ja" : "en";
  if (HELP_CACHE[lang]) return;
  const r = await fetch(`manual-${lang}.md`);
  if (!r.ok) throw new Error(`manual-${lang}.md: ${r.status}`);
  HELP_CACHE[lang] = await r.text();
}
async function openHelp(topic) {
  const late = dialogLate();
  topic = typeof topic === "string" ? topic : helpTopic();
  const lang = LANG === "ja" ? "ja" : "en";
  try { await loadHelp(); } catch (e) { openModal(`<h2>${esc(t("cmd_help"))}</h2><p>${esc(errText(e))}</p>`); return; }
  if (late()) return;
  const secs = helpSections(HELP_CACHE[lang]);
  const intro = secs[0], body = secs.slice(1);
  openModal(`<div class="help" id="help">
    <nav class="help-toc"><input id="help-search" type="search" placeholder="${esc(t("help_search"))}" aria-label="${esc(t("help_search"))}">
      <ul>${body.map((x) => `<li><a href="#${x.id}" data-help="${x.id}">${esc(x.title)}</a></li>`).join("")}</ul>
      <p class="help-none" hidden>${esc(t("help_none"))}</p></nav>
    <article class="help-text" id="help-text"><h1>${esc(intro.title)}</h1>${intro.html}
      ${body.map((x) => `<section id="help-${x.id}" data-section="${x.id}"><h2>${esc(x.title)}</h2>${x.html}</section>`).join("")}</article></div>`);
  $("#modal .modal-card").classList.add("help-card");
  const root = $("#help"), text = $("#help-text");
  const go = (id) => {
    const el = root.querySelector(`#help-${CSS.escape(id)}`);
    root.querySelectorAll(".help-toc a").forEach((a) => a.classList.toggle("on", a.dataset.help === (el?.closest("section")?.dataset.section || id)));
    if (el) text.scrollTop = el.offsetTop - text.offsetTop;
  };
  root.addEventListener("click", (e) => {
    const a = e.target.closest("a");
    if (!a) return;
    e.preventDefault();
    if (a.dataset.help) go(a.dataset.help);
    else if (a.dataset.ext) openLink(a.getAttribute("href"));
  });
  $("#help-search").oninput = (e) => {
    const q = e.target.value.trim().toLowerCase();
    let shown = 0;
    root.querySelectorAll("section[data-section]").forEach((sec) => {
      const hit = !q || sec.textContent.toLowerCase().includes(q);
      sec.hidden = !hit;
      root.querySelector(`.help-toc a[data-help="${sec.dataset.section}"]`).parentElement.hidden = !hit;
      shown += hit;
    });
    root.querySelector(".help-none").hidden = shown > 0;
    text.scrollTop = 0;
  };
  go(topic);
}
// The assistant (DECISIONS §446): a line under the tools, always there unless
// put away, that says what to do next or what is wrong with a button that does
// it; opened (More), what a viewer meets when the disc goes in, every problem
// of the links with its repairs, what is often done on this screen, and the
// help's questions. It is made from the project, the guide's table and the
// manual: no connection, nothing learnt or sent.
function assistOn() { return store.get("assistant", true) !== false; }
// a menu made in pages: the app's own (a title's chapter menus), or
// <name>, <name>-2, <name>-3… as a list of names makes them. {page id: first id}
function menuPages(p = P()) {
  const out = {}, first = {}, ids = new Set((p?.menus || []).map((m) => m.id));
  for (const g of generatedMenus(p)) { first[g.title] ||= g.id; out[g.id] = first[g.title]; }
  for (const m of p?.menus || []) {
    const x = /^(.+)-([2-9]|[1-9]\d)$/.exec(m.id);
    if (!x || !ids.has(x[1])) continue;
    const n = Number(x[2]), before = n === 2 ? x[1] : `${x[1]}-${n - 1}`;
    // (a page is turned to from the one before it: a menu only named alike is its own)
    const prev = (p.menus || []).find((y) => y.id === before);
    if (prev && (prev.buttons || []).some((b) => b.action === `menu:${m.id}`) && (n === 2 || out[before])) { out[x[1]] = x[1]; out[m.id] = x[1]; }
  }
  return out;
}
const menuGroup = (id, p = P()) => { const g = menuPages(p), f = g[id] || id; const l = Object.keys(g).filter((k) => g[k] === f); return l.length ? l : [id]; };
const groupName = (id) => (generatedMenus().some((g) => g.id === id) ? menuName(id).replace(/ \d+\/\d+$/, "") : id);
// the menu of names of a title: its pages' buttons play that title's chapters
function namesMenuOf(tid, p = P()) {
  const g = menuPages(p), own = (p.menus || []).filter((m) => !g[m.id] || g[m.id] === m.id);
  const hit = own.find((m) => {
    const bs = menuGroup(m.id, p).flatMap((id) => (p.menus.find((x) => x.id === id)?.buttons || []));
    const ch = bs.filter((b) => new RegExp(`^chapter:${tid}:\\d+$`).test(b.action || ""));
    return ch.length >= 2 && ch.length * 2 > bs.length && bs.some((b) => b.action === `title:${tid}` || b.action === `chapter:${tid}:1`);
  });
  return hit ? hit.id : null;
}
// the disc's own menu, where a new button goes: the first a viewer meets that is not a list
function homeMenu(p = P()) {
  const g = menuPages(p), names = new Set((p.titles || []).map((x) => namesMenuOf(x.id, p)).filter(Boolean));
  const fits = (m) => m && !g[m.id] && !names.has(m.id);
  const fp = /^menu:([^:]+)/.exec(p.disc?.first_play || "");
  return [(p.menus || []).find((m) => m.id === fp?.[1]), ...(p.menus || [])].find(fits)?.id || null;
}
// links to the pages of `from` go to `to` instead, everywhere
function relinkMenu(p, from, to) {
  const re = new RegExp(`^menu:(?:${from.map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?::.*)?$`);
  const fix = (o, k) => { if (o && typeof o[k] === "string" && re.test(o[k])) o[k] = `menu:${to}`; };
  const id = (o, k) => { if (o && from.includes(o[k])) o[k] = to; };
  fix(p.disc, "first_play"); fix(p.disc, "title_key");
  for (const x of [...(p.titles || []), ...(p.menus || []), ...(p.playlists || [])]) {
    fix(x, "end_action"); id(x, "remote_menu"); id(x, "return_to");
    if (x.auto_chapter_menu && typeof x.auto_chapter_menu === "object") { fix(x.auto_chapter_menu, "back"); id(x.auto_chapter_menu, "return_to"); }
    for (const b of x.buttons || []) { fix(b, "action"); fix(b, "override"); }
  }
  for (const k of Object.keys(p.scripts || {}))
    p.scripts[k] = p.scripts[k].replace(/\bmenu:[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?/g, (a) => (re.test(a) ? `menu:${to}` : a));
}
// a free place on a menu for one more button: under the last, else the first
// row and column far enough from every other
function freePlace(mm) {
  const bs = mm.buttons || [], last = bs[bs.length - 1], H = discH();
  const free = (x, y) => bs.every((b) => Math.abs((b.y ?? 0) - y) >= 56 || Math.abs((b.x ?? 0) - x) >= 240);
  const xs = [last?.x ?? 120, 60, 360, 120, 300], ys = [];
  if (last) ys.push((last.y ?? 160) + 60);
  for (let y = H - 90; y >= 40; y -= 30) ys.push(y);
  for (const x of xs) for (const y of ys) if (y <= H - 60 && free(x, y)) return { x, y };
  return { x: xs[0], y: H - 60 };
}
// the title the disc is about: the longest one a menu's button plays
const mainTitle = (but, p = P()) => (p.titles || []).filter((x) => x.id !== but && !isSlot(x)
  && (p.menus || []).some((m) => (m.buttons || []).some((b) => (b.action || "") === `title:${x.id}` || (b.action || "").startsWith(`chapter:${x.id}:`))))
  .sort((a, b) => titleLength(b) - titleLength(a))[0]?.id;
const ASSIST_FIX = {
  // a title played when the disc goes in, then what was first until now
  first: (pr) => {
    commit((p) => {
      const was = p.disc.first_play || (homeMenu(p) ? `menu:${homeMenu(p)}` : null), x = p.titles.find((y) => y.id === pr.id);
      p.disc.first_play = `title:${pr.id}`;
      if (was && was !== `title:${pr.id}`) x.end_action = was;
    });
    return t("as_did_first", { t: titleName(pr.id) });
  },
  // a title played after the main one, then what that one led to
  after: (pr) => {
    const main = mainTitle(pr.id);
    commit((p) => {
      const x = p.titles.find((y) => y.id === main), next = x.end_action || (homeMenu(p) ? `menu:${homeMenu(p)}` : null);
      x.end_action = `title:${pr.id}`;
      if (next) p.titles.find((y) => y.id === pr.id).end_action = next;
    });
    return t("as_did_after", { t: titleName(pr.id), m: titleName(main) });
  },
  // a button on the disc's own menu that opens it
  button: (pr) => {
    const home = homeMenu(), action = pr.action;
    let i = 0;
    commit((p) => {
      const mm = p.menus.find((x) => x.id === home), last = (mm.buttons ||= [])[mm.buttons.length - 1];
      const bid = uniqueId("to_" + action.split(":")[1].replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 30), mm.buttons.map((b) => b.id));
      mm.buttons.push({ id: bid, label: pr.kind === "chapters" ? t("as_btn_chapters") : linkLabel(action), ...freePlace(mm), action,
        ...(last?.size != null ? { size: last.size } : {}), ...(last?.page != null ? { page: last.page } : {}) });
      i = mm.buttons.length - 1;
    });
    select("menu", home);
    S.element = { kind: "button", i }; S.sels = [S.element]; renderMain(); renderInspector();
    return t("as_did_button", { m: home });
  },
  // the button that still needs its link: chosen, its list in Properties focused
  link: (pr) => {
    select("menu", pr.id);
    S.element = pr.element; S.sels = [S.element]; renderMain(); renderInspector();
    $("#inspector select[data-k=action]")?.focus();
    return "";
  },
  menu_key: (pr) => { commit((p) => { p.titles.find((x) => x.id === pr.title).remote_menu = pr.id; }); return t("as_did_key", { t: titleName(pr.title) }); },
  // one of the two lists of chapters kept: what led to the other leads to it
  pictures: (pr) => {
    const gone = menuGroup(pr.names);
    commit((p) => { relinkMenu(p, gone, pr.id); p.menus = p.menus.filter((m) => !gone.includes(m.id)); });
    if (S.sel.view === "menu" && gone.includes(S.sel.id)) select("menu", pr.id);
    return t("as_did_pictures", { m: pr.names });
  },
  names: (pr) => {
    const gone = menuGroup(pr.id);
    commit((p) => { relinkMenu(p, gone, pr.names); delete p.titles.find((x) => x.id === pr.title).auto_chapter_menu; });
    if (S.sel.view === "menu" && gone.includes(S.sel.id)) select("menu", pr.names);
    return t("as_did_names", { m: pr.names });
  },
  // each black picture moved to the first bright one in its chapter (§464)
  brighten: async (pr) => {
    const dir = S.dir, found = [];
    for (const x of pr.shots) {
      const ti = P().titles.find((y) => y.id === x.title), all = ti && chapterEntries(ti);
      if (!all?.[x.i]) continue;
      const at = await brighterAt(ti, x.at, chapterShot(ti, x.i, all).next - 0.1, () => S.dir === dir);
      if (S.dir !== dir) return "";
      if (at != null) found.push({ title: x.title, i: x.i, time: all[x.i].time, at });
    }
    if (found.length) commit((p) => {
      for (const ti of p.titles) {
        const list = chapterEntries(ti);
        let some = false;
        // (one given a picture, moved or deleted meanwhile is left)
        for (const x of found) {
          const c = x.title === ti.id && list.find((y) => Math.abs(y.time - x.time) < 0.0005);
          if (c && c.poster == null) { c.poster = x.at; some = true; }
        }
        if (some) setChapters(ti, list);
      }
    });
    // (nothing bright in the rest: not asked again)
    const rest = pr.shots.filter((x) => !found.some((y) => y.title === x.title && y.i === x.i));
    if (rest.length) leaveAsIs({ leave: pr.leave, sig: shotsSig(rest) });
    return found.length ? t("as_did_brighten", { n: found.length }) : t("as_no_bright");
  },
  // the buttons of a chapter menu made ordinary menus, as the chapters are now (§464)
  refresh: async (pr) => {
    const dir = S.dir, labels = [];
    for (const x of pr.stale.filter((y) => y.label)) {
      const b = P().menus.find((m) => m.id === x.menu)?.buttons?.find((y) => y.id === x.button), c = chapterEntries(P().titles.find((y) => y.id === x.title) || {})[x.i];
      if (!b || !c) continue;
      try {
        const got = await api("/api/chapter_rename", { method: "POST", body: { project: P(), title: x.title, chapter: x.i + 1, old: oneLine(b.label), name: c.name, ...(c.broken ? { broken: c.broken } : {}) } });
        labels.push(...got.labels.filter((l) => l.menu === x.menu && l.button === x.button));
      } catch (e) { alert(errText(e)); return ""; }
      if (S.dir !== dir) return "";
    }
    commit((p) => {
      const on = (x) => (p.menus || []).find((m) => m.id === x.menu)?.buttons?.find((b) => b.id === x.button);
      for (const l of labels) if (on(l)) on(l).label = l.label;
      for (const x of pr.stale) {
        const b = x.time && on(x), c = b?.thumbnail && chapterEntries(p.titles.find((y) => y.id === x.title) || {})[x.i];
        if (c && c.poster != null) b.thumbnail.time = c.poster;
      }
    });
    return t("as_did_refresh", { n: pr.stale.length });
  },
  leave: (pr) => { leaveAsIs(pr); return ""; },
  drop: (pr) => {
    const gone = menuGroup(pr.id);
    commit((p) => {
      if (pr.kind === "chapters") delete p.titles.find((x) => x.id === pr.title).auto_chapter_menu;
      else p.menus = p.menus.filter((m) => !gone.includes(m.id));
      dropRefs(p, new Set(gone.map((x) => `menu:${x}`)), null);
    });
    if (S.sel.view === "menu" && gone.includes(S.sel.id)) select("disc");
    return t("as_did_drop", { m: pr.label });
  },
};
const shotsSig = (shots) => JSON.stringify(shots.map((x) => [x.title, x.at]));
function leaveAsIs(pr) { store.set("assist_left", { ...store.get("assist_left", {}), [leftKey(pr)]: pr.sig }); }
// the numbers of chapters in a sentence: "1, 2, 3 …"
const chapterNumbers = (list) => (list.length > 6 ? t("as_and_more", { l: list.slice(0, 6).join(", "), n: list.length }) : list.join(", "));
// the graph's notes as problems: one for a menu made in pages, each with what
// repairs it; and two lists of one title's chapters, which need a choice
function assistProblems(notes, p = P()) {
  const out = [], done = new Set(), g = menuPages(p), gen = generatedMenus(p), home = homeMenu(p);
  for (const n of notes || []) {
    const [kind, ...rest] = n.path.split(":"), id = rest.join(":");
    if (n.code === "nav_menu_unreached") {
      const first = g[id] || id;
      if (done.has(first)) continue;
      // (a page nothing turns to, of a list that is reached, is said for itself)
      const all = menuGroup(first, p), lost = all.every((x) => notes.some((y) => y.code === n.code && y.path === `menu:${x}`));
      const at = lost ? first : id;
      if (lost) done.add(first);
      const auto = gen.find((x) => x.id === at), names = auto ? namesMenuOf(auto.title, p) : null;
      const pr = { kind: auto ? "chapters" : "menu", id: at, node: `menu:${at}`, action: `menu:${at}`, title: auto?.title, names, label: lost ? groupName(at) : menuName(at), warn: true };
      pr.text = t(auto ? "as_lost_chapters" : "as_lost_menu", { m: pr.label, n: all.length });
      pr.fixes = [...(home && home !== at && !full("menu_buttons", (p.menus.find((m) => m.id === home).buttons || []).length) ? ["button"] : []), ...(auto ? ["menu_key"] : []), ...(names ? ["pictures"] : []), ...(lost ? ["drop"] : [])];
      out.push(pr);
    } else if (n.level === "warning") {
      const pr = { kind, id, node: n.path, action: n.path, label: pathText(n.path), warn: true, fixes: [],
        text: errText({ ...n, params: { ...n.params, ...(n.params?.title ? { title: titleName(n.params.title) } : {}) } }) };
      if ((n.code === "nav_title_unreached" || n.code === "nav_playlist_unreached") && home) pr.fixes.push("button");
      if (n.code === "nav_title_unreached") pr.fixes.push("first", ...(mainTitle(id, p) ? ["after"] : []));
      out.push(pr);
    }
  }
  // (a button as it was added: no words of its own, and it stops the disc)
  for (const m of p.menus || []) {
    const n = (m.buttons || []).findIndex((b) => b.label === "BUTTON" && b.action === "stop" && !b.hidden);
    if (n >= 0) out.push({ kind: "menu", id: m.id, node: `menu:${m.id}`, action: `menu:${m.id}`, element: { kind: "button", i: n }, label: menuName(m.id), warn: true, text: t("as_new_button", { m: menuName(m.id) }), fixes: ["link"] });
  }
  for (const ti of p.titles || []) {
    const auto = gen.find((x) => x.title === ti.id), names = auto && namesMenuOf(ti.id, p);
    if (!names || out.some((x) => x.title === ti.id)) continue;
    out.push({ kind: "chapters", id: auto.id, node: `menu:${auto.id}`, title: ti.id, names, label: groupName(auto.id), warn: false,
      text: t("as_two_lists", { t: titleName(ti.id), a: names, b: groupName(auto.id) }), fixes: ["pictures", "names"] });
  }
  // (what the menus show of the chapters: their old words or pictures, and black ones; §464)
  const stale = staleButtons(p), dark = S.dark?.of === shotsKey(autoShots(p)) ? S.dark.list : [], more = [];
  if (stale.length) {
    const m = stale[0].menu, only = stale.every((x) => !x.label) ? "as_stale_pic" : "as_stale";
    more.push({ kind: "menu", id: m, node: `menu:${m}`, stale, leave: "stale", sig: JSON.stringify(stale.map((x) => [x.menu, x.button, chapterEntries((p.titles || []).find((y) => y.id === x.title))[x.i]])),
      text: t(only, { m: menuName(g[m] || m), n: stale.length, l: chapterNumbers([...new Set(stale.map((x) => x.i + 1))]) }), fixes: ["refresh", "leave"] });
  }
  for (const ti of p.titles || []) {
    const shots = dark.filter((x) => x.title === ti.id);
    if (shots.length) more.push({ kind: "title", id: ti.id, node: `title:${ti.id}`, shots, leave: `dark:${ti.id}`, sig: shotsSig(shots),
      text: t("as_dark", { t: titleName(ti.id), n: shots.length, l: chapterNumbers(shots.map((x) => x.i + 1)) }), fixes: ["brighten", "leave"] });
  }
  out.push(...more.filter((x) => !isLeft(x)).map((x) => ({ ...x, label: pathText(x.node), warn: true })));
  return out;
}
// what a viewer meets, in order: [{node, how}]
function assistStory(graph, p = P()) {
  const g = menuPages(p), out = [], seen = new Set();
  const next = (from, kinds) => graph.edges.find((e) => e.from === from && kinds.includes(e.kind));
  const start = graph.edges.find((e) => e.from === "fp");
  let at = start?.to, how = "in";
  while (at && out.length < 8) {
    const [kind, ...rest] = at.split(":"), id = rest.join(":"), key = kind === "menu" ? `menu:${g[id] || id}` : at;
    out.push({ node: at, how });
    if (seen.has(key)) break;
    seen.add(key);
    if (kind === "menu") {
      const m = (p.menus || []).find((x) => x.id === id), b = (m?.buttons || []).find((x) => /^(title|chapter|playlist):|^playall$/.test(x.action || "") && !x.hidden);
      const e = graph.edges.find((x) => x.from === at && x.kind === "button" && (!b || x.label === b.id) && !x.to.startsWith("menu:"));
      if (!e || seen.has(e.to)) break;
      how = b ? "press:" + (b.label || b.id) : "pick"; at = e.to;
    } else if (kind === "title" || kind === "playlist") { at = next(at, ["end"])?.to; how = "end"; }
    else break;
  }
  return out;
}
const ASSIST_SCREEN = {
  menu: [["link_button", "names_look", "chapter_menu", "menu_template", "first_play"], ["names-or-chapters", "links", "highlights"]],
  title: [["chapters_names", "chapter_here", "chapter_menu_settings", "sound_track", "subtitles"], ["chapters", "trim", "audio-subtitles"]],
  flow: [["first_play", "link_button", "open_chapter_menu", "preview"], ["flowchart", "links", "names-or-chapters"]],
  sim: [["check", "write_out", "first_play"], ["preview", "links"]],
  build: [["check", "write_out", "burn_iso", "copies"], ["build", "copies", "trouble"]],
  disc: [["dvd_or_bd", "first_play", "thumb_disc", "write_out"], ["projects", "build", "bluray"]],
};
const ASSIST_START = [["add_videos", "make_title", "slideshow", "from_template"], ["start", "assets"]];
// the help's headings, and the questions of its questions and answers: [{id, text, all}]
function helpEntries() {
  const md = HELP_CACHE[LANG === "ja" ? "ja" : "en"] || "";
  if (S.helpEntries?.md === md) return S.helpEntries.list;
  const list = [];
  let id = null;
  for (const line of md.split("\n")) {
    const h = /^#{2,3} (.*?) \{#([\w-]+)\}$/.exec(line), q = /^(?:\* )?\*\*([^*]+[?？])\*\*\s*(.*)$/.exec(line);
    if (h) { id = h[2]; list.push({ id, text: h[1], all: h[1] }); }
    else if (q && id) list.push({ id, text: q[1], all: q[1] + " " + q[2], question: true });
    else if (list.length) list[list.length - 1].all += " " + line;
  }
  S.helpEntries = { md, list: list.map((x) => ({ ...x, all: x.all.toLowerCase() })) };
  return S.helpEntries.list;
}
function assistQuestions(q) {
  const list = helpEntries(), words = q.normalize("NFKC").toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) {
    const ids = (ASSIST_SCREEN[S.sel.view] || ASSIST_START)[1];
    return ids.map((id) => list.find((x) => x.id === id && !x.question)).filter(Boolean);
  }
  const hit = list.filter((x) => words.every((w) => x.all.normalize("NFKC").includes(w)));
  const score = (x) => (words.every((w) => x.text.normalize("NFKC").toLowerCase().includes(w)) ? 0 : 2) + (x.question ? 0 : 1);
  return hit.sort((a, b) => score(a) - score(b)).slice(0, 7);
}
// the links are looked at again a moment after an edit
function assistLook() {
  if (!P() || !assistOn()) return;
  const now = JSON.stringify(S.project);
  if (S.nav?.of === now || S.navAsked === now) return;
  S.navAsked = now;
  clearTimeout(S.navTimer);
  // (no title yet: no way through the disc to ask for; §458)
  if (!(P().titles || []).length) { S.nav = { of: now, graph: null, notes: [] }; return; }
  S.navTimer = setTimeout(async () => {
    let r = null;
    try { r = await api("/api/graph", { method: "POST", body: { project: JSON.parse(now) } }); } catch (e) { /* (said by the check; asked again at the next edit) */ }
    if (S.navAsked !== now || !P()) return;
    S.nav = { of: now, graph: r?.graph || null, notes: r?.notes || [] };
    renderAssist();
  }, 500);
}
function renderAssist() {
  const box = $("#assistant");
  if (!box) return;
  box.hidden = !P() || !assistOn();
  if (box.hidden) { box.innerHTML = ""; return; }
  assistLook(); darkLook();
  const nav = S.nav, problems = nav?.graph && (P().titles || []).length ? assistProblems(nav.notes) : [];
  S.assistProblems = problems;
  const n = nextStep(), bad = problems.filter((x) => x.warn);
  // first a title to work on, then what is broken, then the next step
  const first = bad.length && !(n && n.id === "title") ? bad[0] : null;
  const said = S.assistSaid && S.assistSaid.of === JSON.stringify(S.project) ? S.assistSaid.text : "";
  const fixes = (pr, i) => pr.fixes.map((f, k) => `<button class="small${k ? "" : " primary"}" data-fix="${i}:${f}" title="${esc(t("as_tip_" + f, { m: homeMenu() || "", t: pr.title ? titleName(pr.title) : pr.kind === "title" ? titleName(pr.id) : "", x: f === "after" ? titleName(mainTitle(pr.id)) : "", n: pr.names || "" }))}">${esc(t("as_fix_" + f, { m: homeMenu() || "", x: f === "after" ? titleName(mainTitle(pr.id)) : "" }))}</button>`).join("");
  const tip = nextStepHtml();
  const line = S.assistBusy ? `<span class="as-text" role="status">${esc(S.assistBusy)}</span>` : said ? `<span class="as-text ok" role="status">✓ ${esc(said)}</span><button class="small" data-as="undo">${esc(t("cmd_undo"))}</button>`
    : first ? `<span class="as-text"><b class="warn">⚠</b> ${esc(first.text)}</span>${fixes(first, 0)}${bad.length > 1 ? `<span class="hint">${esc(t("as_more_problems", { n: bad.length - 1 }))}</span>` : ""}`
      : tip || `<span class="as-text">${esc(t("as_ready"))}</span>`;
  const open = !!S.assistOpen;
  box.innerHTML = `<div class="as-line"><span class="as-name">${esc(t("as_name"))}</span>${line}<span class="spacer"></span>
      <button class="small" data-as="more" aria-expanded="${open}" aria-controls="as-panel">${esc(t(open ? "as_less" : "as_more"))} ${open ? "▴" : "▾"}</button>
      <button class="small next-x" data-as="off" title="${esc(t("as_off"))}" aria-label="${esc(t("as_off"))}">×</button></div>
    ${open ? assistPanel(problems, fixes) : ""}`;
  bindNextStep(box);
  box.querySelectorAll("[data-fix]").forEach((b) => (b.onclick = async () => {
    if (S.assistBusy) return;
    const [i, f] = b.dataset.fix.split(":");
    let text = ASSIST_FIX[f](S.assistProblems[Number(i)]);
    if (text instanceof Promise) {
      S.assistBusy = t("as_busy"); renderAssist();
      try { text = await text; } finally { S.assistBusy = null; }
    }
    S.assistSaid = { of: JSON.stringify(S.project), text };
    renderAssist();
  }));
  box.querySelectorAll("[data-as]").forEach((b) => (b.onclick = async () => {
    const what = b.dataset.as;
    if (what === "undo") { S.assistSaid = null; undo(); return; }
    if (what === "off") { store.set("assistant", false); renderAssist(); renderSidebar(); return; }
    if (what === "flow") { S.assistOpen = false; WS("flow")(); renderAssist(); return; }
    S.assistOpen = !S.assistOpen;
    if (S.assistOpen) await loadHelp().catch(() => {});
    renderAssist();
    if (S.assistOpen) $("#as-q")?.focus();
  }));
  if (!open) return;
  box.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); S.assistOpen = false; renderAssist(); $("#assistant [data-as=more]").focus(); } };
  box.querySelectorAll("[data-guide]").forEach((b) => (b.onclick = () => { S.assistOpen = false; renderAssist(); guideGo(b.dataset.guide, GUIDE.find((g) => g.id === b.dataset.guide).go); }));
  box.querySelectorAll("[data-node]").forEach((b) => (b.onclick = () => { const [k, ...r] = b.dataset.node.split(":"); if (LISTS[k]) select(k, r.join(":")); }));
  const list = () => {
    const q = $("#as-q").value, hits = assistQuestions(q);
    S.assistQ = q;
    $("#as-hits").innerHTML = hits.length ? hits.map((x) => `<li><button class="linky" data-topic="${x.id}">${esc(x.text)}</button></li>`).join("") : `<li class="hint">${esc(t("help_none"))}</li>`;
    box.querySelectorAll("[data-topic]").forEach((b) => (b.onclick = () => openHelp(b.dataset.topic)));
  };
  $("#as-q").oninput = list;
  list();
}
function assistPanel(problems, fixes) {
  const story = S.nav?.graph ? assistStory(S.nav.graph) : [], nodes = Object.fromEntries((S.nav?.graph?.nodes || []).map((n) => [n.id, n]));
  const nameOf = (id) => { const [k, ...r] = id.split(":"), x = r.join(":"); return k === "menu" ? (menuPages()[x] ? groupName(menuPages()[x]) : menuName(x)) : k === "title" ? titleName(x) : k === "stop" ? t("stop_node") : k === "lastmenu" ? t("last_menu") : k === "playall" ? t("play_all") : nodes[id]?.label || x; };
  const howText = (h) => (h.startsWith("press:") ? t("as_how_press", { b: h.slice(6) }) : t("as_how_" + h)) + t("as_colon");
  // (a menu left alone goes on by itself: said under it; §458)
  const idleOf = (node) => {
    const e = (S.nav?.graph?.edges || []).find((x) => x.from === node && x.kind === "timeout");
    return e ? ` <span class="as-how">${esc(t("as_idle", { x: e.to === "stop" ? t("stop_node") : nameOf(e.to) }))}</span>` : "";
  };
  const tasks = (ASSIST_SCREEN[S.sel.view] || ASSIST_START)[0];
  return `<div class="as-panel" id="as-panel">
    <section><h3>${esc(t("as_story"))}</h3>
      <ol class="as-story">${story.map((s) => `<li><span class="as-how">${esc(howText(s.how))}</span> <button class="linky" data-node="${esc(s.node)}">${esc(nameOf(s.node))}</button>${idleOf(s.node)}</li>`).join("")}</ol>
      ${problems.length ? `<ul class="as-problems">${problems.map((pr, i) => `<li><p>${pr.warn ? '<b class="warn">⚠</b> ' : ""}${esc(pr.text)}</p><div class="as-fixes">${fixes(pr, i)}<button class="small" data-node="${esc(pr.node)}">${esc(t("as_see"))}</button></div></li>`).join("")}</ul>` : `<p class="ok">✓ ${esc(t("nav_ok"))}</p>`}
      <button class="small" data-as="flow">${esc(t("as_flow"))}</button></section>
    <section><h3>${esc(t("as_tasks"))}</h3>
      <ul class="as-tasks">${tasks.map((id) => `<li><button class="linky" data-guide="${id}">${esc(t("gd_" + id))}</button></li>`).join("")}</ul></section>
    <section><h3>${esc(t("as_ask"))}</h3>
      <input id="as-q" type="search" value="${esc(S.assistQ || "")}" placeholder="${esc(t("help_search"))}" aria-label="${esc(t("help_search"))}">
      <ul class="as-tasks" id="as-hits"></ul></section></div>`;
}
// Help > What do you want to do? (DECISIONS §318): a task picked takes the
// person to where it is done: a dialog opened (`cmd`, a command of the menu
// bar), a setting shown and lit (`at`, after `need` chose what it belongs to:
// a title, a recording, a menu's button, the disc), or the chart for writing
// out the disc. One table; tests/test_guide_318.py runs every entry in the
// app and fails when its command, setting or dialog part is gone, so a
// moved or renamed setting cannot leave a stale entry. Each entry's words
// are gd_<id>; where it lands is said from the app's own labels: the menu
// path of its command, then `where` (label keys).
const GUIDE = [
  { id: "add_videos", group: "start", go: { cmd: "import_files" } },
  { id: "make_title", group: "start", go: { cmd: "new_timeline" } },
  { id: "slideshow", group: "start", go: { cmd: "new_slideshow" } },
  { id: "dvd_or_bd", group: "start", go: { view: "disc", at: "#inspector select[data-k=format]", where: ["properties", "prop_disc", "authoring_mode"] } },
  { id: "from_template", group: "start", go: { cmd: "new_project", where: ["np_template"] } },
  { id: "save_template", group: "start", go: { cmd: "save_project_template" } },
  { id: "import_template", group: "start", go: { cmd: "import_template" } },
  { id: "after_end", group: "menus", go: { need: "title", at: "#inspector select[data-k=end_action]", where: ["properties", "prop_title", "end_action"] } },
  { id: "chapter_here", group: "chapters", go: { need: "recording", at: "#add-ch", where: ["prop_title", "add_chapter"] } },
  { id: "chapters_names", group: "chapters", go: { need: "recording", cmd: "chapters_list", at: "#nl-names" } },
  { id: "chapters_jingle", group: "chapters", go: { need: "recording", cmd: "chapters_list", set: [["#nl-by", "marker"]], at: "#nl-marker", where: ["nl_by"] } },
  { id: "chapters_scenes", group: "chapters", go: { need: "recording", cmd: "chapters_scenes" } },
  { id: "chapters_interval", group: "chapters", go: { need: "recording", cmd: "chapters_interval" } },
  { id: "new_menu", group: "menus", go: { cmd: "new_menu" } },
  { id: "chapter_menu", group: "menus", go: { cmd: "chapter_index" } },
  { id: "chapter_menu_settings", group: "menus", go: { need: "title", at: "#cm-head", where: ["properties", "prop_title", "chapter_menu"] } },
  { id: "chapters_per_page", group: "menus", go: { need: "title", at: "[data-cmn=chapters_per_page]", where: ["properties", "prop_title", "chapter_menu", "cm_per_page"] } },
  { id: "thumb_disc", group: "menus", go: { view: "disc", at: "#inspector input[data-k=thumbnail_offset]", where: ["properties", "prop_disc", "thumb_offset"] } },
  { id: "thumb_title", group: "menus", go: { need: "title", at: "[data-cmf=thumbnail_offset]", where: ["properties", "prop_title", "chapter_menu", "thumb_offset"] } },
  { id: "open_chapter_menu", group: "menus", go: { need: "chapter_menu", where: ["properties", "prop_title", "chapter_menu", "cm_open"] } },
  { id: "names_look", group: "menus", go: { need: "recording", cmd: "chapters_list", open: "#nl-look", at: "#nl-look", where: ["nl_look"] } },
  { id: "link_button", group: "menus", go: { need: "button", at: "#inspector select[data-k=action]", where: ["properties", "action"] } },
  { id: "first_play", group: "menus", go: { view: "disc", at: "#inspector select[data-k=first_play]", where: ["properties", "prop_disc", "first_play"] } },
  { id: "menu_template", group: "menus", go: { cmd: "win_library", at: "#library" } },
  { id: "sound_track", group: "sound", go: { need: "title", at: "#add-track", where: ["properties", "prop_title", "audio_tracks", "add_track"] } },
  { id: "subtitles", group: "sound", go: { need: "title", at: "#add-sub", where: ["properties", "prop_title", "subtitles", "add_sub"] } },
  { id: "preview", group: "write", go: { cmd: "preview" } },
  { id: "check", group: "write", go: { cmd: "check" } },
  { id: "write_out", group: "write", go: { chart: true } },
  { id: "burn_iso", group: "write", go: { cmd: "burn_image", at: "#fb-list" } },
  { id: "copies", group: "write", go: { cmd: "burn_image", burnAuto: true, at: "#fb-list", where: ["bi_copies"] } },
];
// The chart for writing out the disc: what to make, then how, then where the
// app takes you (`go`: the Build panel with the format and output chosen, the
// Burn disc image dialog, or the help). A leaf's words are the app's labels.
const GUIDE_BUILD = (f, kind) => ({ build: [f, kind], at: kind ? `input[name=kind][value=${kind}]` : "#bformat",
  where: ["build", f === "dvd" ? "format_dvd" : "format_bluray", kind === "iso" ? "build_iso" : kind === "disc" ? (f === "dvd" ? "build_disc" : "build_bd_disc") : f === "dvd" ? "build_folder" : "build_bdmv"] });
const GUIDE_BURN = (auto) => ({ cmd: "burn_image", burnAuto: auto, at: "#fb-list", where: auto ? ["bi_copies"] : [] });
const GUIDE_DISC = (f) => ({ id: f, label: f === "dvd" ? "format_dvd" : "format_bluray", kids: [
  { id: `${f}_iso`, label: "build_iso", kids: [{ id: `${f}_iso_go`, go: GUIDE_BUILD(f, "iso") }] },
  { id: `${f}_folder`, label: f === "dvd" ? "build_folder" : "build_bdmv", kids: [{ id: `${f}_folder_go`, go: GUIDE_BUILD(f, "folder") }] },
  { id: `${f}_disc`, label: "gd_burn_now", kids: [{ id: `${f}_disc_go`, go: GUIDE_BUILD(f, "disc") }] },
  { id: `${f}_copies`, label: "gd_copies", kids: [{ id: `${f}_copies_go`, step: 1, go: GUIDE_BUILD(f, "iso"), kids: [{ id: `${f}_copies_burn`, step: 2, go: GUIDE_BURN(true) }] }] }] });
const GUIDE_CHART = { id: "out", label: "gd_out", kids: [
  GUIDE_DISC("dvd"), GUIDE_DISC("bluray"),
  { id: "web", label: "format_web", kids: [{ id: "web_folder", label: "gd_web_folder", kids: [{ id: "web_go", go: { build: ["web", null], at: "#bformat", where: ["build", "format_web"] } }] }] },
  { id: "mp4", label: "format_mp4", kids: [
    { id: "mp4_titles", label: "mp4_titles", kids: [{ id: "mp4_titles_go", go: { build: ["mp4", null], joined: false, at: "input[name=mp4kind][value=titles]", where: ["build", "format_mp4", "mp4_titles"] } }] },
    { id: "mp4_joined", label: "mp4_joined", kids: [{ id: "mp4_joined_go", go: { build: ["mp4", null], joined: true, at: "input[name=mp4kind][value=joined]", where: ["build", "format_mp4", "mp4_joined"] } }] }] },
  { id: "avchd", label: "gd_avchd", kids: [{ id: "avchd_card", label: "gd_avchd_card", kids: [{ id: "avchd_go", go: { manual: "avchd" } }] }] },
  { id: "iso", label: "gd_have_iso", kids: [
    { id: "iso_one", label: "gd_one_disc", kids: [{ id: "iso_one_go", go: GUIDE_BURN(false) }] },
    { id: "iso_copies", label: "gd_copies", kids: [{ id: "iso_copies_go", go: GUIDE_BURN(true) }] }] }] };
// a label without the words in brackets after it ("DVD disc (the image, then burned)")
const gdShort = (k) => t(k).replace(/\s*[(（]([^()（）]*)[)）]\s*$/, (m, x) => (/\s/.test(x) || x.length > 5 ? "" : m));
// the menu path of a command, as the menu bar shows it
function gdMenuPath(id, items = MENUBAR, path = []) {
  for (const x of items) {
    if (x === id) return [...path, t("cmd_" + id)];
    if (Array.isArray(x)) {
      const [label, sub] = x;
      const r = Array.isArray(sub) ? gdMenuPath(id, sub, [...path, t(label)]) : null;
      if (r) return r;
    }
  }
  return null;
}
function gdWhere(go) {
  if (go.chart) return t("gd_tab_chart");
  if (go.manual) return `${t("cmd_help")} › ${helpTitleOf(go.manual)}`;
  const parts = [...(go.cmd ? gdMenuPath(go.cmd) || [t("cmd_" + go.cmd)] : []), ...(go.where || []).map(gdShort)];
  const key = go.cmd && COMMANDS[go.cmd].key ? ` (${keyLabel(COMMANDS[go.cmd].key)})` : "";
  return parts.join(" › ") + key;
}
const helpTitleOf = (id) => {
  const m = (HELP_CACHE[LANG === "ja" ? "ja" : "en"] || "").match(new RegExp(`^#{2,3} (.*?) \\{#${id}\\}$`, "m"));
  return m ? m[1] : id;
};
// what an entry needs, chosen: the title open, else the last one, else the first that fits
function gdNeed(need) {
  if (!need) return null;
  if (!P()) return "why_no_project";
  if (need === "button") {
    const fits = (m) => m && (m.buttons || []).length > 0;
    const m = [curMenu && S.sel.view === "menu" ? curMenu() : null, (P().menus || []).find((x) => x.id === S.lastMenu), ...(P().menus || [])].find(fits);
    if (!m) return "gd_need_button";
    const i = S.sel.view === "menu" && S.sel.id === m.id && S.element?.kind === "button" ? S.element.i : 0;
    select("menu", m.id);
    S.element = { kind: "button", i }; S.sels = [S.element]; renderMain(); renderInspector();
    return null;
  }
  const ts = P().titles || [];
  const fits = need === "recording" ? (x) => x && !!x.source && !x.clips && !x.slideshow && !isSlot(x)
    : need === "chapter_menu" ? (x) => x && !!x.auto_chapter_menu && generatedMenus().some((g) => g.title === x.id) : (x) => !!x;
  const ti = [S.sel.view === "title" ? curTitle() : null, ts.find((x) => x.id === S.lastTitle), ...ts].find(fits);
  if (!ti) return need === "recording" ? (ts.length ? "gd_need_recording" : "why_no_titles") : need === "chapter_menu" ? "gd_need_chapter_menu" : "why_no_titles";
  if (need === "chapter_menu") select("menu", generatedMenus().find((g) => g.title === ti.id).id);
  else if (!(S.sel.view === "title" && S.sel.id === ti.id)) select("title", ti.id);
  return null;
}
// go where an entry (or a leaf of the chart) points; S.guideLanded says
// where it landed, for the tests
async function guideGo(id, go) {
  S.guideLanded = { id, ok: false };
  if (go.chart) { await guideBox("chart"); S.guideLanded.ok = !!$("#gd-chart"); return; }
  if (go.manual) { await openHelp(go.manual); S.guideLanded.ok = !!$(`#help-${CSS.escape(go.manual)}`); return; }
  const why = gdNeed(go.need) || (go.view && !P() ? "why_no_project" : null);
  if (why) { guideSay(t(why)); return; }
  closeModal();
  if (go.view) { if (S.leftTab === "build") S.leftTab = "project"; select(go.view); }
  if (go.build) {
    const [f, kind] = go.build;
    if (!P()) { guideSay(t("why_no_project")); return; }
    if (f === "mp4") S.mp4Joined = !!go.joined;
    buildAs(f, kind || S.buildKind || "iso");
  }
  if (go.cmd) {
    if (go.burnAuto !== undefined) { S.burnAuto = go.burnAuto; if (go.burnAuto) S.burnTest = false; }
    const started = startCommand(go.cmd, "menu");
    if (!started) {
      const c = COMMANDS[go.cmd], k = c.why ? c.why() : null;
      guideBox(null, t(k || (P() ? "gd_not_now" : "why_no_project"), {}) + " " + gdWhere(go));
      return;
    }
    // (a command that asks the server first, as New menu does for its
    // templates, opens its dialog a moment later: landed once it is open, up
    // to 3 s, so that it is not drawn over what is opened next)
    if (!go.at && started.ran instanceof Promise)
      await Promise.race([started.ran.catch(() => {}), new Promise((r) => setTimeout(r, 3000))]);
  }
  if (!go.at) { S.guideLanded.ok = go.need === "chapter_menu" ? S.sel.view === "menu" : true; return; }
  // (a dialog may be drawn a moment later: wait for its part up to 3 s)
  let el = null;
  for (let i = 0; i < 60 && !(el = document.querySelector(go.at)); i++) await new Promise((r) => setTimeout(r, 50));
  if (!el) return;
  for (const [sel, v] of go.set || []) {
    const f = document.querySelector(sel);
    if (f && f.value !== v) { f.value = v; f.dispatchEvent(new Event("change", { bubbles: true })); }
  }
  el = document.querySelector(go.at) || el;
  if (go.open) { const d = document.querySelector(go.open); if (d && !d.open) d.open = true; }
  guideFlash(el, go.at);
  S.guideLanded.ok = true;
}
// the part the person was taken to: in view and lit for a moment (lit again
// when its panel is drawn anew meanwhile, as the Build panel is when the
// list of writers comes in)
function guideFlash(el, sel) {
  const boxOf = (x) => x.closest("label.field, div.field, .frow") || x;
  const box = boxOf(el), until = Date.now() + 2400;
  box.scrollIntoView({ block: "center" });
  box.classList.remove("guide-flash"); void box.offsetWidth; box.classList.add("guide-flash");
  if (el.matches("input, select, textarea, button, summary") && !el.disabled) el.focus({ preventScroll: true });
  clearInterval(S.guideFlashTimer); S.guideFlashWatch?.disconnect();
  const relight = () => {
    const now = document.querySelector(sel), b = now && boxOf(now);
    if (Date.now() > until) { clearInterval(S.guideFlashTimer); S.guideFlashWatch?.disconnect(); document.querySelectorAll(".guide-flash").forEach((x) => x.classList.remove("guide-flash")); return; }
    if (b && !b.classList.contains("guide-flash")) b.classList.add("guide-flash");
  };
  S.guideFlashTimer = setInterval(relight, 100);
  // (lit again in the same turn as the redraw, so it is never seen unlit)
  S.guideFlashWatch = new MutationObserver(relight);
  S.guideFlashWatch.observe(document.body, { childList: true, subtree: true });
}
function guideSay(text) {
  const p = $("#gd-said");
  if (p) { p.textContent = text; p.hidden = false; } else guideBox(null, text);
}
const GUIDE_GROUPS = ["start", "chapters", "menus", "sound", "write"];
async function guideBox(tab, said) {
  const late = dialogLate();
  // (the help's own titles are read for the entries that open it)
  const lang = LANG === "ja" ? "ja" : "en";
  await loadHelp().catch(() => { /* (its id then) */ });
  if (late()) return;
  tab = tab || S.guideTab || "tasks";
  S.guideTab = tab;
  const entry = (g) => `<li><button class="gd-task" data-guide="${g.id}"><span class="gd-what">${esc(t("gd_" + g.id))}</span>
    <span class="gd-where">→ ${esc(gdWhere(g.go))}</span></button></li>`;
  openModal(`<div class="guide" id="guide">
    <div class="gd-head"><h2>${esc(t("cmd_guide"))}</h2><div class="tabs gd-tabs" role="tablist">
      ${[["tasks", "gd_tab_tasks"], ["chart", "gd_tab_chart"]].map(([k, l]) => `<button class="tab ${tab === k ? "active" : ""}" role="tab" aria-selected="${tab === k}" data-gdtab="${k}">${esc(t(l))}</button>`).join("")}</div>
      ${tab === "tasks" ? `<input id="gd-search" type="search" placeholder="${esc(t("help_search"))}" aria-label="${esc(t("help_search"))}">` : ""}</div>
    <p class="hint warn" id="gd-said" ${said ? "" : "hidden"}>${esc(said || "")}</p>
    ${tab === "tasks" ? `<div class="gd-body" id="gd-tasks"><p class="hint">${esc(t("gd_tasks_hint"))}</p>
      ${GUIDE_GROUPS.map((k) => `<section class="gd-group" data-group="${k}"><h3>${esc(t("gd_group_" + k))}</h3><ul>${GUIDE.filter((g) => g.group === k).map(entry).join("")}</ul></section>`).join("")}
      <p class="help-none" hidden>${esc(t("help_none"))}</p></div>`
    : `<div class="gd-body"><p class="hint">${esc(t("gd_chart_hint"))}</p><div class="gd-chart-wrap"><div class="gd-chart" id="gd-chart">${guideChartHtml()}</div></div></div>`}
  </div>`, "help-card");
  const root = $("#guide");
  root.querySelectorAll("[data-gdtab]").forEach((b) => (b.onclick = () => guideBox(b.dataset.gdtab)));
  root.querySelectorAll("[data-guide]").forEach((b) => (b.onclick = () => guideGo(b.dataset.guide, GUIDE.find((g) => g.id === b.dataset.guide).go)));
  if (tab === "tasks") {
    $("#gd-search").oninput = (e) => {
      const q = e.target.value.trim().toLowerCase();
      let shown = 0;
      root.querySelectorAll(".gd-task").forEach((b) => { const hit = !q || b.textContent.toLowerCase().includes(q); b.parentElement.hidden = !hit; shown += hit; });
      root.querySelectorAll(".gd-group").forEach((s) => (s.hidden = !s.querySelector("li:not([hidden])")));
      root.querySelector(".help-none").hidden = shown > 0;
    };
    $("#gd-search").focus({ preventScroll: true });
  } else bindGuideChart(root);
}
// the chart as a grid: a node in the column of its depth, across the rows of
// its leaves; the arrows drawn over it in SVG once the boxes are placed
function guideNodes(n, depth = 0, row = 1, out = []) {
  const kids = n.kids || [];
  let span = 0;
  for (const k of kids) span += guideNodes(k, depth + 1, row + span, out).span;
  span = Math.max(1, span);
  out.push({ n, depth, row, span });
  return Object.assign(out, { span });
}
function gdNodeText(n) {
  if (!n.go) return esc(gdShort(n.label));
  const step = n.step ? `<span class="gd-step">${n.step}</span>` : "";
  return `${step}${esc(gdWhere(n.go))}`;
}
function guideChartHtml() {
  const all = guideNodes(GUIDE_CHART), parent = {};
  const walk = (n) => (n.kids || []).forEach((k) => { parent[k.id] = n.id; walk(k); });
  walk(GUIDE_CHART);
  const cols = Math.max(...all.map((x) => x.depth)) + 1;
  return `<div class="gd-grid" style="grid-template-columns:repeat(${cols}, minmax(140px, 1fr))">${all.sort((a, b) => a.row - b.row || a.depth - b.depth).map(({ n, depth, row, span }) =>
    `<button class="gd-node${n.go ? " gd-go" : ""}${depth ? "" : " gd-root"}" data-chart="${n.id}" ${parent[n.id] ? `data-parent="${parent[n.id]}"` : ""}
      style="grid-column:${depth + 1};grid-row:${row} / span ${span}">${gdNodeText(n)}</button>`).join("")}</div>
    <svg class="gd-lines" aria-hidden="true"><defs><marker id="gd-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path class="gd-arrow" d="M0,0 L8,4 L0,8 z"/></marker></defs></svg>`;
}
function bindGuideChart(root) {
  const chart = $("#gd-chart"), svg = chart.querySelector(".gd-lines");
  const draw = () => {
    if (!chart.isConnected) { ro.disconnect(); return; }
    const box = chart.getBoundingClientRect();
    svg.setAttribute("width", chart.scrollWidth); svg.setAttribute("height", chart.scrollHeight);
    const paths = [...chart.querySelectorAll("[data-parent]")].map((b) => {
      const p = chart.querySelector(`[data-chart="${b.dataset.parent}"]`), a = p.getBoundingClientRect(), c = b.getBoundingClientRect();
      const x1 = a.right - box.left, y1 = a.top + a.height / 2 - box.top, x2 = c.left - box.left - 2, y2 = c.top + c.height / 2 - box.top, mx = (x1 + x2) / 2;
      return `<path class="gd-line" data-to="${b.dataset.chart}" d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" marker-end="url(#gd-arrow)"/>`;
    }).join("");
    svg.querySelectorAll(".gd-line").forEach((x) => x.remove());
    svg.insertAdjacentHTML("beforeend", paths);
    mark();
  };
  // a box chosen: its way from the start and what follows it stand out
  let picked = null;
  const ids = (id) => { const out = new Set(); let x = id; while (x) { out.add(x); x = chart.querySelector(`[data-chart="${x}"]`)?.dataset.parent; } return out; };
  const below = (id) => { const out = new Set([id]); let more = true; while (more) { more = false; chart.querySelectorAll("[data-parent]").forEach((b) => { if (out.has(b.dataset.parent) && !out.has(b.dataset.chart)) { out.add(b.dataset.chart); more = true; } }); } return out; };
  const mark = () => {
    const on = picked ? new Set([...ids(picked), ...below(picked)]) : null;
    chart.querySelectorAll("[data-chart]").forEach((b) => { b.classList.toggle("gd-off", !!on && !on.has(b.dataset.chart)); b.classList.toggle("gd-on", b.dataset.chart === picked); b.setAttribute("aria-pressed", String(b.dataset.chart === picked)); });
    svg.querySelectorAll(".gd-line").forEach((l) => l.classList.toggle("gd-off", !!on && !on.has(l.dataset.to)));
  };
  const find = (id, n = GUIDE_CHART) => (n.id === id ? n : (n.kids || []).map((k) => find(id, k)).find(Boolean));
  chart.querySelectorAll("[data-chart]").forEach((b) => (b.onclick = () => {
    const n = find(b.dataset.chart);
    if (n.go) guideGo(n.id, n.go);
    else { picked = picked === n.id || !n.kids ? null : n.id; mark(); }
  }));
  const ro = new ResizeObserver(draw);
  ro.observe(chart);
  draw();
}
// the page's copy / cut / paste events (the Mac app's Edit menu sends these):
// objects and project items when no text is being edited
// (Cmd/Ctrl+C, X and V come this way too, so the system clipboard is at hand: §205)
for (const type of ["copy", "cut", "paste"]) {
  document.addEventListener(type, (e) => {
    if (!P() || textField() || (type !== "paste" && String(window.getSelection?.() || ""))) return;
    if (type === "paste") {
      const pl = foreignPayload(e.clipboardData?.getData("text/plain"));
      if (pl) { e.preventDefault(); pasteForeign(pl); return; }
    }
    if (!runCommand(type, "event")) return;
    e.preventDefault();
    if (type !== "paste" && S.clipText) e.clipboardData?.setData("text/plain", S.clipText);
  });
}
// File > Revert to a saved version: the server keeps the project file as it
// was before a save, every few minutes (.oncemore-backup/); going back is one
// more edit, so Undo returns to where you were
async function backupsBox() {
  const late = dialogLate();
  let r;
  try { r = await api("/api/backups"); } catch (e) { alert(errText(e)); return; }
  if (late()) return;
  const when = (s) => new Date(s * 1000).toLocaleString(LANG === "ja" ? "ja-JP" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
  openModal(`<h2>${t("cmd_revert_backup")}</h2><div class="hint">${esc(t("backups_hint", { m: Math.round(r.every / 60) }))}</div>
    ${r.backups.length ? `<table class="shortcuts backups">${r.backups.map((b) => `<tr><td>${esc(when(b.time))}</td>
      <td class="hint">${esc(t("backup_counts", { t: b.titles, m: b.menus }))}</td><td class="mono">${esc(fmtBytes(b.bytes))}</td>
      <td><button class="small" data-backup="${esc(b.name)}">${t("revert")}</button></td></tr>`).join("")}</table>`
      : `<p class="hint">${esc(t("no_backups"))}</p>`}`);
  document.querySelectorAll("[data-backup]").forEach((b) => (b.onclick = async () => {
    if (!confirm(t("confirm_revert"))) return;
    try {
      const { project } = await api("/api/backup?" + new URLSearchParams({ name: b.dataset.backup }));
      S.undo.push(JSON.stringify(S.project)); S.redo = [];
      S.project = project; S.preview = null; S.probes = {};
      closeModal(); scheduleSave();
      const first = P().menus?.[0];
      select(first ? "menu" : "disc", first?.id);
      refreshEncodeStatus();
    } catch (err) { alert(errText(err)); }
  }));
}
// Menu > Save menu as template: the menu and copies of its files go to the
// template library (for every project); the Library lists them
function saveTemplateBox() {
  const menu = curMenu();
  if (!menu) return;
  openModal(`<h2>${t("cmd_save_template")}</h2>
    <label class="field"><span>${t("name")}</span><input id="tpl-name" value="${esc(menu.id)}"></label>
    <div class="hint">${esc(t("utpl_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="tpl-ok" class="primary">OK</button></div>`);
  $("#tpl-name").select();
  $("#tpl-ok").onclick = async () => {
    try {
      const r = await api("/api/save_template", { method: "POST", body: { menu, name: $("#tpl-name").value } });
      S.userTemplates = r.templates;
      openModal(`<h2>${t("cmd_save_template")}</h2><p>${esc(t("utpl_saved", { n: $("#tpl-name")?.value || menu.id }))}</p>`);
      S.rightTab = "library"; renderLayers();
    } catch (err) { alert(errText(err)); }
  };
}
// File > Save project as template (§184): the project's shape, without its
// recordings, in the template library; File > New project starts from it
function saveProjectTemplateBox() {
  openModal(`<h2>${t("cmd_save_project_template").replace(/…$/, "")}</h2>
    <label class="field"><span>${t("name")}</span><input id="ptpl-name" value="${esc(P().disc.label || "")}"></label>
    <div class="hint">${esc(t("ptpl_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="ptpl-ok" class="primary">OK</button></div>`);
  $("#ptpl-name").select();
  $("#ptpl-ok").onclick = async () => {
    const name = $("#ptpl-name").value;
    try {
      const r = await api("/api/save_project_template", { method: "POST", body: { name, project: S.project } });
      S.projectTemplates = r.templates;
      openModal(`<h2>${t("cmd_save_project_template").replace(/…$/, "")}</h2><p>${esc(t("ptpl_saved", { n: name.trim() || P().disc.label }))}</p>`);
      if ((S.rightTab || "layers") === "library") renderLibrary();
    } catch (err) { alert(errText(err)); }
  };
}
// File > Import from template (§184): parts of a project template into this
// project; what it adds and renames is shown before OK, and it is one undo step
async function importTemplateBox() {
  const late = dialogLate();
  let list = [];
  try { list = (await api("/api/project_templates")).templates; } catch (e) { alert(errText(e)); return; }
  if (late()) return;
  if (!list.length) return alert(t("imp_none"));
  openModal(`<h2>${t("cmd_import_template").replace(/…$/, "")}</h2>
    <label class="field"><span>${t("imp_template")}</span><select id="imp-tpl">${list.map((x) => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("")}</select></label>
    <div class="field"><span>${t("imp_bring")}</span><div>
      <label><input type="checkbox" id="imp-menus" checked> ${esc(t("imp_menus"))}</label><br>
      <label><input type="checkbox" id="imp-disc"> ${esc(t("imp_disc"))}</label><br>
      <label><input type="checkbox" id="imp-titles"> ${esc(t("imp_titles"))}</label></div></div>
    <div id="imp-what" class="imp-what"></div>
    <div class="hint">${esc(t("imp_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="imp-ok" class="primary" disabled>OK</button></div>`);
  const body = (write) => ({ template: $("#imp-tpl").value, project: S.project, menus: $("#imp-menus").checked,
    disc: $("#imp-disc").checked, titles: $("#imp-titles").checked, write });
  const what = $("#imp-what"), gone = () => !what.isConnected;      // (closed, or another dialog is there; §462)
  let turn = 0;
  const show = async () => {
    const mine = ++turn;
    $("#imp-ok").disabled = true;
    let r;
    try { r = await api("/api/import_template", { method: "POST", body: body(false) }); }
    catch (e) { if (mine === turn) what.textContent = errText(e); return; }
    if (mine !== turn || gone()) return;
    const rp = r.report, lines = [];
    if (rp.menus.length) lines.push(`<p><b>${esc(t("imp_added"))}</b>: ${rp.menus.map(esc).join(", ")}</p>`);
    for (const [a, b] of Object.entries(rp.renamed)) lines.push(`<p class="imp-renamed">${esc(t("imp_renamed", { a, b }))}</p>`);
    if (rp.disc.length) lines.push(`<p><b>${esc(t("imp_disc_set"))}</b>: ${rp.disc.map(esc).join(", ")}</p>`);
    if (rp.titles.length) lines.push(`<p><b>${esc(t("imp_titles_set"))}</b>: ${rp.titles.map(esc).join(", ")}</p>`);
    const skipped = rp.skipped.filter((x) => x.value !== undefined);
    if (skipped.length) lines.push(`<p><b>${esc(t("imp_skipped"))}</b>: ${skipped.map((x) => esc(`${x.disc || x.title}${x.key ? "." + x.key : ""} → ${x.value}`)).join(", ")}</p>`);
    const any = rp.menus.length || rp.disc.length || rp.titles.length;
    $("#imp-what").innerHTML = any ? lines.join("") : `<p class="hint">${esc(t("imp_nothing"))}</p>`;
    $("#imp-ok").disabled = !any;
  };
  for (const id of ["#imp-tpl", "#imp-menus", "#imp-disc", "#imp-titles"]) $(id).onchange = show;
  $("#imp-ok").onclick = async () => {
    const asked = askedNow();
    let r;
    try { r = await api("/api/import_template", { method: "POST", body: body(true) }); } catch (e) { alert(errText(e)); return; }
    // (one undo step: the project as the import made it)
    if (!putAnswer(asked, r.project)) return;
    S.media = r.media;
    if (gone()) renderSidebar(); else closeModal();
  };
  await show();
}
async function applyUserTemplate(tid) {
  const x = S.userTemplates.find((y) => y.id === tid), ids = allMenuIds(), id = ids.includes(tid) ? uniqueId(`${tid}_`, ids) : tid;
  try {
    const r = await api("/api/apply_template", { method: "POST", body: { template: tid, id, project: S.project } });
    S.media = r.media;
    commit((p) => { (p.menus = p.menus || []).push(r.menu); });
    select("menu", id);
  } catch (err) { alert(`${x ? x.name : tid}: ${errText(err)}`); }
}
// Menu > Create chapter index: a chapter menu for a title (the generated
// chapter menus, one page per six chapters), opened in the Menu Viewer
function chapterIndexBox() {
  const ts = (P().titles || []);
  openModal(`<h2>${t("cmd_chapter_index")}</h2>
    <label class="field"><span>${t("title")}</span><select id="ci-title">${ts.map((x) => `<option value="${esc(x.id)}" ${S.lastTitle === x.id ? "selected" : ""}>${esc(x.name || x.id)}${x.auto_chapter_menu ? " ✓" : ""}</option>`).join("")}</select></label>
    <div class="hint">${esc(t("chapter_index_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="cix-ok" class="primary">OK</button></div>`);
  $("#cix-ok").onclick = () => {
    const tid = $("#ci-title").value;
    closeModal();
    if (!(P().titles || []).find((x) => x.id === tid)?.auto_chapter_menu) commit((p) => { p.titles.find((x) => x.id === tid).auto_chapter_menu = true; });
    const g = generatedMenus().find((m) => m.title === tid);
    if (g) select("menu", g.id);
  };
}
// Window > (panel): bring a panel to the front of its frame
function showLeft(tab) { S.leftTab = tab; S.activeFrame = "left"; renderLeft(); renderWorkspaces(); markFrame(); }
function showRight(tab) { S.rightTab = tab; S.activeFrame = "layers"; renderLayers(); markFrame(); }
// the length of a title as the app knows it (joined clips or the probed file)
function titleLength(ti) {
  if (!ti) return 0;
  if (ti.clips) { const j = clipJoinNow(ti); return j ? j.duration : 0; }
  return S.probes[ti.source]?.duration || 0;
}
// the chapter markers in a title's source file(s), on the title's timeline
// (for clips: the markers inside each clip, moved to where the clip plays)
function sourceChapters(ti) {
  if (!ti || ti.slideshow) return [];
  const marks = (path) => (S.probes[path]?.chapters || []);
  let out = [];
  if (ti.clips) {
    const join = clipJoinNow(ti);
    if (!join) return [];
    ti.clips.forEach((c, i) => {
      const j = join.clips[i], a = c.in != null ? parseTime(c.in) : 0, b = a + j.duration;
      for (const m of marks(c.source)) if (m.time >= a - 1e-6 && m.time < b - 0.5) out.push({ time: j.start + m.time - a, name: m.name || "" });
    });
  } else out = marks(ti.source).map((m) => ({ time: m.time, name: m.name || "" }));
  out = out.filter((m, i) => !out.slice(0, i).some((o) => Math.abs(o.time - m.time) < 0.5))
    .map((m) => ({ time: Math.round(m.time * 1000) / 1000, name: m.name, poster: null }));
  if (!out.some((m) => m.time < 0.001)) out.unshift({ time: 0, name: "", poster: null });
  return out.sort((a, b) => a.time - b.time);
}
// Timeline > Import chapter markers from the source
async function chaptersFromSource() {
  const ti = curTitle();
  await Promise.all((ti.clips ? ti.clips.map((c) => c.source) : [ti.source]).map(probe));
  const list = sourceChapters(ti);
  if (list.length < 2) return alert(t("no_source_chapters"));
  commit((p) => replaceChapters(p, ti.id, list));
}
// Timeline > Import chapters from a file…: a chapter list as other video tools
// write it (HH:MM:SS.mmm lines, CHAPTER01= text, Matroska XML), each time on
// the frame the file's time falls on; chapters past the title's end left out (§249)
function importChaptersFile() {
  const ti = curTitle();
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".txt,.xml,.chapters,text/plain,text/xml,application/xml";
  inp.onchange = async () => {
    const f = inp.files[0];
    if (!f || !(await savedOrSay())) return;
    try {
      const r = await api(`/api/chapter_file?title=${encodeURIComponent(ti.id)}`, { method: "POST", raw: f });
      const dur = titleLength(ti);
      const list = r.chapters.filter((c) => !(dur > 0) || c.time === 0 || c.time < dur - 0.001).map((c) => ({ time: c.time, name: c.name, poster: null }));
      const left = r.chapters.length - list.length, was = chapterEntries(P().titles.find((x) => x.id === ti.id) || {});
      // (the same chapter keeps its picture and its break; the menu of names is offered to follow; §458)
      for (const c of list) {
        const o = was.find((x) => Math.abs(x.time - c.time) < 0.001);
        if (o) { c.poster = o.poster; if (o.broken && o.name === oneLine(c.name || "")) c.broken = o.broken; }
      }
      if (String(was.map((c) => c.name)) !== String(list.map((c) => oneLine(c.name || "")))) S.namesOld = { ...S.namesOld, [ti.id]: true };
      commit((p) => replaceChapters(p, ti.id, list));
      alert(t("chf_imported", { n: list.length, f: t(`chf_${r.format}`) }) + (left ? `\n${t("chf_left_out", { n: left })}` : ""));
    } catch (e) { alert(errText(e)); }
  };
  inp.click();
}
// Timeline > Export chapters to a file…: the title's chapters (as the page has
// them: clip starts too) in exports/, in the form chosen
function exportChaptersBox() {
  const ti = curTitle();
  openModal(`<h2>${t("cmd_export_chapters")}</h2><div class="hint">${esc(t("chf_hint"))}</div>
    <div style="display:flex;flex-direction:column;gap:6px">${["text", "ogm", "xml"].map((f) => `<button data-chf="${f}">${esc(t(`chf_${f}`))}</button>`).join("")}</div>`);
  document.querySelectorAll("[data-chf]").forEach((b) => (b.onclick = () => exportFile({ kind: "chapters", title: ti.id, format: b.dataset.chf, project: P(),
    chapters: chapterEntries(ti).map((c) => ({ time: c.time, name: c.name || "" })) })));
}
// chapters `keep` and one at each of `times` (none in the last half second,
// none within half a second of one there), in order: what the intervals and
// scene-change dialogs, and Quick disc (§301), put in. No more than `max` in
// all, the format's limit (§382): past it, of the points added, those nearest
// an even spread over the title are kept, and `dropped` says how many were not.
function chaptersWith(keep, times, dur, max = Infinity) {
  const out = [...keep], added = [];
  const near = (x) => (c) => Math.abs(c.time - x) < 0.5;
  for (const x of times) if (x < dur - 0.5 && !out.some(near(x)) && !added.some(near(x))) added.push({ time: Math.round(x * 1000) / 1000, name: "", poster: null });
  added.sort((a, b) => a.time - b.time);
  const room = Math.max(0, max - out.length), picked = added.length > room ? spreadPick(added, room, dur) : added;
  out.push(...picked);
  if (!out.length) out.push({ time: 0, name: "", poster: null });
  return { list: out.sort((a, b) => a.time - b.time), dropped: added.length - picked.length };
}
// `n` of the chapters `list` (in time order), each the nearest to an even step
// over `dur` that leaves room for the ones after it
function spreadPick(list, n, dur) {
  const out = [];
  let from = 0;
  for (let k = 0; k < n; k++) {
    const want = dur * (k + 1) / (n + 1), to = list.length - (n - k);
    let best = from;
    for (let i = from; i <= to; i++) if (Math.abs(list[i].time - want) < Math.abs(list[best].time - want)) best = i;
    out.push(list[best]);
    from = best + 1;
  }
  return out;
}
// what chaptersWith left out at the limit, said (empty: none)
function chaptersDroppedText(dropped) {
  return dropped ? t("ch_capped", { n: dropped, max: limitOf("chapters") }) : "";
}
// every `s` seconds of `dur`
function everyTimes(s, dur) {
  const out = [];
  if (s > 0) for (let x = s; x < dur - 0.5; x += s) out.push(x);
  return out;
}
// Timeline > Add chapter points at intervals
function chaptersAtIntervals() {
  const ti = curTitle(), dur = titleLength(ti);
  const last = S.ciLast || { n: 5, unit: 60 };
  openModal(`<h2>${t("cmd_chapters_interval")}</h2>
    <label class="field"><span>${t("ci_every")}</span><div class="row"><input id="ci-n" type="number" min="1" step="1" value="${last.n}" class="shrink" style="width:90px">
      <select id="ci-unit" class="shrink"><option value="60" ${last.unit === 60 ? "selected" : ""}>${t("ci_minutes")}</option><option value="1" ${last.unit === 1 ? "selected" : ""}>${t("ci_seconds")}</option></select></div></label>
    <label class="field"><span></span><label><input type="checkbox" id="ci-replace" checked> ${esc(t("ci_replace"))}</label></label>
    <div class="hint" id="ci-preview"></div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="ci-ok" class="primary">OK</button></div>`);
  const step = () => Number($("#ci-n").value) * Number($("#ci-unit").value);
  const planned = () => chaptersWith($("#ci-replace").checked ? chapterEntries(ti).slice(0, 1) : chapterEntries(ti), everyTimes(step(), dur), dur, limitOf("chapters"));
  const upd = () => {
    const pl = planned();
    $("#ci-preview").textContent = [t("ci_preview", { n: pl.list.length, d: fmtTime(dur, false) }), chaptersDroppedText(pl.dropped)].filter(Boolean).join(" ");
  };
  ["#ci-n", "#ci-unit", "#ci-replace"].forEach((s) => ($(s).oninput = $(s).onchange = upd));
  upd();
  $("#ci-ok").onclick = () => {
    if (!(step() > 0)) return;
    S.ciLast = { n: Number($("#ci-n").value), unit: Number($("#ci-unit").value) };
    const list = planned().list;
    closeModal();
    commit((p) => replaceChapters(p, ti.id, list));
  };
}
// Timeline > Add chapter points at scene changes: the cuts ffmpeg finds in the
// picture (each clip of a title made of clips on its own), at least a gap apart
function chaptersAtScenes() {
  const ti = curTitle(), dur = titleLength(ti);
  const last = S.scLast || { level: "medium", gap: 10 };
  openModal(`<h2>${t("cmd_chapters_scenes")}</h2>
    <label class="field"><span>${t("sc_sensitivity")}</span>${selectHtml("sc-level", [["low", t("sc_low")], ["medium", t("sc_medium")], ["high", t("sc_high")]], last.level, 'id="sc-level"')}</label>
    <label class="field"><span>${t("sc_threshold")}</span><input id="sc-threshold" type="number" min="0.05" max="0.95" step="0.05" value="${last.threshold ?? ""}" placeholder="${t("sc_threshold_ph")}" style="width:90px"><div class="hint">${esc(t("sc_threshold_hint"))}</div></label>
    <label class="field"><span>${t("sc_gap")}</span><input id="sc-gap" type="number" min="1" step="1" value="${last.gap}" style="width:90px" title="${esc(t("sc_gap_hint"))}"></label>
    <label class="field"><span></span><label><input type="checkbox" id="sc-replace" checked> ${esc(t("ci_replace"))}</label></label>
    <div class="hint" id="sc-preview">${esc(t("sc_hint"))}</div>
    <div class="dlg-buttons"><button id="sc-find">${t("sc_find")}</button><span class="spacer"></span><button id="sc-ok" class="primary" disabled>OK</button></div>`);
  let found = null;
  // what to look at: the source, or each clip (where it plays on the title's timeline)
  const parts = () => {
    if (!ti.clips) return [{ path: ti.source, start: 0, end: null, at: 0 }];
    const join = clipJoinNow(ti);
    return ti.clips.map((c, i) => {
      if (isStill(c) || !join) return null;
      const start = c.in != null ? parseTime(c.in) : 0;
      return { path: c.source, start, end: start + join.clips[i].duration, at: join.clips[i].start };
    }).filter(Boolean);
  };
  const planned = () => chaptersWith($("#sc-replace").checked ? chapterEntries(ti).slice(0, 1) : chapterEntries(ti), found || [], dur, limitOf("chapters"));
  const foundText = () => { const pl = planned(); return [t("sc_found", { n: found.length, c: pl.list.length }), chaptersDroppedText(pl.dropped)].filter(Boolean).join(" "); };
  // (a setting changed: what was found, or is being looked for, is for the
  // old settings, so it is dropped, and said; §279)
  let asked = 0, looking = null;
  // (a look no longer wanted, Stop pressed, a setting changed or the dialog
  // gone, is stopped on the server too, its ffmpeg with it; §289)
  const stopLooking = () => {
    if (!looking) return;
    for (const id of looking) api("/api/stop", { method: "POST", body: { stop_id: id } }).catch(() => {});
    looking = null;
    if ($("#sc-find")) $("#sc-find").textContent = t("sc_find");
  };
  S.onModalGone = () => { asked++; stopLooking(); };
  const reset = () => {
    const had = found !== null || looking !== null;
    asked++; stopLooking(); found = null; $("#sc-ok").disabled = true; $("#sc-find").disabled = false;
    $("#sc-preview").textContent = t(had ? "sc_changed" : "sc_hint");
  };
  ["#sc-level", "#sc-gap", "#sc-threshold"].forEach((s) => ($(s).onchange = reset));
  $("#sc-replace").onchange = () => { if (found) $("#sc-preview").textContent = foundText(); };
  $("#sc-find").onclick = async () => {
    // (Find is Stop while it looks)
    if (looking) { asked++; stopLooking(); $("#sc-preview").textContent = t("sc_stopped"); return; }
    // (an empty gap is 10 s; 0 or a number out of range goes to the
    // server, which refuses it, never silently 10)
    const g = $("#sc-gap").value.normalize("NFKC").trim(), level = $("#sc-level").value, gap = g === "" ? 10 : Number(g);
    // (a threshold of its own wins over the sensitivity; empty: by it; §161)
    const th = $("#sc-threshold").value.trim() === "" ? null : Number($("#sc-threshold").value.normalize("NFKC"));
    $("#sc-find").textContent = t("stop"); $("#sc-preview").textContent = t("sc_looking");
    const mine = ++asked, ps = parts();
    const ids = looking = ps.map(() => `sc-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`);
    try {
      const lists = await Promise.all(ps.map((x, i) => api("/api/scenes", { method: "POST", body: { path: x.path, sensitivity: level, threshold: th, min_gap: gap, start: x.start, end: x.end, stop_id: ids[i] } })
        .then((r) => r.times.map((tm) => tm - x.start + x.at))));
      if (mine !== asked || !$("#sc-ok")) return;
      found = lists.flat().sort((a, b) => a - b);
      S.scLast = { level, gap, threshold: th };
      $("#sc-preview").textContent = foundText();
      $("#sc-ok").disabled = !found.length;
    } catch (e) {
      if (mine !== asked) return;
      stopLooking();           // (the other clips' looks too)
      if ($("#sc-preview")) $("#sc-preview").textContent = scError(e);
    } finally { if (mine === asked && looking === ids) { looking = null; if ($("#sc-find")) $("#sc-find").textContent = t("sc_find"); } }
  };
  $("#sc-ok").onclick = () => {
    const list = planned().list;
    closeModal();
    commit((p) => replaceChapters(p, ti.id, list));
  };
}
// A message of the scene detection dialog in its own language (the server's
// are English; one not known here keeps its hint)
function scError(e) {
  const m = e.message || "";
  const known = [[/the least gap (\S+) s is not/, "sc_err_gap"], [/threshold (\S+) is not from/, "sc_err_threshold"],
    [/the threshold and the gap are numbers/, "sc_err_number"], [/cannot read (.+) for scene changes/, "sc_err_read"], [/^not found: (.+)$/, "sc_err_missing"]];
  for (const [re, k] of known) { const hit = re.exec(m); if (hit) return t(k, { v: hit[1] || "" }); }
  return errText(e) + (hintText(e) ? " " + hintText(e) : "");
}
// Names pasted from a sheet: two columns copied from Excel (No. and チーム名)
// come with a tab between; the heading row and a column of numbers are left
// out, as when the file itself is read
const NL_HEADINGS = ["チーム名", "チーム", "団体名", "グループ名", "出演者", "出演者名", "演目", "演目名", "曲名", "名前", "name", "team", "title"];
function pastedNames(text) {
  // (cells copied from Excel: tab-separated, a cell with a line break or a
  // quote in it quoted, "" a quote; §155)
  const rows = [];
  let row = [], cell = "", i = 0, quoted = false;
  text = text.replace(/[\u200B-\u200D\u2060\uFEFF]/g, "");
  while (i < text.length) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i += 2; continue; }
      if (c === '"') { quoted = false; i++; continue; }
      cell += c; i++; continue;
    }
    if (c === '"' && cell === "") { quoted = true; i++; continue; }
    if (c === "\t") { row.push(cell); cell = ""; i++; continue; }
    if (c === "\r" || c === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; i += c === "\r" && text[i + 1] === "\n" ? 2 : 1; continue; }
    cell += c; i++;
  }
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  const kept = rows.map((r) => r.map((c) => c.split(/\s+/).filter(Boolean).join(" "))).filter((r) => r.some(Boolean));
  const head = (c) => c.normalize("NFKC").toLowerCase().replace(/\s*(\(.*\)|:)$/, "");
  let out;
  if (!kept.some((r) => r.length > 1)) {
    // (one column copied with its heading: the heading is not a name)
    out = kept.slice(NL_HEADINGS.includes(head(kept[0]?.[0] || "")) ? 1 : 0).map((r) => r[0]);
  } else {
    let col = -1, from = 0;
    for (const h of NL_HEADINGS) { col = kept[0].findIndex((c) => head(c) === h); if (col >= 0) { from = 1; break; } }
    if (col < 0) {
      const width = Math.max(...kept.map((r) => r.length));
      col = [...Array(width).keys()].find((k) => kept.some((r) => r[k] && !/^[0-9０-９.]+$/.test(r[k]))) ?? 0;
    }
    out = kept.slice(from).map((r) => r[col] || "").filter(Boolean);
  }
  // (numbers of the names' own, "1. キッズ", stay in them; the menu does not number them again; §458)
  return out;
}
// A message of the names dialog in its own language (the server's are English)
function nlError(e) {
  const m = e.message || "";
  const ja = [[/no names found/, "nl_err_none"], [/names: a title holds at most 99/, "nl_err_99"],
    [/less than a second of sound at/, "nl_err_end"], [/invalid time/, "nl_err_time"],
    [/has a character\s+no menu font draws/, "nl_err_glyph"], [/a date or a time in Excel/, "nl_err_date"],
    [/cannot read it as an Excel workbook|not an Excel workbook|is an \.xlsx or \.csv file/, "nl_err_file"],
    [/the marker has less than a second of sound/, "nl_err_short"],
    [/the silence lasts more than 0 seconds/, "nl_err_silence"], [/the jingle lasts a second or more/, "nl_err_length"],
    [/^chapter [0-9]+ has a name button; its name cannot be empty/, "nl_err_noname"],
    [/larger than 10 MB/, "nl_err_big"], [/^menu option per_page: [0-9]+ names in|names at [0-9]+ a page are/, "nl_err_grid"], [/^menu option /, "nl_err_look"], [/^the (start |end )?edge /, "nl_err_edge"],
    [/^the preroll /, "nl_err_preroll"], [/^name [0-9]+ \(.*\) is longer than 120 characters/, "nl_err_long"]];
  const hit = ja.find(([re]) => re.test(m));
  if (!hit) return errText(e) + (hintText(e) ? " " + hintText(e) : "");
  const lead = (m.match(/^name ([0-9]+) \(.*\) is longer than|^name ([^ ].*?) has a character|^([A-Z]+[0-9]+(?:, [A-Z]+[0-9]+)*): a date|^chapter ([0-9]+) has a name button/) || []).slice(1).find(Boolean) || "";
  return t(hit[1], { what: lead });
}
// Timeline > Add chapters from a list of names: a stage show in one take, an
// act starting after each pause (or at each play of a jingle), named from a
// list in the show's order, with a menu of the names (DECISIONS §144)
// (the menu of names: its labels and colours, as made when left alone; §159)
const NL_LOOK = [["playall_label", "nl_playall", "PLAY ALL"], ["prev_label", "nl_prev", "PREV"], ["next_label", "nl_next", "NEXT"],
  ["label_format", "nl_format", "{n:02d}  {name}"], ["background_color", "nl_bg", "#101820"], ["highlight_color", "nl_hl", "#FFD400"],
  ["select_color", "nl_sel", "#FF5A00"], ["text_color", "nl_text", "#FFFFFF"]];
function nlMenuOptions() {
  const out = {};
  for (const [k] of NL_LOOK) {
    const inp = document.querySelector(`[data-nl="${k}"]`);
    if (!inp) continue;
    if (k.endsWith("_color")) { if (document.querySelector(`[data-nlc="${k}"]`).checked) out[k] = inp.value.toUpperCase(); }
    else if (inp.value.trim()) out[k] = inp.value.trim();
  }
  // (the heading: empty, the disc's label; §180)
  const hd = document.querySelector('[data-nl="heading"]')?.value.trim();
  if (hd) out.heading = hd;
  // (names a page and columns; empty: twelve in two; §164; the heading's size)
  for (const k of ["per_page", "columns", "heading_size"]) {
    const v = document.querySelector(`[data-nl="${k}"]`)?.value;
    if (v) out[k] = Number(v);
  }
  return out;
}
// The look of the title's list of names already written, read back from its
// pages (after a reload, when the dialog has no settings of its own): the
// labels of PLAY ALL / PREV / NEXT, the colours, the label format and the
// names a page and columns, each only where it differs from what a list is
// made with (silencechapters.menu); writing the list again keeps them
function nlLookOf(ti) {
  const isAct = (b) => /^act[0-9]+$/.test(b.id || "");
  const pages = (P().menus || []).filter((m) => {
    const acts = (m.buttons || []).filter(isAct);
    return acts.length && acts.every((b) => (b.action || "").startsWith(`chapter:${ti.id}:`));
  });
  const out = {};
  if (!pages.length) return out;
  const num = (b) => Number(b.id.slice(3));
  pages.sort((a, b) => Math.min(...a.buttons.filter(isAct).map(num)) - Math.min(...b.buttons.filter(isAct).map(num)));
  const all = pages.flatMap((m) => m.buttons || []);
  const first = pages[0], theme = P().disc?.theme || {};
  // (a label cut short to fit, "...", says nothing of what was asked)
  const whole = (v) => typeof v === "string" && v && !v.endsWith("...");
  for (const [k, , d] of NL_LOOK.filter(([k]) => /^(playall|prev|next)_label$/.test(k))) {
    const b = all.find((x) => x.id === k.replace("_label", ""));
    if (b && whole(b.label) && b.label !== d) out[k] = b.label;
  }
  for (const [k, , d] of NL_LOOK.filter(([k]) => k.endsWith("_color"))) {
    const v = first[k], made = k === "text_color" ? theme[k] : theme[k] || d;
    // (nor a colour the page has from a theme, recorded, or the built-in one
    // on a page that records none: the theme now is taken for those; §204)
    const themed = first.theme_colors && typeof first.theme_colors === "object" ? String(first.theme_colors[k] || "").toUpperCase() === String(v || "").toUpperCase()
      : k !== "text_color" && String(v || "").toUpperCase() === d.toUpperCase();
    if (typeof v === "string" && /^#[0-9A-Fa-f]{6}$/.test(v) && v.toUpperCase() !== String(made || "").toUpperCase() && !themed) out[k] = v.toUpperCase();
  }
  // the label format: the words around the name and its number, the same on every label
  const names = chapterEntries(ti).map((c) => c.name || "");
  const fill = (f, n, name) => f.replace(/\{n:0(\d)d\}|\{n\}|\{name\}/g, (x, w) => (x === "{name}" ? name : w ? String(n).padStart(Number(w), "0") : String(n)));
  const acts = all.filter(isAct).map((b) => ({ b, n: Number((b.action || "").split(":")[2]) })).filter((x) => x.n >= 1 && names[x.n - 1] && whole(x.b.label));
  // (a first chapter with no name, the part before the first play: the
  // labels number the names from the second chapter; §225)
  const lead = names.length > 1 && !names[0] ? 1 : 0;
  const one = acts.find((x) => x.b.label.includes(names[x.n - 1]));
  if (one && !/[{}]/.test(one.b.label)) {
    const nm = names[one.n - 1], i = one.b.label.lastIndexOf(nm), on = one.n - lead;
    const around = (s) => { for (const w of [3, 2]) { const z = String(on).padStart(w, "0"); if (s.includes(z)) return s.replace(z, `{n:0${w}d}`); } return s.includes(String(on)) ? s.replace(String(on), "{n}") : s; };
    const f = around(one.b.label.slice(0, i)) + "{name}" + around(one.b.label.slice(i + nm.length));
    if (acts.every((x) => fill(f, x.n - lead, names[x.n - 1]) === x.b.label) && f !== "{n:02d}  {name}" && f.length <= 40) out.label_format = f;
  }
  // the heading, where a person or an option changed it from the disc's label (§180)
  const k0 = (P().disc?.standard === "PAL" ? 576 : 480) / 480, label = String(P().disc?.label ?? "PROGRAM").replaceAll("_", " ");
  // (where a list puts it, x 84 y 48, or where one before 1.6.7 did, x 60 y 40; §197)
  const made = (x) => (x.x === 84 && x.y === Math.round(48 * k0)) || (x.x === 60 && x.y === Math.round(40 * k0));
  const head = (first.texts || []).find((x) => x && made(x) && Object.keys(x).every((y) => ["text", "x", "y", "size"].includes(y)));
  if (head) {
    const v = head.text;
    if (whole(v) && v.trim() && v !== label && v.length <= 60) out.heading = v;
    if (Number.isInteger(head.size) && head.size !== 36 && head.size >= 2 && head.size <= 48) out.heading_size = head.size;
  }
  // names a page and columns, from where the first page's names are
  const fa = first.buttons.filter(isAct), xs = [...new Set(fa.map((b) => b.x))].sort((a, b) => a - b);
  let columns = 2, rows = null;
  if (xs.length > 1) {
    columns = Math.max(1, Math.min(3, Math.round(640 / Math.min(...xs.slice(1).map((x, j) => x - xs[j])))));
    rows = fa.filter((b) => b.x === xs[0]).length;
  } else if (pages.length > 1) { columns = 1; rows = fa.length; }
  else {
    // (one page in one column: its rows from their spacing, when more than six; §164)
    const ys = fa.map((b) => b.y).sort((a, b) => a - b), dy = ys.length > 1 ? ys[1] - ys[0] : 0;
    const k = (P().disc?.standard === "PAL" ? 576 : 480) / 480, step = dy / k;
    if (dy && step < 45) rows = Math.round(276 / step);
  }
  let perPage = null;
  if (pages.length > 1) perPage = fa.length;
  else if (rows) {
    perPage = Math.max(fa.length, (rows - 1) * columns + 1);
    perPage += perPage % 2;
    if (Math.ceil(perPage / columns) !== rows) perPage = null;
  }
  if (perPage && perPage >= 2 && perPage <= 24 && Math.ceil(perPage / columns) <= 11) {
    if (perPage !== 12) out.per_page = perPage;
    if (columns !== 2) out.columns = columns;
  } else if (columns !== 2 && xs.length > 1) out.columns = columns;
  return out;
}
// A disc theme changed (from `was`): each page of names takes the new
// theme's colours where it still has the colours of the theme it was made
// with (its theme_colors, else the built-in colour or the earlier theme's);
// a colour set by hand stays. As silencechapters.retheme (DECISIONS §204)
const NL_BUILT_IN = { background_color: "#101820", highlight_color: "#FFD400", select_color: "#FF5A00", text_color: null };
function rethemeNames(p, was = {}) {
  const theme = p.disc?.theme || {};
  const same = (a, b) => (typeof a === "string" ? a.toUpperCase() : a ?? null) === (typeof b === "string" ? b.toUpperCase() : b ?? null);
  const isAct = (b) => /^act[0-9]+$/.test(b.id || "");
  for (const m of p.menus || []) {
    const acts = (m.buttons || []).filter(isAct);
    if (!acts.length || !(p.titles || []).some((ti) => acts.every((b) => (b.action || "").startsWith(`chapter:${ti.id}:`)))) continue;
    const rec = m.theme_colors && typeof m.theme_colors === "object" ? m.theme_colors : null, now = {};
    for (const [k, d] of Object.entries(NL_BUILT_IN)) {
      const before = rec ? [rec[k] ?? d] : [d, was[k], theme[k]].filter((x, i) => !i || x);
      if (!before.some((x) => same(m[k], x))) continue;        // (the person's own colour)
      if (theme[k]) { m[k] = theme[k]; now[k] = theme[k]; }
      else if (d == null) delete m[k];
      else m[k] = d;
    }
    if (Object.keys(now).length) m.theme_colors = now; else delete m.theme_colors;
  }
}
function chaptersFromList() {
  // (the settings last used; the names each title's own, kept as typed;
  // with none, the look of the list already written, §159)
  const ti = curTitle(), last = S.nlLast || { by: "silence", silence: 5, noise: -40, marker: "", match: 0.6, at: "start", from: "", length: 8, menu: nlLookOf(ti) };
  S.nlNames = S.nlNames || {};
  // ("no attack" marks a title's own, like its names: indexes into the
  // pasted list of acts the jingle does not play before)
  S.nlNoAttack = S.nlNoAttack || {};
  const sounds = S.media.filter((m) => m.kind === "audio" || m.kind === "video").map((m) => m.path).filter((x) => x !== ti.source);
  // (chapters only, no menu of names: ticked when the title has a chapter
  // menu made from the names and no list's menu yet; §180)
  const hasNames = (P().menus || []).some((m) => (m.buttons || []).some((b) => /^act[0-9]+$/.test(b.id) && (b.action || "").startsWith(`chapter:${ti.id}:`)));
  // (the fields scroll, Detect and OK stay in view on a small window; §193)
  openModal(`<h2>${t("cmd_chapters_list")}</h2><div class="dlg-scroll">
    <div class="hint">${esc(t("nl_hint"))}</div>
    ${hasNames
      ? `<div class="hint warn" id="nl-remake">${esc(t("nl_remake"))}</div>` : ""}
    ${chapterEntries(ti).length > 1 || chapterEntries(ti).some((e) => e.time > 0 || e.name) ? `<div class="hint warn" id="nl-has-chapters">${esc(t("nl_has_chapters", { n: chapterEntries(ti).length }))}</div>` : ""}
    <label class="field"><span>${t("nl_names")}</span><textarea id="nl-names" rows="7" style="width:100%">${esc(S.nlNames[ti.id] || "")}</textarea></label>
    <div class="field"><span></span><span><button class="small" id="nl-open">${t("nl_open")}</button> <button class="small" id="nl-template">${t("nl_template")}</button>
      <input type="file" id="nl-file" accept=".xlsx,.xlsm,.csv,.txt" hidden><div class="hint" id="nl-saved"></div></span></div>
    <div class="field" id="nl-noattack"><span>${t("nl_noattack")}</span><span><div class="hint" id="nl-noattack-why" hidden>${esc(t("nl_noattack_why"))}</div><div id="nl-noattack-list" style="max-height:110px;overflow:auto"></div></span></div>
    <label class="field"><span>${t("nl_by")}</span>${selectHtml("nl-by", [["silence", t("nl_by_silence")], ["here", t("nl_by_here")], ["marker", t("nl_by_marker")]], last.by, 'id="nl-by"')}</label>
    <div class="field" id="nl-first-row"><span></span><span><label><input type="checkbox" id="nl-first-at-play" ${last.first_at_play ? "checked" : ""}> ${esc(t("nl_first_at_play"))}</label><div class="hint">${esc(t("nl_first_at_play_hint"))}</div></span></div>
    <div id="nl-silence"><label class="field"><span>${t("nl_seconds")}</span><input id="nl-seconds" type="number" min="1" step="0.5" value="${last.silence}" style="width:90px"></label>
      <label class="field"><span>${t("nl_noise")}</span><input id="nl-noise" type="number" min="-90" max="0" step="1" value="${last.noise}" style="width:90px"></label>
      <label class="field"><span>${t("nl_preroll")}</span><input id="nl-preroll" type="number" min="0" step="0.5" value="${last.preroll ?? 1}" style="width:90px"><div class="hint">${esc(t("nl_preroll_hint"))}</div></label></div>
    <div id="nl-here"><div class="hint">${esc(t("nl_here_hint"))}</div>
      <label class="field"><span>${t("nl_from")}</span><span><input id="nl-from" class="mono" value="${esc(S.playhead[ti.id] ? fmtTime(S.playhead[ti.id]) : last.from || fmtTime(0))}" style="width:110px"> <button class="small" id="nl-playhead">${t("nl_from_playhead")}</button></span></label>
      <label class="field"><span>${t("nl_length")}</span><input id="nl-length" type="number" min="1" step="1" value="${last.length}" style="width:90px" title="${esc(t("nl_length_hint"))}"></label></div>
    <div id="nl-marker"><div class="field"><span>${t("nl_sound")}</span><span><select id="nl-sound" ${sounds.length ? "" : "hidden"}>${sounds.map((x) => `<option value="${esc(x)}" ${x === last.marker ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
      <button class="small" id="nl-sound-choose">${t("nl_choose_sound")}</button><div class="hint" id="nl-no-sound" ${sounds.length ? "hidden" : ""}>${esc(t("nl_no_sound"))}</div></span></div></div>
    <div id="nl-matching"><label class="field"><span>${t("nl_match")}</span><input id="nl-match" type="number" min="0.1" max="1" step="0.05" value="${last.match}" style="width:90px"></label>
      <label class="field"><span>${t("nl_at")}</span>${selectHtml("nl-at", [["start", t("nl_at_start")], ["end", t("nl_at_end")]], last.at, 'id="nl-at"')}</label></div>
    <label class="field"><span>${t("nl_edge_start")}</span><input id="nl-edge-start" type="number" min="0" step="0.5" value="${last.edge_start ?? last.edge ?? 1}" style="width:90px"></label>
    <label class="field"><span>${t("nl_edge_end")}</span><input id="nl-edge-end" type="number" min="0" step="0.5" value="${last.edge_end ?? last.edge ?? 1}" style="width:90px"><div class="hint">${esc(t("nl_edge_hint"))}</div></label>
    <label class="field"><span></span><span><label><input type="checkbox" id="nl-no-menu" ${ti.auto_chapter_menu && !hasNames ? "checked" : ""}> ${esc(t("nl_no_menu"))}</label><div class="hint">${esc(t("nl_no_menu_hint"))}</div></span></label>
    <div class="field" id="nl-thumb"><span></span><span><div class="hint">${esc(t("nl_thumb_hint", { s: (ti.auto_chapter_menu || {}).thumbnail_offset ?? P().disc?.thumbnail_offset ?? 1 }))}</div><button class="small" id="nl-thumb-disc">${esc(t("thumb_disc_goto"))}</button></span></div>
    <details id="nl-look"><summary>${t("nl_look")}</summary><div class="hint">${esc(t("nl_look_hint"))}</div>
      <label class="field"><span>${t("nl_heading")}</span><input data-nl="heading" maxlength="60" value="${esc((last.menu || {}).heading || "")}" placeholder="${esc(String(P().disc?.label ?? "PROGRAM").replaceAll("_", " "))}"></label>
      <label class="field"><span>${t("nl_heading_size")}</span><input data-nl="heading_size" type="number" min="2" max="48" step="1" value="${esc(String((last.menu || {}).heading_size || ""))}" placeholder="36" style="width:90px"><div class="hint">${esc(t("nl_heading_size_hint"))}</div></label>
      ${NL_LOOK.map(([k, l, ph]) => k.endsWith("_color")
        ? `<label class="field"><span>${t(l)}</span><span><input type="checkbox" data-nlc="${k}" ${(last.menu || {})[k] ? "checked" : ""}> <input type="color" data-nl="${k}" value="${esc((last.menu || {})[k] || ph)}"></span></label>`
        : `<label class="field"><span>${t(l)}</span><input data-nl="${k}" maxlength="40" value="${esc((last.menu || {})[k] || "")}" placeholder="${esc(ph)}"></label>`).join("")}
      <label class="field"><span>${t("nl_per_page")}</span>${selectHtml("nlpp", [["", "12"], ...Array.from({ length: 23 }, (_, i) => i + 2).filter((n) => n !== 12).map((n) => [String(n), String(n)])], String((last.menu || {}).per_page || ""), 'data-nl="per_page"')}</label>
      <label class="field"><span>${t("nl_columns")}</span>${selectHtml("nlcols", [["", "2"], ["1", "1"], ["3", "3"]], String((last.menu || {}).columns || ""), 'data-nl="columns"')}</label>
      <div class="hint">${esc(t("nl_look_preview"))}</div><div class="nl-look-pv"><img id="nl-look-img" alt="${esc(t("nl_look_preview"))}"></div><div class="hint" id="nl-look-msg"></div></details>
    <div class="hint" id="nl-preview"></div></div>
    <div class="dlg-buttons"><button id="nl-find">${t("nl_find")}</button><span class="spacer"></span><button id="nl-ok" class="primary" disabled>OK</button></div>`, "fixed-buttons");
  // (answered: what Find said is in the preview, so a change says why it
  // went; §323)
  let found = null, asked = 0, reading = null, answered = false;
  const names = () => pastedNames($("#nl-names").value);
  // "no attack": the jingle ways only; a marked act is expected at no play
  // of the jingle, so it is not counted (the first name is the recording
  // start and cannot be one)
  // (with "the first name at the first play" the first name is at a play
  // like the others, so it can be marked too; §225)
  const headOff = () => $("#nl-by").value !== "silence" && $("#nl-first-at-play").checked;
  const marks = () => { const n = names().length, low = headOff() ? 0 : 1; return (S.nlNoAttack[ti.id] || []).filter((i) => Number.isInteger(i) && i >= low && i < n).sort((a, b) => a - b); };
  const renderMarks = () => {
    const box = $("#nl-noattack-list");
    if (!box) return;
    const list = names(), set = new Set(S.nlNoAttack[ti.id] = marks());   // (a name taken out drops its mark)
    // (shown greyed with when it can be used, not hidden; §323)
    const off = $("#nl-by").value === "silence" || !list.length;
    $("#nl-noattack").classList.toggle("off", off);
    $("#nl-noattack-why").hidden = !off;
    const open0 = headOff();
    box.innerHTML = list.map((n, i) =>
      `<div><label><input type="checkbox" data-nlmark="${i}"${set.has(i) ? " checked" : ""}${(i || open0) && !off ? "" : " disabled"}> ${esc(t("nl_noattack_one"))}</label> <span class="mono">${String(i + 1).padStart(2, "0")}</span> ${esc(n)}${i || open0 ? "" : ` <span class="hint">${esc(t("nl_noattack_first"))}</span>`}</div>`).join("");
  };
  $("#nl-noattack-list").onchange = (ev) => {
    const i = Number(ev.target.dataset.nlmark || NaN);
    if (!Number.isInteger(i) || i < (headOff() ? 0 : 1)) return;
    const set = new Set(marks());
    if (ev.target.checked) set.add(i); else set.delete(i);
    S.nlNoAttack[ti.id] = [...set].sort((a, b) => a - b);
    reset();      // (like any other field: a found plan is for the old marks)
  };
  // (the recording being read for a Find that is no longer wanted: stopped,
  // its programs too; what it would have found is dropped; §204)
  const stopReading = () => {
    if (!reading) return;
    api("/api/chapters_plan_cancel", { method: "POST", body: { plan: reading } }).catch(() => {});
    reading = null;
  };
  // the look's preview: page 1 of the menu with the names as they are now,
  // rendered as the menu preview renders a menu, a moment after a change (§204)
  let lookTimer = 0, lookAsked = 0;
  S.onModalGone = () => { asked++; found = null; stopReading(); clearTimeout(lookTimer); lookAsked++; };
  const lookPreview = () => {
    clearTimeout(lookTimer);
    if (!$("#nl-look")?.open) return;
    lookTimer = setTimeout(async () => {
      const mine = ++lookAsked, list = names(), img = $("#nl-look-img"), msg = $("#nl-look-msg");
      if (!img) return;
      if (!list.length) { img.removeAttribute("src"); msg.textContent = t("nl_look_preview_none"); return; }
      let options;
      try { options = nlMenuOptions(); } catch (e) { return; }
      try {
        const r = await api("/api/names_menu_preview", { method: "POST", body: { project: P(), title: ti.id, names: list, menu_options: options } });
        if (mine !== lookAsked || !img.isConnected) return;
        img.src = r.image; msg.textContent = "";
      } catch (e) {
        if (mine !== lookAsked || !img.isConnected) return;
        img.removeAttribute("src"); msg.textContent = nlError(e);
      }
    }, 400);
  };
  $("#nl-look").addEventListener("toggle", lookPreview);
  $("#nl-names").addEventListener("input", lookPreview);
  // (a field left empty is its default; 0 is 0, not the default; §155)
  const num = (sel, d) => { const v = $(sel).value.trim(); return v === "" ? d : Number(v.normalize("NFKC")); };
  // (a number brought into its range, as the disc's fields are; §180)
  const inRange = (v, lo, hi) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : v);
  const mode = () => { const by = $("#nl-by").value; $("#nl-silence").hidden = by !== "silence"; $("#nl-marker").hidden = by !== "marker"; $("#nl-here").hidden = by !== "here"; $("#nl-matching").hidden = by === "silence"; $("#nl-first-row").hidden = by === "silence"; renderMarks(); };
  // (a change while the recording is read: what comes back is for the old
  // names or way, so it is dropped; §155)
  // (a result Find showed, or one coming, is not dropped without a word:
  // the scene dialog's line says to Find again; §323)
  const reset = () => { const had = answered || reading; asked++; found = null; answered = false; stopReading(); $("#nl-ok").disabled = true; $("#nl-preview").textContent = had ? t("sc_changed") : ""; $("#nl-find").disabled = false; };
  mode();
  $("#nl-names").addEventListener("input", () => { S.nlNames[ti.id] = $("#nl-names").value; renderMarks(); });
  $("#nl-by").onchange = () => { mode(); reset(); S.nlLast = { ...last, ...(S.nlLast || {}), by: $("#nl-by").value }; };
  ["#nl-names", "#nl-seconds", "#nl-noise", "#nl-preroll", "#nl-sound", "#nl-match", "#nl-at", "#nl-from", "#nl-length", "#nl-edge-start", "#nl-edge-end", "#nl-no-menu"].forEach((s) => { if ($(s)) $(s).oninput = $(s).onchange = reset; });
  // (the first name at the first play: the first name's mark opens or
  // closes with it; §225)
  $("#nl-first-at-play").onchange = () => { renderMarks(); reset(); };
  // the jingle from any file on the disk: brought into the project's media
  // as File > Import does, then chosen here (§226)
  $("#nl-sound-choose").onclick = () => pickUpload("audio/*,video/*,.wav,.aif,.aiff,.mp3,.m4a,.aac,.ac3,.flac,.mkv,.m2ts,.mts,.vob,.ts,.dv,.mp2,.mpa,.wma", false, ([path]) => {
    const sel = $("#nl-sound");
    if (!sel) return;                    // (the dialog closed meanwhile)
    if (![...sel.options].some((o) => o.value === path)) sel.insertAdjacentHTML("beforeend", `<option value="${esc(path)}">${esc(path)}</option>`);
    sel.value = path; sel.hidden = false; $("#nl-no-sound").hidden = true;
    reset();
  });
  document.querySelectorAll("[data-nl], [data-nlc]").forEach((inp) => (inp.oninput = inp.onchange = () => {
    // (choosing a colour turns it on)
    if (inp.dataset.nl?.endsWith("_color")) document.querySelector(`[data-nlc="${inp.dataset.nl}"]`).checked = true;
    reset(); lookPreview();
  }));
  // (the thumbnails' offset is the disc's: the way there; §322)
  // (the field is focused before the dialog goes, so the dialog gives focus
  // back to nothing behind it)
  $("#nl-thumb-disc").onclick = () => { gotoDiscField("thumbnail_offset"); closeModal(); };
  $("#nl-playhead").onclick = () => { $("#nl-from").value = fmtTime(S.playhead[ti.id] || 0); reset(); };
  $("#nl-open").onclick = () => $("#nl-file").click();
  $("#nl-file").onchange = async () => {
    const f = $("#nl-file").files[0];
    if (!f) return;
    try {
      const r = await api(`/api/names?name=${encodeURIComponent(f.name)}`, { method: "POST", raw: f });
      $("#nl-names").value = S.nlNames[ti.id] = r.names.join("\n"); reset(); renderMarks(); lookPreview();
      // (which sheet of a workbook the names came from, said)
      if (r.sheet) $("#nl-preview").textContent = t("nl_sheet", { s: r.sheet, n: r.names.length });
    } catch (e) { $("#nl-preview").textContent = nlError(e); }
    $("#nl-file").value = "";       // (the same file chosen again is read again)
  };
  // (the template saved: where, said in the dialog, which stays; not in the
  // place of the dialog, nor where a Find's result goes; §204)
  $("#nl-template").onclick = async () => {
    const at = $("#nl-saved");
    at.textContent = "…";
    try {
      const r = await api("/api/export", { method: "POST", body: { kind: "names_template" } });
      S.media = r.media; renderSidebar();
      if (!at.isConnected) return;
      at.innerHTML = `${esc(t("exported_to"))} <span class="mono" id="nl-saved-path">${esc(r.path)}</span> <button class="small" id="nl-saved-reveal">${t(S.platform === "darwin" ? "reveal" : "reveal_other")}</button>`;
      $("#nl-saved-reveal").onclick = () => api("/api/reveal", { method: "POST", body: { path: r.path } }).catch((e) => alert(errText(e)));
    } catch (e) { if (at.isConnected) at.textContent = errText(e); }
  };
  $("#nl-find").onclick = async () => {
    const list = names();
    if (!list.length) { $("#nl-preview").textContent = t("nl_none"); return; }
    const by = $("#nl-by").value, byMarker = by === "marker", byHere = by === "here";
    if (byMarker && !$("#nl-sound").value) { $("#nl-preview").textContent = t("nl_no_sound"); return; }
    if (byHere && !$("#nl-from").value.trim()) { $("#nl-preview").textContent = t("nl_no_from"); return; }
    // (a time typed with the Japanese keyboard on: １２：３０ is 12:30)
    const from = $("#nl-from").value.normalize("NFKC").trim();
    const body = { project: P(), title: ti.id, names: list,
      silence: num("#nl-seconds", 5), noise: num("#nl-noise", -40),
      marker: byMarker ? $("#nl-sound").value : null, match: by !== "silence" ? num("#nl-match", 0.6) : 0.6,
      marker_at: by !== "silence" ? $("#nl-at").value : "start",
      marker_from: byHere ? from : null, marker_length: num("#nl-length", 8),
      preroll: inRange(num("#nl-preroll", 1), 0, Infinity),
      edge_start: inRange(num("#nl-edge-start", 1), 0, Infinity), edge_end: inRange(num("#nl-edge-end", 1), 0, Infinity), menu_options: nlMenuOptions() };
    if ($("#nl-no-menu").checked) body.no_menu = true;
    if (!body.menu_options.label_format && ownNumbers(list)) body.menu_options.label_format = "{name}";
    if (by !== "silence") body.no_attack = marks();      // (the jingle ways only)
    if (by !== "silence" && $("#nl-first-at-play").checked) body.first_at_play = true;
    stopReading();
    body.plan = reading = `nl-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    const sent = JSON.stringify(body.project), mine = ++asked;
    S.nlNames[ti.id] = $("#nl-names").value;
    S.nlLast = { by, silence: body.silence, noise: body.noise, preroll: body.preroll,
      marker: body.marker || last.marker, match: body.match, at: body.marker_at,
      from: byHere ? body.marker_from : last.from, length: body.marker_length, edge_start: body.edge_start, edge_end: body.edge_end, menu: body.menu_options,
      first_at_play: $("#nl-first-at-play").checked };
    const box = $("#nl-preview");
    $("#nl-find").disabled = true; box.textContent = t("nl_looking");
    try {
      const r = await api("/api/chapters_plan", { method: "POST", body });
      if (reading === body.plan) reading = null;
      if (!box.isConnected || mine !== asked) return;     // (closed, or changed, meanwhile)
      found = { ...r, sent }; answered = true;
      const clock = (x) => { x = Math.round(x); return `${Math.floor(x / 3600)}:${String(Math.floor(x % 3600 / 60)).padStart(2, "0")}:${String(x % 60).padStart(2, "0")}`; };
      // (what OK changes besides the menu of names, before it is pressed: §176)
      const fx = (found.effects || []).map((x) => t("nl_fx_" + x.code, { ...x,
        where: (x.where || []).map((w) => w.playlist != null ? t("nl_fx_playlist", { id: w.playlist }) : t("nl_fx_button", { menu: w.menu, button: w.button })).join(t("nl_fx_sep")),
        pages: (x.pages || []).map((g) => t("nl_fx_page", { id: g })).join(t("nl_fx_sep")) }));
      $("#nl-preview").innerHTML = `${esc(t(found.menu_id ? "nl_found" : "nl_found_only", { n: found.chapters.length }))}<pre class="log">${found.chapters.map((c, i) =>
        `${String(i + 1).padStart(2, "0")}  ${clock(c.time)}  ${esc(c.name ?? (found.head && !i ? t("nl_head_row") : ""))}`).join("\n")}</pre>`
        + (fx.length ? `<div class="hint warn" id="nl-effects">${esc(t("nl_fx_head"))}<ul>${fx.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : "");
      $("#nl-ok").disabled = false;
      box.scrollIntoView({ block: "nearest" });
    } catch (e) {
      if (reading === body.plan) reading = null;
      if (!box.isConnected || mine !== asked) return;
      found = null; answered = true;
      // (the parts and the names not as many: said with the dialog's own words)
      const d = e.data || {};
      // (with "no attack" marks, the count that must agree is the names
      // less the marks: the server's "expected")
      const expected = typeof d.expected === "number" ? d.expected : d.names;
      box.textContent = Array.isArray(d.parts) && typeof d.names === "number"
        ? t("nl_mismatch", { names: expected, parts: d.parts.length }) + " "
          + t((d.parts.length > expected ? (by === "silence" ? "nl_fewer_silence" : "nl_fewer_match") : (by === "silence" ? "nl_more_silence" : "nl_more_match")) + (by !== "silence" && d.first_at_play ? "_head" : ""))
          + (typeof d.edge_start === "number" && d.edge_start !== d.edge_end ? " " + t("nl_edge_said2", { a: d.edge_start, b: d.edge_end })
            : typeof d.edge === "number" && d.edge !== 1 ? " " + t("nl_edge_said", { s: d.edge }) : "")
          + (by !== "silence" ? " " + t("nl_noattack_hint") : "")
        : nlError(e);
      box.scrollIntoView({ block: "nearest" });
    } finally { if (box.isConnected && mine === asked && $("#nl-find")) $("#nl-find").disabled = false; }
  };
  $("#nl-ok").onclick = () => {
    const r = found;
    if (!r) return;
    // the project as the server made it from this one: the chapters, the
    // menus of names in their places, links to pages a longer list had moved
    // to the first; not put in over a change made meanwhile (§155)
    if (JSON.stringify(P()) !== r.sent) { reset(); $("#nl-preview").textContent = t("nl_changed"); return; }
    closeModal();
    // (names put on two lines by hand keep their break; §458)
    const breaks = Object.fromEntries(chapterEntries(P().titles.find((y) => y.id === ti.id)).filter((c) => c.broken).map((c) => [c.name, c.broken]));
    commit((p) => {
      for (const k of Object.keys(p)) if (!(k in r.project)) delete p[k];
      Object.assign(p, r.project);
      const x = p.titles.find((y) => y.id === ti.id);
      setChapters(x, r.chapters.map((c) => ({ time: c.time, name: c.name, broken: breaks[oneLine(c.name || "")], poster: c.poster == null ? null : parseTime(c.poster) })));
    });
    // (the "no attack" names got no chapter: said after the write, with
    // what to do by hand; no position is guessed for them)
    if ((r.unplaced || []).length) alert(t("nl_unplaced_head") + "\n"
      + r.unplaced.map((u) => `${String(u.index + 1).padStart(2, "0")}  ${u.name}`).join("\n")
      + "\n\n" + t("nl_unplaced_how"));
  };
}
// File > Replace asset: every use of one file in the project points to another
const MEDIA_RE = /\.(mp4|m4v|mov|mkv|avi|mpe?g|m2ts|mts|ts|vob|webm|dv|m2v|wav|aiff?|mp3|m4a|aac|ac3|dts|flac|mp2|mpa|wma|png|jpe?g|bmp|tiff?|gif|tga|webp|srt|vtt|ass|ssa|scc|psd|psb|ttf|otf|ttc)$/i;
function assetRefs(p = P()) {
  const uses = new Map();
  const walk = (v) => {
    if (typeof v === "string") { if (MEDIA_RE.test(v)) uses.set(v, (uses.get(v) || 0) + 1); }
    else if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === "object") Object.values(v).forEach(walk);
  };
  walk(p);
  return uses;
}
function replaceAssetRefs(p, from, to) {
  const walk = (v) => {
    if (Array.isArray(v)) { v.forEach((x, i) => { v[i] = walk(x); }); return v; }
    if (v && typeof v === "object") { for (const k of Object.keys(v)) v[k] = walk(v[k]); return v; }
    return v === from ? to : v;
  };
  walk(p);
}
function replaceAssetBox(from) {
  const uses = assetRefs(), have = new Set(S.media.map((m) => m.path));
  const refs = [...uses.keys()].sort((a, b) => (have.has(a) - have.has(b)) || a.localeCompare(b));   // missing first
  if (!refs.length) { openModal(`<h2>${t("cmd_replace_asset")}</h2><p class="hint">${esc(t("ra_none"))}</p>`); return; }
  const cur = from && uses.has(from) ? from : refs[0];
  openModal(`<h2>${t("cmd_replace_asset")}</h2>
    <label class="field"><span>${t("ra_what")}</span><select id="ra-from">${refs.map((r) => `<option value="${esc(r)}" ${r === cur ? "selected" : ""}>${esc(r)}${have.has(r) ? "" : ` — ⚠ ${esc(t("ra_missing"))}`}</option>`).join("")}</select></label>
    <label class="field"><span>${t("ra_with")}</span><span class="row"><select id="ra-to"><option value="">${esc(t("ra_pick"))}</option>${S.media.map((m) => `<option value="${esc(m.path)}">${esc(m.path)}</option>`).join("")}</select><button class="small shrink" id="ra-choose">${esc(t("ra_choose"))}</button></span></label>
    <div class="hint" id="ra-uses"></div><div class="hint">${esc(t("ra_hint"))}</div>
    <div class="dlg-buttons"><span class="spacer"></span><button id="ra-ok" class="primary" ${S.media.length ? "" : "disabled"}>OK</button></div>`);
  const upd = () => {
    $("#ra-uses").textContent = t("ra_uses", { n: uses.get($("#ra-from").value) || 0 });
    // (a file of the same name elsewhere is offered; any other is the person's to pick; §459)
    const base = (x) => x.replace(/^.*\//, ""), from = $("#ra-from").value;
    const same = S.media.find((m) => m.path !== from && base(m.path) === base(from));
    if (same && !$("#ra-to").value) $("#ra-to").value = same.path;
    $("#ra-ok").disabled = !$("#ra-to").value;
  };
  $("#ra-from").onchange = () => { $("#ra-to").value = ""; upd(); };
  $("#ra-to").onchange = () => { $("#ra-ok").disabled = !$("#ra-to").value; }; upd();
  $("#ra-choose").onclick = (e) => { e.preventDefault(); const was = $("#ra-from").value; pickUpload("", false, ([path]) => { if (path === was) { closeModal(); renderAll(); return; } replaceAssetBox(was); $("#ra-to").value = path; $("#ra-ok").disabled = false; }); };
  $("#ra-ok").onclick = () => {
    const a = $("#ra-from").value, b = $("#ra-to").value;
    closeModal();
    if (!b || a === b) return;
    commit((p) => replaceAssetRefs(p, a, b));
    S.probes = {}; S.preview = null;
    renderAll(); refreshEncodeStatus();
  };
}
// Edit > Edit menu in Photoshop: open the menu's .psd; when it is saved
// there, the Menu Viewer offers to import it again
function editPsd() {
  const menu = curMenu();
  if (!menu?.psd) return;
  api("/api/stat?" + new URLSearchParams({ path: menu.psd })).then((st) => { S.psdWatch = { menu: menu.id, path: menu.psd, mtime: st.mtime }; watchPsd(); }).catch(() => {});
  api("/api/open", { method: "POST", body: { path: menu.psd } })
    .then((r) => { if (!r.opened) alert(t("open_failed")); })
    .catch((e) => alert(errText(e)));
}
function watchPsd() {
  clearTimeout(S.psdTimer);
  const w = S.psdWatch;
  if (!w || !P()) return;
  S.psdTimer = setTimeout(async () => {
    try {
      const st = await api("/api/stat?" + new URLSearchParams({ path: w.path }));
      if (st.mtime && w.mtime && st.mtime !== w.mtime) {
        w.mtime = st.mtime; S.psdChanged = w.menu;
        if (S.sel.view === "menu" && S.sel.id === w.menu) renderMain();
      }
    } catch (e) { /* the file went away: keep watching */ }
    watchPsd();
  }, 2000);
}
// Keys of the Timeline viewer as the classic apps' help lists them (not in the menus): Home / End,
// ← / → a frame, ⇧* on the keypad or ⌘⇧8 / Ctrl+Shift+8 the poster frame, ⌘. / keypad + − zoom
function timelineKeys(e) {
  if (!inTitle() || !S.titleSeek || !S.tl?.fps) return false;
  const ti = curTitle(), now = S.playhead[ti.id] || 0, fps = S.tl.fps, plain = !(e.metaKey || e.ctrlKey || e.altKey);
  const go = (time) => { e.preventDefault(); S.titleSeek(Math.round(time * fps) / fps); return true; };
  if (plain && !e.shiftKey && e.key === "Home") return go(0);
  if (plain && !e.shiftKey && e.key === "End") return go(Math.max(0, S.tl.dur - 1 / fps));
  if (plain && !e.shiftKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) return go(now + (e.key === "ArrowLeft" ? -1 : 1) / fps);
  if ((e.shiftKey && e.code === "NumpadMultiply" && plain) || (modKey(e) && e.shiftKey && !e.altKey && e.code === "Digit8")) {
    if (ti.slideshow) return false;
    e.preventDefault(); setPosterFrame(); return true;
  }
  const zoom = (f) => { e.preventDefault(); S.tlZoom = Math.max(1, Math.min(64, (S.tlZoom || 1) * f)); renderTimeline(); return true; };
  if (modKey(e) && !e.shiftKey && !e.altKey && e.code === "Period") return zoom(2);
  if (plain && e.code === "NumpadAdd") return zoom(2);
  if (plain && e.code === "NumpadSubtract") return zoom(0.5);
  return false;
}
// Keys of the Project panel when it is the panel in use: ↑ / ↓ the item above / below (an
// item opens as it is chosen, an asset shows its properties), Home / End the top / bottom
function projectKeys(e) {
  if (S.activeFrame !== "left" || (S.leftTab || "project") !== "project" || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return false;
  const sb = $("#sidebar"), onRow = !!document.activeElement?.matches?.(PROJECT_ROWS) && sb.contains(document.activeElement);
  // (the disc's settings are the disc at the top again: passed over, or ↓ would stay between the two)
  const rows = [...sb.querySelectorAll(PROJECT_ROWS)].filter((r) => r.dataset.view !== "settings");
  if ((e.key === "Home" || e.key === "End") && !(onRow && rows.length)) { e.preventDefault(); sb.scrollTop = e.key === "Home" ? 0 : sb.scrollHeight; return true; }
  if (!["ArrowUp", "ArrowDown", "Home", "End"].includes(e.key) || !rows.length) return false;
  e.preventDefault();
  // (a row with focus: Home / End the first and last row, as a list has it; §212)
  const at = rows.indexOf(chosenRow(rows));
  const next = e.key === "Home" ? rows[0] : e.key === "End" ? rows[rows.length - 1]
    : rows[Math.max(0, Math.min(rows.length - 1, at < 0 ? 0 : at + (e.key === "ArrowDown" ? 1 : -1)))];
  next.click(); S.activeFrame = "left";
  $("#sidebar").querySelector(".nav-item.active, .media-item.selected")?.scrollIntoView({ block: "nearest" });
  return true;
}
function jumpChapter(dir) {
  const ti = curTitle(), chapters = chaptersOf(ti), now = S.playhead[ti.id] || 0;
  const to = dir > 0 ? chapters.find((c) => c > now + 0.01) : [...chapters].reverse().find((c) => c < now - 0.01);
  if (to != null) S.titleSeek(to); else if (dir < 0) S.titleSeek(0);
}
function zoomMenu(dir) {
  const steps = [0.5, 1, 1.5, 2, 3], cur = S.menuZoom || 1;
  S.menuZoom = dir > 0 ? (steps.find((z) => z > cur + 0.01) || 3) : (steps.filter((z) => z < cur - 0.01).pop() || 0.5);
  renderMain();
}
function newTitleFromMedia() {
  const vids = mediaOf("video");
  openModal(`<h2>${t("cmd_new_timeline")}</h2><p class="hint">${esc(t("new_timeline_hint"))}</p>
    <div style="display:flex;flex-direction:column;gap:6px">${vids.map((v) => `<button data-newtl="${esc(v)}">${esc(v.replace(/^media\//, ""))}</button>`).join("")}</div>`);
  document.querySelectorAll("[data-newtl]").forEach((b) => (b.onclick = () => { closeModal(); mediaAction("title", b.dataset.newtl); }));
}
function runCommand(id, via = "menu") {
  return !!startCommand(id, via);
}
// a command run: null when it cannot be now, else { ran: what its run
// returned (a promise for one that asks the server before its dialog opens) }
function startCommand(id, via = "menu") {
  const c = COMMANDS[id];
  if (!c || !c.run || (c.when && !c.when())) return null;
  closePopups();
  return { ran: c.run(via) };
}
window.oncemoreCommand = (id) => runCommand(id, "menu");
function keyParts(spec) { return spec === "+" ? ["+"] : spec.split("+"); }
function keyLabel(spec) {
  const names = IS_MAC ? { mod: "⌘", ctrl: "⌃", shift: "⇧", alt: "⌥", delete: "⌫", space: "Space", pageup: "PgUp", pagedown: "PgDn" } : { mod: "Ctrl", ctrl: "Ctrl", shift: "Shift", alt: "Alt", delete: "Delete", space: "Space", pageup: "PgUp", pagedown: "PgDn" };
  // (as menus write them: ⌃⌥⇧⌘ on a Mac, Ctrl+Alt+Shift elsewhere)
  const order = IS_MAC ? { ctrl: 0, alt: 1, shift: 2, mod: 3 } : { mod: 0, ctrl: 0, alt: 1, shift: 2 };
  const parts = keyParts(spec).sort((a, b) => (order[a] ?? 9) - (order[b] ?? 9)).map((p) => names[p] || p.toUpperCase());
  return IS_MAC ? parts.join("") : parts.join("+");
}
function keyMatches(spec, e) {
  const parts = keyParts(spec), key = parts[parts.length - 1];
  const want = { mod: parts.includes("mod"), shift: parts.includes("shift"), alt: parts.includes("alt") };
  if (key === "*") return !(e.metaKey || e.ctrlKey || e.altKey) && !(e.shiftKey && e.code === "NumpadMultiply")
    && (e.key === "*" || (e.shiftKey && e.code === "Digit8"));      // (Shift+8, as the classic apps' help has it)
  if (["?", "+", "-"].includes(key)) return e.key === key && !(e.metaKey || e.ctrlKey || e.altKey);
  if (want.mod !== modKey(e) || want.shift !== e.shiftKey || want.alt !== e.altKey) return false;
  if (IS_MAC && parts.includes("ctrl") !== e.ctrlKey) return false;        // (⌃ is a key of its own there)
  if (key === "delete") return e.key === "Delete" || e.key === "Backspace";
  if (key === "space") return e.code === "Space";
  if (key === "pageup" || key === "pagedown") return e.key === { pageup: "PageUp", pagedown: "PageDown" }[key];
  if (key === "[" || key === "]") return e.code === (key === "[" ? "BracketLeft" : "BracketRight");
  if (key === ",") return e.code === "Comma";
  if (/^f[0-9]+$/.test(key)) return e.key === key.toUpperCase();
  if (key === ";") return e.code === "Semicolon";
  if (/^[0-9]$/.test(key)) return e.code === "Digit" + key;
  return e.code === "Key" + key.toUpperCase();
}
// (copy, cut and paste keys are left to the browser, whose copy / cut / paste
// event then runs them with the system clipboard; §205)
const CLIPBOARD_KEYS = ["copy", "cut", "paste"];
function commandKeys(e) {
  for (const [id, c] of Object.entries(COMMANDS)) {
    if (!c.key || c.app || !keyMatches(c.key, e)) continue;
    if (CLIPBOARD_KEYS.includes(id)) return true;
    if (c.when && !c.when()) return false;
    e.preventDefault();
    runCommand(id, "key");
    return true;
  }
  return false;
}
// -- the menu bar and right-click menus: one kind of pop-up list
function closePopups() { document.querySelectorAll(".popup").forEach((x) => x.remove()); $("#menubar")?.querySelectorAll(".open").forEach((b) => b.classList.remove("open")); }
function popupLevel(pop) { return Number(pop.dataset.level || 0); }
function closeSubs(pop) {
  document.querySelectorAll(".popup").forEach((x) => { if (popupLevel(x) > popupLevel(pop)) x.remove(); });
  pop.querySelectorAll(".has-sub.open").forEach((b) => b.classList.remove("open"));
}
// items: {label, key, disabled, danger, checked, run} | {label, sub: items} | "-"
function openPopup(x, y, items, parent = null) {
  if (!parent) closePopups();
  const pop = document.createElement("div");
  pop.className = "popup" + (parent ? " sub" : ""); pop.setAttribute("role", "menu");
  if (!parent) pop._from = document.activeElement !== document.body ? document.activeElement : null;
  pop.dataset.level = parent ? popupLevel(parent) + 1 : 0;
  const checks = items.some((it) => it !== "-" && it.checked !== undefined && it.checkable);
  pop.innerHTML = items.map((it, k) => it === "-" ? `<div class="sep"></div>`
    : `<button role="${it.checkable ? "menuitemcheckbox" : "menuitem"}" data-k="${k}" class="${it.danger ? "danger" : ""} ${it.sub ? "has-sub" : ""}" ${it.disabled ? "disabled" : ""} ${it.disabled && it.why ? `title="${esc(it.why)}"` : ""}
        ${it.sub ? 'aria-haspopup="true"' : ""} ${it.checkable ? `aria-checked="${!!it.checked}"` : ""}>${checks ? `<span class="check" aria-hidden="true">${it.checked ? "✓" : ""}</span>` : ""}<span class="lbl">${esc(it.label)}</span><span class="key">${it.sub ? "▸" : esc(it.key || "")}</span></button>`).join("");
  document.body.appendChild(pop);
  const r = pop.getBoundingClientRect();
  if (parent && x + r.width > innerWidth - 4) x = parent.getBoundingClientRect().left - r.width + 2;   // (no room on the right)
  pop.style.left = `${Math.max(4, Math.min(x, innerWidth - r.width - 4))}px`;
  pop.style.top = `${Math.max(4, Math.min(y, innerHeight - r.height - 4))}px`;
  pop.querySelectorAll("[data-k]").forEach((b) => {
    const it = items[Number(b.dataset.k)];
    if (it.sub) {
      const openSub = () => {
        if (b.classList.contains("open")) return;
        closeSubs(pop); b.classList.add("open");
        const br = b.getBoundingClientRect();
        openPopup(br.right - 2, br.top - 4, it.sub, pop);
      };
      b.onmouseenter = openSub;
      b.onclick = (ev) => { ev.stopPropagation(); openSub(); };
    } else {
      b.onmouseenter = () => closeSubs(pop);
      // (focus goes back to the menu bar's item the menu came from before
      // the command runs, so a dialog it opens gives focus back there; §210)
      b.onclick = (ev) => { ev.stopPropagation(); const from = popupFrom(); closePopups(); from?.focus({ preventScroll: true }); it.run(); };
    }
  });
  // from the keyboard (§210): ↑ / ↓ (Home / End) go through the items, → opens a submenu and
  // ← closes it, Esc closes the menus and gives focus back where it was, Tab closes them
  pop.addEventListener("keydown", (e) => {
    if (imeComposing(e)) return;
    const items = [...pop.querySelectorAll(":scope > button:not(:disabled)")], at = items.indexOf(document.activeElement);
    const go = (el) => { e.preventDefault(); e.stopPropagation(); el?.focus(); };
    if (e.key === "ArrowDown") return go(items[at < 0 || at === items.length - 1 ? 0 : at + 1]);
    if (e.key === "ArrowUp") return go(items[at <= 0 ? items.length - 1 : at - 1]);
    if (e.key === "Home" || e.key === "End") return go(items[e.key === "Home" ? 0 : items.length - 1]);
    if (e.key === "ArrowRight" && document.activeElement?.classList.contains("has-sub")) {
      document.activeElement.click();
      return go([...document.querySelectorAll(".popup")].find((x) => popupLevel(x) === popupLevel(pop) + 1)?.querySelector("button:not(:disabled)"));
    }
    if (e.key === "ArrowLeft" && parent) {
      const opener = parent.querySelector(".has-sub.open");
      closeSubs(parent);
      return go(opener);
    }
    if (e.key === "Escape") {
      const from = popupFrom();
      closePopups();
      return go(from);
    }
    if (e.key === "Tab") { closePopups(); }
  });
  return pop;
}
// the element a menu was opened from (the menu bar's item, or what had focus when it opened)
function popupFrom() {
  const root = [...document.querySelectorAll(".popup")].find((x) => popupLevel(x) === 0);
  return root?._from?.isConnected ? root._from : null;
}
const cmdItem = (id) => {
  const c = COMMANDS[id];
  return { id, label: c.label ? c.label() : t("cmd_" + id), key: c.key ? keyLabel(c.key) : "", spec: c.key || "",
    checkable: !!c.on, checked: c.on ? !!c.on() : undefined, disabled: c.app ? false : c.when ? !c.when() : false, run: () => runCommand(id) };
};
// (a greyed command that can say why does, in its tooltip; §193)
const cmdWhy = (it) => { const c = COMMANDS[it.id], k = it.disabled && c?.why ? c.why() : null; return k ? t(k) : ""; };
function renderMenubar() {
  const bar = $("#menubar");
  bar.hidden = IN_APP;                        // the Mac app has its own menu bar
  bar.innerHTML = MENUBAR.map(([label], k) => `<button data-mb="${k}" aria-haspopup="true">${esc(t(label))}</button>`).join("");
  const open = (b, keys = false) => {
    const [, ids] = MENUBAR[Number(b.dataset.mb)], r = b.getBoundingClientRect();
    const pop = openPopup(r.left, r.bottom + 2, menuItems(ids));
    pop.classList.add("from-bar"); pop._from = b;
    b.classList.add("open");
    // (from the keyboard the first item takes focus; ← / → go to the menu beside it; §210)
    if (keys) pop.querySelector("button:not(:disabled)")?.focus();
    pop.addEventListener("keydown", (e) => {
      if (e.defaultPrevented || (e.key !== "ArrowLeft" && e.key !== "ArrowRight") || document.activeElement?.classList.contains("has-sub")) return;
      const all = [...bar.querySelectorAll("[data-mb]")], k = all.indexOf(b);
      e.preventDefault();
      open(all[(k + (e.key === "ArrowRight" ? 1 : all.length - 1)) % all.length], true);
    });
  };
  bar.querySelectorAll("[data-mb]").forEach((b) => {
    // (ev.detail 0: Enter or Space, not a click)
    b.onclick = (ev) => { ev.stopPropagation(); if (b.classList.contains("open")) closePopups(); else open(b, ev.detail === 0); };
    b.onkeydown = (ev) => { if (ev.key === "ArrowDown" && !imeComposing(ev)) { ev.preventDefault(); ev.stopPropagation(); open(b, true); } };
    b.onmouseenter = () => { if (bar.querySelector(".open") && !b.classList.contains("open")) open(b); };
  });
  postMenuSpec();
}
function itemMenu(kind, id) {
  const list = P()[LISTS[kind]] || [], i = list.findIndex((y) => y.id === id);
  const auto = i < 0 && kind === "menu" && generatedMenus().find((g) => g.id === id);
  if (auto) return [{ label: t("open"), run: () => select(kind, id) }, "-", ...autoMenuActions(auto.title)];
  if (i < 0) return null;
  return [
    { label: t("open"), run: () => select(kind, id) },
    ...(kind !== "playlist" ? [{ label: t("cmd_duplicate"), run: () => duplicateItem(kind, id) }] : []),
    ...(kind === "title" ? [{ label: t("cmd_transcode_title"), disabled: !!S.transcoding, run: () => transcode([id]) }] : []),
    "-",
    { label: t("move_up"), disabled: i === 0, run: () => moveItem(kind, id, -1) },
    { label: t("move_down"), disabled: i === list.length - 1, run: () => moveItem(kind, id, 1) },
    { label: t("set_first_play"), disabled: P().disc.first_play === `${kind}:${id}`, run: () => setFirstPlay(kind, id) },
    "-",
    { label: t("delete"), danger: true, run: () => deleteItem(kind, id) },
  ];
}
function mediaMenu(path) {
  const item = S.media.find((m) => m.path === path);
  if (!item) return null;
  const menu = S.sel.view === "menu" ? curMenu() : null, out = [];
  if (item.kind === "video") { out.push({ label: t("add_as_title"), run: () => mediaAction("title", path) }); if (menu) out.push({ label: t("use_as_video_bg"), run: () => mediaAction("vbg", path) }); }
  if (item.kind === "image") { if (menu) out.push({ label: t("use_as_bg"), run: () => mediaAction("bg", path) }, { label: t("place_on_menu"), run: () => placeMenuPicture(path) }); out.push({ label: t("new_menu_with_bg"), run: () => mediaAction("newmenu", path) }); }
  if (item.kind === "audio") out.push({ label: t("add_as_title"), run: () => mediaAction("title", path) });
  if (item.kind === "audio" && menu) out.push({ label: t("use_as_music"), run: () => mediaAction("music", path) });
  if (item.kind === "design") out.push({ label: t("make_menu_from_psd"), run: () => mediaAction("psd", path) });
  if (out.length) out.push("-");
  out.push({ label: t("cmd_replace_asset"), disabled: !assetRefs().has(path), run: () => replaceAssetBox(path) });
  out.push({ label: t("reveal_file"), run: () => api("/api/reveal", { method: "POST", body: { path } }).catch((e) => alert(errText(e))) });
  out.push("-", { label: t("remove_media"), danger: true, run: () => removeMedia(mediaChoice().includes(path) ? mediaChoice() : path) });
  return out;
}
// Remove from project (the media list's shortcut menu, its trash button, Delete): a file
// nothing uses is moved to removed/ in the project folder, where it can be put back from;
// one in use is refused, with the way to point its uses elsewhere first (§174)
// Several files chosen (Cmd/Ctrl-click) go with one question: those in use
// are left and named in it; File > Remove unused files takes every file
// nothing uses (§335)
async function removeMedia(paths, unusedOnly = false) {
  paths = Array.isArray(paths) ? paths : [paths];
  const refs = assetRefs(), short = (p) => p.replace(/^media\//, "");
  const used = paths.filter((p) => refs.get(p)), go = paths.filter((p) => !refs.get(p));
  if (paths.length === 1 && used.length) { alert(t("remove_media_used", { x: short(used[0]), n: refs.get(used[0]) })); return; }
  if (!go.length) { alert(t(unusedOnly ? "remove_unused_none" : "remove_media_all_used", { n: used.length })); return; }
  const ask = go.length === 1 && !used.length ? t("remove_media_confirm", { x: short(go[0]) })
    : t("remove_media_confirm_n", { n: go.length, x: go.map(short).join("\n") }) + (used.length ? "\n\n" + t("remove_media_kept", { x: used.map(short).join(t("nl_fx_sep")) }) : "");
  if (!confirm(ask)) return;
  if (!(await savedOrSay())) return;       // (the server checks the project saved)
  for (const path of go) {
    let r;
    try { r = await api("/api/media_remove", { method: "POST", body: { path } }); }
    catch (e) { alert(errText(e)); break; }
    S.media = r.media; delete S.probes[path];
    if (S.selectedMedia === path) S.selectedMedia = null;
    S.mediaSels = (S.mediaSels || []).filter((x) => x !== path);
  }
  renderSidebar(); renderInspector();
}
// the files in the project's list that nothing in the project uses
const unusedMedia = () => { const refs = assetRefs(); return S.media.filter((m) => !refs.get(m.path)).map((m) => m.path); };
function stageMenu(el) {
  const k = { kind: el.dataset.kind, i: Number(el.dataset.i) };
  if (!(S.sels || []).some((x) => x.kind === k.kind && x.i === k.i)) { S.element = k; S.sels = [k]; renderMain(); renderInspector(); }
  return [
    ...(chapterPicture() ? [{ label: t("cm_edit_label"), run: () => editChapterPicture() }] : []),
    ...(k.kind === "button" && S.sels.length === 1 ? [{ label: t("choose_link"), key: keyLabel("mod+l"), run: () => $("#inspector select[data-k=action]")?.focus() }, "-"] : []),
    { label: t("cmd_duplicate"), key: keyLabel("mod+d"), run: () => duplicateElements(false) },
    { label: t("copy"), key: keyLabel("mod+c"), run: copyElements },
    { label: t("paste"), key: keyLabel("mod+v"), disabled: !S.clip?.length, run: () => duplicateElements(true) },
    "-",
    { label: t("delete"), key: keyLabel("delete"), danger: true, run: deleteElements },
  ];
}
// the right-click menu of a row of the panels, a file or an object of the menu
function contextItems(target) {
  const chapter = chapterAt(target);
  if (chapter) return chapter;
  const nav = target.closest(".nav-item[data-view]"), media = target.closest(".media-item[data-media]"), el = target.closest(".stage .el[data-kind]");
  return nav && LISTS[nav.dataset.view] ? itemMenu(nav.dataset.view, nav.dataset.id) : media ? mediaMenu(media.dataset.media) : el ? stageMenu(el)
    : target.closest(".stage") && curMenu() ? [{ label: t("ctx_add_button"), run: addMenuButton }, { label: t("paste"), key: keyLabel("mod+v"), disabled: !S.clip?.length, run: () => duplicateElements(true) }] : null;
}
// Shift+F10 and the ContextMenu key (§212): the right-click menu of what has focus or is
// chosen (the row with focus, the panel in use's chosen row, the menu's chosen object),
// placed under it, its first item taking focus; Esc gives focus back
function contextKeys(e) {
  const plain = !e.metaKey && !e.ctrlKey && !e.altKey;
  if (!(e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey && plain))) return false;
  const a = document.activeElement;
  if (a?.closest?.(".popup")) return false;
  let target = a?.closest?.(PROJECT_ROWS) || a?.closest?.("[data-spot], .chapter-list li") || null;
  if (!target && S.activeFrame === "left") target = chosenRow([...$("#sidebar").querySelectorAll(PROJECT_ROWS)]);
  if (!target && S.sel.view === "menu" && S.element) target = document.querySelector(`.stage .el[data-kind="${S.element.kind}"][data-i="${S.element.i}"]`);
  const items = target && contextItems(target);
  e.preventDefault();             // (Shift+F10 is the browser's own context menu otherwise)
  if (!items) return true;
  target.scrollIntoView({ block: "nearest" });
  const r = target.getBoundingClientRect();
  const pop = openPopup(r.left + Math.min(16, r.width / 2), r.bottom + 2, items);
  pop._from = a && a !== document.body ? a : target.closest("[tabindex]");
  pop.querySelector("button:not(:disabled)")?.focus();
  S.keyMenuAt = Date.now();
  return true;
}
document.addEventListener("pointerdown", (ev) => {
  S.keyMenuAt = 0;
  // (a row of the Project panel no longer takes the keys: Delete is for what is chosen on the menu; §451)
  if (ev.target.closest?.(".stage") && document.activeElement?.matches?.(PROJECT_ROWS)) document.activeElement.blur();
}, true);
document.addEventListener("contextmenu", (ev) => {
  // (the browser's own event after Shift+F10 or the ContextMenu key: the menu is open already)
  if (S.keyMenuAt && Date.now() - S.keyMenuAt < 1000) { S.keyMenuAt = 0; ev.preventDefault(); return; }
  if (!P() || ev.target.closest("input, textarea, select")) return;
  // ⌘-Control-click on a Mac, Ctrl + right click elsewhere: the objects under the pointer, to
  // pick one that is covered (the classic apps' "Show menu layers")
  if ((IS_MAC ? ev.metaKey && ev.ctrlKey : ev.ctrlKey) && ev.target.closest?.(".stage")) {
    const under = document.elementsFromPoint(ev.clientX, ev.clientY).filter((n) => n.matches?.(".stage .el[data-kind]"));
    const mm = curMenu();
    if (under.length && mm) {
      ev.preventDefault();
      const name = (k, it) => ({ button: it.label || it.id, text: it.text, image: (it.file || "").replace(/^media\//, ""), shape: `${t("rectangle")} ${k.i + 1}` }[k.kind]);
      openPopup(ev.clientX, ev.clientY, under.map((n) => {
        const k = { kind: n.dataset.kind, i: Number(n.dataset.i) }, it = elementList(mm, k.kind)[k.i];
        return { label: name(k, it), run: () => { S.element = k; S.sels = [k]; renderMain(); renderInspector(); } };
      }));
      return;
    }
  }
  const items = contextItems(ev.target);
  if (!items) {
    if (IN_APP) ev.preventDefault();      // (not the web view's Reload / Back menu in a Mac app)
    return;
  }
  ev.preventDefault();
  openPopup(ev.clientX, ev.clientY, items);
});
document.addEventListener("click", (ev) => { if (!ev.target.closest(".popup")) closePopups(); });
// pick whips in Properties (button link, title end action, first play)
document.addEventListener("pointerdown", (ev) => {
  const w = ev.target.closest?.("[data-whip]");
  if (!w || !P() || secondaryClick(ev)) return;
  const key = w.dataset.whip, view = S.sel.view, id = S.sel.id, el = S.element;
  startWhip(ev, (action) => commit((p) => {
    if (key === "first_play") p.disc.first_play = action;
    else if (key === "end_action" && view === "title") p.titles.find((x) => x.id === id).end_action = action;
    else if (key === "action" && view === "menu" && el?.kind === "button") {
      const mm = p.menus.find((x) => x.id === id);
      if (action === `menu:${mm.id}`) return;                     // not to itself
      mm.buttons[el.i].action = action;
    }
  }), w);
});
window.addEventListener("blur", closePopups);
// A file replaced while the person was in another app: what was read of it is
// read again (§459). Its stamps are taken on the way out and compared on the way back.
async function fileStamps() {
  const paths = P() ? [...assetRefs().keys()].slice(0, 200) : [];
  const got = await Promise.all(paths.map((path) => api("/api/stat?" + new URLSearchParams({ path })).then((st) => [path, `${st.exists}:${st.mtime}:${st.bytes}`], () => null)));
  return new Map(got.filter(Boolean));
}
window.addEventListener("blur", () => { S.stamps = { dir: S.dir, of: fileStamps() }; });
window.addEventListener("focus", async () => {
  const was = S.stamps; S.stamps = null;
  if (!was || !P() || was.dir !== S.dir) return;
  const before = await was.of, now = await fileStamps();
  const changed = [...now].filter(([k, v]) => before.has(k) && before.get(k) !== v).map(([k]) => k);
  if (!changed.length || !P() || was.dir !== S.dir) return;
  try {
    const r = await api("/api/state");
    if (r.dir !== S.dir) return;
    S.media = r.media; S.check = r.check;
  } catch (e) { return; }
  S.fileRev = S.fileRev || {};
  for (const k of changed) { S.fileRev[k] = (S.fileRev[k] || 0) + 1; delete S.probes[k]; }
  S.clipJoins = {}; S.simMenus = {}; S.preview = null;
  sayNote(t("files_read_again", { names: changed.map((k) => k.replace(/^media\//, "")).join(", ") }));
  renderAll(); refreshEncodeStatus();
});

$("#search").oninput = (ev) => { S.search = ev.target.value; if ((S.leftTab || "project") !== "project") { S.leftTab = "project"; renderLeft(); } else renderSidebar(); };
function toggleTheme() { store.set("theme", themeNow() === "light" ? "dark" : "light"); applyTheme(); }
function toggleLang() { setLang(LANG === "ja" ? "en" : "ja"); renderAll(); }
applyTheme();
applyBrightness();
initSplitters();
// (the backdrop closes a dialog when pressed and let go on it: a selection
// dragged out of the dialog, or a dialog that shrank under the pointer, closed
// it and lost what it had found; §155)
let modalDown = null;
$("#modal").addEventListener("mousedown", (e) => { modalDown = e.target; });
$("#modal").addEventListener("click", (e) => {
  if (e.target.classList.contains("modal-close") || (e.target.id === "modal" && modalDown === e.target)) closeModal();
  modalDown = null;
});
$("#modal").addEventListener("keydown", (e) => {
  if (e.key !== "Tab") return;
  const f = modalFocusables();
  if (!f.length) return;
  const i = f.indexOf(document.activeElement);
  if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
  else if (!e.shiftKey && (i === f.length - 1 || i < 0)) { e.preventDefault(); f[0].focus(); }
});
window.addEventListener("keydown", (e) => {
  // (Enter or Esc while an input method composes: the composition's, not the app's)
  if (imeComposing(e)) return;
  const inField = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
  if (e.key === "Escape") { closeModal(); closePopups(); }
  if (inField || !$("#modal").hidden && e.key !== "?") return;
  if (document.activeElement?.closest?.("#sim-screen")) return;     // the simulator's remote keys
  if (P() && contextKeys(e)) return;
  if (P() && projectKeys(e)) return;
  const tool0 = S.tool || "select";
  if (P() && commandKeys(e)) {
    // a tool key held down chooses the tool only while it is held, as in the classic apps
    if (!e.repeat && (S.tool || "select") !== tool0) S.spring = { code: e.code, from: tool0, at: Date.now() };
    return;
  }
  if (!P() && e.key === "?") { shortcutsSheet(); return; }
  if (P() && timelineKeys(e)) return;
  stageKeys(e);
});
window.addEventListener("keyup", (e) => {
  const sp = S.spring;
  if (!sp || e.code !== sp.code) return;
  S.spring = null;
  if (Date.now() - sp.at > 400 && inMenu()) setTool(sp.from);
});
window.addEventListener("resize", () => { if (S.sel.view === "menu") renderMain(); });
// Re-rendering replaces panels with innerHTML. When that removes a text field
// the person was typing in, the browser fires its change event right then; the
// handler commits and renders the same panel again, inside the first render,
// which then fails ("the node to be removed is no longer a child"). A render
// asked for by such an event is therefore run just after the current one.
let renderDepth = 0, eventInRender = false;
for (const type of ["change", "blur", "focusout"]) {
  document.addEventListener(type, () => {
    if (renderDepth && !eventInRender) { eventInRender = true; queueMicrotask(() => { eventInRender = false; }); }
  }, true);
}
const outsideRender = (fn) => function (...args) {
  if (renderDepth && eventInRender) { queueMicrotask(() => outsideRender(fn)(...args)); return undefined; }
  renderDepth++;
  try { return fn.apply(this, args); } finally { renderDepth--; }
};
renderAll = outsideRender(renderAll);
renderMain = outsideRender(renderMain);
renderInspector = outsideRender(renderInspector);
renderSidebar = outsideRender(renderSidebar);
renderLeft = outsideRender(renderLeft);
renderLayers = outsideRender(renderLayers);
boot();
