"""`oncemore chapters`: chapters where a recording falls silent, named from
an Excel or CSV list, with a menu of the names (DECISIONS §144)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from oncemore import namelist, silencechapters as sc, tools
from oncemore.errors import OncemoreError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import have, json_lines, run_cli

FFMPEG = have("ffmpeg", "ffprobe") and tools.has_drawtext()
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def excel_like(path, rows):
    """An .xlsx as Excel saves one: the strings in sharedStrings.xml, the
    sheet named by the workbook's relationships, numbers as <v>."""
    strings, xml_rows = [], []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row):
            ref = f"{chr(65 + c)}{r}"
            if isinstance(value, (int, float)):
                cells.append(f'<c r="{ref}"><v>{float(value)}</v></c>')
            elif value:
                strings.append(value)
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
        xml_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{NS}" xmlns:r="{rel}"><sheets>'
                   '<sheet name="Sheet1" sheetId="1" r:id="rId7"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{pkg}">'
                   '<Relationship Id="rId7" Type="x" Target="/xl/worksheets/sheet3.xml"/>'
                   '</Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{NS}">' + "".join(
            f"<si><r><t>{esc(s[:2])}</t></r><r><t>{esc(s[2:])}</t></r></si>" for s in strings) + "</sst>")
        z.writestr("xl/worksheets/sheet3.xml",
                   f'<worksheet xmlns="{NS}"><sheetData>{"".join(xml_rows)}</sheetData></worksheet>')


class TestNameList(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-names-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_japanese_excel_readings(self):
        # Excel keeps the reading of Japanese typed through an input method
        # (<rPh>, its own <t>) with the string: not part of the name (§151);
        # a cell may leave out its reference (some writers do)
        path = self.path("yomi.xlsx")
        excel_like(path, [["チーム名"], ["桜組"], ["ダンス部"]])
        with zipfile.ZipFile(path) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        parts["xl/sharedStrings.xml"] = (
            f'<sst xmlns="{NS}"><si><t>チーム名</t><rPh sb="0" eb="3"><t>チームメイ</t></rPh>'
            '<phoneticPr fontId="1"/></si><si><t>桜組</t><rPh sb="0" eb="1"><t>サクラ</t></rPh>'
            '<rPh sb="1" eb="2"><t>グミ</t></rPh></si><si><r><t>ダンス</t></r><r><t>部</t></r>'
            '<rPh sb="0" eb="3"><t>ダンスブ</t></rPh></si></sst>').encode()
        sheet = "xl/worksheets/sheet3.xml"
        parts[sheet] = parts[sheet].replace(
            b"</sheetData>", '<row r="4"><c t="inlineStr"><is><t>ヒップホップ</t>'
            '<rPh sb="0" eb="1"><t>ヒ</t></rPh></is></c></row></sheetData>'.encode())
        with zipfile.ZipFile(path, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        self.assertEqual(namelist.read(path), ["桜組", "ダンス部", "ヒップホップ"])

    def test_other_headings(self):
        path = self.path("own.xlsx")
        excel_like(path, [["No.", "団体名"], [1, "桜組"], [2, "ダンス部"]])
        self.assertEqual(namelist.read(path), ["桜組", "ダンス部"])

    def path(self, name):
        return os.path.join(self.tmp, name)

    def test_template(self):
        t = namelist.write_template(self.path("teams.xlsx"))
        with zipfile.ZipFile(t) as z:
            wb = z.read("xl/workbook.xml").decode()
            self.assertLess(wb.index("チーム名"), wb.index("使い方"))    # the list sheet first
        rows = namelist._xlsx_rows(t)
        self.assertEqual(rows[0], ["No.", "チーム名"])
        self.assertEqual(rows[1][0], "1")
        with self.assertRaisesRegex(OncemoreError, "no names"):      # (nothing filled in)
            namelist.read(t)

    def test_committed_template(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        committed = os.path.join(root, "examples", "recital", "teams-template.xlsx")
        a, b = namelist.write_template(self.path("a.xlsx")), namelist.write_template(self.path("b.xlsx"))
        with open(a, "rb") as f1, open(b, "rb") as f2, open(committed, "rb") as f3:
            data = f1.read()
            self.assertEqual(data, f2.read())                 # (the same bytes every time)
            self.assertEqual(data, f3.read(), "run: python -c \"from oncemore import namelist; "
                             "namelist.write_template('examples/recital/teams-template.xlsx')\"")
        link = "https://github.com/kajisho5/oncemore/raw/main/examples/recital/teams-template.xlsx"
        for readme in ("README.md", "README.ja.md", os.path.join("examples", "recital", "README.md")):
            with open(os.path.join(root, readme), encoding="utf-8") as f:
                self.assertIn(link, f.read(), readme)

    def test_excel_with_a_heading(self):
        p = self.path("a.xlsx")
        excel_like(p, [["演目一覧"], [], ["No.", "チーム名", "メモ"],
                       [1, "キッズ", "x"], [2, ""], [3, "ジャズ <上級> & B"]])
        self.assertEqual(namelist.read(p), ["キッズ", "ジャズ <上級> & B"])

    def test_csv(self):
        p = self.path("a.csv")
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write("No.,チーム名\n1,キッズ\n2,ジャズ\n")
        self.assertEqual(namelist.read(p), ["キッズ", "ジャズ"])
        with open(p, "wb") as f:                          # Excel's CSV on a Japanese Windows
            f.write("ヒップホップ\nバレエ\n".encode("cp932"))
        self.assertEqual(namelist.read(p), ["ヒップホップ", "バレエ"])

    def test_refused(self):
        with self.assertRaisesRegex(OncemoreError, "not found"):
            namelist.read(self.path("none.xlsx"))
        p = self.path("a.numbers")
        open(p, "w").close()
        with self.assertRaisesRegex(OncemoreError, ".xlsx or .csv"):
            namelist.read(p)
        p = self.path("bad.xlsx")
        with open(p, "w") as f:
            f.write("not a zip")
        with self.assertRaisesRegex(OncemoreError, "not an Excel workbook"):
            namelist.read(p)


class TestActs(unittest.TestCase):
    def test_starts(self):
        # acts at 0, after each silence (1 s before the sound is back)
        self.assertEqual(sc.act_starts([(10, 16), (26, 32)], 40), [0.0, 15.0, 31.0])
        # a silence at the start or running to the end starts no act
        self.assertEqual(sc.act_starts([(0, 6), (20, 27), (35, 40)], 40), [0.0, 26.0])
        # a short silence: at most half of it is taken
        self.assertEqual(sc.act_starts([(10, 11)], 40, preroll=3), [0.0, 10.5])

    def test_menu_fits_on_every_disc(self):
        from oncemore import menu as menu_mod
        names = [f"チーム{i}「とても長いチームの名前ダンスダンス」" for i in range(25)]
        for standard in ("NTSC", "PAL"):
            for aspect in ("16:9", "4:3"):
                d = sample_project()
                d["disc"].update(standard=standard, aspect=aspect)
                sc.apply(d, d["titles"][0]["id"],
                         {"chapters": [i * 2.0 for i in range(25)], "names": names})
                p = build_project(d, "/v/project.oncemore.json", check_files=False)
                pages = [m for m in p.menus if m.id.startswith("program")]
                self.assertEqual(len(pages), 3)
                mb = menu_mod.MenuBuilder(p, tempfile.mkdtemp())
                for m in pages:
                    overlaps = []
                    mb.layout(m, overlaps)             # (raises on empty labels)
                    self.assertEqual(overlaps, [], (standard, aspect, m.id))
                labels = [b.label for m in pages for b in m.buttons if b.id.startswith("act")]
                self.assertEqual(len(labels), 25)
                self.assertTrue(all(lab.endswith("...") for lab in labels), labels[:2])
                t = p.titles[0]
                self.assertEqual(len(t.chapters), 25)
                self.assertEqual(t.chapter_names[24], names[24])

    def test_up_to_99_names(self):
        # a menu a page (a menu holds at most 36 buttons): 34 names and more
        # failed in 1.5.0, as every page was in one menu (DECISIONS §149)
        from oncemore import menu as menu_mod
        for n in (34, 40, 99):
            for standard, aspect in (("NTSC", "16:9"), ("PAL", "4:3")):
                d = sample_project()
                d["disc"].update(standard=standard, aspect=aspect)
                names = [f"チーム{i + 1}" for i in range(n)]
                sc.apply(d, d["titles"][0]["id"],
                         {"chapters": [i * 10.0 for i in range(n)], "names": names})
                p = build_project(d, "/v/project.oncemore.json", check_files=False)
                pages = [m for m in p.menus if sc.is_page(m.id, "program")]
                self.assertEqual(len(pages), -(-n // 12))
                ids = [m.id for m in pages]
                self.assertEqual(ids[:2], ["program", "program-2"])
                acts = [b.action for m in pages for b in m.buttons if b.id.startswith("act")]
                self.assertEqual(acts, [f"chapter:{p.titles[0].id}:{i + 1}" for i in range(n)])
                for k, m in enumerate(pages):
                    self.assertLessEqual(len(m.buttons), 15)
                    nav = {b.id: b.action for b in m.buttons}
                    self.assertEqual(nav["next"], f"menu:{ids[(k + 1) % len(ids)]}")
                    self.assertEqual(nav["prev"], f"menu:{ids[k - 1]}")
                    overlaps = []
                    menu_mod.MenuBuilder(p, tempfile.mkdtemp()).layout(m, overlaps)
                    self.assertEqual(overlaps, [], (n, standard, m.id))
                self.assertEqual(len(p.titles[0].chapters), n)
                # on a Blu-ray: each page a menu title, PREV / NEXT jumping
                # between them, the last name playing from its own mark
                from oncemore import bluray
                from .test_bluray import commands
                nav = bluray.Nav(p)
                last = next(b for m in pages for b in m.buttons if b.id == f"act{n}")
                obj = nav.chapter_objects[(p.titles[0].id, n)]
                self.assertEqual(commands(nav.button(last)), [f"jump_object {obj}"])
                objects = nav.objects({m.id: (False, 0) for m in p.menus})
                self.assertIn(f"play_pl_mark 1 {n - 1}", commands(objects[obj]))
                nxt = next(b for b in pages[-1].buttons if b.id == "next")
                self.assertEqual(commands(nav.button(nxt)),
                                 [f"jump_title {nav.numbers['menu:program']}"])
        # a shorter list again: the pages of the longer one go
        sc.apply(d, d["titles"][0]["id"], {"chapters": [0.0, 10.0], "names": ["A", "B"]})
        self.assertEqual([m["id"] for m in d["menus"] if sc.is_page(m["id"], "program")],
                         ["program"])
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "program"])

    def test_more_than_99_names(self):
        names = [str(i) for i in range(100)]
        with self.assertRaisesRegex(OncemoreError, "at most 99 chapters"):
            sc.plan("/nonexistent.mp4", names)
        with self.assertRaisesRegex(OncemoreError, "at most 99 chapters"):
            sc.apply(sample_project(), "t1", {"chapters": list(range(100)), "names": names})


@unittest.skipUnless(FFMPEG, "needs ffmpeg (drawtext) and ffprobe")
class TestOnARecording(unittest.TestCase):
    """Three acts of 10 s with 6 s of silence between them."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-silence-")
        rc, _, err = run_cli("init", "show", cwd=cls.tmp)
        assert rc == 0, err
        cls.dir = os.path.join(cls.tmp, "show")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=30000/1001:d=40", "-f", "lavfi", "-i",
                        "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,10)+gt(t,16)*lt(t,26)+gt(t,32))'"
                        ":s=48000:d=40", "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                        os.path.join(cls.dir, "media", "recital.mp4")], check=True)
        cls.project = os.path.join(cls.dir, "project.oncemore.json")
        with open(cls.project, encoding="utf-8") as f:
            d = json.load(f)
        d["titles"] = [{"id": "show", "name": "Recital", "source": "media/recital.mp4"}]
        d["menus"] = []
        d["disc"].pop("first_play", None)
        with open(cls.project, "w", encoding="utf-8") as f:
            json.dump(d, f)
        cls.names = os.path.join(cls.tmp, "teams.xlsx")
        excel_like(cls.names, [["No.", "チーム名"], [1, "キッズ"], [2, "ジャズ上級"],
                               [3, "ヒップホップ"]])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def load(self):
        with open(self.project, encoding="utf-8") as f:
            return json.load(f)

    def test_silences(self):
        found, duration = sc.silences(os.path.join(self.dir, "media", "recital.mp4"))
        self.assertAlmostEqual(duration, 40, delta=0.2)
        self.assertEqual(len(found), 2)
        for (s, e), (s0, e0) in zip(found, [(10, 16), (26, 32)]):
            self.assertAlmostEqual(s, s0, delta=0.2)
            self.assertAlmostEqual(e, e0, delta=0.2)

    def test_shown_then_written(self):
        before = self.load()
        rc, out, err = run_cli("--json", "chapters", self.dir, "--names", self.names)
        self.assertEqual(rc, 0, err + out)
        result = [e for e in json_lines(out) if e.get("event") == "result"][0]
        self.assertEqual(result["names"], ["キッズ", "ジャズ上級", "ヒップホップ"])
        for t, t0 in zip(result["chapters"], [0, 15, 31]):
            self.assertAlmostEqual(t, t0, delta=0.3)
        self.assertFalse(result["written"])
        self.assertEqual(self.load(), before)               # (only shown)

        rc, out, err = run_cli("chapters", self.dir, "--names", self.names, "--write")
        self.assertEqual(rc, 0, err + out)
        d = self.load()
        self.assertEqual([c["name"] for c in d["titles"][0]["chapters"]],
                         ["キッズ", "ジャズ上級", "ヒップホップ"])
        self.assertEqual(d["menus"][0]["id"], "program")
        self.assertEqual(d["disc"]["first_play"], "menu:program")
        self.assertEqual(d["titles"][0]["end_action"], "menu:program")
        self.assertTrue(os.listdir(os.path.join(self.dir, ".oncemore-backup")))
        rc, out, err = run_cli("validate", self.dir)
        self.assertEqual(rc, 0, err + out)

    def test_menu_options(self):
        # (a copy: the class's project stays as the other tests expect it)
        d = os.path.join(tempfile.mkdtemp(prefix="oncemore-look-"), "show")
        self.addCleanup(shutil.rmtree, os.path.dirname(d), True)
        shutil.copytree(self.dir, d)
        rc, out, err = run_cli("chapters", d, "--names", self.names, "--menu-option",
                               "nope", "--write")
        self.assertEqual(rc, 1, err + out)
        self.assertIn("KEY=VALUE", err + out)
        rc, out, err = run_cli("chapters", d, "--names", self.names, "--menu-option",
                               "text_color=red", "--write")
        self.assertNotEqual(rc, 0)
        self.assertIn("not a colour", err + out)
        rc, out, err = run_cli("chapters", d, "--names", self.names, "--menu-option",
                               "playall_label=ALL", "--menu-option", "label_format={n}: {name}",
                               "--menu-option", "highlight_color=#00ff00", "--write")
        self.assertEqual(rc, 0, err + out)
        with open(os.path.join(d, "project.oncemore.json"), encoding="utf-8") as f:
            m = json.load(f)["menus"][0]
        by = {b["id"]: b["label"] for b in m["buttons"]}
        self.assertEqual((by["act1"], by["playall"], m["highlight_color"]),
                         ("1: キッズ", "ALL", "#00FF00"))

    def test_names_that_do_not_fit(self):
        two = os.path.join(self.tmp, "two.csv")
        with open(two, "w", encoding="utf-8") as f:
            f.write("チーム名\nA\nB\n")
        rc, out, err = run_cli("chapters", self.dir, "--names", two)
        self.assertNotEqual(rc, 0)
        self.assertIn("2 name(s) but 3 part(s)", err)
        self.assertIn("0:00:10-0:00:16", err)           # the silences found are listed
        self.assertIn("--silence", err)

    def test_mcp(self):
        from oncemore import mcp
        server = mcp.Server([self.tmp])

        def call(**args):
            r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "chapters_from_names", "arguments": args,
                "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                          "io.modelcontextprotocol/clientCapabilities": {}}}})
            return r["result"]
        r = call(folder=self.dir, names=["キッズ", "ジャズ上級", "ヒップホップ"])
        self.assertFalse(r["isError"], r)
        self.assertEqual(len(r["structuredContent"]["chapters"]), 3)
        self.assertFalse(r["structuredContent"]["written"])
        r = call(folder=self.dir, names=["A", "B"])
        self.assertTrue(r["isError"])
        self.assertIn("2 name(s) but 3 part(s)", json.dumps(r, ensure_ascii=False))
        self.assertTrue(call(folder=self.dir)["isError"])            # (no names)

    def test_template_command(self):
        t = os.path.join(self.tmp, "template.xlsx")
        rc, out, err = run_cli("chapters", "--template", t)
        self.assertEqual(rc, 0, err + out)
        self.assertTrue(zipfile.is_zipfile(t))


@unittest.skipUnless(FFMPEG, "needs ffmpeg (drawtext) and ffprobe")
class TestMarker(unittest.TestCase):
    """A jingle (the music of an attack video) before each of three acts,
    played at three loudnesses over a hiss, between pieces of other music."""

    JINGLE = ("aevalsrc='0.4*sin(2*PI*(300+200*sin(2*PI*0.5*t))*t)*(0.6+0.4*sin(2*PI*2*t))"
              "+0.2*sin(2*PI*1200*t)*gt(mod(t\\,1)\\,0.5)':s=48000:d=6")
    MUSIC = "aevalsrc='0.3*sin(2*PI*440*t)+0.2*sin(2*PI*660*t)':s=48000:d=14"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-marker-")
        cls.jingle = os.path.join(cls.tmp, "jingle.wav")
        cls.show = os.path.join(cls.tmp, "show.wav")
        ff = ["ffmpeg", "-v", "error", "-y"]
        subprocess.run(ff + ["-f", "lavfi", "-i", cls.JINGLE, cls.jingle], check=True)
        # 8 s of hiss, then jingle + music three times: plays at 8, 28, 48
        # (each piece its own input: asplit feeding concat stops early)
        subprocess.run(ff + ["-f", "lavfi", "-i", "anoisesrc=a=0.05:c=pink:d=8:r=48000"]
                       + ["-i", cls.jingle, "-f", "lavfi", "-i", cls.MUSIC] * 3
                       + ["-filter_complex",
                          "[1]volume=0.4[a];[3]volume=1.5[b];[5]volume=0.8[c];"
                          "[0][a][2][b][4][c][6]concat=n=7:v=0:a=1[x];"
                          "anoisesrc=a=0.02:d=68:r=48000[n];"
                          "[x][n]amix=inputs=2:duration=first[o]",
                          "-map", "[o]", cls.show], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_plays(self):
        plays, length, duration = sc.marker_plays(self.show, self.jingle)
        self.assertEqual([t for t, _ in plays], [8.0, 28.0, 48.0])
        self.assertTrue(all(s > 0.8 for _, s in plays), plays)
        self.assertAlmostEqual(length, 6, delta=0.2)
        self.assertAlmostEqual(duration, 68, delta=0.3)

    def test_acts(self):
        names = ["Opening", "A", "B", "C"]
        r = sc.plan(self.show, names, marker=self.jingle)
        self.assertEqual(r["chapters"], [0.0, 8.0, 28.0, 48.0])
        r = sc.plan(self.show, names, marker=self.jingle, marker_at="end")
        self.assertEqual(r["chapters"], [0.0, 14.0, 34.0, 54.0])
        with self.assertRaisesRegex(OncemoreError, "3 name.s. but 4 part.s. at the plays"):
            sc.plan(self.show, names[1:], marker=self.jingle)

    def test_from_the_recording(self):
        # the jingle taken from the recording itself, where it first plays:
        # no other file; that play is found as well as the others
        names = ["Opening", "A", "B", "C"]
        r = sc.plan(self.show, names, marker_from=8.0, marker_length=6)
        self.assertEqual(r["chapters"], [0.0, 8.0, 28.0, 48.0])
        r = sc.plan(self.show, names, marker_from=28.0, marker_length=4)
        self.assertEqual(r["chapters"], [0.0, 8.0, 28.0, 48.0])
        with self.assertRaisesRegex(OncemoreError, "less than a second of sound at 0:08:20"):
            sc.plan(self.show, names, marker_from=500.0)
        with self.assertRaisesRegex(OncemoreError, "a second or more"):
            sc.plan(self.show, names, marker_from=8.0, marker_length=0.5)

    def test_from_the_recording_cli(self):
        rc, _, err = run_cli("init", "p", cwd=self.tmp)
        self.assertEqual(rc, 0, err)
        proj = os.path.join(self.tmp, "p")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=gray:s=320x180:r=25:d=68", "-i", self.show, "-c:v", "mpeg4",
                        "-c:a", "aac", "-shortest", os.path.join(proj, "media", "show.mp4")],
                       check=True)
        with open(os.path.join(proj, "project.oncemore.json"), encoding="utf-8") as f:
            d = json.load(f)
        d["titles"] = [{"id": "show", "source": "media/show.mp4"}]
        d["menus"] = []
        d["disc"].pop("first_play", None)
        with open(os.path.join(proj, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
        names = os.path.join(self.tmp, "n.csv")
        with open(names, "w", encoding="utf-8") as f:
            f.write("チーム名\nOpening\nA\nB\nC\n")
        rc, out, err = run_cli("--json", "chapters", proj, "--names", names,
                               "--marker-from", "0:08", "--marker-length", "6")
        self.assertEqual(rc, 0, err + out)
        result = [e for e in json_lines(out) if e.get("event") == "result"][0]
        for t, t0 in zip(result["chapters"], [0, 8, 28, 48]):
            self.assertAlmostEqual(t, t0, delta=0.2)

    def test_nothing_like_it(self):
        # the music alone does not match the jingle
        music = os.path.join(self.tmp, "music.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", self.MUSIC, music],
                       check=True)
        self.assertEqual(sc.marker_plays(music, self.jingle)[0], [])


try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


@unittest.skipUnless(FFMPEG, "needs ffmpeg (drawtext) and ffprobe")
class TestApp(unittest.TestCase):
    """The app: a list read from Excel, the template saved, and Timeline >
    Add chapters from a list of names on a recording of three acts."""

    def setUp(self):
        from .test_gui import GuiServer
        self.dir = tempfile.mkdtemp(prefix="oncemore-names-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=30000/1001:d=40", "-f", "lavfi", "-i",
                        "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,10)+gt(t,16)*lt(t,26)+gt(t,32))'"
                        ":s=48000:d=40", "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                        os.path.join(self.dir, "media", "recital.mp4")], check=True)
        data = self.project()
        data["titles"].append({"id": "show", "name": "Recital", "source": "media/recital.mp4"})
        self.s.call("/api/project", "PUT", {"project": data})

    def project(self):
        with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_api(self):
        xlsx = os.path.join(self.dir, "teams.xlsx")
        excel_like(xlsx, [["チーム名"], ["キッズ"], ["ジャズ"], ["ヒップホップ"]])
        with open(xlsx, "rb") as f:
            code, r = self.s.call("/api/names?name=teams.xlsx", "POST", raw=f.read())
        self.assertEqual((code, r["names"]), (200, ["キッズ", "ジャズ", "ヒップホップ"]))
        self.assertEqual(self.s.call("/api/names?name=x.pdf", "POST", raw=b"x")[0], 400)
        code, r = self.s.call("/api/chapters_plan", "POST",
                              {"project": self.project(), "title": "show", "names": r["names"]})
        self.assertEqual(code, 200, r)
        self.assertEqual([c["name"] for c in r["chapters"]], ["キッズ", "ジャズ", "ヒップホップ"])
        self.assertEqual(r["menu"]["id"], "program")
        self.assertEqual([m["id"] for m in r["menus"]], ["program"])
        self.assertEqual(len(r["found"]), 2)
        code, r = self.s.call("/api/chapters_plan", "POST",
                              {"title": "show", "names": ["A", "B"]})
        self.assertEqual(code, 422)
        self.assertIn("2 name(s) but 3 part(s)", r["error"])
        code, r = self.s.call("/api/export", "POST", {"kind": "names_template"})
        self.assertEqual(code, 200, r)
        self.assertTrue(r["path"].endswith(".xlsx"))
        self.assertTrue(zipfile.is_zipfile(os.path.join(self.dir, r["path"])))

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_dialog(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.fill("#nl-names", "キッズ\nジャズ\nヒップホップ")
            page.click("#nl-find")
            page.wait_for_function("() => !document.querySelector('#nl-ok').disabled",
                                   timeout=120000)
            self.assertIn("チャプター 3 個", page.inner_text("#nl-preview"))
            self.assertIn("0:00:15  ジャズ", page.inner_text("#nl-preview"))
            page.click("#nl-ok")
            page.evaluate("window.oncemoreCommand('save')")
            for _ in range(100):
                d = self.project()
                if any(m["id"] == "program" for m in d["menus"]):
                    break
                page.wait_for_timeout(100)
            show = next(t for t in d["titles"] if t["id"] == "show")
            self.assertEqual([c["name"] for c in show["chapters"]], ["キッズ", "ジャズ", "ヒップホップ"])
            # (after the menus the project had: its first menu stays the root menu)
            self.assertEqual([m["id"] for m in d["menus"]][-1], "program")
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_dialog_says_it_plainly(self):
        # (DECISIONS §151) the count not matching in the dialog's words; the
        # jingle's start asked for; names kept as typed when the dialog closes;
        # a result that comes after its dialog closed is dropped
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.fill("#nl-names", "キッズ\nジャズ")
            page.click("#nl-find")
            page.locator("#nl-preview", has_text="名前は 2 個ですが、録画は 3 個に分かれました").wait_for(
                timeout=120000)
            self.assertIn("無音の長さを長く", page.inner_text("#nl-preview"))
            self.assertIn("名前は 2 個ですが、録画は 3 個", page.inner_text("#nl-status"))
            page.click("#nl-conditions")
            self.assertEqual(page.evaluate("document.activeElement.id"), "nl-seconds")
            page.click("#nl-edit")
            self.assertEqual(page.evaluate("document.activeElement.id"), "nl-names")
            self.assertTrue(page.is_disabled("#nl-ok"))
            page.select_option("#nl-by", "here")
            page.fill("#nl-from", "")
            page.click("#nl-find")
            self.assertIn("曲の始まりの時刻を入れてください", page.inner_text("#nl-preview"))
            # closed and opened again: the names as they were typed
            page.select_option("#nl-by", "silence")
            page.fill("#nl-names", "キッズ\nジャズ\nヒップホップ")
            page.keyboard.press("Escape")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            self.assertEqual(page.input_value("#nl-names"), "キッズ\nジャズ\nヒップホップ")
            # 検出, then closed before it ends: nothing lands in the next dialog
            page.click("#nl-find")
            page.keyboard.press("Escape")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_timeout(4000)
            self.assertTrue(page.is_disabled("#nl-ok"))
            self.assertEqual(page.inner_text("#nl-preview").strip(), "")
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_chapter_added_or_deleted_by_hand(self):
        # the buttons keep playing their acts (DECISIONS §151): a chapter
        # added between two acts, or one deleted, renumbers the chapters
        from .test_gui import TestGuiBrowser
        data = self.project()
        sc.apply(data, "show", {"chapters": [0.0, 8.0, 16.0, 24.0, 32.0],
                                "names": ["A", "B", "C", "D", "E"]})
        data["playlists"] = [{"id": "pl", "items": ["show:4-5"]}]
        self.s.call("/api/project", "PUT", {"project": data})

        def acts():
            d = self.project()
            prog = next(m for m in d["menus"] if m["id"] == "program")
            return ([b["action"].split(":")[2] for b in prog["buttons"] if b["id"].startswith("act")],
                    d["playlists"][0]["items"])

        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.wait_for_selector("#scrub")
            page.fill("#tc-input", "00:00:20.000")         # (between C and D)
            page.press("#tc-input", "Enter")
            page.click("#add-ch")
            TestGuiBrowser.wait_saved(self, page)
            self.assertEqual(acts(), (["1", "2", "3", "5", "6"], ["show:5-6"]))
            page.click("[data-del='3']")                    # the one added
            TestGuiBrowser.wait_saved(self, page)
            self.assertEqual(acts(), (["1", "2", "3", "4", "5"], ["show:4-5"]))
            page.click("[data-del='2']")                    # C: its button plays B's chapter
            TestGuiBrowser.wait_saved(self, page)
            self.assertEqual(acts(), (["1", "2", "2", "3", "4"], ["show:3-4"]))
            self.assertEqual(errors, [])
            browser.close()


    def test_chapter_rename_api(self):
        # (DECISIONS §167) the labels a renamed chapter's buttons take
        data = self.project()
        sc.apply(data, "show", {"chapters": [0.0, 8.0], "names": ["A", "B"]})
        code, r = self.s.call("/api/chapter_rename", "POST", {
            "project": data, "title": "show", "chapter": 2, "old": "B", "name": "Ballet"})
        self.assertEqual((code, r), (200, {"labels": [
            {"menu": "program", "button": "act2", "label": "02  Ballet"}]}))
        code, r = self.s.call("/api/chapter_rename", "POST", {
            "project": data, "title": "show", "chapter": 2, "old": "B", "name": "Ballet \U0001F483"})
        self.assertEqual(code, 422, r)

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_chapter_renamed_by_hand(self):
        # (DECISIONS §167) the chapter's name typed in the chapter list
        # reaches its name button; Undo takes both back
        from .test_gui import TestGuiBrowser
        data = self.project()
        sc.apply(data, "show", {"chapters": [0.0, 8.0, 16.0], "names": ["A", "B", "C"]})
        self.s.call("/api/project", "PUT", {"project": data})

        def state():
            d = self.project()
            prog = next(m for m in d["menus"] if m["id"] == "program")
            show = next(t for t in d["titles"] if t["id"] == "show")
            return ([c["name"] for c in show["chapters"]],
                    [b["label"] for b in prog["buttons"] if b["id"].startswith("act")])

        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.fill("[data-ch-name='1']", "バレエ")
            page.press("[data-ch-name='1']", "Tab")
            TestGuiBrowser.wait_saved(self, page)
            for _ in range(50):
                if state()[0][1] == "バレエ":
                    break
                page.wait_for_timeout(100)
            self.assertEqual(state(), (["A", "バレエ", "C"], ["01  A", "02  バレエ", "03  C"]))
            page.evaluate("window.oncemoreCommand('undo')")
            TestGuiBrowser.wait_saved(self, page)
            for _ in range(50):
                if state()[0][1] == "B":
                    break
                page.wait_for_timeout(100)
            self.assertEqual(state(), (["A", "B", "C"], ["01  A", "02  B", "03  C"]))
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_chapters_replaced_or_in_a_script(self):
        # (DECISIONS §153) a script's chapter and the layer break follow a
        # chapter added by hand; chapters added at intervals keep each
        # button on its act's start
        from .test_gui import TestGuiBrowser
        data = self.project()
        sc.apply(data, "show", {"chapters": [0.0, 8.0, 16.0, 24.0, 32.0],
                                "names": ["A", "B", "C", "D", "E"]})
        data["scripts"] = {"to_d": "play chapter:show:4;"}
        data["disc"]["layer_break"] = "show:4"
        self.s.call("/api/project", "PUT", {"project": data})

        def starts():
            d = self.project()
            times = [sum(float(x) * 60 ** k for k, x in enumerate(reversed(
                (c["time"] if isinstance(c, dict) else c).split(":"))))
                for c in next(t for t in d["titles"] if t["id"] == "show")["chapters"]]
            prog = next(m for m in d["menus"] if m["id"] == "program")
            return ([round(times[int(b["action"].split(":")[2]) - 1], 3)
                     for b in prog["buttons"] if b["id"].startswith("act")], d)

        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.wait_for_selector("#scrub")
            page.fill("#tc-input", "00:00:20.000")
            page.press("#tc-input", "Enter")
            page.click("#add-ch")
            TestGuiBrowser.wait_saved(self, page)
            _, d = starts()
            self.assertEqual(d["scripts"]["to_d"], "play chapter:show:5;")
            self.assertEqual(d["disc"]["layer_break"], "show:5")
            page.evaluate("window.oncemoreCommand('chapters_interval')")
            page.fill("#ci-n", "5")
            page.select_option("#ci-unit", "1")
            page.uncheck("#ci-replace")
            page.click("#ci-ok")
            TestGuiBrowser.wait_saved(self, page)
            acts, d = starts()
            self.assertEqual(acts, [0.0, 8.0, 16.0, 24.0, 32.0])
            self.assertEqual(errors, [])
            browser.close()


    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_dialog_as_a_first_time_user(self):
        # (DECISIONS §153) two columns pasted from Excel; the server's
        # messages in the dialog's language; a list already written said
        # to be made again; the jingle's start where the playhead is
        from .test_gui import TestGuiBrowser
        data = self.project()
        sc.apply(data, "show", {"chapters": [0.0, 15.0, 31.0], "names": ["A", "B", "C"]})
        self.s.call("/api/project", "PUT", {"project": data})
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.wait_for_selector("#scrub")
            self.assertEqual(page.evaluate("pastedNames('No.\\tチーム名\\n1\\t桜組\\n2\\tキッズ')"),
                             ["桜組", "キッズ"])
            self.assertEqual(page.evaluate("pastedNames('1\\t桜組\\n2\\tキッズ\\n')"),
                             ["桜組", "キッズ"])
            # (one column copied with its heading: not a name; DECISIONS §155)
            self.assertEqual(page.evaluate("pastedNames('チーム名\\n桜組\\nキッズ')"),
                             ["桜組", "キッズ"])
            self.assertIn("ファイルに名前がありません", page.evaluate(
                "nlError({message: 'teams.xlsx: no names found', data: {}})"))
            self.assertIn("名前 2 (Team 🔥)", page.evaluate(
                "nlError({message: 'name 2 (Team 🔥) has a character no menu font draws', data: {}})"))
            page.fill("#tc-input", "00:00:16.000")
            page.press("#tc-input", "Enter")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-remake")
            self.assertIn("作り直す", page.inner_text("#nl-remake"))
            self.assertEqual(page.input_value("#nl-from"), "00:00:16.000")
            page.select_option("#nl-by", "here")
            page.evaluate("closeModal()")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            self.assertEqual(page.input_value("#nl-by"), "here")
            self.assertEqual(errors, [])
            browser.close()


    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_dialog_while_the_recording_is_read(self):
        # (DECISIONS §155) names changed while the sound was read: the old
        # names were put in; a selection dragged out of the dialog closed
        # it; Tab left it for the app behind, whose changes OK undid
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.wait_for_selector("#scrub")
            self.assertEqual(page.evaluate(
                "pastedNames('\"キッズ\\nクラス\"\\r\\nジャズ\\r\\n\"Team \"\"A\"\"\"\\r\\n')"),
                ["キッズ クラス", "ジャズ", 'Team "A"'])
            self.assertEqual(page.evaluate("pastedNames('1. キッズ\\n２．\u3000ジャズ\\n3) タップ')"),
                             ["1. キッズ", "２． ジャズ", "3) タップ"])
            self.assertEqual(page.evaluate("pastedNames('キッズ\\nヒップ\u200bホップ')"),
                             ["キッズ", "ヒップホップ"])
            self.assertIn("0 秒より長く", page.evaluate(
                "nlError({message: 'bad request: the silence lasts more than 0 seconds', data: {}})"))
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-names")
            self.assertTrue(page.evaluate("document.getElementById('modal').contains(document.activeElement)"))
            for _ in range(60):
                page.keyboard.press("Tab")
            self.assertTrue(page.evaluate("document.getElementById('modal').contains(document.activeElement)"))
            page.select_option("#nl-by", "silence")
            page.fill("#nl-names", "旧1\n旧2\n旧3")
            page.evaluate("""() => { const o = api; window.api = async (...a) => {
                if (a[0] === '/api/chapters_plan') await new Promise((r) => setTimeout(r, 1500));
                return o(...a); }; }""")
            page.click("#nl-find")
            page.fill("#nl-names", "新1\n新2\n新3")
            page.wait_for_timeout(4000)
            self.assertTrue(page.is_disabled("#nl-ok"))
            self.assertNotIn("旧1", page.inner_text("#nl-preview"))
            page.click("#nl-find")
            page.wait_for_selector("#nl-ok:not([disabled])", timeout=60000)
            self.assertIn("新1", page.inner_text("#nl-preview"))
            box = page.locator("#nl-names").bounding_box()
            page.mouse.move(box["x"] + 10, box["y"] + 10)
            page.mouse.down()
            page.mouse.move(5, 5)
            page.mouse.up()
            self.assertFalse(page.is_hidden("#modal"))
            # the project changed behind the dialog: not undone by OK
            page.evaluate("commit((p) => { p.disc.label = 'CHANGED'; }, { render: false })")
            page.click("#nl-ok")
            self.assertIn("もう一度", page.inner_text("#nl-preview"))
            self.assertFalse(page.is_hidden("#modal"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
