"""Chapters from a list of names: the faults a bug check of 1.5.1 found, each
pinned (DECISIONS §151)."""

import codecs
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

from oncemore import namelist, silencechapters as sc
from oncemore.errors import OncemoreError
from oncemore.gui.server import backup_order
from oncemore.scaffold import sample_project

from .helpers import have, run_cli
from .test_silencechapters import NS, TestMarker, excel_like

FFMPEG = have("ffmpeg", "ffprobe")


def write(path, data):
    with open(path, "wb") as f:
        f.write(data)
    return path


class TestLists(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-bugcheck-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def test_heading_order(self):
        # チーム名 wins over a column before it with another known heading
        p = self.path("songs.xlsx")
        excel_like(p, [["No.", "曲名", "チーム名"], [1, "Let It Go", "桜組"],
                       [2, "Thriller", "キッズ"]])
        self.assertEqual(namelist.read(p), ["桜組", "キッズ"])

    def test_line_break_in_a_cell(self):
        p = write(self.path("br.csv"), '"チーム名"\n"桜組\nキッズ"\nジャズ\n'.encode())
        self.assertEqual(namelist.read(p), ["桜組 キッズ", "ジャズ"])
        self.assertEqual(sc.clean(["a\nb", " c "]), ["a b", "c"])
        with self.assertRaisesRegex(OncemoreError, "name 2 is empty"):
            sc.clean(["a", "  "])

    def test_classic_mac_line_ends(self):
        p = write(self.path("mac.csv"), "チーム名\r桜組\rキッズ\r".encode())
        self.assertEqual(namelist.read(p), ["桜組", "キッズ"])

    def test_tabs_and_utf16(self):
        p = write(self.path("t.txt"), "No.\tチーム名\n1\t桜組\n2\tキッズ\n".encode())
        self.assertEqual(namelist.read(p), ["桜組", "キッズ"])
        # Excel's "Unicode text"
        p = write(self.path("u.txt"),
                  codecs.BOM_UTF16_LE + "No.\tチーム名\r\n1\t桜組\r\n".encode("utf-16-le"))
        self.assertEqual(namelist.read(p), ["桜組"])

    def test_hidden_first_sheet(self):
        p = self.path("hidden.xlsx")
        excel_like(p, [["チーム名"], ["桜組"]])
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        parts["xl/workbook.xml"] = (
            f'<workbook xmlns="{NS}" xmlns:r="{rel}"><sheets>'
            '<sheet name="calc" sheetId="2" state="hidden" r:id="rId9"/>'
            '<sheet name="Sheet1" sheetId="1" r:id="rId7"/></sheets></workbook>').encode()
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        self.assertEqual(namelist.read(p), ["桜組"])

    def test_error_names_the_file_given(self):
        p = write(self.path("tmp-copy.xlsx"), b"not a zip")
        with self.assertRaisesRegex(OncemoreError, "^teams.xlsx: not an Excel"):
            namelist.read(p, shown="teams.xlsx")


class TestMenus(unittest.TestCase):
    def apply(self, d, title, n):
        sc.apply(d, title, {"chapters": [i * 10.0 for i in range(n)],
                            "names": [f"N{i + 1}" for i in range(n)]})

    def test_a_users_menu_kept(self):
        d = sample_project()
        d["menus"].append({"id": "program-2025", "buttons": [
            {"id": "b", "label": "X", "x": 60, "y": 60, "action": "title:t1"}]})
        self.apply(d, "t1", 3)
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "program-2025", "program"])

    def test_root_menu_kept_and_pages_in_place(self):
        d = sample_project()
        self.apply(d, "t1", 14)
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "program", "program-2"])
        d["menus"].append({"id": "after", "buttons": [
            {"id": "b", "label": "TO PAGE 2", "x": 60, "y": 60, "action": "menu:program-2"}]})
        d["titles"][0]["end_action"] = "menu:program-2:act13"
        self.apply(d, "t1", 7)                      # (a shorter list: one page)
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "program", "after"])
        # links to the page that went: to the first page
        self.assertEqual(d["menus"][2]["buttons"][0]["action"], "menu:program")
        self.assertEqual(d["titles"][0]["end_action"], "menu:program")

    def test_second_title_its_own_menu(self):
        d = sample_project()
        d["titles"].append(dict(d["titles"][0], id="t9"))
        self.apply(d, "t1", 3)
        self.apply(d, "t9", 3)
        ids = [m["id"] for m in d["menus"]]
        self.assertEqual(ids, ["main", "program", "program_t9"])
        self.assertTrue(all(b["action"].startswith("chapter:t1:") for b in d["menus"][1]["buttons"]
                            if b["id"].startswith("act")))
        self.apply(d, "t9", 4)                      # (again: its own menu replaced)
        self.assertEqual([m["id"] for m in d["menus"]], ids)

    def test_long_label_short_of_the_page_number(self):
        heading = "SAKURA DANCE SCHOOL 2026 SPRING"     # (539 px wide: fits 600, not 520)
        one = sc.menu("program", "t1", ["A"], heading)[0]
        two = sc.menu("program", "t1", [f"N{i}" for i in range(13)], heading)[0]
        self.assertEqual(one["texts"][0]["text"], heading)
        self.assertTrue(two["texts"][0]["text"].endswith("..."), two["texts"][0]["text"])

    def test_jingle_at_the_very_end(self):
        # with the chapter after the jingle, a jingle ending the recording is
        # no part (the chapter would be past the end)
        with mock.patch.object(sc, "marker_plays", lambda *a, **k: ([(10.0, 0.9), (40.0, 0.9)], 2.0, 42.0)):
            r = sc.plan("rec.mp4", ["A", "B"], marker="j.wav", marker_at="end")
        self.assertEqual(r["chapters"], [0.0, 12.0])


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestSound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-bugcheck-sound-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def ff(self, name, *args):
        out = os.path.join(self.tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, out], check=True)
        return out

    def test_a_click_at_the_start(self):
        # a click of two samples: ffmpeg writes the silence's start as
        # 4.16667e-05, once read as 4.167 (an act at 9 s)
        p = self.ff("click.wav", "-f", "lavfi", "-i",
                    "aevalsrc='if(lt(n,2),0.9,0.3*sin(2*PI*440*t)*(between(t,10,20)+between(t,26,36)))'"
                    ":s=48000:d=36")
        found, duration = sc.silences(p)
        self.assertLess(found[0][0], 0.01)
        self.assertEqual(sc.act_starts(found, duration), [0.0, 25.0])

    def test_picture_longer_than_the_sound(self):
        # the sound ends at 56 s in silence, the picture at 60 s: that silence
        # runs to the end of the sound and bounds no act
        p = self.ff("short.mp4", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=60",
                    "-f", "lavfi", "-i",
                    "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,20)+between(t,26,50))':s=48000:d=56",
                    "-c:v", "mpeg4", "-c:a", "aac")
        found, duration = sc.silences(p)
        self.assertLess(duration, 57)
        self.assertEqual(sc.act_starts(found, duration), [0.0, 25.0])


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestJingle(unittest.TestCase):
    """The marker's envelope and its file (a test of synthetic recitals with
    known plays found these)."""

    setUpClass = classmethod(TestMarker.setUpClass.__func__)
    tearDownClass = classmethod(TestMarker.tearDownClass.__func__)
    JINGLE, MUSIC = TestMarker.JINGLE, TestMarker.MUSIC

    def test_no_dips_where_it_plays(self):
        # the resampler rang the energy below 0, read as -100 dB in sound
        # that plays (a third of the frames): plays were missed in a hall
        env = sc.envelope(self.jingle)
        self.assertGreaterEqual(min(v for f in env for v in f), -60)

    def test_silence_around_the_jingle(self):
        # exported with a second of nothing before it and three after: once
        # 2 of 3 plays, and every chapter a second early
        padded = os.path.join(self.tmp, "padded.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", self.jingle,
                        "-af", "adelay=1000,apad=pad_dur=3", padded], check=True)
        names = ["Opening", "A", "B", "C"]
        r = sc.plan(self.show, names, marker=padded)
        self.assertEqual(r["chapters"], [0.0, 8.0, 28.0, 48.0])
        r = sc.plan(self.show, names, marker=padded, marker_at="end")
        self.assertEqual(r["chapters"], [0.0, 14.0, 34.0, 54.0])

    def test_no_shorter_clip_asked_for(self):
        # a clip of 2-3 s matched other music: the hint no longer asks for one
        with self.assertRaises(OncemoreError) as e:
            sc.plan(self.show, ["A", "B", "C", "D", "E"], marker=self.jingle)
        self.assertNotIn("shorter", e.exception.hint or "")


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestCommand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-bugcheck-cli-")
        cls.dir = os.path.join(cls.tmp, "show")
        os.makedirs(os.path.join(cls.dir, "media"))
        cls.rec = os.path.join(cls.dir, "media", "rec.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,10)+between(t,16,26)+gt(t,32))'"
                        ":s=48000:d=40", cls.rec], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=160x90:r=25:d=40", "-an", "-c:v", "mpeg4",
                        os.path.join(cls.dir, "media", "cam.mp4")], check=True)
        cls.names = write(os.path.join(cls.tmp, "n.csv"), "チーム名\nA\nB\nC\n".encode())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def project(self, name="project.oncemore.json", **title):
        d = sample_project()
        d["titles"] = [dict({"id": "show", "source": "media/cam.mp4",
                             "audio_tracks": [{"source": "media/rec.wav"}]}, **title)]
        d["menus"] = []
        d["disc"].pop("first_play", None)
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        return path

    def load(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def test_writes_the_file_named_and_keeps_each_version(self):
        other = self.project()
        before = self.load(other)
        named = self.project("recital.json")
        backups = os.path.join(self.dir, ".oncemore-backup")
        shutil.rmtree(backups, ignore_errors=True)
        # (the camera file has no sound: the recorder's track is read)
        rc, out, err = run_cli("chapters", named, "--names", self.names, "--write")
        self.assertEqual(rc, 0, err + out)
        self.assertEqual(len(self.load(named)["titles"][0]["chapters"]), 3)
        self.assertEqual(self.load(other), before)
        rc, out, err = run_cli("chapters", named, "--names", self.names, "--write")
        self.assertEqual(rc, 0, err + out)
        kept = [json.load(open(os.path.join(backups, n), encoding="utf-8"))
                for n in sorted(os.listdir(backups), key=backup_order)]
        self.assertEqual([len(k["titles"][0].get("chapters") or []) for k in kept], [0, 3])

    def test_bad_values_are_messages(self):
        path = self.project()
        for args, msg in ((["--marker-from", "abc"], "--marker-from"),
                          (["--preroll", "-3"], "--preroll 0 s or more"),
                          (["--silence", "0"], "--silence is more than 0 s")):
            rc, out, err = run_cli("chapters", path, "--names", self.names, *args)
            self.assertNotEqual(rc, 0)
            self.assertIn(msg, err + out)
            self.assertNotIn("Traceback", err + out)


class TestRound3(unittest.TestCase):
    """The faults a third look found, from the rest of the project (§153)."""

    def apply(self, d, title, names, **kw):
        sc.apply(d, title, {"chapters": [i * 10.0 for i in range(len(names))],
                            "names": list(names)}, **kw)

    def test_capitals_fit_their_column(self):
        # wider than the 0.62 em guessed: they ran into the second column
        from oncemore.build import button_overlaps
        from oncemore.project import build_project
        d = sample_project()
        names = ["MOMOIRO DANCE WORKSHOP", "BOMBSHELL MAMBO WOMEN", "WWWWWWWWWWWWWWWWWWW",
                 "MMMMMMMMMMMMMMMMMMMM"] * 3
        self.apply(d, "t1", names)
        self.assertEqual(button_overlaps(build_project(d, os.getcwd(), check_files=False)), [])

    def test_emoji_refused_by_name(self):
        d = sample_project()
        with self.assertRaisesRegex(OncemoreError, r"name 2 \(Team 🔥\) has a character"):
            self.apply(d, "t1", ["Kids", "Team 🔥"])
        self.assertNotIn("program", [m["id"] for m in d["menus"]])

    def test_renamed_menu_is_the_one_written(self):
        d = sample_project()
        self.apply(d, "t1", ["A", "B"])
        m = next(x for x in d["menus"] if x["id"] == "program")
        m["id"] = "teams"
        d["titles"][0]["end_action"] = d["disc"]["first_play"] = "menu:teams"
        self.apply(d, "t1", ["A", "B2"])
        self.assertEqual([x["id"] for x in d["menus"]], ["main", "teams"])
        self.assertIn("02  B2", [b["label"] for b in d["menus"][1]["buttons"]])

    def test_a_persons_program_menu_kept(self):
        d = sample_project()
        mine = [{"id": "program", "buttons": [
                    {"id": "b", "label": "SHOW", "x": 60, "y": 60, "action": "title:t1"}]},
                {"id": "program-2", "buttons": [
                    {"id": "b", "label": "BACK", "x": 60, "y": 60, "action": "menu:program"}]}]
        d["menus"] += json.loads(json.dumps(mine))
        self.apply(d, "t1", ["A", "B"])
        self.assertEqual(d["menus"][1:3], mine)
        self.assertEqual(d["menus"][3]["id"], "program_t1")
        with self.assertRaisesRegex(OncemoreError, "the project's own"):
            self.apply(d, "t1", ["A", "B"], menu_id="program")

    def test_long_title_ids_their_own_menus(self):
        d = sample_project()
        a, b = "recital_2025_spring_afternoon_A", "recital_2025_spring_afternoon_B"
        # (a third title's list is "program": theirs were cut to one id)
        d["titles"] += [dict(d["titles"][0], id=a), dict(d["titles"][0], id=b)]
        for t in d["titles"]:
            t.pop("end_action", None)
        self.apply(d, "t1", ["X", "Y"])
        for t in (a, a, b):
            self.apply(d, t, ["X", "Y"])
        ids = [m["id"] for m in d["menus"] if m["id"] != "main"]
        self.assertEqual(len(ids), 3, ids)
        self.assertEqual([t.get("end_action") for t in d["titles"][-2:]],
                         [f"menu:{ids[1]}", f"menu:{ids[2]}"])

    def test_shorter_list_sets_the_defaults(self):
        # the title and the disc were the old copies when a page went
        d = sample_project()
        d["disc"].pop("first_play", None)
        self.apply(d, "t1", [f"N{i}" for i in range(30)])
        d["titles"][0].pop("end_action", None)
        d["disc"].pop("first_play", None)
        d["scripts"] = {"s": "jump menu:program-3;"}
        self.apply(d, "t1", [f"N{i}" for i in range(20)])
        self.assertEqual(d["titles"][0]["end_action"], "menu:program")
        self.assertEqual(d["disc"]["first_play"], "menu:program")
        self.assertEqual(d["scripts"]["s"], "jump menu:program;")

    def test_date_cells_refused(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "d.xlsx")
        excel_like(p, [["チーム名"], ["桜組"], ["キッズ"]])
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        sheet = next(n for n in parts if n.startswith("xl/worksheets/"))
        # the second name a date (3-1 typed: March 1st), style 1 a date format
        parts[sheet] = re.sub(rb'<c r="A3"[^>]*>.*?</c>', b'<c r="A3" s="1"><v>46082</v></c>',
                              parts[sheet])
        parts["xl/styles.xml"] = (
            f'<styleSheet xmlns="{NS}"><numFmts count="1"><numFmt numFmtId="176" '
            'formatCode="m&quot;月&quot;d&quot;日&quot;"/></numFmts><cellXfs count="2">'
            '<xf numFmtId="0"/><xf numFmtId="176"/></cellXfs></styleSheet>').encode()
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        with self.assertRaisesRegex(OncemoreError, "^A3: a date or a time"):
            namelist.read(p)


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestSecondStream(unittest.TestCase):
    def test_the_titles_stream_is_read(self):
        # the mixer's feed on the second stream, the camera's microphone
        # (no pauses) on the first
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "two.mkv")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "anoisesrc=a=0.1:d=40:r=48000", "-f", "lavfi", "-i",
                        "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,10)+between(t,16,26)+gt(t,32))'"
                        ":s=48000:d=40", "-map", "0", "-map", "1", "-c:a", "pcm_s16le", p],
                       check=True)
        title = {"source": "two.mkv", "audio_tracks": [{"stream": 1}]}
        self.assertEqual(sc.stream_of(title), 1)
        r = sc.plan(p, ["A", "B", "C"], stream=sc.stream_of(title))
        self.assertEqual(r["chapters"], [0.0, 15.0, 31.0])


class TestRemoteDown(unittest.TestCase):
    def test_down_goes_row_by_row(self):
        # a wide name's middle sits far right: the down key went from 08 to
        # 10 under it, past the narrow 09, which only right reached
        from oncemore.menu import MenuBuilder, find_font
        from oncemore.project import build_project
        d = sample_project()
        names = ["キッズ", "ジャズ", "HIP HOP", "バレエ", "タップ", "チア",
                 "A", "ジャズ上級「Sing, Sing, Sing」", "B", "ミュージカル『アニー』より",
                 "C", "フィナーレ", "D", "E"]
        sc.apply(d, "t1", {"chapters": [i * 10.0 for i in range(len(names))],
                           "names": names})
        p = build_project(d, os.getcwd(), check_files=False)
        m = next(x for x in p.menus if x.id == "program")
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work, True)
        nav = {g.id: g.nav for g in MenuBuilder(p, work, font=find_font(None)).layout(m)}
        for start, want in (("act1", ["act2", "act3", "act4", "act5", "act6", "playall"]),
                            ("act7", ["act8", "act9", "act10", "act11", "act12", "next"])):
            got, at = [], start
            for _ in want:
                at = nav[at]["down"]
                got.append(at)
            self.assertEqual(got, want)
        self.assertEqual(nav["act9"]["left"], "act3")
        self.assertEqual(nav["next"]["up"], "act12")


class TestRound3Lists(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def sheet(self, name, edit):
        p = os.path.join(self.tmp, name)
        excel_like(p, [["チーム名"], ["桜組"], ["キッズ"], ["ジャズ"]])
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        edit(parts)
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        return p

    def test_broken_workbooks_are_messages(self):
        def no_workbook(parts):
            del parts["xl/workbook.xml"]

        def cut_short(parts):
            n = next(k for k in parts if k.startswith("xl/worksheets/"))
            parts[n] = parts[n][:len(parts[n]) // 2]
        for edit in (no_workbook, cut_short):
            with self.assertRaisesRegex(OncemoreError, "cannot read it as an Excel workbook"):
                namelist.read(self.sheet("broken.xlsx", edit))

    def test_what_excel_writes(self):
        def edit(parts):
            n = next(k for k in parts if k.startswith("xl/worksheets/"))
            x = parts[n].decode()
            x = x.replace("チーム名", "ﾁｰﾑ名（出演順）").replace("桜組", "桜組_x000D_")
            x = re.sub(r'<row r="3"', '<row r="3" hidden="1"', x)
            parts[n] = x.encode()
        # half-width heading with a note; Excel's escape of a carriage
        # return; a hidden row (a team that withdrew); a workbook with macros
        p = self.sheet("list.xlsm", edit)
        self.assertEqual(namelist.read(p), ["桜組", "ジャズ"])


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestRound3Jingle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-bc3-")
        ff = ["ffmpeg", "-v", "error", "-y"]
        cls.jingle = os.path.join(cls.tmp, "jingle.wav")
        subprocess.run(ff + ["-f", "lavfi", "-i", TestMarker.JINGLE, cls.jingle], check=True)
        cls.chime = os.path.join(cls.tmp, "chime.wav")
        subprocess.run(ff + ["-i", cls.jingle, "-t", "1.5", cls.chime], check=True)
        # a hall quiet as digital silence: 8 s, then jingle + music three times
        cls.show = os.path.join(cls.tmp, "quiet.wav")
        subprocess.run(ff + ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=8"]
                       + ["-i", cls.jingle, "-f", "lavfi", "-i", TestMarker.MUSIC] * 3
                       + ["-filter_complex", "[1]aformat=channel_layouts=mono[a];"
                          "[2]aformat=channel_layouts=mono[b];[3]aformat=channel_layouts=mono[c];"
                          "[4]aformat=channel_layouts=mono[d];[5]aformat=channel_layouts=mono[e];"
                          "[6]aformat=channel_layouts=mono[f];"
                          "[0][a][b][c][d][e][f]concat=n=7:v=0:a=1[o]",
                          "-map", "[o]", cls.show], check=True)
        cls.halls = [cls.show]
        for a in ("0.006", "0.01"):             # (room noise of about -45 and -40 dB)
            cls.halls.append(os.path.join(cls.tmp, f"noisy{a}.wav"))
            subprocess.run(ff + ["-i", cls.show, "-f", "lavfi", "-i",
                                 f"anoisesrc=a={a}:c=pink:d=68:r=48000", "-filter_complex",
                                 "[0][1]amix=inputs=2:normalize=0:duration=first[o]",
                                 "-map", "[o]", cls.halls[-1]], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_a_short_chime(self):
        # the filters held back their last second: a chime of 1.5 s had no
        # envelope at all ("less than a second of sound")
        self.assertEqual(len(sc.envelope(self.chime, trim=True)), 15)
        plays, length, _ = sc.marker_plays(self.show, self.chime)
        self.assertEqual([t for t, _ in plays], [8.0, 28.0, 48.0])
        self.assertAlmostEqual(length, 1.5)

    def test_cut_a_second_early_in_any_hall(self):
        # the jingle's start set a second early: in a pause quieter than
        # -60 dB that second was trimmed off, in a hall with some noise it
        # was not: plays were missed, or every chapter a second early; the
        # chapters are at the jingle's first sound in each
        for show in self.halls:
            r = sc.plan(show, ["Opening", "A", "B", "C"], marker_from=7.0, marker_length=7)
            self.assertEqual(r["chapters"], [0.0, 8.0, 28.0, 48.0])


if __name__ == "__main__":
    unittest.main()


class TestRound4(unittest.TestCase):
    """The faults a fourth look found (DECISIONS §155)."""

    def apply(self, d, title, names, **kw):
        sc.apply(d, title, {"chapters": [i * 10.0 for i in range(len(names))],
                            "names": list(names)}, **kw)

    def loads(self, d):
        from oncemore.project import build_project
        return build_project(json.loads(json.dumps(d)), os.getcwd(), check_files=False)

    def test_long_title_id_pages_fit_the_schema(self):
        # "program" taken, a long title id and more than twelve names: page
        # 2 was 42 characters, and the project no longer loaded
        d = sample_project()
        t = "recital_2025_spring_afternoon_part_A"
        d["titles"].append(dict(d["titles"][1], id=t))
        self.apply(d, "t1", ["X", "Y"])
        self.apply(d, t, [f"N{i}" for i in range(14)])
        ids = [m["id"] for m in d["menus"]]
        self.assertTrue(all(len(i) <= 40 for i in ids), ids)
        self.loads(d)
        cand = sc.menu_id_for({"menus": [{"id": "program"}] + [
            {"id": f"program_{t}"[:38 - len(f'_{n}')] + f"_{n}"} for n in range(1, 12)]}, t)
        self.assertLessEqual(len(cand) + 2, 40, cand)

    def test_renamed_first_page_takes_its_pages(self):
        # the app renames one menu: program-2 kept its id, and stayed with
        # the old names beside a new teams-2
        d = sample_project()
        self.apply(d, "t1", [f"N{i}" for i in range(14)])
        d["menus"][1]["id"] = "teams"
        d["titles"][0]["end_action"] = d["disc"]["first_play"] = "menu:teams"
        self.apply(d, "t1", [f"M{i}" for i in range(14)])
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "teams", "teams-2"])
        self.assertNotIn("menu:program", json.dumps(d))
        self.loads(d)

    def test_a_button_added_to_the_menu_is_kept(self):
        # a BACK button added to the names: the menu was "the project's
        # own", and a second one, program_t1, was made that nothing linked to
        d = sample_project()
        self.apply(d, "t1", ["A", "B"])
        d["menus"][1]["buttons"].append({"id": "back", "label": "BACK", "x": 440, "y": 410,
                                         "action": "menu:main",
                                         "nav": {"up": "act2", "left": "playall"}})
        d["menus"][1]["texts"].append({"text": "2025", "x": 500, "y": 40, "size": 20})
        d["menus"][1]["background"] = "stage.png"
        self.apply(d, "t1", ["A", "B2"])
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "program"])
        m = d["menus"][1]
        self.assertIn("02  B2", [b["label"] for b in m["buttons"]])
        back = next(b for b in m["buttons"] if b["id"] == "back")
        self.assertEqual(back["nav"], {"up": "act2", "left": "playall"})
        self.assertIn("2025", [t["text"] for t in m["texts"]])
        self.assertEqual(len([t for t in m["texts"] if t["size"] == 36]), 1)
        self.assertEqual(m["background"], "stage.png")
        # one name less: its remote key goes nowhere
        self.apply(d, "t1", ["A"])
        back = next(b for b in d["menus"][1]["buttons"] if b["id"] == "back")
        self.assertEqual(back["nav"], {"left": "playall"})

    def test_a_missing_font_is_that_error(self):
        # every name was blamed for a font file that was not there
        d = sample_project()
        d["disc"]["font"] = "/nonexistent/font.ttf"
        with self.assertRaisesRegex(OncemoreError, "^font not found"):
            self.apply(d, "t1", ["Kids", "Jazz"])

    def test_date_cell_without_its_reference(self):
        # Excel leaves r out of a cell at times: the message began ": ..."
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "d.xlsx")
        excel_like(p, [["チーム名"], ["桜組"], ["キッズ"]])
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        sheet = next(n for n in parts if n.startswith("xl/worksheets/"))
        parts[sheet] = re.sub(rb'<c r="A3"[^>]*>.*?</c>', b'<c s="1"><v>46082</v></c>',
                              parts[sheet])
        parts["xl/styles.xml"] = (
            f'<styleSheet xmlns="{NS}"><cellXfs count="2">'
            '<xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>').encode()
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        with self.assertRaisesRegex(OncemoreError, "^A3: a date or a time"):
            namelist.read(p)

    def test_the_app_takes_a_workbook_with_macros(self):
        from oncemore.gui import server
        with open(server.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn('".xlsm"', src[src.index("def api_post_names"):][:2000])
        with open(os.path.join(os.path.dirname(server.__file__), "static", "app.js"),
                  encoding="utf-8") as f:
            js = f.read()
        self.assertIn('accept=".xlsx,.xlsm,.csv,.txt"', js)


class TestRound4Lists(unittest.TestCase):
    def test_a_team_named_like_a_heading(self):
        # no heading row: "チーム（赤）" was taken for one, and the names
        # above it were gone
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = write(os.path.join(tmp, "l.csv"), "オープニング\nチーム（赤）\nチーム（白）\n".encode())
        self.assertEqual(namelist.read(p), ["オープニング", "チーム（赤）", "チーム（白）"])
        # (a heading with a note, at the top, is still one)
        p = write(os.path.join(tmp, "h.csv"), "チーム名（出演順）\nキッズ\n".encode())
        self.assertEqual(namelist.read(p), ["キッズ"])

    def test_the_sheet_excel_opens_on(self):
        # notes first, the list second (where the workbook opens): the
        # notes were read as names
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "two.xlsx")
        excel_like(p, [["チーム名"], ["桜組"], ["キッズ"]])
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        sheet = next(n for n in parts if n.startswith("xl/worksheets/"))
        notes = re.sub(rb"<sheetData>.*</sheetData>",
                       '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>締切: 11/30'
                       '</t></is></c></row></sheetData>'.encode(), parts[sheet], flags=re.S)
        parts["xl/worksheets/notes.xml"] = notes
        wb = parts["xl/workbook.xml"].decode()
        rid = re.search(r'<sheet [^>]*r:id="([^"]+)"', wb).group(1)
        wb = re.sub(r"(<sheets>)", r'\1<sheet name="説明" sheetId="9" r:id="rNotes"/>', wb)
        wb = wb.replace("<sheets>", '<bookViews><workbookView activeTab="1"/></bookViews><sheets>')
        parts["xl/workbook.xml"] = wb.encode()
        rels = parts["xl/_rels/workbook.xml.rels"].decode()
        parts["xl/_rels/workbook.xml.rels"] = rels.replace(
            "</Relationships>", '<Relationship Id="rNotes" Type="http://schemas.openxmlformats.'
            'org/officeDocument/2006/relationships/worksheet" Target="worksheets/notes.xml"/>'
            "</Relationships>").encode()
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        self.assertTrue(rid)
        self.assertEqual(namelist.read(p), ["桜組", "キッズ"])
        self.assertNotEqual(namelist.sheet_name(p), "説明")
        # (opened on the notes: the notes, as the person left it)
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        parts["xl/workbook.xml"] = parts["xl/workbook.xml"].replace(b'activeTab="1"', b'activeTab="0"')
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        self.assertEqual(namelist.sheet_name(p), "説明")

    def test_an_invisible_character_taken_out(self):
        # a zero-width space from a web page was refused as a character the
        # font lacks, in a message where it could not be seen
        self.assertEqual(sc.clean(["ヒップ\u200bホップ", "\ufeffキッズ"]), ["ヒップホップ", "キッズ"])
        sc.check_names(sample_project(), ["ヒップ\u200bホップ"])

    def test_the_names_refused_before_the_recording_is_read(self):
        # the preview passed a name the write refused
        with self.assertRaisesRegex(OncemoreError, r"name 1 \(キッズ🎉\) has a character"):
            sc.check_names(sample_project(), ["キッズ🎉", "ジャズ"])


class TestRound4Discs(unittest.TestCase):
    def test_a_page_past_the_seventh_starts_on_its_first_button(self):
        # pages 8 and 9 of 99 names have no register: page 8 opened on
        # button 5 after PREV (button 5 of page 9), and Enter played name 89
        from oncemore import author
        from oncemore.project import build_project
        d = sample_project()
        sc.apply(d, "t1", {"chapters": [i * 2.0 for i in range(99)],
                           "names": [f"N{i}" for i in range(99)]})
        p = build_project(d, os.getcwd(), check_files=False)
        late = [m for m in p.menus if m.number > 7]
        self.assertTrue(late)
        for m in late:
            self.assertIsNone(author.button_reg(m))
            self.assertIn("button = 1024;", author._button_pre(p, m))

    def test_bluray_keys_as_on_the_dvd(self):
        # scaled to HD, x grew more than y: down from CHAPTERS skipped the
        # button right under it for one further down and aside
        from oncemore import bdmenu
        from oncemore.menu import MenuBuilder, find_font
        from oncemore.project import build_project
        d = sample_project()
        sc.apply(d, "t1", {"chapters": [0.0, 5.0], "names": ["A", "B"]})
        sc.apply(d, "t2", {"chapters": [0.0, 5.0], "names": ["C", "D"]})
        d["menus"][0]["buttons"] += [
            {"id": "pa", "label": "PROGRAM A", "x": 120, "y": 400, "action": "menu:program"},
            {"id": "pb", "label": "PROGRAM B", "x": 400, "y": 400,
             "action": "menu:program_t2"}]
        p = build_project(d, os.getcwd(), check_files=False)
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work, True)
        font = find_font(None)
        sd = {g.id: g.nav for g in MenuBuilder(p, work, font=font).layout(p.menus[0])}
        hd = bdmenu.hd_project(p, lambda path: (720, 480))
        bd = {g.id: g.nav for g in MenuBuilder(hd, work, font=font).layout(hd.menus[0])}
        self.assertEqual(sd["ch"]["down"], "b")
        self.assertEqual(bd, sd)


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestRound4Cli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-r4-")
        rc, _, err = run_cli("init", "show", cwd=cls.tmp)
        assert rc == 0, err
        cls.dir = os.path.join(cls.tmp, "show")
        ff = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
              "testsrc2=s=320x180:r=30000/1001:d=40"]
        subprocess.run(ff + ["-f", "lavfi", "-i",
                             "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,10)+gt(t,16)*lt(t,26)+gt(t,32))'"
                             ":s=48000:d=40", "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                             os.path.join(cls.dir, "media", "recital.mp4")], check=True)
        subprocess.run(ff + ["-c:v", "mpeg4", os.path.join(cls.dir, "media", "mute.mp4")],
                       check=True)
        cls.names = write(os.path.join(cls.tmp, "teams.csv"), "キッズ\nジャズ\nヒップホップ\n".encode())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_a_recording_without_sound(self):
        # ffmpeg's "Stream map '0:a:0' matches no streams" was the message
        with self.assertRaisesRegex(OncemoreError, "^mute.mp4 has no sound"):
            sc.plan(os.path.join(self.dir, "media", "mute.mp4"), ["A", "B"])
        with self.assertRaisesRegex(OncemoreError, "^mute.mp4 has no sound"):
            sc.plan(os.path.join(self.dir, "media", "mute.mp4"), ["A", "B"], marker_from=2)

    def test_a_menu_the_write_left_unreachable_is_said(self):
        # the disc already starts on a menu that does not link to the new
        # list: validate warned, the write said nothing
        project = os.path.join(self.dir, "project.oncemore.json")
        with open(project, encoding="utf-8") as f:
            d = json.load(f)
        d["titles"].append({"id": "rec", "name": "Recital", "source": "media/recital.mp4"})
        # (no PLAY ALL: it would play the new title, and its end action
        # lead to the new menu)
        d["menus"][0]["buttons"] = [b for b in d["menus"][0]["buttons"]
                                    if b["action"] != "playall"]
        with open(project, "w", encoding="utf-8") as f:
            json.dump(d, f)
        rc, out, err = run_cli("chapters", self.dir, "--title", "rec", "--names", self.names,
                               "--write")
        self.assertEqual(rc, 0, err)
        self.assertRegex(out + err, r"warning: .*menu 'program' cannot be reached")
