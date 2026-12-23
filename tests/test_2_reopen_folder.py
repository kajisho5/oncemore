"""A finished disc burned, or made into an image, as it is (2.0, DECISIONS §497; rust/src/reopen/whole.rs)."""

import json
import os
import subprocess
import unittest
from unittest import mock

from .reopen20 import Discs

NO_WAY_ROUND = ("decrypt", "key", "remove", "rip", "解除", "回避", "外す")


class Folder(Discs):
    def check(self, path, ok=True):
        r = self.cli("disc-image", path, "--check", "--json", ok=ok)
        return [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")][-1]

    def files_of(self, image):
        """{path: bytes' SHA-256} of an image, by the engine's reader (held against libudfread in test_2_check_read)."""
        r = subprocess.run([self.engine, "tried", "files", image], capture_output=True, text=True, check=True)
        return {f["path"]: f["sha256"] for f in json.loads(r.stdout)["files"]}

    def test_a_whole_disc_and_the_blank_it_fits(self):
        for kind, blank in (("dvd", "DVD5"), ("bluray", "BD25")):
            disc = self.built(kind)
            for path in (disc, os.path.join(disc, "VIDEO_TS" if kind == "dvd" else "BDMV")):
                r = self.check(path)
                self.assertEqual((r["kind"], r["fits"], r["complete"], r["bad"], r["name"], r["image"]),
                                 (kind, blank, True, [], "HOLIDAY", False), path)
                self.assertEqual(r["notes"], [], path)

    def test_the_image_of_a_folder_is_the_folder(self):
        import hashlib
        for kind in ("dvd", "bluray"):
            disc = self.copy(self.built(kind), "Summer ’26")
            for name in (".DS_Store", ".hidden/x.txt", "Photos/one.jpg"):
                os.makedirs(os.path.dirname(os.path.join(disc, name)), exist_ok=True)
                with open(os.path.join(disc, name), "wb") as f:
                    f.write(b"x" * 5000)
            out = os.path.join(self.folder(), "made.iso")
            r = self.events("disc-image", disc, "-o", out)[-1]
            self.assertEqual((r["iso"], r["bytes"], r["made"]), (out, os.path.getsize(out), True))
            want = {p: hashlib.sha256(d).hexdigest() for p, d in self.tree(disc).items()}
            self.assertIn("Photos/one.jpg", want)
            self.assertEqual(self.files_of(out), want, kind)
            self.assertEqual(sorted(os.listdir(os.path.dirname(out))), ["made.iso"])   # (nothing left beside it)
            # an image looked at: the same disc
            r = self.check(out)
            self.assertEqual((r["kind"], r["complete"], r["image"], r["bytes"]), (kind, True, True, os.path.getsize(out)))

    def said_of(self, *args):
        """What a command is refused with"""
        r = self.cli(*args, "--json", ok=False)
        last = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")][-1]
        self.assertEqual((last["event"], last["ok"]), ("error", False), last)
        return last["message"]

    def test_an_image_copied_by_half(self):
        # (§517: what it holds may be in the half that is missing)
        for kind in ("dvd", "bluray"):
            whole = os.path.join(self.folder(), "whole.iso")
            self.cli("disc-image", self.built(kind), "-o", whole)
            half = os.path.join(self.folder(), "half.iso")
            with open(whole, "rb") as f, open(half, "wb") as g:
                g.write(f.read(os.path.getsize(whole) // 2))
            to = os.path.join(self.folder(), "new")
            for command in (("import-disc", half, "--list"), ("import-disc", half, to), ("disc-image", half, "--check"),
                            ("try", half), ("burn", half, "--device", "/dev/null"), ("burn", half, "--device", "/dev/null", "--no-try")):
                self.assertIn("half.iso is incomplete: the file ends before the disc does", self.said_of(*command), (kind, command))
            self.assertFalse(os.path.exists(to))

    def test_a_disc_is_not_written_over(self):
        # (§517: asked before anything is made)
        for kind, name in (("dvd", "VIDEO_TS/VIDEO_TS.IFO"), ("bluray", "BDMV/index.bdmv")):
            disc = self.copy(self.built(kind))
            was = self.tree(disc)
            inside = os.path.join(disc, os.path.dirname(name), "new.iso")
            for path in (disc, os.path.join(disc, os.path.dirname(name))):
                for out in (os.path.join(disc, name), inside):
                    for command in (("disc-image", path, "-o", out), ("try", path, "--save", out)):
                        self.assertEqual(self.said_of(*command), f"{out} is part of the disc, so it is not written over")
                for command in (("disc-image", path, "-o", disc), ("try", path, "--save", disc)):
                    self.assertEqual(self.said_of(*command), f"{disc} is a folder, and one file is written")
            self.assertEqual(self.tree(disc), was)
            self.assertFalse(os.path.exists(inside))
            image = os.path.join(self.folder(), "x.iso")
            self.cli("disc-image", disc, "-o", image)
            size = os.path.getsize(image)
            self.assertEqual(self.said_of("try", image, "--save", image), f"{image} is part of the disc, so it is not written over")
            self.assertEqual(os.path.getsize(image), size)

    def test_only_the_films_of_a_chosen_films_folder(self):
        disc = self.copy(self.built("dvd"))
        with open(os.path.join(disc, "letter.txt"), "w") as f:
            f.write("private")
        out = os.path.join(self.folder(), "x.iso")
        self.cli("disc-image", os.path.join(disc, "VIDEO_TS"), "-o", out)
        self.assertEqual({p.split("/")[0] for p in self.files_of(out)}, {"VIDEO_TS"})

    def refused(self, path, code, **params):
        r = self.check(path, ok=False)
        self.assertFalse(r["complete"])
        self.assertEqual(r["bad"][0]["code"], code, r["bad"])
        for k, v in params.items():
            self.assertEqual(r["bad"][0]["params"][k], v)
        out = os.path.join(self.folder(), "x.iso")
        self.assertIn(r["bad"][0]["message"], self.cli("disc-image", path, "-o", out, ok=False).stderr)
        self.assertEqual(os.listdir(os.path.dirname(out)), [])

    def test_every_missing_or_short_file_is_named(self):
        dvd, bd = self.built("dvd"), self.built("bluray")
        clip = sorted(os.listdir(os.path.join(bd, "BDMV", "STREAM")))[0]
        for disc, name in ((dvd, "VIDEO_TS/VTS_01_1.VOB"), (dvd, "VIDEO_TS/VTS_01_0.VOB"), (bd, f"BDMV/STREAM/{clip}")):
            path = self.copy(disc)
            full = os.path.join(path, name)
            size = os.path.getsize(full)
            os.truncate(full, size - 3 * 6144)
            self.refused(path, "folder_file_short", file=name)
            os.remove(full)
            self.refused(path, "folder_not_complete", what=name)
        both = {"VIDEO_TS/VTS_01_0": dvd, "VIDEO_TS/VIDEO_TS": dvd}
        for stem, disc in both.items():
            path = self.copy(disc)
            os.remove(os.path.join(path, stem + ".BUP"))
            r = self.check(path)                    # (the spare copy: said, no more)
            self.assertEqual([n["code"] for n in r["notes"]], ["disc_no_backup"])
            os.remove(os.path.join(path, stem + ".IFO"))
            if stem == "VIDEO_TS/VIDEO_TS":        # (without it, it is no disc at all)
                self.assertIn("VIDEO_TS/VIDEO_TS.IFO is missing", self.cli("disc-image", path, "--check", ok=False).stderr)
            else:
                self.refused(path, "folder_not_complete", what=stem + ".IFO")
        for name in ("index.bdmv", "MovieObject.bdmv", f"CLIPINF/{clip[:5]}.clpi"):
            path = self.copy(bd)
            import shutil
            shutil.rmtree(os.path.join(path, "BDMV", "BACKUP"))
            os.remove(os.path.join(path, "BDMV", name))
            if name == "index.bdmv":
                self.assertIn("index.bdmv", self.cli("disc-image", path, "--check", ok=False).stderr)
            else:
                self.refused(path, "folder_not_complete", what="BDMV/" + name)
        self.assertIn("no VIDEO_TS or BDMV", self.cli("disc-image", self.folder(), "--check", ok=False).stderr)

    def test_too_big_is_refused_before_anything_is_written(self):
        path = self.copy(self.built("dvd"))
        with open(os.path.join(path, "big.bin"), "wb") as f:
            f.truncate(9_000_000_000)              # (a sparse file: it takes no room)
        self.refused(path, "folder_too_big", disc="DVD9")
        os.truncate(os.path.join(path, "big.bin"), 5_000_000_000)
        self.assertEqual(self.check(path)["fits"], "DVD9")

    def test_a_4k_disc_goes_on_a_bd_100(self):
        path = self.copy(self.built("bluray"))
        with open(os.path.join(path, "BDMV", "index.bdmv"), "r+b") as f:
            f.write(b"INDX0300")
        big = os.path.join(path, "big.bin")
        for size, fits in ((30, "BD50"), (60, "BD100")):
            with open(big, "wb") as f:
                f.truncate(size * 10 ** 9)
            self.assertEqual(self.check(path)["fits"], fits)
        os.truncate(big, 110 * 10 ** 9)
        self.refused(path, "folder_too_big", disc="BD100")

    def test_no_room_for_the_image(self):
        out = os.path.join(self.folder(), "x.iso")
        r = self.cli("disc-image", self.built("dvd"), "-o", out, ok=False, ONCEMORE_TEST_FREE_SPACE="1000")
        self.assertIn("free", r.stderr)
        self.assertEqual(os.listdir(os.path.dirname(out)), [])

    def test_protected_discs_are_refused_everywhere(self):
        """Key files, a scrambled stream: no look, no image, no burn, and nothing but the one sentence."""
        env, burned = self.writer()
        dvd, bd = self.built("dvd"), self.built("bluray")
        clip = max((os.path.join(bd, "BDMV", "STREAM", n) for n in os.listdir(os.path.join(bd, "BDMV", "STREAM"))), key=os.path.getsize)

        def keys(folder):
            def make(path):
                os.makedirs(os.path.join(path, folder))
                with open(os.path.join(path, folder, "Unit_Key_RO.inf"), "wb") as f:
                    f.write(b"x")
            return make

        def flip(rel, at, byte):
            def make(path):
                with open(os.path.join(path, rel), "r+b") as f:
                    f.seek(at)
                    f.write(bytes([byte]))
            return make

        def pack(path):
            with open(os.path.join(path, "VIDEO_TS", "VTS_01_1.VOB"), "r+b") as f:
                d = f.read(2048 * 32)
                at = next(k for k in range(0, len(d), 2048) if d[k + 17] == 0xE0)
                f.seek(at + 20)
                f.write(bytes([d[at + 20] | 0x10]))
        rel = os.path.relpath(clip, bd)
        for disc, hurt in ((bd, keys("AACS")), (bd, keys("BDSVM")), (bd, flip(rel, 4, 0x46)), (bd, flip(rel, 192 * 3 + 7, 0xD0)), (dvd, pack)):
            path = self.copy(disc)
            image = os.path.join(self.folder(), "scrambled.iso")
            self.cli("disc-image", path, "-o", image)
            hurt(path)
            iso = os.path.join(self.folder(), "x.iso")
            tries = [("disc-image", path, "--check"), ("disc-image", path, "-o", iso), ("burn", path, "--device", "/dev/sr9")]
            for args in tries:
                r = self.cli(*args, ok=False, **env)
                self.assertIn("this disc is copy-protected, so oncemore does not open it", r.stderr)
                self.assertFalse([w for w in NO_WAY_ROUND if w in (r.stderr + r.stdout).lower()], r.stderr)
            self.assertFalse(os.path.exists(iso))
        # an image that is scrambled is not burned either; an empty folder of keys protects nothing
        with open(image, "r+b") as f:
            d = f.read()
            at = next(k for k in range(0, len(d) - 2048, 2048) if d[k:k + 4] == b"\0\0\1\xba" and d[k + 14:k + 18] == b"\0\0\1\xe0")
            f.seek(at + 20)
            f.write(bytes([d[at + 20] | 0x30]))
        self.assertIn("copy-protected", self.cli("burn", image, "--device", "/dev/sr9", ok=False, **env).stderr)
        self.assertEqual(os.listdir(burned), [])
        path = self.copy(bd)
        os.makedirs(os.path.join(path, "AACS", "DUPLICATE"))
        self.assertTrue(self.check(path)["complete"])

    def test_a_folder_is_burned_from_its_image(self):
        env, burned = self.writer()
        for kind in ("dvd", "bluray"):
            disc = self.copy(self.built(kind), f"My {kind}")
            self.cli("burn", disc, "--device", "/dev/sr9", "--no-try", **env)
            iso = os.path.join(os.path.dirname(disc), f"My {kind}.iso")
            with open(iso, "rb") as a, open(os.path.join(burned, "sr9.iso"), "rb") as b:
                self.assertEqual(a.read(), b.read())

    def test_the_app_makes_and_burns_in_one_job(self):
        env, burned = self.writer()
        disc = self.copy(self.built("bluray"))
        project = self.folder({"version": 1, "disc": {"label": "X"}, "titles": [], "menus": []})
        volumes = self.folder()
        os.symlink(disc, os.path.join(volumes, "HOLIDAY"))
        with mock.patch.dict(os.environ, {**env, "ONCEMORE_TEST_VOLUMES": volumes}):
            server = self.serve(project)
        _, r = server.call("/api/reopen_dirs?path=" + os.path.dirname(disc))
        self.assertEqual([(d["name"], d["disc"]) for d in r["dirs"]], [("Copied disc", "bluray")])
        self.assertEqual([(v["name"], v["disc"]) for v in r["volumes"]], [("HOLIDAY", "bluray")])
        code, r = server.call("/api/reopen_disc", "POST", {"path": disc, "label": "Holiday 2026"})
        self.assertEqual(code, 200, r)
        end = self.finish(server, r["job"])[-1]
        self.assertEqual(end["event"], "result", end)
        iso = os.path.join(project, "output", "Holiday 2026.iso")
        self.assertEqual((end["iso"], end["made"]), (iso, True))
        # burned: the image that is there is used again; after a change of the folder a new one is made
        for changed, name in ((False, iso), (True, iso.replace(".iso", " 2.iso"))):
            if changed:
                with open(os.path.join(disc, "more.txt"), "w") as f:
                    f.write("more")
            code, r = server.call("/api/reopen_disc", "POST", {"path": disc, "label": "Holiday 2026", "burn": True, "device": "/dev/sr3"})
            self.assertEqual(code, 200, r)
            end = self.finish(server, r["job"])[-1]
            self.assertEqual((end["event"], end.get("image")), ("result", name), end)
            self.assertEqual((end["tried"]["faults"], end["tried"]["path"]), (0, name), end)
            with open(name, "rb") as a, open(os.path.join(burned, "sr3.iso"), "rb") as b:
                self.assertEqual(a.read(), b.read())
        # one with a fault: its image is made and tried, and nothing is burned until the person says so
        with open(os.path.join(disc, "BDMV", "STREAM", "00001.m2ts"), "r+b") as f:
            f.seek(192 * 32 * 40)
            f.write(bytes(192 * 32 * 6))
        os.remove(os.path.join(burned, "sr3.iso"))
        ask = {"path": disc, "label": "Holiday 2026", "burn": True, "device": "/dev/sr3"}
        end = self.finish(server, server.call("/api/reopen_disc", "POST", ask)[1]["job"])[-1]
        self.assertEqual((end["event"], end["code"], os.listdir(burned)), ("error", "disc_faults", []), end)
        end = self.finish(server, server.call("/api/reopen_disc", "POST", dict(ask, accepted=end["report"]))[1]["job"])[-1]
        self.assertEqual((end["event"], os.listdir(burned)), ("result", ["sr3.iso"]), end)
        os.remove(os.path.join(disc, "BDMV", "MovieObject.bdmv"))
        import shutil
        shutil.rmtree(os.path.join(disc, "BDMV", "BACKUP"))
        code, r = server.call("/api/reopen_disc", "POST", {"path": disc, "burn": True})
        self.assertEqual((code, r["code"]), (422, "folder_not_complete"))


if __name__ == "__main__":
    unittest.main()
