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
