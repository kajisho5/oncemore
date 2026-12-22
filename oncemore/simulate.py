"""A disc simulator: what a DVD player does with the project, key by key,
without encoding anything.

It follows the same rules as the navigation commands `author.py` writes
(registers, the root-menu dispatcher, play all, playlists, remembered
buttons, the Menu and Title keys), so pressing keys here gives the same
menus, highlighted buttons, titles and chapters as a player running the
built disc. tests/test_e2e.py checks that against libdvdnav on real discs.

The state is a plain dict (JSON-ready, so the app can keep it between
requests):

  domain      "menu" | "title" | "stopped"
  menu        menu id (domain "menu")
  button      highlighted button, 1-based (the player's SPRM 8; it is kept
              when a menu does not set it, as players do)
  title       title id, chapter (domain "title")
  audio       audio stream, 1-based; subtitle: 0 = off, else the stream
  angle       the angle register (SPRM 3), 1-based: a title with angles
              plays that one if it has it, else its first; the Angle key
              (domain "title") steps through the title's angles
  playall     play-all flag (g2); playlist / item_end: playlist state (g0 / g12)
  menu_key    menu the Menu key opens during the current title (g3)
  remember    {menu id: last button used} for menus that remember it
  loops       times the current menu has played (g4)
  last_menu   menu shown last (for `lastmenu` end actions), None before any
  override    end action replacing the playing title's own (a button's
              `override`), None when there is none
  resume      {"title", "chapter", "button", "time"} the Menu / Title key left, for resume
              buttons (the player's resume information; None once the
              title ended, as the resume flag register says)
  vars        {variable: value} of the project's scripts (0 until set)
  player      optional {"<n>": value}: the player's own system parameters
              a script reads (s0 menu language, s16 audio language, s20
              region, …), as the person trying the disc sets them
  time        seconds into the title (domain "title"): the start of its
              chapter, or where the key seek:<seconds> put it; the buttons
              over the title shown then answer the arrow keys, Enter and
              the number keys
  log         what happened on the last key, for the app to show
"""

import json
import math
import os

from . import author, navigation, navscript
from .project import parse_action

KEYS = ("up", "down", "left", "right", "enter", "menu", "title", "next", "prev",
        "play", "end", "timeout", "seek", "return", "angle")


# dvdinfo sprm.html's defaults for the player's language preferences
PLAYER_DEFAULTS = {16: 0xFFFF, 17: 0, 18: 0xFFFF, 19: 0}


class SimError(ValueError):
    pass


class Simulator:
    def __init__(self, project, layouts=None):
        """`layouts`: {menu id: [{"id", "rect", "nav", "auto", "action"}]} from
        MenuBuilder.layout. Without it buttons are laid out in a column in
        project order (enough for tests of the logic)."""
        self.p = project
        self.layouts = layouts or {}
        self.states = author.playlist_states(project) if project.playlists else []

    # -- helpers ---------------------------------------------------------------
    def menu(self, mid):
        m = self.p.menu(mid)
        if m is None:
            raise SimError(f"no menu {mid!r}")
        return m

    def buttons(self, m):
        if m.id in self.layouts:
            return self.layouts[m.id]
        rects = [(0, 40 * k, 100, 40 * k + 30) for k in range(len(m.buttons))]
        nav = navigation.compute([(b.id, r, b.nav) for b, r in zip(m.buttons, rects)])
        return [{"id": b.id, "rect": r, "nav": nav[b.id], "auto": b.auto_activate,
                 "action": b.action} for b, r in zip(m.buttons, rects)]

    def root(self):
        return self.p.menus[0] if self.p.menus else None

    @staticmethod
    def note(s, text):
        s["log"].append(text)

    @staticmethod
    def _pick(geoms, arg):
        """select:<id or number>: the place (from 1) of that button here."""
        ids = [g["id"] for g in geoms]
        if arg in ids:
            return ids.index(arg) + 1
        # (isdecimal, not isdigit: "²" is a digit int() does not read; §401)
        if arg.isdecimal() and 1 <= int(arg) <= len(ids):
            return int(arg)
        raise SimError(f"select:{arg}: no such button here ({', '.join(ids) or 'none'})")

    # -- start -----------------------------------------------------------------
    def start(self):
        s = {"domain": "stopped", "menu": None, "button": 1, "title": None, "chapter": 0,
             "audio": 1, "subtitle": 0, "angle": 1, "playall": 0, "playlist": 0, "item_end": 0,
             "menu_key": None, "remember": {}, "loops": 0, "resume": None, "override": None, "last_menu": None,
             "time": 0.0, "vars": {}, "log": []}
        sub = author.default_subtitle(self.p)
        if sub is not None:
            s["subtitle"] = sub + 1
        aud = author.default_audio(self.p)
        if aud is not None:
            s["audio"] = aud + 1
        kind, target, num = parse_action(self.p.disc.first_play)
        self.note(s, f"first play: {self.p.disc.first_play}")
        if kind == "menu":
            self.via_root(s, target, num)
        elif kind == "playlist":
            self.playlist_start(s, target)
        elif kind == "playall":
            s["playall"] = 1
            self.play(s, self.p.titles[0].id)
        else:
            self.play(s, target)
        return s

    # -- moving around -----------------------------------------------------------
    def enter_menu(self, s, mid, button=None):
        """Show menu `mid`; `button`: the one a link highlights there."""
        m = self.menu(mid)
        s.update(domain="menu", menu=m.id, title=None, chapter=0, loops=0, last_menu=m.id)
        n = len(m.buttons)
        ids = [b.id for b in m.buttons]
        default = ids.index(m.default_button) + 1 if m.default_button else 1
        if author.button_reg(m):
            s["button"] = s["remember"].get(m.id) or default
        elif m.default_button or m.id in self.p.entry_buttons:
            s["button"] = default          # (a linked menu's pre always sets one)
        elif author.first_button_on_entry(self.p, m):
            s["button"] = 1
        elif not 1 <= s["button"] <= n:
            s["button"] = 1
        if button:
            s["button"] = ids.index(button) + 1
        self.note(s, f"menu {m.id}")

    def via_root(self, s, mid, button=None):
        """g1 = menu; call the root menu, whose pre-commands dispatch."""
        s["menu_key"] = None             # the root menu's pre clears g3
        self.enter_menu(s, mid, button)

    def play(self, s, tid, chapter=1):
        t = self.p.title(tid)
        if t is None:
            raise SimError(f"no title {tid!r}")
        s.update(domain="title", menu=None, title=t.id, chapter=chapter, loops=0,
                 time=t.chapters[chapter - 1] if chapter <= len(t.chapters) else 0.0)
        if self.p.uses_remote_menu:
            s["menu_key"] = t.remote_menu or self.root().id
        if t.buttons:
            s["button"] = 1                  # (its pre: button = 1, as dvdauthor writes it)
        self.note(s, f"title {t.id} chapter {chapter}")

    def stop(self, s):
        s.update(domain="stopped", menu=None, title=None, chapter=0)
        self.note(s, "stop")

    def single(self, s):
        s["override"] = None
        if self.p.uses_playall:
            s["playall"] = 0
        if self.p.uses_playlists:
            s["playlist"] = s["item_end"] = 0

    def playlist_start(self, s, pid):
        state, _, _, item = next(x for x in self.states if x[1].id == pid)
        s["override"] = None
        if self.p.uses_playall:
            s["playall"] = 0
        s["playlist"], s["item_end"] = state, item.last or 0
        self.play(s, item.title_id, item.first)

    def script(self, s, sid, play):
        """Run script `sid`, its plays done by `play(action)`; the player's
        registers as the disc keeps them (audio stream from 0, subtitle
        stream from 0 plus 64 when shown, button number * 1024)."""
        def get(name):
            if name == "audio":
                return s["audio"] - 1
            if name == "subtitle":
                return 64 + s["subtitle"] - 1 if s["subtitle"] else 0
            if name == "button":
                return s["button"] * 1024
            return s.get("angle", 1)

        def put(name, v):
            if name == "audio":
                s["audio"] = v + 1
            elif name == "subtitle":
                s["subtitle"] = (v & 63) + 1 if v & 64 else 0
            elif name == "button":
                s["button"] = v // 1024
            else:
                s["angle"] = v
            self.note(s, f"{name} = {v}")

        def param(n):
            # the stream, angle and button registers as above; the player's
            # preferences from the state's "player" ({"16": 0x6A61, …}), else
            # dvdinfo's default where it gives one (sprm.html: 0xFFFF for the
            # preferred audio and sub-picture languages, 0 for their
            # extensions); what the rest hold is the player's own
            if n in (1, 2, 3, 8):
                return get({1: "audio", 2: "subtitle", 3: "angle", 8: "button"}[n])
            player = s.get("player") or {}
            if str(n) in player:
                return int(player[str(n)])
            if n in PLAYER_DEFAULTS:
                return PLAYER_DEFAULTS[n]
            raise SimError(f"script {sid}: s{n} ({navscript.SPRM_NAMES[n]}) is the player's "
                           "own; the simulator does not know it (set it in the state's player)")

        self.note(s, f"script {sid}")
        s.setdefault("vars", {})
        try:
            navscript.run(self.p.scripts[sid], {"vars": s["vars"], "get": get, "set": put,
                                                "param": param, "play": play})
        except navscript.ScriptError as e:
            raise SimError(f"script {sid}: {e}")

    def menu_command(self, s, action):
        """A button or a menu time-out (menu domain)."""
        kind, target, num = parse_action(action)
        if kind == "commands":
            self.script(s, target, lambda a: self.menu_command(s, a))
        elif kind == "menu":
            self.enter_menu(s, target, num)
        elif kind == "playlist":
            self.playlist_start(s, target)
        elif kind == "playall":
            if self.p.uses_playlists:
                s["playlist"] = s["item_end"] = 0
            s["playall"] = 1
            s["override"] = None
            self.play(s, self.p.titles[0].id)
        elif kind == "title":
            self.single(s)
            self.play(s, target)
        elif kind == "resume":
            r = s.get("resume")
            if r:
                # the player's resume: no <pre>, so the Menu key target the
                # root menu cleared stays cleared; the button register (SPRM 8)
                # comes back as it was
                s.update(domain="title", menu=None, title=r["title"], chapter=r["chapter"],
                         button=r["button"], loops=0, time=r.get("time") or 0.0)
                self.note(s, f"resume title {r['title']} chapter {r['chapter']}")
            else:
                self.single(s)
                self.play(s, self.p.titles[0].id)
        elif kind == "chapter":
            self.single(s)
            self.play(s, target, num)
        elif kind == "audio":
            s["audio"] = num
            self.note(s, f"audio {num}")
        elif kind == "subtitle":
            s["subtitle"] = num
            self.note(s, f"subtitle {'off' if not num else num}")
        elif kind == "angle":
            s["angle"] = num
            self.note(s, f"angle {num}")
        else:
            self.stop(s)

    def end_command(self, s, action):
        """A title's or playlist's end action (title domain)."""
        kind, target, num = parse_action(action)
        if kind == "commands":
            self.script(s, target, lambda a: self.end_command(s, a))
        elif kind == "audio":                       # (in a script)
            s["audio"] = num
            self.note(s, f"audio {num}")
        elif kind == "subtitle":
            s["subtitle"] = num
            self.note(s, f"subtitle {'off' if not num else num}")
        elif kind == "angle":
            s["angle"] = num
            self.note(s, f"angle {num}")
        elif kind == "menu":
            self.via_root(s, target, num)
        elif kind == "lastmenu":
            # g1 = the last menu; 0 before any: the root's dispatcher then takes
            # the Menu-key target (g3) or stays on the first menu
            key = s["menu_key"] if self.p.uses_remote_menu else None
            self.via_root(s, s["last_menu"] or key or self.root().id)
        elif kind == "title":
            self.play(s, target)
        elif kind == "chapter":
            self.play(s, target, num)
        elif kind == "playlist":
            self.playlist_start(s, target)
        elif kind == "playall":
            s["playall"] = 1
            self.play(s, self.p.titles[0].id)
        else:
            self.stop(s)

    def post(self, s):
        """The title has ended: playlist, then play all, then its end action."""
        t = self.p.title(s["title"])
        s["resume"] = None
        if s.get("override"):
            action, s["override"] = s["override"], None
            self.note(s, f"override: {action}")
            self.end_command(s, action)
            return
        for state, pl, i, it in self.states:
            if it.title_id != t.id or s["playlist"] != state:
                continue
            if i + 1 < len(pl.items):
                nxt = pl.items[i + 1]
                s["playlist"], s["item_end"] = state + 1, nxt.last or 0
                self.play(s, nxt.title_id, nxt.first)
            else:
                s["playlist"] = s["item_end"] = 0
                self.end_command(s, pl.end_action)
            return
        if self.p.uses_playall:
            nxt = self.p.playall_next(t)
            if nxt is None:
                s["playall"] = 0
            elif s["playall"] == 1:
                self.play(s, nxt.id)
                return
        self.end_command(s, t.end_action)

    def title_key(self, s):
        """The VMGM title menu: the remote's Title / Top Menu key."""
        if self.p.uses_remote_menu:
            s["menu_key"] = None
        tk = self.p.disc.title_key
        kind, target, num = parse_action(tk) if tk else ("menu", self.root().id, None)
        if kind == "playlist":
            self.playlist_start(s, target)
        elif kind in ("title", "playall"):
            s["override"] = None
            if self.p.uses_playlists:
                s["playlist"] = s["item_end"] = 0
            if self.p.uses_playall:
                s["playall"] = 1 if kind == "playall" else 0
            self.play(s, self.p.titles[0].id if kind == "playall" else target)
        else:
            self.via_root(s, target, num)

    # -- keys ------------------------------------------------------------------
    def press(self, s, key):
        """Apply one remote key to state `s` (changed in place and returned)."""
        s["log"] = []
        if key.startswith("select:"):
            key, arg = "select", key[7:]
        elif key == "seek":
            # (a seek says where to: without it there is nothing to do; §401)
            raise SimError("seek: say where, as seek:<seconds into the title> (seek:90)")
        elif key.startswith("seek:"):
            try:
                arg = float(key[5:])
            except ValueError:
                arg = None
            if arg is None or not math.isfinite(arg):
                # (nan and inf read as numbers, but are no place in a title; §401)
                raise SimError(f"{key}: seconds into the title")
            key = "seek"
        elif key.isdigit() or key.startswith("number:"):
            # number keys: the button with that number (its place plus the
            # menu's offset), selected and run (a DVD player's "select and
            # activate"; a Blu-ray player only selects it, unless it runs on
            # selection)
            try:
                key, arg = "number", int(key.split(":")[-1])
            except ValueError:
                raise SimError(f"{key}: a button number")
        elif key not in KEYS:
            raise SimError(f"unknown key {key!r}")
        if s["domain"] == "stopped":
            return s
        # a key the title or menu turns off (prohibit) does nothing
        here = self.p.title(s["title"]) if s["domain"] == "title" else self.menu(s["menu"])
        if key in ("menu", "title", "next", "prev") and key in (here.prohibit or ()):
            self.note(s, f"{key} not allowed here")
            return s
        if s["domain"] == "title" and key in ("menu", "title") and self.p.menus:
            s["resume"] = {"title": s["title"], "chapter": s["chapter"], "button": s["button"],
                           "time": s["time"]}
        if key == "title":
            if self.p.menus:
                self.title_key(s)
            return s
        if s["domain"] == "menu":
            m = self.menu(s["menu"])
            geoms = self.buttons(m)
            if key in navigation.DIRECTIONS and geoms:
                cur = geoms[s["button"] - 1]
                ids = [g["id"] for g in geoms]
                s["button"] = ids.index(cur["nav"][key]) + 1
                if geoms[s["button"] - 1]["auto"] and s["button"] != ids.index(cur["id"]) + 1:
                    self.activate(s, m, geoms)
            elif key == "select":
                s["button"] = self._pick(geoms, arg)
            elif key == "number":
                n = arg - m.button_offset
                if 1 <= n <= len(geoms):
                    s["button"] = n
                    self.activate(s, m, geoms)
                else:
                    self.note(s, f"no button {arg} here")
            elif key == "enter" and geoms:
                self.activate(s, m, geoms)
            elif key == "timeout" and m.loop is not None:
                self.note(s, f"menu {m.id} timed out")
                self.menu_command(s, m.end_action)
            elif key == "menu":
                self.via_root(s, self.root().id)
            elif key == "return":
                # (the menu's GoUp: straight to the menu it names, §213)
                if m.return_to:
                    self.note(s, f"return to menu {m.return_to}")
                    self.enter_menu(s, m.return_to)
                else:
                    self.note(s, "return does nothing here")
            elif key == "angle":
                self.note(s, "no angles here")       # (a menu has one angle)
            return s
        # title domain
        t = self.p.title(s["title"])
        n = len(t.chapters)
        shown = self.title_buttons(t, s["time"])
        if key in navigation.DIRECTIONS + ("select", "number", "enter") and not shown:
            return s
        if key in navigation.DIRECTIONS:
            ids = [g["id"] for g in shown]
            cur = shown[min(s["button"], len(shown)) - 1]
            s["button"] = ids.index(cur["nav"][key]) + 1
        elif key == "select":
            s["button"] = self._pick(shown, arg)
        elif key == "number":
            if 1 <= arg <= len(shown):
                s["button"] = arg
                self.title_button(s, t, shown)
            else:
                self.note(s, f"no button {arg} here")
        elif key == "enter":
            self.title_button(s, t, shown)
        elif key == "seek":
            s["time"] = max(0.0, arg)
            s["chapter"] = max(k for k, c in enumerate(t.chapters, 1) if c <= s["time"])
            self.note(s, f"at {s['time']:.1f} s, chapter {s['chapter']}")
        elif key == "menu" and self.p.menus:
            target = s["menu_key"] if self.p.uses_remote_menu else None
            self.via_root(s, target or self.root().id)
        elif key == "next":
            if s["chapter"] < n:
                s["chapter"] += 1
                s["time"] = t.chapters[s["chapter"] - 1]
                self.note(s, f"chapter {s['chapter']}")
            else:
                self.post(s)
        elif key == "prev":
            s["chapter"] = max(1, s["chapter"] - 1)
            s["time"] = t.chapters[s["chapter"] - 1]
            self.note(s, f"chapter {s['chapter']}")
        elif key == "angle":
            n = 1 + len(t.angles)
            if n == 1:
                self.note(s, "no angles here")
            else:
                s["angle"] = self.angle(s, t) % n + 1
                self.note(s, f"angle {s['angle']} of {n}")
        elif key == "play":
            self.play_chapter(s, t)
        elif key == "end":
            self.play_to_end(s, t)
        return s

    def play_to_end(self, s, t):
        """The End key: play on until another title or a menu is reached.
        A title whose end leads back to itself (its end action plays it
        again, or a script does) would play on for ever on a player: the
        first time it starts again from where it started before, with every
        register the same, End stops there and says so (§401)."""
        here, seen = s["title"], set()
        while s["domain"] == "title" and s["title"] == here:
            if self.play_chapter(s, t) and s["domain"] == "title" and s["title"] == here:
                now = json.dumps({k: v for k, v in s.items() if k != "log"}, sort_keys=True,
                                 default=str)
                if now in seen:
                    self.note(s, f"title {here} plays again from chapter {s['chapter']}, as "
                                 "it did before: its end leads back to it, so a player plays "
                                 "it again and again")
                    return
                seen.add(now)

    @staticmethod
    def angle(s, t):
        """The angle title `t` plays: the angle register when the title has
        that many angles, else its first."""
        a = s.get("angle", 1)
        return a if 1 <= a <= 1 + len(t.angles) else 1

    @staticmethod
    def title_buttons(t, time):
        """The buttons over title `t` shown at `time`, as menu layouts are
        given ({"id", "rect", "nav", "action"}), the arrow keys between
        them as titlebuttons writes them."""
        shown = [b for b in t.buttons if b.start <= time and (b.end is None or time < b.end)]
        rects = {b.id: (b.x, b.y, b.x + b.width, b.y + b.height) for b in shown}
        nav = navigation.compute([(b.id, rects[b.id], None) for b in shown])
        return [{"id": b.id, "rect": rects[b.id], "nav": nav[b.id], "action": b.action}
                for b in shown]

    def title_button(self, s, t, shown):
        """Enter on a button over title `t` (its titleset's title domain, as
        author.title_button_command): a stream button switches and the
        title plays on; a link to a menu calls it (the title can be
        resumed, as with the Menu key); others as the title's end."""
        g = shown[min(s["button"], len(shown)) - 1]
        self.note(s, f"button {g['id']} -> {g['action']}")
        self.title_action(s, g["action"])

    def title_action(self, s, action):
        kind, target, num = parse_action(action)
        if kind == "commands":
            self.script(s, target, lambda a: self.title_action(s, a))
        elif kind == "audio":
            s["audio"] = num
            self.note(s, f"audio {num}")
        elif kind == "subtitle":
            s["subtitle"] = num
            self.note(s, f"subtitle {'off' if not num else num}")
        elif kind == "angle":
            s["angle"] = num
            self.note(s, f"angle {num}")
        elif kind in ("title", "chapter"):
            self.single(s)
            self.play(s, target, num if kind == "chapter" else 1)
        elif kind == "playall":
            if self.p.uses_playlists:
                s["playlist"] = s["item_end"] = 0
            s["override"] = None
            s["playall"] = 1
            self.play(s, self.p.titles[0].id)
        else:
            if kind in ("menu", "lastmenu") and self.p.menus:
                s["resume"] = {"title": s["title"], "chapter": s["chapter"], "button": s["button"],
                           "time": s["time"]}
            self.end_command(s, action)

    def play_chapter(self, s, t):
        """Play to the end of the current chapter. True when that ended the
        title (its end, the playlist's next item, ... followed)."""
        k = s["chapter"]
        if k in author.item_end_chapters(self.p, t) and s["item_end"] == k:
            self.post(s)
            return True
        if k >= len(t.chapters):
            self.post(s)
            return True
        s["chapter"] = k + 1
        s["time"] = t.chapters[k]
        self.note(s, f"chapter {k + 1}")
        return False

    def activate(self, s, m, geoms):
        g = geoms[s["button"] - 1]
        self.note(s, f"button {g['id']} -> {g['action']}")
        if author.button_reg(m) and parse_action(g["action"])[0] not in ("audio", "subtitle",
                                                                       "angle"):
            s["remember"][m.id] = s["button"]
        b = next((x for x in m.buttons if x.id == g["id"]), None)
        if b is not None and (b.transition or b.transition_effect):
            # (it plays out by itself, then the button does the rest; one
            # made here is named by its effect: §246)
            self.note(s, f"transition {b.transition_effect or os.path.basename(b.transition)}")
        if b is not None and b.audio:
            s["audio"] = b.audio
        if b is not None and b.subtitle is not None:
            s["subtitle"] = b.subtitle
        self.menu_command(s, g["action"])
        if b is not None and b.override and parse_action(g["action"])[0] in ("title", "chapter"):
            s["override"] = b.override

    def view(self, s):
        """What a viewer sees: (domain, menu id / title number, button / chapter)."""
        if s["domain"] == "menu":
            return ("menu", s["menu"], s["button"])
        if s["domain"] == "title":
            t = self.p.title(s["title"])
            return ("title", t.global_number, s["chapter"])
        return ("stopped", None, None)
