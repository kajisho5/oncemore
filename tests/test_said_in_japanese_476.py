"""Everything the engine says while it checks and builds is in Japanese in a
Japanese app (DECISIONS §476).

The engine says its warnings and the lines of a build's log in English; the
page has the Japanese of each (app.js, SAID_JA). Here every such text is found
in the engine's own source, its values filled in, and shown to the page: one
that comes back in English fails, and so does a warning whose text cannot be
found, so that a new one is never missed.
"""

import ast
import glob
import itertools
import os
import re
import shutil
import tempfile
import unittest

from oncemore import bluray, build, iso
from oncemore._vendor.dvdcc import captions
from tests import test_gui, test_seen_469
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(HERE, "oncemore")

# modules that never speak to the page: the command line and the test discs
NOT_THE_PAGE = {"cli.py", "testdisc.py"}
# functions that give the warnings another one says: their texts count
GIVERS = {
    "build.py": {"source_notes", "_hardware_notes", "_sound_notes", "_lpcm_to_16",
                 "subtitle_fit"},
    "bdmenu.py": {"unsupported"},
}
# where a warning that is no text itself has its text from (found elsewhere here)
FROM = {
    "w": "a loop over a plan's or a project's warnings, or a giver above",
    "text": "project.warn and build.menu_checks' say, called with the text",
}
# a constant of a module
MODULE = {"XORRISO_WARNING": [iso.XORRISO_WARNING]}


def notes():
    """What dvdcc notes of captions it cannot send as written, each kind once."""
    cue = captions.subtitles.Cue
    cues = [cue(1, 2, ["x" * 40]), cue(2.1, 3, ["字幕 " + "12345 " * 40] * 2),
            cue(9, 10, [], image="/pictures/7.png"), cue(12, 13, ["Hello"], vertical=True)]
    return captions.from_cues(cues)[1], {p["kind"] for p in captions.check(cues)}


# said by the Rust engine alone (oncemore 2.0): the text, and where
IN_RUST = {"titles[7]: '7' is not used as it is: 7": ("buildflow.rs", "is not used as it is: ")}
# said with another message inside: that message is its own (an error, §196)
CARRIED = {"7: 7"}


def body_of(module, name):
    """The nodes of a function of a module, and those of the ones inside it."""
    with open(module.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    return list(ast.walk(next(n for n in ast.walk(tree)
                              if isinstance(n, ast.FunctionDef) and n.name == name)))


def reasons():
    """Why a picture cannot go on a Blu-ray as it is: every reason."""
    return list(given(body_of(bluray, "copy_compliance"), "bluray.py", {})) + \
        list(given(body_of(build, "bd_copy_reasons"), "build.py", {}))


def rust_says(shape):
    """A sentence only the Rust engine says (2.0, DECISIONS §491): all its fixed words are in its source."""
    src = []
    for path in glob.glob(os.path.join(os.path.dirname(ENGINE), "rust", "src", "**", "*.rs"), recursive=True):
        with open(path, encoding="utf-8") as f:
            src.append(re.sub(r"\\\n\s*", "", f.read()).replace('\\"', '"'))
    src = "\n".join(src)
    words = [re.sub(r"\\(.)", r"\1", w) for w in re.split(r"\([^)]*\)[?*]?", shape.strip("/").strip("^$"))]
    words = [w for w in words if len(w.strip(" :\"")) > 3]
    # (a reason stands alone in the source, and after its beginning in the sentence)
    parts = [p for w in words for p in w.split("as it is: ")]
    return bool(words) and all(p.strip(" :") in src for p in parts)


def variants(node, named=None):
    """The texts an expression can make, with its values filled in (`named`:
    the texts the names around it stand for); None when it is not a text."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = variants(node.left, named), variants(node.right, named)
        return [x + y for x, y in itertools.product(a, b)] if a and b else None
    if isinstance(node, ast.IfExp):
        a, b = variants(node.body, named), variants(node.orelse, named)
        return a + b if a and b else None
    if isinstance(node, ast.JoinedStr):
        out = [""]
        for v in node.values:
            out = [x + y for x in out for y in
                   ([v.value] if isinstance(v, ast.Constant) else filled(v, named or {}))]
        return out
    if isinstance(node, ast.Call) and ast.unparse(node.func).endswith(".join"):
        return ["7"]
    return None


def filled(value, named):
    """A value of a text, as the engine would write it."""
    src = ast.unparse(value.value)
    if value.conversion == ord("r"):
        return ["'Name'"]
    if src == "where" or src.startswith("at("):
        return ["titles[0]"]
    if src == "what" and not named.get("what"):
        return ["button 'Play'", "text 2 ('Hello')"]
    return named.get(src) or variants(value.value, named) or ["7"]


def names(own):
    """{name: the texts it is given} among a function's own statements."""
    out = {}
    for n in own:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            found = variants(n.value)
            if found:
                out.setdefault(n.targets[0].id, []).extend(found)
    return out


def functions(tree):
    """(function or module, the nodes that are its own) of a module."""
    for f in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        own, stack = [], list(ast.iter_child_nodes(f))
        while stack:
            n = stack.pop()
            if isinstance(n, ast.FunctionDef):
                continue
            own.append(n)
            stack.extend(ast.iter_child_nodes(n))
        yield f, own


def texts_of_2_0():
    """The texts of the Rust engine, whose 2.0 parts Python does not have,
    with their values filled in."""
    found, named = set(), set()
    for path in glob.glob(os.path.join(HERE, "rust", "src", "**", "*.rs"), recursive=True):
        with open(path, encoding="utf-8") as f:
            source = re.sub(r"\\u\{([0-9a-f]+)\}", lambda m: chr(int(m[1], 16)), f.read())
        texts = [re.sub(r"\{[^{}]*\}", "7", text.replace('\\"', '"')) for text in
                 re.findall(r'"((?:[^"\\\n]|\\.)*)"', source) if " " in text]
        found.update(texts)
        # (a check's text is said with its place before it)
        found.update("7: " + text for text in texts)
        named.update(re.findall(r'const \w+: &str = "([^"\\\n]* [^"\\\n]*)";', source))
    # (and a text may end with one that has a name)
    found.update(text[:-1] + end for text in list(found) if text.endswith(": 7") for end in named)
    return sorted(found)


def is_said(call):
    name = ast.unparse(call.func)
    return bool(call.args) and (
        name.endswith(("warnings.append", ".warn", ".info", "notes.append")) or name in ("say", "warn", "info"))


def texts():
    """({text: where it is said}, [(where, what) of a warning with no text])."""
    out, lost = {}, []
    for path in sorted(glob.glob(os.path.join(ENGINE, "*.py"))):
        base = os.path.basename(path)
        if base in NOT_THE_PAGE:
            continue
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for func, own in functions(tree):
            named = names(own)
            for n in own:
                if isinstance(n, ast.Call) and is_said(n):
                    a, at = n.args[0], f"{base}:{n.lineno}"
                    if isinstance(a, ast.Dict):
                        # (a note with a code has its words by that; one without, by its message: §510)
                        note = {k.value: v for k, v in zip(a.keys, a.values)}
                        if "code" in note:
                            continue
                        a = note["message"]
                    found = variants(a, named)
                    if isinstance(a, ast.Name):
                        found = [t for n2 in own if isinstance(n2, ast.Assign)
                                 and ast.unparse(n2.targets[0]) == a.id
                                 for t in variants(n2.value, named) or []] or MODULE.get(a.id)
                    if isinstance(a, ast.Call) and ast.unparse(a.func) in GIVERS.get(base, ()):
                        continue
                    if found:
                        out.update((t, at) for t in found)
                    elif ast.unparse(a) not in FROM:
                        lost.append((at, ast.unparse(a)))
            if getattr(func, "name", None) in GIVERS.get(base, ()):
                out.update(given(own, base, named))
    return out, lost


def given(own, base, named):
    """The texts a giver gives: its sentences, but its docstring's and those of
    what it refuses."""
    skip = {id(x) for n in own if isinstance(n, ast.Raise) for x in ast.walk(n)}
    skip |= {id(x) for n in own if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
             for x in ast.walk(n)}
    whole = []
    for n in own:
        if id(n) in skip or not isinstance(n, (ast.Constant, ast.JoinedStr, ast.BinOp)):
            continue
        t = variants(n, named)
        if t and len(t[0].split()) > 4:
            whole.append((n, t))
    inner = {id(x) for n, _ in whole for x in ast.walk(n) if x is not n}
    # (a part kept under a name is in the sentence that has the name)
    used = {ast.unparse(x.value) for n, _ in whole for x in ast.walk(n)
            if isinstance(x, ast.FormattedValue)}
    inner |= {id(x) for n in own if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) in used
              for x in ast.walk(n.value)}
    return {t: f"{base}:{n.lineno}" for n, ts in whole if id(n) not in inner for t in ts}


ENGLISH = re.compile(r"(?:\b[a-z']{2,} ){2,}[a-z]{2,}")


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestSaidInJapanese(unittest.TestCase):
    maxDiff = None

    def test_every_text_of_the_engine_has_its_japanese(self):
        said, lost = texts()
        self.assertEqual(lost, [], "say in FROM where these have their text from")
        self.assertGreater(len(said), 70)
        for t, (name, words) in IN_RUST.items():
            with open(os.path.join(os.path.dirname(ENGINE), "rust", "src", name), encoding="utf-8") as f:
                self.assertIn(words, f.read())
            said[t] = name
        said = {t: at for t, at in said.items() if t not in CARRIED}
        # the values that are sentences themselves
        noted, kinds = notes()
        self.assertEqual(kinds, {n.args[0].value for n in body_of(captions, "check")
                                 if isinstance(n, ast.Call) and ast.unparse(n.func) == "say"})
        for t, at in list(said.items()):
            if t.endswith(".captions: 7"):
                del said[t]
                said.update({t[:-1] + n: at for n in noted})
            elif t.endswith("anyway: 7"):
                del said[t]
                said.update({t[:-1] + n: at for n in reasons()})
        folder = tempfile.mkdtemp(prefix="oncemore-said-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        server.call("/api/new", "POST", {"sample": True})
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(locale="ja-JP")
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project && S.project.menus.length > 0")
            shown = page.evaluate("(l) => l.map((x) => warnText(x, {}))", list(said))
            self.assertEqual(
                [f"{at}: {t} -> {ja}" for (t, at), ja in zip(said.items(), shown)
                 if not re.search("[ぁ-んァ-ヶ一-龠]", ja) or ENGLISH.search(ja)], [])
            # each shape is for a text there is, so that none is left behind
            # (those of 2.0 are said by the Rust engine alone)
            unused = page.evaluate("""(l) => [...SAID_JA, ...SAID_COPY, ...SAID_CAPTION]
                .filter(([re]) => !l.some((x) => re.test(x))).map(([re]) => String(re))""",
                list(said) + reasons() + [re.sub(r"^cue \d+ at \S+: ", "", n) for n in noted] + texts_of_2_0())
            self.assertEqual([x for x in unused if not rust_says(x)], [])
            # and a build's log says the same
            line = page.evaluate("logLine({ level: 'warn', message: 'video bitrate limited to 7000k by the DVD rate limit' })")
            self.assertEqual(line, "⚠ DVD の上限に合わせて、映像のビットレートを 7000k にしました。")
            browser.close()


# the words of a button that are on two lines, and buttons that stick out of
# the panel they are in where it is not one that scrolls sideways by design
BROKEN = """() => { const seg = new Intl.Segmenter(LANG, { granularity: "word" }), out = [];
  for (const b of document.querySelectorAll("button")) {
    if (!b.offsetParent) continue;
    const w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) for (const s of seg.segment(n.data)) {
      if (!s.isWordLike || s.segment.length < 2) continue;
      const r = document.createRange(); r.setStart(n, s.index); r.setEnd(n, s.index + s.segment.length);
      if (new Set([...r.getClientRects()].filter((x) => x.width > 0).map((x) => Math.round(x.top))).size > 1) out.push(b.textContent.trim());
    } }
  return out; }"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestButtonWords(unittest.TestCase):
    def test_a_button_never_breaks_a_word(self):
        folder = tempfile.mkdtemp(prefix="oncemore-words-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        test_seen_469.make_project(folder)
        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        broken = {}
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1000, "height": 900}, locale="ja-JP")
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project && S.project.titles.length === 3")
            for js, there in test_seen_469.TestSeen.VIEWS:
                page.evaluate("() => { " + js + " }")
                page.locator(there).first.wait_for(timeout=60000)
                broken[js] = page.evaluate(BROKEN)
            # a build that runs: Pause and Cancel beside the others, in a narrow panel
            for step in ("encode", "burn"):
                page.evaluate("""(step) => { select("build"); S.job = { id: "x", done: false, pausable: true };
                  S.jobEvents = [{ event: "step", step, message: "x" }]; renderSidebar(); }""", step)
                page.locator("#cancel-job").wait_for()
                broken[step] = page.evaluate(BROKEN)
                right = page.evaluate("""() => Math.max(...[...document.querySelectorAll(".build-top button")]
                    .map((b) => b.getBoundingClientRect().right)) - document.querySelector(".build-top").getBoundingClientRect().right""")
                self.assertLessEqual(right, 1, step)
            browser.close()
        self.assertEqual({k: v for k, v in broken.items() if v}, {})


if __name__ == "__main__":
    found, lost = texts()
    for t, at in found.items():
        print(at, t)
    print("LOST", lost)
