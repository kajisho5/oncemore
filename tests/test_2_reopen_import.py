"""A disc's titles brought into a project, and used as they are (2.0, DECISIONS §497; rust/src/reopen/titles.rs, ready.rs)."""

import json
import os
import subprocess
import unittest

from .reopen20 import PART, Discs


def sha(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class Imported(Discs):
    def imported(self, disc, *more):
        """(the folder of a project with the disc's titles, its data, what was said)"""
        to = os.path.join(self.folder(), "new")
        said = self.events("import-disc", disc, to, *more)[-1]
        return to, self.read(to), said

    def build(self, folder, *more):
        out = os.path.join(self.folder(), "NEW")
        said = self.events("build", folder, "-o", out, "--fast", "--no-cache", "--try", *more)
        self.assertEqual(said[-1]["tried"]["faults"], 0, said[-1]["tried"])
        return out, [e["item"] for e in said if e.get("event") == "step" and "Encoding" in e["message"]], said

    def navigation(self, disc):
        r = subprocess.run([self.engine, "tried", "bluray", disc], capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def check_of(self, folder, title, **changes):
        """What the title's page is told of it: the answer of copy_check."""
        server = self.serve(folder)
        d = self.read(folder)
        next(t for t in d["titles"] if t["id"] == title).update(changes)
        status, r = server.call("/api/copy_check", "POST", {"project": d, "title": title})
        self.assertEqual(status, 200, r)
        return r["check"]

    def test_the_titles_of_a_disc(self):
        r = self.events("import-disc", self.built("bluray"), "--list")[-1]
        t = r["titles"]
        self.assertEqual([(x["number"], x["tick"], x["as_is"], len(x["chapters"])) for x in t], [(1, True, True, 3), (2, True, True, 2), (3, False, True, 5)])
        self.assertEqual((t[2]["untick"]["code"], t[2]["untick"]["params"]), ("title_all", {"titles": "1, 2"}))
        self.assertEqual([(a["name"], a["channels"], a["lang"]) for a in t[0]["audio"]], [("AC-3", 2, "ja"), ("AC-3", 2, "en")])
        self.assertEqual(t[0]["subtitles"], [{"lang": "ja"}])
        self.assertEqual((t[0]["video"]["name"], t[0]["video"]["h"], t[0]["video"]["scan"]), ("H.264", 720, "p"))
        # (the black this program puts at a title's end is no part of the title)
        self.assertAlmostEqual(t[0]["duration"], 6, delta=0.1)

    def test_a_disc_made_of_a_disc_without_an_encode(self):
        disc = self.built("bluray")
        to, d, said = self.imported(disc)
        self.assertEqual([t["as_is"] for t in said["titles"]], [True, True])
        self.assertEqual((d["disc"]["format"], d["disc"]["bluray"]["video"], d["disc"]["label"], d["disc"]["first_play"]), ("bluray", "720", "HOLIDAY", "title:t1"))
        one = d["titles"][0]
        self.assertEqual((one["chapters"], one["transcode"], one["end_action"]), ([0, 2.002, 4.004], False, "title:t2"))
        self.assertEqual([(a["stream"], a["lang"]) for a in one["audio_tracks"]], [(0, "ja"), (1, "en")])
        out, encoded, _ = self.build(to)
        self.assertEqual(encoded, [])
        for k in (1, 2):          # (the film itself, to the byte)
            self.assertEqual(sha(os.path.join(out, "BDMV", "STREAM", f"0000{k}.m2ts")), sha(os.path.join(disc, "BDMV", "STREAM", f"0000{k}.m2ts")))
            self.assertEqual(sha(os.path.join(out, "BDMV", "CLIPINF", f"0000{k}.clpi")), sha(os.path.join(disc, "BDMV", "CLIPINF", f"0000{k}.clpi")))
        before, after = (self.navigation(x)["playlists"]["00001"] for x in (disc, out))
        self.assertEqual(after["chapters"], before["chapters"])
        self.assertEqual(after["items"][0]["streams"], before["items"][0]["streams"])
        # what was built is whole, and can be read back once more
        self.assertTrue(self.events("disc-image", out, "--check")[-1]["complete"])
        self.assertEqual(len(self.events("import-disc", out, "--list")[-1]["titles"]), len(before and self.events("import-disc", disc, "--list")[-1]["titles"]) - 1)

    def test_tracks_left_out_and_languages(self):
        disc = self.built("bluray")
        to, d, _ = self.imported(disc)
        one = d["titles"][0]
        one["audio_tracks"] = [dict(one["audio_tracks"][1], lang="fr", default=True)]
        del one["subtitles"]
        self.write(to, d)
        out, encoded, _ = self.build(to)
        self.assertEqual(encoded, [])
        got = self.navigation(out)["playlists"]["00001"]["items"][0]["streams"]
        self.assertEqual([(x["kind"], x["pid"], x["lang"]) for x in got if x["kind"] != "Video"], [("Audio", 0x1101, "fre")])

    def test_a_part_of_a_clip(self):
        """A title that plays chapters 2 to 2 of another one's clip: only that part is copied, and it plays the same frames."""
        disc = self.built("bluray", playlists=PART)
        titles = self.events("import-disc", disc, "--list")[-1]["titles"]
        n = next(t["number"] for t in titles if 1.5 < t["duration"] < 2.5)
        to, d, said = self.imported(disc, "--title", str(n))
        self.assertTrue(said["titles"][0]["as_is"], said)
        t = d["titles"][0]
        path = os.path.join(to, t["source"])
        self.assertLess(os.path.getsize(path), os.path.getsize(os.path.join(disc, "BDMV", "STREAM", "00001.m2ts")))
        out, encoded, _ = self.build(to)
        self.assertEqual(encoded, [])
        nav = self.navigation(out)["playlists"]["00001"]
        self.assertAlmostEqual(nav["items"][0]["end"] - nav["items"][0]["start"], 2.002 * 45000, delta=1600)
        # The cut keeps the original video clock, but can include audio
        # before the first picture. A seek from the file start compares
        # different pictures. Check the actual playlist times and pixels.
        original = self.navigation(disc)["playlists"]["00001"]
        start = original["items"][0]["start"] + original["chapters"][1]
        self.assertEqual(nav["items"][0]["start"], start)
        self.assertEqual(t["chapters"][0], 0)

        def pictures(folder):
            clip = os.path.join(folder, "BDMV", "STREAM", "00001.m2ts")
            # Playlists count 45 kHz ticks and video timestamps count 90 kHz.
            return self.ffmpeg("-copyts", "-i", clip, "-vf", rf"settb=1/90000,select=gte(pts\,{2 * start})",
                               "-frames:v", "3", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "64x36", "-")

        new, old = pictures(out), pictures(disc)
        self.assertEqual((len(new), len(old)), (3 * 64 * 36,) * 2)
        self.assertLess(max(abs(a - b) for a, b in zip(new, old)), 12)

    def test_parts_joined(self):
        """A title of two parts of a clip: two files, both used as they are, one after the other."""
        disc = self.built("bluray", playlists=PART)
        look = self.events("import-disc", disc, "--list")[-1]["titles"]
        n = next(t["number"] for t in look if t["joined"] == 2 and t["duration"] < 5)
        to, d, said = self.imported(disc, "--title", str(n))
        t = d["titles"][0]
        self.assertEqual((len(t["clips"]), t["transcode"], said["titles"][0]["as_is"]), (2, False, True))
        self.assertEqual(self.check_of(to, t["id"])["ready"], True)
        out, encoded, _ = self.build(to)
        self.assertEqual(encoded, [])
        before = next(x for x in self.navigation(disc)["playlists"].values() if len(x["items"]) >= 2 and x["items"][0]["angles"] == x["items"][1]["angles"])
        after = self.navigation(out)["playlists"]["00001"]
        long = [[i["end"] - i["start"] for i in x["items"][:2]] for x in (before, after)]
        for a, b in zip(*long):
            self.assertAlmostEqual(a, b, delta=2000)
        self.assertEqual([[s["pid"] for s in i["streams"]] for i in after["items"][:2]], [[0x1011, 0x1100, 0x1101, 0x1200]] * 2)
        self.assertTrue(self.events("disc-image", out, "--check")[-1]["complete"])
        # with a sound track of one part only it is encoded, as ever
        d["titles"][0]["transcode"] = True
        self.write(to, d)
        _, encoded, _ = self.build(to)
        self.assertEqual(encoded, [t["id"]])

    def test_pasted_into_another_project_it_is_still_used_as_it_is(self):
        to, d, _ = self.imported(self.built("bluray"), "--title", "1")
        other = self.folder()
        self.write(other, dict(d, titles=[]))
        server = self.serve(other)
        payload = {"type": "oncemore/clipboard", "version": 1, "kind": "title", "items": d["titles"], "from": to}
        status, r = server.call("/api/paste", "POST", {"payload": payload})
        self.assertEqual(status, 200, r)
        t = r["project"]["titles"][0]
        self.assertEqual(t["subtitles"][0]["file"], t["source"])
        self.assertTrue(os.path.islink(os.path.join(other, t["source"])))       # (not copied: it may be 30 GB)
        self.write(other, r["project"])
        self.assertTrue(self.check_of(other, t["id"])["ready"])

    def test_a_template_of_it_waits_for_the_next_recording(self):
        """A template keeps no recording and no disc subtitles: the project made of it has the title's place, with
        nothing in it of the disc's files."""
        to, _, _ = self.imported(self.built("bluray"), "--title", "1")
        name = self.events("template", "save", to, "From a disc")[-1]
        new = os.path.join(self.folder(), "next")
        self.events("template", "new", name.get("id") or name["template"]["id"], new)
        t = self.read(new)["titles"][0]
        self.assertEqual((t.get("source"), t.get("subtitles"), t.get("audio_tracks")), (None, None, None))
        self.cli("validate", new, "--no-media")
        self.assertEqual([f for _, _, fs in os.walk(new) for f in fs if f.endswith((".m2ts", ".clpi", ".mpls"))], [])

    def test_the_mcp_tools(self):
        """import_disc and disc_image, asked as a program asks them."""
        root = self.folder()
        disc = self.copy(self.built("dvd"), "Finished")
        p = subprocess.Popen([self.engine, "cli", "mcp", "--root", root, "--root", os.path.dirname(disc)], text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.stdin.close)

        def ask(method, **params):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline())["result"]

        def call(name, **arguments):
            r = ask("tools/call", name=name, arguments=arguments)
            self.assertFalse(r.get("isError"), r)
            return json.loads(r["content"][0]["text"])
        ask("initialize", protocolVersion="2024-11-05", capabilities={}, clientInfo={"name": "t", "version": "1"})
        self.assertEqual(len(call("import_disc", disc=disc, list=True)["titles"]), 2)
        to = os.path.join(root, "new")
        call("import_disc", disc=disc, folder=to, titles=[2])
        self.assertEqual(len(self.read(to)["titles"]), 1)
        self.assertTrue(call("disc_image", disc=disc, check=True)["complete"])
        iso = os.path.join(root, "a.iso")
        call("disc_image", disc=disc, output=iso)
        self.assertGreater(os.path.getsize(iso), 1 << 20)

    def test_why_a_title_is_encoded(self):
        to, d, _ = self.imported(self.built("bluray"))
        r = self.check_of(to, "t1")
        self.assertEqual((r["ready"], r["copy"], r["reasons"]), (True, True, []))
        one = d["titles"][0]
        for code, changes in (("ready_sound", {"audio": dict(one["audio"], gain_db=3, passthrough=False)}),
                              ("ready_set_changed", {"adjust": {"brightness": 0.1}}), ("ready_set_fill", {"fit": "fill"}),
                              ("ready_set_changed", {"overlays": [{"text": "A", "x": 90, "y": 90}]}),
                              ("ready_set_fades", {"fade": {"in": 1, "what": "picture"}}), ("ready_set_scan", {"transcode": "auto", "scan": "progressive"}),
                              ("ready_sound", {"audio": dict(one["audio"], passthrough=False, music=[{"file": one["source"]}])}),
                              ("ready_buttons", {"buttons": [{"id": "b", "x": 100, "y": 100, "width": 200, "height": 60, "start": 1, "action": "title:t2"}], "subtitles": []}),
                              ("ready_subtitles", {"subtitles": [dict(one["subtitles"][0], offset=1.5)]})):
            r = self.check_of(to, "t1", **changes)
            self.assertEqual((r["ready"], [x["code"] for x in r["reasons"]]), (False, [code]), r)
        # a picture an ordinary Blu-ray has not: 1080p at 59.94 (its rate and size are in the playlist beside the clip)
        path = os.path.join(to, one["source"][:-5] + ".mpls")
        with open(path, "rb") as f:
            b = f.read()
        with open(path, "wb") as f:
            f.write(b.replace(b"\x05\x1b\x57", b"\x05\x1b\x67"))
        r = self.check_of(to, "t1")
        self.assertEqual([(x["code"], x["params"]) for x in r["reasons"]], [("ready_format", {"what": "H.264 1080p 59.94"})])
        # a disc in 4K takes only pictures in 4K
        fourk = json.loads(json.dumps(d))
        fourk["disc"]["format"] = "uhd"
        self.write(to, fourk)
        self.assertNotEqual((self.check_of(to, "t1") or {}).get("ready"), True)
        self.write(to, d)
        os.remove(path[:-5] + ".clpi")
        self.assertNotEqual((self.check_of(to, "t1") or {}).get("ready"), True)

    def test_on_a_dvd_it_is_encoded_and_says_so(self):
        """A Blu-ray's titles in a DVD project: encoded for it, with their chapters and tracks."""
        to = os.path.join(self.folder(), "dvd")
        os.makedirs(to)
        self.write(to, {"version": 1, "disc": {"label": "X", "standard": "NTSC"}, "titles": [], "menus": []})
        d = self.read(to)
        d["titles"] = [{"id": "x", "source": "x.mp4"}]
        self.ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=1", os.path.join(to, "x.mp4"))
        self.write(to, d)
        said = self.events("import-disc", self.built("bluray"), to, "--title", "2")[-1]
        self.assertEqual([x["code"] for x in said["titles"][0]["why"]], ["project_not_bluray"])
        d = self.read(to)
        self.assertEqual((d["disc"].get("format"), [t["id"] for t in d["titles"]]), (None, ["x", "t2"]))
        self.assertNotIn("transcode", d["titles"][1])
        out, encoded, _ = self.build(to)
        self.assertEqual(encoded, ["x", "t2"])

    def test_protected_and_wrong_things_leave_nothing(self):
        disc = self.copy(self.built("bluray"))
        os.makedirs(os.path.join(disc, "AACS"))
        with open(os.path.join(disc, "AACS", "Unit_Key_RO.inf"), "wb") as f:
            f.write(b"x" * 100)
        to = os.path.join(self.folder(), "new")
        for args in ((disc, "--list"), (disc, to)):
            r = self.cli("import-disc", *args, "--json", ok=False)
            self.assertIn("copy-protected", r.stdout + r.stderr)
        dvd = self.copy(self.built("dvd"), "dvd")
        vob = os.path.join(dvd, "VIDEO_TS", "VTS_01_1.VOB")
        with open(vob, "r+b") as f:
            data = bytearray(f.read())
            for at in range(0, len(data), 2048):
                if data[at + 14:at + 17] == b"\0\0\1" and data[at + 17] in (0xE0, 0xBD):
                    data[at + 20] |= 0x10
            f.seek(0)
            f.write(data)
        r = self.cli("import-disc", dvd, to, "--json", ok=False)
        self.assertIn("copy-protected", r.stdout + r.stderr)
        r = self.cli("import-disc", self.built("bluray"), to, "--title", "9", "--json", ok=False)
        self.assertIn("no title 9 on the disc", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(to, "media")) and os.listdir(os.path.join(to, "media")))

    def test_an_import_by_the_app_and_a_cancelled_one(self):
        for kind in ("bluray", "dvd"):
            to = self.folder()
            self.write(to, {"version": 1, "disc": {"format": kind, "standard": "NTSC", "label": "X"}, "titles": [], "menus": []})
            server = self.serve(to)
            _, look = server.call(f"/api/reopen_titles?format={kind}&path=" + self.built(kind).replace("/", "%2F"))
            self.assertTrue(look["titles"][0]["as_is"], look["titles"][0])
            want = [{"number": 1, "audio": [{"n": 1, "lang": "fr"}], "subtitles": []}]
            status, r = server.call("/api/reopen_import", "POST", {"path": self.built(kind), "titles": want, "project": self.read(to)})
            self.assertEqual(status, 200, r)
            result = [e for e in self.finish(server, r["job"]) if e["event"] in ("result", "error")][-1]
            self.assertEqual(result["event"], "result", result)
            t = result["project"]["titles"][0]
            self.assertEqual([(a["stream"], a["lang"]) for a in t["audio_tracks"]], [(1, "fr")])
            self.assertNotIn("subtitles", t)
            self.assertEqual(self.read(to)["titles"], [])                 # (saved by the page, as every change)
            self.assertIn(t["source"], [m["path"] for m in result["media"]])
            self.assertFalse([m for m in result["media"] if m["path"].endswith((".clpi", ".mpls"))])

    def test_what_lies_beside_a_clip_goes_with_it(self):
        to, d, _ = self.imported(self.built("bluray"), "--title", "2")
        source = d["titles"][0]["source"]
        self.write(to, dict(d, titles=[]))
        server = self.serve(to)
        status, r = server.call("/api/media_remove", "POST", {"path": source})
        self.assertEqual(status, 200, r)
        left = [n for _, _, names in os.walk(os.path.join(to, "media")) for n in names]
        self.assertEqual(left, [])
        beside = sorted(os.path.splitext(n)[1] for n in os.listdir(os.path.dirname(os.path.join(to, r["to"]))))
        self.assertEqual(beside, [".clpi", ".m2ts", ".mpls"])


class Stopped(Discs):
    def test_an_import_stopped_or_quit_leaves_nothing(self):
        """Cancelled: no file is left. The app quit in the middle of it: no process goes on writing."""
        import signal
        import time
        disc = self.copy(self.built("bluray"))
        clip = os.path.join(disc, "BDMV", "STREAM", "00001.m2ts")
        with open(clip, "rb") as f:
            data = f.read()
        with open(clip, "wb") as f:          # (long enough to be stopped in: the same packets again and again)
            for _ in range(400):
                f.write(data)
        for how in ("cancel", "quit"):
            to = self.folder()
            self.write(to, {"version": 1, "disc": {"format": "bluray", "standard": "NTSC", "label": "X"}, "titles": [], "menus": []})
            server = self.serve(to)
            status, r = server.call("/api/reopen_import", "POST", {"path": disc, "titles": [{"number": 1}], "project": self.read(to)})
            self.assertEqual(status, 200, r)
            media = os.path.join(to, "media")
            while not any(os.path.getsize(os.path.join(a, n)) for a, _, names in os.walk(media) for n in names):
                _, job = server.call(f"/api/jobs/{r['job']}?since=0")
                self.assertFalse(job["done"], job)
                time.sleep(0.01)
            if how == "cancel":
                server.call("/api/job/cancel", "POST", {"job": r["job"]})
                events = self.finish(server, r["job"])
                self.assertEqual([e for e in events if e["event"] == "result"], [])
                self.assertEqual([n for _, _, names in os.walk(media) for n in names], [])
            else:
                pid = server.app.proc.pid
                server.app.proc.send_signal(signal.SIGTERM)
                server.app.proc.wait(30)
                left = subprocess.run(["ps", "-eo", "pid,ppid,args"], capture_output=True, text=True).stdout.splitlines()
                self.assertEqual([x for x in left if to in x or disc in x or f" {pid} " in x], [])


if __name__ == "__main__":
    unittest.main()
