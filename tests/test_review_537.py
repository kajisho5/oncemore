"""What a review of 2.0.0 found (DECISIONS §537)."""

import http.client
import json
import os
import re
import tempfile
import threading
import unittest
import zipfile

from oncemore import namelist, slideshow as S
from oncemore.errors import OncemoreError
from oncemore.gui import server

from .test_slideshow import disc

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def workbook(path, before=""):
    """A workbook of one name, `before` in front of its sheet."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>'
                                      '<sheet name="N" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{PKG}"><Relationship '
                                                 'Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml",
                   f'{before}<worksheet xmlns="{MAIN}"><sheetData><row r="1"><c t="inlineStr"><is>'
                   '<t>Anna</t></is></c></row></sheetData></worksheet>')
    return path


class TestRates(unittest.TestCase):
    def graphs(self):
        for zoom in (False, True):
            show = S.Slideshow([S.Slide(f"{k}.png", 1.5) for k in range(5)],
                               transition_duration=0.5, pan_zoom=zoom)
            for part in (None, (0, 2), (1, 3), (3, 5)):
                yield show, part, S.graph(show, disc(), part)[1].split(";")

    def test_a_picture_keeps_its_rate_to_the_transition(self):
        for show, part, chains in self.graphs():
            with self.subTest(part=part, zoom=show.pan_zoom):
                self.assertTrue(any("xfade=" in c for c in chains))
                for c in chains:
                    if re.search(r"\[s\d+\]$", c):
                        self.assertNotIn("setpts", c)

    def test_a_piece_begins_at_0(self):
        for show, part, chains in self.graphs():
            with self.subTest(part=part, zoom=show.pan_zoom):
                self.assertEqual(chains[-1].endswith(",setpts=PTS-STARTPTS[v]"),
                                 bool(part and part[0]))


class TestWorkbook(unittest.TestCase):
    def test_a_doctype_is_no_workbook(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(namelist.read(workbook(os.path.join(d, "a.xlsx"))), ["Anna"])
            bad = workbook(os.path.join(d, "b.xlsx"), '<!DOCTYPE w [<!ENTITY a "Anna">]>')
            with self.assertRaises(OncemoreError) as e:
                namelist.read(bad)
            self.assertIn("cannot read it as an Excel workbook", str(e.exception))


class TestLargeRequest(unittest.TestCase):
    def test_answered_not_read(self):
        with tempfile.TemporaryDirectory() as d:
            httpd, app = server.make_server(d)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=20)
                c.putrequest("POST", "/api/validate")
                c.putheader("X-Oncemore-Token", app.token)
                c.putheader("Content-Length", str((64 << 20) + 1))
                c.endheaders()
                r = c.getresponse()
                self.assertEqual((r.status, json.loads(r.read())["code"]), (413, "too_large"))
                c.close()
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
