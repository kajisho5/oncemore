"""Editor round trips in Chromium against the native engine (§582)."""
import math
import shutil
import unittest
from pathlib import Path

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Editor(Pages):
    def test_sound_copy_and_lpcm_are_reversible(self):
        original = dict(codec="ac3", gain_db=-4, delay_ms=90, bitrate="384k", denoise_db=6)
        with self.page(self.open(audio=original)) as pg:
            self.title(pg)
            codec = pg.locator("#inspector [data-k='audio.codec']")
            codec.select_option("dts")
            self.assertEqual(self.audio(pg), {"codec": "dts"})
            self.assertTrue(pg.is_disabled("#snd-what"))
            self.assertEqual(pg.input_value("#snd-what"), "picture")
            codec.select_option("ac3")
            self.assertEqual(self.audio(pg), original)
            codec.select_option("lpcm")
            self.assertNotIn("bitrate", self.audio(pg))
            pg.select_option("#inspector [data-k='audio.lpcm_bits']", "24")
            codec.select_option("ac3")
            self.assertEqual(self.audio(pg), original)
            codec.select_option("lpcm")
            self.assertEqual(self.audio(pg)["lpcm_bits"], 24)

    def test_fade_target_and_copy_just_the_start(self):
        with self.page(self.open(more=1)) as pg:
            self.title(pg)
            pg.select_option("#snd-what", "sound")
            self.assertIsNone(pg.evaluate("curTitle().fade"))
            pg.fill("#snd-fade-props [data-sp=in]", "2")
            pg.press("#snd-fade-props [data-sp=in]", "Tab")
            pg.wait_for_function("() => curTitle().fade?.in === 2")
            self.assertEqual(pg.evaluate("curTitle().fade"), {"in": 2, "what": "sound"})
            pg.evaluate("P().titles[1].fade = {what: 'picture', out: 3}")
            pg.click("#snd-fade-all")
            pg.uncheck('[data-detail="fades"][value="out"]')
            pg.uncheck('[data-detail="fades"][value="what"]')
            pg.check("#others-all")
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[1].fade"), {"in": 2, "out": 3, "what": "picture"})

    def test_replace_requires_a_choice_and_compares_files(self):
        d, p = self.show()
        media = Path(d, "media")
        shutil.copyfile(media / "film.mp4", media / "other.mp4")
        (media / "broken.mp4").write_bytes(b"not a movie")
        with self.page(self.serve(d)) as pg:
            self.title(pg)
            pg.evaluate("S.selectedMedia = 'media/other.mp4'; runCommand('replace_asset')")
            self.assertEqual(pg.input_value("#ra-from"), "")
            self.assertIn("other.mp4", pg.inner_text("#ra-need"))
            self.assertTrue(pg.is_disabled("#ra-choose"))
            pg.select_option("#ra-from", "media/film.mp4")
            self.assertFalse(pg.is_disabled("#ra-choose"))
            pg.select_option("#ra-to", "media/broken.mp4")
            pg.wait_for_selector("#ra-error:not(:empty)")
            self.assertTrue(pg.is_disabled("#ra-ok"))
            self.assertEqual(pg.evaluate("curTitle().source"), "media/film.mp4")
            pg.evaluate("""() => {
                S.media.push({path: 'media/folder/film.mp4', kind:'video'});
                replaceAssetBox('media/film.mp4');
            }""")
            self.assertEqual(pg.input_value("#ra-to"), "")
            pg.select_option("#ra-to", "media/other.mp4")
            pg.wait_for_selector("#ra-ok:enabled")
            pg.wait_for_function("""() => [...document.querySelectorAll('#ra-compare img')]
                .filter(img => img.naturalWidth).length === 2""")
            self.assertIn("other.mp4", pg.inner_text("#ra-compare"))
            for field in ("ra-from", "ra-to"):
                pg.click(f'#ra-compare [for="{field}"] img')
                self.assertEqual(pg.evaluate("document.activeElement.id"), field)
            pg.click("#ra-ok")
            pg.wait_for_function("() => curTitle().source === 'media/other.mp4'")

    def test_only_the_selected_use_changes(self):
        d, p = self.show()
        p["titles"].append(dict(p["titles"][0], id="t2", name="media/film.mp4"))
        self.write(d, p)
        media = Path(d, "media")
        shutil.copyfile(media / "film.mp4", media / "new.mp4")
        (media / "text.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
        with self.page(self.serve(d)) as pg:
            self.title(pg)
            pg.evaluate("S.selectedMedia = 'media/film.mp4'; runCommand('replace_asset')")
            self.assertEqual(pg.input_value("#ra-from"), "media/film.mp4")
            self.assertIsNotNone(pg.get_attribute('#ra-to option[value="media/text.srt"]', "disabled"))
            self.assertEqual(pg.locator("[data-use]").count(), 2)
            pg.uncheck('[data-use="0"]')
            pg.select_option("#ra-to", "media/new.mp4")
            pg.click("#ra-ok")
            pg.wait_for_function("() => P().titles[1].source === 'media/new.mp4'")
            self.assertEqual(pg.evaluate("P().titles[0].source"), "media/film.mp4")
            self.assertEqual(pg.evaluate("P().titles[1].name"), "media/film.mp4")
            pg.evaluate("runCommand('undo')")
            self.assertEqual(pg.evaluate("P().titles[1].source"), "media/film.mp4")

    def test_chapters_kept_in_a_playlist(self):
        with self.page(self.open(**{"in": "00:00:03", "out": "00:00:09"},
                                 chapters=[dict(time=f"00:00:0{i}", name=str(i)) for i in (0, 2, 4, 9)])) as pg:
            self.title(pg)
            pg.evaluate("runCommand('chapter_playlist')")
            self.assertIn("(2)", pg.locator("#cp-title option:checked").text_content())
            pg.click("#cp-ok")
            self.assertEqual(pg.evaluate("P().playlists[0].items"), ["t1:1", "t1:2"])
            self.assertEqual(pg.evaluate("playlistChapters(P().titles[0]).map(c => [c.name, c.time])"), [["2", 0], ["4", 1]])
            self.assertIn("00:00:06", pg.inner_text("#pl-sum"))
            self.assertIn("00:00:01", pg.locator(".pl-len").first.inner_text())
            pg.locator('[data-pl-preview="end"]').last.click()
            pg.wait_for_function("() => document.querySelector('#pl-movie')?.readyState >= 2")
            self.assertIn("00:00:06", pg.inner_text("#pl-progress"))
            self.assertIn("00:00:09", pg.inner_text("#pl-progress"))

    def test_both_split_projects_have_readable_local_media(self):
        # Use an extra level so both siblings are owned by the temporary folder.
        d, p = self.show(seconds=3)
        p["titles"].append(dict(p["titles"][0], id="t2"))
        self.write(d, p)
        folder = Path(self.folder(), "show")
        shutil.copytree(d, folder)
        with self.page(self.serve(str(folder))) as pg:
            result = pg.evaluate("api('/api/split_disc', {method:'POST', body:{force:true}})")
        self.assertEqual(len(result["discs"]), 2)
        for disc in result["discs"]:
            project = self.read(disc["folder"])
            rel = project["titles"][0]["source"]
            self.assertEqual(rel, "media/film.mp4")
            self.assertEqual(Path(disc["folder"], rel).read_bytes(), Path(d, rel).read_bytes())
            with self.page(self.serve(disc["folder"])) as pg:
                self.assertGreater(pg.evaluate("probe('media/film.mp4').then(x => x.width)"), 0)
                self.assertTrue(pg.evaluate("""async () => {
                    const img = new Image();
                    img.src = adjustedUrl('media/film.mp4', {brightness: .01}, 160, true);
                    await img.decode();
                    return img.naturalWidth === 160;
                }"""))

    def test_timing_in_the_editor_and_in_the_file(self):
        d, p = self.show(seconds=8)
        p["titles"][0]["subtitles"] = [{"file": "media/test.srt", "lang": "en"}]
        self.write(d, p)
        source = Path(d, "media", "test.srt")
        original = "".join(f"{i}\n00:00:0{i},000 --> 00:00:0{i+1},000\nHello\n\n" for i in (1, 3, 6))
        source.write_text(original, encoding="utf-8")
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            self.title(pg)
            field = pg.locator('[data-sub="0"] [data-k=offset]').first
            field.fill("-0.5")
            field.press("Tab")
            pg.wait_for_function("() => S.cuesNow?.cues[0].start === 1.5")
            self.assertEqual(pg.evaluate("S.cuesNow.cues.map(c => c.start)"), [1.5, 3.5, 6.5])
            self.saved(pg)
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        vtt = Path(out, "titles", "t1.sub1.vtt").read_text(encoding="utf-8")
        for second in (1, 3, 6):
            self.assertIn(f"00:00:0{second}.500", vtt)
        self.assertEqual(source.read_text(encoding="utf-8"), original)

    def test_cue_and_script_destinations(self):
        d, p = self.show()
        p["titles"][0]["subtitles"] = [{"file": "media/test.srt"}]
        Path(d, "media", "test.srt").write_text("1\n00:00:01,000 --> 00:00:03,000\nHello\n", encoding="utf-8")
        p["scripts"] = {"where": "play title:missing;"}
        self.write(d, p)
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            self.title(pg)
            pg.locator(".tl-clip.sub").first.dblclick()
            pg.locator(".cue-dock textarea").first.wait_for()
            self.assertTrue(pg.evaluate("""() => {
                const main = $('#main').getBoundingClientRect(), view = $('#main .viewer').getBoundingClientRect();
                return view.top < main.bottom && view.bottom > main.top;
            }"""))
            pg.click("#cue-back")
            pg.evaluate("""gotoPath("titles[0].end_action (script 'where')")""")
            pg.locator("#scripts .warn", has_text="title:missing").first.wait_for()
            # A closed native select on macOS only exposes its selected text.
            target = pg.locator('[data-scheck] option[value="title:t1"]')
            self.assertIn("title:t1", target.text_content())
            pg.select_option("[data-scheck] select", "title:t1")
            self.assertEqual(pg.input_value("[data-stext]"), "play title:t1;")

    def test_button_appearance_and_cancel(self):
        d, p = self.show()
        p["menus"] = [{"id": "top", "highlight_color": "#FFFF00", "buttons": [
            dict(id="a", label="First", x=100, y=120, color="#ABCDEF", action="title:t1"),
            dict(id="b", label="Second", x=100, y=270, action="stop")]}]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            pg.locator('.stage .el[data-kind="button"]').first.click()
            pg.check('[data-k="hide_normal"]')
            self.assertTrue(pg.evaluate("curMenu().buttons[0].hide_normal"))
            self.assertIsNone(pg.evaluate("curMenu().buttons[1].hide_normal"))
            pg.uncheck('[data-k="hide_normal"]')
            pg.click("#copy-btn-style")
            pg.check('[data-copy-btn="1"]')
            pg.click("#copy-btn-ok")
            self.assertEqual(pg.evaluate("curMenu().buttons[1]"), dict(p["menus"][0]["buttons"][1], color="#ABCDEF"))
            pg.evaluate("colourSetBox()")
            pg.locator('#modal-body [data-cs="highlight_color"]').evaluate(
                "x => { x.value='#123456'; x.dispatchEvent(new Event('change')); }")
            self.assertEqual(pg.evaluate("curMenu().highlight_color"), "#123456")
            pg.keyboard.press("Escape")
            pg.wait_for_function("() => curMenu().highlight_color === '#FFFF00'")
            self.saved(pg)
            self.assertEqual(self.read(d)["menus"][0]["highlight_color"], "#FFFF00")

    def test_angles_skip_shorter_sources(self):
        d, p = self.show(seconds=4)
        for name, length in [("a", 2), ("b", 5)]:
            self.video(str(Path(d, "media", name + ".mp4")), seconds=length)
        with self.page(self.serve(d)) as pg:
            self.title(pg)
            pg.click("#add-angle")
            pg.wait_for_function("() => curTitle().angles?.length === 1")
            self.assertEqual(pg.evaluate("curTitle().angles"), ["media/b.mp4"])
            pg.wait_for_function("""() => document.querySelector('[data-angle] option[value="media/a.mp4"]')?.disabled""")

    def test_menu_bands_and_music(self):
        from .test_2_sound import tone

        d, p = self.show(seconds=3)
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=320x180", "-frames:v", 1, Path(d, "media", "red.png"))
        self.ffmpeg("-f", "lavfi", "-i", "sine=f=330:d=1:r=48000", "-f", "lavfi", "-i", "sine=f=660:d=3:r=48000",
                    "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1", "-ac", 2, Path(d, "media", "pair.wav"))
        p["disc"]["first_play"] = "menu:top"
        p["menus"] = [dict(id="top", audio="media/pair.wav", duration=2,
                           shapes=[dict(x=0, y=0, w=300, h=180, color="#00000080")],
                           images=[dict(file="media/red.png", x=0, y=0, w=600, h=200)],
                           buttons=[dict(id="a", label="Start", x=180, y=320, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            for key, value in [("audio_gain_db", "-6"), ("audio_start", "1")]:
                f = pg.locator(f'#inspector [data-k="{key}"]')
                f.fill(value)
                f.press("Tab")
            pg.evaluate("showRight('layers')")
            pg.click('[data-lk="shape"] .nm')
            pg.check('[data-k="above_images"]')
            pg.click('[data-lk="image"] [data-lock-layer]')
            pg.evaluate("selectAllElements()")
            self.assertNotIn("image", pg.evaluate("S.sels.map(s => s.kind)"))
            self.saved(pg)
        self.assertTrue(self.read(d)["menus"][0]["images"][0]["locked"])
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        pixel = self.ffmpeg("-i", Path(out, "menus", "top.png"), "-vf", "scale=720:480,crop=2:2:100:80",
                            "-frames:v", 1, "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
        self.assertTrue(95 < pixel[0] < 165, pixel[:3])
        song = self.hear(str(Path(out, "menus", "top.mp4")))
        self.assertLess(tone(song, 330, 0.1, 0.8), -55)
        self.assertAlmostEqual(tone(song, 660, 0.1, 0.8), -27, delta=2)

    def test_slide_focus_and_transition_reach_the_renderer(self):
        d = self.folder()
        Path(d, "media").mkdir()
        for name, source in [("sides", "color=red:s=640x360,drawbox=x=320:y=0:w=320:h=360:color=blue:t=fill"),
                             ("white", "color=white:s=640x360")]:
            self.ffmpeg("-f", "lavfi", "-i", source, "-frames:v", 1, Path(d, "media", name + ".png"))
        slides = [dict(image="media/sides.png", duration=2, pan_zoom=dict(direction="in", amount=1)),
                  dict(image="media/white.png", duration=2)]
        self.write(d, dict(version=1, disc=dict(label="SHOW", standard="NTSC", aspect="16:9", first_play="title:t1"),
                           titles=[dict(id="t1", slideshow=dict(slides=slides))], menus=[]))
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            pg.click("#ss-length")
            self.assertTrue(pg.evaluate("document.activeElement.matches('[data-f=duration]')"))
            for selector, value in [("[data-slide-fade]", "0.3"), ("[data-focus=focus_x]", "0")]:
                f = pg.locator(selector).first
                f.fill(value)
                f.press("Tab")
            self.saved(pg)
        first = self.read(d)["titles"][0]["slideshow"]["slides"][0]
        self.assertEqual(first["transition_duration"], 0.3)
        self.assertEqual(first["pan_zoom"]["focus_x"], 0)
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        def colour(time):
            return self.ffmpeg("-ss", time, "-i", Path(out, "titles", "t1.mp4"), "-vf", "scale=320:180,crop=2:2:190:80",
                               "-frames:v", 1, "-f", "rawvideo", "-pix_fmt", "rgb24", "-")[:3]
        self.assertLess(colour(1.6)[2], 60)
        self.assertGreater(colour(2.45)[1], 190)

    def test_simulator_uses_the_selected_tracks(self):
        d, p = self.show(seconds=6)
        self.sine(str(Path(d, "media", "other.wav")), 880, 6)
        Path(d, "media", "words.srt").write_text("1\n00:00:00,000 --> 00:00:06,000\nSelected\n", encoding="utf-8")
        p["titles"][0].update(audio_tracks=[dict(source="media/film.mp4", lang="ja"),
                                            dict(source="media/other.wav", lang="en")],
                              subtitles=[dict(file="media/words.srt", lang="en")])
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("runCommand('preview')")
            pg.wait_for_function("() => document.querySelector('#sim-screen video') && !document.querySelector('#sim-video').disabled")
            pg.evaluate("window.playingNow = document.querySelector('#sim-screen video')")
            pg.select_option("#sim-audio", "2")
            self.assertTrue(pg.evaluate("window.playingNow === document.querySelector('#sim-screen video')"))
            if pg.evaluate("window.playingNow.paused"):
                pg.click("#sim-video")
            pg.select_option("#sim-sub", "1")
            pg.locator("#sim-screen .sub-now", has_text="Selected").wait_for()
            pg.wait_for_function("() => [...S.titleSounds][0]?.sound.currentTime > 0.1")
            self.assertEqual(pg.evaluate("S.sim.state.audio"), 2)

    def test_new_menu_while_layouts_are_pending(self):
        with self.page(self.open()) as pg:
            self.title(pg)
            pg.evaluate("""() => {
                const real = api;
                window.layouts = [];
                api = (url, ...args) => url === "/api/templates"
                    ? new Promise((ok, fail) => layouts.push({ok, fail})) : real(url, ...args);
            }""")
            pg.click("#add-menu")
            pg.locator("#nm-layouts [role=status]").wait_for()
            pg.keyboard.press("Escape")
            pg.locator("#modal").wait_for(state="hidden")
            pg.click("#add-menu")
            pg.evaluate("layouts[0].ok({templates:[{id:'old', en:'Old'}]})")
            self.assertFalse(pg.locator('[data-template="old"]').count())
            pg.evaluate("layouts[1].fail(new Error('offline'))")
            pg.locator("#nm-layouts [role=alert]").wait_for()
            pg.click("#nm-again")
            pg.evaluate("layouts[2].ok({templates:[{id:'classic', en:'Classic'}]})")
            pg.locator('[data-template="classic"]').wait_for()
            pg.keyboard.press("Escape")
            pg.click("#add-menu")
            pg.click('[data-template=""]')
            pg.wait_for_function("() => P().menus?.length === 1")
            pg.evaluate("layouts[3].ok({templates:[{id:'late', en:'Late'}]})")
            self.assertTrue(pg.is_hidden("#modal"))
            self.assertFalse(pg.locator('[data-template="late"]').count())
            self.assertEqual(pg.evaluate("P().menus.length"), 1)

    def test_problem_links_reach_the_editable_field(self):
        d, p = self.show(title=dict(chapters=["00:00:00", "00:00:03"],
                                    auto_chapter_menu=dict(chapters_per_page=11, label_size=31)),
                         audio=dict(passthrough=True, gain_db=-4, delay_ms=20))
        with self.page(self.serve(d), size=(1270, 720)) as pg:
            self.title(pg)
            for height in (720, 900):
                pg.set_viewport_size({"width": 1270, "height": height})
                for path, selector in [
                        ("audio.delay_ms", '[data-k="audio.passthrough"]'),
                        ("auto_chapter_menu", '[data-cmn="chapters_per_page"]'),
                        ("auto_chapter_menu.label_size", '[data-cmn="label_size"]')]:
                    pg.click("#st-issues")
                    pg.click(f'#modal-body [data-path="titles[0].{path}"]')
                    pg.wait_for_function("""s => {
                        const f = document.activeElement, r = f.getBoundingClientRect();
                        return f.matches(s) && !f.disabled && r.top >= 0 && r.bottom <= innerHeight;
                    }""", arg=selector)
            self.assertEqual(pg.evaluate("curTitle().auto_chapter_menu.label_size"), 31)
            # Eleven chapters need three rows with 40 px thumbnails. A taller
            # system font on macOS leaves less room for labels than the default.
            def maximum(line):
                available = math.floor(432.5 - 26 * max(1.45, line)) - 4 - 90
                return max(n for n in range(2, 32) if 3 * (40 + 56 + 1.25 * max(0, n - 22)
                           + max(0, math.ceil(n * line) - math.ceil(n * 1.45))) <= available)

            self.assertEqual(maximum(1.45), 25)
            line = pg.evaluate("async () => (await fontFaces(P().disc.font || ''))?.line || 1.45")
            suggestion = pg.locator('#cm-limit [data-limit="label_size"]')
            self.assertEqual(int(suggestion.inner_text().split("→")[-1]), maximum(line))
            suggestion.click()
            pg.evaluate("flushSave()")
            pg.wait_for_function("() => !problemsNow().some(x => x.path.endsWith('.auto_chapter_menu'))")
            self.assertEqual(pg.evaluate("curTitle().auto_chapter_menu"), dict(chapters_per_page=11, label_size=maximum(line)))
            pg.click("#st-issues")
            pg.click('#modal-body [data-path="titles[0].audio.delay_ms"]')
            pg.uncheck('#inspector [data-k="audio.passthrough"]')
            pg.evaluate("flushSave()")
            pg.wait_for_function("() => !problemsNow().some(x => x.code === 'sound_copied')")
            self.assertEqual(pg.evaluate("curTitle().audio.gain_db"), -4)

    def test_chapter_size_suggestion(self):
        with self.page(self.open(chapters=["00:00:00", "00:00:03"],
                                 auto_chapter_menu=dict(chapters_per_page=11, label_size=31))) as pg:
            self.title(pg)
            pg.click('#cm-limit [data-limit="chapters_per_page"]')
            self.assertEqual(pg.evaluate("curTitle().auto_chapter_menu"), dict(chapters_per_page=8, label_size=31))
            self.assertFalse(pg.locator("#cm-limit").count())

    def test_points_and_scale_survive_switching(self):
        d, p = self.show()
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=320x180", "-frames:v", 1, Path(d, "media", "red.png"))
        p["menus"] = [dict(id="top", images=[dict(file="media/red.png", x=120, y=80, w=200, h=100,
                                                   animate=dict(duration=2, scale=.55))],
                           buttons=[dict(id="a", label="Start", x=180, y=320, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            pg.click('#stage .el[data-kind="image"]')
            pg.check("[data-anim-keys]")
            pg.click("[data-add-key]")
            pg.fill('[data-point="0"][data-col="3"]', "0.3")
            for j, value in enumerate(["60", "30", "0.6"], 1):
                pg.fill(f'[data-point="2"][data-col="{j}"]', value)
            # A late font redraw clears the old element. Read the live stage in one turn.
            def position():
                return pg.evaluate("""() => {
                    const stage = document.querySelector('#stage');
                    const image = stage.querySelector('.el[data-kind="image"]');
                    const {translate, opacity} = image.style;
                    return [translate, opacity, stage.clientWidth, stage.clientHeight, discH()];
                }""")

            for redraw in (False, True):
                if redraw:
                    pg.evaluate("renderMain()")
                offset, opacity, width, height, lines = position()
                self.assertIn("px", offset)
                x, y = [float(v.removesuffix("px")) for v in offset.split()]
                self.assertAlmostEqual(x, 60 * width / 720, delta=.01)
                self.assertAlmostEqual(y, 30 * height / lines, delta=.01)
                self.assertEqual(opacity, "0.6")
            pg.click("[data-save-keys]")
            anim = "curMenu().images[0].animate"
            expected = dict(keys=[dict(t=0, opacity=.3), dict(t=1, dx=60, dy=30, opacity=.6), dict(t=2)])
            self.assertEqual(pg.evaluate(anim), expected)
            pg.uncheck("[data-anim-keys]")
            self.assertEqual(pg.evaluate(anim), dict(duration=2, scale=.55))
            pg.check("[data-anim-keys]")
            self.assertEqual(pg.evaluate(anim), expected)
            raw = "0 0 40 0.3\n1 60 xy 0.6\n2 0 0 1"
            pg.fill("[data-anim=keys]", raw)
            pg.press("[data-anim=keys]", "Tab")
            self.assertEqual(pg.input_value("[data-anim=keys]"), raw)
            self.assertIn("3", pg.inner_text("[data-animate] [role=alert]"))
            self.assertEqual(pg.evaluate(anim), expected)

    def test_queued_exports_keep_the_chosen_sound_and_titles(self):
        import json
        import subprocess
        import time
        from .test_2_sound import tone

        d, p = self.show(seconds=3)
        self.sine(str(Path(d, "media", "other.wav")), 880, 3)
        p["titles"].append(dict(p["titles"][0], id="t2", name="秋の庭"))
        p["titles"][0].update(name="春の空", chapters=[dict(time=0, name="空"), dict(time=1.5, name="海")])
        p["titles"][1]["audio_tracks"] = [dict(source="media/film.mp4", lang="ja"),
                                          dict(source="media/other.wav", lang="en")]
        self.write(d, p)
        server = self.serve(d)
        with self.page(server) as pg:
            pg.evaluate("select('title', 't2')")
            field = '#inspector [data-share-audio="t2"]'
            pg.select_option(field, "initial")
            pg.check('[data-track="1"] [data-k=default]')
            self.assertEqual(pg.evaluate("shareChoices('web').audio.t2"), 1)
            self.assertIn("other.wav", pg.inner_text("#inspector [data-audio-result]"))
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("shareChoices('web').audio.t2"), 0)
            pg.select_option(field, "1")
            pg.click("[data-lt=build]")
            pg.select_option("#bformat", "mp4")
            self.assertEqual(pg.input_value('#share-panel [data-share-audio="t2"]'), "1")
            self.assertIn("other.wav", pg.inner_text("#share-panel [data-audio-result]"))
            self.assertEqual(pg.evaluate("shareChoices('mp4').audio.t2"), 1)
            pg.check('input[name=mp4kind][value=joined]')
            pg.check("#share-prefix")
            self.assertIn("00:00:01.500 春の空 — 海", pg.inner_text("#share-panel"))
            pg.locator("#share-panel", has_text="00:00:03.000 秋の庭").wait_for()
            self.assertIn("00:00:03.000 秋の庭", pg.inner_text("#share-panel"))
            pg.uncheck('[data-share-title="t1"]')
            self.assertIn("00:00:00.000 秋の庭", pg.inner_text("#share-panel"))
        for fmt, joined in (("mp4", False), ("web", False), ("mp4", True)):
            choices = dict(audio={"t2": 1}, prefix_chapters=joined)
            if fmt == "mp4" and not joined:
                choices["titles"] = ["t2"]
            code, job = server.call("/api/queue", "POST", dict(format=fmt, fast=True, joined=joined, choices=choices))
            self.assertEqual(code, 200, job)
            deadline = time.monotonic() + 120
            while True:
                last = server.call("/api/queue")[1]["queue"][-1]
                if last["state"] not in ("running", "waiting"):
                    break
                self.assertLess(time.monotonic(), deadline, last)
                time.sleep(.2)
            self.assertEqual(last["state"], "done", last)
            root = Path(last["output"])
            if joined:
                probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(root)])
                chapters = json.loads(probe)["chapters"]
                self.assertEqual([c["tags"]["title"] for c in chapters], ["春の空 — 空", "春の空 — 海", "秋の庭"])
                self.assertAlmostEqual(float(chapters[1]["start_time"]), 1.5, delta=.05)
                self.assertAlmostEqual(float(chapters[2]["start_time"]), 3, delta=.1)
                sound = self.hear(str(root))
                self.assertLess(tone(sound, 880, .3, 1.4), -35)
                self.assertGreater(tone(sound, 880, 3.3, 4.4), -35)
                continue
            paths = list((root.parent if fmt == "web" else root).rglob("*.mp4"))
            self.assertEqual(len(paths), 2 if fmt == "web" else 1, paths)
            self.assertEqual(sum(tone(self.hear(str(x)), 880, .3, 1.4) > -35 for x in paths), 1)
        self.assertEqual(self.read(d)["titles"], p["titles"])

    def test_drop_subtitles_after_adding_buttons(self):
        d, p = self.show()
        Path(d, "media", "words.srt").write_text("1\n00:00:01,000 --> 00:00:03,000\nLine\n", encoding="utf-8")
        with self.page(self.serve(d)) as pg:
            self.title(pg)
            pg.click("#add-tbtn")
            pg.click("#add-tbtn")
            self.assertEqual(len(set(pg.evaluate("curTitle().buttons.map(b=>b.x)"))), 2)
            self.assertFalse(pg.locator("[data-tbtn-overlap]").count())
            field = pg.locator('[data-tbtn="1"] [data-k=x]')
            field.fill("240")
            field.press("Tab")
            note = pg.locator("[data-tbtn-overlap]")
            self.assertTrue(pg.evaluate("""() => [...document.querySelectorAll('.tbtn-times input')].every(x =>
                x.scrollWidth <= x.clientWidth + 1 && x.labels.length === 1)"""))
            self.assertEqual(pg.locator(".tbtn-rect label").count(), 8)
            self.assertIn("00:00:05.000", note.inner_text())
            for i in [0, 1]:
                note.locator("button").nth(i).click()
                self.assertEqual(pg.evaluate("S.tbox"), i)
            start = pg.locator('[data-tbtn="1"] [data-k=start]')
            stop = pg.locator('[data-tbtn="1"] [data-k=end]')
            stop.fill("7")
            stop.press("Tab")
            start.fill("5")
            start.press("Tab")
            # Tab commits immediately, but the panel redraw waits for the focus move (§511).
            self.assertEqual(pg.evaluate("curTitle().buttons.map(b => [b.start, b.end])"), [[0, 5], [5, 7]])
            note.wait_for(state="detached")
            self.assertFalse(note.count())
            self.assertTrue(pg.is_disabled("#add-sub"))
            pg.evaluate("window.messages = []; window.alert = x => window.messages.push(x)")
            pg.evaluate("mediaAction('sub', 'media/words.srt', 't1')")
            pg.evaluate("filesOnTitle({id:'t1',name:'t1'}, [], ['media/words.srt'])")
            self.assertEqual(pg.evaluate("window.messages.filter(x => x === t('subs_conflict')).length"), 2)
            self.assertFalse(pg.evaluate("curTitle().subtitles?.length"))
            self.assertEqual(pg.evaluate("curTitle().buttons.length"), 2)

    def test_thumbnail_alignment_can_be_undone(self):
        d, p = self.show()
        row = [dict(id=f"b{i}", label=f"Scene {i+1}", x=x+3, y=y+85+i*3, size=16+i, highlight="frame", action="title:t1",
                    thumbnail=dict(x=x, y=y, w=w, h=80)) for i, (x, y, w) in enumerate(
                        [(70, 100, 130), (265, 104, 120), (500, 99, 130)])]
        p["menus"] = [dict(id="top", buttons=row)]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            pg.click("#frame-grid")
            pg.select_option("#grid-sample", "1")
            self.assertEqual(pg.locator(".grid-diagram .sample").all_text_contents(), ["2", "2"])
            pg.select_option("#grid-sample", "0")
            for k in ("dims", "tops", "gaps", "type", "caption"):
                pg.check(f'[data-grid-part="{k}"]')
            self.assertEqual(pg.locator(".grid-diagram > div").count(), 6)
            self.assertEqual(pg.locator(".grid-diagram i").count(), 6)
            self.assertIn("11 / 18 → 5 / 16", pg.inner_text("#grid-diffs"))
            self.assertEqual(pg.evaluate("curMenu().buttons"), row)
            pg.click("#grid-apply")
            got = pg.evaluate("curMenu().buttons")
            self.assertEqual([b["thumbnail"]["x"] for b in got], [70, 285, 500])
            self.assertEqual([b["thumbnail"]["y"] for b in got], [100]*3)
            self.assertEqual([b["size"] for b in got], [16]*3)
            self.assertEqual([b["y"] for b in got], [185]*3)
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curMenu().buttons"), row)

    def test_frame_comparison_and_reset(self):
        d, p = self.show()
        p["disc"]["theme"] = dict(highlight_width=2)
        p["disc"]["chapter_menu"] = dict(normal_width=5)
        p["titles"][0].update(chapters=[0,1], auto_chapter_menu=dict(normal_width=2,
            pages=[dict(highlight_width=9, background_color="#808080")]))
        p["menus"] = [dict(id="top", highlight_width=6, normal_color="#123456",
            buttons=[dict(id="a", label="Start", x=160, y=120, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            pg.fill("#frame-px", "4")
            pg.press("#frame-px", "Tab")
            pg.check("#frame-join")
            pg.uncheck("#frame-all")
            pg.evaluate("select('disc')")
            pg.check("#frame-all")
            self.assertEqual(pg.input_value("#frame-px"), "4")
            self.assertTrue(pg.is_checked("#frame-join"))
            pg.uncheck("#frame-all")
            pg.locator("details:has(#frame-reset) summary").click()
            self.assertEqual(pg.locator("details:has(#frame-reset) li").count(), 4)
            prev = pg.evaluate("P()")
            pg.click("#frame-reset")
            after = pg.evaluate("P()")
            self.assertEqual(after["disc"]["theme"], dict(highlight_width=2))
            self.assertNotIn("highlight_width", after["menus"][0])
            self.assertEqual(after["menus"][0]["normal_color"], "#123456")
            self.assertEqual(after["titles"][0]["auto_chapter_menu"], dict(pages=[dict(background_color="#808080")]))
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("P()"), prev)

    def test_history_shows_assets_without_restoring(self):
        import json
        d, p = self.show()
        folder = Path(d, ".oncemore-backup")
        folder.mkdir(exist_ok=True)
        old = json.loads(json.dumps(p))
        old["titles"][0].update(name="Earlier title", chapters=[0, 2], source="media/old.mp4")
        (folder / "project-20200101-000001.json").write_text(json.dumps(old))
        with self.page(self.serve(d)) as pg:
            pg.evaluate("backupsBox()")
            pg.locator("[data-compare] summary").first.click()
            pg.locator(".backup-assets", has_text="media/old.mp4").wait_for()
            self.assertIn("Earlier title", pg.inner_text("[data-compare]"))
            self.assertIn("media/film.mp4", pg.inner_text(".backup-assets"))
            self.assertEqual(pg.evaluate("P().titles[0].source"), "media/film.mp4")
            self.assertEqual(self.read(d), p)
