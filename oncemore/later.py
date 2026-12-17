"""Starting a job later: at a time of day, or when a blank disc is in
(DECISIONS §233).

A job that starts later waits inside itself: it is the one job running, a
Cancel (or Ctrl-C) stops the wait, and in the app the Mac is kept awake
while it waits, as for any job (§187). Nothing is kept anywhere: the app (or
the command line) has to stay open until then.
"""

import datetime
import re
import time

from .errors import OncemoreError
from .tools import check_cancelled

TICK = 0.5          # how often a wait looks whether it was stopped (seconds)


def parse_at(text, now=None):
    """The next time the clock says `text` ("HH:MM", 24-hour): today, or
    tomorrow when that time has gone by. None for no time ("" or None)."""
    if text in (None, ""):
        return None
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(text))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise OncemoreError(f"a start time is HH:MM (24-hour), not {text!r}",
                            code="start_at", params={"at": str(text)})
    now = now or datetime.datetime.now()
    when = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    if when <= now:
        when += datetime.timedelta(days=1)
    return when


def pause(seconds, clock=time.time, sleep=time.sleep):
    """Sleep `seconds`, stopping (Cancelled) as soon as the job is stopped."""
    end = clock() + seconds
    while True:
        check_cancelled()
        left = end - clock()
        if left <= 0:
            return
        sleep(min(TICK, left))


def wait_until(when, rep, clock=time.time, sleep=time.sleep):
    """Wait for `when` (a datetime from parse_at; None: not at all), said as
    the step "wait" with the time as its item."""
    if when is None:
        return
    hhmm = when.strftime("%H:%M")
    rep.step("wait", f"Waiting until {hhmm}", item=hhmm)
    pause(max(0.0, when.timestamp() - clock()), clock=clock, sleep=sleep)
