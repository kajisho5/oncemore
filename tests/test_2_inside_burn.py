"""Burning, asked of the Rust engine from outside (DECISIONS §518).

The tests of burning from 1.x replace parts of the Python package (burn.burn, tools.run), which the engine people use
does not have. Here a program of the test's own stands where hdiutil (a Mac) or growisofs (Linux) is: it writes no disc,
notes what it was asked, and says what the real one says, when the test lets it. So the engine's own command line, its
threads, its waiting, what it reads of the writer while it writes and what it says of it are the ones people have.
"""

import contextlib
import json
import os
import pty
import re
import shutil
import signal
import subprocess
import time
import unittest

from oncemore.bluray import CAPACITY as BD
from oncemore.project import CAPACITY as DVD

from .standins import DRIVES, MAC, WRITER, Burning, no_disc, runs, until
from .test_burn_drive_477 import ONE

# what a writer says when it cannot, and what oncemore calls it (test_burn_image's list; the real programs' own words:
# hdiutil's of §477, growisofs's on its standard error)
WHY = [("Error: no device found", "no_writer"),
       ("hdiutil: burn failed - could not find a burner", "no_writer"),
       ("hdiutil: burn: no CD/DVD drives present\nhdiutil: burn failed - Operation not supported by device", "no_writer"),
       ("Please insert a disc. No media in the drive", "no_blank"),
       (":-( /dev/sr8: media is not blank", "no_blank"),
       ("media is read-only", "no_blank"),
       ("Not enough space on the disc", "too_small"),
       ("Writing track\nVerifying burn...\nThe verification failed", "verify"),
       ("The device is busy", "busy"),
       ("Device in use by another process", "busy"),
       ("something nobody expected (code 0x80020022)", "other")]
STOPPED = "Burning was stopped before the end: the disc may be unusable"


def log_name(device):
    """A named writer's own log: every run of signs but letters, digits, `_`, `.` and `-` is one `_`."""
    return "burn-" + re.sub(r"[^\w.-]+", "_", device).strip("_.") + ".log"



class TestCommand(Burning):
    """`oncemore burn`."""

    def setUp(self):
        super().setUp()
        self.dir = self.folder()
        self.dvd, self.bd = self.images(self.dir)

    def cli(self, command, *args, **more):
        """(These images are none that could be tried first: that has its own tests, §496.)"""
        return super().cli(command, *args, *(["--no-try"] if command == "burn" else []), **more)

    def lines(self, *args, ok=True, **more):
        """`oncemore burn … --json`: (its lines, its last)."""
        out = [json.loads(x) for x in self.cli("burn", *args, "--json", ok=ok, **more).stdout.splitlines()]
        return out, out[-1]

    def test_what_the_writer_is_asked(self):
        """The words of the command, the whole of it: a burn, its speed, a writer by its name."""
        self.cli("burn", self.dvd, "--device", DRIVES[1], "--layer-break", "none")
        self.cli("burn", self.dvd, "--device", DRIVES[1], "--speed", "4")
        self.cli("burn", self.bd, "--device", DRIVES[0], "--speed", "max")
        asked = [a for a in self.programs.calls(WRITER) if "-list" not in a]
        if MAC:
            # (it reads the disc back unless it is told not to: -noverifyburn is not among them)
            self.assertEqual(asked, [["burn", self.dvd, "-forceclose", "-puppetstrings", "-device", DRIVES[1]],
                                     ["burn", self.dvd, "-forceclose", "-puppetstrings", "-speed", "4", "-device", DRIVES[1]],
                                     ["burn", self.bd, "-forceclose", "-puppetstrings", "-speed", "max", "-device", DRIVES[0]]])
        else:
            self.assertEqual(asked, [["-dvd-compat", "-Z", f"{DRIVES[1]}={self.dvd}"],
                                     ["-dvd-compat", "-speed=4", "-Z", f"{DRIVES[1]}={self.dvd}"],
                                     ["-dvd-compat", "-Z", f"{DRIVES[0]}={self.bd}"]])
        for speed in ("0", "-1", "fast", "2.5"):
            with self.subTest(speed):
                _, e = self.lines(self.dvd, "--device", DRIVES[0], "--speed=" + speed, ok=False)
                self.assertIn("a burn speed is max or a whole number from 1", e["message"])
        self.assertEqual(len(self.burns()), 3)

    def test_a_writer_by_the_name_shown(self):
        """A Mac's writer chosen in the list is named to hdiutil by its path; the only one is not named (§477)."""
        name = "HL-DT-ST DVDRW GP60NB60 (USB)" if MAC else DRIVES[1]
        self.cli("burn", self.dvd, "--device", name)
        self.writes("burned()", listed=ONE)
        self.cli("burn", self.dvd, "--device", "PIONEER BD-RW BDR-UD03 (USB)" if MAC else DRIVES[0])
        self.assertEqual([b[1] for b in self.burns()], [DRIVES[1], None if MAC else DRIVES[0]])

    def test_read_back(self):
        """A Mac's writer reads the disc back, and that is said; growisofs does not, and nothing is said."""
        _, r = self.lines(self.dvd, "--device", DRIVES[0])
        self.assertEqual((r["event"], r["burned"], r["device"], r.get("verified")), ("result", self.dvd, DRIVES[0], MAC or None))
        text = self.cli("burn", self.dvd, "--device", DRIVES[0]).stdout
        self.assertEqual("read the whole disc back and it matches the image" in text, MAC, text)

    def test_a_test_write(self):
        """The laser off: hdiutil's own; said to have written nothing. Refused where the program has none."""
        _, r = self.lines(self.dvd, "--device", DRIVES[0], "--test", ok=MAC)
        if MAC:
            self.assertEqual([a[-4:] for a in self.programs.calls(WRITER, "-testburn")],
                             [["-testburn", "-noverifyburn", "-device", DRIVES[0]]])
            self.assertEqual((r["test"], r.get("verified")), (True, None))
            self.assertIn("nothing was written", self.cli("burn", self.dvd, "--device", DRIVES[0], "--test").stdout)
        else:
            self.assertIn("a test write needs a Mac", r["message"])
            self.assertEqual(self.burns(), [])
        n = len(self.burns())
        self.cli("burn", self.dvd, "--device", DRIVES[0], "--test", "--copies", "2", ok=False)
        self.assertEqual(len(self.burns()), n)

    def test_why_it_failed(self):
        """The writer's words choose what oncemore says, whichever way it says them; they are passed on."""
        for words, problem in WHY:
            for to in ("say", "err"):
                with self.subTest(words, to=to):
                    self.writes(f"progress(0.3)\n{to}({words!r})\nsys.exit(1)")
                    _, e = self.lines(self.dvd, "--device", DRIVES[0], ok=False)
                    self.assertEqual((e["event"], e["message"], e["problem"], e["image"]),
                                     ("error", "burning the disc failed (exit 1)", problem, self.dvd))
                    self.assertIn(words, e["output"])
                    self.assertTrue(e["hint"])
        self.assertIn("lower speed", e["hint"])

    def test_too_big(self):
        """An image no disc holds is refused before a disc is touched; one over one layer is burned, with a warning."""
        os.truncate(self.dvd, DVD["DVD9"] + 2048)                       # (sparse: nothing is written)
        _, e = self.lines(self.dvd, "--device", DRIVES[0], ok=False)
        self.assertEqual((e["message"], e["problem"]),
                         ("MY_DISC.iso is 8.5 GB, more than a dual-layer DVD (DVD9) holds (8.5 GB)", "too_big"))
        os.truncate(self.bd, BD["BD50"] + 10**9)
        _, e = self.lines(self.bd, "--device", DRIVES[0], ok=False)
        self.assertIn("51.1 GB, more than a dual-layer Blu-ray (BD50) holds (50.1 GB)", e["message"])
        # (nor is it tried first: that takes time, and changes nothing; §496)
        e = json.loads(super().cli("burn", self.bd, "--device", DRIVES[0], "--json", ok=False).stdout.splitlines()[-1])
        self.assertEqual(e.get("problem"), "too_big", e)
        self.assertEqual(self.programs.calls(WRITER), [])
        for path, size, layers in ((self.bd, BD["BD25"], "(BD50)"), (self.dvd, DVD["DVD5"], "(DVD9)")):
            os.truncate(path, size + 2048)
            out, _ = self.lines(path, "--device", DRIVES[0], "--layer-break", "none")
            self.assertTrue(any(x.get("level") == "warn" and "dual-layer blank " + layers in x["message"] for x in out), out)
        self.assertEqual([b[0] for b in self.burns()], [self.bd, self.dvd])

    # -- several copies
    def at_a_terminal(self, *args, answers=()):
        """`oncemore burn …` at a terminal, each question of it answered in turn: (its exit status, what it said)."""
        ours, its = pty.openpty()
        self.addCleanup(os.close, ours)
        with subprocess.Popen([self.engine, "cli", "burn", "--no-try", *args], stdin=its, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=dict(os.environ, **self.home())) as p:
            os.close(its)
            said = b""
            for n, answer in enumerate(answers, 1):
                while said.count(b"press Return") < n:
                    more = os.read(p.stdout.fileno(), 65536)
                    self.assertTrue(more, said)
                    said += more
                # (the copies before the question are burned, none after it)
                self.assertEqual(len(self.burns()), n)
                os.write(ours, answer)
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(120)
            p.kill()                                    # (one that asks again and again: its end is not 0)
            said += p.stdout.read()
        return p.returncode, said.decode()

    def test_copies_at_a_terminal(self):
        """--copies: a blank disc is asked for before each copy after the first; q stops."""
        code, said = self.at_a_terminal(self.dvd, "--device", DRIVES[0], "--copies", "3", answers=[b"\n", b"\n"])
        self.assertEqual((code, len(self.burns())), (0, 3), said)
        self.assertEqual(said.count("Insert a blank disc"), 2)
        self.assertIn("(3 copies)", said)
        self.programs.forget(WRITER)
        code, said = self.at_a_terminal(self.dvd, "--device", DRIVES[0], "--copies", "5", answers=[b"q\n"])
        self.assertEqual((code, len(self.burns())), (0, 1), said)

    def test_copies_without_a_terminal(self):
        """Nobody is there to change the disc: refused, and nothing is burned; one copy is as ever."""
        r = self.cli("burn", self.dvd, "--device", DRIVES[0], "--copies", "2", ok=False)
        self.assertIn("--copies needs a terminal", r.stdout + r.stderr)
        self.cli("burn", self.dvd, "--device", DRIVES[0], "--copies", "0", ok=False)
        self.assertEqual(self.burns(), [])
        self.cli("burn", self.dvd, "--device", DRIVES[0])
        self.assertEqual(len(self.burns()), 1)

    def test_the_next_copy_by_itself(self):
        """--auto: each copy after the first waits until a blank disc is in; the first does not."""
        self.writes(no_disc("n in (2, 4)") + "burned()")
        out, r = self.lines(self.dvd, "--device", DRIVES[0], "--copies", "3", "--auto")
        self.assertEqual((r["copies"], len(self.burns())), (3, 5))
        self.assertEqual([x["step"] for x in out if x["event"] == "step"], ["burn", "burn", "wait_disc", "burn", "wait_disc"])
        self.programs.forget(WRITER)
        self.writes(no_disc())
        _, e = self.lines(self.dvd, "--device", DRIVES[0], "--copies", "3", "--auto", ok=False)
        self.assertEqual((e["problem"], len(self.burns())), ("no_blank", 1))
        self.cli("burn", self.dvd, "--device", DRIVES[0], "--auto", ok=False)
        self.assertEqual(len(self.burns()), 1)

    def test_at_a_time_of_day(self):
        """--at: the disc is not touched before."""
        r = self.cli("burn", self.dvd, "--device", DRIVES[0], "--at", "25:00", ok=False)
        self.assertIn("a start time is HH:MM", r.stdout + r.stderr)
        self.assertEqual(self.burns(), [])
        # (in a time zone of its own, where the next minute begins in 15 seconds)
        begins = int(time.time()) + 15
        ahead = -begins % 60
        at = time.strftime("%H:%M", time.gmtime(begins + ahead))
        out, _ = self.lines(self.dvd, "--device", DRIVES[0], "--at", at, TZ=f"X-0:00:{ahead:02}")
        self.assertEqual([(x["step"], x.get("item")) for x in out if x["event"] == "step"], [("wait", at), ("burn", None)])
        self.assertGreaterEqual(self.programs.told(WRITER)[-1]["time"], begins)

    # -- several writers
    def test_two_writers_at_once(self):
        """--device twice: both burn at the same time; one that fails is named, and what the other did."""
        self.writes(f"hold('a' if device == {DRIVES[0]!r} else 'b')\n" + no_disc(f"device == {DRIVES[1]!r}") + "burned()")
        args = ["burn", self.dvd, "--device", DRIVES[0], "--device", DRIVES[1], "--json"]
        with subprocess.Popen([self.engine, "cli", *args, "--no-try"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              env=dict(os.environ, **self.home()), text=True) as p:
            self.programs.at("a")
            self.programs.at("b")                       # (both are running)
            self.programs.go("a")
            self.programs.go("b")
            out = [json.loads(x) for x in p.stdout.read().splitlines()]
        self.assertEqual(p.returncode, 1, out)
        e = out[-1]
        self.assertIn(f"burning failed on 1 of 2 writers: {DRIVES[1]}: burning the disc failed", e["message"])
        self.assertEqual([(w["device"], w["ok"], w.get("problem")) for w in e["writers"]],
                         [(DRIVES[0], True, None), (DRIVES[1], False, "no_blank")])
        self.writes("burned()")
        _, r = self.lines(*args[1:-1])
        self.assertEqual((r.get("verified"), [w["device"] for w in r["writers"]]), (MAC or None, DRIVES))
        n = len(self.burns())
        self.cli("burn", self.dvd, "--device", DRIVES[0], "--device", DRIVES[0], ok=False)
        self.assertEqual(len(self.burns()), n)

    def test_ctrl_c(self):
        """Ctrl-C ends the writer's program too."""
        self.writes("progress(0.2)\nhold('burning')\nburned()")
        with subprocess.Popen([self.engine, "cli", "burn", "--no-try", self.dvd, "--device", DRIVES[0]], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, **self.home()), text=True) as p:
            self.programs.at("burning")
            p.send_signal(signal.SIGINT)
            said = p.stdout.read()
        self.assertEqual((p.returncode, runs(self.burner())), (130, False), said)
        self.assertIn("interrupted", said)


class TestApi(Burning):
    """The app's own way to it: /api/burn_image, /api/jobs, /api/state."""

    def setUp(self):
        super().setUp()
        self.dir = self.folder()                        # (no project in it: burning an image needs none)
        self.out = os.path.join(self.dir, "output")
        self.dvd, self.bd = self.images(self.out)
        self.server = self.serve(self.dir)

    def state(self):
        return self.server.call("/api/state")[1]

    def log(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as f:
            return f.read()

    def test_the_same_image_again(self):
        """An image made before is burned, and burned again: nothing is built."""
        for n in (1, 2):
            code, r = self.server.call("/api/burn_image", "POST", {"try": False, "path": "output/MY_DISC.iso", "device": DRIVES[1]})
            self.assertEqual((code, r["kind"], r["path"], r["bytes"]), (200, "dvd", self.dvd, os.path.getsize(self.dvd)))
            done = self.ended(self.server, r["job"])
            self.assertEqual((done["ok"], done["kind"], done["events"][0]["step"], done["events"][-1]["burned"]),
                             (True, "burn_image", "burn", self.dvd))
            self.assertEqual(self.burns(), n * [(self.dvd, DRIVES[1], None, False)])
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".work")))
        code, r = self.server.call("/api/burn_image", "POST", {"try": False, "path": "output/MY_DISC_BD.iso", "device": DRIVES[0], "speed": "max"})
        self.assertEqual((code, r["kind"]), (200, "bluray"))
        end = self.ended(self.server, r["job"])["events"][-1]
        self.assertEqual((end["burn_layer_break"], end["speed"]), (None, "max"))
        self.assertEqual(self.burns()[-1], (self.bd, DRIVES[0], "max" if MAC else None, False))
        code, r = self.server.call("/api/burn_image", "POST", {"try": False, "path": "output/MY_DISC.iso", "speed": "0"})
        self.assertEqual((code, r["code"]), (422, "burn_speed"))
        self.assertEqual(len(self.burns()), 3)

    def test_an_image_from_elsewhere(self):
        """The chooser lists a folder's images, and one of another folder is burned from there."""
        with open(os.path.join(self.out, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        os.makedirs(os.path.join(self.out, "MY_DISC"))
        code, r = self.server.call(f"/api/dirs?path={self.out}&files=iso")
        self.assertEqual((code, [f["name"] for f in r["files"]], [d["name"] for d in r["dirs"]]),
                         (200, ["MY_DISC.iso", "MY_DISC_BD.iso"], ["MY_DISC"]))
        self.assertEqual(r["files"][0]["bytes"], os.path.getsize(self.dvd))
        self.assertNotIn("files", self.server.call(f"/api/dirs?path={self.out}")[1])
        self.assertEqual(self.server.call(f"/api/dirs?path={self.out}&files=all")[0], 400)
        code, r = self.server.call("/api/disc_image?path=output/MY_DISC_BD.iso")
        self.assertEqual((code, r["kind"]), (200, "bluray"))
        other = os.path.join(self.folder(), "Copy.ISO")
        shutil.copy(self.dvd, other)
        code, r = self.server.call(f"/api/dirs?path={os.path.dirname(other)}&files=iso")
        self.assertEqual([f["name"] for f in r["files"]], ["Copy.ISO"])
        self.assertTrue(self.ended(self.server, self.burn(self.server, other, device=DRIVES[0]))["ok"])
        self.assertEqual(self.burns(), [(other, DRIVES[0], None, False)])

    def test_refused(self):
        """What is no image, is not there or may not be reached; what is asked wrongly: nothing is burned."""
        with open(os.path.join(self.out, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        os.makedirs(os.path.join(self.out, "folder.iso"))
        for path, status in (("output/notes.txt", 400), ("output/none.iso", 404), ("output/folder.iso", 404), ("../elsewhere.iso", 403),
                             (os.path.join(self.out, "notes.txt"), 400), ("", 400), (None, 400), (7, 400)):
            with self.subTest(path):
                self.assertEqual(self.burn(self.server, path, ok=False)[0], status)
                self.assertEqual(self.server.call(f"/api/disc_image?path={path or ''}")[0], status if isinstance(path, str) else 400)
        for wrong in ({"device": 3}, {"copies": -1}, {"copies": "2"}, {"target": 1.5}, {"copies": True}, {"target": 10**7}):
            with self.subTest(wrong):
                self.assertEqual(self.burn(self.server, "output/MY_DISC.iso", ok=False, **wrong)[0], 400)
        for what in ({"at": "later"}, {"at": "24:00"}):
            code, r = self.burn(self.server, "output/MY_DISC.iso", ok=False, **what)
            self.assertEqual((code, r["code"]), (422, "start_at"))
            self.assertEqual(self.server.call("/api/build", "POST", dict(what, kind="iso"))[0], 422)
        os.truncate(self.dvd, DVD["DVD9"] + 2048)
        code, r = self.burn(self.server, "output/MY_DISC.iso", ok=False)
        self.assertEqual((code, r["problem"], "DVD9" in r["error"]), (422, "too_big", True))
        self.assertEqual((self.programs.calls(WRITER), self.state()["job"]), ([], None))

    def test_what_is_said_while_it_burns(self):
        """How far the writer is, its speed and its buffers are said while it burns; its log has every word."""
        self.writes("""
say("Preparing")
hold("one")
time.sleep(1.1)                                   # (a rate is said from the first second on)
sys.stdout.write("  1234/5678 ( 26.3%) @2.4x, remaining 5:12 RBU 100.0% UBU  99.8%\\r"); sys.stdout.flush()
hold("two")
time.sleep(0.3)                                   # (four a second are passed on at most)
say("PERCENT:50")
hold("three")
time.sleep(0.3)
progress(0.9)
err("flushing cache")
""")
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0])
        self.programs.at("one")
        now = self.job(self.server, job)
        self.assertEqual(([e["event"] for e in now["events"]], now["done"], now["cancelling"], now["remaining"]), (["step"], False, False, None))
        self.assertGreaterEqual(now["elapsed"], 0)
        self.programs.go("one")
        first = self.said(self.server, job, event="progress", fraction=0.263)["detail"]
        self.assertEqual({k: v for k, v in first.items() if k != "rate"},
                         {"written": 1234, "total": 5678, "speed": 2.4, "ring_buffer": 100.0, "unit_buffer": 99.8})
        self.assertLessEqual(first["rate"], 1234)       # (1234 bytes in more than a second)
        self.assertFalse(self.job(self.server, job)["done"])
        self.programs.go("two")
        self.assertEqual(set(self.said(self.server, job, event="progress", fraction=0.5)["detail"]), {"rate"})
        self.programs.go("three")
        done = self.ended(self.server, job)
        self.assertEqual([e["fraction"] for e in done["events"] if e["event"] == "progress"], [0.263, 0.5, 0.9])
        log = self.log(log_name(DRIVES[0]))
        for words in ("Preparing", "1234/5678", "PERCENT:50", "flushing cache"):
            self.assertIn(words, log)

    def test_why_it_failed(self):
        """A failed burn: what to do about it, the writer's words, and where all of them are."""
        for words, problem in WHY:
            with self.subTest(words):
                self.writes(f"err({words!r})\nsys.exit(1)")
                done = self.ended(self.server, self.burn(self.server, "output/MY_DISC.iso", **({} if MAC else {"device": DRIVES[0]})))
                e = done["events"][-1]
                self.assertEqual((done["ok"], e["event"], e["code"], e["problem"], e["image"]), (False, "error", "burn_failed", problem, self.dvd))
                self.assertIn(words, e["output"])
                with open(e["log"], encoding="utf-8") as f:
                    self.assertIn(words, f.read())
        # (nothing it knows: where the log is, and a lower speed)
        self.assertIn(e["log"], e["hint"])
        self.assertIn("lower speed", e["hint"])

    def test_no_writer(self):
        """No program to burn with, or no writer: said by the job, with what to do."""
        if MAC:
            self.writes("err('hdiutil: burn: no CD/DVD drives present')\nsys.exit(1)", listed="")
            e = self.ended(self.server, self.burn(self.server, "output/MY_DISC.iso"))["events"][-1]
            self.assertEqual((e["event"], e["problem"]), ("error", "no_writer"))
        elif not any(map(os.path.exists, ("/dev/dvd", "/dev/sr0"))):
            e = self.ended(self.server, self.burn(self.server, "output/MY_DISC.iso"))["events"][-1]
            self.assertEqual((e["event"], e["message"], e["hint"]),
                             ("error", "no DVD writer found (looked for /dev/dvd, /dev/sr0)", "Connect a DVD writer, or name its device."))
            self.assertEqual(self.burns(), [])
        self.assertTrue(e["hint"])

    def test_the_writers_listed(self):
        """/api/drives: the writers this computer has; none when the program that knows fails."""
        code, r = self.server.call("/api/drives")
        self.assertEqual(code, 200)
        if MAC:
            self.assertEqual(r["drives"], [{"device": DRIVES[0], "name": "PIONEER BD-RW BDR-UD03 (USB)"},
                                           {"device": DRIVES[1], "name": "HL-DT-ST DVDRW GP60NB60 (USB)"}])
            self.assertEqual(self.programs.calls(WRITER), [["burn", "-list"]])
            self.programs.put(WRITER, "sys.exit(1)")
            self.assertEqual(self.server.call("/api/drives"), (200, {"drives": []}))
        else:
            self.assertEqual(sorted(d["device"] for d in r["drives"]),
                             sorted("/dev/" + n for n in os.listdir("/sys/block") if n.startswith("sr"))
                             or [d for d in ("/dev/dvd", "/dev/sr0") if os.path.exists(d)])

    def test_a_test_write(self):
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0], test=True, wait_blank=True)
        done = self.ended(self.server, job)
        end = done["events"][-1]
        if MAC:
            self.assertEqual((done["ok"], end["test"], end.get("verified"), self.burns()), (True, True, None, [(self.dvd, DRIVES[0], None, True)]))
        else:
            self.assertEqual((done["ok"], end["code"], self.burns()), (False, "burn_test_mac", []))

    # -- one burn, and several
    def test_one_at_a_time(self):
        """While it burns, the page opened again finds it, with its copies; another burn, or a build, is refused."""
        for asked in ({}, {"copies": 2, "target": 5, "wait_blank": True}):
            with self.subTest(asked):
                gate = f"burning{len(asked)}"
                self.writes(f"hold({gate!r})\nburned()")
                job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0], **asked)
                self.programs.at(gate)
                st = self.state()
                self.assertEqual(st["job"], {"id": job, "kind": "burn_image", "path": self.dvd})
                self.assertEqual(st["jobs"], [{"id": job, "kind": "burn_image", "path": self.dvd, "device": DRIVES[0],
                                               **{k: v for k, v in asked.items() if k != "wait_blank"}}])
                for more in ({"device": DRIVES[0]}, {}):
                    code, r = self.burn(self.server, "output/MY_DISC.iso", ok=False, **more)
                    self.assertEqual((code, "already running" in r["error"]), (422, True), r)
                self.assertEqual(self.server.call("/api/build", "POST", {"kind": "iso"})[0], 422)
                # (a disc whose writing stops half way is spoiled)
                code, r = self.server.call("/api/job/pause", "POST", {})
                self.assertEqual((code, r["code"]), (422, "pause_burn"))
                self.programs.go(gate)
                self.assertTrue(self.ended(self.server, job)["ok"])
                self.assertEqual(self.state()["jobs"], [])

    def test_two_writers_each_its_own_job(self):
        """Two writers burn at once, each with its job and its log; one stopped, the other goes on."""
        self.writes(f"hold('one' if device == {DRIVES[0]!r} else 'two')\nburned()")
        a = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0])
        b = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[1])
        self.programs.at("one")
        self.programs.at("two")
        self.assertEqual([(j["id"], j["device"]) for j in self.state()["jobs"]], [(a, DRIVES[0]), (b, DRIVES[1])])
        for more in ({"device": DRIVES[0]}, {"device": DRIVES[1]}, {}):
            self.assertEqual(self.burn(self.server, "output/MY_DISC.iso", ok=False, **more)[0], 422)
        self.assertEqual(self.server.call("/api/build", "POST", {"kind": "iso"})[0], 422)
        self.assertEqual(self.server.call("/api/job/cancel", "POST", {"job": b}), (200, {"job": b, "cancelling": True}))
        self.assertTrue(self.ended(self.server, b)["cancelled"])
        self.assertEqual((runs(self.burner(DRIVES[1])), runs(self.burner(DRIVES[0])), self.job(self.server, a)["done"]), (False, True, False))
        self.programs.go("one")
        self.assertTrue(self.ended(self.server, a)["ok"])
        self.assertEqual({n for n in os.listdir(self.out) if n.endswith(".log")}, set(map(log_name, DRIVES)))

    def test_one_writer_one_log(self):
        """A writer that is not named: burn.log."""
        self.ended(self.server, self.burn(self.server, "output/MY_DISC.iso"))
        self.assertEqual([n for n in os.listdir(self.out) if n.endswith(".log")], ["burn.log"] if MAC else [])

    # -- stopped
    def test_cancel(self):
        """Cancel ends the writer's program, and the disc may be unusable: said so."""
        self.writes("progress(0.4)\nhold('burning')\nburned()")
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0])
        self.programs.at("burning")
        self.assertEqual(self.server.call("/api/job/cancel", "POST", {}), (200, {"job": job, "cancelling": True}))
        done = self.ended(self.server, job)
        e = done["events"][-1]
        self.assertEqual((done["ok"], done["cancelled"], e["event"], e["cancelled"], e["problem"], e["message"]),
                         (False, True, "error", True, "burn_stopped", STOPPED))
        self.assertFalse(runs(self.burner()))
        code, r = self.server.call("/api/job/cancel", "POST", {})
        self.assertEqual((code, "nothing is running" in r["error"]), (422, True))
        # (and the next burn is as ever)
        self.writes("burned()")
        self.assertTrue(self.ended(self.server, self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0]))["ok"])

    def test_the_next_copy_waits_for_a_blank_disc(self):
        """The next copy: tried until a blank disc is in, said as waiting, then as burning; Cancel ends the waiting."""
        self.writes(no_disc("n < 3") + "hold('in')\nburned()")
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0], wait_blank=True, copies=1, target=2)
        self.said(self.server, job, event="step", step="wait_disc")
        self.programs.at("in")
        # (a burn that goes on is a burn, not a wait: said after eight seconds of it)
        until(lambda: [e["step"] for e in self.job(self.server, job)["events"] if e["event"] == "step"] == ["burn", "wait_disc", "burn"])
        self.programs.go("in")
        done = self.ended(self.server, job)
        self.assertEqual((done["ok"], len(self.burns())), (True, 3))
        self.writes(no_disc())
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0], wait_blank=True)
        self.said(self.server, job, event="step", step="wait_disc")
        self.assertEqual(self.server.call("/api/job/cancel", "POST", {})[0], 200)
        done = self.ended(self.server, job)
        self.assertEqual((done["cancelled"], done["events"][-1]["message"], done["events"][-1].get("problem")), (True, "Stopped", None))

    def test_at_a_time_of_day(self):
        """A burn for later: it waits, says until when, and leaves the disc alone; Cancel ends it."""
        at = time.strftime("%H:%M", time.localtime(time.time() - 120))          # (gone by: tomorrow's)
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0], at=at)
        step = self.said(self.server, job, event="step")
        self.assertEqual((step["step"], step["item"], step["message"]), ("wait", at, f"Waiting until {at}"))
        self.assertEqual(self.server.call("/api/job/cancel", "POST", {})[0], 200)
        done = self.ended(self.server, job)
        self.assertEqual((done["cancelled"], done["events"][-1]["message"], self.programs.calls(WRITER)), (True, "Stopped", []))

    def test_the_mac_stays_awake(self):
        """While a job runs a Mac does not go to sleep, and may again when it is over."""
        self.programs.put("caffeinate", "hold('awake')")
        self.writes("hold('burning')\nburned()")
        job = self.burn(self.server, "output/MY_DISC.iso", device=DRIVES[0])
        self.programs.at("burning")
        if MAC:
            self.programs.at("awake")
            self.assertEqual(self.programs.calls("caffeinate"), [["-i", "-w", str(self.server.engine.proc.pid)]])
            self.assertTrue(runs(self.programs.pid("caffeinate")))
        self.programs.go("burning")
        self.assertTrue(self.ended(self.server, job)["ok"])
        if MAC:
            until(lambda: not runs(self.programs.pid("caffeinate")))
        self.assertEqual(len(self.programs.calls("caffeinate")), int(MAC))


class TestPage(Burning):
    """File > Burn a finished disc, as people use it. The images are stand-ins: taken for whole, and not tried first (§496)."""

    def setUp(self):
        super().setUp()
        self.dir = self.folder()
        self.server = self.serve(self.dir)
        self.server.call("/api/new", "POST", {"sample": True})
        self.dvd, self.bd = self.images(os.path.join(self.dir, "output"))

    @contextlib.contextmanager
    def app(self):
        """The page of a computer with two writers, and what it asked in a question of the browser's."""
        with self.page(self.server) as page:
            asked = []
            page.on("dialog", lambda d: asked.append(d.message))
            if not MAC:
                # (Linux finds its writers in /sys, where a test can put none)
                page.route("**/api/drives", lambda route: route.fulfill(json={
                    "drives": [{"device": d, "name": f"Writer {n}"} for n, d in enumerate(DRIVES, 1)]}))
            page.route("**/api/reopen_disc?*", self.whole)
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for()
            page.evaluate("store.set('try_disc', false)")
            yield page, asked

    @staticmethod
    def whole(route):
        said = route.fetch()
        route.fulfill(response=said, json={**said.json(), "complete": True, "bad": None})

    def choose(self, page, path):
        """The burn dialog on this image, and the second writer chosen."""
        page.evaluate("(path) => burnImageRun({ path, bytes: 2048, kind: 'dvd' })", path)
        self.writer(page, DRIVES[1])

    @staticmethod
    def writer(page, device):
        page.locator(f"#bi-device-pick option[value='{device}']").wait_for(state="attached")
        page.select_option("#bi-device-pick", device)

    def test_a_copy_and_another(self):
        """From the menu to the third copy, one of them failed: what is said at each, and what the writer was asked."""
        with self.app() as (page, asked):
            page.click("#menubar > button:has-text('File')")
            page.click(".popup button:has-text('Burn a finished disc…')")
            page.locator("#fb-list [data-iso='MY_DISC.iso']").wait_for()
            self.assertEqual((page.input_value("#fb-path"), page.is_disabled("#fb-ok")), (os.path.dirname(self.dvd), True))
            page.click("#fb-list [data-iso='MY_DISC_BD.iso']")
            page.locator("#bi-info", has_text="Blu-ray").wait_for()
            page.click("#fb-list [data-iso='MY_DISC.iso']")
            page.locator("#bi-info", has_text="DVD-Video").wait_for()
            page.click("#fb-ok")
            page.locator("#bi-path", has_text="MY_DISC.iso").wait_for()
            self.writer(page, DRIVES[1])
            self.writes("progress(0.42)\nhold('writing')\nburned()")
            page.click("#bi-go:has-text('Burn')")
            page.locator("#bi-state", has_text="42%").wait_for()
            if not MAC:
                self.assertIn("Writing at 4× · buffer 100 % · drive buffer 38 %", page.inner_text("#bi-detail"))
            self.programs.go("writing")
            page.locator("#bi-state", has_text="1 copy burned").wait_for()
            self.assertEqual(page.locator("#bi-verified", has_text="read the whole disc back").count(), int(MAC))
            page.click("#bi-go:has-text('Burn another copy')")
            page.locator("#bi-state", has_text="2 copies burned").wait_for()
            self.assertEqual((len(asked), self.burns()), (1, 2 * [(self.dvd, DRIVES[1], None, False)]))
            self.assertIn("Insert a blank disc", asked[0])
            # one that fails: why, the copies burned still counted, and Try again
            self.writes(no_disc())
            page.click("#bi-go")
            page.locator("#bi-hint", has_text="no blank disc in the writer").wait_for()
            self.assertIn("no media mounted", page.inner_text("#bi-error"))
            self.assertEqual(page.inner_text("#bi-state"), "✓ 2 copies burned")
            self.writes("burned()")
            page.click("#bi-go:has-text('Try again')")
            page.locator("#bi-state", has_text="3 copies burned").wait_for()
            self.assertEqual((page.locator("#bi-error").count(), len(asked), len(self.burns())), (0, 3, 4))
            page.keyboard.press("Escape")
            page.evaluate("window.oncemoreCommand('language')")
            page.click("#menubar > button:has-text('ファイル')")
            page.locator(".popup button:has-text('完成したディスクを書き込む…')").wait_for()

    def test_the_report_arrives_while_typing_the_copy_count(self):
        """A late disc check must not change how many discs are written (#492)."""
        with self.app() as (page, _):
            held = []
            page.route("**/api/try?*", lambda route: held.append(route))
            self.choose(page, self.dvd)
            page.check("#bi-auto")
            # Only input has fired when the report redraws the dialog.
            page.eval_on_selector("#bi-at", """e => {
                e.value = '14:27'; e.dispatchEvent(new Event('input', {bubbles: true}));
            }""")
            page.fill("#bi-copies", "3")
            self.assertEqual(len(held), 1)
            held[0].continue_()
            page.locator("#try-note").wait_for()
            self.assertEqual(page.input_value("#bi-copies"), "3")
            self.assertEqual(page.input_value("#bi-at"), "14:27")
            self.assertEqual(page.evaluate("document.activeElement.id"), "bi-copies")
            page.unroute("**/api/try?*")
            page.fill("#bi-at", "")
            page.click("#bi-go")
            page.locator("#bi-state", has_text="3 copies burned").wait_for()
            self.assertEqual(len(self.burns()), 3)

    def test_what_can_be_asked(self):
        """A test write; the next copies by themselves; two writers at once, one of them stopped."""
        with self.app() as (page, asked):
            self.choose(page, self.dvd)
            page.check("#bi-test")
            page.locator("#bi-test-hint", has_text="DVD-R").wait_for()
            page.click("#bi-go")
            if MAC:
                page.locator("#bi-tested", has_text="the disc is still blank").wait_for()
                self.assertEqual((page.locator("#bi-state").count(), self.burns()), (0, [(self.dvd, DRIVES[1], None, True)]))
            else:
                page.locator("#bi-error", has_text="A test write needs a Mac").wait_for()
                self.assertEqual(self.burns(), [])
            page.uncheck("#bi-test")
            # the next copy by itself: it waits until the disc is changed, and nothing is asked
            self.programs.forget(WRITER)
            self.writes(no_disc("n == 2") + "burned()")
            page.check("#bi-auto")
            page.fill("#bi-copies", "3")
            page.locator("#bi-copies").dispatch_event("change")
            before = len(asked)
            page.click("#bi-go")
            page.locator("#bi-state", has_text="Waiting for a blank disc").wait_for()
            page.locator("#bi-state", has_text="3 copies burned").wait_for()
            self.assertEqual((len(asked) - before, len(self.burns())), (int(not MAC), 4))      # (after an error a new disc is asked for)
            page.uncheck("#bi-auto")
            # two writers, each with its lane
            self.programs.forget(WRITER)
            self.writes(f"hold('one' if device == {DRIVES[0]!r} else 'two')\nburned()")
            page.check(f".bi-also[value='{DRIVES[0]}']")
            page.click("#bi-go")
            self.programs.at("one")
            self.programs.at("two")
            page.locator(".bi-lane[data-lane='0'] .bi-cancel").wait_for()
            page.click(".bi-lane[data-lane='1'] .bi-cancel")
            page.click("#job-ask-yes")
            page.locator(".bi-lane[data-lane='1'] .result-err", has_text="Stopped").wait_for()
            self.assertEqual((page.locator(".bi-lane[data-lane='0'] .bi-cancel").count(), runs(self.burner(DRIVES[1])), runs(self.burner(DRIVES[0]))),
                             (1, True, False))
            self.programs.go("two")
            page.locator(".bi-lane[data-lane='0'] .bi-lane-state", has_text="4 copies burned").wait_for()

    def test_the_page_opened_again_while_it_burns(self):
        """The page comes back to the burn with the copies it had burned, and goes on to those still wanted."""
        with self.app() as (page, _):
            self.choose(page, self.dvd)
            for n, said in ((1, "1 copy burned"), (2, "2 copies burned")):
                page.click("#bi-go")
                page.locator("#bi-state", has_text=said).wait_for()
            self.writes("hold(f'copy{n}')\nburned()")
            page.check("#bi-auto")
            page.fill("#bi-copies", "2")
            page.locator("#bi-copies").dispatch_event("change")
            page.click("#bi-go")
            self.programs.at("copy3")
            page.reload()
            page.locator("#bi-path", has_text="MY_DISC.iso").wait_for()
            self.assertIn("DVD-Video", page.inner_text("#bi-kind"))
            self.programs.go("copy3")
            self.programs.at("copy4")
            self.programs.go("copy4")
            page.locator("#bi-state", has_text="4 copies burned").wait_for()
            self.assertEqual(self.burns(), 4 * [(self.dvd, DRIVES[1], None, False)])
            # the image cannot be read when it comes back: nothing is made up of it, and the count goes on
            page.uncheck("#bi-auto")
            page.click("#bi-go")
            self.programs.at("copy5")
            page.route("**/api/disc_image?*", lambda route: route.fulfill(status=404, json={"error": "gone"}))
            page.reload()
            page.locator("#bi-path", has_text="MY_DISC.iso").wait_for()
            self.assertEqual(page.inner_text("#bi-kind"), "Disc image")
            self.programs.go("copy5")
            page.locator("#bi-state", has_text="5 copies burned").wait_for()


if __name__ == "__main__":
    unittest.main()
