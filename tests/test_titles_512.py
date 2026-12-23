"""What a person does to a title by hand goes where it was meant (DECISIONS §512): its subtitles, its
sounds, its start and end, its chapters, files let go on it, its place in the list; with the mouse and
the keyboard, and with what is refused said there."""
import base64
import os
import shutil
import subprocess
import tempfile
import json
import unittest

from tests import pagekeys, test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

SRT = "1\n00:00:01,000 --> 00:00:03,000\nこんにちは\n\n2\n00:00:06,000 --> 00:00:09,000\nさようなら\n"
PROJECT = {"version": 1, "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"}, "titles": [
    {"id": "t1", "name": "発表会", "source": "media/one.mp4", "subtitles": [{"file": "media/words.srt", "lang": "ja"}],
     "chapters": ["00:00:00", {"time": "00:00:05", "name": "二曲目"}, {"time": "00:00:12", "name": "三曲目"}]},
    {"id": "t2", "name": "Joined", "clips": [{"source": "media/two.mp4"}, {"source": "media/two.mp4", "in": 1, "out": 5}]},
    {"id": "t3", "name": "Pictures", "slideshow": {"slides": [{"image": "media/a.png", "duration": 4}, {"image": "media/b.png", "duration": 4}]}},
    {"id": "t4", "name": "から"}]}
CUES = "[...document.querySelectorAll('.cues tr')].map((r) => [...r.querySelectorAll('input, textarea')].map((e) => e.value).join(' '))"
LANE = "[...document.querySelectorAll('.tl-clip.sub')].map((e) => e.textContent)"
IN_CUE = "document.activeElement.matches('.cues tr[data-cue=\"%d\"] textarea')"

# Files held over a place and let go there. The browser gives each event to what is under the pointer:
# from the first on that is the text over the window. -> that text, and what is outlined
LET_GO = """([dt, x, y]) => { const send = (type) => document.elementFromPoint(x, y).dispatchEvent(new DragEvent(type, { dataTransfer: dt, clientX: x, clientY: y, bubbles: true, cancelable: true }));
  send("dragenter"); send("dragover");
  const seen = [$("#drop-overlay").innerText, [...document.querySelectorAll(".frame.drop-on")].map((e) => e.id).join(" "), getComputedStyle($("#drop-overlay")).color];
  send("drop"); return seen; }"""

# Several files are sent one after the other, and the page hears of the first last: what it hears then was said
# before the others were there, as it can be when they are sent together
HEARD_LATE = """(n) => { const send = XMLHttpRequest.prototype.send, heard = []; let before = Promise.resolve();
  XMLHttpRequest.prototype.send = function (body) {
    const hear = this.onload, sent = before;
    before = new Promise((there) => { this.onload = () => { heard.unshift(hear); there(); if (heard.length === n) { XMLHttpRequest.prototype.send = send; heard.forEach((f) => f()); } }; });
    sent.then(() => send.call(this, body));
  }; }"""


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestATitleByHand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-titles-"))
        cls.addClassCleanup(shutil.rmtree, cls.top, True)
        media, cls.desk = os.path.join(cls.top, "disc", "media"), os.path.join(cls.top, "desk")
        os.makedirs(media)
        os.makedirs(cls.desk)
        tone = lambda hz, secs: ("-f", "lavfi", "-i", f"sine={hz}:duration={secs}")
        picture = lambda secs: ("-f", "lavfi", "-i", f"testsrc=s=320x180:r=25:d={secs}")
        code = ("-c:v", "mpeg4", "-g", "25", "-c:a", "aac")
        ffmpeg(*picture(20), *tone(440, 20), *tone(880, 20), "-map", "0", "-map", "1", "-map", "2", "-metadata:s:a:0", "language=jpn", "-metadata:s:a:1", "language=eng",
               *code, os.path.join(media, "one.mp4"))
        ffmpeg(*picture(8), *tone(550, 8), *code, os.path.join(media, "two.mp4"))
        ffmpeg(*tone(330, 5), os.path.join(media, "narration.wav"))
        ffmpeg(*picture(3), *tone(330, 3), *code, os.path.join(cls.desk, "more.mp4"))
        ffmpeg(*tone(330, 3), os.path.join(cls.desk, "voice.wav"))
        for place, name, colour in ((media, "a", "red"), (media, "b", "blue"), (cls.desk, "sea", "cyan"), (cls.desk, "hill", "green")):
            ffmpeg("-f", "lavfi", "-i", f"color={colour}:s=320x240:d=1", "-frames:v", "1", os.path.join(place, name + ".png"))
        for path, text in ((os.path.join(media, "words.srt"), SRT), (os.path.join(cls.desk, "字幕.srt"), SRT), (os.path.join(cls.desk, "letters.ttf"), "x"),
                           (os.path.join(cls.desk, "songs.txt"), "00:00:00.000 はじめ\n00:00:06.000 つぎ\n00:00:14.000 おわり\n"), (os.path.join(cls.desk, "words.txt"), "just words\n"),
                           (os.path.join(cls.top, "disc", "project.oncemore.json"), json.dumps(PROJECT))):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

    def setUp(self):
        self.folder = os.path.join(self.top, self._testMethodName)
        shutil.copytree(os.path.join(self.top, "disc"), self.folder)
        self.server = test_gui.GuiServer(self.folder)
        self.addCleanup(self.server.close)
        play = sync_playwright().start()
        self.addCleanup(play.stop)
        self.browser = test_gui.TestGuiBrowser.launch(self, play)
        self.addCleanup(self.browser.close)
        self.errors, self.said = [], []

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open(self, title, lang="ja", size=(1440, 1000)):
        page = self.page = self.browser.new_page(viewport={"width": size[0], "height": size[1]}, locale={"ja": "ja-JP", "en": "en-US"}[lang])
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda d: (self.said.append(d.message), d.accept()))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project?.titles.length === 4")
        page.evaluate("(lang) => { LANG = lang; renderAll(); }", lang)
        self.show(title)
        return page

    def show(self, i):
        self.page.locator(f"#sidebar .nav-item[data-id={i}]").first.click()
        there = {"t3": "$('#ss-play')", "t4": "($('#slot-drop') || S.tl?.id === 't4')"}.get(i, f"S.tl?.id === '{i}'")
        until(self.page, f"S.sel.view === 'title' && S.sel.id === '{i}' && {there}")

    def title(self, i="t1"):
        return self.page.evaluate("(i) => JSON.parse(JSON.stringify(S.project.titles.find((x) => x.id === i)))", i)

    def words(self):
        with open(os.path.join(self.folder, "media", "words.srt"), encoding="utf-8") as f:
            return f.read().strip()

    def undo(self):
        self.page.evaluate("() => document.activeElement.blur()")
        self.page.keyboard.press(pagekeys.mod(self.page) + "+z")

    def typed(self, selector, text, key="Enter"):
        field = self.page.locator(selector).first
        field.fill(text)
        field.press(key)

    def middle(self, selector, n=0):
        at = self.page.locator(selector).nth(n)
        at.scroll_into_view_if_needed()
        box = at.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def let_go(self, spot, *names):
        held = self.page.evaluate_handle("() => new DataTransfer()")
        for name in names:
            with open(os.path.join(self.desk, name), "rb") as f:
                self.page.evaluate("([dt, name, b64]) => dt.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name))",
                                   [held, name, base64.b64encode(f.read()).decode()])
        return self.page.evaluate(LET_GO, [held, *spot])

    def drag(self, start, end):
        mouse = self.page.mouse
        mouse.move(*start)
        mouse.down()
        mouse.move((start[0] + end[0]) / 2, (start[1] + end[1]) / 2, steps=5)
        mouse.move(*end, steps=5)
        mouse.move(*end)        # (a browser says dragenter first and dragover with the next move; no hand is so still)
        mouse.up()

    def until_said(self):
        for _ in range(600):
            if self.said:
                return
            self.page.wait_for_timeout(100)
        self.fail("nothing was said")

    def test_subtitles_where_they_are_edited(self):
        page = self.open("t1")
        until(page, f"{CUES}.length === 2 && {LANE}.length === 2")
        was = self.words()
        # the words at the playhead are over the picture, and the button of a subtitle brings the picture into sight
        page.locator("[data-go]").nth(1).click()
        until(page, "$('#sub-now').innerText === 'さようなら'")
        self.assertTrue(page.evaluate("(() => { const a = $('.viewer').getBoundingClientRect(), b = $('#main').getBoundingClientRect(); return a.bottom > b.top + 100 && a.top < b.bottom - 100; })()"))
        # the Monitor's time: a full-width number is one, what is no time is said and the time stays
        self.typed("#tc-input", "４．４")
        until(page, "S.playhead.t1 === 4.4 && $('#sub-now').innerText === ''")
        for text in ("abc", "1分30秒", ""):
            self.typed("#tc-input", text)
            until(page, "$('#tc-input').value === '00:00:04.400'")
            self.assertEqual(page.evaluate("[S.playhead.t1, $('#tc').textContent]"), [4.4, "00:00:04.400"])
        self.assertEqual(self.said, [page.evaluate("t('trim_bad_time')")] * 2)
        # a new one: in the list, in the file and in the timeline; and back again, a step at a time
        page.click("#sub-add")
        until(page, IN_CUE % 1)
        page.keyboard.type("あたらしい")
        page.keyboard.press("Tab")
        until(page, f"{LANE}[1] === 'あたらしい'")
        self.assertIn("00:00:04,400 --> 00:00:06,000\nあたらしい", self.words())
        self.undo()
        until(page, f"{CUES}[1]?.endsWith(I18N.ja.new_cue_text)")
        self.undo()
        until(page, f"{CUES}.length === 2 && {LANE}.length === 2")
        self.assertEqual(self.words(), was)
        # a time taken away is not the beginning
        self.typed(".cues tr[data-cue='1'] [data-f=start]", "", "Tab")
        page.locator(".cues .field-err", has_text="字幕 2").wait_for()
        self.assertEqual(self.words(), was)
        page.evaluate("() => { document.activeElement.blur(); renderAll(); }")
        # where one starts already there is no second: the disc would lose one of them
        until(page, f"{CUES}.length === 2 && !document.querySelector('.cues .field-err')")
        page.locator("[data-go]").first.click()
        until(page, "S.playhead.t1 === 1")
        page.click("#sub-add")
        page.locator(".cues .field-err", has_text="字幕 1").wait_for()
        self.assertEqual(self.words(), was)
        # from a subtitle in the timeline to its words
        page.locator(".tl-clip.sub").nth(1).dblclick()
        until(page, IN_CUE % 1)

    def test_a_second_sound_or_a_start_and_an_end(self):
        page = self.open("t1")
        page.click("#add-track")
        until(page, "P().titles[0].audio_tracks?.length === 2")
        self.assertEqual([(x.get("stream", 0), x.get("lang")) for x in self.title()["audio_tracks"]], [(0, "ja"), (1, "en")])
        # which file it is can be read, and the button that takes it away is all in the panel
        row = page.evaluate("""() => { const box = $("#inspector").getBoundingClientRect(), of = (q) => $(`#inspector [data-track="1"] ${q}, #inspector [data-del-track="1"]`.split(", ")[q ? 0 : 1]).getBoundingClientRect();
          return [of("select").width, of("").width, of("").right - box.right]; }""")
        self.assertGreater(row[0], 120)
        self.assertGreater(row[1], 15)
        self.assertLessEqual(row[2], 0)
        # a third is the first again: the file has two
        page.click("#add-track")
        page.locator("[data-track-same='2']").wait_for()
        page.click("[data-del-track='2']")
        until(page, "P().titles[0].audio_tracks?.length === 2")
        # no start and no end beside it, and what is in the way
        self.assertTrue(page.is_disabled("#trim-in") and page.is_disabled("#trim-out-here"))
        self.assertIn("音声", page.inner_text("#trim-clash"))
        for n in (1, 0):
            page.click(f"[data-del-track='{n}']")
            until(page, f"(P().titles[0].audio_tracks || []).length === {n}")
        until(page, "!$('#trim-in').disabled")
        self.typed("#trim-in", "０：０３")
        until(page, "P().titles[0].in === '00:00:03.000'")
        # and the other way round
        until(page, "$('#add-track').disabled && $('#add-angle').disabled")
        self.assertEqual(page.inner_text("#track-why"), page.evaluate("t('why_trimmed')"))
        # nor sound or a picture copied as it is, in the dialog as in Properties, whichever way the engine has it chosen
        new = page.evaluate("is2()")
        refused = page.locator("#modal .field-err", has_text=page.evaluate("t('why_trimmed')"))
        page.evaluate("() => runCommand('transcode_settings')")
        page.select_option("#modal [data-k='audio.codec']", "dts")
        refused.wait_for()
        if new:
            page.select_option("#tf-enc", "false")
            refused.nth(1).wait_for()
            self.assertEqual(page.input_value("#tf-enc"), "true")
        else:
            self.assertTrue(page.is_disabled("#tf-copy") and page.is_disabled("#ti-copy"))
        self.assertEqual(page.input_value("#modal [data-k='audio.codec']"), "ac3")
        page.click("#tf-ok")
        self.assertEqual([self.title().get(k) for k in ("audio", "transcode")], [None, None])
        # (given to the others in one step, it does not reach the cut one; and it is named where the times are)
        page.evaluate("() => commit((p) => Object.assign(p.titles[3], { source: 'media/two.mp4', transcode: false }))")
        self.show("t4")
        until(page, "$('#trim-clash')?.textContent.includes(t(is2() ? 'enc_false' : 'no_transcode'))")
        if new:
            page.click("#ti-enc-others")
            self.assertEqual(page.get_attribute("[data-other='t1']", "title"), page.evaluate("t('why_trimmed')"))
            self.assertTrue(page.is_disabled("[data-other='t1']"))
            page.click("#enc-use")
            self.assertIsNone(self.title().get("transcode"))
        # joined clips are encoded: no sound copied there either, and an encode preset leaves it out for both
        self.show("t2")
        self.assertEqual(page.get_attribute("#inspector [data-k='audio.passthrough']", "title"), page.evaluate("t('why_clips')"))
        self.assertTrue(page.is_disabled("#inspector [data-k='audio.passthrough']"))
        page.select_option("#inspector [data-k='audio.codec']", "dts")
        page.locator("#inspector .field-err", has_text=page.evaluate("t('why_clips')")).wait_for()
        self.assertEqual(page.evaluate("""[["dts"], ["ac3", true]].map(([codec, passthrough]) => P().titles.slice(0, 2).map((x) => { x = JSON.parse(JSON.stringify(x));
          applyEncodePreset(x, { audio: { codec, bitrate: "384k", ...(passthrough ? { passthrough } : {}) } }); return x.audio; }))"""),
                         [[{"bitrate": "384k"}] * 2, [{"codec": "ac3", "bitrate": "384k"}] * 2])
        self.show("t1")
        self.assertEqual(self.said, [])
        # a second track of subtitles is the next file, not the same again
        with open(os.path.join(self.folder, "media", "xx.srt"), "w", encoding="utf-8") as f:
            f.write(SRT)
        page.evaluate("() => refreshMedia()")
        until(page, "mediaOf('subtitle').length === 2")
        page.evaluate("() => renderInspector()")
        page.click("#add-sub")
        until(page, "P().titles[0].subtitles.length === 2")
        self.assertEqual([x["file"] for x in self.title()["subtitles"]], ["media/words.srt", "media/xx.srt"])

    def test_the_fault_of_another_title(self):
        page = self.open("t1")
        page.evaluate("() => commit((p) => { p.titles[0].source = 'media/gone.mp4'; })")
        until(page, "S.check?.issues?.length")
        self.show("t2")
        until(page, "S.tl.dur > 11.9 && document.querySelectorAll('.tl-clip.clip, .tl-clip[data-clip]').length >= 2")
        self.show("t3")
        page.click("#ss-play")
        until(page, "!$('#player').hidden")
        # its own is said, with the file
        page.evaluate("() => commit((p) => { p.titles[2].slideshow.slides[0].image = 'media/gone.png'; })")
        until(page, "$('#proxy-msg').hidden")
        page.click("#ss-play")
        until(page, "$('#proxy-msg').textContent.includes('media/gone.png')")

    def test_files_let_go_on_a_title(self):
        page = self.open("t3")
        slides = lambda: [s["image"] for s in self.title("t3")["slideshow"]["slides"]]
        x, y = self.middle("[data-slide='1'] img")
        self.assertEqual(self.let_go((x - 30, y), "sea.png", "hill.png", "voice.wav", "more.mp4")[:2], [page.evaluate("t('drop_title', { t: 'Pictures' })"), "p-center"])
        until(page, "P().titles[2].slideshow.slides.length === 4")
        self.assertEqual(slides(), ["media/a.png", "media/sea.png", "media/hill.png", "media/b.png"])
        self.assertEqual(self.title("t3")["slideshow"]["audio"], "media/voice.wav")
        self.assertEqual(self.said, [page.evaluate("t('drop_show_no', { f: 'more.mp4' })")])
        page.click("#st-undo")
        until(page, "P().titles[2].slideshow.slides.length === 2 && !P().titles[2].slideshow.audio")
        # one of the project's own files, dragged from the list to the end
        self.drag(self.middle("#sidebar .media-item[data-media='media/sea.png']"), self.middle(".slide.add"))
        until(page, "P().titles[2].slideshow.slides.length === 3")
        self.assertEqual(slides()[2], "media/sea.png")
        # a title without a recording: the text over the window does not take it away; its subtitles with it, and back
        self.show("t4")
        self.let_go(self.middle("#slot-drop"), "voice.wav", "more.mp4", "字幕.srt")
        until(page, "P().titles[3].source?.startsWith('media/more') && P().titles[3].subtitles?.length === 1 && P().titles[3].audio_tracks?.length === 2 && S.tl?.id === 't4'")
        page.click("#st-undo")
        until(page, "!P().titles[3].source && !P().titles[3].subtitles && $('#slot-drop')")
        # one made from a sound takes the picture it shows, and no clips, in its list of clips as here: the disc would be refused
        page.evaluate("() => commit((p) => { p.titles[3].source = 'media/narration.wav'; })")
        until(page, "S.tl?.id === 't4' && $('#clip-add')?.disabled")
        self.said.clear()
        self.let_go(self.middle(".tl-lane.chapters"), "more.mp4", "sea.png")
        self.until_said()
        self.assertEqual(self.said, [page.evaluate("t('clip_sound_no')")])
        self.assertTrue(self.title("t4")["picture"].startswith("media/sea"))
        self.assertNotIn("clips", self.title("t4"))
        # subtitles, a sound and a list of chapters on the timeline
        self.show("t1")
        until(page, f"{LANE}.length === 2")
        # (a sound on the row of the title's own; beside it, in 2.0, it is music: §510)
        spot, own, new = self.middle(".tl-lane.chapters"), self.middle("#tl .tl-row.lane-audio .tl-track"), page.evaluate("is2()")
        self.said.clear()
        page.evaluate(HEARD_LATE, 3)
        self.assertEqual(self.let_go(own, "字幕.srt", "voice.wav", "letters.ttf")[:2], [page.evaluate("t('drop_title', { t: '発表会' })"), "p-timeline"])
        until(page, "P().titles[0].subtitles.length === 2")
        self.until_said()
        self.assertEqual([x.get("lang") for x in self.title()["audio_tracks"]], ["ja", None])
        self.assertTrue(self.title()["audio_tracks"][1]["source"].startswith("media/voice"))
        self.assertEqual(self.said, [page.evaluate("t('drop_title_no', { f: 'letters.ttf' })")])
        page.click("#st-undo")
        until(page, "P().titles[0].subtitles.length === 1 && !P().titles[0].audio_tracks")
        self.let_go(spot, "songs.txt")
        until(page, "P().titles[0].chapters[1]?.name === 'つぎ'")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "media", "songs.txt")))
        self.said.clear()
        self.let_go(spot, "words.txt")
        self.until_said()
        self.assertEqual(self.said, ["words.txt: 1 行目: just は時刻（HH:MM:SS.mmm）ではありません。"])
        # a video joins the title's own, whose picture can no longer be used as it is: asked, and the setting goes too
        # (joined clips have no field for it); what they cannot have is said when a sound comes
        page.evaluate("() => commit((p) => { p.titles[0].transcode = false; })")
        self.said.clear()
        self.let_go(spot, "more.mp4")
        until(page, "P().titles[0].clips?.length === 2")
        self.assertNotIn("transcode", self.title())
        self.assertIn(page.evaluate("t('clip_drop_video')"), " ".join(self.said))
        self.said.clear()
        self.let_go(spot, "voice.wav")
        if new:
            until(page, "P().titles[0].audio?.music?.length === 1")
        else:
            self.until_said()
        self.assertEqual(self.said, [] if new else [page.evaluate("t('tracks_clips')")])

    def test_order_and_chapters_with_the_mouse(self):
        page = self.open("t1")
        times = lambda: page.evaluate("chapterEntries(P().titles.find((x) => x.id === 't1')).map((c) => c.time)")
        order = lambda: page.evaluate("P().titles.map((x) => x.id).join(' ')")
        row = lambda i, y: (lambda b: (b["x"] + 60, b["y"] + y * b["height"]))(page.locator(f"#sidebar .nav-item[data-id={i}]").first.bounding_box())
        self.drag(row("t3", .5), row("t1", .2))
        until(page, "P().titles[0].id === 't3'")
        self.assertEqual(order(), "t3 t1 t2 t4")
        self.drag(row("t3", .5), row("t4", .8))
        until(page, "P().titles[3].id === 't3'")
        self.assertEqual(order(), "t1 t2 t4 t3")
        # in the order of a head there is no place to put it: said, with the way
        page.evaluate("() => { S.sort = { project: { col: 'c-name', down: false } }; renderSidebar(); }")
        self.drag(row("t3", .5), row("t1", .2))
        self.until_said()
        self.assertEqual((order(), self.said), ("t1 t2 t4 t3", [page.evaluate("t('order_sorted')")]))
        self.said.clear()
        # a chapter's mark over the slider: dragged, but not past the next one; clicked it goes there; its menu
        x, y = self.middle(".marker", 1)
        self.drag((x, y), (x + 40, y))
        until(page, "S.playhead.t1 > 5.2")
        moved = times()
        self.assertTrue(5.2 < moved[1] < 12, moved)
        self.assertEqual(page.evaluate("S.playhead.t1"), moved[1])
        x, y = self.middle(".marker", 1)
        self.drag((x, y), (x + 900, y))
        until(page, "S.playhead.t1 > 11")
        self.assertTrue(11.9 < times()[1] < 12, times())
        page.mouse.click(*self.middle(".marker", 2))
        until(page, "S.playhead.t1 === 12")
        page.mouse.click(*self.middle(".marker", 1), button="right")
        page.locator(".popup", has_text=page.evaluate("t('delete')")).wait_for()
        page.keyboard.press("Escape")
        # its time typed in the list
        self.typed("[data-ch-time='1']", "７．５")
        until(page, "S.playhead.t1 === 7.5")
        self.assertEqual(times(), [0, 7.5, 12])
        for text in ("99", "abc"):
            self.typed("[data-ch-time='1']", text)
            until(page, "$('[data-ch-time=\"1\"]').value === '00:00:07.500'")
        self.assertEqual((times(), self.said), ([0, 7.5, 12], [page.evaluate("t('ch_time_range', { n: 2, a: '00:00:00.000', b: '00:00:12.000' })"), page.evaluate("t('trim_bad_time')")]))
        # the line of the playhead over a sound: it goes with the mouse, and the sound's properties stay away
        page.evaluate("() => S.titleSeek(2)")
        until(page, "S.playhead.t1 === 2")
        line, (_, y) = self.middle("#tl-playhead")[0], self.middle(".tl-clip.audio")
        self.drag((line, y), (line + 150, y))
        until(page, "Math.abs(S.playhead.t1 - 2 - 150 / S.tl.pps) < 0.1")
        self.assertFalse(page.evaluate("!!document.activeElement.closest('#inspector')"))
        # chapters at intervals: 0 is none
        page.evaluate("() => runCommand('chapters_interval')")
        for text in ("0", ""):
            page.fill("#ci-n", text)
            until(page, "$('#ci-ok').disabled")
            page.locator("#modal", has_text=page.evaluate("t('ci_zero')")).wait_for()
        page.fill("#ci-n", "2")
        until(page, "!$('#ci-ok').disabled")

    def test_it_can_be_read(self):
        for lang, size in (("ja", (1400, 900)), ("en", (960, 600))):
            page = self.open("t2", lang, size)
            # joined clips: how one goes to the next, and names that are not one letter a line
            until(page, "document.querySelectorAll('table.clips tr').length === 2")
            self.assertGreater(page.evaluate("$('table.clips select').getBoundingClientRect().width"), 80)
            self.assertLess(page.evaluate("$('table.clips .src').getBoundingClientRect().height"), 70)
            # the list's head and its lengths
            head = lambda: page.inner_text(".proj-preview")
            until(page, "/00:00:1[12]/.test($('.proj-preview').innerText)")
            self.assertIn(page.evaluate("t('clips_n', { n: 2 })"), head())
            self.assertTrue(page.evaluate("$('.proj-preview img')?.src.includes('two.mp4')"))
            self.show("t3")
            until(page, "$('.proj-preview').innerText.includes('00:00:08')")
            self.assertIn(page.evaluate("t('n_pics', { n: 2 })"), head())
            # a picture's card holds its buttons
            self.assertEqual(page.evaluate("""[...document.querySelectorAll('.slide')].flatMap((card) => [...card.querySelectorAll('button, input, select')]
              .filter((e) => e.offsetWidth && e.getBoundingClientRect().right > card.getBoundingClientRect().right).map((e) => e.outerHTML))"""), [])
            # light letters on the dark boxes over the picture and over the window
            self.show("t1")
            until(page, f"{LANE}.length === 2")
            light = "(q) => { const [r, g, b] = getComputedStyle(document.querySelector(q)).color.match(/\\d+/g).map(Number); return (r + g + b) / 3; }"
            for q in ("#tc", "#proxy-msg", "#drop-overlay"):
                self.assertGreater(page.evaluate(light, q), 200, q)
            # the look of one subtitle track: each number has its word, and all of it is in the panel
            look = page.evaluate("""[...document.querySelectorAll('#inspector [data-k^="style."]')].filter((e) => e.offsetWidth).map((e) => [e.dataset.k, e.closest('label')?.innerText.trim() || '',
              e.getBoundingClientRect().right <= $('#inspector').getBoundingClientRect().right])""")
            self.assertTrue({"style.size", "style.margin"} <= {k for k, _, _ in look}, look)
            self.assertTrue(all(inside and (word or k not in ("style.size", "style.margin")) for k, word, inside in look), look)
            # a long note is one line, with the counts and the way back beside it
            page.evaluate("() => { commit((p) => { p.titles[0].name += 'x'; }); sayNote('A long note about what was done. '.repeat(9), true); }")
            until(page, "$('#st-undo')")
            self.assertEqual(page.evaluate("[...$('#statusbar').children].filter((e) => { const r = e.getBoundingClientRect(); return r.height > 26 || r.bottom > innerHeight + 3 || r.right > innerWidth; }).map((e) => e.outerHTML)"), [])
            page.click("#st-undo")
            until(page, "!P().titles[0].name.endsWith('x')")
            # while it plays, the timeline's own clock and the chapter's number go too
            page.click("#play")
            until(page, "!$('#player').hidden")
            page.evaluate("() => { const v = $('#player'); Object.defineProperty(v, 'currentTime', { value: 6, writable: true }); v.ontimeupdate(); }")
            self.assertEqual(page.evaluate("[$('#tc').textContent, $('#tl-tc').textContent, $('#mon-ch').textContent]"), ["00:00:06.000", "00:00:06.000", "02"])
            page.close()


if __name__ == "__main__":
    unittest.main()
