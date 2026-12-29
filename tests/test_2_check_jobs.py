"""A disc is tried in the app's jobs: after a build, before a burn, by itself, and beside its image once it is burned
(2.0, check; rust/src/tried/job.rs, rust/src/gui/check.rs)."""

import glob
import json
import os
import shutil
import subprocess
import time
import unittest

from . import check_kinds
from .test_2_check_try import Try


class App(Try):
    def app(self, data=None):
        """The app on a project of its own; its folder."""
        d = self.folder(data or check_kinds.project("pal"))
        for f in os.listdir(self.media):
            if f.endswith((".mp4", ".png", ".srt")):
                shutil.copy(os.path.join(self.media, f), d)
        # a burner that writes down what it is asked for
        tools = self.folder()
        self.burned = os.path.join(tools, "burned.txt")
        for name in ("growisofs", "hdiutil", "drutil"):
            with open(os.path.join(tools, name), "w", encoding="utf-8") as f:
                f.write(f'#!/bin/sh\necho "{name} $@" >> "{self.burned}"\nexit 0\n')
            os.chmod(os.path.join(tools, name), 0o755)
        self.volumes = self.folder()
        env = {"PATH": tools + os.pathsep + os.environ["PATH"], "ONCEMORE_VOLUMES": self.volumes,
               "ONCEMORE_CACHE": os.path.join(self.folder(), "cache")}
        was = {k: os.environ.get(k) for k in env}
        os.environ.update(env)

        def back():
            for k, v in was.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(back)
        self.server = self.serve(d)
        return d

    def ask(self, path, body=None, status=200):
        code, r = self.server.call("/api/" + path, "GET" if body is None else "POST", body)
        self.assertEqual(code, status, r)
        return r

    def job(self, path, body):
        """(ok, its result or its error, the names of its steps)"""
        return self.end(self.ask(path, body)["job"])

    def end(self, job):
        deadline = time.monotonic() + 240
        while True:
            r = self.ask(f"jobs/{job}")
            if r["done"]:
                break
            self.assertLess(time.monotonic(), deadline, r["events"][-3:])
            time.sleep(0.1)
        said = {e["event"]: e for e in r["events"] if e["event"] in ("result", "error")}
        return r["ok"], said.get("result") or said.get("error"), [e["step"] for e in r["events"] if e["event"] == "step"]

    def asked(self):
        """The burner's calls that burn"""
        if not os.path.exists(self.burned):
            return []
        with open(self.burned, encoding="utf-8") as f:
            return [line for line in f if ".iso" in line and "burn" in line or "-Z" in line]

    def spoil(self, iso):
        with open(iso, "r+b") as f:
            place = next(x for x in self.tried("files", iso)["files"] if x["path"].endswith("VTS_01_1.VOB"))["places"][0][0]
            f.seek(place + 2048 * 20)
            f.write(bytes(2048))


class Jobs(App):
    def test_a_build_tries_its_disc(self):
        d = self.app()
        ok, r, steps = self.job("build", {"kind": "iso", "fast": True})
        self.assertTrue(ok, r)
        self.assertIn("try", steps)
        self.assertEqual((r["tried"]["faults"], r["tried"]["path"]), (0, r["iso"]))
        got = self.ask("try?path=" + r["iso"])
        self.assertEqual(got["report"]["id"], r["tried"]["report"])
        self.assertIs(got["changed"], False)
        self.assertTrue(got["report"]["compared"])
        # its pictures
        key = got["report"]["titles"][0]["last_picture"]
        self.assertEqual(self.ask(f"try_picture?path={r['iso']}&key={key}")[:2], b"\xff\xd8")
        self.ask(f"try_picture?path={r['iso']}&key=../report", status=400)
        # the project is changed: the report says so, and a second try is held against the project as it was
        p = self.read(d)
        p["titles"][0]["end_action"] = "stop"
        self.write(d, p)
        self.assertIs(self.ask("try?path=" + r["iso"])["changed"], True)
        ok, again, _ = self.job("try", {"path": r["iso"], "every": True})
        self.assertTrue(ok, again)
        got = self.ask("try?path=" + r["iso"])
        self.assertEqual((again["tried"]["faults"], got["report"]["every_picture"], got["report"]["compared"]), (0, True, True))
        self.assertEqual(got["report"]["comparison_source"], "previous")
        # against the project as it is now: another ending
        ok, now, _ = self.job("try", {"path": r["iso"], "compare": True})
        self.assertGreater(now["tried"]["faults"], 0, now)
        current = self.ask("try?path=" + r["iso"])["report"]
        self.assertEqual(current["comparison_source"], "current")
        self.assertIn("T", current["checked_at"])
        self.assertIn("Open project", current["comparison"]["en"])
        self.assertIn("差", current["line"]["ja"])
        self.assertNotIn("damage", current["end"]["en"])
        # An explicit standalone check must not inherit that manual comparison.
        ok, alone, _ = self.job("try", {"path": r["iso"], "standalone": True})
        self.assertTrue(ok, alone)
        self.assertEqual(alone["tried"]["faults"], 0)
        self.assertFalse(self.ask("try?path=" + r["iso"])["report"]["compared"])
        self.assertEqual(self.ask("try?path=" + r["iso"])["report"]["comparison_source"], "alone")
        # not asked for: no step, no word of it
        ok, r, steps = self.job("build", {"kind": "iso", "fast": True, "try": False})
        self.assertTrue(ok, r)
        self.assertNotIn("try", steps)
        self.assertNotIn("tried", r)

    def test_a_folder_is_tried(self):
        self.app()
        for fmt, name in (("dvd", "KIND"), ("bluray", "KIND_BD"), ("avchd", "KIND_AVCHD/PRIVATE/AVCHD")):
            ok, r, _ = self.job("build", {"kind": "folder", "format": fmt, "fast": True})
            self.assertTrue(ok, r)
            self.assertEqual(r["tried"]["faults"], 0, r)
            self.assertTrue(r["tried"]["path"].endswith(name), r["tried"])

    def test_a_4k_folder_and_image_are_tried(self):
        d = self.app({"version": 1, "disc": check_kinds.disc(first_play="title:a", uhd={"end_black": 0}), "titles": [{"id": "a", "source": "short.mp4", "end_action": "stop"}], "menus": []})
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x180:r=24000/1001:d=0.6", "-c:v", "mpeg4", os.path.join(d, "short.mp4")], check=True)
        for kind, name in (("folder", "KIND_4K"), ("iso", "KIND_4K.iso")):
            ok, r, _ = self.job("build", {"kind": kind, "format": "uhd", "fast": True})
            self.assertTrue(ok, r)
            self.assertEqual(r["tried"]["faults"], 0, r)
            self.assertTrue(r["tried"]["path"].endswith(name), r["tried"])

    def test_a_disc_with_a_fault_is_not_burned(self):
        self.app()
        ok, r, _ = self.job("build", {"kind": "iso", "fast": True})
        iso = r["iso"]
        burn = {"path": iso, "device": "/dev/sr0"}
        ok, r, steps = self.job("burn_image", burn)
        self.assertTrue(ok, r)
        self.assertEqual(r["tried"]["faults"], 0)
        self.assertNotIn("try", steps, "it was tried when it was built")
        self.assertEqual(len(self.asked()), 1)

        good = r["tried"]["report"]
        self.spoil(iso)
        self.assertIsNone(self.ask("try?path=" + iso)["report"], "the report is of other bytes")
        ok, r, steps = self.job("burn_image", dict(burn, accepted=good))
        self.assertFalse(ok)
        self.assertEqual((r["code"], r["params"], r["image"]), ("disc_faults", {"n": 1}, iso))
        self.assertIn("damaged", r["first"]["en"])
        self.assertIn("try", steps)
        self.assertEqual(len(self.asked()), 1, "nothing was burned")
        self.assertTrue(os.path.isfile(iso))
        # the answer for this very report, and with the tick off
        ok, again, steps = self.job("burn_image", dict(burn, accepted=r["report"]))
        self.assertTrue(ok, again)
        self.assertEqual(again["tried"]["faults"], 1)
        self.assertNotIn("try", steps)
        ok, r, _ = self.job("burn_image", {**burn, "try": False})
        self.assertTrue(ok, r)
        self.assertNotIn("tried", r)
        self.assertEqual(len(self.asked()), 3)

    def test_build_and_burn(self):
        self.app()
        ok, r, steps = self.job("build", {"kind": "disc", "fast": True, "device": "/dev/sr0"})
        self.assertTrue(ok, r)
        self.assertEqual(r["tried"]["faults"], 0)
        self.assertLess(steps.index("try"), steps.index("burn"))
        self.assertEqual(len(self.asked()), 1)
        # the disc cannot be tried (nowhere to keep the report): asked, not burned
        os.remove(r["iso"])
        tried = glob.glob(os.environ["ONCEMORE_CACHE"] + "/*/tried")[0]
        shutil.rmtree(tried)
        with open(tried, "w", encoding="utf-8"):
            pass
        ok, r, _ = self.job("build", {"kind": "disc", "fast": True, "device": "/dev/sr0"})
        self.assertFalse(ok)
        self.assertEqual((r["code"], r["report"]), ("try_failed", "untried"), r)
        self.assertEqual(len(self.asked()), 1)
        ok, r, _ = self.job("burn_image", {"path": r["image"], "device": "/dev/sr0", "accepted": "untried"})
        self.assertTrue(ok, r)
        self.assertEqual(len(self.asked()), 2)

    def test_the_queue(self):
        d = self.app()
        self.ask("queue", {"path": d, "kind": "iso", "fast": True})
        self.ask("queue", {"path": d, "kind": "folder", "fast": True, "try": False})
        deadline = time.monotonic() + 240
        while True:
            q = self.ask("queue")["queue"]
            if all(e["state"] not in ("waiting", "running") for e in q):
                break
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.2)
        self.assertEqual([e["state"] for e in q], ["done", "done"], q)
        self.assertEqual(q[0]["tried"]["faults"], 0)
        self.assertNotIn("tried", q[1])

    def test_the_burned_disc_beside_its_image(self):
        self.app()
        ok, r, _ = self.job("build", {"kind": "iso", "fast": True})
        iso = r["iso"]
        self.assertEqual(self.ask("try_places")["discs"], [])
        # a disc in the drive, as the system shows it
        disc = os.path.join(self.volumes, "KIND")
        with open(iso, "rb") as f:
            for x in self.tried("files", iso)["files"]:
                out = os.path.join(disc, x["path"])
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as o:
                    for at, n in x["places"]:
                        f.seek(at)
                        o.write(f.read(n))
        self.assertEqual(self.ask("try_places")["discs"], [{"path": disc, "name": "KIND", "kind": "dvd"}])
        ok, r, _ = self.job("try", {"path": disc, "image": iso})
        self.assertTrue(ok, r)
        self.assertEqual((r["tried"]["faults"], r["tried"]["line"]["en"]), (0, "The disc has the same files as the image."))
        got = self.ask("try?path=" + disc)["report"]
        self.assertEqual((got["same"], got["image"], len(got["titles"])), (True, iso, 2))
        self.assertIn("read through the system", got["unseen"][-1]["say"]["en"])
        # one byte in it, and one file gone
        with open(os.path.join(disc, "VIDEO_TS", "VTS_01_1.VOB"), "r+b") as f:
            f.seek(1_500_000)
            b = f.read(1)
            f.seek(1_500_000)
            f.write(bytes([b[0] ^ 1]))
        os.remove(os.path.join(disc, "VIDEO_TS", "VTS_01_0.BUP"))
        ok, r, _ = self.job("try", {"path": disc, "image": iso})
        faults = self.ask("try?path=" + disc)["report"]["faults"]
        self.assertEqual(sorted(self.said(faults)), [
            "try_disc_differs: The burned disc is not the same as the image: VIDEO_TS/VTS_01_0.BUP is not on it.",
            "try_disc_differs: The burned disc is not the same as the image: VIDEO_TS/VTS_01_1.VOB from 1.0 MB on."])
        # and by itself, without the image
        ok, r, _ = self.job("try", {"path": disc})
        self.assertTrue(ok, r)
        # the report on the disc's side is saved where it can be
        saved = self.ask("try_save", {"path": disc, "lang": "ja"})["path"]
        self.assertFalse(saved.startswith(self.volumes), saved)
        self.assertTrue(os.path.isfile(saved))

    def test_saved_beside_the_image(self):
        self.app()
        ok, r, _ = self.job("build", {"kind": "iso", "fast": True})
        one, two = (self.ask("try_save", {"path": r["iso"], "lang": "en"})["path"] for _ in range(2))
        self.assertEqual(os.path.dirname(one), os.path.dirname(r["iso"]))
        self.assertNotEqual(one, two)

    def test_stopped(self):
        d = self.app()
        ok, r, _ = self.job("build", {"kind": "iso", "fast": True, "try": False})
        job = self.ask("try", {"path": r["iso"], "every": True})["job"]
        self.ask("job/cancel", {"job": job})
        ok, r, _ = self.end(job)
        self.assertFalse(ok)
        self.assertTrue(r["cancelled"], r)
        self.assertIsNone(self.ask("try?path=" + os.path.join(d, "output", "KIND.iso"))["report"])

    def test_what_is_no_disc(self):
        d = self.app()
        with open(os.path.join(d, "x.iso"), "wb") as f:
            f.write(bytes(1 << 20))
        ok, r, _ = self.job("try", {"path": os.path.join(d, "x.iso")})
        self.assertFalse(ok)
        self.assertEqual(r["code"], "disc_no_file_system", r)
        ok, r, _ = self.job("try", {"path": d})
        self.assertEqual((ok, r["code"]), (False, "not_a_disc"), r)
        self.ask("try?path=/nowhere/x.iso", status=404)

    def test_the_assistant(self):
        d = self.app()
        ok, r, _ = self.job("build", {"kind": "iso", "fast": True, "try": False})
        lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
                  "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
                 {"jsonrpc": "2.0", "method": "notifications/initialized"}]
        p = subprocess.Popen([self.engine, "cli", "mcp", "--root", d], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.stdin.close)

        def tool(name, **args):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}) + "\n")
            p.stdin.flush()
            r = json.loads(p.stdout.readline())["result"]
            self.assertFalse(r.get("isError"), r)
            return r.get("structuredContent") or json.loads(r["content"][0]["text"])
        p.stdin.write("".join(json.dumps(x) + "\n" for x in lines))
        p.stdin.flush()
        p.stdout.readline()
        job = tool("try_disc", folder=d, disc="output/KIND.iso")
        deadline = time.monotonic() + 120
        while not tool("build_status", folder=d, job=job["job"])["done"]:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.2)
        got = tool("try_disc", folder=d, disc="output/KIND.iso")
        self.assertEqual(got["tried"]["faults"], 0)
        self.assertIn("Not looked at", got["report"])


if __name__ == "__main__":
    unittest.main()
