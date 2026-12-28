"""Music, a voice and fades in the app (DECISIONS §493): on the timeline, in Properties, in the Monitor and recorded.

Needs ffmpeg and Playwright (Chromium, with its own false microphone). What the disc gets is tests/test_2_sound.py.
"""

import contextlib
import json
import os
import unittest

from .test_2_sound import Sounds, tone
from . import test_gui

# a page with a microphone that beeps, and one that says no
MIC = ("--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required")


class Pages(Sounds):
    def open(self, seconds=12, own="sine=frequency=300", audio=None, songs=(("song.wav", 440, 5),), more=0, **title):
        d, p = self.show(seconds, own, title=title or None, audio=audio)
        if more:
            p["titles"] += [dict(p["titles"][0], id=f"t{k + 2}") for k in range(more)]
            self.write(d, p)
        for name, hz, n in songs:
            self.sine(os.path.join(d, "media", name), hz, n)
        self.dir = d
        return self.serve(d)

    @contextlib.contextmanager
    def page(self, server, *args, **more):
        real = test_gui.TestGuiBrowser.launch

        def launch(case, p):
            kind, one = p.chromium, p.chromium.launch
            kind.launch = lambda **k: one(**dict(k, args=[*k.get("args", []), *MIC]))
            try:
                return real(case, p)
            finally:
                kind.launch = one
        test_gui.TestGuiBrowser.launch = launch
        try:
            with super().page(server, *args, **more) as page:
                page.set_default_timeout(60000)
                yield page
        finally:
            test_gui.TestGuiBrowser.launch = real

    @staticmethod
    def title(page):
        page.evaluate("select('title', 't1')")
        page.wait_for_function("() => S.tl?.id === 't1' && !!document.querySelector('.tl .snd-lane')")

    @staticmethod
    def audio(page):
        return page.evaluate("P().titles[0].audio || {}")

    def drag(self, page, box, dx, dy=0, at=(0.5, 0.5), keys=()):
        """From a place of `box` (a selector or x, y, w, h) by some pixels."""
        if isinstance(box, str):
            b = page.locator(box).first.bounding_box()
            box = (b["x"], b["y"], b["width"], b["height"])
        x, y = box[0] + box[2] * at[0], box[1] + box[3] * at[1]
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx / 2, y + dy / 2, steps=3)
        page.mouse.move(x + dx, y + dy, steps=3)
        page.mouse.up()

    def undone(self, page, was):
        """The last change was one step."""
        page.evaluate("runCommand('undo')")
        self.assertEqual(self.audio(page), was)
        page.evaluate("runCommand('redo')")

    SONG = '.snd[data-snd="music:0"]'


class Music(Pages):
    def test_added_and_moved(self):
        """By the button, then moved, shortened, made to repeat, louder and faded: each one step back."""
        with self.page(self.open(audio={"speech": []})) as page:
            self.title(page)
            page.click("[data-snd-add=music]")
            page.click("#snd-ok")
            page.wait_for_selector(self.SONG + ".selected")
            now = self.audio(page)["music"][0]
            self.assertEqual(now, {"file": "media/song.wav", "volume_db": -12, "duck_db": 12})
            self.undone(page, {"speech": []})
            page.wait_for_selector(self.SONG)
            pps = page.evaluate("S.tl.pps")

            def by(what, dx, dy=0, at=(0.5, 0.5)):
                was = self.audio(page)
                self.drag(page, what, dx, dy, at)
                page.wait_for_function("(was) => JSON.stringify(P().titles[0].audio) !== was", arg=json.dumps(was, separators=(",", ":")))
                got = self.audio(page)
                self.undone(page, was)
                page.wait_for_selector(self.SONG)
                return got["music"][0]
            x = by(self.SONG, 3 * pps, at=(0.5, 0.92))
            self.assertAlmostEqual(x["start"], 3, delta=0.15)
            x = by(self.SONG + " .snd-edge.l", 1 * pps)
            self.assertAlmostEqual(x["from"], 1, delta=0.15)
            self.assertAlmostEqual(x["start"], 4, delta=0.2)
            x = by(self.SONG + " .snd-edge.r", 3 * pps)
            self.assertTrue(x["repeat"])                                  # (past the song's end)
            self.assertAlmostEqual(x["end"], 11, delta=0.2)
            page.wait_for_function("() => document.querySelectorAll('.snd-round').length > 1")
            x = by(self.SONG + ' [data-fade="in"]', 0.8 * pps)
            self.assertAlmostEqual(x["fade_in"], 0.8, delta=0.12)
            y = page.evaluate("sndY(-12) / 100")
            x = by(self.SONG, 0, -8, at=(0.6, y))
            self.assertAlmostEqual(x["volume_db"], -8, delta=0.6)
            # the keys: a picture to the right, a second to the left, gone
            page.focus(self.SONG)
            at = self.audio(page)["music"][0]["start"]
            page.keyboard.press("ArrowRight")
            self.assertAlmostEqual(self.audio(page)["music"][0]["start"] - at, 1001 / 30000, delta=0.002)
            page.wait_for_function("(s) => document.activeElement?.matches(s)", arg=self.SONG)
            page.keyboard.press("Shift+ArrowLeft")
            self.assertAlmostEqual(self.audio(page)["music"][0]["start"] - at, 1001 / 30000 - 1, delta=0.002)
            page.wait_for_function("(s) => document.activeElement?.matches(s)", arg=self.SONG)
            page.keyboard.press("Delete")
            self.assertNotIn("music", self.audio(page))

    def test_music_fades_from_properties(self):
        song = {"file": "media/song.wav", "snd_fin": 1, "snd_fout": 2}
        with self.page(self.open(audio={"music": [song]})) as page:
            self.title(page)
            page.click(self.SONG)
            for key, old, new in [("fade_in", "1", "1.5"), ("fade_out", "2", "0.5")]:
                field = page.locator(f'#inspector [data-sp="{key}"]')
                self.assertEqual(field.input_value(), old)
                field.fill(new)
                field.press("Tab")
            page.evaluate("flushSave()")
            self.assertEqual(self.read(self.dir)["titles"][0]["audio"]["music"][0],
                             {"file": "media/song.wav", "fade_in": 1.5, "fade_out": 0.5})

    def test_places(self):
        """A place where somebody speaks: added, moved, one with a depth of its own, taken away, found again."""
        song = {"file": "media/song.wav", "repeat": True, "duck_db": 12}
        with self.page(self.open(audio={"speech": [[2, 4]], "music": [song]})) as page:
            self.title(page)
            page.wait_for_selector(self.SONG + " [data-dip]")
            pps, box = page.evaluate("S.tl.pps"), page.locator(self.SONG).bounding_box()
            page.mouse.dblclick(box["x"] + 8 * pps, box["y"] + box["height"] * 0.9)
            page.wait_for_function("() => P().titles[0].audio.speech.length === 2")
            self.assertAlmostEqual(self.audio(page)["speech"][1][0], 6.5, delta=0.1)
            page.wait_for_function("() => document.querySelectorAll('[data-dip]').length === 2")
            self.drag(page, '[data-dip="0"] [data-side="1"]', 1 * pps)
            page.wait_for_function("() => P().titles[0].audio.speech[0][1] > 4.5")
            self.assertAlmostEqual(self.audio(page)["speech"][0][1], 5, delta=0.15)
            page.locator('[data-dip="0"]').click(button="right")
            page.locator(".popup button, .popup [role^=menuitem], .menu-pop button").filter(has_text="-20 dB").first.click()
            self.assertEqual(self.audio(page)["speech"][0][2], 20)
            page.wait_for_function("() => document.querySelectorAll('[data-dip]').length === 2")
            page.locator('[data-dip="1"]').dblclick()
            page.wait_for_function("() => P().titles[0].audio.speech.length === 1")
            page.click("#snd-auto")
            self.assertNotIn("speech", self.audio(page))
            page.wait_for_function("() => !document.querySelector('[data-dip]')")          # (a tone is nobody)

    def test_a_problem_leads_to_it(self):
        """A line of the check about a song, a voice, the own sound or a fade opens it, from another view too."""
        audio = {"own_db": -3, "music": [{"file": "media/song.wav"}, {"file": "media/none.wav", "start": 6}]}
        with self.page(self.open(audio=audio, fade={"in": 1})) as page:
            page.wait_for_function("() => P()?.titles.length")
            page.evaluate("select('disc')")
            page.evaluate("gotoPath('titles[0].audio.music[1].file')")
            page.wait_for_selector('.snd[data-snd="music:1"].selected')
            self.assertEqual(page.evaluate("[S.sel.id, S.piece.lane, S.piece.i]"), ["t1", "music", 1])
            page.wait_for_selector("#snd-del")
            for path, there in (("fade.in", "#snd-fade-props"), ("audio.speech[0]", "#snd-props"), ("audio", '[data-k="audio.codec"]')):
                page.evaluate("(p) => gotoPath('titles[0].' + p)", path)
                page.wait_for_selector(there + ".flash, .flash:has(" + there + ")")
                self.assertIsNone(page.evaluate("S.piece"))

    def test_the_other_rows_keep_their_menus(self):
        with self.page(self.open(audio={"speech": []})) as page:
            self.title(page)
            for where, there in ((".snd-lane", True), (".tl-lane.video", False)):
                page.locator(f"#tl {where}").first.click(button="right", position={"x": 300, "y": 30})
                self.assertEqual(any("Add music" in x for x in page.locator(".popup button").all_inner_texts()), there, where)
                page.keyboard.press("Escape")

    def test_the_assistant_leads_to_it(self):
        """The title's tasks have music and a voice, its questions the manual's part about them, the free space its word."""
        with self.page(self.open()) as page:
            self.title(page)
            page.click("[data-as=more]")
            page.wait_for_selector("#as-hits [data-topic='music-voice']")
            page.wait_for_selector("[data-guide=voice]")
            page.click("[data-guide=music]")
            page.wait_for_selector("#snd-ok")
            line = "little free space: the encoded titles and the songs that repeat need about 1 GB on the disk of /x, and 2 GB is free"
            self.assertIn("エンコードしたタイトルとくり返す曲に", page.evaluate("(x) => saidJa(x)", line))

    def test_match(self):
        """As loud as the title's own sound, both measured."""
        with self.page(self.open(audio={"speech": [], "music": [{"file": "media/song.wav", "volume_db": -12}]})) as page:
            self.title(page)
            page.click(self.SONG)
            page.click("#snd-match")
            page.wait_for_function("() => P().titles[0].audio.music[0].volume_db !== -12")
            # (own: 1/8 of full scale, the song: 1/4)
            self.assertAlmostEqual(self.audio(page)["music"][0]["volume_db"], -6, delta=0.6)

    def test_dropped(self):
        with self.page(self.open(audio={"speech": []})) as page:
            self.title(page)
            page.evaluate("""() => {
                const box = document.querySelector('#tl'), r = document.querySelector('#tl-ruler').getBoundingClientRect(), dt = new DataTransfer();
                dt.setData(MEDIA_TYPE, 'media/song.wav');
                const at = { bubbles: true, cancelable: true, dataTransfer: dt, clientX: r.left + 4 * S.tl.pps, clientY: r.bottom + 10 };
                box.dispatchEvent(new DragEvent('dragover', at)); box.dispatchEvent(new DragEvent('drop', at)); }""")
            page.wait_for_function("() => P().titles[0].audio.music?.length === 1")
            self.assertAlmostEqual(self.audio(page)["music"][0]["start"], 4, delta=0.1)

    def test_where_it_is_dropped(self):
        """The row says what a sound of the list becomes: with the title's own sound another track, with the voices a
        voice, anywhere else music from there; of several each begins as the one before ends (§510)."""
        songs = (("song.wav", 440, 3), ("next.wav", 550, 3), ("talk.wav", 660, 2))
        with self.page(self.open(audio={"speech": [], "voice": [{"file": "media/talk.wav", "start": 1}]}, songs=songs)) as page:
            self.title(page)
            row = lambda name: page.locator(f'#sidebar .media-item[data-media="media/{name}"]')

            def put(name, lane, second):
                row(name).wait_for()               # (the lists are drawn anew after an answer: seen first, then measured)
                page.locator(f"#tl {lane}").first.wait_for()
                a, b = row(name).bounding_box(), page.locator(f"#tl {lane}").first.bounding_box()
                x = page.evaluate("(s) => document.querySelector('#tl-ruler').getBoundingClientRect().left + s * S.tl.pps", second)
                page.mouse.move(a["x"] + 40, a["y"] + a["height"] / 2)
                page.mouse.down()
                page.mouse.move(x - 30, b["y"] + b["height"] / 2, steps=6)
                page.mouse.move(x, b["y"] + b["height"] / 2, steps=3)
                page.mouse.move(x, b["y"] + b["height"] / 2)
                page.mouse.up()

            row("song.wav").click()
            row("next.wav").click(modifiers=["ControlOrMeta"])
            put("next.wav", ".tl-lane.chapters", 4)
            page.wait_for_function("() => P().titles[0].audio.music?.length === 2")
            first, then = self.audio(page)["music"]
            self.assertAlmostEqual(first["start"], 4, delta=0.1)
            self.assertAlmostEqual(then["start"] - first["start"], 3, delta=0.01)
            said = page.evaluate("t('took_music', { x: 'song.wav, next.wav', t: 't1' })")
            page.wait_for_function("(x) => document.querySelector('#statusbar').innerText.includes(x)", arg=said)
            page.click("#st-undo")                 # (both at once)
            page.wait_for_function("() => !P().titles[0].audio.music")
            put("talk.wav", ".snd-lane.voice", 6)
            page.wait_for_function("() => P().titles[0].audio.voice.length === 2")
            self.assertAlmostEqual(self.audio(page)["voice"][1]["start"], 6, delta=0.1)
            put("song.wav", ".tl-row.lane-audio .tl-track:not(.snd-lane)", 6)
            page.wait_for_function("() => P().titles[0].audio_tracks?.length === 2")
            self.assertEqual(page.evaluate("[P().titles[0].audio_tracks[1].source, P().titles[0].audio.music ?? null]"), ["media/song.wav", None])

    def test_a_slideshow_by_hand_has_none(self):
        """A picture held until Next has no time for a song: ticking the box names what goes, and nothing is put there after."""
        d, p = self.show()
        for n in (1, 2):
            self.ffmpeg("-f", "lavfi", "-i", "color=red:s=320x180", "-frames:v", 1, os.path.join(d, "media", f"p{n}.png"))
        for name in ("song.wav", "talk.wav"):
            self.sine(os.path.join(d, "media", name), 440, 3)
        sound = {"music": [{"file": "media/song.wav"}], "voice": [{"file": "media/talk.wav", "start": 1}], "own_db": -3}
        p["titles"] = [{"id": "t1", "slideshow": {"slides": [{"image": f"media/p{n}.png"} for n in (1, 2)]}, "audio": sound}]
        self.write(d, p)
        with self.page(self.serve(d)) as page:
            self.title(page)
            asked = []
            page.on("dialog", lambda x: asked.append(x.message))
            page.check("#ss-manual")
            page.wait_for_function("() => P().titles[0].slideshow.advance === 'manual'")
            self.assertEqual(asked, [page.evaluate("t('confirm_manual', { what: [t('music'), t('snd_voice'), t('fx_transitions')].join(t('nl_fx_sep')) })")])
            self.assertEqual(self.audio(page), {"own_db": -3})
            page.wait_for_function("() => document.querySelectorAll('#tl .snd-lane.add button:not([disabled])').length === 0")
            page.evaluate("undo()")                # (the button beside the note goes with it, before a late answer)
            page.wait_for_function("() => P().titles[0].audio.music?.length === 1 && P().titles[0].audio.voice?.length === 1")
        p["titles"][0]["slideshow"]["advance"] = "manual"
        self.write(d, p)
        said = self.cli("validate", d, ok=False)
        for key in ("music", "voice"):
            self.assertIn(f"titles[0].audio.{key}: a slideshow advanced by hand has no music or voice", said.stdout + said.stderr)

    def test_own_sound_noise_and_fades(self):
        """The title's own: a line, mute, less noise; and its fades by the handles and the fields, for other titles too."""
        s = self.open(audio={}, more=2)
        with self.page(s) as page:
            self.title(page)
            page.select_option("#snd-props [data-noise]", "12")
            page.fill('#snd-props [data-sp="own_db"]', "-4")
            page.keyboard.press("Tab")
            page.wait_for_function("() => P().titles[0].audio.own_db === -4")
            self.assertEqual(self.audio(page), {"denoise_db": 12, "own_db": -4})
            page.check("#snd-mute")
            page.wait_for_function("() => P().titles[0].audio.own_db === null")
            page.wait_for_selector(".snd-own.muted")
            page.uncheck("#snd-mute")
            pps = page.evaluate("S.tl.pps")
            self.drag(page, '[data-tfade="in"]', 2 * pps)
            page.wait_for_function("() => P().titles[0].fade?.in > 1")
            self.assertAlmostEqual(page.evaluate("P().titles[0].fade.in"), 2, delta=0.15)
            page.evaluate("putPlayhead('t1', 0)")
            self.assertEqual(page.evaluate("document.querySelector('#snd-black').style.opacity"), "1")
            page.click("#snd-fade-all")
            page.check("#others-all")
            page.click("#others-use")
            self.assertEqual(page.evaluate("P().titles.map((t) => !!t.fade)"), [True] * 3)
            page.evaluate("runCommand('undo')")
            self.assertEqual(page.evaluate("P().titles.map((t) => !!t.fade)"), [True, False, False])

    def test_the_line_is_the_engine_s(self):
        """gainLine here and gain in soundmix.rs give the same numbers (the engine's own test holds these ten)."""
        cases = [(0, 1), (0.4, 0), (1.75, 0), (1.9, 0), (2, 0), (3, 0), (4.4, 0), (4.9, 0), (9.5, 0), (10, 0)]
        with self.page(self.open()) as page:
            got = page.evaluate("(ts) => ts.map((x) => gainLine(x, 0, 10, [1, 2], [[2, 4, 12]]))", [c[0] for c in cases])
        want = []
        for t, _ in cases:
            f = min(1, t / 1, max(0, (10 - t) / 2))
            d = 0 if t < 1.75 or t > 4.8 else (t - 1.75) / 0.25 if t < 2 else 1 if t <= 4 else 1 - (t - 4) / 0.8
            want.append(f * 10 ** (-12 * d / 20))
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, places=6)

    def test_python_shows_none_of_it(self):
        with self.page(self.open()) as page:
            page.evaluate("S.engine = 'python'")
            hidden = page.evaluate("(() => { try { return is2(); } catch (e) { return String(e); } })()")
            if hidden is False:
                page.evaluate("select('title', 't1')")
                page.wait_for_function("() => S.tl?.id === 't1'")
                self.assertEqual(page.locator(".snd-lane, #snd-props, #snd-fades").count(), 0)


class Clips(Pages):
    """What lies over a title when its clips are added to, taken out or cut."""

    def clips(self, *names, seconds=4, **title):
        """A project of a title made of these files, each `seconds` long."""
        server = self.open(seconds, songs=(("song.wav", 440, 5), ("voice.wav", 880, 2)))
        for n in names:
            if n != "film":
                self.video(os.path.join(self.dir, "media", f"{n}.mp4"), seconds, "320x180", "30000/1001", sound="sine=frequency=500")
        p = self.read(self.dir)
        p["titles"] = [{"id": "t1", "clips": [{"source": f"media/{n}.mp4"} for n in names], **title}]
        self.write(self.dir, p)
        return server

    def saved(self, page):
        page.evaluate("saveNow()")
        page.wait_for_function("() => saveShown() === 'saved'")

    def test_a_trimmed_title_becomes_clips(self):
        """Its start is cut off: what lies over it goes back by that, and is heard where it was."""
        song, words = {"file": "media/song.wav"}, {"text": "Ann", "x": 90, "y": 300}
        audio = {"own_db": -3, "speech": [[0, 1], [1, 3, 20], [11, 12]], "mix_tracks": [1],
                 "music": [{**song, "repeat": True, "fade_in": 3, "fade_out": 1, "end": 9, "duck_db": 6}, {**song, "to": 2},
                           {**song, "start": 1, "volume_db": -6}, {**song, "start": 4.5}, {**song, "start": 11}],
                 "voice": [{"file": "media/voice.wav", "start": 1.5, "from": 0.5}]}
        server = self.open(12, audio=audio, songs=(("song.wav", 440, 5), ("voice.wav", 880, 3)), **{"in": 2, "out": 10},
                           chapters=[{"time": 0}, {"time": 3, "name": "One", "poster": 4}, {"time": 5, "poster": 1}],
                           overlays=[{**words, "start": 1, "end": 4, "fade_in": 1.5}, words, {**words, "start": 0, "end": 2}],
                           subtitles=[{"file": "media/a.srt", "offset": "00;00;01;00"}])
        self.video(os.path.join(self.dir, "media", "more.mp4"), 3, "320x180", "30000/1001", sound="sine=frequency=500")
        with open(os.path.join(self.dir, "media", "a.srt"), "w") as f:
            f.write("1\n00:00:05,000 --> 00:00:06,000\nHello\n")
        before = self.hear(self.made(self.dir, "--fast"))
        with self.page(server) as page:
            self.title(page)
            page.wait_for_function("() => S.probes['media/song.wav']?.duration && S.probes['media/voice.wav']?.duration")
            page.select_option("#clip-add", "media/more.mp4")
            page.wait_for_function("() => P().titles[0].clips?.length === 2")
            t = page.evaluate("P().titles[0]")
            self.saved(page)
        self.assertEqual(t["clips"], [{"source": "media/film.mp4", "in": 2, "out": 10}, {"source": "media/more.mp4"}])
        self.assertEqual(t["audio"], {
            "own_db": -3, "speech": [[0, 1, 20]],
            # (the round it was in, then the rounds)
            "music": [{**song, "start": 0, "from": 2, "fade_in": 1, "duck_db": 6}, {**song, "start": 3, "end": 7, "repeat": True, "fade_out": 1, "duck_db": 6},
                      {**song, "start": 0, "from": 1, "volume_db": -6}, {**song, "start": 2.5}],
            "voice": [{"file": "media/voice.wav", "start": 0, "from": 1}]})
        self.assertEqual(t["chapters"], [{"time": "00:00:01.000", "name": "One", "poster": "00:00:02.000"}, {"time": "00:00:03.000"}])
        self.assertEqual(t["overlays"], [{**words, "start": 0, "end": 2, "fade_in": 0.5}, words])
        self.assertEqual(t["subtitles"], [{"file": "media/a.srt", "offset": 3.001}])
        after = self.hear(self.made(self.dir, "--fast"))
        x, y = before[24000:7 * 48000], after[24000:7 * 48000]
        self.assertGreater(tone(before, 880, 0.3, 1.8), -40)
        self.assertLess(sum((a - b) ** 2 for a, b in zip(x, y)), 0.01 * sum(a * a for a in x))

    def test_the_last_clip_is_the_title(self):
        """One whole clip left is a title again, with what was set for that clip alone."""
        server = self.clips("film", "more", flip="horizontal", adjust={"contrast": 1.2}, audio={"own_db": -2, "denoise_db": 6})
        p = self.read(self.dir)
        p["titles"][0]["clips"][0].update(own_db=-6, denoise_db=12, flip="none", rotate=90, adjust={"brightness": 0.1})
        self.write(self.dir, p)
        with self.page(server) as page:
            self.title(page)
            page.click("tr[data-clip='1'] [data-crm]")
            page.wait_for_function("() => !P().titles[0].clips")
            self.assertEqual(page.evaluate("P().titles[0]"), {"id": "t1", "source": "media/film.mp4", "rotate": 90, "adjust": {"brightness": 0.1, "contrast": 1.2},
                                                              "audio": {"own_db": -8, "denoise_db": 12}})

    def test_a_clip_taken_out(self):
        """The music and the voice stay where they are, and the page says so when something else is under them."""
        note, said = "() => S.pasteNote === %s", "Check where the music and the voice are."
        song = {"file": "media/song.wav", "repeat": True}
        server = self.clips("film", "two", "three", audio={"music": [song], "voice": [{"file": "media/voice.wav", "start": 5}]}, overlays=[{"text": "Ann", "x": 90, "y": 300, "start": 9}])
        with self.page(server) as page:
            self.title(page)
            page.wait_for_function("() => S.probes['media/song.wav']?.duration && S.probes['media/voice.wav']?.duration && clipJoinNow(P().titles[0])")
            was = page.evaluate("P().titles[0]")
            page.click("tr[data-clip='0'] [data-crm]")
            page.wait_for_function(note % json.dumps(said + " Check where the texts and pictures are."))
            self.assertEqual(self.audio(page), was["audio"])
            page.click("#st-undo")
            self.assertEqual(page.evaluate("P().titles[0]"), was)
            # the last one: only the text is over it (the song goes on to the end, however long the title is)
            page.click("tr[data-clip='2'] [data-crm]")
            page.wait_for_function(note % json.dumps("Check where the texts and pictures are."))
            page.click("#st-undo")
            # one that ends earlier moves what is after it, not what is over its beginning
            page.fill("tr[data-clip='1'] [data-cf=out]", "3.5")
            page.press("tr[data-clip='1'] [data-cf=out]", "Enter")
            page.wait_for_function(note % json.dumps("Check where the texts and pictures are."))
            page.click("#st-undo")
            page.fill("tr[data-clip='2'] [data-cf=out]", "3")
            page.press("tr[data-clip='2'] [data-cf=out]", "Enter")
            page.wait_for_function("() => P().titles[0].clips[2].out")
            self.assertNotIn("Check where", page.evaluate("S.pasteNote || ''"))

    def test_a_picture_of_a_slideshow_is_longer(self):
        server = self.open(4, songs=(("voice.wav", 880, 2),))
        for n, color in ((1, "red"), (2, "blue")):
            self.ffmpeg("-f", "lavfi", "-i", f"color={color}:s=320x180", "-frames:v", "1", os.path.join(self.dir, "media", f"p{n}.png"))
        p = self.read(self.dir)
        p["titles"] = [{"id": "t1", "slideshow": {"slides": [{"image": f"media/p{n}.png"} for n in (1, 2)]}, "audio": {"voice": [{"file": "media/voice.wav", "start": 5.5}]}}]
        self.write(self.dir, p)
        with self.page(server) as page:
            self.title(page)
            page.wait_for_function("() => S.probes['media/voice.wav']?.duration")
            for n, said in ((1, None), (0, "Check where the music and the voice are.")):
                page.fill(f"[data-slide='{n}'] [data-f=duration]", "8")
                page.press(f"[data-slide='{n}'] [data-f=duration]", "Enter")
                page.wait_for_function("(n) => P().titles[0].slideshow.slides[n].duration === 8", arg=n)
                self.assertEqual(page.evaluate("S.pasteNote || null"), said)

    def test_a_sound_track_taken_out(self):
        """The music stays on the tracks it was on; they are numbered from 1."""
        audio = {"mix_tracks": [1, 3], "music": [{"file": "media/song.wav"}]}
        with self.page(self.open(4, audio=audio, audio_tracks=[{"lang": x} for x in ("en", "ja", "fr", "de")])) as page:
            self.title(page)
            for gone, left in ((0, [2]), (0, [1]), (1, None)):
                n = page.evaluate("P().titles[0].audio_tracks.length")
                page.evaluate("(k) => document.querySelector(`[data-del-track='${k}']`).click()", gone)
                page.wait_for_function("(n) => P().titles[0].audio_tracks.length === n - 1", arg=n)
                self.assertEqual(self.audio(page).get("mix_tracks"), left)


class Played(Pages):
    def test_the_monitor_plays_the_mix(self):
        """The title's sound beside the picture, in step; As recorded is the recording; asked anew after a change."""
        with self.page(self.open(24, audio={"speech": [], "music": [{"file": "media/song.wav", "repeat": True, "volume_db": -6}]})) as page:
            self.title(page)
            page.click("#play")
            page.wait_for_function("() => [...S.titleSounds][0]?.sound.currentTime > 6 && !document.querySelector('#player').paused", timeout=90000)
            self.assertTrue(page.evaluate("document.querySelector('#player').muted"))
            # (a busy machine puts them apart for a moment: they are brought together while they play)
            page.wait_for_function("() => Math.abs(S.sndOff) < 0.09 && !document.querySelector('#player').paused", timeout=30000)
            id_ = page.evaluate("S.sndNow.id")
            page.evaluate("sndSet('t1', 'music', 0, { volume_db: -20 })")
            page.wait_for_function("(id) => S.sndNow.id !== id && [...S.titleSounds][0]?.sound.currentTime > 0.3", arg=id_, timeout=90000)
            page.click("#snd-as")
            page.wait_for_function("() => !S.titleSounds.size && !document.querySelector('#player').paused && !document.querySelector('#player').muted", timeout=90000)
            page.evaluate("select('disc')")

    def test_the_sound_before_ends_late(self):
        """The sound before is ended after the next has begun: the next plays on (§543)"""
        with self.page(self.open(24, audio={"speech": [], "music": [{"file": "media/song.wav", "repeat": True, "volume_db": -6}]})) as page:
            page.evaluate("""() => { const f = window.fetch; window.__late = 0;
              window.fetch = (u, o) => !String(u?.url || u).includes("sound_preview_end") ? f(u, o)
                : new Promise((r) => { const w = setInterval(() => { if (S.sndNow.id !== window.__was) { clearInterval(w); r(); } }, 5); })
                  .then(() => f(u, o)).finally(() => { window.__late += 1; }); }""")
            self.title(page)
            page.click("#play")
            page.wait_for_function("() => [...S.titleSounds][0]?.sound.currentTime > 1", timeout=90000)
            page.evaluate("window.__was = S.sndNow.id; sndSet('t1', 'music', 0, { volume_db: -20 })")
            page.wait_for_function("() => window.__late > 0", timeout=90000)
            page.wait_for_function("() => S.sndNow.id !== window.__was && [...S.titleSounds][0]?.sound.currentTime > 3", timeout=90000)
            page.evaluate("select('disc')")

    def test_try_the_disc(self):
        with self.page(self.open(8, audio={"gain_db": 3}, fade={"in": 2})) as page:
            page.evaluate("runCommand('preview')")
            page.wait_for_function("() => S.sim && !!document.querySelector('#sim-screen')")
            page.wait_for_function("() => { if (!document.querySelector('#sim-screen video')) document.querySelector('#sim-video:not([disabled])')?.click(); "
                                   "return [...S.titleSounds][0]?.sound.currentTime > 0.5; }", polling=500, timeout=90000)
            self.assertTrue(page.evaluate("(() => { const o = Number(document.querySelector('#sim-screen .snd-black').style.opacity); return o > 0 && o < 1 || document.querySelector('#sim-screen video').currentTime >= 2; })()"))


class Recorded(Pages):
    def record(self, page, seconds=2.5):
        page.wait_for_function("() => S.rec?.stream")
        page.click("#rec-go")
        page.wait_for_function("() => S.rec.state === 'recording'", timeout=90000)
        page.wait_for_function("(x) => document.querySelector('#player').currentTime > S.rec.at + x", arg=seconds)

    def test_a_voice(self):
        """Recorded where the playhead is, again in the same place, and over an earlier one: cut where they meet."""
        with self.page(self.open(12, audio={"speech": []})) as page:
            self.title(page)
            page.evaluate("putPlayhead('t1', 3)")
            page.click("[data-snd-rec]")
            self.record(page)
            self.assertEqual(page.evaluate("[document.querySelector('#p-left').inert, window.oncemoreBusy()]"), [True, "Your voice is being recorded."])
            page.wait_for_selector("#rec-grow")
            page.keyboard.press("Space")
            page.wait_for_function("() => P().titles[0].audio.voice?.length === 1", timeout=90000)
            v = self.audio(page)["voice"][0]
            self.assertAlmostEqual(v["start"], 3, delta=0.1)
            self.assertGreater(v["from"], 1.5)                            # (the recorder ran through 3, 2, 1)
            self.assertEqual(v["duck_db"], 9)
            heard = self.hear(os.path.join(self.dir, v["file"]))
            self.assertGreater(len(heard) / 48000 - v["from"], 2.2)
            self.assertGreater(max(abs(a) for a in heard), 0.02)
            page.wait_for_function("() => S.monPlays?.on()")               # (it is heard at once, and spoken again over that)
            page.click("#rec-go")
            page.wait_for_function("() => S.rec.state === 'recording'", timeout=90000)
            page.wait_for_function("() => document.querySelector('#player').currentTime > S.rec.at + 1.5")
            page.click("#rec-stop")
            page.wait_for_function("(f) => P().titles[0].audio.voice?.[0]?.file !== f", arg=v["file"], timeout=90000)
            self.assertEqual(len(self.audio(page)["voice"]), 1)
            page.evaluate("runCommand('undo')")
            self.assertEqual(self.audio(page)["voice"], [v])
            self.assertEqual(page.evaluate("cutVoices(P().titles[0].audio.voice, 4, 4.5).map((x) => [x.start, +(x.from - P().titles[0].audio.voice[0].from).toFixed(2), x.to != null])"),
                             [[v["start"], 0, True], [4.5, round(4.5 - v["start"], 2), False]])

    def test_over_a_slideshow(self):
        """Its pictures have music and a voice as a video has: rows of their own, recorded and heard there."""
        server = self.open(4, songs=(("song.wav", 440, 4),))
        for n, color in ((1, "red"), (2, "blue"), (3, "green")):
            self.ffmpeg("-f", "lavfi", "-i", f"color={color}:s=320x180", "-frames:v", "1", os.path.join(self.dir, "media", f"p{n}.png"))
        p = self.read(self.dir)
        p["titles"] = [{"id": "t1", "name": "Summer", "slideshow": {"transition": "none", "slides": [{"image": f"media/p{n}.png", "duration": 4} for n in (1, 2, 3)]}}]
        self.write(self.dir, p)
        with self.page(server) as page:
            self.title(page)
            self.assertAlmostEqual(page.evaluate("S.tl.dur"), 12, delta=0.1)
            page.click("[data-snd-add=music]")
            page.click("#snd-ok")
            page.wait_for_selector(self.SONG + ".selected")
            page.evaluate("putPlayhead('t1', 1)")
            page.click("[data-snd-rec]")
            self.record(page, 1.5)
            page.wait_for_selector("#rec-grow")
            page.click("#rec-stop")
            page.wait_for_function("() => P().titles[0].audio.voice?.length === 1", timeout=90000)
            page.wait_for_selector('.snd-lane.voice .snd[data-snd="voice:0"]')
            self.assertIn("on the timeline", page.inner_text("#rec-say"))
            page.click("#rec-done")
            now = self.audio(page)
            self.assertAlmostEqual(now["voice"][0]["start"], 1, delta=0.1)
            self.assertEqual(now["music"][0]["file"], "media/song.wav")
            # it plays by itself with the music and the voice, As recorded without them
            page.wait_for_function("() => [...S.titleSounds][0]?.sound.currentTime > 1 && S.monPlays.on()", timeout=90000)
            self.assertTrue(page.evaluate("document.querySelector('#player').muted"))
            page.click("#snd-as")
            page.wait_for_function("() => !S.titleSounds.size && S.monPlays.on() && !document.querySelector('#player').muted", timeout=90000)
            page.click("#ss-play")
            page.wait_for_function("() => !S.monPlays.on()")
            self.assertGreater(page.evaluate("S.playhead.t1"), 1)
            page.evaluate("saveNow()")
            page.wait_for_function("() => saveShown() === 'saved'")
        x = self.hear(self.made(self.dir, "--fast"))
        self.assertGreater(tone(x, 440, 0.2, 0.9), -30)
        self.assertLess(tone(x, 440, 5, 6), -60)                          # (the song is over)
        self.assertGreater(max(abs(a) for a in x[48000:120000]), 0.02)

    def test_a_no_is_said(self):
        with self.page(self.open()) as page:
            self.title(page)
            for error, said in (("NotAllowedError", "may not use the microphone"), ("NotFoundError", "No microphone was found")):
                page.evaluate("(e) => { navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('', e); }; recOpen(); }", error)
                page.wait_for_selector("#rec-error")
                self.assertIn(said, page.inner_text("#rec-error"))
                self.assertTrue(page.is_visible("#rec-retry"))
            page.click("#rec-done")
            self.assertFalse(page.is_visible("#rec-bar"))

    def test_silence_is_not_kept(self):
        with self.page(self.open(8)) as page:
            self.title(page)
            page.evaluate("""() => { navigator.mediaDevices.getUserMedia = async () => { const c = new AudioContext(), d = c.createMediaStreamDestination(), g = c.createGain(); g.gain.value = 0;
                const o = c.createOscillator(); o.connect(g); g.connect(d); o.start(); return d.stream; }; recOpen(); }""")
            self.record(page, 0.8)
            page.click("#rec-stop")
            page.wait_for_selector("#rec-error", timeout=90000)
            self.assertIn("Nothing was heard", page.inner_text("#rec-error"))
            self.assertNotIn("voice", self.audio(page))


if __name__ == "__main__":
    unittest.main()
