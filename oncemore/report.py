"""Progress reporting: human-readable lines on stderr, or JSON Lines on stdout.

JSON mode emits one object per line. Every object has an "event" key:

  {"event": "log", "level": "info|warn", "message": "..."}
  {"event": "step", "step": "encode", "item": "t1", "message": "..."}
  {"event": "progress", "step": "encode", "item": "t1", "fraction": 0.42}
  {"event": "work", "step": "encode", "items": {"t1": 120.0}}
                                  (what is to be encoded, seconds per item: the
                                  weights of the whole job's estimate)
  {"event": "result", "ok": true, ...}          (always the last line)
  {"event": "error", "ok": false, "message": ..., "hint": ..., ...}
"""

import json
import sys
import time

from .tools import check_cancelled


class Reporter:
    def __init__(self, json_mode=False, verbose=False, out=None, err=None):
        self.json_mode = json_mode
        self.verbose = verbose
        self.out = out or sys.stdout
        self.err = err or sys.stderr
        self._last_progress = {}

    def _emit(self, obj):
        self.out.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.out.flush()

    def info(self, message):
        if self.json_mode:
            self._emit({"event": "log", "level": "info", "message": message})
        else:
            print(message, file=self.err, flush=True)

    def debug(self, message):
        if not self.verbose:
            return
        if self.json_mode:
            self._emit({"event": "log", "level": "debug", "message": message})
        else:
            print("  " + message, file=self.err, flush=True)

    def warn(self, message):
        if self.json_mode:
            self._emit({"event": "log", "level": "warn", "message": message})
        else:
            print(f"warning: {message}", file=self.err, flush=True)

    def step(self, step, message, item=None):
        check_cancelled()          # (a stopped job ends here: DECISIONS §188)
        if self.json_mode:
            d = {"event": "step", "step": step, "message": message}
            if item is not None:
                d["item"] = item
            self._emit(d)
        else:
            print(f"==> {message}", file=self.err, flush=True)

    def work(self, step, items):
        """What the job is going to do in `step`: {item: seconds}, the
        weights of its estimate of the time left (JSON only)."""
        if self.json_mode and items:
            self._emit({"event": "work", "step": step,
                        "items": {k: round(float(v), 3) for k, v in items.items()}})

    def progress(self, step, fraction, item=None, detail=None):
        """`detail`: what else the step said of its progress (a burn's
        speed and buffers, DECISIONS §257), carried in the JSON event."""
        check_cancelled()
        fraction = max(0.0, min(1.0, fraction))
        key = (step, item)
        now = time.monotonic()
        last = self._last_progress.get(key)
        # throttle: at most ~4 updates/s, always report completion
        if last and fraction < 1.0 and now - last[0] < 0.25:
            return
        if last and abs(last[1] - fraction) < 1e-9:
            return
        self._last_progress[key] = (now, fraction)
        if self.json_mode:
            d = {"event": "progress", "step": step, "fraction": round(fraction, 4)}
            if item is not None:
                d["item"] = item
            if detail:
                d["detail"] = detail
            self._emit(d)
        elif self.err.isatty():
            label = f"{step} {item}" if item else step
            end = "\n" if fraction >= 1.0 else ""
            print(f"\r    {label}: {fraction * 100:5.1f}%", end=end, file=self.err, flush=True)

    def result(self, data, human=None):
        """Final output. `human` is the text printed in non-JSON mode."""
        if self.json_mode:
            d = {"event": "result", "ok": True}
            d.update(data)
            self._emit(d)
        elif human is not None:
            print(human, file=self.out, flush=True)

    def error(self, message, hint=None, **extra):
        if self.json_mode:
            d = {"event": "error", "ok": False, "message": message}
            if hint:
                d["hint"] = hint
            d.update(extra)
            self._emit(d)
        else:
            print(f"error: {message}", file=self.err, flush=True)
            for k, v in extra.items():
                if k == "issues":
                    for issue in v:
                        print(f"  - {issue['path']}: {issue['message']}" if issue.get("path")
                              else f"  - {issue['message']}", file=self.err)
                elif k == "output" and v:
                    print("---- tool output (tail) ----", file=self.err)
                    print(v, file=self.err)
                    print("----------------------------", file=self.err)
                elif k == "log" and v:
                    print(f"full log: {v}", file=self.err)
            if hint:
                print(hint, file=self.err, flush=True)


class Eta:
    """The time a job has left, from how far it has got (0..1) and how long
    that took (DECISIONS §188). Nothing is said until the estimate can be
    trusted: MIN_FRACTION of the work done or MIN_SECONDS of it gone by (and
    some progress made). Then each new reading moves the estimate only part
    of the way (SMOOTH) and never by more than MAX_STEP of it at once, while
    between readings it counts down with the clock."""

    MIN_FRACTION = 0.05
    MIN_SECONDS = 20.0
    SMOOTH = 0.25
    MAX_STEP = 0.2

    def __init__(self):
        self.start = None         # (the time of the first reading: work began)
        self.value = None         # (seconds left, at self.at)
        self.at = None

    def update(self, now, fraction):
        if self.start is None:
            self.start = now
            return
        spent = now - self.start
        if fraction <= 0.0 or (fraction < self.MIN_FRACTION and spent < self.MIN_SECONDS):
            return
        if fraction >= 1.0:
            self.value, self.at = 0.0, now
            return
        raw = spent * (1.0 - fraction) / fraction
        if self.value is None:
            self.value, self.at = raw, now
            return
        guess = max(0.0, self.value - (now - self.at))
        new = guess + self.SMOOTH * (raw - guess)
        room = self.MAX_STEP * max(guess, 30.0)
        self.value = min(guess + room, max(guess - room, new))
        self.at = now

    def remaining(self, now):
        """Seconds left, or None while there is no estimate to show."""
        if self.value is None:
            return None
        return max(0.0, self.value - (now - self.at))

